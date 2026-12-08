"""Ep07 · Round 1 (Precision CAD) — CNC aerospace flange in Blender 5.3 (headless bpy).

Usage:
  blender -b -P r1_blender.py -- <out_dir> [--warm-iters N]
Exports:
  <out_dir>/r1_blender.glb
  <out_dir>/r1_blender.stl
Also prints internal build+export timing to measure both cold-start and warm-start.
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
    warm_iters = 1
    if "--warm-iters" in argv:
        warm_iters = int(argv[argv.index("--warm-iters") + 1])
    return out_dir, warm_iters


def srgb_to_linear(c):
    return tuple(((x / 12.92) if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4) for x in c[:3]) + (1.0,)


def make_pbr_mat(name, srgb, metallic=0.92, roughness=0.22):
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


def add_beveled_cyl(name, radius, height, z0, segs=64, top_bw=0.0, top_seg=3, bot_bw=0.0, bot_seg=2):
    """Creates a cylinder with base at z=z0 and selective bevels on top_rim and bottom_rim."""
    bm = bmesh.new()
    bmesh.ops.create_cone(
        bm,
        cap_ends=True,
        cap_tris=False,
        segments=segs,
        radius1=radius,
        radius2=radius,
        depth=height,
    )
    bmesh.ops.translate(bm, verts=bm.verts, vec=(0.0, 0.0, z0 + height * 0.5))
    z_top = z0 + height
    z_bot = z0
    if top_bw > 0.0:
        top_edges = [e for e in bm.edges if all(abs(v.co.z - z_top) < 1e-5 for v in e.verts)]
        bmesh.ops.bevel(
            bm,
            geom=top_edges,
            offset=top_bw,
            segments=top_seg,
            affect="EDGES",
            clamp_overlap=True,
        )
    if bot_bw > 0.0:
        bot_edges = [e for e in bm.edges if all(abs(v.co.z - z_bot) < 1e-5 for v in e.verts)]
        bmesh.ops.bevel(
            bm,
            geom=bot_edges,
            offset=bot_bw,
            segments=bot_seg,
            affect="EDGES",
            clamp_overlap=True,
        )
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def apply_bool(target, cutter, operation="DIFFERENCE"):
    mod = target.modifiers.new(name="Bool", type="BOOLEAN")
    mod.operation = operation
    mod.object = cutter
    used_solver = "DEFAULT"
    for solver_name in ("MANIFOLD", "EXACT"):
        try:
            mod.solver = solver_name
            used_solver = solver_name
            break
        except TypeError:
            continue
    bpy.context.view_layer.objects.active = target
    bpy.ops.object.modifier_apply(modifier=mod.name)
    bpy.data.objects.remove(cutter, do_unlink=True)
    return used_solver


def make_multi_cyl_cutter(name, radius, height, centers, segs=32):
    """Combines N disjoint cylinders into a single cutter mesh for one clean boolean pass."""
    bm = bmesh.new()
    for cx, cy, cz in centers:
        res = bmesh.ops.create_cone(
            bm,
            cap_ends=True,
            cap_tris=False,
            segments=segs,
            radius1=radius,
            radius2=radius,
            depth=height,
        )
        bmesh.ops.translate(bm, verts=res["verts"], vec=(cx, cy, cz))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def build_and_export(out_dir):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    os.makedirs(out_dir, exist_ok=True)

    # 1. Main flange disk (R=0.80, z=0..0.18) + central hub (R=0.44, z=0.04..0.34)
    flange = add_beveled_cyl("flange", 0.80, 0.18, z0=0.0, segs=64, top_bw=0.018, top_seg=3, bot_bw=0.012, bot_seg=2)
    hub = add_beveled_cyl("_hub", 0.44, 0.30, z0=0.04, segs=64, top_bw=0.018, top_seg=3)
    solver = apply_bool(flange, hub, "UNION")

    # 2. Through central bore (R=0.22)
    bore = add_beveled_cyl("_bore", 0.22, 0.44, z0=-0.05, segs=64)
    apply_bool(flange, bore, "DIFFERENCE")

    # 3. Keyway slot on the +X side of the central bore (0.11 x 0.08 x 0.42 centered at x=0.215 -> x=0.16..0.27)
    bm_k = bmesh.new()
    bmesh.ops.create_cube(bm_k, size=1.0)
    bmesh.ops.scale(bm_k, verts=bm_k.verts, vec=(0.11, 0.08, 0.42))
    bmesh.ops.translate(bm_k, verts=bm_k.verts, vec=(0.215, 0.0, 0.17))
    me_k = bpy.data.meshes.new("_keyway")
    bm_k.to_mesh(me_k)
    bm_k.free()
    keyway = bpy.data.objects.new("_keyway", me_k)
    bpy.context.scene.collection.objects.link(keyway)
    apply_bool(flange, keyway, "DIFFERENCE")

    # 4. Top hub counterbore (R=0.30, z=0.29..0.37 — clean margin over keyway)
    hub_cb = add_beveled_cyl("_hub_cb", 0.30, 0.08, z0=0.29, segs=64)
    apply_bool(flange, hub_cb, "DIFFERENCE")

    # 5. 8 through bolt holes on PCD R=0.62 (r=0.065) + 8 top counterbores (r=0.105, z=0.135..0.20)
    pcd = 0.62
    bolt_pts = [(pcd * math.cos(2.0 * math.pi * i / 8), pcd * math.sin(2.0 * math.pi * i / 8), 0.09) for i in range(8)]
    cb_pts = [(pcd * math.cos(2.0 * math.pi * i / 8), pcd * math.sin(2.0 * math.pi * i / 8), 0.1675) for i in range(8)]

    bolts = make_multi_cyl_cutter("_bolts", 0.065, 0.26, bolt_pts, segs=32)
    apply_bool(flange, bolts, "DIFFERENCE")

    cbs = make_multi_cyl_cutter("_cbs", 0.105, 0.065, cb_pts, segs=32)
    apply_bool(flange, cbs, "DIFFERENCE")

    # Smooth shading with sharp-edge control by angle
    bpy.context.view_layer.objects.active = flange
    flange.select_set(True)
    bpy.ops.object.shade_smooth_by_angle(angle=math.radians(35.0)) if hasattr(bpy.ops.object, "shade_smooth_by_angle") else bpy.ops.object.shade_smooth()

    mat = make_pbr_mat("cnc_titanium", (0.56, 0.68, 0.84), metallic=0.92, roughness=0.22)
    assign_mat(flange, mat)

    glb_path = os.path.join(out_dir, "r1_blender.glb")
    stl_path = os.path.join(out_dir, "r1_blender.stl")
    bpy.ops.export_scene.gltf(filepath=glb_path, export_format="GLB", export_apply=True)
    if hasattr(bpy.ops.wm, "stl_export"):
        bpy.ops.wm.stl_export(filepath=stl_path)
    else:
        bpy.ops.export_mesh.stl(filepath=stl_path)
    return solver


def main():
    out_dir, warm_iters = parse_args()
    times_ms = []
    solver = "UNKNOWN"
    for i in range(warm_iters):
        t0 = time.perf_counter()
        solver = build_and_export(out_dir)
        dt_ms = (time.perf_counter() - t0) * 1000.0
        times_ms.append(dt_ms)
        print(f"INTERNAL_ITER|{i}|{dt_ms:.2f}|solver={solver}", flush=True)
    if times_ms:
        print(f"INTERNAL_MEDIAN_MS|{sorted(times_ms)[len(times_ms)//2]:.2f}", flush=True)


if __name__ == "__main__":
    main()
