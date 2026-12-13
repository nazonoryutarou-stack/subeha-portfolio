#!/usr/bin/env python3
"""v60 Vertical Slice: Phase 1 defect-fix cycle + Phase 2 life-space trial.

Instruction RYU-KOWLOON-VERTICALSLICE-20261213-01 / CH-KOWLOON-VS-02
(Chappy inspection 02 of v59). Separate copy only; base v30 untouched,
quarantine 234/242/240/246 restorable, nothing deleted, no historical
determination. Era basis c.1992 [assumption].

Fixes vs v59 (Chappy independent check: 10 collision segments, 36
support-mismatch segments):
 1. L-corner: X/K2 corridor north wall cut open at K1 corridor span
    (x -12..-10.4) with high lintel; K2 stair entry: corridor south
    wall door opening aligned with vestibule + tower east door, open
    door leaves modelled, closed-door passage judged separately.
 2. Corridor ceiling/walls cut where stair tower crosses them; roof
    exit redesigned as stair bulkhead: top tread -> south landing ->
    bulkhead door -> roof surface, continuous; bulkhead roof hatch
    frame + open lid. Documented roof connection still = 0.
 3. Walker route generated from tread-top Z: walk / riser / landing
    segments separated. Checker runs over ALL generated box/beam
    elements (walls, ceilings, doors, frames, rails, pipes, cables,
    equipment, furniture) for capsule width / headroom / foot support
    / openings; existing massif in switchable modes (generated only /
    + third buildings as footprint extrusions; hosts excluded, host
    interiors unknown). Convergence 0.05 vs 0.025 m + thin-wall
    control tests + failure list.
 4. Life-space trial: K1 corridor 10 m (y28-38) + adjacent 1 room
    (east, temporary): pipes, cables, meter, lights, notice board,
    shoe rack (encroachment checked), room with door/window/furniture/
    kitchen counter/laundry. Historical confirmation vs temporary
    separated per element. Branch route into room checked.
 5. Road-level entrance is NOT equated with ground-alley connection;
    ground entrance/alley position remains unknown [blocker].

Walkability is NOT asserted: geometry is inferred/temporary, opening
positions/widths/ceiling heights/stair position unknown, v58 centroid
capsule FAIL retained as known constraint.
"""
import json, csv, math, os, hashlib
from collections import Counter
DEV = os.path.dirname(os.path.abspath(__file__))
K1_Z, XK2_Z, ROOF_Z = 18.79, 17.45, 49.25
CORR_H, WT = 2.4, 0.15
CX0, CX1 = -12.0, -10.4
EY0, EY1 = 18.94, 20.54
CX = (CX0 + CX1) / 2
EY = (EY0 + EY1) / 2
TX0, TX1, TY0, TY1 = -26.13, -24.13, 18.05, 22.05
PITCH, FLOORS = 2.65, 12
SRISER = PITCH / 15
LANE_A = (TX0 + 0.1, TX0 + 0.9)
LANE_B = (TX1 - 0.9, TX1 - 0.1)
FY0, FY1 = TY0 + 1.1, TY1 - 1.1
LAX, LBX = sum(LANE_A) / 2, sum(LANE_B) / 2

elements = []
def box(name, kind, label, x0, x1, y0, y1, z0, z1, note=""):
    elements.append(dict(name=name, kind=kind, label=label, shape="box",
                         box=[round(v, 3) for v in (x0, x1, y0, y1, z0, z1)],
                         note=note))
def beam(name, kind, label, p0, p1, thick=0.05, note=""):
    elements.append(dict(name=name, kind=kind, label=label, shape="beam",
                         p0=[round(v, 3) for v in p0], p1=[round(v, 3) for v in p1],
                         thick=thick, note=note))

# ---------- approach: road-level entrance [inferred position] ----------
box("approach_deck", "floor", "inferred", -16, -6, 39.9, 48.0, K1_Z-0.3, K1_Z,
    "road-level approach deck; NOT a ground-alley connection; real entrance unknown")
box("approach_parapet_W", "wall", "inferred", -16, -15.85, 39.9, 48.0, K1_Z, K1_Z+1.0)
box("approach_parapet_E", "wall", "inferred", -6.15, -6, 39.9, 48.0, K1_Z, K1_Z+1.0)
box("approach_parapet_N", "wall", "inferred", -16, -6, 47.85, 48.0, K1_Z, K1_Z+1.0)
box("entrance_jamb_W", "opening_frame", "temporary", CX0-WT, CX0, 39.75, 40.05, K1_Z, K1_Z+2.3)
box("entrance_jamb_E", "opening_frame", "temporary", CX1, CX1+WT, 39.75, 40.05, K1_Z, K1_Z+2.3)
box("entrance_lintel", "opening_frame", "temporary", CX0-WT, CX1+WT, 39.75, 40.05, K1_Z+2.3, K1_Z+CORR_H)
box("entrance_sign", "sign", "temporary", CX0-0.3, CX1+0.3, 39.98, 40.08, K1_Z+2.65, K1_Z+3.35,
    "placeholder sign; no historical text claimed")

def corridor_walls(prefix, axis, fixed0, fixed1, lo, hi, z, doors,
                   exclusions=None, open_doors=()):
    """Walls both sides. doors=[(centre,width)] closed leaves+lintels
    (open_doors: centres whose leaf is omitted, frame only).
    exclusions={side:[(a,b,lintel_z0 or None)]} full-height cuts."""
    exclusions = exclusions or {}
    for side, f in enumerate((fixed0, fixed1)):
        out = -WT if side == 0 else WT
        a, b = (f+out, f) if side == 0 else (f, f+out)
        cuts = sorted([(c-w/2, c+w/2) for c, w in doors] +
                      [(e0, e1) for e0, e1, _ in exclusions.get(side, [])])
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
                if c not in open_doors:
                    box(f"{prefix}_door{side}_{j}", "door_closed", "temporary", a+0.03, b-0.03, c-w/2, c+w/2, z, z+2.1,
                        "closed door placeholder; real door position unknown")
                box(f"{prefix}_doorlintel{side}_{j}", "wall", "inferred", a, b, c-w/2, c+w/2, z+2.1, z+CORR_H)
            else:
                if c not in open_doors:
                    box(f"{prefix}_door{side}_{j}", "door_closed", "temporary", c-w/2, c+w/2, a+0.03, b-0.03, z, z+2.1,
                        "closed door placeholder; real door position unknown")
                box(f"{prefix}_doorlintel{side}_{j}", "wall", "inferred", c-w/2, c+w/2, a, b, z+2.1, z+CORR_H)
        for k, (e0, e1, lz) in enumerate(exclusions.get(side, [])):
            if lz is not None:
                if axis == 'y': box(f"{prefix}_excl{side}_{k}_lintel", "wall", "inferred", a, b, e0, e1, lz, z+CORR_H,
                                    "opening cut v60 (VS-02 fix)")
                else: box(f"{prefix}_excl{side}_{k}_lintel", "wall", "inferred", e0, e1, a, b, lz, z+CORR_H,
                          "opening cut v60 (VS-02 fix)")

# ---------- K1 corridor ----------
box("K1_corr_floor", "floor", "inferred", CX0, CX1, 24.0, 39.9, K1_Z-0.15, K1_Z)
box("K1_corr_ceiling", "ceiling", "inferred", CX0, CX1, 24.0, 39.9, K1_Z+CORR_H, K1_Z+CORR_H+0.15)
# east wall (side1) door at y34 = trial-room door, leaf open (modelled in room)
corridor_walls("K1_corr", 'y', CX0, CX1, 21.76, 39.9, K1_Z,
               [(26.0, 0.9), (30.0, 0.9), (34.0, 0.9), (37.5, 0.9)],
               open_doors=())
# remove the east y34 closed leaf -> replaced by open leaf in room below
elements[:] = [e for e in elements if e["name"] != "K1_corr_door1_2"]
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

# ---------- X/K2 corridor with v60 cuts ----------
box("XK2_corr_floor", "floor", "inferred", -28.0, CX1, EY0, EY1, XK2_Z-0.15, XK2_Z)
# ceiling cut over stair tower footprint (VS-02 fix 2)
box("XK2_corr_ceiling_W", "ceiling", "inferred", -28.0, TX0-WT, EY0, EY1, XK2_Z+CORR_H, XK2_Z+CORR_H+0.15,
    "west stub ceiling; tower crossing cut out v60")
box("XK2_corr_ceiling_E", "ceiling", "inferred", TX1+WT, CX1, EY0, EY1, XK2_Z+CORR_H, XK2_Z+CORR_H+0.15,
    "ceiling cut over stair tower v60")
# north wall (side1): tower span + L-corner opening at K1 span (fix 1)
# south wall (side0): tower span + stair-entry door opening (fix 1)
corridor_walls("XK2_corr", 'x', EY0, EY1, -28.0, CX1, XK2_Z,
               [(-26.8, 0.9), (-21.5, 0.9), (-15.0, 0.9)],
               exclusions={0: [(TX0, -23.23, None)],
                           1: [(TX0, TX1, None), (CX0, CX1, K1_Z+CORR_H-0.29)]})
# lintel over stair-entry door part of south-wall cut + frame posts
box("XK2_stairdoor_lintel", "wall", "inferred", TX1, -23.23, EY0-WT, EY0, XK2_Z+2.1, XK2_Z+CORR_H,
    "stair-entry door lintel v60")
box("XK2_stairdoor_frameE", "opening_frame", "temporary", -23.29, -23.23, EY0-WT, EY0, XK2_Z, XK2_Z+2.1)
box("XK2_Lcorner_frameW", "opening_frame", "temporary", CX0, CX0+0.06, EY1, EY1+WT, XK2_Z, K1_Z+CORR_H-0.29,
    "L-corner opening frame v60")
box("XK2_Lcorner_frameE", "opening_frame", "temporary", CX1-0.06, CX1, EY1, EY1+WT, XK2_Z, K1_Z+CORR_H-0.29)
box("XK2_corr_endwall_W", "wall", "inferred", -28.15, -28.0, EY0, EY1, XK2_Z, XK2_Z+CORR_H,
    "west stub end wall; stub sealed by tower west wall in this geometry [temporary consequence]")

# vestibule between corridor south wall and tower east door [temporary]
box("vestibule_floor", "floor", "temporary", TX1, -23.23, TY0, EY0, XK2_Z-0.15, XK2_Z)
box("vestibule_ceiling", "ceiling", "temporary", TX1, -23.23, TY0, EY0, XK2_Z+CORR_H, XK2_Z+CORR_H+0.15)
box("vestibule_wall_E", "wall", "temporary", -23.23, -23.08, TY0, EY0-WT, XK2_Z, XK2_Z+CORR_H)
box("vestibule_wall_S", "wall", "temporary", TX1, -23.08, TY0-WT, TY0, XK2_Z, XK2_Z+CORR_H)
# open door leaves (passage geometry; closed state judged separately)
box("stairdoor_leaf_open", "door_open", "temporary", -23.23, -22.43, EY0, EY0+0.05, XK2_Z, XK2_Z+2.1,
    "corridor->vestibule door, open against corridor south wall [temporary]")
box("towerdoor_leaf_open", "door_open", "temporary", TX1, TX1+0.06, 19.2, 20.1, XK2_Z, XK2_Z+2.1,
    "tower east door, open against tower east wall [temporary]")

# documented-existence markers (open frames, switchable)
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
for f in range(FLOORS):
    zf = XK2_Z + f*PITCH
    box(f"K2stair_wallW_f{f}", "wall", "temporary", TX0-WT, TX0, TY0, TY1, zf, zf+PITCH)
    box(f"K2stair_wallS_f{f}", "wall", "temporary", TX0, TX1, TY0-WT, TY0, zf, zf+PITCH)
    box(f"K2stair_wallN_f{f}", "wall", "temporary", TX0, TX1, TY1, TY1+WT, zf, zf+PITCH)
    if f == 0:
        box(f"K2stair_wallE_f{f}_a", "wall", "temporary", TX1, TX1+WT, TY0, 18.3, zf, zf+PITCH)
        box(f"K2stair_wallE_f{f}_b", "wall", "temporary", TX1, TX1+WT, 19.2, TY1, zf, zf+PITCH)
        box(f"K2stair_wallE_f{f}_lintel", "wall", "temporary", TX1, TX1+WT, 18.3, 19.2, zf+2.1, zf+PITCH)
        box(f"K2stair_doorframe_f{f}", "opening_frame", "temporary", TX1, TX1+WT, 18.24, 18.3, zf, zf+2.1)
    else:
        box(f"K2stair_wallE_f{f}", "wall", "temporary", TX1, TX1+WT, TY0, TY1, zf, zf+PITCH)
    box(f"K2stair_landingS_f{f}", "landing", "temporary", TX0, TX1, TY0, FY0, zf-0.15, zf)
    zn = zf + 8*SRISER
    box(f"K2stair_landingN_f{f}", "landing", "temporary", TX0, TX1, FY1, TY1, zn-0.15, zn)
    for i in range(8):
        top = zf + (i+1)*SRISER
        y0 = FY0 + i*(FY1-FY0)/8
        box(f"K2stair_flightA_f{f}_s{i}", "stair_step", "temporary",
            LANE_A[0], LANE_A[1], y0, y0+(FY1-FY0)/8, top-0.17, top)
    for i in range(7):
        top = zn + (i+1)*SRISER
        y1 = FY1 - i*(FY1-FY0)/7
        box(f"K2stair_flightB_f{f}_s{i}", "stair_step", "temporary",
            LANE_B[0], LANE_B[1], y1-(FY1-FY0)/7, y1, top-0.17, top)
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

# roof exit redesign: stair bulkhead, continuous landing->door->roof
BH = ROOF_Z + CORR_H
box("bulkhead_wallW", "wall", "temporary", TX0-WT, TX0, TY0, TY1, ROOF_Z, BH)
box("bulkhead_wallS", "wall", "temporary", TX0, TX1, TY0-WT, TY0, ROOF_Z, BH)
box("bulkhead_wallN", "wall", "temporary", TX0, TX1, TY1, TY1+WT, ROOF_Z, BH)
box("bulkhead_wallE_a", "wall", "temporary", TX1, TX1+WT, TY0, 18.3, ROOF_Z, BH)
box("bulkhead_wallE_b", "wall", "temporary", TX1, TX1+WT, 19.2, TY1, ROOF_Z, BH)
box("bulkhead_wallE_lintel", "wall", "temporary", TX1, TX1+WT, 18.3, 19.2, ROOF_Z+2.1, BH)
box("bulkhead_doorframe", "opening_frame", "temporary", TX1, TX1+WT, 18.24, 18.3, ROOF_Z, ROOF_Z+2.1)
box("bulkhead_door_leaf_open", "door_open", "temporary", TX1, TX1+0.06, 19.2, 20.1, ROOF_Z, ROOF_Z+2.1,
    "bulkhead door open against east wall [temporary]")
box("bulkhead_roof", "ceiling", "temporary", TX0-WT, TX1+WT, TY0-WT, TY1+WT, BH, BH+0.15,
    "bulkhead roof; replaces v59 roof slabs that cut headroom (VS-02 fix 2)")
box("bulkhead_hatch_frame", "opening_frame", "temporary", LANE_A[0], LANE_A[1], TY0+0.2, TY0+0.26, BH+0.15, BH+0.27,
    "roof hatch frame on bulkhead roof [temporary; documented roof connection = 0]")
box("bulkhead_hatch_lid_open", "door_open", "temporary", LANE_A[0], LANE_A[1], TY0+0.26, TY0+0.32, BH+0.15, BH+1.05,
    "hatch lid open vertical [temporary]")
box("K2stair_landingS_top", "landing", "temporary", TX0, TX1, TY0, FY0, ROOF_Z-0.15, ROOF_Z,
    "top south landing at roof level, continuous with bulkhead door v60")
box("K2_roof_deck_patch", "floor", "temporary", TX1, -21.5, 17.5, 21.5, ROOF_Z-0.15, ROOF_Z,
    "roof surface patch east of bulkhead [temporary; real roof detail unknown]")
box("K2_roof_parapet_E", "wall", "temporary", -21.65, -21.5, 17.5, 21.5, ROOF_Z, ROOF_Z+0.9)

# ---------- Phase 2 life-space trial: corridor 10 m + 1 room ----------
# corridor y28..38 services [temporary placement; existence of such
# services in era is general inference, positions not historical]
beam("corr_pipe_W", "pipe", "temporary", (-11.88, 28.0, K1_Z+2.23), (-11.88, 38.0, K1_Z+2.23), 0.12,
     "ceiling-corner pipe [temporary]")
beam("corr_pipe_E", "pipe", "temporary", (-10.52, 28.0, K1_Z+2.23), (-10.52, 38.0, K1_Z+2.23), 0.12)
beam("corr_cable_W", "cable", "temporary", (-11.95, 28.0, K1_Z+1.76), (-11.95, 38.0, K1_Z+1.76), 0.04,
     "wall cable run [temporary]")
beam("corr_cable_drop", "cable", "temporary", (-11.95, 35.0, K1_Z+1.76), (-11.9, 35.0, K1_Z+1.31), 0.03)
box("corr_meter_box", "equipment", "temporary", CX0, CX0+0.18, 34.8, 35.2, K1_Z+0.81, K1_Z+1.31,
    "meter box protruding 0.18m into corridor [temporary; encroachment checked]")
box("corr_notice_board", "equipment", "temporary", CX1-0.06, CX1, 31.0, 32.0, K1_Z+1.11, K1_Z+1.91,
    "notice board placeholder, no text claimed [temporary]")
box("corr_wall_finish_W", "wall_finish", "temporary", CX0, CX0+0.03, 28.0, 38.0, K1_Z, K1_Z+1.11,
    "lower wall tile band [temporary material trial]")
box("corr_wall_finish_E_a", "wall_finish", "temporary", CX1-0.03, CX1, 28.0, 33.55, K1_Z, K1_Z+1.11)
box("corr_wall_finish_E_b", "wall_finish", "temporary", CX1-0.03, CX1, 34.45, 38.0, K1_Z, K1_Z+1.11)
for i, yc in enumerate((30.0, 34.0, 38.0)):
    box(f"corr_light_{i}", "light_fixture", "temporary", CX-0.2, CX+0.2, yc-0.2, yc+0.2,
        K1_Z+CORR_H-0.07, K1_Z+CORR_H, "fluorescent fixture [temporary]")
box("corr_shoe_rack", "furniture", "temporary", CX1-0.35, CX1, 36.2, 37.0, K1_Z, K1_Z+0.51,
    "shoe rack encroaching 0.35m; clear width 1.25m [temporary; encroachment checked]")
box("corr_umbrella_stand", "furniture", "temporary", CX0, CX0+0.3, 28.2, 28.6, K1_Z, K1_Z+0.55)
# adjacent room east of corridor [temporary trial room, position unknown]
RX0, RX1, RY0, RY1 = CX1+WT, -6.25, 32.0, 36.0
box("room_threshold", "floor", "temporary", CX1, RX0, 33.55, 34.45, K1_Z-0.15, K1_Z)
box("room_floor", "floor", "temporary", RX0, RX1, RY0, RY1, K1_Z-0.15, K1_Z)
box("room_ceiling", "ceiling", "temporary", RX0, RX1, RY0, RY1, K1_Z+CORR_H, K1_Z+CORR_H+0.15)
box("room_wall_S", "wall", "temporary", RX0, RX1, RY0-WT, RY0, K1_Z, K1_Z+CORR_H)
box("room_wall_N", "wall", "temporary", RX0, RX1, RY1, RY1+WT, K1_Z, K1_Z+CORR_H)
# east wall with window opening y33.2..34.8, z K1+1.21..K1+2.21
box("room_wall_E_a", "wall", "temporary", RX1, RX1+WT, RY0, 33.2, K1_Z, K1_Z+CORR_H)
box("room_wall_E_b", "wall", "temporary", RX1, RX1+WT, 34.8, RY1, K1_Z, K1_Z+CORR_H)
box("room_wall_E_sill", "wall", "temporary", RX1, RX1+WT, 33.2, 34.8, K1_Z, K1_Z+1.21)
box("room_wall_E_lintel", "wall", "temporary", RX1, RX1+WT, 33.2, 34.8, K1_Z+2.21, K1_Z+CORR_H)
box("room_window_frame", "opening_frame", "temporary", RX1, RX1+WT, 33.2, 33.26, K1_Z+1.21, K1_Z+2.21)
box("room_window_glass", "window_glass", "temporary", RX1+0.06, RX1+0.09, 33.26, 34.8, K1_Z+1.21, K1_Z+2.21,
    "window glass [temporary]")
box("room_door_leaf_open", "door_open", "temporary", RX0, RX0+0.06, 34.45, 35.35, K1_Z, K1_Z+2.1,
    "room door open against west wall [temporary]")
box("room_bed", "furniture", "temporary", -10.0, -8.1, 32.1, 33.1, K1_Z, K1_Z+0.46)
box("room_bed_pillow", "furniture", "temporary", -10.0, -9.5, 32.2, 32.9, K1_Z+0.46, K1_Z+0.58)
box("room_table", "furniture", "temporary", -7.6, -6.6, 34.6, 35.4, K1_Z+0.68, K1_Z+0.74)
for i, (lx, ly) in enumerate(((-7.55, 34.65), (-7.55, 35.25), (-6.75, 34.65), (-6.75, 35.25))):
    box(f"room_table_leg_{i}", "furniture", "temporary", lx, lx+0.06, ly, ly+0.06, K1_Z, K1_Z+0.68)
box("room_chair", "furniture", "temporary", -7.9, -7.5, 34.8, 35.2, K1_Z, K1_Z+0.45)
box("room_shelf", "furniture", "temporary", -9.6, -8.4, 35.65, 35.95, K1_Z, K1_Z+1.8)
box("room_kitchen_counter", "furniture", "temporary", -6.85, RX1, 32.2, 33.0, K1_Z, K1_Z+0.9,
    "kitchen counter with sink/hob implied, detail temporary")
box("room_fridge", "equipment", "temporary", -6.85, RX1, 35.3, 35.95, K1_Z, K1_Z+1.5)
box("room_tv_stand", "furniture", "temporary", -7.3, -6.5, 33.35, 33.75, K1_Z, K1_Z+0.45)
box("room_tv", "equipment", "temporary", -7.25, -6.55, 33.5, 33.6, K1_Z+0.45, K1_Z+0.95,
    "CRT TV placeholder [temporary era trial]")
box("room_light", "light_fixture", "temporary", -8.6, -7.9, 33.8, 34.2, K1_Z+CORR_H-0.12, K1_Z+CORR_H,
    "ceiling light [temporary]")
beam("room_laundry_pole", "pipe", "temporary", (-7.2, 33.3, K1_Z+2.11), (-7.2, 34.7, K1_Z+2.11), 0.03,
     "laundry pole by window [temporary]")
box("room_laundry_1", "furniture", "temporary", -7.24, -7.16, 33.5, 34.0, K1_Z+1.41, K1_Z+2.11,
    "hanging laundry placeholder [temporary]")
box("room_laundry_2", "furniture", "temporary", -7.24, -7.16, 34.1, 34.55, K1_Z+1.51, K1_Z+2.11)
box("room_poster", "equipment", "temporary", -9.2, -8.5, RY1-0.03, RY1, K1_Z+1.31, K1_Z+2.11,
    "poster placeholder, no image/text claimed [temporary]")
box("room_clock", "equipment", "temporary", RX0, RX0+0.05, 32.6, 32.9, K1_Z+1.81, K1_Z+2.11)
beam("room_pipe", "pipe", "temporary", (RX0+0.1, RY0+0.1, K1_Z+2.23), (RX1-0.1, RY0+0.1, K1_Z+2.23), 0.1)
beam("room_cable", "cable", "temporary", (RX0+0.05, 35.9, K1_Z+2.0), (RX1-0.05, 35.9, K1_Z+2.0), 0.03)

# reference decks from v57 (notch unfilled)
ab = json.load(open(f"{DEV}/ab-quarantine-v57.json"))
decks = [dict(d04=d["d04"], pid=d["pid"], deck_z=d["deck_z"], ring=d["ring"],
              triangles=d["triangles"], label="inferred",
              note="ear-clipped deck reference; notch NOT filled, reality unknown")
         for d in ab["regenerated_decks"]]

# ---------- route from tread tops: walk / riser separated ----------
# node = (id, x, y, z, mode_to_next)  mode: walk | riser
route = []
def node(nid, x, y, z, mode="walk"):
    route.append((nid, round(x, 3), round(y, 3), round(z, 3), mode))
node("street_entrance", CX, 46.0, K1_Z)
node("approach_alley", CX, 40.5, K1_Z)
node("K1_entrance", CX, 39.9, K1_Z)
node("K1_corridor", CX, 34.0, K1_Z)
node("K1_corridor_south", CX, 24.0, K1_Z)
for i in range(NSTEP):  # descend: edge at tread top, riser down, centre
    top = K1_Z - (i+1)*RISER
    y_edge = 24.0 - i*TREAD
    node(f"K1X_edge_{i}", CX, y_edge, K1_Z - i*RISER, "riser")
    node(f"K1X_step_{i}_edge", CX, y_edge, top)
    node(f"K1X_step_{i}", CX, y_edge - TREAD/2, top)
node("junction_landing", CX, EY, XK2_Z)
node("X_corridor", -15.0, EY, XK2_Z)
node("XK2_connector", -18.2, EY, XK2_Z)
node("K2_corridor", -23.6, EY, XK2_Z)
node("stair_door", -23.68, 18.75, XK2_Z)
node("vestibule", -23.68, 18.62, XK2_Z)
node("K2_stair_entry_landing", LBX, 18.62, XK2_Z)
for f in range(FLOORS):
    zf = XK2_Z + f*PITCH
    zn = zf + 8*SRISER
    if f > 0:
        pass  # arrival node = previous floor south landing (lane B)
    node(f"f{f}_landingS_laneA", LAX, TY0+0.55, zf)
    for i in range(8):  # flight A northward
        top = zf + (i+1)*SRISER
        y_edge = FY0 + i*(FY1-FY0)/8
        node(f"f{f}_A{i}_edge", LAX, y_edge, zf + i*SRISER, "riser")
        node(f"f{f}_A{i}_top", LAX, y_edge, top)
        node(f"f{f}_A{i}", LAX, y_edge + (FY1-FY0)/16, top)
    node(f"f{f}_landingN_laneA", LAX, FY1+0.55, zn)
    node(f"f{f}_landingN_laneB", LBX, FY1+0.55, zn)
    for i in range(7):  # flight B southward
        top = zn + (i+1)*SRISER
        y_edge = FY1 - i*(FY1-FY0)/7
        node(f"f{f}_B{i}_edge", LBX, y_edge, zn + i*SRISER, "riser")
        node(f"f{f}_B{i}_top", LBX, y_edge, top)
        node(f"f{f}_B{i}", LBX, y_edge - (FY1-FY0)/14, top)
    node(f"f{f}_landingS_laneB", LBX, TY0+0.55, zf+PITCH)
node("bulkhead_door", -23.68, 18.75, ROOF_Z)
node("K2_roof", -22.5, 19.74, ROOF_Z)
branch_room = [("branch_corridor", CX, 34.0, K1_Z, "walk"),
               ("branch_room_door", -10.32, 34.0, K1_Z, "walk"),
               ("branch_room_in", -9.0, 34.0, K1_Z, "walk"),
               ("branch_room_centre", -7.8, 34.2, K1_Z, "walk")]

# ---------- checker: all generated box/beam elements ----------
SUPPORT_KINDS = {"floor", "landing", "stair_step"}
RADIUS, HEADROOM = 0.30, 2.0

def rect_dist(x, y, b):
    dx = max(b[0]-x, 0, x-b[1]); dy = max(b[2]-y, 0, y-b[3])
    return math.hypot(dx, dy)

def seg_dist_xy(x, y, p0, p1):
    dx, dy = p1[0]-p0[0], p1[1]-p0[1]
    t = 0 if dx == dy == 0 else max(0, min(1, ((x-p0[0])*dx+(y-p0[1])*dy)/(dx*dx+dy*dy)))
    return math.hypot(x-(p0[0]+t*dx), y-(p0[1]+t*dy)), t

def sample_route(nodes, spacing):
    out, arc = [], 0.0
    for (n0, x0, y0, z0, mode), (n1, x1, y1, z1, _) in zip(nodes, nodes[1:]):
        L = math.dist((x0, y0, z0), (x1, y1, z1))
        n = max(1, int(math.ceil(L/spacing))) if L > 0 else 1
        for i in range(n):
            t = i/n
            out.append(dict(x=x0+(x1-x0)*t, y=y0+(y1-y0)*t, z=z0+(z1-z0)*t,
                            arc=arc+L*t, seg=f"{n0}->{n1}", mode=mode))
        arc += L
    out.append(dict(x=nodes[-1][1], y=nodes[-1][2], z=nodes[-1][3], arc=arc,
                    seg=nodes[-1][0], mode="walk"))
    return out, arc

def check_elements(nodes, elems, spacing):
    obstacles = [e for e in elems if e["kind"] not in SUPPORT_KINDS]
    supports = [e for e in elems if e["kind"] in SUPPORT_KINDS and e["shape"] == "box"]
    samples, arc = sample_route(nodes, spacing)
    coll, coll_segs, sup_fail, sup_segs = [], set(), [], set()
    min_clear, worst, min_head, head_worst = 9e9, None, 9e9, None
    for s in samples:
        x, y, z = s["x"], s["y"], s["z"]
        for e in obstacles:
            if e["shape"] == "box":
                b = e["box"]
                if b[5] <= z or b[4] >= z+HEADROOM:
                    if b[4] >= z and rect_dist(x, y, b) < RADIUS and b[4]-z < min_head:
                        min_head, head_worst = b[4]-z, (e["name"], s["seg"])
                    continue
                d = rect_dist(x, y, b)
            else:
                zlo, zhi = min(e["p0"][2], e["p1"][2])-e["thick"]/2, \
                           max(e["p0"][2], e["p1"][2])+e["thick"]/2
                if zhi <= z or zlo >= z+HEADROOM:
                    continue
                d, _ = seg_dist_xy(x, y, e["p0"], e["p1"])
                d -= e["thick"]/2
            if d < min_clear:
                min_clear, worst = d, (e["name"], round(x, 2), round(y, 2), round(z, 2), s["seg"])
            if d < RADIUS-1e-9:
                coll.append(dict(element=e["name"], kind=e["kind"], seg=s["seg"],
                                 x=round(x, 3), y=round(y, 3), z=round(z, 3),
                                 dist_m=round(d, 3)))
                coll_segs.add(s["seg"])
        ok = False
        for e in supports:
            b = e["box"]
            if b[0]-1e-9 <= x <= b[1]+1e-9 and b[2]-1e-9 <= y <= b[3]+1e-9:
                if s["mode"] == "riser":
                    if z-0.25 <= b[5] <= z+0.02: ok = True; break
                elif abs(b[5]-z) <= 0.02:
                    ok = True; break
        if not ok:
            sup_fail.append(dict(seg=s["seg"], mode=s["mode"], x=round(x, 3),
                                 y=round(y, 3), z=round(z, 3)))
            sup_segs.add(s["seg"])
    return dict(spacing_m=spacing, samples=len(samples), route_length_m=round(arc, 2),
                collision_samples=len(coll), collision_segments=sorted(coll_segs),
                collision_examples=coll[:12],
                collision_elements=sorted({c["element"] for c in coll}),
                min_clearance_m=round(min_clear, 3), min_clearance_at=worst,
                support_fail_samples=len(sup_fail),
                support_fail_segments=sorted(sup_segs),
                support_fail_examples=sup_fail[:12],
                min_headroom_m=round(min_head, 3) if min_head < 9e8 else None,
                min_headroom_at=head_worst)

# third buildings (existing massif, switchable mode B)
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
    return math.hypot(p[0]-(a[0]+t*dx), p[1]-(a[1]+t*dy))
def pt_poly(p, ring):
    return 0.0 if in_ring(p, ring) else min(
        pt_seg(p, ring[i], ring[(i+1) % len(ring)]) for i in range(len(ring)))
obstacles3 = []
for pid, ring in FP.items():
    if pid in HOSTS: continue
    r = [tuple(q) for q in ring]
    xs = [q[0] for q in r]; ys = [q[1] for q in r]
    obstacles3.append(dict(pid=pid, ring=r, bbox=(min(xs), min(ys), max(xs), max(ys)),
                           ground=slabs[pid]["ground_m"], roof=slabs[pid]["roof_z_m"]))
def check_third(nodes, spacing):
    samples, arc = sample_route(nodes, spacing)
    fail, min_clear, worst = [], 9e9, None
    for s in samples:
        for o in obstacles3:
            if o["roof"] <= s["z"] or o["ground"] >= s["z"]+HEADROOM: continue
            bx0, by0, bx1, by1 = o["bbox"]
            if s["x"] < bx0-3 or s["x"] > bx1+3 or s["y"] < by0-3 or s["y"] > by1+3: continue
            d = pt_poly((s["x"], s["y"]), o["ring"])
            if d < min_clear: min_clear, worst = d, (o["pid"], round(s["x"], 2),
                                                     round(s["y"], 2), round(s["z"], 2), s["seg"])
            if d < RADIUS-1e-9:
                fail.append((o["pid"], s["seg"])); break
    return dict(mode="generated + third buildings (footprint extrusion ground..roof; "
                      "hosts K1/X/K2 excluded, host interiors unknown)",
                spacing_m=spacing, samples=len(samples),
                fail_samples=len(fail), fail_pids=sorted({f[0] for f in fail}),
                min_clearance_m=round(min_clear, 3), worst=worst)

# before/after: same checker on v59 elements + v59 diagonal route
v59 = json.load(open(f"{DEV}/vertical-slice-v59.json"))
v59_nodes = [(r["id"], r["x"], r["y"], r["z"], "walk") for r in v59["route"]]
before = check_elements(v59_nodes, v59["elements"], 0.025)
after_050 = check_elements(route, elements, 0.05)
after_025 = check_elements(route, elements, 0.025)
branch_025 = check_elements(branch_room, elements, 0.025)
third_025 = check_third(route, 0.025)

# thin-wall / opening / support / ceiling control tests
def synth(elems, nodes):
    return check_elements(nodes, elems, 0.025)
def sbox(name, kind, x0, x1, y0, y1, z0, z1):
    return dict(name=name, kind=kind, label="temporary", shape="box",
                box=[x0, x1, y0, y1, z0, z1], note="control test")
floor_s = sbox("syn_floor", "floor", -2, 2, -2, 2, -0.15, 0)
tests = {}
# 0.02m thin wall across path must be detected
tests["thin_wall_0.02m_detected"] = synth(
    [floor_s, sbox("syn_wall", "wall", -0.01, 0.01, -1, 1, 0, 2.4)],
    [("a", -1.5, 0, 0, "walk"), ("b", 1.5, 0, 0, "walk")])["collision_samples"] > 0
for w, expect in ((0.5, False), (0.8, True)):
    r = synth([floor_s,
               sbox("syn_w1", "wall", -0.05, 0.05, -1, -w/2, 0, 2.4),
               sbox("syn_w2", "wall", -0.05, 0.05, w/2, 1, 0, 2.4)],
              [("a", -1.5, 0, 0, "walk"), ("b", 1.5, 0, 0, "walk")])
    tests[f"opening_{w}m_pass={expect}"] = (r["collision_samples"] == 0) == expect
tests["floor_gap_detected"] = synth(
    [sbox("syn_f1", "floor", -2, -0.3, -1, 1, -0.15, 0),
     sbox("syn_f2", "floor", 0.3, 2, -1, 1, -0.15, 0)],
    [("a", -1.5, 0, 0, "walk"), ("b", 1.5, 0, 0, "walk")])["support_fail_samples"] > 0
tests["ceiling_1.8m_detected"] = synth(
    [floor_s, sbox("syn_ceil", "ceiling", -2, 2, -1, 1, 1.8, 1.95)],
    [("a", -1.5, 0, 0, "walk"), ("b", 1.5, 0, 0, "walk")])["collision_samples"] > 0
tests["clear_path_passes"] = synth(
    [floor_s, sbox("syn_ceil2", "ceiling", -2, 2, -1, 1, 2.4, 2.55)],
    [("a", -1.5, 0, 0, "walk"), ("b", 1.5, 0, 0, "walk")])["collision_samples"] == 0

openings = [
    dict(name="street_entrance_road_level", width_m=1.6, height_m=2.3, label="temporary",
         state="open_frame", passage="PASS_vs_assumption",
         note="road-level entrance; NOT ground-alley connection"),
    dict(name="L_corner_K1_to_XK2", width_m=1.6, height_m=round(K1_Z+CORR_H-0.29-XK2_Z, 2),
         label="inferred", state="open_cut_v60", passage="PASS_vs_assumption"),
    dict(name="K1X_connector", width_m=1.6, height_m=2.4,
         label="documented_existence/geometry_inferred", state="open_frame",
         passage="PASS_vs_assumption"),
    dict(name="XK2_connector", width_m=1.6, height_m=2.4,
         label="documented_existence/geometry_inferred", state="open_frame",
         passage="PASS_vs_assumption"),
    dict(name="corridor_to_vestibule_door", width_m=0.9, height_m=2.1, label="temporary",
         state="leaf_open_modelled", passage="PASS_if_open; FAIL_if_closed (separate)"),
    dict(name="tower_east_door_entry", width_m=0.9, height_m=2.1, label="temporary",
         state="leaf_open_modelled", passage="PASS_if_open; FAIL_if_closed (separate)"),
    dict(name="bulkhead_roof_door", width_m=0.9, height_m=2.1, label="temporary",
         state="leaf_open_modelled", passage="PASS_if_open; FAIL_if_closed (separate)",
         note="documented roof connection = 0"),
    dict(name="bulkhead_hatch", width_m=0.8, height_m=1.1, label="temporary",
         state="lid_open_modelled", passage="N/A_horizontal_hatch"),
    dict(name="room_door", width_m=0.9, height_m=2.1, label="temporary",
         state="leaf_open_modelled", passage="PASS_if_open; FAIL_if_closed (separate)"),
    dict(name="room_window", width_m=1.6, height_m=1.0, label="temporary",
         state="glazed", passage="N/A_window"),
    dict(name="closed_doors_corridor", width_m=0.9, height_m=2.1, label="temporary",
         state="closed", passage="FAIL_closed_by_design (not on route)"),
]
encroachment = [
    dict(element="corr_shoe_rack", protrusion_m=0.35, clear_width_m=1.25,
         verdict="PASS_capsule (centreline dist 0.55m)"),
    dict(element="corr_meter_box", protrusion_m=0.18, clear_width_m=1.42,
         verdict="PASS_capsule (centreline dist 0.62m)"),
    dict(element="corr_pipe_W/E", protrusion_m=0.12, clear_width_m=None,
         verdict="above 2.0m cylinder; headroom to pipe underside 2.17m"),
    dict(element="corr_notice_board", protrusion_m=0.06, clear_width_m=1.54,
         verdict="PASS_capsule"),
]

label_counts = Counter(e["label"] for e in elements)
kind_counts = Counter(e["kind"] for e in elements)
def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""): h.update(c)
    return h.hexdigest()
walker = dict(
    method="tread-top route (walk/riser/landing separated), capsule r=0.30m "
           "height 2.0m, ALL generated box/beam elements as obstacles "
           "(support kinds excluded), foot support vs floor/landing/tread "
           "tops, headroom separate, openings state/passage separate",
    before_v59_same_checker=dict(
        collision_samples=before["collision_samples"],
        collision_segments=len(before["collision_segments"]),
        collision_elements=before["collision_elements"],
        support_fail_samples=before["support_fail_samples"],
        support_fail_segments=len(before["support_fail_segments"]),
        note="Chappy VS-02 independent check: 10 collision segments / 36 "
             "support segments (their limited test); this rerun is the "
             "v60 all-element checker on v59 geometry for before/after"),
    after_v60_0_050=after_050, after_v60_0_025=after_025,
    convergence=dict(
        collision_verdict_same=(after_050["collision_samples"] == 0) ==
                               (after_025["collision_samples"] == 0),
        support_verdict_same=(after_050["support_fail_samples"] == 0) ==
                             (after_025["support_fail_samples"] == 0),
        min_clearance_0_050=after_050["min_clearance_m"],
        min_clearance_0_025=after_025["min_clearance_m"]),
    branch_room_0_025=branch_025,
    third_buildings_mode=third_025,
    control_tests=tests,
    openings=openings, encroachment=encroachment,
    failure_list=dict(
        collision_segments=after_025["collision_segments"],
        support_fail_segments=after_025["support_fail_segments"],
        branch_collision_segments=branch_025["collision_segments"],
        branch_support_fail_segments=branch_025["support_fail_segments"]),
    known_constraint_v58="v58 centroid route capsule FAIL min 0.013m vs "
                          "217/225/243 retained",
    walkability_asserted=False)
ledger = dict(
    version="v60 vertical slice phase1-fix + phase2 life trial 2026-12-13",
    instruction="RYU-KOWLOON-VERTICALSLICE-20261213-01 / CH-KOWLOON-VS-02",
    base="kowloon-base-v30.blend", base_sha256=sha(f"{DEV}/kowloon-base-v30.blend"),
    era_assumption="c.1992 pre-demolition prototype basis [assumption]",
    route=[dict(id=n, x=x, y=y, z=z, mode_to_next=m) for n, x, y, z, m in route],
    branch_room=[dict(id=n, x=x, y=y, z=z, mode_to_next=m) for n, x, y, z, m in branch_room],
    elements=elements, decks_reference=decks,
    element_count=len(elements), label_counts=dict(label_counts),
    kind_counts=dict(kind_counts), walker=walker,
    blockers=[
        "ground-level entrance/alley unknown; road-level entrance is not "
        "a ground-alley connection",
        "opening positions/widths, corridor width, ceiling heights unknown",
        "K2 stair position unknown; roof opening unknown (documented=0)",
        "trial room position/furniture temporary; no historical claim",
        "deck notch reality unknown, kept unfilled",
        "18 overlap pairs historical determination pending (original map unobtained)",
        "v58 capsule FAIL on centroid route (0.013m, 217/225/243) retained",
        "host building interiors/partitions unknown; third-building mode "
        "excludes hosts"],
    note="Prototype geometry only; not proof of historical path or walkability.")
json.dump(ledger, open(f"{DEV}/vertical-slice-v60.json", "w"), ensure_ascii=False, indent=1)
with open(f"{DEV}/dimensions-v60.csv", "w", newline="") as f:
    w = csv.writer(f); w.writerow(["element", "kind", "label", "dx_m", "dy_m", "dz_m", "note"])
    for e in elements:
        if e["shape"] == "box":
            x0, x1, y0, y1, z0, z1 = e["box"]
            w.writerow([e["name"], e["kind"], e["label"], round(x1-x0, 3),
                        round(y1-y0, 3), round(z1-z0, 3), e["note"]])
        else:
            w.writerow([e["name"], e["kind"], e["label"], "", "",
                        round(math.dist(e["p0"], e["p1"]), 3),
                        f"beam length; thick {e['thick']} {e['note']}"])
with open(f"{DEV}/openings-v60.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=["name", "width_m", "height_m", "label",
                                      "state", "passage", "note"])
    w.writeheader()
    for o in openings: w.writerow({k: o.get(k, "") for k in w.fieldnames})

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
for e in elements:
    if e["shape"] == "box" and e["kind"] in SUPPORT_KINDS and e["box"][5] < 20:
        b = e["box"]
        ax.add_patch(Rectangle((b[0], b[2]), b[1]-b[0], b[3]-b[2],
                               fc="orange", alpha=0.30, ec="darkorange", lw=0.5))
ax.plot([r[1] for r in route], [r[2] for r in route], "r-", lw=1.4)
ax.plot([r[1] for r in branch_room], [r[2] for r in branch_room], "m-", lw=1.6)
ax.add_patch(Rectangle((RX0, RY0), RX1-RX0, RY1-RY0, fc="magenta", alpha=0.12, ec="magenta"))
ax.annotate("trial room [temporary]", (RX0, RY1+0.4), fontsize=8, color="magenta")
ax.set_aspect("equal"); ax.set_xlim(-42, 4); ax.set_ylim(6, 52)
ax.set_title("v60 plan: route(red), room branch(magenta), floors(orange)\n"
             "L-corner cut / stair-entry door / ceiling cut / bulkhead roof")
dist, dacc = [], 0.0
for i, r in enumerate(route):
    if i: dacc += math.dist(route[i-1][1:4], r[1:4])
    dist.append(dacc)
ax2.plot(dist, [r[3] for r in route], "-", lw=1.2)
ax2.set_xlabel("route distance m (tread-top profile)"); ax2.set_ylabel("z m")
ax2.set_title(f"profile: collisions {after_025['collision_samples']} samples / "
              f"support fails {after_025['support_fail_samples']} @0.025m")
plt.tight_layout(); plt.savefig(f"{DEV}/vertical-slice-v60-check.png", dpi=130)
print("elements", len(elements), dict(label_counts))
print("kinds", dict(kind_counts))
print("before v59: coll", before["collision_samples"], "segs", len(before["collision_segments"]),
      before["collision_elements"], "support fail", before["support_fail_samples"],
      "segs", len(before["support_fail_segments"]))
for nm, r in (("after0.05", after_050), ("after0.025", after_025), ("branch", branch_025)):
    print(nm, "samples", r["samples"], "coll", r["collision_samples"], r["collision_elements"],
          "supfail", r["support_fail_samples"], "minclear", r["min_clearance_m"], r["min_clearance_at"],
          "minhead", r["min_headroom_m"], r["min_headroom_at"])
print("third", third_025)
print("tests", tests)
print("route_length", after_025["route_length_m"])
