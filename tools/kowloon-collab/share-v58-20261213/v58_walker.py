#!/usr/bin/env python3
"""v58: pedestrian walker checker redo (audit of v57, CH-KOWLOON-RESEARCH-03).

v57 flaws fixed here:
 - WALKER_W=0.6 was declared but unused; collision was a point probe.
   -> horizontal capsule radius 0.30 m: path sample must keep >=0.30 m
      clearance from third-building footprints (conservative inflation).
 - No continuous Z. -> stair profile (treads flat, risers <= MAX_RISER)
   tracked continuously along arc length; max sample-to-sample jump checked.
 - Support / opening not evaluated. -> checked separately:
   support (deck polygons / virtual bridge), opening width+height,
   ceiling headroom. For real routes openings/ceilings are UNKNOWN,
   so no route is ever asserted walkable.
 - poly_dist ignored intersection/containment (overlapping polygons
   returned >0). -> intersection/containment tested first, distance 0.

Thresholds are WORKING ASSUMPTIONS [estimate], not historical facts:
 capsule radius 0.30 m, required headroom 2.0 m, max riser 0.20 m,
 tread 0.28 m, virtual bridge half-width 0.6 m.
Host buildings (all pieces of the endpoint D04s) are excluded from the
obstacle set: their interiors/partitions/openings are unknown, so capsule
clearance is only vs third buildings. That limitation is reported, not hidden.
Base v30 untouched. Legacy v57 point-probe results kept as point-probe only.
"""
import json, csv, math, os, hashlib, heapq
from collections import defaultdict

DEV = os.path.dirname(os.path.abspath(__file__))
RADIUS, HEADROOM, MAX_RISER, TREAD = 0.30, 2.0, 0.20, 0.28
BRIDGE_HALF_W = 0.6
DS = 0.05  # path sample spacing m

def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""): h.update(c)
    return h.hexdigest()

# ---------------- geometry ----------------
def signed_area(ring):
    return 0.5 * sum(ring[i][0]*ring[(i+1) % len(ring)][1]
                     - ring[(i+1) % len(ring)][0]*ring[i][1] for i in range(len(ring)))

def pt_seg(p, a, b):
    dx, dy = b[0]-a[0], b[1]-a[1]
    t = 0.0 if dx == dy == 0 else max(0.0, min(1.0, ((p[0]-a[0])*dx+(p[1]-a[1])*dy)/(dx*dx+dy*dy)))
    q = (a[0]+t*dx, a[1]+t*dy)
    return math.hypot(p[0]-q[0], p[1]-q[1]), q

def orient(p, q, r):
    v = (q[0]-p[0])*(r[1]-p[1]) - (q[1]-p[1])*(r[0]-p[0])
    return 0 if abs(v) < 1e-12 else (1 if v > 0 else -1)

def on_seg(p, a, b):
    return (min(a[0], b[0])-1e-9 <= p[0] <= max(a[0], b[0])+1e-9 and
            min(a[1], b[1])-1e-9 <= p[1] <= max(a[1], b[1])+1e-9)

def seg_intersect(a, b, c, d):
    o1, o2, o3, o4 = orient(a, b, c), orient(a, b, d), orient(c, d, a), orient(c, d, b)
    if o1 != o2 and o3 != o4: return True
    return ((o1 == 0 and on_seg(c, a, b)) or (o2 == 0 and on_seg(d, a, b)) or
            (o3 == 0 and on_seg(a, c, d)) or (o4 == 0 and on_seg(b, c, d)))

def in_ring(pt, ring):
    inside, j = False, len(ring)-1
    for i in range(len(ring)):
        xi, yi = ring[i]; xj, yj = ring[j]
        if ((yi > pt[1]) != (yj > pt[1])) and pt[0] < (xj-xi)*(pt[1]-yi)/(yj-yi)+xi:
            inside = not inside
        j = i
    return inside

def pt_poly_dist(p, ring):
    """0 if inside/on boundary, else min distance to edges."""
    d = min(pt_seg(p, ring[i], ring[(i+1) % len(ring)])[0] for i in range(len(ring)))
    if d < 1e-9 or in_ring(p, ring): return 0.0
    return d

def seg_cross_point(a, b, c, d):
    r = (b[0]-a[0], b[1]-a[1]); s2 = (d[0]-c[0], d[1]-c[1])
    den = r[0]*s2[1]-r[1]*s2[0]
    if abs(den) < 1e-12: return a
    t = ((c[0]-a[0])*s2[1]-(c[1]-a[1])*s2[0])/den
    t = max(0.0, min(1.0, t))
    return (a[0]+t*r[0], a[1]+t*r[1])

def poly_dist(A, B):
    """(dist, pa, pb). Intersection/containment FIRST -> 0 (v57 bug fix).
    On intersection pa=pb=actual crossing point (not far vertices)."""
    for i in range(len(A)):
        for j in range(len(B)):
            if seg_intersect(A[i], A[(i+1) % len(A)], B[j], B[(j+1) % len(B)]):
                q = seg_cross_point(A[i], A[(i+1) % len(A)], B[j], B[(j+1) % len(B)])
                return 0.0, q, q
    if in_ring(A[0], B): return 0.0, A[0], A[0]
    if in_ring(B[0], A): return 0.0, B[0], B[0]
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

def bbox(ring):
    xs = [p[0] for p in ring]; ys = [p[1] for p in ring]
    return min(xs), min(ys), max(xs), max(ys)

def interior_point(ring, obstacles=(), step=0.2):
    """Grid point inside ring maximising min(edge dist, obstacle clearance cap 1m)."""
    x0, y0, x1, y1 = bbox(ring); best = None
    nx = max(2, int((x1-x0)/step)); ny = max(2, int((y1-y0)/step))
    for i in range(nx+1):
        for j in range(ny+1):
            p = (x0+(x1-x0)*i/nx, y0+(y1-y0)*j/ny)
            if not in_ring(p, ring): continue
            d = min(pt_seg(p, ring[k], ring[(k+1) % len(ring)])[0] for k in range(len(ring)))
            for ob in obstacles:
                d = min(d, pt_poly_dist(p, ob["ring"]), 1.0)
            if best is None or d > best[0]: best = (d, p)
    if best is None:  # degenerate ring: vertex average fallback
        return (sum(p[0] for p in ring)/len(ring), sum(p[1] for p in ring)/len(ring)), 0.0
    return best[1], round(best[0], 3)

# ---------------- checker core ----------------
def sample_path(points, ds=DS):
    """points: [(x,y),...] -> [(x,y,arc),...]"""
    out = [(points[0][0], points[0][1], 0.0)]; arc = 0.0
    for s in range(len(points)-1):
        p, q = points[s], points[s+1]
        L = math.hypot(q[0]-p[0], q[1]-p[1]); n = max(1, int(math.ceil(L/ds)))
        for i in range(1, n+1):
            out.append((p[0]+(q[0]-p[0])*i/n, p[1]+(q[1]-p[1])*i/n, arc+L*i/n))
        arc += L
    return out, arc

def stair_profile(arc, total, z0, z1, centre_arc):
    """Continuous Z: flat, then treads of TREAD with risers |dz|/steps,
    transition centred at centre_arc. Returns (z, steps, riser, run)."""
    dz = z1-z0
    if abs(dz) < 1e-9: return z0, 0, 0.0, 0.0
    steps = math.ceil(abs(dz)/MAX_RISER); riser = dz/steps; run = steps*TREAD
    start = centre_arc - run/2
    if arc <= start: return z0, steps, riser, run
    if arc >= start+run: return z1, steps, riser, run
    k = int((arc-start)//TREAD)          # tread index 0..steps-1
    return z0 + riser*(k+1), steps, riser, run

def check_route(points, z0, z1, centre_arc, obstacles, support_polys,
                virtual_segments=(), ceiling_z=None, opening=None):
    """Separate verdicts. obstacles: [{pid,ring,ground,roof}].
    support_polys: [ring]; virtual_segments: [(a,b,half_w)] assumed structure.
    ceiling_z: absolute ceiling height or None=unknown.
    opening: (width_m,height_m) or None=unknown."""
    samples, total = sample_path(points)
    # obstacle prefilter by path bbox
    px = [p[0] for p in points]; py = [p[1] for p in points]
    pb = (min(px)-3.0, min(py)-3.0, max(px)+3.0, max(py)+3.0)
    obs = [o for o in obstacles
           if not (o["bbox"][2] < pb[0] or o["bbox"][0] > pb[2] or
                   o["bbox"][3] < pb[1] or o["bbox"][1] > pb[3])]
    cap_fail = []; min_clear = 1e9; worst = None
    sup_deck = sup_virt = 0; unsup_len = 0.0; prev_arc = 0.0
    zs = []; head_fail = 0; point_coll = 0
    for (x, y, arc) in samples:
        z, steps, riser, run = stair_profile(arc, total, z0, z1, centre_arc)
        zs.append(z)
        for o in obs:
            if o["roof"] <= z or o["ground"] >= z+HEADROOM: continue
            # bbox quick reject: clearance certainly >= RADIUS
            bx0, by0, bx1, by1 = o["bbox"]
            if x < bx0-RADIUS or x > bx1+RADIUS or y < by0-RADIUS or y > by1+RADIUS:
                # still need exact min only if it could beat current min
                dbb = math.hypot(max(bx0-x, 0, x-bx1), max(by0-y, 0, y-by1))
                if dbb >= min_clear: continue
            d = pt_poly_dist((x, y), o["ring"])
            if d < min_clear: min_clear, worst = d, (o["pid"], round(x, 2), round(y, 2), round(z, 2))
            if d == 0.0: point_coll += 1
            if d < RADIUS - 1e-9:
                cap_fail.append((o["pid"], round(x, 2), round(y, 2), round(z, 2), round(d, 3)))
                break
        inside = any(pt_poly_dist((x, y), r) == 0.0 for r in support_polys)
        virt = False
        if not inside:
            for a, b, hw in virtual_segments:
                d, q = pt_seg((x, y), a, b)
                # projection must lie between a and b (pt_seg clamps; check ends)
                if d <= hw and q not in (a, b): virt = True; break
                if d <= hw and math.hypot(x-a[0], y-a[1]) <= hw: virt = True; break
        if inside: sup_deck += 1
        elif virt: sup_virt += 1
        else: unsup_len += arc-prev_arc
        prev_arc = arc
        if ceiling_z is not None and ceiling_z - z < HEADROOM - 1e-9: head_fail += 1
    n = len(samples)
    max_jump = max((abs(zs[i+1]-zs[i]) for i in range(n-1)), default=0.0)
    _, steps, riser, run = stair_profile(0, total, z0, z1, centre_arc)
    fail_pids = sorted({f[0] for f in cap_fail})
    return dict(
        length_m=round(total, 2), samples=n,
        capsule=dict(radius_m=RADIUS,
                     verdict="FAIL" if cap_fail else "PASS_vs_third_buildings_only",
                     min_clearance_m=round(min_clear, 3) if min_clear < 1e8 else None,
                     worst=worst, fail_samples=len(cap_fail),
                     fail_pids=fail_pids, fail_examples=cap_fail[:5],
                     note="host interiors/partitions excluded [unknown]; not a corridor-width check"),
        legacy_point_probe=dict(collision_samples=point_coll,
                                note="point probe only; width/headroom NOT checked by this"),
        support=dict(verdict=("PASS_deck" if sup_virt == 0 and unsup_len < DS else
                              "PASS_only_with_virtual_structure[estimate]" if unsup_len < DS
                              else "FAIL_unsupported"),
                     deck_fraction=round(sup_deck/n, 3),
                     virtual_fraction=round(sup_virt/n, 3),
                     unsupported_length_m=round(unsup_len, 2)),
        continuous_z=dict(z0=round(z0, 2), z1=round(z1, 2), dz_m=round(z1-z0, 3),
                          steps=steps, riser_m=round(abs(riser), 3), tread_m=TREAD,
                          stair_run_m=round(run, 2),
                          max_sample_jump_m=round(max_jump, 3),
                          verdict="PASS" if max_jump <= MAX_RISER+1e-9 else "FAIL",
                          note="stair placement along path is a working assumption [estimate]"),
        headroom=dict(required_m=HEADROOM,
                      verdict=("UNKNOWN_ceiling" if ceiling_z is None else
                               "FAIL" if head_fail else "PASS"),
                      fail_samples=head_fail),
        opening=dict(verdict=("UNKNOWN" if opening is None else
                              "PASS" if opening[0] >= 2*RADIUS and opening[1] >= HEADROOM else "FAIL"),
                     width_m=None if opening is None else opening[0],
                     height_m=None if opening is None else opening[1],
                     required_width_m=2*RADIUS, required_height_m=HEADROOM))

# ---------------- control tests (synthetic) ----------------
def rect(x0, y0, x1, y1): return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
def ob(pid, ring, ground=-10, roof=10):
    return dict(pid=pid, ring=ring, ground=ground, roof=roof, bbox=bbox(ring))

def control_tests():
    tests = []
    def add(name, expected, got, detail=""):
        tests.append(dict(name=name, expected=expected, got=got,
                          ok=(expected == got), detail=detail))
    # poly_dist intersection / containment / separation
    add("poly_dist overlapping squares = 0", 0.0,
        poly_dist(rect(0, 0, 2, 2), rect(1, 1, 3, 3))[0])
    add("poly_dist containment = 0", 0.0,
        poly_dist(rect(0, 0, 4, 4), rect(1, 1, 2, 2))[0])
    add("poly_dist separated by 1.0m", 1.0,
        round(poly_dist(rect(0, 0, 1, 1), rect(2, 0, 3, 1))[0], 6))
    add("poly_dist touching = 0", 0.0,
        poly_dist(rect(0, 0, 1, 1), rect(1, 0, 2, 1))[0])
    # opening width: wall x in [0,0.2], gap centred y=0
    for w, exp in [(0.5, "FAIL"), (0.8, "PASS_vs_third_buildings_only")]:
        walls = [ob("wall_lo", rect(0, -3, 0.2, -w/2)), ob("wall_hi", rect(0, w/2, 0.2, 3))]
        r = check_route([(-2, 0), (2, 0)], 0, 0, 2.0, walls,
                        [rect(-3, -3, 3, 3)], opening=(w, 2.1))
        add(f"opening width {w}m capsule", exp, r["capsule"]["verdict"],
            f"min_clearance={r['capsule']['min_clearance_m']}")
        add(f"opening width {w}m opening-check",
            "FAIL" if w < 0.6 else "PASS", r["opening"]["verdict"])
    # point probe passes but capsule fails (path 0.2m from wall)
    r = check_route([(-2, 0), (2, 0)], 0, 0, 2.0,
                    [ob("wall", rect(0, 0.2, 0.2, 3))], [rect(-3, -3, 3, 3)])
    add("path 0.2m from wall: point probe 0 collisions", 0,
        r["legacy_point_probe"]["collision_samples"])
    add("path 0.2m from wall: capsule FAIL", "FAIL", r["capsule"]["verdict"],
        f"min_clearance={r['capsule']['min_clearance_m']}")
    r = check_route([(-2, 0), (2, 0)], 0, 0, 2.0,
                    [ob("wall", rect(0, 0.4, 0.2, 3))], [rect(-3, -3, 3, 3)])
    add("path 0.4m from wall: capsule PASS", "PASS_vs_third_buildings_only",
        r["capsule"]["verdict"], f"min_clearance={r['capsule']['min_clearance_m']}")
    # support: floor present / missing middle
    r = check_route([(-2, 0), (2, 0)], 0, 0, 2.0, [], [rect(-3, -1, 3, 1)])
    add("floor present: support PASS_deck", "PASS_deck", r["support"]["verdict"])
    r = check_route([(-2, 0), (2, 0)], 0, 0, 2.0, [],
                    [rect(-3, -1, -0.5, 1), rect(0.5, -1, 3, 1)])
    add("floor missing 1m: support FAIL", "FAIL_unsupported", r["support"]["verdict"],
        f"unsupported={r['support']['unsupported_length_m']}m")
    r = check_route([(-2, 0), (2, 0)], 0, 0, 2.0, [],
                    [rect(-3, -1, -0.5, 1), rect(0.5, -1, 3, 1)],
                    virtual_segments=[((-0.5, 0), (0.5, 0), BRIDGE_HALF_W)])
    add("floor missing + virtual bridge: support virtual-only",
        "PASS_only_with_virtual_structure[estimate]", r["support"]["verdict"])
    # ceiling headroom
    for ceil, exp in [(1.8, "FAIL"), (2.2, "PASS")]:
        r = check_route([(-2, 0), (2, 0)], 0, 0, 2.0, [], [rect(-3, -1, 3, 1)],
                        ceiling_z=ceil)
        add(f"ceiling {ceil}m headroom", exp, r["headroom"]["verdict"])
    # opening height separate from width
    r = check_route([(-2, 0), (2, 0)], 0, 0, 2.0, [], [rect(-3, -1, 3, 1)],
                    opening=(0.9, 1.8))
    add("opening 0.9w x 1.8h: opening FAIL (height)", "FAIL", r["opening"]["verdict"])
    # continuous Z: dz 1.34 -> 7 steps riser .191 PASS; forced single jump FAIL
    r = check_route([(0, 0), (6, 0)], 18.79, 17.45, 3.0, [], [rect(-1, -1, 7, 1)])
    add("stair dz-1.34: 7 steps", 7, r["continuous_z"]["steps"],
        f"riser={r['continuous_z']['riser_m']} run={r['continuous_z']['stair_run_m']}")
    add("stair dz-1.34: continuous-Z PASS", "PASS", r["continuous_z"]["verdict"],
        f"max_jump={r['continuous_z']['max_sample_jump_m']}")
    # dz too large for available run: transition clipped by path ends -> jump at ends
    r = check_route([(0, 0), (1, 0)], 0, -2.05, 0.5, [], [rect(-1, -1, 2, 1)])
    add("dz-2.05 in 1m path: run 3.08m exceeds path (flagged)",
        True, r["continuous_z"]["stair_run_m"] > r["length_m"],
        f"run={r['continuous_z']['stair_run_m']} length={r['length_m']} "
        f"max_jump={r['continuous_z']['max_sample_jump_m']}")
    # obstacle below/above walker z-band ignored; intersecting band counted
    r = check_route([(-2, 0), (2, 0)], 5, 5, 2.0,
                    [ob("low", rect(0, -1, 0.2, 1), ground=0, roof=4.9)],
                    [rect(-3, -1, 3, 1)])
    add("obstacle roof below feet: capsule PASS", "PASS_vs_third_buildings_only",
        r["capsule"]["verdict"])
    r = check_route([(-2, 0), (2, 0)], 5, 5, 2.0,
                    [ob("tall", rect(0, -1, 0.2, 1), ground=0, roof=20)],
                    [rect(-3, -1, 3, 1)])
    add("obstacle crossing z-band: capsule FAIL", "FAIL", r["capsule"]["verdict"])
    return tests

# ---------------- real data ----------------
FP = json.load(open(f"{DEV}/building-overlap-v45.json"))["footprints"]
FP = {k: [tuple(p) for p in v] for k, v in FP.items()}
slabs = {b["pid"]: b for b in json.load(open(f"{DEV}/slabs-all-v50.json"))["buildings"]}
n19 = json.load(open(f"{DEV}/north19-circ-v49.json"))
v57 = json.load(open(f"{DEV}/ab-quarantine-v57.json"))
v56 = json.load(open(f"{DEV}/sectionA-v56.json"))
rows = {r["d04_id"]: r for r in csv.DictReader(open(f"{DEV}/correspondence_d04_19_buildings.csv"))}
deck_z = {(d["d04"], d["pid"]): d["deck_z"] for d in n19["decks"]}

def pieces(d04):
    r = rows[d04]; ids = r["building_ids"].split(";")
    grounds = [float(x) for x in r["ground_m_v16"].split(";")]
    out = []
    for i, pid in enumerate(ids):
        g = grounds[min(i, len(grounds)-1)]
        out.append(dict(pid=pid, ring=FP[pid], ground=g,
                        deck_z=deck_z.get((d04, pid), round(g+3*2.65, 2)),
                        area=round(abs(signed_area(FP[pid])), 2)))
    return out

ALL_OBS = [dict(pid=pid, ring=ring, ground=slabs[pid]["ground_m"],
                roof=slabs[pid]["roof_z_m"], bbox=bbox(ring))
           for pid, ring in FP.items() if pid in slabs]

def obstacles_excluding(d04s):
    host = {p["pid"] for d in d04s for p in pieces(d)}
    return [o for o in ALL_OBS if o["pid"] not in host], host

QUARANTINE4 = {"KWC_BLD_234_F12", "KWC_BLD_242_F12", "KWC_BLD_240_F10", "KWC_BLD_246_F10"}

def overlap_area(A, B, step=0.1):
    """Approx intersection area by grid sampling [estimate]."""
    ax0, ay0, ax1, ay1 = bbox(A); bx0, by0, bx1, by1 = bbox(B)
    x0, y0, x1, y1 = max(ax0, bx0), max(ay0, by0), min(ax1, bx1), min(ay1, by1)
    if x1 <= x0 or y1 <= y0: return 0.0
    cnt = 0; tot = 0
    nx = max(1, int((x1-x0)/step)); ny = max(1, int((y1-y0)/step))
    for i in range(nx):
        for j in range(ny):
            p = (x0+(i+0.5)*(x1-x0)/nx, y0+(j+0.5)*(y1-y0)/ny); tot += 1
            if in_ring(p, A) and in_ring(p, B): cnt += 1
    return round(cnt/tot*(x1-x0)*(y1-y0), 3)

def capsule_sensitivity(pts, z0, z1, centre, obs, support, virt, host_rings):
    """Sensitivity only (NOT a replacement verdict): many of the 317 pieces
    are subdivision fragments whose footprints overlap the host deck, so
    treating every third piece as solid may over-block. Show capsule result
    (a) excluding quarantine-4 slivers, (b) excluding third pieces that
    overlap a host footprint by >0.05 m2 (fragment-overlap artefacts).
    Genuinely adjacent (touching, zero overlap area) buildings stay in."""
    out = {}
    variants = {
        "excl_quarantine4": [o for o in obs if o["pid"] not in QUARANTINE4],
        "excl_host_overlapping_fragments": None}
    keep = []
    for o in obs:
        ov = max((overlap_area(o["ring"], hr) for hr in host_rings), default=0.0)
        o["_host_overlap_m2"] = ov
        if ov <= 0.05: keep.append(o)
    variants["excl_host_overlapping_fragments"] = keep
    for name, oo in variants.items():
        r = check_route(pts, z0, z1, centre, oo, support, virt)
        out[name] = dict(capsule_verdict=r["capsule"]["verdict"],
                         min_clearance_m=r["capsule"]["min_clearance_m"],
                         min_clearance_note=("null = no obstacle within 3m path-bbox prefilter"
                                             if r["capsule"]["min_clearance_m"] is None else None),
                         fail_samples=r["capsule"]["fail_samples"],
                         fail_pids=r["capsule"]["fail_pids"])
    out["host_overlap_m2_of_fail_pids"] = {
        o["pid"]: o.get("_host_overlap_m2") for o in obs}
    return out

def closest_pair(a, b):
    best = None
    for pa in pieces(a):
        for pb in pieces(b):
            d, qa, qb = poly_dist(pa["ring"], pb["ring"])
            if best is None or d < best[0]: best = (d, pa, pb, qa, qb)
    return best

def representative(d04):
    return max(pieces(d04), key=lambda p: p["area"])

def approach_point(piece, q, length, obstacles):
    """Point inside piece within ~length of boundary point q, maximising
    clearance (edge + third buildings). Connector-local check: we do NOT
    traverse the whole building interior [unknown]."""
    ring = piece["ring"]; best = None; step = 0.1
    n = int(length/step)
    for i in range(-n, n+1):
        for j in range(-n, n+1):
            p = (q[0]+i*step, q[1]+j*step)
            d = math.hypot(p[0]-q[0], p[1]-q[1])
            if d > length or d < 0.3 or not in_ring(p, ring): continue
            clear = min(pt_seg(p, ring[k], ring[(k+1) % len(ring)])[0]
                        for k in range(len(ring)))
            for o in obstacles:
                bx0, by0, bx1, by1 = o["bbox"]
                if p[0] < bx0-1 or p[0] > bx1+1 or p[1] < by0-1 or p[1] > by1+1: continue
                clear = min(clear, pt_poly_dist(p, o["ring"]))
            score = min(clear, 0.6) - 0.05*abs(d-length)
            if best is None or score > best[0]: best = (score, p, clear)
    if best is None:
        p, c = interior_point(ring, obstacles)
        return p, c
    return best[1], round(best[2], 3)

def approach_len(dz):
    steps = math.ceil(abs(dz)/MAX_RISER) if dz else 0
    return max(2.0, steps*TREAD/2 + 1.0)

def route_straight(a, b, pair=None, extra_support_d04=(), waypoints=(), explicit_pts=None):
    """Approach point in A (stair-run/2+1m from boundary) -> boundary ->
    approach point in B. Local connector check, not whole-interior traverse.
    Stair transition centred at arc of boundary midpoint (projected)."""
    if pair is None: pair = closest_pair(a, b)
    gap, pa, pb, qa, qb = pair
    obs, host = obstacles_excluding([a, b, *extra_support_d04])
    near = [o for o in obs if not (o["bbox"][2] < min(qa[0], qb[0])-15 or
            o["bbox"][0] > max(qa[0], qb[0])+15 or o["bbox"][3] < min(qa[1], qb[1])-15 or
            o["bbox"][1] > max(qa[1], qb[1])+15)]
    L = approach_len(pb["deck_z"]-pa["deck_z"])
    start, start_clear = approach_point(pa, qa, L, near)
    end, end_clear = approach_point(pb, qb, L, near)
    if explicit_pts is not None:
        pts = explicit_pts; start, end = pts[0], pts[-1]
    elif waypoints:
        pts = [start, *waypoints, end]
    else:
        pts = [start, qa, qb, end] if gap > 1e-6 else [start, qa, end]
    samples, total = sample_path(pts)
    mid = ((qa[0]+qb[0])/2, (qa[1]+qb[1])/2)
    centre = min(samples, key=lambda s: math.hypot(s[0]-mid[0], s[1]-mid[1]))[2]
    support = [p["ring"] for d in [a, b, *extra_support_d04] for p in pieces(d)]
    virt = [(qa, qb, BRIDGE_HALF_W)] if gap > 1e-6 else []
    r = check_route(pts, pa["deck_z"], pb["deck_z"], centre, obs, support, virt)
    host_rings = [p["ring"] for d in [a, b, *extra_support_d04] for p in pieces(d)]
    sens = capsule_sensitivity(pts, pa["deck_z"], pb["deck_z"], centre, obs,
                               support, virt, host_rings)
    sens["host_overlap_m2_of_fail_pids"] = {
        pid: sens["host_overlap_m2_of_fail_pids"].get(pid)
        for pid in r["capsule"]["fail_pids"]}
    r["capsule_sensitivity"] = sens
    r.update(dict(a=a, b=b, piece_a=pa["pid"], piece_b=pb["pid"],
                  gap_m=round(gap, 3), qa=[round(qa[0], 2), round(qa[1], 2)],
                  qb=[round(qb[0], 2), round(qb[1], 2)],
                  start=[round(start[0], 2), round(start[1], 2)],
                  end=[round(end[0], 2), round(end[1], 2)],
                  start_clearance_m=start_clear, end_clearance_m=end_clear,
                  path=[[round(x, 2), round(y, 2)] for x, y in pts]))
    return r

def astar_detour(a, b, cell=0.25, exclude_fragments=False):
    """Grid A*: traversable = inside A/B deck support (or virtual bridge
    corridor) AND >=RADIUS from third buildings. Virtual probe only."""
    gap, pa, pb, qa, qb = closest_pair(a, b)
    obs, _ = obstacles_excluding([a, b])
    support = [p["ring"] for d in (a, b) for p in pieces(d)]
    near = [o for o in obs if not (o["bbox"][2] < min(qa[0], qb[0])-20 or
            o["bbox"][0] > max(qa[0], qb[0])+20 or o["bbox"][3] < min(qa[1], qb[1])-20 or
            o["bbox"][1] > max(qa[1], qb[1])+20)]
    if exclude_fragments:
        host_rings = [p["ring"] for d in (a, b) for p in pieces(d)]
        near = [o for o in near
                if max((overlap_area(o["ring"], hr) for hr in host_rings), default=0.0) <= 0.05]
        obs = near
    L = approach_len(pb["deck_z"]-pa["deck_z"])
    start, _ = approach_point(pa, qa, L, near)
    end, _ = approach_point(pb, qb, L, near)
    # local window around the boundary (connector check, not whole interior)
    mx, my = (qa[0]+qb[0])/2, (qa[1]+qb[1])/2
    W = L + 4.0
    x0, x1, y0, y1 = mx-W, mx+W, my-W, my+W
    nx, ny = int((x1-x0)/cell)+1, int((y1-y0)/cell)+1
    if nx*ny > 120000:
        return dict(verdict="SKIPPED_grid_too_large", cells=nx*ny)
    def centre(i, j): return (x0+(i+0.5)*cell, y0+(j+0.5)*cell)
    def traversable_pt(p):
        sup = any(pt_poly_dist(p, r) == 0.0 for r in support)
        if not sup and gap > 1e-6:
            d, q = pt_seg(p, qa, qb)
            sup = d <= BRIDGE_HALF_W
        if not sup: return False
        for o in near:
            bx0, by0, bx1, by1 = o["bbox"]
            if p[0] < bx0-RADIUS or p[0] > bx1+RADIUS or p[1] < by0-RADIUS or p[1] > by1+RADIUS:
                continue
            if pt_poly_dist(p, o["ring"]) < RADIUS: return False
        return True
    def traversable(i, j):
        return traversable_pt(centre(i, j))
    def nearest_cell(p):
        ci = int((p[0]-x0)/cell); cj = int((p[1]-y0)/cell)
        for rad in range(0, 40):
            cands = [(ci+di, cj+dj) for di in range(-rad, rad+1) for dj in range(-rad, rad+1)
                     if max(abs(di), abs(dj)) == rad]
            cands = [c for c in cands if 0 <= c[0] < nx and 0 <= c[1] < ny and traversable(*c)]
            if cands:
                return min(cands, key=lambda c: math.hypot(centre(*c)[0]-p[0], centre(*c)[1]-p[1]))
        return None
    s, t = nearest_cell(start), nearest_cell(end)
    if s is None or t is None:
        return dict(verdict="NO_TRAVERSABLE_START_OR_END", cell_m=cell)
    openh = [(0.0, s)]; came = {s: None}; cost = {s: 0.0}
    def heur(c): return math.hypot(c[0]-t[0], c[1]-t[1])*cell
    found = False
    while openh:
        _, u = heapq.heappop(openh)
        if u == t: found = True; break
        for di, dj in [(1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)]:
            v = (u[0]+di, u[1]+dj)
            if not (0 <= v[0] < nx and 0 <= v[1] < ny): continue
            if v not in cost and not traversable(*v): continue
            midp = ((centre(*u)[0]+centre(*v)[0])/2, (centre(*u)[1]+centre(*v)[1])/2)
            if not traversable_pt(midp): continue
            nc = cost[u] + cell*math.hypot(di, dj)
            if v not in cost or nc < cost[v]:
                cost[v] = nc; came[v] = u
                heapq.heappush(openh, (nc+heur(v), v))
    if not found:
        return dict(verdict="NO_PATH_support_constrained_capsule", cell_m=cell,
                    note="no grid path inside A/B decks keeping 0.30m from third buildings")
    path = []; u = t
    while u is not None: path.append(centre(*u)); u = came[u]
    path.reverse()
    # simplify collinear-ish: keep every 4th + ends for checker input
    pts = [start] + path + [end]  # full grid path; simplification cut corners in recheck
    samples, total = sample_path(pts)
    mid = ((qa[0]+qb[0])/2, (qa[1]+qb[1])/2)
    centre_arc = min(samples, key=lambda s2: math.hypot(s2[0]-mid[0], s2[1]-mid[1]))[2]
    virt = [(qa, qb, BRIDGE_HALF_W)] if gap > 1e-6 else []
    r = check_route(pts, pa["deck_z"], pb["deck_z"], centre_arc, obs, support, virt)
    r.update(dict(verdict="PATH_FOUND_virtual_probe_only", cell_m=cell,
                  grid_path_points=len(path),
                  path=[[round(x, 2), round(y, 2)] for x, y in pts]))
    return r

# ---------------- main ----------------
def main():
    base_sha = sha(f"{DEV}/kowloon-base-v30.blend")
    tests = control_tests()
    # step connectors: |dz|>1 in original ledger (dedup by pair, keep all rows)
    orig = defaultdict(list)
    for c in n19["connectors"]:
        orig[tuple(sorted([c["a"], c["b"]]))].append(c)
    step_pairs = []
    seen = set()
    for c in n19["connectors"]:
        key = tuple(sorted([c["a"], c["b"]]))
        if key in seen: continue
        if any(abs(x["dz_m"]) > 1.0 for x in orig[key]):
            seen.add(key); step_pairs.append((c["a"], c["b"]))
    # WA-WC: original rows -0.86/-1.06 -> included (one row >1)
    v57_by_pair = {(s["a"], s["b"]): s for s in v57["pedestrian_step_connectors"]}

    routes = []
    for a, b in step_pairs:
        r = route_straight(a, b)
        ra, rb = representative(a), representative(b)
        dz_rep = round(rb["deck_z"]-ra["deck_z"], 3)
        orig_rows = orig[tuple(sorted([a, b]))]
        r["step_table"] = dict(
            original_connector_rows=[dict(gap_m=x["gap_m"], dz_m=x["dz_m"],
                steps=math.ceil(abs(x["dz_m"])/MAX_RISER)) for x in orig_rows],
            representative_piece=dict(piece_a=ra["pid"], piece_b=rb["pid"],
                dz_m=dz_rep, steps=math.ceil(abs(dz_rep)/MAX_RISER),
                note="v57 method: largest piece per D04"),
            closest_piece_pair=dict(piece_a=r["piece_a"], piece_b=r["piece_b"],
                gap_m=r["gap_m"], dz_m=r["continuous_z"]["dz_m"],
                steps=r["continuous_z"]["steps"]))
        r["evidence"] = orig_rows[0]["evidence"]
        r["legacy_v57_point_probe"] = v57_by_pair.get((a, b)) or v57_by_pair.get((b, a))
        r["astar_support_constrained"] = astar_detour(a, b)
        r["overall"] = ("FAIL_capsule_third_building" if r["capsule"]["verdict"] == "FAIL"
                        else "NO_CAPSULE_FAIL_but_opening/ceiling/support-structure UNKNOWN"
                             " - walkability NOT asserted")
        routes.append(r)

    # detour candidates for the 4 v57-collision routes
    collision4 = [("K3", "WA"), ("K3", "QL"), ("K5B", "QL"), ("S", "QL")]
    # intermediate two-hop candidates from connector graph
    adj = defaultdict(set)
    for c in n19["connectors"]:
        adj[c["a"]].add(c["b"]); adj[c["b"]].add(c["a"])
    detours = {}
    for a, b in collision4:
        cands = []
        base = route_straight(a, b)
        cands.append(dict(kind="straight_closest_piece_pair", result=base))
        # alternative piece pairs
        for pa in pieces(a):
            for pb in pieces(b):
                if pa["pid"] == base["piece_a"] and pb["pid"] == base["piece_b"]: continue
                d, qa, qb = poly_dist(pa["ring"], pb["ring"])
                cands.append(dict(kind=f"alt_piece_pair {pa['pid']}->{pb['pid']} gap={round(d,3)}",
                                  result=route_straight(a, b, pair=(d, pa, pb, qa, qb))))
        # perpendicular waypoint offsets of boundary midpoint
        qa, qb = base["qa"], base["qb"]
        mx, my = (qa[0]+qb[0])/2, (qa[1]+qb[1])/2
        dx, dy = base["end"][0]-base["start"][0], base["end"][1]-base["start"][1]
        L = math.hypot(dx, dy) or 1; px, py = -dy/L, dx/L
        for off in (-3.0, -1.5, 1.5, 3.0):
            wp = [(mx+px*off, my+py*off)]
            cands.append(dict(kind=f"waypoint_offset_{off:+.1f}m_virtual",
                              result=route_straight(a, b, waypoints=wp)))
        # two-hop via intermediate D04 (connector-graph neighbours of both)
        for mid_d04 in sorted(adj[a] & adj[b]):
            g1, p_a, p_m1, q_a, q_m1 = closest_pair(a, mid_d04)
            g2, p_m2, p_b, q_m2, q_b = closest_pair(mid_d04, b)
            obs_tmp, _ = obstacles_excluding([a, b, mid_d04])
            L = approach_len(base["continuous_z"]["dz_m"])
            s_pt, _ = approach_point(p_a, q_a, L, obs_tmp)
            e_pt, _ = approach_point(p_b, q_b, L, obs_tmp)
            pts = [s_pt, q_a, q_m1, q_m2, q_b, e_pt]
            cands.append(dict(kind=f"two_hop_via_{mid_d04}_candidate_connectors[estimate]",
                              result=route_straight(a, b, extra_support_d04=(mid_d04,),
                                                    explicit_pts=pts)))
        # A* support-constrained
        cands.append(dict(kind="astar_support_constrained_capsule_virtual",
                          result=astar_detour(a, b)))
        cands.append(dict(kind="astar_excl_host_overlapping_fragments_sensitivity_virtual",
                          result=astar_detour(a, b, exclude_fragments=True)))
        def rank(c):
            r = c["result"]
            if "capsule" not in r: return (3, 0, 0)
            return (0 if r["capsule"]["verdict"] != "FAIL" else 1,
                    -r["support"]["deck_fraction"]-r["support"]["virtual_fraction"],
                    r["length_m"])
        cands.sort(key=rank)
        detours[f"{a}-{b}"] = [dict(kind=c["kind"],
            capsule=c["result"].get("capsule", {}).get("verdict", c["result"].get("verdict")),
            min_clearance_m=c["result"].get("capsule", {}).get("min_clearance_m"),
            fail_pids=c["result"].get("capsule", {}).get("fail_pids"),
            support=c["result"].get("support", {}).get("verdict"),
            deck_fraction=c["result"].get("support", {}).get("deck_fraction"),
            unsupported_length_m=c["result"].get("support", {}).get("unsupported_length_m"),
            length_m=c["result"].get("length_m"),
            path=c["result"].get("path")) for c in cands]

    # Section A virtual walk K1->X->K2 (v56 route geometry)
    sec_pts = [tuple(p["xy"]) for p in v56["route"]]
    sec_z = [p["z_m"] for p in v56["route"]]
    obs, _ = obstacles_excluding(["K1", "X", "K2"])
    support = [p["ring"] for d in ("K1", "X", "K2") for p in pieces(d)]
    support += [[tuple(c) for c in s["corners"]] for s in v56["steps"]]
    support += [[tuple(c) for c in br["quad"]] for br in v56["bridges"]]
    # stair transition on segment K1_X_boundary -> step_bottom_X
    samples, total = sample_path(sec_pts)
    bnd = sec_pts[1]
    centre = min(samples, key=lambda s: math.hypot(s[0]-bnd[0], s[1]-bnd[1]))[2]
    # centre the run halfway into the stair segment
    seg_len = math.hypot(sec_pts[2][0]-sec_pts[1][0], sec_pts[2][1]-sec_pts[1][1])
    sec = check_route(sec_pts, sec_z[0], sec_z[-1], centre+seg_len/2, obs, support)
    sec.update(dict(route_ids=[p["id"] for p in v56["route"]],
                    path=[[round(x, 2), round(y, 2)] for x, y in sec_pts],
                    v56_step_count=v56["step_count"], v56_riser_m=v56["riser_m"],
                    note="K1-X/X-K2 existence documented; geometry/opening/ceiling "
                         "estimate/unknown. Virtual walk only, walkability NOT asserted."))
    sec["capsule_sensitivity"] = capsule_sensitivity(
        sec_pts, sec_z[0], sec_z[-1], centre+seg_len/2, obs, support, (),
        [p["ring"] for d in ("K1", "X", "K2") for p in pieces(d)])
    sec["capsule_sensitivity"]["host_overlap_m2_of_fail_pids"] = {
        pid: sec["capsule_sensitivity"]["host_overlap_m2_of_fail_pids"].get(pid)
        for pid in sec["capsule"]["fail_pids"]}
    sec_variants = {}
    for off in (-1.0, -0.5, 0.5, 1.0):
        pts2 = list(sec_pts)
        pts2[4] = (pts2[4][0], pts2[4][1]+off)  # X-K2 bridge midpoint shift (virtual)
        rv = check_route(pts2, sec_z[0], sec_z[-1], centre+seg_len/2, obs, support)
        sec_variants[f"bridge_mid_y{off:+.1f}m"] = dict(
            capsule_verdict=rv["capsule"]["verdict"],
            min_clearance_m=rv["capsule"]["min_clearance_m"],
            fail_pids=rv["capsule"]["fail_pids"],
            support_verdict=rv["support"]["verdict"],
            unsupported_length_m=rv["support"]["unsupported_length_m"])
    sec["bridge_shift_variants_virtual"] = sec_variants
    # sub-segments K1->X (stair) and X->K2 (flat) separately
    sec_sub = {}
    for name, pts, za, zb in [("K1_to_X", sec_pts[:4], sec_z[0], sec_z[3]),
                              ("X_to_K2", sec_pts[3:], sec_z[3], sec_z[-1])]:
        s2, _ = sample_path(pts)
        c2 = s2[len(s2)//2][2]
        sec_sub[name] = check_route(pts, za, zb, c2, obs, support)

    out = dict(
        version="v58 walker checker redo 2026-12-13",
        base="kowloon-base-v30.blend", base_sha256=base_sha,
        audit_of="v57: WALKER_W unused, point probe only, no continuous Z, "
                 "support/opening unevaluated. Legacy collision-0 kept as "
                 "point-probe result only, NOT width/headroom checked.",
        footprint_source="building-overlap-v45.json footprints (317 rings); "
                         "no footprints-v45.json file exists",
        thresholds_working_assumptions=dict(capsule_radius_m=RADIUS, headroom_m=HEADROOM,
            max_riser_m=MAX_RISER, tread_m=TREAD, bridge_half_width_m=BRIDGE_HALF_W,
            sample_spacing_m=DS),
        limitations=["host interiors/partitions excluded from capsule obstacles [unknown]",
                     "openings and ceilings unknown for all real routes",
                     "deck = whole footprint ring [estimate geometry]; corridor position unknown",
                     "stair/bridge placement virtual [estimate]; unknown openings not historicised",
                     "walkability is NOT asserted for any route"],
        control_tests=tests,
        control_tests_passed=f"{sum(t['ok'] for t in tests)}/{len(tests)}",
        step_routes=routes, detour_candidates=detours,
        sectionA_virtual_walk=sec, sectionA_subsegments=sec_sub)
    json.dump(out, open(f"{DEV}/walker-v58.json", "w"), ensure_ascii=False, indent=1)

    # ---- figure ----
    import matplotlib; matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(2, 2, figsize=(15, 12))
    ax = axes[0][0]
    for d04 in rows:
        for p in pieces(d04):
            ring = p["ring"] + [p["ring"][0]]
            ax.plot([q[0] for q in ring], [q[1] for q in ring], color="0.75", lw=0.8)
        rp = representative(d04)
        cx = sum(q[0] for q in rp["ring"])/len(rp["ring"])
        cy = sum(q[1] for q in rp["ring"])/len(rp["ring"])
        ax.annotate(d04, (cx, cy), fontsize=7, ha="center")
    for r in routes:
        col = "red" if r["capsule"]["verdict"] == "FAIL" else "green"
        ax.plot([p[0] for p in r["path"]], [p[1] for p in r["path"]], color=col, lw=1.6,
                marker="o", ms=2)
    ax.set_aspect("equal"); ax.set_title("v58 step routes: capsule FAIL=red / no-fail=green\n(third buildings only; opening/ceiling UNKNOWN)")

    ax = axes[0][1]
    for a, b in collision4:
        for d04 in (a, b):
            for p in pieces(d04):
                ring = p["ring"] + [p["ring"][0]]
                ax.plot([q[0] for q in ring], [q[1] for q in ring], color="0.7", lw=0.8)
        cands = detours[f"{a}-{b}"]
        straight = [c for c in cands if c["kind"] == "straight_closest_piece_pair"][0]
        ax.plot([p[0] for p in straight["path"]], [p[1] for p in straight["path"]],
                "r-", lw=1.4, label=f"{a}-{b} straight")
        best = cands[0]
        if best["path"] and best["kind"] != "straight_closest_piece_pair":
            ax.plot([p[0] for p in best["path"]], [p[1] for p in best["path"]],
                    "--", lw=1.4, label=f"{a}-{b} best:{best['kind'][:28]}")
    ax.set_aspect("equal"); ax.legend(fontsize=6)
    ax.set_title("collision-4: straight (red) vs best detour candidate (dashed, virtual)")

    ax = axes[1][0]
    for d04 in ("K1", "X", "K2"):
        for p in pieces(d04):
            ring = p["ring"] + [p["ring"][0]]
            ax.plot([q[0] for q in ring], [q[1] for q in ring], "-", lw=1.2, label=d04)
    for s in v56["steps"]:
        q = s["corners"] + [s["corners"][0]]
        ax.plot([c[0] for c in q], [c[1] for c in q], ":", color="gray", lw=0.7)
    ax.plot([p[0] for p in sec["path"]], [p[1] for p in sec["path"]], "k-o", lw=1.8, ms=3)
    for p, pid in zip(sec["path"], sec["route_ids"]):
        ax.annotate(pid, p, fontsize=6)
    ax.set_aspect("equal"); ax.legend(fontsize=7)
    ax.set_title(f"Section A virtual walk K1->X->K2 capsule={sec['capsule']['verdict']}\n"
                 f"min_clear={sec['capsule']['min_clearance_m']}m support={sec['support']['verdict']}")

    ax = axes[1][1]
    for r in routes:
        samples, total = sample_path([tuple(p) for p in r["path"]])
        mid = ((r["qa"][0]+r["qb"][0])/2, (r["qa"][1]+r["qb"][1])/2)
        centre = min(samples, key=lambda s: math.hypot(s[0]-mid[0], s[1]-mid[1]))[2]
        zs = [stair_profile(s[2], total, r["continuous_z"]["z0"],
                            r["continuous_z"]["z1"], centre)[0] for s in samples]
        ax.plot([s[2] for s in samples], zs, lw=1.2,
                label=f"{r['a']}-{r['b']} dz{r['continuous_z']['dz_m']} steps{r['continuous_z']['steps']}")
    ax.legend(fontsize=7); ax.set_xlabel("arc length m"); ax.set_ylabel("z m")
    ax.set_title("continuous Z stair profiles [estimate placement]")
    plt.tight_layout(); plt.savefig(f"{DEV}/walker-v58-check.png", dpi=130)

    print("control", out["control_tests_passed"])
    for t in tests:
        if not t["ok"]: print("  FAILTEST", t)
    for r in routes:
        print(r["a"], r["b"], "gap", r["gap_m"], "dz", r["continuous_z"]["dz_m"],
              "steps", r["continuous_z"]["steps"], "capsule", r["capsule"]["verdict"],
              "minclear", r["capsule"]["min_clearance_m"], "failpids", r["capsule"]["fail_pids"],
              "support", r["support"]["verdict"], r["support"]["unsupported_length_m"],
              "legacyPt", (r["legacy_v57_point_probe"] or {}).get("probe_collisions"))
    for k, cands in detours.items():
        print(k, [(c["kind"][:40], c["capsule"], c["support"], c["length_m"]) for c in cands[:4]])
    print("sectionA", sec["capsule"], sec["support"], sec["continuous_z"])
    print("sec_sub", {k: (v["capsule"]["verdict"], v["capsule"]["min_clearance_m"],
                          v["support"]["verdict"]) for k, v in sec_sub.items()})
    print("base_sha", base_sha)

if __name__ == "__main__":
    main()
