"""Ep07 · Round 4 (Creative/Organic Hero Prop) — Imperial Royal Crown in Blender 5.3.

Same brief and identical scale as r4_sculta.sculta (base radius ~0.70 m, height ~1.17 m, z0=0):
  - Continuous flared gothic wall with 8 carved ogival points and rolled rim along the profile
  - Double-spiral gold filigree organically wrapped along the band and points + fine granulation
  - 8 main emerald/step-cut gems (translucent rubies and sapphires, IOR 1.77) in beaded bezels
  - 8 upper gems + 8 ivory pearls with clearcoat + 8 turned fleuron finials
  - 4 fluted imperial arches with graduated pearl rows, orb (monde), and flared cross pattee
  - Inner crimson velvet cap draped in 8 soft folds with Sheen shader + textile micro-bump
  - Procedural Cycles shaders: hammered/satin gold (Noise -> Bump + Roughness MapRange), polished gold, velvet, gems

Usage:
  blender -b -P r4_blender.py -- <out_dir> [--warm-iters N]
Exports:
  <out_dir>/r4_blender.glb   (for file-size/mesh parity measurement)
  <out_dir>/r4_blender.stl   (for STL measurement)
  <out_dir>/r4_blender.blend (preserves native Cycles procedural shaders for rendering)
"""
import bpy
import math
import os
import sys
import time
import numpy as np


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    out_dir = argv[0] if argv and not argv[0].startswith("--") else "."
    warm_iters = 1
    if "--warm-iters" in argv:
        warm_iters = int(argv[argv.index("--warm-iters") + 1])
    return out_dir, warm_iters


def hex_to_linear(h):
    c = [int(h[i:i + 2], 16) / 255.0 for i in (1, 3, 5)]
    return tuple(((x / 12.92) if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4) for x in c) + (1.0,)


def make_mat(name, hex_col, **kwargs):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = hex_to_linear(hex_col)
    for k, v in kwargs.items():
        sock_name = k.replace("_", " ")
        if sock_name in bsdf.inputs:
            bsdf.inputs[sock_name].default_value = v
    return m


def add_procedural_bump(m, scale, strength, dist=0.008, detail=4.0, rough_range=None):
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    geom = nt.nodes.new("ShaderNodeNewGeometry")
    noise = nt.nodes.new("ShaderNodeTexNoise")
    bump = nt.nodes.new("ShaderNodeBump")
    noise.inputs["Scale"].default_value = scale
    noise.inputs["Detail"].default_value = detail
    bump.inputs["Strength"].default_value = strength
    bump.inputs["Distance"].default_value = dist
    nt.links.new(geom.outputs["Position"], noise.inputs["Vector"])
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    if rough_range is not None:
        mr = nt.nodes.new("ShaderNodeMapRange")
        mr.inputs["To Min"].default_value = rough_range[0]
        mr.inputs["To Max"].default_value = rough_range[1]
        nt.links.new(noise.outputs["Fac"], mr.inputs["Value"])
        nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])
    return m


def fill_mesh(me, verts, quads, smooth=True):
    verts = np.asarray(verts, dtype=np.float32).reshape(-1, 3)
    quads = np.asarray(quads, dtype=np.int32).reshape(-1, 4)
    me.clear_geometry()
    me.vertices.add(len(verts))
    me.vertices.foreach_set("co", verts.ravel())
    is_tri = quads[:, 2] == quads[:, 3]
    counts = np.where(is_tri, 3, 4)
    keep = np.ones(quads.shape, dtype=bool)
    keep[:, 3] = ~is_tri
    me.loops.add(int(counts.sum()))
    me.loops.foreach_set("vertex_index", quads[keep].astype(np.int32))
    me.polygons.add(len(quads))
    me.polygons.foreach_set("loop_start", np.concatenate([[0], np.cumsum(counts)[:-1]]).astype(np.int32))
    me.polygons.foreach_set("use_smooth", np.full(len(quads), smooth))
    me.update(calc_edges=True)


def grid_quads(a, b, wrap_a=False, wrap_b=False):
    idx = np.arange(a * b, dtype=np.int32).reshape(a, b)
    if wrap_a:
        idx = np.vstack([idx, idx[:1]])
    if wrap_b:
        idx = np.hstack([idx, idx[:, :1]])
    return np.stack([idx[:-1, :-1], idx[1:, :-1], idx[1:, 1:], idx[:-1, 1:]], axis=-1).reshape(-1, 4)


def join_parts(parts):
    vs, qs = [], []
    offset = 0
    for v, q in parts:
        v = np.asarray(v, dtype=np.float32).reshape(-1, 3)
        q = np.asarray(q, dtype=np.int32).reshape(-1, 4)
        vs.append(v)
        qs.append(q + offset)
        offset += len(v)
    return np.concatenate(vs, axis=0), np.concatenate(qs, axis=0)


def make_obj(name, verts, quads, mat, smooth=True):
    me = bpy.data.meshes.new(name)
    fill_mesh(me, verts, quads, smooth=smooth)
    me.materials.append(mat)
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def make_tube(pts, rad, k=10, closed=False):
    """Sweeps a watertight circular cross-section along a 3D curve using parallel transport (capped if open)."""
    p = np.asarray(pts, dtype=np.float64)
    n = len(p)
    r = np.broadcast_to(np.asarray(rad, dtype=np.float64), (n,))
    if closed:
        t = np.roll(p, -1, axis=0) - np.roll(p, 1, axis=0)
    else:
        t = np.gradient(p, axis=0)
    t /= np.linalg.norm(t, axis=1, keepdims=True) + 1e-12
    ref = np.array([0.0, 0.0, 1.0]) if abs(t[0, 2]) < 0.9 else np.array([1.0, 0.0, 0.0])
    u = np.cross(t[0], ref)
    u /= np.linalg.norm(u) + 1e-12
    a = np.empty((n, 3), dtype=np.float64)
    for i in range(n):
        u = u - t[i] * float(u @ t[i])
        u /= np.linalg.norm(u) + 1e-12
        a[i] = u
    if closed:
        v_end = u - t[0] * float(u @ t[0])
        ang = math.atan2(float(np.cross(v_end, a[0]) @ t[0]), float(v_end @ a[0]))
        w = ang * (np.arange(n) / n)[:, None]
        a = a * np.cos(w) + np.cross(t, a) * np.sin(w)
    b = np.cross(t, a)
    phi = np.arange(k) / k * math.tau
    ring = np.cos(phi)[None, :, None] * a[:, None, :] + np.sin(phi)[None, :, None] * b[:, None, :]
    verts = (p[:, None, :] + r[:, None, None] * ring).reshape(-1, 3)
    quads = grid_quads(n, k, closed, True)[:, ::-1]
    if not closed:
        # Cap both ends with center poles to guarantee a 100% watertight mesh
        c0_idx = len(verts)
        c1_idx = len(verts) + 1
        verts = np.vstack([verts, p[0:1], p[-1:]])
        cap0 = np.array([[c0_idx, (j + 1) % k, j, j] for j in range(k)], dtype=np.int32)
        base1 = (n - 1) * k
        cap1 = np.array([[c1_idx, base1 + j, base1 + (j + 1) % k, base1 + (j + 1) % k] for j in range(k)], dtype=np.int32)
        quads = np.vstack([quads, cap0, cap1])
    return verts, quads


def make_ball(center, radius, segs=16, squash=(1.0, 1.0, 1.0)):
    """Closed watertight UV sphere without duplicate degenerate vertices at the poles."""
    rings = max(4, segs // 2)
    u = np.linspace(0.0, math.pi, rings + 1)[1:-1]
    phi = np.arange(segs) / segs * math.tau
    sq = np.asarray(squash, dtype=np.float64) * radius
    c = np.asarray(center, dtype=np.float64)
    mid = np.stack([
        np.sin(u)[:, None] * np.cos(phi),
        np.sin(u)[:, None] * np.sin(phi),
        np.cos(u)[:, None] * np.ones(segs),
    ], axis=-1).reshape(-1, 3) * sq + c
    top_p = np.array([[0.0, 0.0, 1.0]]) * sq + c
    bot_p = np.array([[0.0, 0.0, -1.0]]) * sq + c
    verts = np.vstack([top_p, mid, bot_p])
    quads = []
    # Top cap
    for j in range(segs):
        nj = (j + 1) % segs
        quads.append([0, 1 + j, 1 + nj, 1 + nj])
    # Middle bands
    nr = len(u)
    for r_i in range(nr - 1):
        row0 = 1 + r_i * segs
        row1 = 1 + (r_i + 1) * segs
        for j in range(segs):
            nj = (j + 1) % segs
            quads.append([row0 + j, row1 + j, row1 + nj, row0 + nj])
    # Bottom cap
    bot_idx = len(verts) - 1
    last_row = 1 + (nr - 1) * segs
    for j in range(segs):
        nj = (j + 1) % segs
        quads.append([last_row + j, bot_idx, last_row + nj, last_row + nj])
    return verts, np.asarray(quads, dtype=np.int32)


def make_revolve_closed_poles(profile, segs=36, offset=(0.0, 0.0, 0.0)):
    """Revolves an (r, z) profile starting and ending on the r=0 axis, yielding a closed watertight solid."""
    pts = [(float(r), float(z)) for r, z in profile]
    ox, oy, oz = offset
    phi = np.arange(segs) / segs * math.tau
    cos_p, sin_p = np.cos(phi), np.sin(phi)
    verts = [[ox, oy, oz + pts[0][1]]]
    mid_pts = pts[1:-1]
    for r, z in mid_pts:
        for cp, sp in zip(cos_p, sin_p):
            verts.append([ox + r * cp, oy + r * sp, oz + z])
    verts.append([ox, oy, oz + pts[-1][1]])
    verts = np.asarray(verts, dtype=np.float64)
    quads = []
    # Start pole -> first ring
    for j in range(segs):
        nj = (j + 1) % segs
        quads.append([0, 1 + nj, 1 + j, 1 + j])
    nr = len(mid_pts)
    for i in range(nr - 1):
        r0 = 1 + i * segs
        r1 = 1 + (i + 1) * segs
        for j in range(segs):
            nj = (j + 1) % segs
            quads.append([r0 + j, r0 + nj, r1 + nj, r1 + j])
    top_idx = len(verts) - 1
    last_r = 1 + (nr - 1) * segs
    for j in range(segs):
        nj = (j + 1) % segs
        quads.append([last_r + j, last_r + nj, top_idx, top_idx])
    return verts, np.asarray(quads, dtype=np.int32)


def build_and_export(out_dir):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    os.makedirs(out_dir, exist_ok=True)
    tau = math.tau

    # --- Procedural Cycles materials ---
    m_gold_polished = add_procedural_bump(
        make_mat("gold_polished", "#F5C04C", Metallic=1.0, Roughness=0.15, Coat_Weight=0.25),
        scale=14.0, strength=0.03, dist=0.004, detail=4.0, rough_range=(0.10, 0.22),
    )
    m_gold_hammered = add_procedural_bump(
        make_mat("gold_hammered", "#DC9B2E", Metallic=1.0, Roughness=0.32),
        scale=48.0, strength=0.18, dist=0.004, detail=5.0, rough_range=(0.24, 0.42),
    )
    m_velvet = add_procedural_bump(
        make_mat("crimson_velvet", "#5B0510", Metallic=0.0, Roughness=0.88, Sheen_Weight=0.85, Sheen_Roughness=0.32),
        scale=110.0, strength=0.28, dist=0.003, detail=4.0,
    )
    bsdf_v = m_velvet.node_tree.nodes["Principled BSDF"]
    if "Sheen Tint" in bsdf_v.inputs:
        bsdf_v.inputs["Sheen Tint"].default_value = hex_to_linear("#FF5A6E")

    m_ruby = make_mat("ruby", "#DF102A", Metallic=0.12, Roughness=0.04, Transmission_Weight=0.72, IOR=1.77, Coat_Weight=0.6, Coat_Roughness=0.02)
    m_sapphire = make_mat("sapphire", "#1644EC", Metallic=0.12, Roughness=0.04, Transmission_Weight=0.72, IOR=1.77, Coat_Weight=0.6, Coat_Roughness=0.02)
    m_pearl = make_mat("ivory_pearl", "#F8F0E5", Metallic=0.04, Roughness=0.14, Coat_Weight=0.85, Coat_Roughness=0.04, Sheen_Weight=0.25)

    # --- Crown silhouette parameters (identical scale to r4_sculta: R_base=0.70, PEAK=0.76, H_tot~1.17) ---
    NP = 8
    SEC = tau / NP
    BAND = 0.34
    PEAK = 0.76
    T0 = -math.pi / 2.0

    def rad_at(z):
        return 0.695 + 0.145 * np.clip(z, 0.0, 1.5) ** 1.45

    def top_height(th):
        f = np.abs((th / SEC + 0.5) % 1.0 - 0.5) * 2.0
        return 0.36 + (PEAK - 0.36) * (1.0 - f) ** 1.45

    def surf_pt(th, z, out=0.0):
        r = rad_at(z) + out
        return np.stack(np.broadcast_arrays(r * np.cos(th), r * np.sin(th), z), axis=-1)

    # 1. Continuous 8-point flared gothic wall (double-sided, thickness 0.032, fully closed)
    n_th = 480
    n_s = 28
    th = np.arange(n_th) / n_th * tau
    s = np.linspace(0.0, 1.0, n_s)
    tp = top_height(th)[:, None]
    outer = surf_pt(th[:, None] + T0, tp * s, 0.016)
    inner = surf_pt(th[:, None] + T0, tp * s[::-1], -0.016)
    wall_v = np.concatenate([outer, inner], axis=1)
    make_obj("crown_wall", wall_v, grid_quads(n_th, 2 * n_s, True, True), m_gold_hammered, smooth=True)

    polished_parts = []
    filigree_parts = []
    pearl_parts = []
    ruby_parts = []
    sapphire_parts = []

    # 2. Rolled top rim along the entire gothic profile + 4 circular moldings on the band
    polished_parts.append(make_tube(surf_pt(th + T0, top_height(th), 0.0), 0.016, k=10, closed=True))
    c_th = np.arange(180) / 180.0 * tau
    for z_ring, r_tube in ((0.022, 0.026), (0.068, 0.012), (BAND - 0.048, 0.012), (BAND - 0.010, 0.019)):
        polished_parts.append(make_tube(surf_pt(c_th + T0, np.full(180, z_ring), 0.016), r_tube, k=10, closed=True))

    # Double row of fine granulation (gold beads)
    for z_b, r_b, n_b in ((0.045, 0.013, 128), (BAND - 0.029, 0.011, 144)):
        for a in np.arange(n_b) / n_b * tau:
            filigree_parts.append(make_ball(surf_pt(a + T0, z_b, 0.020), r_b, segs=8))

    # Beads along the inside of the ogival profile
    e_pts = surf_pt(th + T0, top_height(th), 0.018)
    arc_len = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(e_pts, axis=0), axis=1))])
    in_pts = surf_pt(th + T0, np.maximum(top_height(th) - 0.036, 0.30), 0.017)
    for dist in np.arange(0.0, arc_len[-1], 0.034):
        idx = int(np.searchsorted(arc_len, dist))
        if idx < len(th) and top_height(th[idx]) < PEAK - 0.06:
            filigree_parts.append(make_ball(in_pts[idx], 0.0085, segs=8))

    # 3. Helper functions for spiral filigree, bezel-set step-cut gems, and fleuron finials
    def wire_on_crown(tc, u, v, r_w=0.0078):
        return make_tube(surf_pt(T0 + tc + np.asarray(u) / 0.72, np.asarray(v), 0.020), r_w, k=8, closed=False)

    def spiral_2d(cx, cy, r0, a0, turns, sgn, n=42):
        t = np.linspace(0.0, 1.0, n)
        a = a0 + sgn * t * turns * tau
        rr = r0 * (1.0 - t) ** 0.8 + 0.005
        return cx + rr * np.cos(a), cy + rr * np.sin(a)

    def add_gem(tc, z_g, w_g, h_g, target_list, n_sides=8, depth=0.048):
        a = np.arange(n_sides) / n_sides * tau
        # Closed step-cut gem solid with rear base + faceted pavilion/table
        rings = [
            (0.95, -0.008, 0.0),
            (1.00, 0.014, 0.0),
            (0.88, 0.014 + depth * 0.45, 0.5),
            (0.60, 0.014 + depth * 0.88, 0.0),
        ]
        ring_verts = []
        for k_s, off_r, ph in rings:
            ring_verts.append(surf_pt(T0 + tc + w_g * k_s * np.cos(a + ph * tau / n_sides) / rad_at(z_g),
                                      z_g + h_g * k_s * np.sin(a + ph * tau / n_sides), off_r))
        p_back = surf_pt(T0 + tc, z_g, -0.010).reshape(1, 3)
        p_front = surf_pt(T0 + tc, z_g, 0.014 + depth * 0.92).reshape(1, 3)
        v_all = np.vstack([p_back] + ring_verts + [p_front])
        qs = []
        for j in range(n_sides):
            nj = (j + 1) % n_sides
            qs.append([0, 1 + nj, 1 + j, 1 + j])
        for ri in range(len(rings) - 1):
            r0 = 1 + ri * n_sides
            r1 = 1 + (ri + 1) * n_sides
            for j in range(n_sides):
                nj = (j + 1) % n_sides
                qs.append([r0 + j, r0 + nj, r1 + nj, r1 + j])
        pf_idx = len(v_all) - 1
        last_r = 1 + (len(rings) - 1) * n_sides
        for j in range(n_sides):
            nj = (j + 1) % n_sides
            qs.append([last_r + j, last_r + nj, pf_idx, pf_idx])
        target_list.append((v_all, np.asarray(qs, dtype=np.int32)))

        # Gold bezel + beaded halo
        a_bz = np.arange(32) / 32.0 * tau
        polished_parts.append(make_tube(
            surf_pt(T0 + tc + w_g * 1.06 * np.cos(a_bz) / rad_at(z_g), z_g + h_g * 1.06 * np.sin(a_bz), 0.022),
            0.012, k=8, closed=True,
        ))
        a_hl = np.arange(20) / 20.0 * tau
        for ang in a_hl:
            filigree_parts.append(make_ball(
                surf_pt(T0 + tc + w_g * 1.30 * math.cos(ang) / rad_at(z_g), z_g + h_g * 1.30 * math.sin(ang), 0.017),
                0.0072, segs=8,
            ))

    finial_prof = [
        (0.0, -0.025), (0.032, -0.025), (0.038, -0.010), (0.028, 0.002),
        (0.048, 0.012), (0.052, 0.024), (0.034, 0.034), (0.062, 0.062),
        (0.068, 0.088), (0.054, 0.116), (0.024, 0.156), (0.007, 0.184), (0.0, 0.192),
    ]

    for j in range(NP):
        tc = j * SEC
        # Alternating main ruby / sapphire gem
        add_gem(tc, 0.175, 0.072, 0.058, ruby_parts if (j % 2 == 0) else sapphire_parts, n_sides=8, depth=0.048)
        # Upper gem on the point (opposite color)
        add_gem(tc, 0.495, 0.034, 0.044, sapphire_parts if (j % 2 == 0) else ruby_parts, n_sides=8, depth=0.032)
        # Pearl above the upper gem
        pearl_parts.append(make_ball(surf_pt(T0 + tc, 0.615, 0.025), 0.020, segs=14))
        # Intermediate pearl on the band with gold ring
        pearl_parts.append(make_ball(surf_pt(T0 + tc + SEC * 0.5, 0.175, 0.034), 0.034, segs=16))
        a_pr = np.arange(24) / 24.0 * tau
        polished_parts.append(make_tube(
            surf_pt(T0 + tc + SEC * 0.5 + 0.042 * np.cos(a_pr) / 0.72, 0.175 + 0.042 * np.sin(a_pr), 0.019),
            0.0085, k=8, closed=True,
        ))
        # Symmetrical filigree curls around each gem and on the crest
        for sx in (1.0, -1.0):
            for cx, cy, r0, a0, tn, sg, w_r in (
                (0.160, 0.210, 0.034, math.pi * 1.1, 1.7, -1.0, 0.0072),
                (0.160, 0.140, 0.028, math.pi * 0.9, 1.6, 1.0, 0.0068),
                (0.082, 0.420, 0.044, math.pi * 1.5, 1.8, 1.0, 0.0080),
            ):
                u, v = spiral_2d(cx, cy, r0, a0 if sx > 0 else math.pi - a0, tn, sg * sx)
                u = (u - cx) + cx * sx
                filigree_parts.append(wire_on_crown(tc, u, v, np.linspace(w_r, w_r * 0.65, len(u))))
                filigree_parts.append(make_ball(surf_pt(T0 + tc + u[-1] / 0.72, v[-1], 0.020), w_r * 1.45, segs=8))
        # Turned fleuron finial on each point
        tip_c = surf_pt(T0 + tc, PEAK, 0.0)
        polished_parts.append(make_revolve_closed_poles(finial_prof, segs=28, offset=tuple(tip_c)))

    # 4. Four fluted imperial arches with graduated pearls + orb (monde) + flared cross pattee
    for k in range(4):
        ang = T0 + k * (tau / 4.0)
        ca, sa = math.cos(ang), math.sin(ang)
        t_arc = np.linspace(0.03, 0.94, 48)
        # Imperial double-curved bell profile (subtle inflection near the summit)
        rr_arc = 0.735 * np.cos(t_arc * math.pi * 0.5)
        zz_arc = 0.34 + 0.58 * np.sin(t_arc * math.pi * 0.5) + 0.03 * np.sin(t_arc * math.pi)
        arch_pts = np.stack([rr_arc * ca, rr_arc * sa, zz_arc], axis=-1)
        polished_parts.append(make_tube(arch_pts, np.linspace(0.026, 0.020, len(t_arc)), k=12, closed=False))
        # Beaded pearl line along each arch
        for tp_i in np.linspace(0.12, 0.84, 9):
            rp = 0.735 * math.cos(tp_i * math.pi * 0.5)
            zp = 0.34 + 0.58 * math.sin(tp_i * math.pi * 0.5) + 0.03 * np.sin(tp_i * math.pi)
            pearl_parts.append(make_ball((rp * ca, rp * sa, zp + 0.025), 0.019 - 0.004 * tp_i, segs=12))

    # Orb (monde) at z=0.935 with equatorial band
    orb_z = 0.935
    polished_parts.append(make_ball((0.0, 0.0, orb_z), 0.095, segs=28))
    c_orb = np.arange(64) / 64.0 * tau
    filigree_parts.append(make_tube(np.stack([0.098 * np.cos(c_orb), 0.098 * np.sin(c_orb), np.full(64, orb_z)], axis=-1), 0.011, k=8, closed=True))
    # Flared cross pattee (z = 1.02 .. 1.18)
    cross_prof_v = np.array([
        [0.0, 0.0, 1.015], [0.0, 0.0, 1.06], [0.0, 0.0, 1.115], [0.0, 0.0, 1.175],
    ])
    polished_parts.append(make_tube(cross_prof_v, [0.022, 0.015, 0.018, 0.028], k=8, closed=False))
    cross_prof_h = np.array([
        [-0.068, 0.0, 1.115], [-0.025, 0.0, 1.115], [0.025, 0.0, 1.115], [0.068, 0.0, 1.115],
    ])
    polished_parts.append(make_tube(cross_prof_h, [0.026, 0.015, 0.015, 0.026], k=8, closed=False))
    ruby_parts.append(make_ball((0.0, -0.022, 1.115), 0.016, segs=12))

    make_obj("gold_trim", *join_parts(polished_parts), m_gold_polished, smooth=True)
    make_obj("gold_filigree", *join_parts(filigree_parts), m_gold_polished, smooth=True)
    make_obj("pearls", *join_parts(pearl_parts), m_pearl, smooth=True)
    make_obj("rubies", *join_parts(ruby_parts), m_ruby, smooth=False)
    make_obj("sapphires", *join_parts(sapphire_parts), m_sapphire, smooth=False)

    # 5. Inner crimson velvet cap draped in 8 soft folds (closed solid with flat base at z=0.31)
    nr_v = 36
    nf_v = 192
    r_lin = np.linspace(0.0, 1.0, nr_v)[1:]
    f_v = np.arange(nf_v) / nf_v * tau
    fold = np.abs(np.sin(f_v * NP * 0.5 + math.pi * 0.5)) ** 0.65
    z_top_v = 0.325 + (0.275 + 0.055 * fold[None, :] * (np.sin(r_lin[:, None] * math.pi) ** 0.8)) * (np.cos((r_lin[:, None] ** 1.32) * math.pi * 0.5) ** 1.65)
    top_rings = np.stack([
        0.675 * r_lin[:, None] * np.cos(f_v[None, :] + T0),
        0.675 * r_lin[:, None] * np.sin(f_v[None, :] + T0),
        z_top_v,
    ], axis=-1).reshape(-1, 3)
    p_apex = np.array([[0.0, 0.0, 0.325 + 0.275]])
    p_base = np.array([[0.0, 0.0, 0.310]])
    v_vel = np.vstack([p_apex, top_rings, p_base])
    q_vel = []
    # Apex -> first ring
    for j in range(nf_v):
        nj = (j + 1) % nf_v
        q_vel.append([0, 1 + j, 1 + nj, 1 + nj])
    # Intermediate rings
    n_rings = len(r_lin)
    for ri in range(n_rings - 1):
        r0 = 1 + ri * nf_v
        r1 = 1 + (ri + 1) * nf_v
        for j in range(nf_v):
            nj = (j + 1) % nf_v
            q_vel.append([r0 + j, r1 + j, r1 + nj, r0 + nj])
    # Flat base cap at z=0.31 (watertight)
    b_idx = len(v_vel) - 1
    last_rv = 1 + (n_rings - 1) * nf_v
    for j in range(nf_v):
        nj = (j + 1) % nf_v
        q_vel.append([last_rv + j, b_idx, last_rv + nj, last_rv + nj])
    make_obj("velvet_cap", v_vel, np.asarray(q_vel, dtype=np.int32), m_velvet, smooth=True)

    # Export .glb, .stl, and .blend (.blend preserves native Cycles procedural shaders)
    glb_path = os.path.join(out_dir, "r4_blender.glb")
    stl_path = os.path.join(out_dir, "r4_blender.stl")
    blend_path = os.path.join(out_dir, "r4_blender.blend")
    bpy.ops.export_scene.gltf(filepath=glb_path, export_format="GLB", export_apply=True)
    if hasattr(bpy.ops.wm, "stl_export"):
        bpy.ops.wm.stl_export(filepath=stl_path)
    else:
        bpy.ops.export_mesh.stl(filepath=stl_path)
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)
    return "PROCEDURAL_CYCLES"


def main():
    out_dir, warm_iters = parse_args()
    times_ms = []
    for i in range(warm_iters):
        t0 = time.perf_counter()
        mode = build_and_export(out_dir)
        dt_ms = (time.perf_counter() - t0) * 1000.0
        times_ms.append(dt_ms)
        print(f"INTERNAL_ITER|{i}|{dt_ms:.2f}|mode={mode}", flush=True)
    if times_ms:
        print(f"INTERNAL_MEDIAN_MS|{sorted(times_ms)[len(times_ms)//2]:.2f}", flush=True)


if __name__ == "__main__":
    main()
