# Crash Reproduction — `EXIT CODE 3 · non-manifold · 12,700 bad edges`

Upstream public issue: **https://github.com/wrong-nebula/sculta/issues/193**

When cutting a 20×20 grid of 400 cylindrical holes into a 2.00 × 2.00 × 0.06 plate in **Sculta v0.4.6**, building all 400 cylinders as a single compound cutter via two nested `array(...)` calls and subtracting it in one `cut(...)` triggers Sculta's `--strict` topology invariant check and aborts with **exit code 3** (`12,700 bad edges`).

Splitting the exact same 400 holes into **20 sequential row-based cuts** (`20` holes per row) solves the issue cleanly and exports a 100% watertight mesh with exact Euler genus `g = 400`.

---

## 1. Reproduce the Failure (`r3_sculta_naive_400.sculta`)

The failing script ([`../scripts/r3_sculta_naive_400.sculta`](../scripts/r3_sculta_naive_400.sculta)) uses nested arrays to create one 400-cylinder cutter:

```sculta
_h = cyl(0.025800, 0.20, segs=16) | move(-0.817000, -0.817000, 0.03) | array(20, (0.086000, 0, 0)) | array(20, (0, 0.086000, 0))
panel = box(2.00, 2.00, 0.06, z0=0.0)
  | bevel(vertical, 0.04, segs=3)
  | cut(_h)
  | mat("brushed_copper_gold", color=(0.86, 0.64, 0.34), metallic=0.93, roughness=0.22)
```

Run from the kit root (`ep07_kit/`):

```bash
mkdir -p out
sculta eval --strict --out out/r3_sculta_naive_400.glb scripts/r3_sculta_naive_400.sculta
echo "Exit code: $?"
```

### Observed Output (Sculta v0.4.6, Google Colab T4, 2026-12-08)

- **Exit code:** `3`
- **Wall time (`cold_ms`):** `14,110.29 ms` (`timeout: False`)
- **Diagnostic message:**

```text
ERR: line 3: invariant violation on 'panel': non-manifold result (WT=false, CW=false, NM=63, B=12637, NaN=0); at (-0.199, -0.202, 0.029) [12700 bad edges, span=[1.836,1.974,0.060]]; extend cutter/overlap by +0.040 or nud...
```

Here `NM=63` (non-manifold edges) + `B=12637` (boundary edges) = **`12,700` bad edges**, and `WT=false`. Because `--strict` is enabled, Sculta detects the broken topology and rolls back / exits with code `3` instead of silently writing a corrupt mesh.

---

## 2. Working Fix — 20 Row-Based Cuts (`r3_sculta_400.sculta`)

The working script ([`../scripts/r3_sculta_400.sculta`](../scripts/r3_sculta_400.sculta)) builds the exact same plate (`2.00 × 2.00 × 0.06`, vertical corner bevel `0.04`, hole radius `0.025800`, `16` segments, pitch `0.086000`), but applies **20 sequential row cuts**, each cutting one row of 20 cylinders via `at=[... for i in range(20)]`:

```sculta
_r = 0.025800
panel = box(2.00, 2.00, 0.06, z0=0.0)
  | bevel(vertical, 0.04, segs=3)
  | cut(cyl(_r, 0.20, segs=16), at=[(-0.817000 + 0.086000 * i, -0.817000, 0.03) for i in range(20)])
  | cut(cyl(_r, 0.20, segs=16), at=[(-0.817000 + 0.086000 * i, -0.731000, 0.03) for i in range(20)])
  ... (20 rows total, from y = -0.817000 to y = +0.817000) ...
  | smooth(35)
  | mat("brushed_copper_gold", color=(0.86, 0.64, 0.34), metallic=0.93, roughness=0.22)
```

Run from the kit root (`ep07_kit/`):

```bash
sculta eval --strict --out out/r3_sculta_400.glb scripts/r3_sculta_400.sculta
blender -b -P scripts/verify_mesh.py -- out/r3_sculta_400.glb
```

### Observed Output (Sculta v0.4.6, Google Colab T4, 2026-12-08)

- **Exit code:** `0`
- **Wall time (`cold_ms`):** `8,971.98 ms` (`kernel_ms`: `8,915.17 ms`)
- **Peak RAM:** `40.32 MB`
- **Independent verification (`verify_mesh.py`):**
  - `parts_count`: `1`
  - `verts`: `12,919`, `tris`: `27,434`
  - `boundary_edges`: `0`, `non_manifold_edges`: `0`
  - `watertight`: `True`
  - `components`: `1`, `genus`: `400` (exact match for 400 through-holes)

---

## 3. Regenerating Other Grid Sizes & Blender Comparison

To generate both the row-cut scripts for `M = 5, 10, 15, 20, 25` (`25, 100, 225, 400, 625` holes) and the naive 400-hole reproducer:

```bash
python scripts/r3_sculta_gen.py out/r3_scripts 5 10 15 20 25
```

For comparison with **Blender 5.3** (`MANIFOLD` boolean solver) on the same 20×20 = 400-hole plate:

```bash
blender -b -P scripts/r3_blender.py -- out --grid 20 --warm-iters 1
blender -b -P scripts/verify_mesh.py -- out/r3_blender_400.glb
```

Measured Blender 5.3 result on the same Colab T4 machine: `3,200.9 ms` cold (`2,567.59 ms` warm), `339.12 MB` peak RAM, `27,260` triangles, `0` boundary edges, `0` non-manifold edges, `watertight = True`, `genus = 400`.
