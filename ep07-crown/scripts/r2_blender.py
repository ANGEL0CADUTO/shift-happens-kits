"""Ep07 · Round 2 (Multi-Part Assembly) — Collision-free 4-part mechanical gearbox in Blender 5.3 (headless bpy).

Parts (matching r2_sculta.sculta 1:1, zero collisions across all 6 pairs):
  1. housing     — slate-blue anodized base with 4 mounting holes and 2 bearing collars
  2. drive_gear  — 16-tooth involute drive gear (m=0.04) + integrated shaft in brass/gold
  3. driven_gear — 20-tooth involute driven gear (m=0.04, +9° phase) + shaft in copper
  4. bridge_cap  — upper bearing bridge in polished chrome

Usage:
  blender -b -P r2_blender.py -- <out_dir> [--warm-iters N]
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


def make_pbr_mat(name, srgb, metallic=0.9, roughness=0.22):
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


def make_beveled_box(name, size, at=(0.0, 0.0, 0.0), z0=None, vert_bw=0.0, segs=4):
    sx, sy, sz = size
    cx, cy, cz = at
    if z0 is not None:
        cz = z0 + sz * 0.5
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, verts=bm.verts, vec=(sx, sy, sz))
    bmesh.ops.translate(bm, verts=bm.verts, vec=(cx, cy, cz))
    if vert_bw > 0.0:
        v_edges = [e for e in bm.edges if abs(e.verts[0].co.x - e.verts[1].co.x) < 1e-5 and abs(e.verts[0].co.y - e.verts[1].co.y) < 1e-5]
        bmesh.ops.bevel(bm, geom=v_edges, offset=vert_bw, segments=segs, affect="EDGES", clamp_overlap=True)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def make_beveled_cyl(name, r, h, at=(0.0, 0.0, 0.0), z0=None, segs=48, top_bw=0.0, top_seg=2):
    cx, cy, cz = at
    if z0 is not None:
        cz = z0 + h * 0.5
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segs, radius1=r, radius2=r, depth=h)
    bmesh.ops.translate(bm, verts=bm.verts, vec=(cx, cy, cz))
    if top_bw > 0.0:
        z_top = cz + h * 0.5
        t_edges = [e for e in bm.edges if all(abs(v.co.z - z_top) < 1e-5 for v in e.verts)]
        bmesh.ops.bevel(bm, geom=t_edges, offset=top_bw, segments=top_seg, affect="EDGES", clamp_overlap=True)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def make_multi_cyl(name, r, h, centers, segs=32):
    bm = bmesh.new()
    for cx, cy, cz in centers:
        res = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segs, radius1=r, radius2=r, depth=h)
        bmesh.ops.translate(bm, verts=res["verts"], vec=(cx, cy, cz))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def make_involute_gear(name, teeth, module, h, z0, x_pos, rot_deg=0.0, pressure_angle_deg=20.0):
    """Generates a solid cylindrical involute gear (tooth 0 on +X)."""
    z = float(teeth)
    rp = module * z * 0.5
    ra = rp + module
    rf = max(rp - 1.25 * module, 0.1 * rp)
    alpha = math.radians(pressure_angle_deg)
    rb = rp * math.cos(alpha)
    inv_p = math.tan(alpha) - alpha
    half_pitch = math.pi / z
    half_tooth = math.pi / (2.0 * z)

    def inv_at(r):
        if r <= rb:
            return 0.0
        phi = math.acos(max(-1.0, min(1.0, rb / r)))
        return math.tan(phi) - phi

    def half_ang(r):
        return max(0.008, min(half_pitch * 0.92, half_tooth + inv_p - inv_at(r)))

    r_start = max(rb, rf)
    n_flank = 5
    flank = []
    for j in range(n_flank):
        t = j / (n_flank - 1)
        r = r_start + t * (ra - r_start)
        flank.append((r, half_ang(r)))

    pts2d = []
    rot_rad = math.radians(rot_deg)
    for k in range(teeth):
        tc = 2.0 * math.pi * k / z + rot_rad
        # Root valley midpoint
        ang_v = tc - half_pitch
        pts2d.append((rf * math.cos(ang_v), rf * math.sin(ang_v)))
        if rf < rb - 1e-6:
            ang_r = tc - flank[0][1]
            pts2d.append((rf * math.cos(ang_r), rf * math.sin(ang_r)))
        # Rising flank
        for r, ha in flank:
            a = tc - ha
            pts2d.append((r * math.cos(a), r * math.sin(a)))
        # Falling flank
        for r, ha in reversed(flank):
            a = tc + ha
            pts2d.append((r * math.cos(a), r * math.sin(a)))
        if rf < rb - 1e-6:
            ang_r = tc + flank[0][1]
            pts2d.append((rf * math.cos(ang_r), rf * math.sin(ang_r)))

    bm = bmesh.new()
    bot_verts = [bm.verts.new((x_pos + px, py, z0)) for px, py in pts2d]
    top_verts = [bm.verts.new((x_pos + px, py, z0 + h)) for px, py in pts2d]
    n = len(pts2d)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((bot_verts[i], bot_verts[j], top_verts[j], top_verts[i]))
    bm.faces.new(list(reversed(bot_verts)))
    bm.faces.new(top_verts)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def shade_smooth_auto(obj, angle_deg=35.0):
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    if hasattr(bpy.ops.object, "shade_smooth_by_angle"):
        bpy.ops.object.shade_smooth_by_angle(angle=math.radians(angle_deg))
    else:
        bpy.ops.object.shade_smooth()
    obj.select_set(False)


def build_and_export(out_dir):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    os.makedirs(out_dir, exist_ok=True)

    x1, x2 = -0.363, 0.363
    mount_pts = [(-0.88, -0.42, 0.07), (-0.88, 0.42, 0.07), (0.88, -0.42, 0.07), (0.88, 0.42, 0.07)]

    # 1. Housing
    housing = make_beveled_box("housing", (2.04, 1.12, 0.14), z0=0.0, vert_bw=0.08, segs=4)
    c1 = make_beveled_cyl("_c1", 0.20, 0.14, at=(x1, 0.0, 0.15), segs=48, top_bw=0.012, top_seg=2)
    c2 = make_beveled_cyl("_c2", 0.20, 0.14, at=(x2, 0.0, 0.15), segs=48, top_bw=0.012, top_seg=2)
    solver = apply_bool(housing, c1, "UNION")
    apply_bool(housing, c2, "UNION")
    apply_bool(housing, make_multi_cyl("_bores", 0.105, 0.32, [(x1, 0.0, 0.12), (x2, 0.0, 0.12)], segs=48), "DIFFERENCE")
    apply_bool(housing, make_multi_cyl("_mholes", 0.055, 0.24, mount_pts, segs=24), "DIFFERENCE")
    shade_smooth_auto(housing)
    assign_mat(housing, make_pbr_mat("anodized_cobalt", (0.18, 0.26, 0.44), metallic=0.84, roughness=0.26))

    # 2. Drive gear (16T) + hub + shaft
    drive_gear = make_involute_gear("drive_gear", 16, 0.04, 0.22, z0=0.24, x_pos=x1, rot_deg=0.0)
    s1_hub = make_beveled_cyl("_s1_hub", 0.16, 0.25, at=(x1, 0.0, 0.0), z0=0.225, segs=48)
    s1 = make_beveled_cyl("_s1", 0.098, 0.60, at=(x1, 0.0, 0.0), z0=0.02, segs=48, top_bw=0.012, top_seg=2)
    apply_bool(drive_gear, s1_hub, "UNION")
    apply_bool(drive_gear, s1, "UNION")
    apply_bool(drive_gear, make_beveled_cyl("_s1_hole", 0.042, 0.70, at=(x1, 0.0, 0.32), segs=32), "DIFFERENCE")
    shade_smooth_auto(drive_gear)
    assign_mat(drive_gear, make_pbr_mat("brushed_brass", (0.91, 0.69, 0.26), metallic=0.95, roughness=0.20))

    # 3. Driven gear (20T, rot +9°) + hub + shaft
    driven_gear = make_involute_gear("driven_gear", 20, 0.04, 0.22, z0=0.24, x_pos=x2, rot_deg=9.0)
    s2_hub = make_beveled_cyl("_s2_hub", 0.17, 0.25, at=(x2, 0.0, 0.0), z0=0.225, segs=48)
    s2 = make_beveled_cyl("_s2", 0.098, 0.56, at=(x2, 0.0, 0.0), z0=0.02, segs=48, top_bw=0.012, top_seg=2)
    apply_bool(driven_gear, s2_hub, "UNION")
    apply_bool(driven_gear, s2, "UNION")
    apply_bool(driven_gear, make_beveled_cyl("_s2_hole", 0.042, 0.66, at=(x2, 0.0, 0.30), segs=32), "DIFFERENCE")
    shade_smooth_auto(driven_gear)
    assign_mat(driven_gear, make_pbr_mat("satin_copper", (0.85, 0.46, 0.25), metallic=0.92, roughness=0.22))

    # 4. Bridge cap
    bridge_cap = make_beveled_box("bridge_cap", (1.96, 0.40, 0.07), z0=0.48, vert_bw=0.05, segs=3)
    leg_l = make_beveled_box("_leg_l", (0.12, 0.30, 0.36), at=(-0.90, 0.0, 0.0), z0=0.145)
    leg_r = make_beveled_box("_leg_r", (0.12, 0.30, 0.36), at=(0.90, 0.0, 0.0), z0=0.145)
    b1 = make_beveled_cyl("_b1", 0.17, 0.09, at=(x1, 0.0, 0.0), z0=0.49, segs=48, top_bw=0.010, top_seg=2)
    b2 = make_beveled_cyl("_b2", 0.17, 0.09, at=(x2, 0.0, 0.0), z0=0.49, segs=48, top_bw=0.010, top_seg=2)
    for part in (leg_l, leg_r, b1, b2):
        apply_bool(bridge_cap, part, "UNION")
    apply_bool(bridge_cap, make_multi_cyl("_top_bores", 0.105, 0.20, [(x1, 0.0, 0.52), (x2, 0.0, 0.52)], segs=48), "DIFFERENCE")
    shade_smooth_auto(bridge_cap)
    assign_mat(bridge_cap, make_pbr_mat("polished_chrome", (0.82, 0.85, 0.90), metallic=0.96, roughness=0.14))

    glb_path = os.path.join(out_dir, "r2_blender.glb")
    stl_path = os.path.join(out_dir, "r2_blender.stl")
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
