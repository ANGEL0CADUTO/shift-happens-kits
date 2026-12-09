import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from drift import dilate, largest_region, rgb_to_lab, zone_mask


HERE = Path(__file__).resolve().parent


class DriftTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(dir=HERE)
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name)

    def cli(self, *args):
        result = subprocess.run(
            [sys.executable, "-B", str(HERE / "drift.py"), *map(str, args)],
            cwd=self.folder, capture_output=True, text=True, check=True,
        )
        return result.stdout

    def test_chained_edits(self):
        original = Image.new("RGB", (100, 80), (20, 20, 20))
        original.save(self.folder / "original.png")
        first = original.copy()
        draw = ImageDraw.Draw(first)
        draw.rectangle((15, 15, 34, 34), fill="white")
        draw.rectangle((65, 50, 72, 57), fill="white")
        first.save(self.folder / "first.png")
        second = original.copy()
        draw = ImageDraw.Draw(second)
        draw.rectangle((15, 15, 34, 34), fill="white")
        draw.rectangle((55, 10, 74, 29), fill="#FFD60A")
        second.save(self.folder / "second.png")
        zones = {"steps": {
            "1": [{"type": "rect", "x": 15, "y": 15, "w": 20, "h": 20}],
            "2": [{"type": "poly", "points": [[55, 10], [74, 10], [74, 29], [55, 29]]}],
        }}
        (self.folder / "zones.json").write_text(json.dumps(zones), encoding="utf-8")
        stdout = self.cli(
            "original.png", "first.png", "second.png", "--out", "out", "--margin", "4",
            "--hex-zone", "2:#FFD60A",
        )
        out = self.folder / "out"
        report = json.loads((out / "report.json").read_text(encoding="utf-8"))
        self.assertIn("Original out", stdout)
        self.assertIn("Delta E (CIE76) 0.00", stdout)
        self.assertEqual(report["delta_e_metric"], "CIE76")
        self.assertEqual(report["gaussian_sigma_px"], 1.5)
        first, second = report["steps"]
        first_drift = first["vs_original"]
        self.assertEqual(first_drift, first["vs_previous"])
        # 400 source pixels, 320 along straight edges, and 32 in the four corners.
        self.assertEqual(first["inside_px"], 752)
        self.assertEqual(second["inside_px"], 2 * first["inside_px"])
        self.assertGreater(first_drift["inside_changed_pct"], 50)
        self.assertLess(first_drift["outside_changed_pct"], 2.5)
        self.assertGreater(first_drift["outside_changed_pct"], 0.8)
        leak = first_drift["largest_outside_region"]
        self.assertEqual(leak["area_px"], first_drift["outside_changed_px"])
        self.assertLessEqual(leak["bbox"]["x"], 65)
        self.assertLessEqual(leak["bbox"]["y"], 50)
        self.assertGreaterEqual(leak["bbox"]["x"] + leak["bbox"]["w"], 73)
        self.assertGreaterEqual(leak["bbox"]["y"] + leak["bbox"]["h"], 58)
        self.assertEqual(second["vs_original"]["outside_changed_pct"], 0)
        self.assertEqual(second["vs_previous"]["largest_outside_region"], leak)
        self.assertGreater(second["vs_original"]["inside_changed_pct"], second["vs_previous"]["inside_changed_pct"])
        self.assertEqual(second["hex_zone"]["pixels"], 400)
        self.assertAlmostEqual(second["hex_zone"]["delta_e"], 0, places=4)
        self.assertAlmostEqual(first_drift["outside_changed_pct"], 100 * leak["area_px"] / first["outside_px"])
        with Image.open(out / "heat_step1_mask.png") as overlay:
            self.assertEqual(overlay.size, (100, 80))
            self.assertEqual(overlay.mode, "RGBA")
            self.assertEqual(overlay.getpixel((20, 20)), (52, 199, 89, 128))
            self.assertEqual(overlay.getpixel((68, 54)), (255, 59, 48, 217))
            self.assertEqual(overlay.getpixel((0, 0)), (0, 0, 0, 0))
        with Image.open(out / "heat_step1.png") as heat:
            self.assertEqual(heat.size, (100, 80))
            self.assertEqual(heat.getpixel((0, 0)), (10, 10, 10))
            self.assertEqual(heat.getpixel((24, 11)), (52, 199, 89))
            self.assertEqual(heat.getpixel((32, 11)), (10, 10, 10))
        self.assertTrue((out / "heat_step2.png").is_file())
        self.assertTrue((out / "heat_step2_mask.png").is_file())

    def test_resize_crop_and_empty_measurements(self):
        rgb = (52, 199, 89)
        Image.new("RGB", (100, 100), rgb).save(self.folder / "original.png")
        wide = Image.new("RGB", (160, 100), "black")
        ImageDraw.Draw(wide).rectangle((30, 0, 129, 99), fill=rgb)
        wide.save(self.folder / "wide.png")
        Image.new("RGB", (101, 100), rgb).save(self.folder / "one-percent.png")
        (self.folder / "zones.json").write_text('{"steps": {}}', encoding="utf-8")
        stdout = self.cli(
            "original.png", "wide.png", "one-percent.png", "--out", "out",
            "--zones", "zones.json", "--hex-zone", "1:#000000",
        )
        self.assertIn("aspect ratio differs by 60.00%", stdout)
        self.assertNotIn("Step 2: aspect", stdout)
        first, second = json.loads((self.folder / "out/report.json").read_text())["steps"]
        self.assertEqual(first["center_crop_box"], [30, 0, 130, 100])
        self.assertIsNone(second["center_crop_box"])
        self.assertEqual(first["vs_original"]["outside_changed_pct"], 0)
        self.assertIsNone(first["vs_original"]["inside_changed_pct"])
        self.assertEqual(first["vs_original"]["largest_outside_region"], {"area_px": 0, "bbox": None})
        self.assertIsNone(first["hex_zone"]["delta_e"])

    def test_geometry_and_color(self):
        zone = zone_mask((11, 9), [{"type": "rect", "x": 1, "y": 1, "w": 2, "h": 2}])
        self.assertEqual(np.count_nonzero(zone), 4)
        self.assertEqual(np.count_nonzero(dilate(zone, 1)), 12)
        changed = np.zeros((8, 8), dtype=bool)
        changed[0, 0] = changed[1, 1] = True
        changed[2, 0:3] = True
        changed[6, 6:8] = True
        self.assertEqual(largest_region(changed), {
            "area_px": 5, "bbox": {"x": 0, "y": 0, "w": 3, "h": 3},
        })
        np.testing.assert_allclose(rgb_to_lab([255, 0, 0]), [53.24, 80.09, 67.20], atol=0.02)

    def test_alignment_option(self):
        rng = np.random.default_rng(42)
        reference = rng.integers(0, 256, (100, 100, 3), dtype=np.uint8)
        shifted = np.pad(reference, ((2, 0), (3, 0), (0, 0)), mode="edge")[:100, :100]
        Image.fromarray(reference).save(self.folder / "original.png")
        Image.fromarray(shifted).save(self.folder / "shifted.png")
        (self.folder / "zones.json").write_text('{"steps": {}}', encoding="utf-8")
        stdout = self.cli("original.png", "shifted.png", "--align", "--out", "out")
        step = json.loads((self.folder / "out/report.json").read_text())["steps"][0]
        alignment = step["alignment"]
        if importlib.util.find_spec("cv2") is None:
            self.assertIn("OpenCV is unavailable", stdout)
            self.assertEqual(alignment["status"], "unavailable")
        else:
            self.assertEqual(alignment["status"], "applied")
            np.testing.assert_allclose(np.array(alignment["matrix"])[:, 2], [3, 2], atol=0.4)

    def test_alpha_verdicts(self):
        y, x = np.indices((64, 80))
        gray = np.where(((x + 3) // 8 + (y + 6) // 8) % 2, 204, 241)
        checkerboard = np.full((64, 80, 4), 255, dtype=np.uint8)
        checkerboard[..., :3] = gray[..., None]
        checkerboard[16:45, 22:55, :3] = (200, 15, 15)
        Image.fromarray(checkerboard).save(self.folder / "fake.png")
        checkerboard[:16, :, 3] = 100
        Image.fromarray(checkerboard).save(self.folder / "real.png")
        stripes = np.where((x // 8) % 2, 204, 241).astype(np.uint8)
        Image.fromarray(stripes).save(self.folder / "opaque.png")
        self.assertIn("Verdict: fake checkerboard", self.cli("alpha", "fake.png"))
        real = self.cli("alpha", "real.png")
        self.assertIn("25.00%", real)
        self.assertIn("Checkerboard in opaque pixels: yes", real)
        self.assertIn("Verdict: real transparency", real)
        self.assertIn("Verdict: no transparency", self.cli("alpha", "opaque.png"))


if __name__ == "__main__":
    unittest.main()
