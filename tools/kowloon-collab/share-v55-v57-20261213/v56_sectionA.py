#!/usr/bin/env python3
"""v56 Section A walkable prototype geometry (analysis + ledger + check image).
Existence K1-X-K2 corridor: documented [confirmed]. All geometry, step
placement, widths, K2 stair: [estimate] working assumptions. Base v30 untouched."""
import json, csv, math, os
DEV = os.path.dirname(os.path.abspath(__file__))
PITCH, THICK, HEADROOM = 2.65, 0.15, 2.0
d45 = json.load(open(f"{DEV}/building-overlap-v45.json")); FP = d45["footprints"]
v50 = json.load(open(f"{DEV}/slabs-all-v50.json"))
bld = {b["pid"]: b for b in v50["buildings"]}
rows = {r["d04_id"]: r for r in csv.DictReader(open(f"{DEV}/correspondence_d04_19_buildings.csv"))}

def pieces(d04):
    r = rows[d04]; out = []
    ids = r["building_ids"].split(";"); grounds = [float(x) for x in r["ground_m_v16"].split(";")]
    for i, pid in enumerate(ids):
        pts = [tuple(p) for p in FP[pid]]
        cx = sum(p[0] for p in pts)/len(pts); cy = sum(p[1] for p in pts)/len(pts)
        pts.sort(key=lambda p: math.atan2(p[1]-cy, p[0]-cx))
        g = grounds[min(i, len(grounds)-1)]
        out.append(dict(d04=d04, pid=pid, poly=pts, ground=g, deck_z=g+3*PITCH,
                        centroid=(cx, cy)))
    return out

K1, X, K2 = pieces("K1"), pieces("X")[0], pieces("K2")[0]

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

def in_ring(pt, ring):
    inside, j = False, len(ring)-1
    for i in range(len(ring)):
        xi, yi = ring[i]; xj, yj = ring[j]
        if ((yi > pt[1]) != (yj > pt[1])) and pt[0] < (xj-xi)*(pt[1]-yi)/(yj-yi)+xi:
            inside = not inside
        j = i
    return inside

# K1 piece nearest X
cands = [(poly_dist(p["poly"], X["poly"]), p) for p in K1]
(gap_k1x, pa, pb), k1near = min(cands, key=lambda c: c[0][0])
gap_xk2, pc, pd = poly_dist(X["poly"], K2["poly"])
dz_k1x = X["deck_z"] - k1near["deck_z"]          # negative: descend K1->X
dz_xk2 = K2["deck_z"] - X["deck_z"]

# Steps inside X ascending toward K1 boundary pb (K1 piece is a triangular
# footprint fragment too narrow to host the run [measured]; placement [estimate])
bx, by = X["centroid"][0]-pb[0], X["centroid"][1]-pb[1]
base_ang = math.atan2(by, bx)
N = max(1, round(abs(dz_k1x)/0.17)); riser = abs(dz_k1x)/N; tread, width = 0.28, 1.2
def make_steps(ang):
    ix, iy = math.cos(ang), math.sin(ang); nx, ny = -iy, ix; out = []
    for i in range(N):
        d0, d1 = (N-i)*tread, (N-i-1)*tread
        c0 = (pb[0]+ix*d0, pb[1]+iy*d0); c1 = (pb[0]+ix*d1, pb[1]+iy*d1)
        corners = [(c0[0]+nx*width/2, c0[1]+ny*width/2), (c0[0]-nx*width/2, c0[1]-ny*width/2),
                   (c1[0]-nx*width/2, c1[1]-ny*width/2), (c1[0]+nx*width/2, c1[1]+ny*width/2)]
        out.append(dict(i=i, corners=[[round(x,3),round(y,3)] for x,y in corners],
                        top_z=round(X["deck_z"]+riser*(i+1),3),
                        corners_inside_x=sum(in_ring(c, X["poly"]) for c in corners)))
    return out
best = None
for deg in range(-60, 61, 2):
    cand = make_steps(base_ang+math.radians(deg))
    score = (sum(s["corners_inside_x"] for s in cand), -abs(deg))
    if best is None or score > best[0]: best = (score, deg, cand)
_, step_deg, steps = best
ang = base_ang+math.radians(step_deg); ix, iy = math.cos(ang), math.sin(ang)

def bridge(p, q, za, zb, w=1.2, ext=0.6):
    dx, dy = q[0]-p[0], q[1]-p[1]; l = math.hypot(dx, dy) or 1.0
    ex, ey = dx/l, dy/l; mx, my = -ey*w/2, ex*w/2
    p0 = (p[0]-ex*ext, p[1]-ey*ext); p1 = (q[0]+ex*ext, q[1]+ey*ext)
    quad = [(p0[0]+mx, p0[1]+my), (p0[0]-mx, p0[1]-my), (p1[0]-mx, p1[1]-my), (p1[0]+mx, p1[1]+my)]
    return dict(quad=[[round(x,3),round(y,3)] for x,y in quad], za=round(za,3), zb=round(zb,3))

bridges = [dict(name="K1_X", **bridge(pa, pb, X["deck_z"], X["deck_z"])),
           dict(name="X_K2", **bridge(pc, pd, X["deck_z"], K2["deck_z"]))]

# K2 stair shaft candidate at centroid [estimate]
kx, ky = K2["centroid"]; roof_k2 = bld[K2["pid"]]["roof_z_m"]
shaft = dict(pid=K2["pid"], center=[round(kx,3), round(ky,3)], size_m=[2.0,4.0],
             z_from=round(K2["deck_z"],3), z_to=roof_k2, evidence="estimate:candidate, position unknown")

# Route probe: K1 centroid -> boundary (high) -> step bottom -> X centroid
# -> X_K2 bridge midpoint -> K2 centroid
step_bottom = (pb[0]+ix*N*tread, pb[1]+iy*N*tread)
bridge_mid = ((pc[0]+pd[0])/2, (pc[1]+pd[1])/2)
route = [("K1_centroid", k1near["centroid"], k1near["deck_z"]),
         ("K1_X_boundary", pa, k1near["deck_z"]),
         ("step_bottom_X", step_bottom, X["deck_z"]),
         ("X_centroid", X["centroid"], X["deck_z"]),
         ("X_K2_bridge_mid", bridge_mid, X["deck_z"]),
         ("K2_centroid", K2["centroid"], K2["deck_z"])]
own = {p["pid"] for p in K1} | {X["pid"], K2["pid"]}
collisions = []
for (na, a, za), (nb, b, zb) in zip(route, route[1:]):
    for t in [i/100 for i in range(1, 100)]:
        pt = (a[0]+(b[0]-a[0])*t, a[1]+(b[1]-a[1])*t); z = za+(zb-za)*t
        for pid, ring in FP.items():
            if pid in own: continue
            bb = bld[pid]
            if bb["ground_m"] < z+HEADROOM and bb["roof_z_m"] > z and in_ring(pt, ring):
                collisions.append(dict(segment=f"{na}->{nb}", blocking_pid=pid,
                                       at_xy=[round(pt[0],2),round(pt[1],2)], route_z_m=round(z,2)))
                break

ledger = {
 "version": "v56 section A walkable prototype 2026-12-13",
 "evidence": {"corridor_existence_K1_X_K2": "confirmed:documented",
              "geometry_steps_widths": "estimate:working assumption",
              "K2_stair": "estimate:candidate, position unknown",
              "openings_ceiling_actual_path": "unknown"},
 "decks": [dict(d04=p["d04"], pid=p["pid"], deck_z=round(p["deck_z"],3),
                poly=[[round(x,3),round(y,3)] for x,y in p["poly"]]) for p in K1+[X,K2]],
 "k1_nearest_piece": k1near["pid"], "gap_k1x_m": round(gap_k1x,3), "gap_xk2_m": round(gap_xk2,3),
 "dz_k1x_m": round(dz_k1x,3), "dz_xk2_m": round(dz_xk2,3),
 "steps": steps, "step_count": N, "riser_m": round(riser,3), "tread_m": tread,
 "step_run_m": round(N*tread,3), "width_m": width,
 "steps_fully_inside_x": sum(1 for s in steps if s["corners_inside_x"]==4),
 "step_direction_offset_deg": step_deg, "bridges": bridges, "k2_shaft": shaft,
 "route": [dict(id=n, xy=[round(a[0],3),round(a[1],3)], z_m=round(z,3)) for n,a,z in route],
 "headroom_m_assumption": HEADROOM, "collision_samples": len(collisions),
 "collisions": collisions[:10],
 "note": "Prototype geometry only; not proof of historical path, openings or walkability."}
json.dump(ledger, open(f"{DEV}/sectionA-v56.json","w"), ensure_ascii=False, indent=1)

# Check image: plan + elevation profile
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon as MplPoly
fig, (ax, ax2) = plt.subplots(1, 2, figsize=(13,6), gridspec_kw={"width_ratios":[1.4,1]})
for pid, ring in FP.items():
    xs=[p[0] for p in ring]+[ring[0][0]]; ys=[p[1] for p in ring]+[ring[0][1]]
    if -45 < sum(xs)/len(xs) < 5 and 0 < sum(ys)/len(ys) < 50:
        ax.plot(xs, ys, color="0.8", lw=0.6)
for p, c in [(K1[0],"teal"),(K1[1],"teal"),(X,"darkorange"),(K2,"royalblue")]:
    ax.add_patch(MplPoly(p["poly"], closed=True, fc=c, alpha=0.35, ec=c))
    ax.annotate(p["d04"], p["centroid"], fontsize=11, ha="center")
for s in steps:
    ax.add_patch(MplPoly(s["corners"], closed=True, fc="red", alpha=0.75, ec="darkred", lw=0.4))
for b in bridges:
    ax.add_patch(MplPoly(b["quad"], closed=True, fc="orange", alpha=0.9, ec="darkorange"))
ax.plot([r[1][0] for r in route], [r[1][1] for r in route], "k--", lw=1.2, marker="o", ms=3)
ax.set_aspect("equal"); ax.set_title("v56 Section A plan: decks K1/X/K2, steps(red), bridges(orange) [estimate geometry]")
dist=[0.0]
for (na,a,za),(nb,b,zb) in zip(route,route[1:]):
    dist.append(dist[-1]+math.hypot(b[0]-a[0],b[1]-a[1]))
ax2.plot(dist,[r[2] for r in route],"o-")
for d,r in zip(dist,route): ax2.annotate(r[0],(d,r[2]),fontsize=8,rotation=20)
ax2.set_xlabel("plan distance m"); ax2.set_ylabel("deck z m")
ax2.set_title(f"profile dz K1->X {dz_k1x:.2f}m, {N} steps riser {riser:.3f}m")
plt.tight_layout(); plt.savefig(f"{DEV}/sectionA-v56-check.png", dpi=130)
print(json.dumps({k:ledger[k] for k in ["k1_nearest_piece","gap_k1x_m","gap_xk2_m","dz_k1x_m",
  "dz_xk2_m","step_count","riser_m","step_run_m","steps_fully_inside_x","collision_samples"]},
  ensure_ascii=False))
print("decks", [(d["d04"],d["pid"],d["deck_z"]) for d in ledger["decks"]], "shaft", shaft)
