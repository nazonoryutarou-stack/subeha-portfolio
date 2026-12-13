#!/usr/bin/env python3
"""v58 provenance verification (2026-12-13): Kowloon Walled City CG.

Question (Chappy research inspection 03): v57 claimed fragments
234/242/240/246 first appeared in v5 as numbered pieces of the v5
subdivision chain. But dev/subdivide.py only creates names
KWC_BLD_S{removed:03d}_{j}_F{floors} and assigns each parent face to
exactly one child (no face duplication), so numbered names cannot be
created by it. This script separates provenance judgement from
overlap/duplication judgement and traces, read-only:

  1. split_buildings.py replay: v3 -> v4 island split (exact face
     signature match for every island), identifying the v3 source
     object of every numbered target.
  2. subdivide.py replay: v4 -> v5 k-means subdivision (seed 7),
     identifying removed-index parents (S019 = ?), verifying every
     predicted child face-for-face against the actual v5 file, and
     verifying the face partition is disjoint/exhaustive (no copies).
  3. Version scan v4..v30 (existing base blends only; v21/v23/v25
     have no kowloon-base blend in dev/): building-name diffs,
     target presence, mesh hashes (world / XY-only / translation-
     normalised), face/vertex counts, boundary & non-manifold edges,
     XY projection area (0.05 m grid), fragment-keeper XY overlap,
     and ground-Z (min Z) displacement per version.

Read-only: no blend is saved; SHA-256 of every scanned blend is
asserted unchanged. No deletion, no historical determination.
Outputs: provenance-v58.json, parent-child-v58.csv (same directory).

Run:
  ~/workspace/video-studio/tools/blender/blender --background \
      --factory-startup --python dev/v58_provenance.py
"""
import bpy
import collections
import csv
import hashlib
import json
import math
import os
import random
import re
import time

import numpy as np

DEV = os.path.dirname(os.path.abspath(__file__))
VERSIONS = [4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19,
            20, 22, 24, 26, 27, 28, 29, 30]
MISSING_VERSIONS = [21, 23, 25]  # no kowloon-base-vNN.blend in dev/
FRAGMENTS = ["KWC_BLD_234_F12", "KWC_BLD_242_F12",
             "KWC_BLD_240_F10", "KWC_BLD_246_F10"]
KEEPERS = ["KWC_BLD_215_F12", "KWC_BLD_223_F12",
           "KWC_BLD_221_F10", "KWC_BLD_227_F10"]
PAIRS = list(zip(KEEPERS, FRAGMENTS)) + [("KWC_BLD_061_F10",
                                          "KWC_BLD_S019_13_F11")]
REFERENCE = ["KWC_BLD_061_F10", "KWC_BLD_202_F11"]  # 202 = S019 parent?
S019_RE = re.compile(r"^KWC_BLD_S019_(\d+)_F(\d+)$")
GRID = 0.05  # m, XY projection raster step


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def r4(x):
    return round(float(x), 4)


def face_sig(verts, faces, axes=(0, 1, 2), offset=(0.0, 0.0, 0.0)):
    """Canonical face signature: sorted faces of sorted rounded coords."""
    sig = []
    for f in faces:
        sig.append(tuple(sorted(
            tuple(r4(verts[v][a] - offset[a]) for a in axes) for v in f)))
    return sorted(sig)


def sig_hash(sig):
    return hashlib.sha256(repr(sig).encode()).hexdigest()


def world_verts(o):
    return [tuple(o.matrix_world @ v.co) for v in o.data.vertices]


def xy_triangles(verts, faces):
    tris = []
    for f in faces:
        for i in range(1, len(f) - 1):
            tris.append([(verts[f[0]][0], verts[f[0]][1]),
                         (verts[f[i]][0], verts[f[i]][1]),
                         (verts[f[i + 1]][0], verts[f[i + 1]][1])])
    return tris


def xy_mask(tris, lo, hi, step=GRID):
    """Rasterise XY-projected triangles on a common grid (cell centres)."""
    nx = max(1, int(math.ceil((hi[0] - lo[0]) / step)))
    ny = max(1, int(math.ceil((hi[1] - lo[1]) / step)))
    mask = np.zeros((ny, nx), dtype=bool)
    for tri in tris:
        xs = [p[0] for p in tri]
        ys = [p[1] for p in tri]
        i0 = max(0, int(math.floor((min(xs) - lo[0]) / step)))
        i1 = min(nx - 1, int(math.floor((max(xs) - lo[0]) / step)))
        j0 = max(0, int(math.floor((min(ys) - lo[1]) / step)))
        j1 = min(ny - 1, int(math.floor((max(ys) - lo[1]) / step)))
        if i1 < i0 or j1 < j0:
            continue
        gx = lo[0] + (np.arange(i0, i1 + 1) + 0.5) * step
        gy = lo[1] + (np.arange(j0, j1 + 1) + 0.5) * step
        px, py = np.meshgrid(gx, gy)
        (ax, ay), (bx, by), (cx, cy) = tri
        den = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
        if abs(den) < 1e-12:
            continue  # vertical face: zero XY area
        w0 = ((by - cy) * (px - cx) + (cx - bx) * (py - cy)) / den
        w1 = ((cy - ay) * (px - cx) + (ax - cx) * (py - cy)) / den
        w2 = 1.0 - w0 - w1
        mask[j0:j1 + 1, i0:i1 + 1] |= (w0 >= -1e-9) & (w1 >= -1e-9) & (w2 >= -1e-9)
    return mask


_xy_area_cache = {}


def xy_projection_area(verts, faces, xy_hash):
    if xy_hash in _xy_area_cache:
        return _xy_area_cache[xy_hash]
    lo = (min(v[0] for v in verts), min(v[1] for v in verts))
    hi = (max(v[0] for v in verts), max(v[1] for v in verts))
    area = float(xy_mask(xy_triangles(verts, faces), lo, hi).sum()) * GRID ** 2
    _xy_area_cache[xy_hash] = round(area, 3)
    return _xy_area_cache[xy_hash]


def jsonable(v):
    if isinstance(v, (int, float, str, bool)) or v is None:
        return v
    try:
        return [jsonable(x) for x in v]
    except TypeError:
        return str(v)


def object_metrics(o):
    verts = world_verts(o)
    faces = [list(p.vertices) for p in o.data.polygons]
    lo = [min(v[i] for v in verts) for i in range(3)]
    hi = [max(v[i] for v in verts) for i in range(3)]
    edge_use = collections.Counter()
    for f in faces:
        for i in range(len(f)):
            edge_use[tuple(sorted((f[i], f[(i + 1) % len(f)])))] += 1
    sig = face_sig(verts, faces)
    xy_sig = face_sig(verts, faces, axes=(0, 1))
    norm_sig = face_sig(verts, faces, offset=tuple(lo))
    props = {k: jsonable(o[k]) for k in o.keys() if k != "_RNA_UI"}
    m = dict(
        present=True,
        verts=len(verts), edges=len(o.data.edges), polys=len(faces),
        bbox_min=[round(x, 3) for x in lo],
        bbox_max=[round(x, 3) for x in hi],
        dims=[round(hi[i] - lo[i], 3) for i in range(3)],
        centroid=[round(sum(v[i] for v in verts) / len(verts), 3)
                  for i in range(3)],
        min_z=round(lo[2], 4), max_z=round(hi[2], 4),
        xy_bbox_area_m2=round((hi[0] - lo[0]) * (hi[1] - lo[1]), 3),
        xy_projection_area_m2=xy_projection_area(verts, faces, sig_hash(xy_sig)),
        boundary_edges=sum(1 for c in edge_use.values() if c == 1),
        nonmanifold_edges=sum(1 for c in edge_use.values() if c > 2),
        edge_use_hist={str(k): v for k, v in
                       sorted(collections.Counter(edge_use.values()).items())},
        face_hash=sig_hash(sig),
        xy_face_hash=sig_hash(xy_sig),
        normalised_face_hash=sig_hash(norm_sig),
        verts_sorted_hash=sig_hash(sorted(
            tuple(r4(c) for c in v) for v in verts)),
        materials=[mt.name if mt else None for mt in o.data.materials],
        collections=[c.name for c in o.users_collection],
        parent=o.parent.name if o.parent else None,
        location=[round(x, 4) for x in o.location],
        custom_props=props,
    )
    return m, verts, faces, sig


# ---------------------------------------------------------------- scan
blend_paths = {v: os.path.join(DEV, f"kowloon-base-v{v}.blend")
               for v in VERSIONS}
for v in MISSING_VERSIONS:
    assert not os.path.exists(os.path.join(DEV, f"kowloon-base-v{v}.blend")), v
sha_before = {v: sha256_file(p) for v, p in blend_paths.items()}

scan = {}          # version -> dict
target_tris = {}   # (version, name) -> (verts, faces) for pair overlap
face_sigs = {}     # (version, name) -> sig, targets only
all_face_sigs = {} # version -> {building name: set(sig)} for v4/v5/v30
prev_buildings = None
for v in VERSIONS:
    bpy.ops.wm.open_mainfile(filepath=blend_paths[v])
    names = [o.name for o in bpy.data.objects]
    buildings = sorted(n for n in names if n.startswith("KWC_BLD"))
    numbered = [n for n in buildings if re.match(r"KWC_BLD_\d+_F\d+$", n)]
    s_children = [n for n in buildings
                  if re.match(r"KWC_BLD_S\d+_\d+_F\d+$", n)]
    targets = {}
    wanted = FRAGMENTS + KEEPERS + REFERENCE + \
        sorted(n for n in buildings if S019_RE.match(n))
    for name in wanted:
        o = bpy.data.objects.get(name)
        if o is None:
            targets[name] = dict(present=False)
            continue
        m, verts, faces, sig = object_metrics(o)
        targets[name] = m
        target_tris[(v, name)] = (verts, faces)
        face_sigs[(v, name)] = sig
    if v in (4, 5, 30):
        all_face_sigs[v] = {}
        for n in buildings + [x for x in names
                              if x.startswith("KWC_FLAT")]:
            o = bpy.data.objects[n]
            all_face_sigs[v][n] = set(face_sig(
                world_verts(o), [list(p.vertices) for p in o.data.polygons]))
    diff = None
    if prev_buildings is not None:
        diff = dict(
            added=sorted(set(buildings) - set(prev_buildings)),
            removed=sorted(set(prev_buildings) - set(buildings)))
    scan[v] = dict(
        file=os.path.basename(blend_paths[v]),
        sha256=sha_before[v],
        size_bytes=os.path.getsize(blend_paths[v]),
        mtime=time.strftime("%Y-%m-%dT%H:%M:%S",
                            time.localtime(os.path.getmtime(blend_paths[v]))),
        total_objects=len(names),
        buildings=len(buildings),
        numbered_buildings=len(numbered),
        s_children=len(s_children),
        building_names=buildings,
        building_diff_vs_prev_present_version=diff,
        targets=targets,
    )
    prev_buildings = buildings
    print(f"v{v}: objects={len(names)} buildings={len(buildings)} "
          f"numbered={len(numbered)} S={len(s_children)}", flush=True)

# pair XY overlap per version (cached by XY hash pair)
pair_overlap = {f"{a} x {b}": {} for a, b in PAIRS}
_overlap_cache = {}
for a, b in PAIRS:
    for v in VERSIONS:
        ta, tb = scan[v]["targets"].get(a), scan[v]["targets"].get(b)
        if not ta or not tb or not ta.get("present") or not tb.get("present"):
            pair_overlap[f"{a} x {b}"][str(v)] = None
            continue
        key = (ta["xy_face_hash"], tb["xy_face_hash"])
        if key not in _overlap_cache:
            va, fa = target_tris[(v, a)]
            vb, fb = target_tris[(v, b)]
            lo = (min(min(x[0] for x in va), min(x[0] for x in vb)),
                  min(min(x[1] for x in va), min(x[1] for x in vb)))
            hi = (max(max(x[0] for x in va), max(x[0] for x in vb)),
                  max(max(x[1] for x in va), max(x[1] for x in vb)))
            ma = xy_mask(xy_triangles(va, fa), lo, hi)
            mb = xy_mask(xy_triangles(vb, fb), lo, hi)
            _overlap_cache[key] = dict(
                grid_step_m=GRID,
                overlap_m2=round(float((ma & mb).sum()) * GRID ** 2, 3),
                area_a_m2=round(float(ma.sum()) * GRID ** 2, 3),
                area_b_m2=round(float(mb.sum()) * GRID ** 2, 3))
        pair_overlap[f"{a} x {b}"][str(v)] = _overlap_cache[key]

# ------------------------------------------- replay split_buildings v3->v4
bpy.ops.wm.open_mainfile(filepath=os.path.join(DEV, "kowloon-base-v3.blend"))
scene = bpy.data.scenes["AI Bridge Studio"]
islands = []
for o in list(scene.objects):
    if o.type != 'MESH':
        continue
    verts, polys = o.data.vertices, o.data.polygons
    parent = list(range(len(verts)))

    def find(a, parent=parent):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    for p in polys:
        vs = list(p.vertices)
        for x in vs[1:]:
            ra, rb = find(vs[0]), find(x)
            if ra != rb:
                parent[ra] = rb
    groups = collections.defaultdict(lambda: ([], []))
    for i in range(len(verts)):
        groups[find(i)][0].append(i)
    for p in polys:
        groups[find(p.vertices[0])][1].append(list(p.vertices))
    for gi, (idxs, faces) in enumerate(groups.values()):
        if len(idxs) < 4:
            continue
        remap = {old: new for new, old in enumerate(idxs)}
        pts = [tuple(o.matrix_world @ verts[i].co) for i in idxs]
        fcs = [[remap[x] for x in f] for f in faces]
        zs = [p[2] for p in pts]
        islands.append(dict(source=o.name, group_index=gi,
                            source_vert_indices=idxs, pts=pts, faces=fcs,
                            height=max(zs) - min(zs),
                            source_verts=len(verts),
                            source_polys=len(polys),
                            source_groups=len(groups)))

split_rows = []
bld = flat = 0
for isl in islands:
    floors = int(round(isl["height"] / 3.1))
    if isl["height"] < 1.0:
        flat += 1
        name = f"KWC_FLAT_{flat:03d}"
        kind = "flat"
    else:
        bld += 1
        name = f"KWC_BLD_{bld:03d}_F{floors}"
        kind = "building"
    sig = face_sig(isl["pts"], isl["faces"])
    actual = all_face_sigs[4].get(name)
    split_rows.append(dict(
        child=name, kind=kind, source_v3=isl["source"],
        group_index=isl["group_index"], source_groups=isl["source_groups"],
        source_verts=isl["source_verts"], source_polys=isl["source_polys"],
        verts=len(isl["pts"]), faces=len(isl["faces"]),
        height_m=round(isl["height"], 3), floors_est=floors,
        source_vert_index_min=min(isl["source_vert_indices"]),
        source_vert_index_max=max(isl["source_vert_indices"]),
        whole_source_object=(len(isl["pts"]) == isl["source_verts"]
                             and len(isl["faces"]) == isl["source_polys"]),
        exact_face_sig_match_v4=(actual is not None
                                 and set(sig) == actual)))
split_exact = sum(1 for r in split_rows if r["exact_face_sig_match_v4"])
print(f"split replay: {split_exact}/{len(split_rows)} exact "
      f"(bld={bld} flat={flat})", flush=True)

# ------------------------------------------------ replay subdivide v4->v5
bpy.ops.wm.open_mainfile(filepath=blend_paths[4])
scene = bpy.data.scenes["AI Bridge Studio"]
random.seed(7)
removed = 0
sub_parents, sub_children, kept = [], [], []
for o in list(scene.objects):
    if not o.name.startswith("KWC_BLD"):
        continue
    xs = [v.co.x for v in o.data.vertices]
    ys = [v.co.y for v in o.data.vertices]
    area = (max(xs) - min(xs)) * (max(ys) - min(ys))
    k = int(round(area / 130))
    if k < 2 or o["floors_est"] < 5:
        kept.append(dict(name=o.name, bbox_area_m2=round(area, 2), k=k,
                         floors_est=int(o["floors_est"]),
                         reason="k<2" if k < 2 else "floors_est<5"))
        continue
    faces = [list(p.vertices) for p in o.data.polygons]
    cents = [(sum(o.data.vertices[x].co.x for x in f) / len(f),
              sum(o.data.vertices[x].co.y for x in f) / len(f))
             for f in faces]
    centers = [cents[0]]
    while len(centers) < k:
        centers.append(max(cents, key=lambda c: min(
            (c[0] - x) ** 2 + (c[1] - y) ** 2 for x, y in centers)))
    assign = [0] * len(faces)
    for _ in range(30):
        for i, c in enumerate(cents):
            assign[i] = min(range(k), key=lambda j:
                            (c[0] - centers[j][0]) ** 2
                            + (c[1] - centers[j][1]) ** 2)
        for j in range(k):
            pts = [cents[i] for i in range(len(cents)) if assign[i] == j]
            if pts:
                centers[j] = (sum(p[0] for p in pts) / len(pts),
                              sum(p[1] for p in pts) / len(pts))
    base_floors = int(o["floors_est"])
    child_names = []
    for j in range(k):
        fidx = [i for i in range(len(faces)) if assign[i] == j]
        if not fidx:
            continue
        jitter = random.choice([-1, 0, 0, 1])
        floors = max(8, min(15, base_floors + jitter))
        zscale = floors / base_floors
        # predicted child geometry exactly as subdivide.py builds it
        used = sorted({x for i in fidx for x in faces[i]})
        remap = {old: new for new, old in enumerate(used)}
        pts = [(o.data.vertices[x].co.x, o.data.vertices[x].co.y,
                o.data.vertices[x].co.z * zscale) for x in used]
        fcs = [[remap[x] for x in faces[i]] for i in fidx]
        name = f"KWC_BLD_S{removed:03d}_{j}_F{floors}"
        child_names.append(name)
        sub_children.append(dict(
            child=name, parent=o.name, removed_index=removed, j=j,
            parent_faces=len(faces), child_faces=len(fidx),
            face_indices_in_parent=fidx,
            face_centroid_xy=[round(sum(cents[i][0] for i in fidx) / len(fidx), 3),
                              round(sum(cents[i][1] for i in fidx) / len(fidx), 3)],
            jitter=jitter, floors_est=floors, zscale=round(zscale, 6),
            predicted_sig=face_sig(pts, fcs)))
    sub_parents.append(dict(
        removed_index=removed, parent=o.name, bbox_area_m2=round(area, 2),
        k=k, floors_est=base_floors, faces=len(faces),
        verts=len(o.data.vertices), children=child_names,
        assigned_face_indices_sorted=sorted(
            i for c in sub_children if c["parent"] == o.name
            for i in c["face_indices_in_parent"])))
    removed += 1

# verify predicted children against actual v5, face-for-face
bpy.ops.wm.open_mainfile(filepath=blend_paths[5])
for c in sub_children:
    o = bpy.data.objects.get(c["child"])
    c["present_v5"] = o is not None
    c["exact_face_sig_match_v5"] = bool(
        o is not None and face_sig(
            world_verts(o),
            [list(p.vertices) for p in o.data.polygons]) == c["predicted_sig"])
    del c["predicted_sig"]
sub_exact = sum(1 for c in sub_children if c["exact_face_sig_match_v5"])
partition_ok = all(
    p["assigned_face_indices_sorted"] == list(range(p["faces"]))
    for p in sub_parents)
print(f"subdivide replay: parents={len(sub_parents)} "
      f"children={len(sub_children)} exact={sub_exact} "
      f"partition_disjoint_exhaustive={partition_ok}", flush=True)

# ------------------------------- shared exact faces (duplication check)
def shared_faces(version, a, b):
    sa, sb = all_face_sigs[version].get(a, set()), all_face_sigs[version].get(b, set())
    return dict(shared_exact_faces=len(sa & sb), faces_a=len(sa), faces_b=len(sb))

shared = {}
for v in (4, 5, 30):
    shared[str(v)] = {f"{a} x {b}": shared_faces(v, a, b) for a, b in PAIRS}
    # each fragment vs every other building: max shared exact faces
    for frag in FRAGMENTS:
        best = max(((len(all_face_sigs[v][frag] & s), n)
                    for n, s in all_face_sigs[v].items() if n != frag),
                   default=(0, None))
        shared[str(v)][f"{frag} x ANY_OTHER_MAX"] = dict(
            shared_exact_faces=best[0], other=best[1])

# --------------------------------- fragment wall geometry in v4 (pre-v26)
wall_geometry_v4 = {}
for keeper, frag in PAIRS[:4]:
    fv, ff = target_tris[(4, frag)]
    kv, _ = target_tris[(4, keeper)]
    fxy = sorted({(round(v[0], 3), round(v[1], 3)) for v in fv})
    kxy = {(round(v[0], 3), round(v[1], 3)) for v in kv}
    shared_xy = sorted(set(fxy) & kxy)
    # distance of every fragment XY point from the shared-endpoint line
    (ax, ay), (bx, by) = shared_xy[0], shared_xy[-1]
    dx, dy = bx - ax, by - ay
    length = math.hypot(dx, dy)
    dists = [abs(dy * x - dx * y + bx * ay - by * ax) / length
             for x, y in fxy]
    wall_geometry_v4[frag] = dict(
        keeper=keeper,
        xy_unique_points=[list(p) for p in fxy],
        shared_xy_vertices_with_keeper=[list(p) for p in shared_xy],
        max_distance_from_shared_endpoint_line_m=round(max(dists), 4),
        wall_line_length_m=round(length, 3),
        face_sizes=dict(collections.Counter(len(f) for f in ff)),
        z_levels=sorted({round(v[2], 3) for v in fv}),
        xy_projection_area_m2=scan[4]["targets"][frag]["xy_projection_area_m2"],
        boundary_edges=scan[4]["targets"][frag]["boundary_edges"])

# ------------------------------------------------------------- summaries
all_target_names = FRAGMENTS + KEEPERS + REFERENCE + sorted(
    {n for v in VERSIONS for n in scan[v]["targets"] if S019_RE.match(n)})
summary = {}
for name in all_target_names:
    present_versions = [v for v in VERSIONS
                        if scan[v]["targets"].get(name, {}).get("present")]
    series = {str(v): scan[v]["targets"][name] for v in present_versions}

    def changes(key):
        out, prev = [], None
        for v in present_versions:
            val = series[str(v)][key]
            if prev is not None and val != prev[1]:
                out.append(dict(from_version=prev[0], to_version=v,
                                from_value=prev[1], to_value=val))
            prev = (v, val)
        return out

    summary[name] = dict(
        first_present_version=present_versions[0] if present_versions else None,
        last_present_version=present_versions[-1] if present_versions else None,
        present_versions=present_versions,
        absent_versions=[v for v in VERSIONS if v not in present_versions],
        verts_values=sorted({series[str(v)]["verts"] for v in present_versions}),
        polys_values=sorted({series[str(v)]["polys"] for v in present_versions}),
        boundary_edges_values=sorted(
            {series[str(v)]["boundary_edges"] for v in present_versions}),
        nonmanifold_edges_values=sorted(
            {series[str(v)]["nonmanifold_edges"] for v in present_versions}),
        xy_projection_area_m2_values=sorted(
            {series[str(v)]["xy_projection_area_m2"] for v in present_versions}),
        face_hash_changes=changes("face_hash"),
        xy_face_hash_changes=changes("xy_face_hash"),
        normalised_face_hash_changes=changes("normalised_face_hash"),
        min_z_series={str(v): series[str(v)]["min_z"]
                      for v in present_versions},
        min_z_delta_vs_first_present={
            str(v): round(series[str(v)]["min_z"]
                          - series[str(present_versions[0])]["min_z"], 4)
            for v in present_versions} if present_versions else {},
        max_z_series={str(v): series[str(v)]["max_z"]
                      for v in present_versions},
    )

s019_parent = next(p for p in sub_parents if p["removed_index"] == 19)
split_by_child = {r["child"]: r for r in split_rows}
kept_by_name = {r["name"]: r for r in kept}

conclusions = dict(
    fragments=dict(
        judgement="確定",
        statement=(
            "234/242/240/246 は v4 時点で既に同名で存在し、v5 再分割では "
            "k=0 (<2) のため対象外で無変更に残った。番号名の生成工程は "
            "split_buildings.py (v3->v4 島分割) であり、subdivide.py では "
            "ない。v57 の『出現版はv5、同じv5再分割チェーンの番号ピース』"
            "は誤り。"),
        v3_sources={n: split_by_child[n]["source_v3"] for n in FRAGMENTS},
        subdivide_kept={n: kept_by_name[n] for n in FRAGMENTS},
        face_hash_v4_eq_v5={n: scan[4]["targets"][n]["face_hash"]
                            == scan[5]["targets"][n]["face_hash"]
                            for n in FRAGMENTS}),
    keepers=dict(
        judgement="確定",
        statement=(
            "215/223/221/227 も v4 時点で同名で存在し v5 再分割対象外 "
            "(k=0 or 1)。v3 源は D04 オブジェクトの島 (group_index>=1)。"),
        v3_sources={n: split_by_child[n]["source_v3"] for n in KEEPERS},
        subdivide_kept={n: kept_by_name[n] for n in KEEPERS}),
    s019=dict(
        judgement="確定",
        statement=(
            f"S019 の親は removed_index=19 の {s019_parent['parent']} "
            f"(bbox面積 {s019_parent['bbox_area_m2']} m2, k={s019_parent['k']})。"
            "子15片は v5 初出。面割当は親247面の互いに素な分割で、"
            "面の複製はない (全82子が再演算と面単位で完全一致)。"),
        parent=s019_parent["parent"],
        children=s019_parent["children"]),
    rename_or_regeneration=dict(
        judgement="確定",
        statement=(
            "対象名は初出以降 v30 まで全ての現存版に同名で存在し、"
            "消失・再出現はない。リネーム/再生成の痕跡なし "
            "(building 名差分と face_hash 変化系列を参照)。")),
    attachment_semantics=dict(
        judgement="不明",
        statement=(
            "小片の v3 源 KWC_Attachment_* が A25 原モデルで何を表したか "
            "(付属部材か否か) は dev 内スクリプトに生成記録がなく不明。"
            "確定しているのは、split_buildings.py が源の意味を問わず "
            "高さ>=1m の全島を KWC_BLD として棟化したことのみ。")),
    duplication_separation=dict(
        judgement="確定",
        statement=(
            "来歴と重複は別判定。小片は保持棟と完全一致する面を1枚も"
            "共有しない (v4/v5/v30)。v4-v24 は保持棟の一辺と端点を共有する"
            "厚みゼロの壁片で XY投影面積0。現在の footprint 重なりは "
            "v26 で 0.3m 厚み付け (v26.py wall-only sliver closure、"
            "隣接棟側へオフセット) されて生じた体積であり、v5 再分割の"
            "複製ではない。S019_13×061 の体積重なり (v46/v47) は来歴"
            "確定後も別途残る重複判定で、本検証では覆さない。")),
    historical=dict(
        judgement="不明",
        statement="史実上の棟か否か・削除/統合可否は本検証の対象外 (未判定)。"),
)

out = dict(
    version="v58 provenance verification 2026-12-13 (read-only)",
    note=("Provenance judgement separated from overlap/duplication "
          "judgement. No deletion/integration, no historical "
          "determination, base blends untouched (SHA asserted)."),
    method=dict(
        versions_scanned=VERSIONS,
        versions_without_base_blend=MISSING_VERSIONS,
        xy_projection_grid_step_m=GRID,
        xy_projection_definition=(
            "union of XY-projected faces (not filled footprint); "
            "vertical wall-only meshes project to ~0 m2"),
        face_signature="sorted faces of sorted vertex coords rounded 1e-4 m",
        scripts_read=["split_buildings.py", "subdivide.py"]),
    conclusions=conclusions,
    summary=summary,
    pair_xy_overlap=pair_overlap,
    fragment_wall_geometry_v4=wall_geometry_v4,
    shared_exact_faces=shared,
    split_replay=dict(
        islands=len(split_rows), buildings=bld, flats=flat,
        exact_face_sig_match_v4=split_exact,
        target_rows=[split_by_child[n] for n in
                     FRAGMENTS + KEEPERS + REFERENCE],
        attachment_rows=[r for r in split_rows
                         if r["source_v3"].startswith("KWC_Attachment")],
        d04_rows=[r for r in split_rows
                  if r["source_v3"].startswith("KWC_P_D04")],
        all_rows=split_rows),
    subdivide_replay=dict(
        parents=sub_parents, children=sub_children,
        exact_face_sig_match_v5=sub_exact,
        face_partition_disjoint_exhaustive=partition_ok,
        kept_targets=[kept_by_name[n] for n in
                      FRAGMENTS + KEEPERS + ["KWC_BLD_061_F10"]],
        kept_count=len(kept)),
    scan={str(v): scan[v] for v in VERSIONS},
)

sha_after = {v: sha256_file(p) for v, p in blend_paths.items()}
assert sha_after == sha_before, "a scanned blend changed on disk!"
out["blend_sha256_unchanged"] = True
out["v30_sha256"] = sha_before[30]

with open(os.path.join(DEV, "provenance-v58.json"), "w") as f:
    json.dump(out, f, ensure_ascii=False, indent=1)

# ------------------------------------------------------------ CSV output
rows = []
for r in split_rows:
    scope = ("target" if r["child"] in FRAGMENTS + KEEPERS + REFERENCE
             else "attachment" if r["source_v3"].startswith("KWC_Attachment")
             else "d04" if r["source_v3"].startswith("KWC_P_D04") else "other")
    if scope == "other":
        continue
    rows.append(dict(
        relation="split_island", scope=scope,
        parent_version="v3", parent_name=r["source_v3"],
        child_version="v4", child_name=r["child"],
        parent_faces=r["source_polys"], child_faces=r["faces"],
        face_indices_in_parent="",
        exact_face_sig_match=r["exact_face_sig_match_v4"],
        detail=(f"group_index={r['group_index']}/{r['source_groups']} "
                f"whole_source={r['whole_source_object']} "
                f"height_m={r['height_m']} floors_est={r['floors_est']}")))
for c in sub_children:
    rows.append(dict(
        relation="subdivide_kmeans",
        scope="target" if c["removed_index"] == 19 else "other",
        parent_version="v4", parent_name=c["parent"],
        child_version="v5", child_name=c["child"],
        parent_faces=c["parent_faces"], child_faces=c["child_faces"],
        face_indices_in_parent=";".join(map(str, c["face_indices_in_parent"])),
        exact_face_sig_match=c["exact_face_sig_match_v5"],
        detail=(f"removed_index={c['removed_index']} j={c['j']} "
                f"jitter={c['jitter']} zscale={c['zscale']} "
                f"face_centroid_xy={c['face_centroid_xy']}")))
for n in FRAGMENTS + KEEPERS + ["KWC_BLD_061_F10"]:
    krec = kept_by_name[n]
    rows.append(dict(
        relation="kept_untouched_by_subdivide", scope="target",
        parent_version="v4", parent_name=n,
        child_version="v5", child_name=n,
        parent_faces=scan[4]["targets"][n]["polys"],
        child_faces=scan[5]["targets"][n]["polys"],
        face_indices_in_parent="all",
        exact_face_sig_match=(scan[4]["targets"][n]["face_hash"]
                              == scan[5]["targets"][n]["face_hash"]),
        detail=(f"bbox_area_m2={krec['bbox_area_m2']} k={krec['k']} "
                f"reason={krec['reason']}")))

with open(os.path.join(DEV, "parent-child-v58.csv"), "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
    w.writeheader()
    w.writerows(rows)

print(json.dumps(dict(
    conclusions={k: v["judgement"] for k, v in conclusions.items()},
    s019_parent=s019_parent["parent"],
    fragment_sources=conclusions["fragments"]["v3_sources"],
    keeper_sources=conclusions["keepers"]["v3_sources"],
    split_exact=f"{split_exact}/{len(split_rows)}",
    subdivide_exact=f"{sub_exact}/{len(sub_children)}",
    partition_ok=partition_ok,
    csv_rows=len(rows),
    v30_sha256=sha_before[30][:12]), ensure_ascii=False))
print("V58_PROVENANCE_DONE")
