"""Ep07 · Round 3 (Stress Test Issue #193) — M x M perforated plate in Blender 5.3 (headless bpy).

Usage:
  blender -b -P r3_blender.py -- <out_dir> [--grid 20] [--warm-iters 1]
Exports:
  <out_dir>/r3_blender_<N>.glb
  <out_dir>/r3_blender_<N>.stl
"""
import bpy
import bmesh
import math
import os
import sys
import time


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    out_dir = argv[0] if argv and not argv[0].startswith("--") else "."
    grid = 20
    warm_iters = 1
    if "--grid" in argv:
        grid = int(argv[argv.index("--grid") + 1])
    if "--warm-iters" in argv:
        warm_iters = int(argv[argv.index("--warm-iters") + 1])
    return out_dir, grid, warm_iters


def srgb_to_linear(c):
    return tuple(((x / 12.92) if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4) for x in c[:3]) + (1.0,)


def make_pbr_mat(name, srgb, metallic=0.93, roughness=0.22):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = srgb_to_linear(srgb)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    return m


def assign_mat(obj, mat):
    """Clears any empty [None] slots created by the MANIFOLD boolean modifier and assigns slot 0 to all faces."""
    obj.data.materials.clear()
    obj.data.materials.append(mat)
    n_polys = len(obj.data.polygons)
    if n_polys:
        obj.data.polygons.foreach_set("material_index", [0] * n_polys)


def build_and_export(out_dir, m):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    os.makedirs(out_dir, exist_ok=True)
    n_holes = m * m
    span = 1.72
    step = span / m
    start = -span * 0.5 + step * 0.5
    r = 0.30 * step

    # 1. Plate 2.00 x 2.00 x 0.06 (z0=0) with beveled vertical edges
    bm_p = bmesh.new()
    bmesh.ops.create_cube(bm_p, size=1.0)
    bmesh.ops.scale(bm_p, verts=bm_p.verts, vec=(2.00, 2.00, 0.06))
    bmesh.ops.translate(bm_p, verts=bm_p.verts, vec=(0.0, 0.0, 0.03))
    v_edges = [e for e in bm_p.edges if abs(e.verts[0].co.x - e.verts[1].co.x) < 1e-5 and abs(e.verts[0].co.y - e.verts[1].co.y) < 1e-5]
    bmesh.ops.bevel(bm_p, geom=v_edges, offset=0.04, segments=3, affect="EDGES", clamp_overlap=True)
    me_p = bpy.data.meshes.new("panel")
    bm_p.to_mesh(me_p)
    bm_p.free()
    panel = bpy.data.objects.new("panel", me_p)
    bpy.context.scene.collection.objects.link(panel)

    # 2. Single bmesh cutter object containing all M x M cylinders (segs=16)
    bm_c = bmesh.new()
    for row in range(m):
        y = start + row * step
        for col in range(m):
            x = start + col * step
            res = bmesh.ops.create_cone(
                bm_c,
                cap_ends=True,
                cap_tris=False,
                segments=16,
                radius1=r,
                radius2=r,
                depth=0.20,
            )
            bmesh.ops.translate(bm_c, verts=res["verts"], vec=(x, y, 0.03))
    me_c = bpy.data.meshes.new("_cutters")
    bm_c.to_mesh(me_c)
    bm_c.free()
    cutters = bpy.data.objects.new("_cutters", me_c)
    bpy.context.scene.collection.objects.link(cutters)

    # 3. Boolean DIFFERENCE (MANIFOLD in Blender 5.3, EXACT fallback)
    mod = panel.modifiers.new(name="Bool", type="BOOLEAN")
    mod.operation = "DIFFERENCE"
    mod.object = cutters
    solver = "DEFAULT"
    for solver_name in ("MANIFOLD", "EXACT"):
        try:
            mod.solver = solver_name
            solver = solver_name
            break
        except TypeError:
            continue
    bpy.context.view_layer.objects.active = panel
    bpy.ops.object.modifier_apply(modifier=mod.name)
    bpy.data.objects.remove(cutters, do_unlink=True)

    panel.select_set(True)
    if hasattr(bpy.ops.object, "shade_smooth_by_angle"):
        bpy.ops.object.shade_smooth_by_angle(angle=math.radians(35.0))
    else:
        bpy.ops.object.shade_smooth()
    assign_mat(panel, make_pbr_mat("brushed_copper_gold", (0.86, 0.64, 0.34), metallic=0.93, roughness=0.22))

    glb_path = os.path.join(out_dir, f"r3_blender_{n_holes}.glb")
    stl_path = os.path.join(out_dir, f"r3_blender_{n_holes}.stl")
    bpy.ops.export_scene.gltf(filepath=glb_path, export_format="GLB", export_apply=True)
    if hasattr(bpy.ops.wm, "stl_export"):
        bpy.ops.wm.stl_export(filepath=stl_path)
    else:
        bpy.ops.export_mesh.stl(filepath=stl_path)
    return solver


def main():
    out_dir, grid, warm_iters = parse_args()
    times_ms = []
    solver = "UNKNOWN"
    for i in range(warm_iters):
        t0 = time.perf_counter()
        solver = build_and_export(out_dir, grid)
        dt_ms = (time.perf_counter() - t0) * 1000.0
        times_ms.append(dt_ms)
        print(f"INTERNAL_ITER|{i}|{dt_ms:.2f}|grid={grid}|holes={grid*grid}|solver={solver}", flush=True)
    if times_ms:
        print(f"INTERNAL_MEDIAN_MS|{sorted(times_ms)[len(times_ms)//2]:.2f}", flush=True)


if __name__ == "__main__":
    main()
