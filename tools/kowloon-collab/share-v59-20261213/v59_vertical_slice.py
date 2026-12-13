#!/usr/bin/env python3
"""v59 Vertical Slice Phase 1 (RYU-KOWLOON-VERTICALSLICE-20261213-01).

Representative route, separate copy only; base v30 untouched:
  street-level entrance (Tung Tau Tsuen Road level, documented corridor
  level; entrance position inferred) -> approach alley/road deck
  [inferred] -> K1 internal corridor [existence documented, geometry
  inferred] -> 8 steps down [inferred; dz itself is a model-assumption
  difference, not a documented historical step] -> X/K2 corridor
  [existence documented, geometry inferred] -> K2 stair tower
  [temporary candidate, position unknown] -> K2 roof
  [roof opening temporary/unknown].

Ground-level alley access to K1/X/K2 is NOT modelled as fact: in the
current footprint model the only open approach is from the north road;
south/east/west faces are blocked by neighbouring footprints and the
real ground entrance/alley position is unknown (blocker, recorded).

Labels per element: documented (existence only; geometry inferred),
inferred, temporary (switchable collection). Deck notch (v57) is kept
unfilled in the reference decks. Walkability is NOT asserted: capsule
check is vs third buildings only, host interiors/partitions unknown,
and the v58 centroid-route capsule FAIL (min 0.013 m vs 217/225/243)
is retained as a known constraint on the inferred geometry.
"""
import json, csv, math, os, hashlib
DEV = os.path.dirname(os.path.abspath(__file__))
K1_Z, XK2_Z, ROOF_Z = 18.79, 17.45, 49.25
CORR_H, WT = 2.4, 0.15
CX0, CX1 = -12.0, -10.4          # K1 corridor x range, width 1.6 [inferred]
EY0, EY1 = 18.94, 20.54          # X/K2 corridor y range, width 1.6 [inferred]
CX = (CX0 + CX1) / 2             # -11.2
EY = (EY0 + EY1) / 2             # 19.74

elements = []
def box(name, kind, label, x0, x1, y0, y1, z0, z1, note=""):
    elements.append(dict(name=name, kind=kind, label=label, shape="box",
                         box=[round(v, 3) for v in (x0, x1, y0, y1, z0, z1)],
                         note=note))
def beam(name, kind, label, p0, p1, thick=0.05, note=""):
    elements.append(dict(name=name, kind=kind, label=label, shape="beam",
                         p0=[round(v, 3) for v in p0], p1=[round(v, 3) for v in p1],
                         thick=thick, note=note))

# ---------- approach: street entrance + alley/road deck [inferred] ----------
box("approach_deck", "floor", "inferred", -16, -6, 39.9, 48.0, K1_Z-0.3, K1_Z,
    "road-level approach deck; real alley/entrance position unknown")
box("approach_parapet_W", "wall", "inferred", -16, -15.85, 39.9, 48.0, K1_Z, K1_Z+1.0)
box("approach_parapet_E", "wall", "inferred", -6.15, -6, 39.9, 48.0, K1_Z, K1_Z+1.0)
box("approach_parapet_N", "wall", "inferred", -16, -6, 47.85, 48.0, K1_Z, K1_Z+1.0)
# entrance frame, opening 1.6w x 2.3h [temporary]
box("entrance_jamb_W", "opening_frame", "temporary", CX0-WT, CX0, 39.75, 40.05, K1_Z, K1_Z+2.3)
box("entrance_jamb_E", "opening_frame", "temporary", CX1, CX1+WT, 39.75, 40.05, K1_Z, K1_Z+2.3)
box("entrance_lintel", "opening_frame", "temporary", CX0-WT, CX1+WT, 39.75, 40.05, K1_Z+2.3, K1_Z+CORR_H)
box("entrance_sign", "sign", "temporary", CX0-0.3, CX1+0.3, 39.98, 40.08, K1_Z+2.65, K1_Z+3.35,
    "placeholder sign; no historical text claimed")

def corridor_walls(prefix, axis, fixed0, fixed1, lo, hi, z, doors):
    """Walls both sides of a corridor; doors = [(centre, width)] closed
    temporary door leaves with lintels. axis 'y': corridor runs along y,
    walls at x=fixed0/fixed1 (inner faces). axis 'x': runs along x,
    walls at y=fixed0/fixed1."""
    for side, f in enumerate((fixed0, fixed1)):
        out = -WT if side == 0 else WT
        a, b = (f+out, f) if side == 0 else (f, f+out)
        cuts = sorted((c-w/2, c+w/2) for c, w in doors)
        segs, cur = [], lo
        for c0, c1 in cuts:
            if c0 > cur: segs.append((cur, c0))
            cur = max(cur, c1)
        if cur < hi: segs.append((cur, hi))
        for i, (s0, s1) in enumerate(segs):
            if axis == 'y': box(f"{prefix}_wall{side}_{i}", "wall", "inferred", a, b, s0, s1, z, z+CORR_H)
            else: box(f"{prefix}_wall{side}_{i}", "wall", "inferred", s0, s1, a, b, z, z+CORR_H)
        for j, (c, w) in enumerate(doors):
            if axis == 'y':
                box(f"{prefix}_door{side}_{j}", "door_closed", "temporary", a+0.03, b-0.03, c-w/2, c+w/2, z, z+2.1,
                    "closed door placeholder; real door position unknown")
                box(f"{prefix}_doorlintel{side}_{j}", "wall", "inferred", a, b, c-w/2, c+w/2, z+2.1, z+CORR_H)
            else:
                box(f"{prefix}_door{side}_{j}", "door_closed", "temporary", c-w/2, c+w/2, a+0.03, b-0.03, z, z+2.1,
                    "closed door placeholder; real door position unknown")
                box(f"{prefix}_doorlintel{side}_{j}", "wall", "inferred", c-w/2, c+w/2, a, b, z+2.1, z+CORR_H)

# ---------- K1 corridor [existence documented / geometry inferred] ----------
box("K1_corr_floor", "floor", "inferred", CX0, CX1, 24.0, 39.9, K1_Z-0.15, K1_Z)
box("K1_corr_ceiling", "ceiling", "inferred", CX0, CX1, 24.0, 39.9, K1_Z+CORR_H, K1_Z+CORR_H+0.15)
corridor_walls("K1_corr", 'y', CX0, CX1, 21.76, 39.9, K1_Z,
               [(26.0, 0.9), (30.0, 0.9), (34.0, 0.9), (37.5, 0.9)])
# junction + steps down to X level [inferred]
box("junction_landing_floor", "floor", "inferred", CX0, CX1, EY0, 21.76, XK2_Z-0.15, XK2_Z)
box("junction_ceiling", "ceiling", "inferred", CX0, CX1, EY0, 24.0, K1_Z+CORR_H, K1_Z+CORR_H+0.15)
box("junction_wall_W", "wall", "inferred", CX0-WT, CX0, EY1, 24.0, XK2_Z, K1_Z+CORR_H)
box("junction_wall_E", "wall", "inferred", CX1, CX1+WT, EY1, 24.0, XK2_Z, K1_Z+CORR_H)
NSTEP, RISER, TREAD = 8, (K1_Z-XK2_Z)/8, 0.28
for i in range(NSTEP):
    top = K1_Z - (i+1)*RISER
    box(f"K1X_step_{i}", "stair_step", "inferred", CX0, CX1,
        24.0-(i+1)*TREAD, 24.0-i*TREAD, top-0.17, top,
        "level-change expression; dz is model-assumption difference")
for sx in (CX0+0.06, CX1-0.06):
    beam(f"K1X_handrail_{'W' if sx<CX else 'E'}", "handrail", "temporary",
         (sx, 24.0, K1_Z+0.9), (sx, 21.76, XK2_Z+0.9), 0.05)
    for k in range(4):
        y = 24.0 - k*(2.24/3); z = K1_Z - (K1_Z-XK2_Z)*(24.0-y)/2.24
        beam(f"K1X_railpost_{'W' if sx<CX else 'E'}_{k}", "handrail_post", "temporary",
             (sx, y, z), (sx, y, z+0.9), 0.04)

# ---------- X/K2 corridor [existence documented / geometry inferred] ----------
box("XK2_corr_floor", "floor", "inferred", -28.0, CX1, EY0, EY1, XK2_Z-0.15, XK2_Z)
box("XK2_corr_ceiling", "ceiling", "inferred", -28.0, CX1, EY0, EY1, XK2_Z+CORR_H, XK2_Z+CORR_H+0.15)
corridor_walls("XK2_corr", 'x', EY0, EY1, -28.0, CX1, XK2_Z,
               [(-26.8, 0.9), (-21.5, 0.9), (-15.0, 0.9)])
box("XK2_corr_endwall_W", "wall", "inferred", -28.15, -28.0, EY0, EY1, XK2_Z, XK2_Z+CORR_H)

# documented-existence markers at the two connectors: open frames only
# (geometry inferred, switchable; must not block the route visually)
for nm, (fx0, fx1, fy0, fy1, fz0, fz1) in {
        "K1X": (CX0, CX1, 23.19, 23.29, XK2_Z, K1_Z+CORR_H),
        "XK2": (-18.25, -18.15, EY0, EY1, XK2_Z, XK2_Z+CORR_H)}.items():
    note = f"{nm} corridor existence documented; frame geometry inferred, switchable"
    if nm == "K1X":
        box(f"connector_{nm}_postW", "connector_marker", "documented", fx0, fx0+0.08, fy0, fy1, fz0, fz1, note)
        box(f"connector_{nm}_postE", "connector_marker", "documented", fx1-0.08, fx1, fy0, fy1, fz0, fz1, note)
        box(f"connector_{nm}_lintel", "connector_marker", "documented", fx0, fx1, fy0, fy1, fz1-0.12, fz1, note)
    else:
        box(f"connector_{nm}_postS", "connector_marker", "documented", fx0, fx1, fy0, fy0+0.08, fz0, fz1, note)
        box(f"connector_{nm}_postN", "connector_marker", "documented", fx0, fx1, fy1-0.08, fy1, fz0, fz1, note)
        box(f"connector_{nm}_lintel", "connector_marker", "documented", fx0, fx1, fy0, fy1, fz1-0.12, fz1, note)

# ---------- K2 stair tower [temporary candidate, position unknown] ----------
TX0, TX1, TY0, TY1 = -26.13, -24.13, 18.05, 22.05   # 2.0 x 4.0 m (v56 candidate)
PITCH, FLOORS = 2.65, 12                            # 17.45 -> 49.25
SRISER = PITCH/15
# lanes: A west ascending north (8 risers), B east ascending south (7 risers)
LANE_A = (TX0+0.1, TX0+0.9)      # x -26.03..-25.23
LANE_B = (TX1-0.9, TX1-0.1)      # x -25.03..-24.23
FY0, FY1 = TY0+1.1, TY1-1.1      # flight y range 19.15..20.95 (run 1.8)
route_stair = []
for f in range(FLOORS):
    zf = XK2_Z + f*PITCH
    # tower walls per floor, east wall has door opening on floor 0 and top floor
    box(f"K2stair_wallW_f{f}", "wall", "temporary", TX0-WT, TX0, TY0, TY1, zf, zf+PITCH)
    box(f"K2stair_wallS_f{f}", "wall", "temporary", TX0, TX1, TY0-WT, TY0, zf, zf+PITCH)
    box(f"K2stair_wallN_f{f}", "wall", "temporary", TX0, TX1, TY1, TY1+WT, zf, zf+PITCH)
    if f in (0, FLOORS-1):
        # east wall with 0.9w x 2.1h door at y 18.3..19.2
        box(f"K2stair_wallE_f{f}_a", "wall", "temporary", TX1, TX1+WT, TY0, 18.3, zf, zf+PITCH)
        box(f"K2stair_wallE_f{f}_b", "wall", "temporary", TX1, TX1+WT, 19.2, TY1, zf, zf+PITCH)
        box(f"K2stair_wallE_f{f}_lintel", "wall", "temporary", TX1, TX1+WT, 18.3, 19.2, zf+2.1, zf+PITCH)
        box(f"K2stair_doorframe_f{f}", "opening_frame", "temporary", TX1, TX1+WT, 18.3, 18.36, zf, zf+2.1)
    else:
        box(f"K2stair_wallE_f{f}", "wall", "temporary", TX1, TX1+WT, TY0, TY1, zf, zf+PITCH)
    # landings: south at zf, north at zf+8 risers
    box(f"K2stair_landingS_f{f}", "landing", "temporary", TX0, TX1, TY0, FY0, zf-0.15, zf)
    zn = zf + 8*SRISER
    box(f"K2stair_landingN_f{f}", "landing", "temporary", TX0, TX1, FY1, TY1, zn-0.15, zn)
    # flight A: 8 steps northward
    for i in range(8):
        top = zf + (i+1)*SRISER
        y0 = FY0 + i*(FY1-FY0)/8
        box(f"K2stair_flightA_f{f}_s{i}", "stair_step", "temporary",
            LANE_A[0], LANE_A[1], y0, y0+(FY1-FY0)/8, top-0.17, top)
    # flight B: 7 steps southward from north landing to zf+PITCH
    for i in range(7):
        top = zn + (i+1)*SRISER
        y1 = FY1 - i*(FY1-FY0)/7
        box(f"K2stair_flightB_f{f}_s{i}", "stair_step", "temporary",
            LANE_B[0], LANE_B[1], y1-(FY1-FY0)/7, y1, top-0.17, top)
    # handrails: outer wall rails + centre rails, sloped beams + posts
    beam(f"K2stair_railA_out_f{f}", "handrail", "temporary",
         (LANE_A[0]+0.05, FY0, zf+0.9), (LANE_A[0]+0.05, FY1, zn+0.9), 0.05)
    beam(f"K2stair_railA_mid_f{f}", "handrail", "temporary",
         (LANE_A[1]-0.05, FY0, zf+0.9), (LANE_A[1]-0.05, FY1, zn+0.9), 0.05)
    beam(f"K2stair_railB_mid_f{f}", "handrail", "temporary",
         (LANE_B[0]+0.05, FY1, zn+0.9), (LANE_B[0]+0.05, FY0, zf+PITCH+0.9), 0.05)
    beam(f"K2stair_railB_out_f{f}", "handrail", "temporary",
         (LANE_B[1]-0.05, FY1, zn+0.9), (LANE_B[1]-0.05, FY0, zf+PITCH+0.9), 0.05)
    for k, yy in enumerate((FY0, (FY0+FY1)/2, FY1)):
        za = zf + (zn-zf)*(yy-FY0)/(FY1-FY0)
        beam(f"K2stair_postA_f{f}_{k}", "handrail_post", "temporary",
             (LANE_A[1]-0.05, yy, za), (LANE_A[1]-0.05, yy, za+0.9), 0.04)
        zb = zn + (zf+PITCH-zn)*(FY1-yy)/(FY1-FY0)
        beam(f"K2stair_postB_f{f}_{k}", "handrail_post", "temporary",
             (LANE_B[0]+0.05, yy, zb), (LANE_B[0]+0.05, yy, zb+0.9), 0.04)
    route_stair += [((LANE_A[0]+LANE_A[1])/2, TY0+0.55, zf),
                    ((LANE_A[0]+LANE_A[1])/2, FY1+0.55, zn),
                    ((LANE_B[0]+LANE_B[1])/2, FY1+0.55, zn),
                    ((LANE_B[0]+LANE_B[1])/2, TY0+0.55, zf+PITCH)]
# roof slab over tower with hatch opening over south landing (0.9 x 1.0)
box("K2stair_roofslab_N", "ceiling", "temporary", TX0, TX1, FY0, TY1, ROOF_Z, ROOF_Z+0.15)
box("K2stair_roofslab_S_W", "ceiling", "temporary", TX0, LANE_B[0], TY0, FY0, ROOF_Z, ROOF_Z+0.15)
box("K2stair_roofslab_S_E", "ceiling", "temporary", LANE_B[1], TX1, TY0, FY0, ROOF_Z, ROOF_Z+0.15)
box("K2roof_hatch_frame", "opening_frame", "temporary", LANE_B[0], LANE_B[1], TY0, TY0+0.06, ROOF_Z, ROOF_Z+0.12,
    "roof opening temporary/unknown; documented roof connection = 0 (v58)")

# ---------- reference decks from v57 (notch unfilled) ----------
ab = json.load(open(f"{DEV}/ab-quarantine-v57.json"))
decks = []
for d in ab["regenerated_decks"]:
    decks.append(dict(d04=d["d04"], pid=d["pid"], deck_z=d["deck_z"],
                      ring=d["ring"], triangles=d["triangles"],
                      label="inferred",
                      note="ear-clipped deck reference; notch = ring concavity, NOT filled, reality unknown"))

# ---------- route ----------
route = [("street_entrance", CX, 46.0, K1_Z),
         ("approach_alley", CX, 40.5, K1_Z),
         ("K1_entrance", CX, 39.9, K1_Z),
         ("K1_corridor", CX, 30.0, K1_Z),
         ("K1_corridor_south", CX, 24.0, K1_Z)]
for i in range(NSTEP):
    route.append((f"K1X_step_{i}", CX, 24.0-(i+0.5)*TREAD, K1_Z-(i+1)*RISER))
route += [("junction_landing", CX, EY, XK2_Z),
          ("X_corridor", -15.0, EY, XK2_Z),
          ("XK2_connector", -18.2, EY, XK2_Z),
          ("K2_corridor", -23.4, EY, XK2_Z),
          ("K2_stair_door", TX1+0.3, 18.75, XK2_Z),
          ("K2_stair_entry_landing", (LANE_B[0]+LANE_B[1])/2, TY0+0.55, XK2_Z)]
route += [(f"K2_stair_{i}", x, y, z) for i, (x, y, z) in enumerate(route_stair)]
route += [("K2_roof_door", TX1+0.3, 18.75, ROOF_Z),
          ("K2_roof", -22.5, 19.74, ROOF_Z)]

# ---------- walker check (v58 method: capsule r0.30, continuous Z,
# support / opening / headroom separate; third buildings only) ----------
FP = json.load(open(f"{DEV}/building-overlap-v45.json"))["footprints"]
slabs = {b["pid"]: b for b in json.load(open(f"{DEV}/slabs-all-v50.json"))["buildings"]}
HOSTS = {"KWC_BLD_S023_0_F10", "KWC_BLD_S023_1_F10", "KWC_BLD_224_F12", "KWC_BLD_214_F13"}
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
    return math.hypot(p[0]-q[0], p[1]-q[1])
def pt_poly(p, ring):
    return 0.0 if in_ring(p, ring) else min(
        pt_seg(p, ring[i], ring[(i+1) % len(ring)]) for i in range(len(ring)))
obstacles = []
for pid, ring in FP.items():
    if pid in HOSTS: continue
    r = [tuple(q) for q in ring]
    xs = [q[0] for q in r]; ys = [q[1] for q in r]
    obstacles.append(dict(pid=pid, ring=r, bbox=(min(xs), min(ys), max(xs), max(ys)),
                          ground=slabs[pid]["ground_m"], roof=slabs[pid]["roof_z_m"]))
support_rects = [(-16, -6, 39.9, 48.0), (CX0, CX1, EY0, 39.9),
                 (-28.0, CX1, EY0, EY1), (TX0, TX1, TY0, TY1),
                 (TX1, -23.4, 18.3, 19.2)]  # stair door thresholds (entry+roof)
k2_ring = [tuple(q) for q in FP["KWC_BLD_214_F13"]]
samples, arc = [], 0.0
for (n0, x0, y0, z0), (n1, x1, y1, z1) in zip(route, route[1:]):
    L = math.hypot(x1-x0, y1-y0, z1-z0); n = max(1, int(math.ceil(L/0.05)))
    for i in range(n):
        t = i/n
        samples.append((x0+(x1-x0)*t, y0+(y1-y0)*t, z0+(z1-z0)*t, arc+L*t, n0))
    arc += L
samples.append((route[-1][1], route[-1][2], route[-1][3], arc, route[-1][0]))
RADIUS, HEADROOM = 0.30, 2.0
cap_fail, min_clear, worst, unsup = [], 9e9, None, 0.0
prev_arc = 0.0
for x, y, z, a, seg in samples:
    for o in obstacles:
        if o["roof"] <= z or o["ground"] >= z+HEADROOM: continue
        bx0, by0, bx1, by1 = o["bbox"]
        if x < bx0-3 or x > bx1+3 or y < by0-3 or y > by1+3: continue
        d = pt_poly((x, y), o["ring"])
        if d < min_clear: min_clear, worst = d, (o["pid"], round(x, 2), round(y, 2), round(z, 2), seg)
        if d < RADIUS-1e-9:
            cap_fail.append((o["pid"], round(x, 2), round(y, 2), round(z, 2), round(d, 3), seg))
            break
    inside = any(r[0] <= x <= r[1] and r[2] <= y <= r[3] for r in support_rects) \
        or (z >= ROOF_Z-0.01 and in_ring((x, y), k2_ring))
    if not inside: unsup += a-prev_arc
    prev_arc = a
max_riser = max(abs(route[i+1][3]-route[i][3]) for i in range(len(route)-1)
                if abs(route[i+1][3]-route[i][3]) < 1.0)
openings = [
    dict(name="street_entrance", width_m=1.6, height_m=2.3, label="temporary"),
    dict(name="K1X_connector", width_m=1.6, height_m=2.4, label="documented_existence/geometry_inferred"),
    dict(name="XK2_connector", width_m=1.6, height_m=2.4, label="documented_existence/geometry_inferred"),
    dict(name="K2_stair_door_entry", width_m=0.9, height_m=2.1, label="temporary"),
    dict(name="K2_roof_door", width_m=0.9, height_m=2.1, label="temporary"),
    dict(name="K2_roof_hatch", width_m=0.8, height_m=1.1, label="temporary",
         note="horizontal hatch over south landing; roof connection documented=0"),
    dict(name="closed_doors_corridor", width_m=0.9, height_m=2.1, label="temporary"),
]
for o in openings:
    o["verdict_vs_assumption"] = "PASS" if o["width_m"] >= 0.6 and o["height_m"] >= 2.0 else "FAIL"
    if o["name"] == "K2_roof_hatch":
        o["verdict_vs_assumption"] = "N/A_horizontal_hatch"
walker = dict(
    method="v58 capsule r=0.30m, sample 0.05m, continuous Z via route profile, "
           "support/opening/headroom separate; obstacles = third buildings only "
           "(hosts K1/X/K2 excluded, interiors unknown)",
    route_length_m=round(arc, 2), samples=len(samples),
    capsule=dict(verdict="FAIL" if cap_fail else "PASS_vs_third_buildings_only",
                 min_clearance_m=round(min_clear, 3), worst=worst,
                 fail_samples=len(cap_fail),
                 fail_pids=sorted({f[0] for f in cap_fail}),
                 fail_examples=cap_fail[:8]),
    support=dict(unsupported_length_m=round(unsup, 2),
                 verdict="PASS_designed_floors" if unsup < 0.05 else "FAIL_unsupported"),
    continuous_z=dict(max_single_riser_m=round(max_riser, 3),
                      K1X_riser_m=round(RISER, 3), K2_stair_riser_m=round(SRISER, 3),
                      verdict="PASS" if max_riser <= 0.20 else "FAIL"),
    headroom=dict(designed_min_m=2.3, corridor_m=CORR_H,
                  stair_m=round(PITCH-0.17, 2),
                  verdict="PASS_designed_geometry_only",
                  note="real ceiling heights unknown"),
    openings=openings,
    known_constraint_v58="v58 centroid route K1->X->K2 capsule FAIL, min clearance "
                          "0.013m vs 217/225/243; retained, not erased by this "
                          "inferred corridor centreline",
    walkability_asserted=False)

from collections import Counter
label_counts = Counter(e["label"] for e in elements)
kind_counts = Counter(e["kind"] for e in elements)
def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""): h.update(c)
    return h.hexdigest()
ledger = dict(
    version="v59 vertical slice phase1 2026-12-13",
    instruction="RYU-KOWLOON-VERTICALSLICE-20261213-01",
    base="kowloon-base-v30.blend", base_sha256=sha(f"{DEV}/kowloon-base-v30.blend"),
    era_assumption="c.1992 pre-demolition prototype basis [assumption]",
    route=[dict(id=n, x=x, y=y, z=z) for n, x, y, z in route],
    route_segments=[
        "street entrance (road level) [documented level / inferred position]",
        "approach alley/road deck [inferred; ground alley unknown - blocker]",
        "K1 corridor [documented existence / inferred geometry]",
        "8 steps down K1->X [inferred; dz is model-assumption difference]",
        "X/K2 corridor [documented existence / inferred geometry]",
        "K2 stair tower 12 floors [temporary candidate, position unknown]",
        "K2 roof [temporary opening; documented roof connection = 0]"],
    elements=elements, decks_reference=decks,
    element_count=len(elements), label_counts=dict(label_counts),
    kind_counts=dict(kind_counts), walker=walker,
    blockers=[
        "ground-level entrance/alley to K1/X/K2 unknown; current model faces "
        "blocked by neighbouring footprints except north road approach",
        "opening positions/widths, corridor width, ceiling heights unknown",
        "K2 stair position unknown; roof opening unknown (documented=0)",
        "deck notch reality unknown, kept unfilled",
        "18 overlap pairs historical determination pending (original map unobtained)",
        "v58 capsule FAIL on centroid route (0.013m, 217/225/243) retained"],
    note="Prototype geometry only; not proof of historical path or walkability.")
json.dump(ledger, open(f"{DEV}/vertical-slice-v59.json", "w"), ensure_ascii=False, indent=1)

# dimension ledger + openings list (CSV)
with open(f"{DEV}/dimensions-v59.csv", "w", newline="") as f:
    w = csv.writer(f); w.writerow(["element", "kind", "label", "dx_m", "dy_m", "dz_m", "note"])
    for e in elements:
        if e["shape"] == "box":
            x0, x1, y0, y1, z0, z1 = e["box"]
            w.writerow([e["name"], e["kind"], e["label"], round(x1-x0, 3),
                        round(y1-y0, 3), round(z1-z0, 3), e["note"]])
        else:
            L = math.dist(e["p0"], e["p1"])
            w.writerow([e["name"], e["kind"], e["label"], "", "", round(L, 3),
                        f"beam length; thick {e['thick']} {e['note']}"])
with open(f"{DEV}/openings-v59.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=["name", "width_m", "height_m", "label",
                                      "verdict_vs_assumption", "note"])
    w.writeheader()
    for o in openings: w.writerow({k: o.get(k, "") for k in w.fieldnames})

# check image: plan + profile
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon as MplPoly, Rectangle
fig, (ax, ax2) = plt.subplots(1, 2, figsize=(14, 6.5), gridspec_kw={"width_ratios": [1.3, 1]})
for pid, ring in FP.items():
    xs = [p[0] for p in ring]+[ring[0][0]]; ys = [p[1] for p in ring]+[ring[0][1]]
    if -48 < sum(xs)/len(xs) < 8 and 2 < sum(ys)/len(ys) < 56:
        c = "teal" if pid in HOSTS else "0.75"
        ax.plot(xs, ys, color=c, lw=0.8 if pid in HOSTS else 0.5)
for d in decks:
    ax.add_patch(MplPoly(d["ring"], closed=True, fc="teal", alpha=0.18, ec="teal", lw=0.6))
for (x0, x1, y0, y1) in support_rects:
    ax.add_patch(Rectangle((x0, y0), x1-x0, y1-y0, fc="orange", alpha=0.35, ec="darkorange", lw=0.8))
ax.plot([r[1] for r in route], [r[2] for r in route], "r-", lw=1.6, marker="o", ms=2.5)
for n, x, y, z in route[::12]:
    ax.annotate(n, (x, y), fontsize=6.5, rotation=18)
ax.set_aspect("equal"); ax.set_xlim(-42, 4); ax.set_ylim(6, 52)
ax.set_title("v59 Vertical Slice plan: route(red), floors(orange), hosts(teal)\n"
             "[documented existence / inferred geometry / temporary stair]")
dist, dacc = [], 0.0
for i, r in enumerate(route):
    if i: dacc += math.dist(route[i-1][1:], r[1:])
    dist.append(dacc)
ax2.plot(dist, [r[3] for r in route], "o-", ms=2.5)
for d, r in zip(dist, route):
    if r[0] in ("street_entrance", "K1_corridor_south", "junction_landing",
                "K2_stair_door", "K2_roof"):
        ax2.annotate(r[0], (d, r[3]), fontsize=7.5, rotation=16)
ax2.set_xlabel("route distance m"); ax2.set_ylabel("z m")
ax2.set_title(f"profile: capsule {walker['capsule']['verdict']} "
              f"min_clear {walker['capsule']['min_clearance_m']}m, "
              f"max riser {walker['continuous_z']['max_single_riser_m']}m")
plt.tight_layout(); plt.savefig(f"{DEV}/vertical-slice-v59-check.png", dpi=130)
print("elements", len(elements), dict(label_counts))
print("kinds", dict(kind_counts))
print("route_length", walker["route_length_m"], "capsule", walker["capsule"])
print("support", walker["support"], "z", walker["continuous_z"])
