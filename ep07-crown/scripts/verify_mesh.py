"""Independent, impartial mesh verification for any 3D (.glb) export in Blender 5.3.

Evaluates both Sculta and Blender exports using identical bmesh code:
  - mesh object / part count
  - total vertices, faces, and triangles
  - non-manifold edges, boundary edges (watertight = boundary==0 and non_manifold==0)
  - total volume and world-space bounding box
  - connected components and Euler genus (g = sum(1 - (V - E + F)/2) over closed shells -> counts through-holes)
  - (--check-collisions) pairwise collision check via BVHTree.overlap

Usage:
  blender -b -P verify_mesh.py -- <file.glb> [--check-collisions] [--eps 1e-5]
Prints one JSON line: VERIFY_JSON|{...}
"""
import bpy
import bmesh
import json
import sys
from collections import deque
from mathutils import Vector
from mathutils.bvhtree import BVHTree


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    glb_path = argv[0]
    check_col = "--check-collisions" in argv
    eps = 1e-4
    if "--eps" in argv:
        eps = float(argv[argv.index("--eps") + 1])
    return glb_path, check_col, eps


def count_components_and_genus(bm):
    """Counts connected vertex components and computes the Euler genus per closed component."""
    bm.verts.ensure_lookup_table()
    bm.edges.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    visited = set()
    comp_count = 0
    total_genus = 0
    for v in bm.verts:
        if v.index in visited:
            continue
        comp_count += 1
        c_verts = set()
        c_edges = set()
        c_faces = set()
        q = deque([v])
        visited.add(v.index)
        while q:
            cur = q.popleft()
            c_verts.add(cur.index)
            for e in cur.link_edges:
                c_edges.add(e.index)
                other = e.other_vert(cur)
                if other.index not in visited:
                    visited.add(other.index)
                    q.append(other)
            for f in cur.link_faces:
                c_faces.add(f.index)
        chi = len(c_verts) - len(c_edges) + len(c_faces)
        # For a closed orientable surface: chi = 2 - 2g => g = (2 - chi) / 2
        if (2 - chi) % 2 == 0 and chi <= 2:
            total_genus += (2 - chi) // 2
    return comp_count, total_genus


def main():
    glb_path, check_col, eps = parse_args()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=glb_path)
    bpy.context.view_layer.update()

    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    total_verts = 0
    total_faces = 0
    total_tris = 0
    total_nm = 0
    total_boundary = 0
    total_vol = 0.0
    total_comps = 0
    total_genus = 0
    bb_min = [1e18, 1e18, 1e18]
    bb_max = [-1e18, -1e18, -1e18]
    part_stats = []
    bvh_list = []

    depsgraph = bpy.context.evaluated_depsgraph_get()
    for o in meshes:
        ev = o.evaluated_get(depsgraph)
        me = ev.to_mesh()
        bm = bmesh.new()
        bm.from_mesh(me)
        bm.transform(o.matrix_world)
        # Weld duplicate vertices along exported glTF UV/normal seams for accurate topological analysis
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
        bm.edges.ensure_lookup_table()
        bm.faces.ensure_lookup_table()

        nv = len(bm.verts)
        nf = len(bm.faces)
        nt = sum(max(0, len(f.verts) - 2) for f in bm.faces)
        n_bound = sum(1 for e in bm.edges if len(e.link_faces) == 1)
        n_nm = sum(1 for e in bm.edges if len(e.link_faces) > 2)
        vol = abs(bm.calc_volume(signed=True))
        comps, genus = count_components_and_genus(bm)

        for v in bm.verts:
            for k in range(3):
                if v.co[k] < bb_min[k]:
                    bb_min[k] = v.co[k]
                if v.co[k] > bb_max[k]:
                    bb_max[k] = v.co[k]

        total_verts += nv
        total_faces += nf
        total_tris += nt
        total_boundary += n_bound
        total_nm += n_nm
        total_vol += vol
        total_comps += comps
        total_genus += genus

        part_stats.append({
            "name": o.name,
            "verts": nv,
            "faces": nf,
            "tris": nt,
            "boundary_edges": n_bound,
            "non_manifold_edges": n_nm,
            "watertight": (n_bound == 0 and n_nm == 0),
            "components": comps,
            "genus": genus,
            "volume": round(vol, 6),
        })

        if check_col:
            # Triangulate a copy for accurate BVHTree overlap checks
            bmesh.ops.triangulate(bm, faces=bm.faces[:])
            bvh = BVHTree.FromBMesh(bm, epsilon=0.0)
            bvh_list.append((o.name, bvh))

        bm.free()
        ev.to_mesh_clear()

    collisions = []
    if check_col and len(bvh_list) > 1:
        for i in range(len(bvh_list)):
            for j in range(i + 1, len(bvh_list)):
                na, ba = bvh_list[i]
                nb, bb = bvh_list[j]
                pairs = ba.overlap(bb)
                if pairs:
                    collisions.append({"a": na, "b": nb, "overlap_tri_pairs": len(pairs)})

    size = [round(bb_max[k] - bb_min[k], 5) for k in range(3)] if meshes else [0.0, 0.0, 0.0]
    report = {
        "file": glb_path,
        "parts_count": len(meshes),
        "verts": total_verts,
        "faces": total_faces,
        "tris": total_tris,
        "boundary_edges": total_boundary,
        "non_manifold_edges": total_nm,
        "watertight": (total_boundary == 0 and total_nm == 0 and total_faces > 0),
        "components": total_comps,
        "genus": total_genus,
        "volume": round(total_vol, 6),
        "bbox_min": [round(x, 5) for x in bb_min] if meshes else [0, 0, 0],
        "bbox_max": [round(x, 5) for x in bb_max] if meshes else [0, 0, 0],
        "size": size,
        "collision_pairs_count": len(collisions),
        "collisions": collisions,
        "parts": part_stats,
    }
    print("VERIFY_JSON|" + json.dumps(report), flush=True)


if __name__ == "__main__":
    main()
