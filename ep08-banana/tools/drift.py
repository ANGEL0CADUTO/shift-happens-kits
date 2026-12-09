#!/usr/bin/env python3
"""Measure color drift across a sequence of image edits."""

import argparse
import json
import math
import re
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageOps


SIGMA = 1.5
OUTSIDE_COLOR = (255, 59, 48, 217)
INSIDE_COLOR = (52, 199, 89, 128)
RGB_TO_XYZ = np.array([
    [0.4124564, 0.3575761, 0.1804375],
    [0.2126729, 0.7151522, 0.0721750],
    [0.0193339, 0.1191920, 0.9503041],
], dtype=np.float32)
D65_WHITE = np.array([0.95047, 1.0, 1.08883], dtype=np.float32)


def load_image(path, mode):
    with Image.open(path) as image:
        return ImageOps.exif_transpose(image).convert(mode)


def fit_image(image, size):
    width, height = image.size
    target_width, target_height = size
    aspect = target_width / target_height
    relative_difference = (width / height) / aspect - 1
    box = None
    if abs(width * target_height - height * target_width) * 100 > height * target_width:
        crop_width = min(width, height * aspect)
        crop_height = min(height, width / aspect)
        left, top = (width - crop_width) / 2, (height - crop_height) / 2
        box = (left, top, left + crop_width, top + crop_height)
    fitted = image.resize(size, Image.Resampling.LANCZOS, box=box)
    return fitted, abs(relative_difference) * 100, box


def align_image(cv2, reference, edited):
    width, height = reference.size
    scale = min(1.0, 1000 / max(width, height))
    sample_size = max(1, round(width * scale)), max(1, round(height * scale))

    def gray(image):
        return np.asarray(image.convert("L").resize(sample_size, Image.Resampling.LANCZOS))

    try:
        score, matrix = cv2.findTransformECC(
            gray(reference), gray(edited), np.eye(2, 3, dtype=np.float32),
            cv2.MOTION_AFFINE,
            (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 100, 1e-6),
        )
        if not math.isfinite(score) or not np.isfinite(matrix).all():
            return edited, {"status": "failed", "reason": "ECC returned a nonfinite result"}
        sx, sy = sample_size[0] / width, sample_size[1] / height
        # Convert the affine map from downsampled pixel centers to full-size centers.
        to_sample = np.array([[sx, 0, (sx - 1) / 2], [0, sy, (sy - 1) / 2], [0, 0, 1]])
        full_matrix = (np.linalg.inv(to_sample) @ np.vstack((matrix, [0, 0, 1])) @ to_sample)[:2]
        aligned = cv2.warpAffine(
            np.asarray(edited), full_matrix, reference.size,
            flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE,
        )
    except cv2.error as error:
        return edited, {"status": "failed", "reason": str(error).strip()}
    return Image.fromarray(aligned), {"status": "applied", "ecc": float(score), "matrix": full_matrix.tolist()}


def gaussian_blur(rgb):
    radius = math.ceil(3 * SIGMA)
    offsets = np.arange(-radius, radius + 1)
    weights = np.exp(-0.5 * (offsets / SIGMA) ** 2).astype(np.float32)
    weights /= weights.sum()
    for axis in (0, 1):
        padding = [(0, 0)] * rgb.ndim
        padding[axis] = (radius, radius)
        padded = np.pad(rgb, padding, mode="edge")
        result = np.zeros_like(rgb)
        window = [slice(None)] * rgb.ndim
        for offset, weight in enumerate(weights):
            window[axis] = slice(offset, offset + rgb.shape[axis])
            result += padded[tuple(window)] * weight
        rgb = result
    return rgb


def rgb_to_lab(rgb, *, blur=False):
    srgb = np.asarray(rgb, dtype=np.float32) / 255
    if blur:
        srgb = gaussian_blur(srgb)
    linear = np.where(srgb <= 0.04045, srgb / 12.92, ((srgb + 0.055) / 1.055) ** 2.4)
    xyz = (linear @ RGB_TO_XYZ.T) / D65_WHITE
    delta = 6 / 29
    f = np.where(xyz > delta**3, np.cbrt(xyz), xyz / (3 * delta**2) + 4 / 29)
    x, y, z = np.moveaxis(f, -1, 0)
    return np.stack((116 * y - 16, 500 * (x - y), 200 * (y - z)), axis=-1)


def delta_mask(reference, edited, threshold):
    difference = reference - edited
    squared = np.einsum("...i,...i->...", difference, difference)
    return np.sqrt(squared) > threshold


def load_zones(path):
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict) or not isinstance(data.get("steps"), dict):
        raise ValueError("zones.json must contain a 'steps' object")
    for step, zones in data["steps"].items():
        if not re.fullmatch(r"[1-9][0-9]*", step) or not isinstance(zones, list):
            raise ValueError("each zone step needs a positive integer key and a list of zones")
        for zone in zones:
            if not isinstance(zone, dict):
                raise ValueError(f"step {step}: each zone must be an object")
            if zone.get("type") == "rect":
                values = [zone.get(key) for key in ("x", "y", "w", "h")]
                if all(type(value) is int for value in values) and min(values[2:]) > 0:
                    continue
            elif zone.get("type") == "poly":
                points = zone.get("points")
                if isinstance(points, list) and len(points) >= 3 and all(
                    isinstance(point, list) and len(point) == 2
                    and all(type(value) is int for value in point) for point in points
                ):
                    continue
            raise ValueError(f"step {step}: invalid rectangle or polygon, expected integer coordinates")
    return data["steps"]


def zone_mask(size, zones):
    mask = Image.new("1", size)
    draw = ImageDraw.Draw(mask)
    for zone in zones:
        if zone["type"] == "rect":
            x, y, w, h = (zone[key] for key in ("x", "y", "w", "h"))
            draw.rectangle((x, y, x + w - 1, y + h - 1), fill=1)
        else:
            draw.polygon([tuple(point) for point in zone["points"]], fill=1)
    return np.asarray(mask, dtype=bool)


def dilate(mask, radius):
    if radius == 0 or not mask.any():
        return mask
    height, width = mask.shape
    if radius >= math.hypot(width - 1, height - 1):
        return np.ones_like(mask)
    columns = np.arange(width, dtype=np.int32)
    nearest_left = np.maximum.accumulate(np.where(mask, columns, -width), axis=1)
    right_to_left = np.where(mask, columns, 2 * width)[:, ::-1]
    nearest_right = np.minimum.accumulate(right_to_left, axis=1)[:, ::-1]
    distance = np.minimum(columns - nearest_left, nearest_right - columns)
    distance[~mask.any(axis=1)] = np.iinfo(distance.dtype).max
    expanded = np.zeros_like(mask)
    for dy in range(min(radius, height - 1) + 1):
        dx = math.isqrt(radius * radius - dy * dy)
        horizontal = distance <= dx
        if dy == 0:
            expanded |= horizontal
        else:
            expanded[dy:] |= horizontal[:-dy]
            expanded[:-dy] |= horizontal[dy:]
    return expanded


def largest_region(mask):
    """Find the largest 8-connected component by joining horizontal runs."""
    parents = []
    regions = []
    previous = []

    def root(index):
        while parents[index] != index:
            parents[index] = parents[parents[index]]
            index = parents[index]
        return index

    padded = np.pad(mask, ((0, 0), (1, 1)), constant_values=False)
    transitions = padded[:, 1:] != padded[:, :-1]
    for y, row in enumerate(transitions):
        current = []
        first_candidate = 0
        for left, end in np.flatnonzero(row).reshape(-1, 2).tolist():
            right = end - 1
            index = len(parents)
            parents.append(index)
            regions.append([end - left, left, y, right, y])
            while first_candidate < len(previous) and previous[first_candidate][1] < left - 1:
                first_candidate += 1
            candidate = first_candidate
            while candidate < len(previous) and previous[candidate][0] <= right + 1:
                other = root(previous[candidate][2])
                if other != index:
                    area, x0, y0, x1, y1 = regions[other]
                    total, min_x, min_y, max_x, max_y = regions[index]
                    regions[index] = [
                        total + area, min(min_x, x0), min(min_y, y0), max(max_x, x1), max(max_y, y1),
                    ]
                    parents[other] = index
                candidate += 1
            current.append((left, right, index))
        previous = current
    roots = (region for index, region in enumerate(regions) if parents[index] == index)
    area, left, top, right, bottom = max(roots, default=(0, 0, 0, -1, -1))
    bbox = {"x": left, "y": top, "w": right - left + 1, "h": bottom - top + 1} if area else None
    return {"area_px": area, "bbox": bbox}


def measure(changed, allowed, inside_count):
    outside_changed = changed & ~allowed
    outside_count = changed.size - inside_count
    outside_pixels = int(np.count_nonzero(outside_changed))
    inside_pixels = int(np.count_nonzero(changed)) - outside_pixels
    return {
        "outside_changed_pct": 100 * outside_pixels / outside_count if outside_count else None,
        "inside_changed_pct": 100 * inside_pixels / inside_count if inside_count else None,
        "outside_changed_px": outside_pixels,
        "inside_changed_px": inside_pixels,
        "largest_outside_region": largest_region(outside_changed),
    }


def dashed_border(allowed):
    height, width = allowed.shape
    padded = np.pad(allowed, 1)
    left, right = padded[1:-1, :-2], padded[1:-1, 2:]
    above, below = padded[:-2, 1:-1], padded[2:, 1:-1]
    x_dash = np.arange(width) % 12 < 7
    y_dash = (np.arange(height) % 12 < 7)[:, None]
    return allowed & ((~(left & right) & y_dash) | (~(above & below) & x_dash))


def save_heatmaps(out, step, edited, changed, allowed):
    overlay = np.zeros((*changed.shape, 4), dtype=np.uint8)
    overlay[changed & ~allowed] = OUTSIDE_COLOR
    overlay[changed & allowed] = INSIDE_COLOR
    mask_image = Image.fromarray(overlay)
    mask_image.save(out / f"heat_step{step}_mask.png")
    overlay[dashed_border(allowed)] = (*INSIDE_COLOR[:3], 255)
    darkened = ImageEnhance.Brightness(edited).enhance(0.5).convert("RGBA")
    Image.alpha_composite(darkened, Image.fromarray(overlay)).convert("RGB").save(
        out / f"heat_step{step}.png"
    )


def compare_hex(image, mask, target):
    color = np.asarray(image)[mask]
    target_rgb = [int(target[offset:offset + 2], 16) for offset in (1, 3, 5)]
    target_lab = rgb_to_lab(target_rgb)
    median = np.median(rgb_to_lab(color), axis=0) if len(color) else None
    return {
        "target_hex": target,
        "target_lab": target_lab.tolist(),
        "median_lab": median.tolist() if median is not None else None,
        "delta_e": float(np.linalg.norm(median - target_lab)) if median is not None else None,
        "pixels": len(color),
    }


def print_results(results):
    def percent(value):
        return "n/a" if value is None else f"{value:.2f}%"

    print("Step   Original out   Original in   Previous out   Previous in")
    for result in results:
        original, previous = result["vs_original"], result["vs_previous"]
        print(
            f"{result['step']:>4} {percent(original['outside_changed_pct']):>14} "
            f"{percent(original['inside_changed_pct']):>13} "
            f"{percent(previous['outside_changed_pct']):>14} {percent(previous['inside_changed_pct']):>13}"
        )
    for result in results:
        if "hex_zone" in result:
            color = result["hex_zone"]
            delta_e = "n/a (empty zone)" if color["delta_e"] is None else f"{color['delta_e']:.2f}"
            print(f"Step {result['step']} zone vs {color['target_hex']}: Delta E (CIE76) {delta_e}")


def run_drift(args, parser):
    if not math.isfinite(args.threshold) or args.threshold < 0:
        parser.error("--threshold must be finite and nonnegative")
    if args.margin < 0:
        parser.error("--margin must be nonnegative")
    hex_targets = dict(args.hex_zone)
    if any(step > len(args.edited) for step in hex_targets):
        parser.error("--hex-zone refers to a step with no edited image")
    cv2 = None
    if args.align:
        try:
            import cv2
        except ImportError:
            print("Warning: --align requested but OpenCV is unavailable. Continuing without alignment.")

    zones = load_zones(args.zones)
    original = load_image(args.original, "RGB")
    original_lab = rgb_to_lab(original, blur=True)
    previous_lab = original_lab
    cumulative = np.zeros((original.height, original.width), dtype=bool)
    allowed = cumulative
    args.out.mkdir(parents=True, exist_ok=True)
    results = []

    for step, path in enumerate(args.edited, 1):
        source = load_image(path, "RGB")
        edited, aspect_difference, crop_box = fit_image(source, original.size)
        if crop_box is not None:
            print(f"Step {step}: aspect ratio differs by {aspect_difference:.2f}% ({path}). Center-cropped before resizing.")
        alignment = {"status": "unavailable" if args.align else "disabled"}
        if cv2 is not None:
            edited, alignment = align_image(cv2, original, edited)
            if alignment["status"] == "failed":
                print(f"Warning: step {step} ECC alignment failed. Using the resized image.")
        step_zones = zones.get(str(step), [])
        current_zone = zone_mask(original.size, step_zones)
        if step_zones:
            cumulative = cumulative | current_zone
            allowed = dilate(cumulative, args.margin)
        inside_count = int(np.count_nonzero(allowed))
        edited_lab = rgb_to_lab(edited, blur=True)
        changed = delta_mask(original_lab, edited_lab, args.threshold)
        vs_original = measure(changed, allowed, inside_count)
        vs_previous = vs_original
        if step > 1:
            changed_previous = delta_mask(previous_lab, edited_lab, args.threshold)
            vs_previous = measure(changed_previous, allowed, inside_count)
        result = {
            "step": step,
            "edited": str(path),
            "input_size": list(source.size),
            "aspect_difference_pct": aspect_difference,
            "center_crop_box": crop_box,
            "alignment": alignment,
            "inside_px": inside_count,
            "outside_px": allowed.size - inside_count,
            "vs_original": vs_original,
            "vs_previous": vs_previous,
        }
        if step in hex_targets:
            result["hex_zone"] = compare_hex(edited, current_zone, hex_targets[step])
        save_heatmaps(args.out, step, edited, changed, allowed)
        results.append(result)
        previous_lab = edited_lab

    report = {
        "original": str(args.original),
        "original_size": list(original.size),
        "delta_e_metric": "CIE76",
        "gaussian_sigma_px": SIGMA,
        "threshold": args.threshold,
        "margin_px": args.margin,
        "region_connectivity": 8,
        "steps": results,
    }
    (args.out / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print_results(results)


def grid_axis(transitions):
    """Infer tile size and phase from recurring boundaries between opposite tones."""
    counts = transitions.sum(axis=0)
    positions = np.flatnonzero(counts >= max(2, counts.max(initial=0) * 0.2))
    if len(positions) < 3:
        return None
    spacings = np.bincount(np.diff(positions))
    size = int(spacings.argmax())
    residues = np.bincount(positions % size, weights=counts[positions])
    phase = int(residues.argmax()) + 1
    if residues.max() < 0.8 * residues.sum():
        return None
    return (np.arange(counts.size + 1) - phase) // size % 2


def has_checkerboard(rgba):
    rgb = rgba[..., :3].astype(np.int16)
    gray = rgb[..., 0]
    opaque_gray = (rgba[..., 3] == 255) & (np.ptp(rgb, axis=-1) <= 3)
    histogram = np.bincount(gray[opaque_gray], minlength=256)
    tones = []
    # Suppress neighboring shades so small compression differences share one peak.
    for _ in range(6):
        tone = int(histogram.argmax())
        if histogram[tone] < max(4, gray.size * 0.03):
            break
        tones.append(tone)
        histogram[max(0, tone - 7):tone + 8] = 0
    for i, first in enumerate(tones):
        for second in tones[i + 1:]:
            low, high = sorted((first, second))
            tolerance = min(5, (high - low - 1) // 2)
            light = opaque_gray & (abs(gray - high) <= tolerance)
            dark = opaque_gray & (abs(gray - low) <= tolerance)
            if (np.count_nonzero(light) + np.count_nonzero(dark)) < 0.2 * gray.size:
                continue
            horizontal = (light[:, 1:] & dark[:, :-1]) | (dark[:, 1:] & light[:, :-1])
            x_tiles = grid_axis(horizontal)
            if x_tiles is None:
                continue
            vertical = (light[1:] & dark[:-1]) | (dark[1:] & light[:-1])
            y_tiles = grid_axis(vertical.T)
            if y_tiles is None:
                continue
            parity = x_tiles != y_tiles[:, None]
            if any(
                np.mean(parity[light] == phase) >= 0.9 and np.mean(parity[dark] != phase) >= 0.9
                for phase in (False, True)
            ):
                return True
    return False


def run_alpha(path):
    rgba = np.asarray(load_image(path, "RGBA"))
    alpha_pct = 100 * np.count_nonzero(rgba[..., 3] < 255) / rgba[..., 3].size
    checkerboard = has_checkerboard(rgba)
    verdict = "real transparency" if alpha_pct else "fake checkerboard" if checkerboard else "no transparency"
    print(f"Pixels with alpha < 255: {alpha_pct:.2f}%")
    print(f"Checkerboard in opaque pixels: {'yes' if checkerboard else 'no'}")
    print(f"Verdict: {verdict}")


def hex_zone(value):
    match = re.fullmatch(r"([1-9][0-9]*):(#[0-9a-fA-F]{6})", value)
    if match is None:
        raise argparse.ArgumentTypeError("expected STEP:#RRGGBB")
    return int(match[1]), match[2].upper()


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] == "alpha":
        parser = argparse.ArgumentParser(prog="drift.py alpha", description="Check image transparency.")
        parser.add_argument("image", type=Path)
        args = parser.parse_args(argv[1:])
        try:
            run_alpha(args.image)
        except (OSError, ValueError) as error:
            parser.exit(2, f"{parser.prog}: error: {error}\n")
        return

    parser = argparse.ArgumentParser(
        description="Measure unwanted image changes with CIE76 (Delta E).",
        epilog="Use drift.py alpha IMAGE to check transparency.",
    )
    parser.add_argument("original", type=Path)
    parser.add_argument("edited", type=Path, nargs="+")
    parser.add_argument("--zones", type=Path, default=Path("zones.json"))
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--threshold", type=float, default=8)
    parser.add_argument("--margin", type=int, default=12)
    parser.add_argument("--align", action="store_true", help="align edits to the original with OpenCV ECC")
    parser.add_argument("--hex-zone", action="append", type=hex_zone, default=[], metavar="STEP:#RRGGBB")
    args = parser.parse_args(argv)
    try:
        run_drift(args, parser)
    except (OSError, ValueError, OverflowError) as error:
        parser.exit(2, f"{parser.prog}: error: {error}\n")


if __name__ == "__main__":
    main()
