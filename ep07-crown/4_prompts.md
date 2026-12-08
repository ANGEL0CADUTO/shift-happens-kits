# Exact Natural-Language Prompts (Rounds 1–4)

Identical natural-language prompts were used for both **Sculta v0.4.6** and **Blender 5.3** across all four rounds. All dimensions, coordinates, materials, and export requirements are preserved verbatim from the test protocol.

---

## Round 1 · Precision CAD Part — CNC Aerospace Flange

> Model a one-piece CNC aerospace flange centered in XY and resting on Z=0 (units in meters, 1.60 m outer diameter scale): main disk with radius 0.80 and thickness 0.18 with bevels on the top (0.018) and bottom (0.012) edges; raised central hub with radius 0.44 up to Z=0.34 with a 0.018 top bevel; central through-bore with radius 0.22 with an axial keyway on the +X side (width 0.08, protruding 0.05 beyond the bore radius up to X=0.27) and a top counterbore on the hub with radius 0.30 and depth 0.05; 8 evenly spaced through bolt holes on pitch circle R=0.62 (radius 0.065), each with a top counterbore of radius 0.105 and depth 0.045. Material: brushed metallic CNC titanium-steel (sRGB color 0.56, 0.68, 0.84, metallic 0.92, roughness 0.22). Export as watertight `.glb` and `.stl`.

---

## Round 2 · Multi-Part Assembly — Collision-Free 4-Part Mechanical Gearbox

> Model an exposed mechanical gearbox consisting of exactly 4 distinct, named parts assembled in operating position with positive mechanical clearance (> 0.002 m, zero interpenetrations between any pair of parts), centered in XY and resting on Z=0:
>
> 1. `housing`: slate-blue anodized CNC aluminum base (2.04 × 1.12 × 0.14, vertical corners beveled 0.08) with 4 corner mounting holes (r=0.055 at ±0.88, ±0.42) and 2 bearing collars (R=0.20, top Z=0.22) bored to R=0.105 at centers X=-0.363 and X=+0.363;
> 2. `drive_gear`: 16-tooth cylindrical involute gear (module 0.04, thickness 0.22 from Z=0.24 to Z=0.46) centered at X=-0.363, fused with a hub (R=0.16) and a hollow drive shaft (R_outer=0.098, R_inner=0.042, Z=0.02..0.62) in brushed brass;
> 3. `driven_gear`: 20-tooth involute driven gear (module 0.04, thickness 0.22 from Z=0.24 to Z=0.46) centered at X=+0.363 and rotated by 9° in meshing phase with backlash, fused with a hub (R=0.17) and a hollow shaft (R_outer=0.098, R_inner=0.042, Z=0.02..0.58) in satin copper;
> 4. `bridge_cap`: open-arch upper bearing bridge in polished chrome (beam 1.96 × 0.40 × 0.07 at Z=0.48..0.55, two side uprights 0.12 × 0.30 at X=±0.90 starting from Z=0.145, two bearing seats R=0.17 with R=0.105 bores coaxial with the shafts).
>
> Export the entire assembly as a single multi-node `.glb` and as `.stl`, verifying that all 6 pairs of parts have zero collisions.

---

## Round 3 · Stress Test — 400 Boolean Holes Threshold (Issue #193)

> Model a perforated cooling/acoustic plate measuring 2.00 × 2.00 × 0.06 (centered in XY, resting on Z=0) with its 4 outer vertical edges beveled (0.04) and a regular M × M grid of cylindrical through-holes (16 segments per hole) distributed across the central 1.72 × 1.72 area with hole radius equal to 0.30 × pitch (minimum wall thickness between holes 0.40 × pitch). Material: brushed copper-gold alloy (sRGB 0.86, 0.64, 0.34, metallic 0.93, roughness 0.22). Run the sweep for M = 5, 10, 15, 20, 25 (25, 100, 225, 400, and 625 through-holes respectively), exporting watertight `.glb` and `.stl` for each level.

---

## Round 4 · Creative / Organic Hero Prop + Materials — Imperial Royal Crown

> Model a display imperial royal crown (base diameter ~1.40 m, total height ~1.17 m, centered in XY and resting on Z=0): an upward-flared circular band with turned moldings and a double row of gold granulation; 8 flared gothic points with finished rims, decorative filigree, and fleuron finials on top; 8 main faceted gems (4 crimson-red rubies and 4 royal-blue sapphires alternating) set in gold bezels along the band, flanked by 8 ivory pearls and 8 upper gems on the points; 4 curved imperial arches decorated with pearls converging beneath a gold orb (monde) topped by a cross pattée; an inner crimson velvet cap draped in 8 soft folds. Photorealistic materials: satin hammered gold, polished gold, crimson velvet with textile sheen, ivory pearls with mother-of-pearl luster, translucent rubies and sapphires (IOR 1.77). Export `.glb` and `.stl` (and for Blender also `.blend` with the procedural shaders).
