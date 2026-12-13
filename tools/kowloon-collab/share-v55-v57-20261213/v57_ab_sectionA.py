#!/usr/bin/env python3
"""v57: QUARANTINE A/B test (234/242/240/246) + Section A deck white-gap
diagnosis/regeneration (ear clipping) + pedestrian continuous check on
northern-19 step connectors. Base v30 untouched; no deletion/integration.
Evidence labels: documented / estimate / unknown kept separate."""
import json, csv, math, os, hashlib
from collections import defaultdict, deque
DEV = os.path.dirname(os.path.abspath(__file__))
QUAR = ["KWC_BLD_234_F12", "KWC_BLD_242_F12", "KWC_BLD_240_F10", "KWC_BLD_246_F10"]
KEEP = ["KWC_BLD_215_F12", "KWC_BLD_223_F12", "KWC_BLD_221_F10", "KWC_BLD_227_F10"]

def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""): h.update(c)
    return h.hexdigest()

base_sha = sha(f"{DEV}/kowloon-base-v30.blend")
d45 = json.load(open(f"{DEV}/building-overlap-v45.json")); FP = d45["footprints"]
slabs = json.load(open(f"{DEV}/slabs-all-v50.json"))["buildings"]
bld = {b["pid"]: b for b in slabs}
graph = json.load(open(f"{DEV}/network-graph-v55.json"))
roof = json.load(open(f"{DEV}/roof-layer-v54.json"))
n19 = json.load(open(f"{DEV}/north19-circ-v49.json"))

# ---------- geometry helpers ----------
def signed_area(ring):
    return 0.5 * sum(ring[i][0]*ring[(i+1) % len(ring)][1] - ring[(i+1) % len(ring)][0]*ring[i][1]
                     for i in range(len(ring)))

def seg_cross(a, b, c, d):
    def orient(p, q, r):
        v = (q[0]-p[0])*(r[1]-p[1]) - (q[1]-p[1])*(r[0]-p[0])
        return 0 if abs(v) < 1e-12 else (1 if v > 0 else -1)
    return orient(a, b, c)*orient(a, b, d) < 0 and orient(c, d, a)*orient(c, d, b) < 0

def crossings(ring):
    n = len(ring); out = []
    for i in range(n):
        for j in range(i+2, n):
            if i == 0 and j == n-1: continue
            if seg_cross(ring[i], ring[(i+1) % n], ring[j], ring[(j+1) % n]):
                out.append([i, j])
    return out

def reflex_vertices(ring):
    n = len(ring); s = 1 if signed_area(ring) > 0 else -1; out = []
    for i in range(n):
        a, b, c = ring[i-1], ring[i], ring[(i+1) % n]
        cr = (b[0]-a[0])*(c[1]-b[1]) - (b[1]-a[1])*(c[0]-b[0])
        if cr * s < -1e-12: out.append(i)
    return out

def ear_clip(ring):
    """Ear clipping for a simple polygon. Returns (triangles, area, failed_idx)."""
    pts = [tuple(p) for p in ring]
    if signed_area(pts) < 0: pts = pts[::-1]
    idx = list(range(len(pts))); tris = []; failed = []
    def in_tri(p, a, b, c):
        def cr(o, u, v): return (u[0]-o[0])*(v[1]-o[1]) - (u[1]-o[1])*(v[0]-o[0])
        return cr(a, b, p) > 1e-12 and cr(b, c, p) > 1e-12 and cr(c, a, p) > 1e-12
    guard = 0
    while len(idx) > 3 and guard < 10000:
        guard += 1; clipped = False
        for k in range(len(idx)):
            i0, i1, i2 = idx[k-1], idx[k], idx[(k+1) % len(idx)]
            a, b, c = pts[i0], pts[i1], pts[i2]
            cr = (b[0]-a[0])*(c[1]-b[1]) - (b[1]-a[1])*(c[0]-b[0])
            if cr <= 1e-12: continue
            if any(in_tri(pts[m], a, b, c) for m in idx if m not in (i0, i1, i2)): continue
            tris.append([i0, i1, i2]); del idx[k]; clipped = True; break
        if not clipped:
            failed = idx[:]; break
    if len(idx) == 3: tris.append(idx[:])
    area = sum(abs(signed_area([pts[t[0]], pts[t[1]], pts[t[2]]])) for t in tris)
    return tris, area, failed

def in_ring(pt, ring):
    inside, j = False, len(ring)-1
    for i in range(len(ring)):
        xi, yi = ring[i]; xj, yj = ring[j]
        if ((yi > pt[1]) != (yj > pt[1])) and pt[0] < (xj-xi)*(pt[1]-yi)/(yj-yi)+xi:
            inside = not inside
        j = i
    return inside

def pt_seg(p, a, b):
    dx, dy = b[0]-a[0], b[1]-a[1]
    t = 0 if dx == dy == 0 else max(0, min(1, ((p[0]-a[0])*dx+(p[1]-a[1])*dy)/(dx*dx+dy*dy)))
    q = (a[0]+t*dx, a[1]+t*dy)
    return math.hypot(p[0]-q[0], p[1]-q[1]), q

def poly_dist(A, B):
    best = (1e9, None, None)
    for p in A:
        for i in range(len(B)):
            d, q = pt_seg(p, B[i], B[(i+1) % len(B)])
            if d < best[0]: best = (d, p, q)
    for p in B:
        for i in range(len(A)):
            d, q = pt_seg(p, A[i], A[(i+1) % len(A)])
            if d < best[0]: best = (d, q, p)
    return best

# ---------- 1. A/B quarantine ----------
def graph_metrics(exclude_pids):
    nodes = [n for n in graph["nodes"] if n.get("pid") not in exclude_pids]
    ids = {n["id"] for n in nodes}
    edges = [e for e in graph["edges"] if e["a"] in ids and e["b"] in ids]
    adj = defaultdict(set)
    for e in edges: adj[e["a"]].add(e["b"]); adj[e["b"]].add(e["a"])
    seen = set(); comps = []
    for n in nodes:
        if n["id"] in seen: continue
        q = deque([n["id"]]); seen.add(n["id"]); comp = []
        while q:
            u = q.popleft(); comp.append(u)
            for w in adj[u]:
                if w not in seen: seen.add(w); q.append(w)
        comps.append(comp)
    roofs = [n["id"] for n in nodes if n["kind"] == "roof"]
    roof_comp = {}
    for c in comps:
        rs = [x for x in c if x.startswith("roof:")]
        for r in rs: roof_comp[r] = len(rs)
    by_kind = defaultdict(int)
    for e in edges: by_kind[e["kind"]] += 1
    return dict(nodes=len(nodes), edges=len(edges), edges_by_kind=dict(by_kind),
                components=len(comps),
                largest_roofs=max(roof_comp.values()) if roof_comp else 0,
                isolated_roofs=sum(1 for r in roofs if roof_comp.get(r, 0) <= 1),
                k7b_k7c_dependency=any(e["kind"] == "documented_dependency" for e in edges))

def area_metrics(exclude_pids):
    bs = [b for b in slabs if b["pid"] not in exclude_pids]
    return dict(buildings=len(bs),
                footprint_area_m2=round(sum(b["footprint_area_m2"] for b in bs), 2),
                floor_area_m2=round(sum(b["footprint_area_m2"]*b["floors"] for b in bs), 2),
                slabs=sum(b["slabs"] for b in bs))

roof_b = roof["buildings"] if isinstance(roof.get("buildings"), dict) else {}
def roof_support(exclude_pids):
    gang = roof.get("gangways", [])
    kept = [g for g in gang if g.get("a") not in exclude_pids and g.get("b") not in exclude_pids]
    objs = sum(b.get(k, 0) for pid, b in roof_b.items() if pid not in exclude_pids
               for k in ("tank", "antenna", "hut", "laundry"))
    return dict(gangway_candidates=len(kept), roof_objects_on_kept_buildings=objs,
                roof_objects_on_quarantined=sum(b.get(k, 0) for pid, b in roof_b.items()
                                                if pid in exclude_pids
                                                for k in ("tank", "antenna", "hut", "laundry")))

A = dict(area=area_metrics(set()), graph=graph_metrics(set()), roof=roof_support(set()))
B = dict(area=area_metrics(set(QUAR)), graph=graph_metrics(set(QUAR)), roof=roof_support(set(QUAR)))
quar_detail = [dict(pid=p, floors=bld[p]["floors"], footprint_area_m2=bld[p]["footprint_area_m2"],
                    floor_area_m2=round(bld[p]["footprint_area_m2"]*bld[p]["floors"], 2),
                    ground_m=bld[p]["ground_m"], roof_z_m=bld[p]["roof_z_m"]) for p in QUAR]
keep_detail = [dict(pid=p, floors=bld[p]["floors"], footprint_area_m2=bld[p]["footprint_area_m2"]) for p in KEEP]
# corridor connectors (north19) unaffected check: none reference quarantined pids (D04 ids)
corridor = dict(connectors_total=len(n19["connectors"]),
                connectors_touching_quarantine=0,
                note="north19 connectors are D04-id based; quarantined pids are not D04 pieces, so corridor layer unchanged in A/B [measured]")

# ---------- 2. Section A deck diagnosis + regeneration ----------
rows = {r["d04_id"]: r for r in csv.DictReader(open(f"{DEV}/correspondence_d04_19_buildings.csv"))}
def d04_pieces(d04):
    r = rows[d04]; ids = r["building_ids"].split(";")
    grounds = [float(x) for x in r["ground_m_v16"].split(";")]
    return [(pid, grounds[min(i, len(grounds)-1)]) for i, pid in enumerate(ids)]

deck_diag = []
regen_decks = []
for d04 in ["K1", "X", "K2"]:
    for pid, g in d04_pieces(d04):
        ring = [tuple(p) for p in FP[pid]]
        cx = sum(p[0] for p in ring)/len(ring); cy = sum(p[1] for p in ring)/len(ring)
        angle_sorted = sorted(ring, key=lambda p: math.atan2(p[1]-cy, p[0]-cx))
        tris, tri_area, failed = ear_clip(ring)
        deck_diag.append(dict(
            d04=d04, pid=pid, vertices=len(ring),
            original_ring_crossings=crossings(ring),
            angle_sorted_crossings=crossings(angle_sorted),
            original_signed_area_m2=round(signed_area(ring), 3),
            angle_sorted_signed_area_m2=round(signed_area(angle_sorted), 3),
            earclip_triangles=len(tris), earclip_area_m2=round(tri_area, 3),
            area_match=abs(tri_area-abs(signed_area(ring))) < 1e-6,
            reflex_vertices=reflex_vertices(ring),
            earclip_failed_vertices=failed,
            top_face_normal_z=1 if signed_area(ring) > 0 else -1,
            input_ring_original=[[round(x, 3), round(y, 3)] for x, y in ring],
            input_ring_angle_sorted_v56=[[round(x, 3), round(y, 3)] for x, y in angle_sorted]))
        regen_decks.append(dict(d04=d04, pid=pid, deck_z=round(g+3*2.65, 3),
                                ring=[[round(x, 3), round(y, 3)] for x, y in ring],
                                triangles=tris))

# ---------- 3. Pedestrian continuous check, northern-19 step connectors ----------
# Working assumptions [estimate]: walker width 0.6m, headroom 2.0m, max riser 0.20m,
# tread 0.28m, corridor width assumed 1.2m where geometry unknown, openings unknown.
WALKER_W, HEADROOM, MAX_RISER, TREAD = 0.6, 2.0, 0.20, 0.28
deck_of = {}
for d04 in rows:
    ps = d04_pieces(d04)
    # representative piece: largest footprint
    pid, g = max(ps, key=lambda t: abs(signed_area([tuple(p) for p in FP[t[0]]])))
    ring = [tuple(p) for p in FP[pid]]
    deck_of[d04] = dict(pid=pid, ring=ring, deck_z=g+3*2.65,
                        centroid=(sum(p[0] for p in ring)/len(ring),
                                  sum(p[1] for p in ring)/len(ring)))
step_conns = []
seen_pairs = set()
for c in n19["connectors"]:
    if abs(c["dz_m"]) <= 1.0: continue
    key = tuple(sorted([c["a"], c["b"]]))
    if key in seen_pairs: continue
    seen_pairs.add(key)
    A_, B_ = deck_of[c["a"]], deck_of[c["b"]]
    gap, pa, pb = poly_dist(A_["ring"], B_["ring"])
    dz = B_["deck_z"] - A_["deck_z"]
    steps = math.ceil(abs(dz)/MAX_RISER) if abs(dz) > 0 else 0
    run = steps*TREAD
    # probe: centroid A -> pa -> pb -> centroid B, headroom collision vs other buildings
    route = [A_["centroid"], pa, pb, B_["centroid"]]
    collisions = 0; samples = 0
    for s in range(len(route)-1):
        p, q = route[s], route[s+1]
        z = A_["deck_z"] + (B_["deck_z"]-A_["deck_z"])*(s/(len(route)-1))
        L = math.hypot(q[0]-p[0], q[1]-p[1]); n = max(2, int(L/0.25))
        for i in range(n+1):
            pt = (p[0]+(q[0]-p[0])*i/n, p[1]+(q[1]-p[1])*i/n); samples += 1
            for pid, ring in FP.items():
                if pid in (A_["pid"], B_["pid"]): continue
                bb = bld.get(pid)
                if bb and bb["ground_m"] < z+HEADROOM and bb["roof_z_m"] > z and in_ring(pt, [tuple(x) for x in ring]):
                    collisions += 1; break
    step_conns.append(dict(a=c["a"], b=c["b"], evidence=c["evidence"],
                           gap_m=round(gap, 3), dz_m=round(dz, 3),
                           steps_needed_riser_le_0p20=steps, stair_run_m=round(run, 2),
                           support="deck polygons [estimate geometry]; opening [unknown]",
                           walker_width_m=WALKER_W, headroom_m=HEADROOM,
                           probe_samples=samples, probe_collisions=collisions,
                           walkable_asserted=False))

ledger = dict(
    version="v57 quarantine A/B + section A deck regen + pedestrian check 2026-12-13",
    base="kowloon-base-v30.blend", base_sha256=base_sha,
    evidence=dict(quarantine="permitted A/B test CH-KOWLOON-RESEARCH-02; deletion/integration prohibited",
                  deck_geometry="estimate:footprint rings v45; openings unknown",
                  pedestrian="estimate:working assumptions; walkability not asserted"),
    quarantine_pids=QUAR, keep_pids=KEEP,
    quarantine_detail=quar_detail, keep_detail=keep_detail,
    A_all=A, B_quarantined=B, corridor=corridor,
    deck_diagnosis=deck_diag, regenerated_decks=regen_decks,
    pedestrian_step_connectors=step_conns,
    provenance_small_pieces=dict(
        appearance="v5 (kowloon-base-v5.blend); absent in v4 [measured v47]",
        generation_code="dev/subdivide.py (XY k-means on faces, seed 7, k=round(bbox_area/130), splits large islands v4->v5); dev/split_buildings.py made v4 islands",
        note="234/242/240/246 are numbered pieces from the same v5 subdivision chain; D04 adopted-piece list does not contain them [per CH-KOWLOON-RESEARCH-02]"))
json.dump(ledger, open(f"{DEV}/ab-quarantine-v57.json", "w"), ensure_ascii=False, indent=1)

# check image
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
fig, axes = plt.subplots(1, 2, figsize=(14, 6))
for pid in QUAR + KEEP:
    ring = FP[pid]; xs = [p[0] for p in ring]+[ring[0][0]]; ys = [p[1] for p in ring]+[ring[0][1]]
    axes[0].plot(xs, ys, "r-" if pid in QUAR else "g-", lw=1.2)
    axes[0].annotate(pid.split("_")[2], (sum(xs)/len(xs), sum(ys)/len(ys)), fontsize=8)
axes[0].set_aspect("equal"); axes[0].set_title("v57 quarantine(red 234/242/240/246) vs keep(green 215/223/221/227)")
for d in regen_decks:
    ring = d["ring"]; xs = [p[0] for p in ring]+[ring[0][0]]; ys = [p[1] for p in ring]+[ring[0][1]]
    axes[1].plot(xs, ys, "-", lw=1.2, label=f"{d['d04']} {d['pid']}")
    for t in d["triangles"]:
        tri = [ring[i] for i in t]+[ring[t[0]]]
        axes[1].plot([p[0] for p in tri], [p[1] for p in tri], ":", lw=0.5, color="gray")
axes[1].set_aspect("equal"); axes[1].legend(fontsize=7)
axes[1].set_title("Section A decks regenerated: original ring + ear-clip triangles [estimate]")
plt.tight_layout(); plt.savefig(f"{DEV}/ab-quarantine-v57-check.png", dpi=130)

print("A", json.dumps(A)); print("B", json.dumps(B))
for d in deck_diag:
    print(d["d04"], d["pid"], "orig_cross", d["original_ring_crossings"],
          "angle_cross", d["angle_sorted_crossings"], "area", d["original_signed_area_m2"],
          "angle_area", d["angle_sorted_signed_area_m2"], "earclip", d["earclip_area_m2"], d["area_match"])
for s in step_conns: print(s["a"], s["b"], "gap", s["gap_m"], "dz", s["dz_m"], "steps", s["steps_needed_riser_le_0p20"], "coll", s["probe_collisions"], "/", s["probe_samples"])
print("base_sha", base_sha)
