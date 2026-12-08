"""Sculta-Pipe script generator for Ep07 · Round 3 (Issue #193 stress test).

Generates:
  - r3_sculta_<N>.sculta (M x M boolean holes with chained row cuts: valid under --strict)
  - r3_sculta_naive_400.sculta (20x20 with nested arrays: reproduces the Issue #193 rollback case)

Usage:
  python r3_sculta_gen.py <out_dir> [5 10 15 20 25]
"""
import os
import sys


def make_rowcut_script(m: int) -> str:
    n_holes = m * m
    span = 1.72
    step = span / m
    start = -span * 0.5 + step * 0.5
    r = 0.30 * step
    lines = [
        f"# Ep07 · Round 3 (Stress Test Issue #193) — {m}x{m} = {n_holes} boolean holes grid (row-cut)",
        f"# Plate 2.00 x 2.00 x 0.06 (z0=0), step={step:.6f}, r={r:.6f}, segs=16",
        f"_r = {r:.6f}",
        "panel = box(2.00, 2.00, 0.06, z0=0.0)",
        "  | bevel(vertical, 0.04, segs=3)",
    ]
    for row in range(m):
        y = start + row * step
        lines.append(
            f"  | cut(cyl(_r, 0.20, segs=16), at=[({start:.6f} + {step:.6f} * i, {y:.6f}, 0.03) for i in range({m})])"
        )
    lines.extend([
        "  | smooth(35)",
        '  | mat("brushed_copper_gold", color=(0.86, 0.64, 0.34), metallic=0.93, roughness=0.22)',
    ])
    return "\n".join(lines) + "\n"


def make_naive_400_script() -> str:
    m = 20
    span = 1.72
    step = span / m
    start = -span * 0.5 + step * 0.5
    r = 0.30 * step
    return (
        "# Ep07 · Round 3 Sub-test Issue #193 — Single cutter from 20x20 nested arrays (triggers --strict rollback)\n"
        f"_h = cyl({r:.6f}, 0.20, segs=16) | move({start:.6f}, {start:.6f}, 0.03)"
        f" | array({m}, ({step:.6f}, 0, 0)) | array({m}, (0, {step:.6f}, 0))\n"
        "panel = box(2.00, 2.00, 0.06, z0=0.0)\n"
        "  | bevel(vertical, 0.04, segs=3)\n"
        "  | cut(_h)\n"
        '  | mat("brushed_copper_gold", color=(0.86, 0.64, 0.34), metallic=0.93, roughness=0.22)\n'
    )


def main():
    out_dir = sys.argv[1] if len(sys.argv) > 1 else "."
    grids = [int(x) for x in sys.argv[2:]] if len(sys.argv) > 2 else [5, 10, 15, 20, 25]
    os.makedirs(out_dir, exist_ok=True)
    for m in grids:
        p = os.path.join(out_dir, f"r3_sculta_{m * m}.sculta")
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            f.write(make_rowcut_script(m))
    p_naive = os.path.join(out_dir, "r3_sculta_naive_400.sculta")
    with open(p_naive, "w", encoding="utf-8", newline="\n") as f:
        f.write(make_naive_400_script())
    print(f"Generated {len(grids)} row-cut scripts + naive_400 in {out_dir}")


if __name__ == "__main__":
    main()
