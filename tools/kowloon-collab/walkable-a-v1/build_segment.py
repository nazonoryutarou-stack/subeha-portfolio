#!/usr/bin/env python3
"""九龍城寨 区間A ローカル試作 v1 ビルド
原モデル (kowloon-base-v28 / kowloon-k1xk2-v28) は読み取りのみ・無改変。
周辺外観を切り出しマテリアル別マージ、K1/X/K2 外殻のコピーに廊下トンネルを開口し、
推定レイヤー (廊下内装・道路・段差表現・扉) を別オブジェクト群として分離する。
接続の存在は確定[記載]、開口位置・床高・1.375m差の実態は不明/モデル仮定。
"""
import bpy, json, os, collections
from mathutils import Vector

DEV = "/home/hatch/workspace/video-studio/cloud-blender/dev"
OUT = os.path.join(DEV, "walkable-a-v1")
BASE = os.path.join(DEV, "kowloon-base-v28.blend")
K1XK2 = os.path.join(DEV, "kowloon-k1xk2-v28.blend")

# 歩行区間パラメータ (Blender座標: x=東, y=北, z=上)
K1_FLOOR = 18.825   # 候補4F床 [推定: 地盤推定+階高仮定2.65]
XK2_FLOOR = 17.45   # 候補4F床 [推定] 差1.375mは地盤推定差そのもの。歴史的段差ではない
CORR_H = 2.5
CX0, CX1 = -12.0, -10.4          # K1廊下 x範囲 (幅1.6m) [推定配置]
EY0, EY1 = 18.94, 20.54          # X/K2廊下 y範囲 (幅1.6m) [推定配置]
TERM_X = -28.0                   # K2終点 [推定]
SHELL_NAMES = ["KWC_BLD_S023_0_F10", "KWC_BLD_S023_1_F10", "KWC_BLD_224_F12", "KWC_BLD_214_F13"]
SHELL_LABEL = {"KWC_BLD_S023_0_F10": "K1a", "KWC_BLD_S023_1_F10": "K1b",
               "KWC_BLD_224_F12": "X", "KWC_BLD_214_F13": "K2"}

bpy.ops.wm.open_mainfile(filepath=BASE)

def bbox_center(o):
    bb = [o.matrix_world @ Vector(c) for c in o.bound_box]
    return Vector((sum(v.x for v in bb)/8, sum(v.y for v in bb)/8, sum(v.z for v in bb)/8))

def in_interior(o):
    return any(c.name == "Interior" for c in o.users_collection)

keep, shells, wins = [], [], []
for o in list(bpy.data.objects):
    if o.type != "MESH" or in_interior(o):
        continue
    c = bbox_center(o)
    if not (-42 <= c.x <= 2 and 6 <= c.y <= 50):
        continue
    if o.name in SHELL_NAMES:
        shells.append(o)
    elif o.name.startswith("WIN22_") and any(s in o.name for s in ("S023", "BLD_214")):
        wins.append(o)
    else:
        keep.append(o)
print(f"context={len(keep)} shells={[o.name for o in shells]} wins={[o.name for o in wins]}")

keep_set = set(keep + shells + wins)
for o in list(bpy.data.objects):
    if o not in keep_set:
        bpy.data.objects.remove(o, do_unlink=True)

# --- コンテキストをマテリアル構成別にマージ (描画コール削減) ---
groups = collections.defaultdict(list)
for o in keep:
    key = tuple(m.name if m else "None" for m in o.data.materials)
    groups[key].append(o)
merged = []
for key, objs in groups.items():
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    if len(objs) > 1:
        bpy.ops.object.join()
    o = bpy.context.view_layer.objects.active
    o.name = "L0_CTX_" + "_".join(key)[:48]
    o["evidence"] = "推定(外観のみ区域。輪郭は測量/写真由来、窓・小物は統計配置を含む)"
    o["zone"] = "exterior_only"
    o["source_id"] = "kowloon-base-v28"
    merged.append(o)
print("merged context objects:", len(merged))

for o in wins:
    o.name = "L0_CTX_WIN_" + o.name
    o["evidence"] = "推定(窓の統計配置。実位置ではない)"
    o["zone"] = "exterior_only"
    o["source_id"] = "kowloon-base-v28 WIN22"

# --- 外殻コピーに廊下トンネルを開口 (原本は不変、これはコピー上) ---
def make_box(name, x0, x1, y0, y1, z0, z1, mat=None):
    bpy.ops.mesh.primitive_cube_add(location=((x0+x1)/2, (y0+y1)/2, (z0+z1)/2))
    o = bpy.context.active_object
    o.dimensions = (abs(x1-x0), abs(y1-y0), abs(z1-z0))
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    o.name = name
    if mat:
        o.data.materials.append(mat)
    return o

def make_k1_cutter():
    # K1廊下+接続部のトンネルを一体型プロファイルカッターにする。
    # 箱2個の逐次ブーリアンは境界(y=23.6等)に内面キャップを残し廊下を塞いだ。
    prof = [(EY0, XK2_FLOOR), (23.6, XK2_FLOOR), (23.6, K1_FLOOR),
            (41.0, K1_FLOOR), (41.0, K1_FLOOR+CORR_H), (EY0, K1_FLOOR+CORR_H)]
    verts = [(x, y, z) for x in (CX0, CX1) for y, z in prof]
    n = len(prof)
    faces = [tuple(range(n-1, -1, -1)), tuple(range(n, 2*n))]
    for i in range(n):
        j = (i+1) % n
        faces.append((i, j, j+n, i+n))
    me = bpy.data.meshes.new("CUT_K1_POLY")
    me.from_pydata(verts, [], faces); me.update()
    o = bpy.data.objects.new("CUT_K1_POLY", me)
    bpy.context.scene.collection.objects.link(o)
    bpy.context.view_layer.objects.active = o; o.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.normals_make_consistent(inside=False)
    bpy.ops.object.mode_set(mode="OBJECT"); o.select_set(False)
    return o

cutters = {
    "K1": [make_k1_cutter()],
    "X":  [make_box("CUT_JUNC_X", CX0, CX1, EY0, 23.6, XK2_FLOOR, K1_FLOOR+CORR_H),
           make_box("CUT_X", TERM_X-0.5, CX1, EY0, EY1, XK2_FLOOR, XK2_FLOOR+CORR_H)],
    "K2": [],
}
# K1は2ピースとも同じカッターを当てる
cutters["K1a"] = cutters["K1"]; cutters["K1b"] = cutters["K1"]

ALL_CUTS = []
for _cuts in cutters.values():
    for _c in _cuts:
        if _c not in ALL_CUTS: ALL_CUTS.append(_c)
# rev2: 全カッターを全外殻に当てると FLOAT ブーリアンが壊れ、K1b が
# カッター形状の固体になって入口を塞いだ（レンダ+レイキャストで確認）。
# 棟ごとに関連カッターだけを当てる。K2 は X 廊下カッターのみ。
cutters["K2"] = [cutters["X"][1]]
for o in shells:
    label = SHELL_LABEL[o.name]
    for cut in cutters[label]:
        mod = o.modifiers.new("corr_cut", "BOOLEAN")
        mod.operation = "DIFFERENCE"
        # rev2: FLOATはカッター端面(y=41)のキャップ面を残し入口北側を塞いだ
        # (レンダ+レイキャストで確認)。関連カッターのみ+EXACTで解消。
        mod.solver = "EXACT"
        mod.object = cut
        bpy.context.view_layer.objects.active = o
        bpy.ops.object.modifier_apply(modifier=mod.name)
    o.name = f"L1_SHELL_{label}"
    o["evidence"] = "棟輪郭・記録階数=確定寄り(輪郭一致/記載)。廊下開口の位置・幅=推定(接触帯内の配置)"
    o["zone"] = "walkable_shell_copy"
    o["source_id"] = "kowloon-base-v28 shell copy; opening position estimated"
# ブーリアンが残すカッター端面キャップ（入口北側 y=41 等）を除去する。
# 外殻は開いたサーフェスでブーリアン結果に端面が残るため、歩行体積内に
# 重心がある面を削除する（廊下内面は L2 推定レイヤーが覆う）。
import bmesh as _bm_mod
_TUNNELS = [(CX0-0.01, CX1+0.01, EY0-0.04, 41.01, XK2_FLOOR-0.05, K1_FLOOR+CORR_H+0.05),
            (TERM_X-0.6, CX1+0.01, EY0-0.04, EY1+0.04, XK2_FLOOR-0.05, XK2_FLOOR+CORR_H+0.05)]
def _delete_faces_in_tunnels(o):
    bm = _bm_mod.new(); bm.from_mesh(o.data)
    kill = []
    for f in bm.faces:
        c = o.matrix_world @ f.calc_center_median()
        if any(x0 < c.x < x1 and y0 < c.y < y1 and z0 < c.z < z1
               for x0, x1, y0, y1, z0, z1 in _TUNNELS):
            kill.append(f)
    if kill:
        print("tunnel face cleanup:", o.name, len(kill))
        _bm_mod.ops.delete(bm, geom=kill, context="FACES")
        bm.to_mesh(o.data)
    bm.free()
for _o in shells:
    _delete_faces_in_tunnels(_o)

# カッターは後段(周辺棟切断)でも使うため、ここでは削除しない

# --- 推定レイヤー素材 ---
# rev2 (2026-12-12 チャッピー検収 dd3a660 対応):
# 壁厚0.15m・開口枠・照明器具・配管・腰壁・扉枠等は史料裏付けなしの推定表現。
# 裏付けがあるのは「廊下/接続の存在」と棟同定まで。素材・寸法は一般的な
# 旧式集合住宅の範囲に寄せた推定であり、実在の内装の主張ではない。
def mat(name, rgb, rough=0.9, alpha=1.0, emission=None):
    m = bpy.data.materials.new(name)
    m.diffuse_color = (*rgb, alpha)
    m.use_nodes = True
    bsdf = m.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*rgb, 1)
    bsdf.inputs["Roughness"].default_value = rough
    if emission:
        bsdf.inputs["Emission Color"].default_value = (*emission, 1)
        bsdf.inputs["Emission Strength"].default_value = 1.6
    if alpha < 1:
        bsdf.inputs["Alpha"].default_value = alpha
        m.surface_render_method = "BLENDED"
    return m

M_FLOOR = mat("EST_floor", (0.40, 0.38, 0.35))
M_FLOOR_EDGE = mat("EST_floor_edge", (0.30, 0.29, 0.27))
# 壁は3色調を不均一な区間で切り替え、均一平面に見せない[推定表現]
M_WALLS = [mat("EST_wall_plaster_a", (0.62, 0.58, 0.50)),
           mat("EST_wall_plaster_b", (0.57, 0.54, 0.47)),
           mat("EST_wall_plaster_c", (0.65, 0.60, 0.51))]
M_WALL = M_WALLS[0]
M_WAINSCOT = mat("EST_wainscot", (0.38, 0.40, 0.37))   # 腰壁[推定]
M_SKIRT = mat("EST_skirting", (0.22, 0.22, 0.21))
M_CEIL  = mat("EST_ceiling", (0.55, 0.54, 0.50))
M_BEAM  = mat("EST_beam", (0.50, 0.48, 0.44))
M_DOOR  = mat("EST_door_closed", (0.16, 0.20, 0.22), 0.7)
M_DOOR2 = mat("EST_door_closed_b", (0.24, 0.19, 0.15), 0.7)
M_FRAME = mat("EST_door_frame", (0.34, 0.32, 0.29), 0.8)
M_PIPE  = mat("EST_pipe", (0.45, 0.46, 0.47), 0.55)
M_TUBE  = mat("EST_fluor_tube", (0.92, 0.94, 0.90), 0.4, emission=(0.85, 0.90, 0.82))
M_FIXTURE = mat("EST_fluor_fixture", (0.70, 0.71, 0.70), 0.6)
M_ROAD  = mat("EST_road_asphalt", (0.13, 0.13, 0.14))
M_LINE  = mat("EST_road_line", (0.85, 0.82, 0.70))
M_STEP  = mat("EST_step", (0.48, 0.45, 0.40))
M_WARN  = mat("EST_step_edge", (0.85, 0.65, 0.10))
M_SIGN  = mat("EST_sign_plate", (0.55, 0.12, 0.10), 0.6)
M_GROUND= mat("EST_ground", (0.30, 0.30, 0.29))

est = []
def est_box(name, x0, x1, y0, y1, z0, z1, material, evidence):
    o = make_box("L2_EST_" + name, x0, x1, y0, y1, z0, z1, material)
    o["evidence"] = evidence
    o["zone"] = "walkable"
    o["source_id"] = "walkable-segment-spec-v1 (estimated placement)"
    est.append(o)
    return o

EV_CORR = "推定(廊下の存在=確定[記載1993調査]、中心線・幅・内装・壁厚0.15m・素材=推定配置)"
EV_FIT  = "推定表現(照明器具・配管・腰壁等の造作。城寨一般の要素だが当該廊下の記録なし)"
WT = 0.15  # 壁厚[推定。史料値ではない]
STEP_Y1, STEP_Y0 = 23.44, 21.20   # 段差表現の走行区間 (北端..南端)
N_RISER = 8
RISER = (K1_FLOOR - XK2_FLOOR) / N_RISER   # 0.171875m
TREAD = (STEP_Y1 - STEP_Y0) / N_RISER      # 0.28m
# K1廊下 (南北)。床は段差北端から
est_box("K1_floor", CX0, CX1, STEP_Y1, 39.9, K1_FLOOR-0.15, K1_FLOOR, M_FLOOR, EV_CORR)
est_box("K1_floor_edge_W", CX0, CX0+0.12, STEP_Y1, 39.9, K1_FLOOR, K1_FLOOR+0.008, M_FLOOR_EDGE, EV_FIT)
est_box("K1_floor_edge_E", CX1-0.12, CX1, STEP_Y1, 39.9, K1_FLOOR, K1_FLOOR+0.008, M_FLOOR_EDGE, EV_FIT)
est_box("K1_ceil", CX0, CX1, STEP_Y1, 39.9, K1_FLOOR+CORR_H, K1_FLOOR+CORR_H+0.15, M_CEIL, EV_CORR)
# 壁: 不均一区間+腰壁+巾木 (両側)
SEG = [23.44, 27.1, 29.6, 33.9, 36.2, 39.9]
for side, (wx0, wx1) in enumerate(((CX0-WT, CX0), (CX1, CX1+WT))):
    for i in range(len(SEG)-1):
        est_box(f"K1_wall_{side}_{i}", wx0, wx1, SEG[i], SEG[i+1],
                K1_FLOOR, K1_FLOOR+CORR_H, M_WALLS[(i+side) % 3], EV_CORR)
    fx0, fx1 = (CX0, CX0+0.02) if side == 0 else (CX1-0.02, CX1)
    est_box(f"K1_wainscot_{side}", fx0, fx1, STEP_Y1, 39.9, K1_FLOOR+0.09, K1_FLOOR+0.92, M_WAINSCOT, EV_FIT)
    est_box(f"K1_skirt_{side}", fx0, fx1, STEP_Y1, 39.9, K1_FLOOR, K1_FLOOR+0.09, M_SKIRT, EV_FIT)
# 天井梁+蛍光灯器具+配管 (不均一間隔)[推定表現]
for i, y in enumerate((25.3, 28.7, 31.4, 35.1, 38.3)):
    est_box(f"K1_beam_{i}", CX0, CX1, y, y+0.18, K1_FLOOR+CORR_H-0.22, K1_FLOOR+CORR_H, M_BEAM, EV_FIT)
for i, y in enumerate((26.8, 30.2, 33.6, 37.2)):
    est_box(f"K1_fluor_fix_{i}", -11.55, -10.85, y, y+1.25, K1_FLOOR+CORR_H-0.07, K1_FLOOR+CORR_H, M_FIXTURE, EV_FIT)
    est_box(f"K1_fluor_tube_{i}", -11.48, -10.92, y+0.06, y+1.19, K1_FLOOR+CORR_H-0.11, K1_FLOOR+CORR_H-0.07, M_TUBE, EV_FIT)
est_box("K1_pipe", CX0+0.03, CX0+0.13, STEP_Y1, 39.9, K1_FLOOR+CORR_H-0.32, K1_FLOOR+CORR_H-0.22, M_PIPE, EV_FIT)
# 段差表現 (K1->X): 8段。旧5段は蹴上0.275mで階段として過大だったため、
# 一般的な蹴上範囲に寄せて走行長を北へ延長した[推定表現]。
# 1.375mはモデル仮定由来、歴史的段差ではない。床判定は踏面と一致させる(ビューア側)。
EV_STEP = "推定表現(候補床差1.375mは地盤推定差そのもの。段差/斜路/階の数え方の差か不明。8段・蹴上0.172m・踏面0.28mは歩行可能な階段形に寄せた暫定表現で、歴史的段差と称さない)"
for i in range(N_RISER):
    y1 = STEP_Y1 - i*TREAD; y0 = y1 - TREAD
    top = K1_FLOOR - (i+1)*RISER
    est_box(f"step_{i+1}", CX0, CX1, y0, y1, XK2_FLOOR-0.15, top, M_STEP, EV_STEP)
    est_box(f"step_edge_{i+1}", CX0, CX1, y0, y0+0.05, top, top+0.012, M_WARN, EV_STEP)
est_box("junc_floor", CX0, CX1, EY0, STEP_Y0, XK2_FLOOR-0.15, XK2_FLOOR, M_FLOOR, EV_CORR)
est_box("junc_wall_W", CX0-WT, CX0, EY1, STEP_Y1, XK2_FLOOR, K1_FLOOR+CORR_H, M_WALLS[1], EV_CORR)
est_box("junc_wall_E", CX1, CX1+WT, EY1, STEP_Y1, XK2_FLOOR, K1_FLOOR+CORR_H, M_WALLS[2], EV_CORR)
est_box("junc_wainscot_W", CX0, CX0+0.02, EY1, STEP_Y1, XK2_FLOOR+0.09, XK2_FLOOR+0.92, M_WAINSCOT, EV_FIT)
est_box("junc_wainscot_E", CX1-0.02, CX1, EY1, STEP_Y1, XK2_FLOOR+0.09, XK2_FLOOR+0.92, M_WAINSCOT, EV_FIT)
est_box("junc_ceil", CX0, CX1, EY0, STEP_Y1, K1_FLOOR+CORR_H, K1_FLOOR+CORR_H+0.15, M_CEIL, EV_CORR)
# 接続開口のまぐさ (開口高2.1m)[推定配置。開口実位置は不明]
est_box("junc_lintel", CX0, CX1, EY1-0.08, EY1+0.08, XK2_FLOOR+2.1, K1_FLOOR+CORR_H, M_BEAM,
        "推定(接続開口の枠表現。開口位置は接触帯内の推定、実位置不明)")
est_box("junc_fluor_fix", -11.55, -10.85, 19.15, 20.4, K1_FLOOR+CORR_H-0.07, K1_FLOOR+CORR_H, M_FIXTURE, EV_FIT)
est_box("junc_fluor_tube", -11.48, -10.92, 19.21, 20.34, K1_FLOOR+CORR_H-0.11, K1_FLOOR+CORR_H-0.07, M_TUBE, EV_FIT)
# X/K2廊下 (東西)
est_box("XK2_floor", TERM_X, CX1, EY0, EY1, XK2_FLOOR-0.15, XK2_FLOOR, M_FLOOR, EV_CORR)
est_box("XK2_floor_edge_N", TERM_X, CX0, EY1-0.12, EY1, XK2_FLOOR, XK2_FLOOR+0.008, M_FLOOR_EDGE, EV_FIT)
est_box("XK2_floor_edge_S", TERM_X, CX1, EY0, EY0+0.12, XK2_FLOOR, XK2_FLOOR+0.008, M_FLOOR_EDGE, EV_FIT)
est_box("XK2_ceil", TERM_X, CX1, EY0, EY1, XK2_FLOOR+CORR_H, XK2_FLOOR+CORR_H+0.15, M_CEIL, EV_CORR)
SEG2 = [-28.0, -24.3, -21.8, -17.9, -14.6, -12.0]
for i in range(len(SEG2)-1):
    est_box(f"XK2_wall_N_{i}", SEG2[i], SEG2[i+1], EY1, EY1+WT, XK2_FLOOR, XK2_FLOOR+CORR_H, M_WALLS[i % 3], EV_CORR)
SEG3 = [-28.0, -25.1, -22.4, -18.6, -15.3, -10.4]
for i in range(len(SEG3)-1):
    est_box(f"XK2_wall_S_{i}", SEG3[i], SEG3[i+1], EY0-WT, EY0, XK2_FLOOR, XK2_FLOOR+CORR_H, M_WALLS[(i+1) % 3], EV_CORR)
est_box("XK2_wainscot_N", TERM_X, CX0, EY1-0.02, EY1, XK2_FLOOR+0.09, XK2_FLOOR+0.92, M_WAINSCOT, EV_FIT)
est_box("XK2_wainscot_S", TERM_X, CX1, EY0, EY0+0.02, XK2_FLOOR+0.09, XK2_FLOOR+0.92, M_WAINSCOT, EV_FIT)
est_box("XK2_skirt_N", TERM_X, CX0, EY1-0.02, EY1, XK2_FLOOR, XK2_FLOOR+0.09, M_SKIRT, EV_FIT)
est_box("XK2_skirt_S", TERM_X, CX1, EY0, EY0+0.02, XK2_FLOOR, XK2_FLOOR+0.09, M_SKIRT, EV_FIT)
for i, x in enumerate((-24.8, -20.9, -16.7, -13.2)):
    est_box(f"XK2_beam_{i}", x, x+0.18, EY0, EY1, XK2_FLOOR+CORR_H-0.22, XK2_FLOOR+CORR_H, M_BEAM, EV_FIT)
for i, x in enumerate((-26.3, -22.6, -18.9, -15.0)):
    est_box(f"XK2_fluor_fix_{i}", x, x+1.25, 19.39, 20.09, XK2_FLOOR+CORR_H-0.07, XK2_FLOOR+CORR_H, M_FIXTURE, EV_FIT)
    est_box(f"XK2_fluor_tube_{i}", x+0.06, x+1.19, 19.46, 20.02, XK2_FLOOR+CORR_H-0.11, XK2_FLOOR+CORR_H-0.07, M_TUBE, EV_FIT)
est_box("XK2_pipe", TERM_X, CX0, EY1-0.13, EY1-0.03, XK2_FLOOR+CORR_H-0.32, XK2_FLOOR+CORR_H-0.22, M_PIPE, EV_FIT)
# X->K2 接続開口まぐさ (x=-18 付近)[推定配置]
est_box("xk2_lintel", -18.08, -17.92, EY0, EY1, XK2_FLOOR+2.1, XK2_FLOOR+CORR_H, M_BEAM,
        "推定(接続開口の枠表現。開口位置は接触帯内の推定、実位置不明)")
est_box("terminus_wall", TERM_X-WT, TERM_X, EY0, EY1, XK2_FLOOR, XK2_FLOOR+CORR_H, M_WALL,
        "推定(終点は試作の打ち切り。K2以遠・貫通路は未再現)")
est_box("terminus_sign", TERM_X+0.01, TERM_X+0.06, 19.2, 20.3, XK2_FLOOR+1.3, XK2_FLOOR+2.0, M_SIGN,
        "推定(解説札の位置。文言はビューア側)")
# 閉じた扉 (住戸内部=未再現)。枠+扉面+まぐさ、寸法は不均一[推定配置]
EV_DOOR = "推定配置(扉位置・寸法不明。内部は未再現区域)"
def door_ns(tag, face_x, inward, y, w, h, material, floor):
    # face_x=廊下側壁面, inward=+1/-1 廊下内へ張り出す向き。枠は0.03m張り出し
    fx0, fx1 = sorted((face_x, face_x + inward*0.03))
    est_box(f"{tag}_frame_L", fx0, fx1, y-0.06, y, floor, floor+h+0.06, M_FRAME, EV_DOOR)
    est_box(f"{tag}_frame_R", fx0, fx1, y+w, y+w+0.06, floor, floor+h+0.06, M_FRAME, EV_DOOR)
    est_box(f"{tag}_frame_T", fx0, fx1, y-0.06, y+w+0.06, floor+h, floor+h+0.06, M_FRAME, EV_DOOR)
    px0, px1 = sorted((face_x - inward*0.04, face_x + inward*0.005))
    est_box(f"{tag}_panel", px0, px1, y, y+w, floor, floor+h, material, EV_DOOR)
for i, (y, w, h) in enumerate(((26.0,0.9,2.0),(30.1,0.85,1.95),(34.2,0.95,2.05))):
    door_ns(f"door_K1W_{i}", CX0, +1, y, w, h, M_DOOR if i%2==0 else M_DOOR2, K1_FLOOR)
for i, (y, w, h) in enumerate(((27.6,0.88,2.0),(31.7,0.92,1.98),(35.8,0.86,2.02))):
    door_ns(f"door_K1E_{i}", CX1, -1, y, w, h, M_DOOR2 if i%2==0 else M_DOOR, K1_FLOOR)
for i, (x, w, h) in enumerate(((-15.2,0.9,2.0),(-20.4,0.86,1.96),(-24.6,0.94,2.04))):
    est_box(f"door_XK2S_{i}_frame_L", x-0.06, x, EY0, EY0+0.03, XK2_FLOOR, XK2_FLOOR+h+0.06, M_FRAME, EV_DOOR)
    est_box(f"door_XK2S_{i}_frame_R", x+w, x+w+0.06, EY0, EY0+0.03, XK2_FLOOR, XK2_FLOOR+h+0.06, M_FRAME, EV_DOOR)
    est_box(f"door_XK2S_{i}_frame_T", x-0.06, x+w+0.06, EY0, EY0+0.03, XK2_FLOOR+h, XK2_FLOOR+h+0.06, M_FRAME, EV_DOOR)
    est_box(f"door_XK2S_{i}_panel", x, x+w, EY0-0.04, EY0+0.005, XK2_FLOOR, XK2_FLOOR+h,
            M_DOOR if i%2==0 else M_DOOR2, EV_DOOR)
# 入口フレーム+看板 (北面、位置推定)。開口の見込み深さで壁厚を見せる
EV_ENT = "推定(入口位置不明。北面に推定配置、Girard北面写真の採録未了)"
est_box("entrance_jamb_L", CX0-WT, CX0, 39.55, 40.0, K1_FLOOR, K1_FLOOR+2.3, M_FRAME, EV_ENT)
est_box("entrance_jamb_R", CX1, CX1+WT, 39.55, 40.0, K1_FLOOR, K1_FLOOR+2.3, M_FRAME, EV_ENT)
est_box("entrance_lintel", CX0-WT, CX1+WT, 39.55, 40.0, K1_FLOOR+2.3, K1_FLOOR+2.6, M_WALL, EV_ENT)
est_box("entrance_threshold", CX0, CX1, 39.7, 40.1, K1_FLOOR, K1_FLOOR+0.02, M_FLOOR_EDGE, EV_ENT)
est_box("entrance_sign", CX0-0.3, CX1+0.3, 39.95, 40.05, K1_FLOOR+2.65, K1_FLOOR+3.35, M_SIGN, EV_ENT)
# 東頭村道デッキ (道路同レベル=確定[記載]、形状=推定)
EV_ROAD = "推定(東頭村道と廊下が同標高=確定[記載]。道路形状・幅は新規作成の推定)"
est_box("road_deck", -22, 0, 39.7, 48.0, K1_FLOOR-0.3, K1_FLOOR, M_ROAD, EV_ROAD)
est_box("road_parapet_N", -22, 0, 47.7, 48.0, K1_FLOOR, K1_FLOOR+1.0, M_WALL, EV_ROAD)
est_box("road_curb_W", -22, -21.7, 39.7, 48.0, K1_FLOOR, K1_FLOOR+0.9, M_WALL, EV_ROAD)
est_box("road_curb_E", -0.3, 0, 39.7, 48.0, K1_FLOOR, K1_FLOOR+0.9, M_WALL, EV_ROAD)
for i in range(6):
    est_box(f"road_line_{i}", -18+i*3.2, -16.6+i*3.2, 43.6, 43.8, K1_FLOOR, K1_FLOOR+0.012, M_LINE, EV_ROAD)
est_box("ground", -46, 6, -2, 56, 7.7, 7.9, M_GROUND, "推定(地盤面。道路・対向側街並みは未再現)")

# 推定レイヤーを (マテリアル, evidence) 別にマージし描画コールを抑える。
# トグルはレイヤー単位のため個別オブジェクト性は不要。extras は群単位で保持。
_groups = collections.defaultdict(list)
for _o in est:
    _groups[(_o.data.materials[0].name, _o["evidence"])].append(_o)
for (_mname, _ev), _objs in _groups.items():
    if len(_objs) < 2:
        continue
    bpy.ops.object.select_all(action="DESELECT")
    for _o in _objs:
        _o.select_set(True)
    bpy.context.view_layer.objects.active = _objs[0]
    bpy.ops.object.join()
    _o = bpy.context.view_layer.objects.active
    _o.name = "L2_EST_" + _mname.replace("EST_", "")
    _o["evidence"] = _ev
    _o["zone"] = "walkable"
    _o["source_id"] = "walkable-segment-spec-v1 (estimated placement)"
print("est objects after merge:", len([o for o in bpy.data.objects if o.name.startswith("L2_")]))

# --- 不明レイヤー: 接触帯マスクを k1xk2 v28 から取り込み ---
with bpy.data.libraries.load(K1XK2, link=False) as (src, dst):
    dst.objects = [n for n in src.objects if n.startswith("MASK_CONN_")]
for o in dst.objects:
    if o is None:
        continue
    bpy.context.scene.collection.objects.link(o)
    o.name = "L3_UNKNOWN_" + o.name
    o["evidence"] = "不明(接続開口の探索域=接触帯。実位置ではない)"
    o["zone"] = "unknown_mask"
    o["source_id"] = "kowloon-k1xk2-v28 MASK_CONN"

# --- 歩行空間へ食い込む統計配置物(籠・室外機・窓等)の面を除去 ---
import bmesh
WALK_VOLS = [(-12.35,-10.05,22.7,40.0,18.8,21.35),   # K1廊下+入口
             (-12.05,-10.35,20.4,23.6,17.4,21.35),   # 段差/接続部
             (-28.05,-10.35,18.89,20.59,17.4,20.0)]  # X/K2廊下
for o in list(bpy.data.objects):
    if o.type != "MESH" or not o.name.startswith("L0_"):
        continue
    bm = bmesh.new(); bm.from_mesh(o.data)
    kill = []
    for f in bm.faces:
        pts = [o.matrix_world @ v.co for v in f.verts]
        if any(x0<p.x<x1 and y0<p.y<y1 and z0<p.z<z1
               for p in pts for x0,x1,y0,y1,z0,z1 in WALK_VOLS):
            kill.append(f)
    if kill:
        print("walk-volume face removal:", o.name, len(kill))
        bmesh.ops.delete(bm, geom=kill, context="FACES")
        bm.to_mesh(o.data)
    bm.free()

# 周辺棟(コンクリート)も廊下カッターで切断し、壁際の食い込みを除く
for o in list(bpy.data.objects):
    if o.type == "MESH" and o.name.startswith("L0_CTX_KWC_Concrete"):
        for cut in ALL_CUTS:
            mod = o.modifiers.new("corr_cut", "BOOLEAN")
            mod.operation = "DIFFERENCE"; mod.solver = "FLOAT"; mod.object = cut
            bpy.context.view_layer.objects.active = o
            bpy.ops.object.modifier_apply(modifier=mod.name)
        _delete_faces_in_tunnels(o)
        print("context concrete cut:", o.name, len(o.data.polygons))
for cut in ALL_CUTS:
    try: bpy.data.objects.remove(cut, do_unlink=True)
    except ReferenceError: pass

# --- 貫通検査: 歩行中心線が外殻・周辺棟に塞がれていないこと ---
bpy.context.view_layer.update()
_dg = bpy.context.evaluated_depsgraph_get()
def _ray(origin, direction):
    hit, loc, _n, _i, obj, _m = bpy.context.scene.ray_cast(
        _dg, Vector(origin), Vector(direction))
    return (obj.name if obj else None), loc
_checks = [
    ("entrance->K1", (-11.2, 46.0, K1_FLOOR+1.6), (0, -1, 0), 22.0),
    ("K1->junction", (-11.2, 30.0, K1_FLOOR+1.6), (0, -1, 0), 19.74),
    ("junction->K2", (-11.2, 19.74, XK2_FLOOR+1.6), (-1, 0, 0), -27.5),
]
for _name, _org, _dir, _limit in _checks:
    _hit_name, _loc = _ray(_org, _dir)
    _dist = (_loc - Vector(_org)).length if _hit_name else 999
    _need = abs((_limit - _org[1]) if _dir[1] else (_limit - _org[0]))
    print(f"raycast {_name}: hit={_hit_name} dist={_dist:.2f} need>={_need:.2f}")
    if _hit_name and _dist < _need - 0.01 and not _hit_name.startswith("L2_"):
        raise RuntimeError(f"corridor blocked at {_name} by {_hit_name}")

# --- テクスチャ縮小 (試作: 最大512px) と統計 ---
img_info = []
for img in bpy.data.images:
    if img.size[0] > 0:
        img_info.append((img.name, img.size[0], img.size[1]))
        if max(img.size) > 512:
            s = 512 / max(img.size)
            img.scale(max(1, int(img.size[0]*s)), max(1, int(img.size[1]*s)))
print("images(before resize):", img_info)

def tri_count(o):
    o.data.calc_loop_triangles()
    return len(o.data.loop_triangles)

stats = {"objects": 0, "triangles": 0, "by_layer": {}}
for o in bpy.data.objects:
    if o.type != "MESH":
        continue
    t = tri_count(o)
    layer = o.name.split("_")[0] + "_" + o.name.split("_")[1] if "_" in o.name else o.name
    d = stats["by_layer"].setdefault(layer, {"objects": 0, "triangles": 0})
    d["objects"] += 1; d["triangles"] += t
    stats["objects"] += 1; stats["triangles"] += t
stats["materials"] = len([m for m in bpy.data.materials if m.users > 0])
stats["images"] = [{"name": n, "w": w, "h": h} for n, w, h in img_info]
stats["params"] = {"K1_floor_candidate_m": K1_FLOOR, "XK2_floor_candidate_m": XK2_FLOOR,
                   "diff_m": round(K1_FLOOR-XK2_FLOOR, 3),
                   "note": "1.375m差は地盤推定差そのもの(モデル仮定由来)。歴史的段差ではない。開口位置は推定。"}
print(json.dumps(stats, ensure_ascii=False, indent=1))

bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "walkable-a-v1.blend"))
glb = os.path.join(OUT, "segment-a.glb")
bpy.ops.export_scene.gltf(filepath=glb, export_format="GLB", export_extras=True,
                          export_apply=True, export_yup=True)
stats["glb_bytes"] = os.path.getsize(glb)
with open(os.path.join(OUT, "stats.json"), "w") as f:
    json.dump(stats, f, ensure_ascii=False, indent=1)
print("GLB bytes:", stats["glb_bytes"])
