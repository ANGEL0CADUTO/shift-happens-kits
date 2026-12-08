# Ep07 · "CROWN" Kit — Sculta (ex-Forma) v0.4.6 vs Blender 5.3

This kit contains the exact natural-language prompts, runnable scripts, mesh verification utility, and Issue #193 crash reproduction from our **4-round benchmark** comparing **Sculta (formerly Forma) v0.4.6** against **Blender 5.3** headless (`bpy`) on **Google Colab (NVIDIA Tesla T4)**.

## What This Test Covers

Both tools were given the same 4 prompts (see [`4_prompts.md`](./4_prompts.md)) across four progressively different 3D workloads:

1. **Round 1 — Precision CAD Part:** One-piece CNC aerospace flange with stepped hub, central bore, keyway, counterbores, and 8 bolt holes (`scripts/r1_sculta.sculta` vs `scripts/r1_blender.py`).
2. **Round 2 — Multi-Part Mechanical Assembly:** 4-part collision-free spur gearbox (`housing`, `drive_gear`, `driven_gear`, `bridge_cap`) with involute gears and positive mechanical clearance across all 6 part pairs (`scripts/r2_sculta.sculta` vs `scripts/r2_blender.py`).
3. **Round 3 — Boolean Stress Test (Issue #193):** Perforated cooling/acoustic plate scaled across 25, 100, 225, 400, and 625 through-holes (`scripts/r3_sculta_400.sculta`, `scripts/r3_sculta_gen.py`, and `scripts/r3_sculta_naive_400.sculta` vs `scripts/r3_blender.py`).
4. **Round 4 — Creative / Organic Hero Prop + Materials:** Imperial royal crown with gothic points, bezels, faceted rubies/sapphires, pearls, 4 imperial arches, orb & cross, and inner crimson velvet cap (`scripts/r4_sculta.sculta` vs `scripts/r4_blender.py`).

## Kit Contents

- [`README.md`](./README.md) — Overview, exact commands, and measured benchmark results.
- [`4_prompts.md`](./4_prompts.md) — Exact English prompts used for all 4 rounds.
- [`scripts/`](./scripts/) — All Sculta (`.sculta`) and Blender (`.py`) scripts, the Round 3 Sculta generator (`r3_sculta_gen.py`), and the independent `bmesh` mesh verifier (`verify_mesh.py`).
- [`crash_repro/README.md`](./crash_repro/README.md) — Step-by-step reproduction of `EXIT CODE 3 · non-manifold · 12,700 bad edges` on `r3_sculta_naive_400.sculta` and the 20-row-cut workaround (`r3_sculta_400.sculta`).

---

## Requirements

- **Sculta v0.4.6** (`sculta` CLI; in the v0.4.6 GitHub release archive the binary may still be named `forma` prior to the rename — alias or symlink it as `sculta`).
- **Blender 5.3** (`blender` CLI on `PATH`, headless mode `-b`).
- **Python 3** (only needed if running `scripts/r3_sculta_gen.py` to regenerate the full Round 3 grid sweep).

---

## How to Run Each Script

Run all commands below from the kit root directory (`ep07_kit/`). Create an output directory first:

```bash
mkdir -p out
```

### Round 1 — CNC Aerospace Flange

```bash
sculta eval --strict --out out/r1_sculta.glb scripts/r1_sculta.sculta
blender -b -P scripts/r1_blender.py -- out --warm-iters 1
```

### Round 2 — 4-Part Mechanical Gearbox

Use `--scene` with Sculta so all 4 named parts and materials are exported into the GLB:

```bash
sculta eval --strict --scene --out out/r2_sculta.glb scripts/r2_sculta.sculta
blender -b -P scripts/r2_blender.py -- out --warm-iters 1
```

Optional built-in Sculta collision/clearance lint:

```bash
sculta lint --json scripts/r2_sculta.sculta
```

### Round 3 — 400-Hole Perforated Plate (`--grid 20`)

```bash
sculta eval --strict --out out/r3_sculta_400.glb scripts/r3_sculta_400.sculta
blender -b -P scripts/r3_blender.py -- out --grid 20 --warm-iters 1
```

To run the full sweep (`M = 5, 10, 15, 20, 25` → `25, 100, 225, 400, 625` holes):

```bash
python scripts/r3_sculta_gen.py out/r3_scripts 5 10 15 20 25
# Then run `sculta eval --strict --out out/r3_sculta_<N>.glb out/r3_scripts/r3_sculta_<N>.sculta`
# and `blender -b -P scripts/r3_blender.py -- out --grid <M> --warm-iters 1`
```

To reproduce the `EXIT CODE 3` non-manifold rollback with `scripts/r3_sculta_naive_400.sculta`, see [`crash_repro/README.md`](./crash_repro/README.md).

### Round 4 — Imperial Royal Crown

Use `--scene` with Sculta to export all 21 scene parts and PBR materials (`r4_blender.py` exports `.glb`, `.stl`, and `.blend` with native Cycles procedural shaders):

```bash
sculta eval --strict --scene --out out/r4_sculta.glb scripts/r4_sculta.sculta
blender -b -P scripts/r4_blender.py -- out --warm-iters 1
```

### Independent Mesh Verification (`verify_mesh.py`)

Both Sculta and Blender `.glb` exports were verified using the exact same headless `bmesh` script (welding UV/normal seam duplicates at `1e-6` before checking watertightness, triangle count, volume, and Euler genus):

```bash
blender -b -P scripts/verify_mesh.py -- out/r1_sculta.glb
blender -b -P scripts/verify_mesh.py -- out/r2_sculta.glb --check-collisions
```

> **Tip:** To measure Blender warm-start build time in a single process, increase `--warm-iters` (e.g., `--warm-iters 5`). To export `.stl` from Sculta, change `--out out/X.glb` to `--out out/X.stl`.

---

## Measured Results (Google Colab T4)

> **Honesty note:** All measurements below come from a single machine (**Google Colab T4, 2026-12-08**). The headline **"77× faster"** claim did **not** replicate on these parts: in Round 1, Sculta native was **4.92×** faster on cold-start (`234.84 ms` vs `1,156.48 ms`), while warm-start times were practically even (`227.76 ms` vs `222.08 ms`, ratio `0.98×` CLI / `1.03×` kernel).

### Main 4-Round Comparison

| Round | Tool | Cold (ms) | Warm (ms) | Peak RAM (MB) | Net Lines | Triangles | Watertight |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | :---: |
| **R1 · Aerospace Flange** | Sculta v0.4.6 (native) | 234.84 | 227.76 | 8.44 | 20 | 4,140 | True |
| **R1 · Aerospace Flange** | Blender 5.3 (`MANIFOLD`) | 1,156.48 | 222.08 | 320.61 | 162 | 4,176 | True |
| **R2 · 4-Part Gearbox** | Sculta v0.4.6 (native) | 219.35 | 316.11 | 7.87 | 52 | 6,800 | True |
| **R2 · 4-Part Gearbox** | Blender 5.3 (`MANIFOLD`) | 1,006.47 | 288.89 | 305.86 | 223 | 6,972 | True |
| **R3 · 400-Hole Plate** | Sculta v0.4.6 (native) | 8,971.98 | — | 40.32 | 25 | 27,434 | True |
| **R3 · 400-Hole Plate** | Blender 5.3 (`MANIFOLD`) | 3,200.9 | 2,567.59 | 339.12 | 114 | 27,260 | True |
| **R4 · Imperial Crown** | Sculta v0.4.6 (native) | 303.44 | 318.99 | 16.0 | 101 | 65,116 | True |
| **R4 · Imperial Crown** | Blender 5.3 | 1,739.15 | 671.56 | 371.91 | 425 | 195,296 | True |

Additional measured figures from the same Colab T4 run:

- **Round 1 ratios & WASM check:** Cold ratio Blender/Sculta = `4.92`; warm ratio Blender/Sculta CLI = `0.98` (kernel = `1.03`). Sculta WASM (`sculta-3d` npm): cold `1,283.4 ms`, peak RAM `118.59 MB`.
- **Round 2 assembly parity:** `4` exported parts and `0` pairwise collisions (`collision_pairs_count = 0`) for both tools; Sculta `lint` exited `0` with `0` intersecting mentions. Cold ratio Blender/Sculta = `4.59`; warm ratio = `0.91`.
- **Round 4 ratios:** Cold ratio Blender/Sculta = `5.73`; warm ratio = `2.11`.
- **Net lines note:** Net code line counts in the table are the baseline counts recorded during the benchmark run (`scripts/r1..r3_blender.py` also include the `assign_mat` helper to clean empty boolean material slots on glTF export).

### Round 3 Boolean Scaling Sweep (25 to 625 Holes)

| Grid (Holes) | Tool | Cold (ms) | Warm (ms) | Peak RAM (MB) | Triangles | Euler Genus | Watertight |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | :---: |
| **5×5 (25)** | Sculta v0.4.6 (row-cut) | 90.08 | — | 4.82 | 1,778 | 25 | True |
| **5×5 (25)** | Blender 5.3 (`MANIFOLD`) | 839.33 | 213.09 | 304.04 | 1,760 | 25 | True |
| **10×10 (100)** | Sculta v0.4.6 (row-cut) | 961.26 | — | 12.03 | 6,910 | 100 | True |
| **10×10 (100)** | Blender 5.3 (`MANIFOLD`) | 1,408.73 | 558.43 | 308.79 | 6,860 | 100 | True |
| **15×15 (225)** | Sculta v0.4.6 (row-cut) | 2,543.49 | — | 23.72 | 15,468 | 225 | True |
| **15×15 (225)** | Blender 5.3 (`MANIFOLD`) | 1,692.77 | 1,060.16 | 326.9 | 15,360 | 225 | True |
| **20×20 (400)** | Sculta v0.4.6 (row-cut) | 8,971.98 | — | 40.32 | 27,434 | 400 | True |
| **20×20 (400)** | Blender 5.3 (`MANIFOLD`) | 3,200.9 | 2,567.59 | 339.12 | 27,260 | 400 | True |
| **25×25 (625)** | Sculta v0.4.6 (row-cut) | 21,041.28 | — | 62.25 | 42,758 | 625 | True |
| **25×25 (625)** | Blender 5.3 (`MANIFOLD`) | 6,371.39 | 5,711.36 | 364.17 | 42,560 | 625 | True |
| **20×20 (400, naive)** | Sculta v0.4.6 (nested array) | 14,110.29 | — | — | — | — | False (`EXIT CODE 3`) |

> In Round 3, Sculta native warm runs were not separately timed (`—`); `kernel_ms` for the five row-cut sweeps was `84.25 ms` (25), `939.21 ms` (100), `2,509.43 ms` (225), `8,915.17 ms` (400), and `20,920.89 ms` (625).
