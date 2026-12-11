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

cutters = {
    "K1": [make_box("CUT_K1", CX0, CX1, 22.0, 41.0, K1_FLOOR, K1_FLOOR+CORR_H),
           make_box("CUT_JUNC_K1", CX0, CX1, EY0, 22.8, XK2_FLOOR, K1_FLOOR+CORR_H)],
    "X":  [make_box("CUT_JUNC_X", CX0, CX1, EY0, 23.5, XK2_FLOOR, K1_FLOOR+CORR_H),
           make_box("CUT_X", TERM_X-0.5, CX1, EY0, EY1, XK2_FLOOR, XK2_FLOOR+CORR_H)],
    "K2": [],
}
# K1は2ピースとも同じカッターを当てる
cutters["K1a"] = cutters["K1"]; cutters["K1b"] = cutters["K1"]

ALL_CUTS = []
for _cuts in cutters.values():
    for _c in _cuts:
        if _c not in ALL_CUTS: ALL_CUTS.append(_c)
for o in shells:
    label = SHELL_LABEL[o.name]
    for cut in ALL_CUTS:
        mod = o.modifiers.new("corr_cut", "BOOLEAN")
        mod.operation = "DIFFERENCE"
        mod.solver = "FLOAT"  # EXACTは外殻で部分失敗し廊下を塞いだ(レイキャストで確認)
        mod.object = cut
        bpy.context.view_layer.objects.active = o
        bpy.ops.object.modifier_apply(modifier=mod.name)
    o.name = f"L1_SHELL_{label}"
    o["evidence"] = "棟輪郭・記録階数=確定寄り(輪郭一致/記載)。廊下開口の位置・幅=推定(接触帯内の配置)"
    o["zone"] = "walkable_shell_copy"
    o["source_id"] = "kowloon-base-v28 shell copy; opening position estimated"
# カッターは後段(周辺棟切断)でも使うため、ここでは削除しない

# --- 推定レイヤー素材 ---
def mat(name, rgb, rough=0.9, alpha=1.0):
    m = bpy.data.materials.new(name)
    m.diffuse_color = (*rgb, alpha)
    m.use_nodes = True
    bsdf = m.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*rgb, 1)
    bsdf.inputs["Roughness"].default_value = rough
    if alpha < 1:
        bsdf.inputs["Alpha"].default_value = alpha
        m.surface_render_method = "BLENDED"
    return m

M_FLOOR = mat("EST_floor", (0.42, 0.40, 0.37))
M_WALL  = mat("EST_wall_plaster", (0.62, 0.58, 0.50))
M_CEIL  = mat("EST_ceiling", (0.55, 0.54, 0.50))
M_DOOR  = mat("EST_door_closed", (0.16, 0.20, 0.22), 0.7)
M_ROAD  = mat("EST_road_asphalt", (0.13, 0.13, 0.14))
M_LINE  = mat("EST_road_line", (0.85, 0.82, 0.70))
M_STEP  = mat("EST_step", (0.50, 0.46, 0.40))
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

EV_CORR = "推定(廊下の存在=確定[記載1993調査]、中心線・幅・内装=推定配置)"
# K1廊下 (南北)
est_box("K1_floor", CX0, CX1, 22.8, 39.9, K1_FLOOR-0.15, K1_FLOOR, M_FLOOR, EV_CORR)
est_box("K1_ceil", CX0, CX1, 22.8, 39.9, K1_FLOOR+CORR_H, K1_FLOOR+CORR_H+0.15, M_CEIL, EV_CORR)
est_box("K1_wall_W", CX0-0.1, CX0, 22.8, 39.9, K1_FLOOR, K1_FLOOR+CORR_H, M_WALL, EV_CORR)
est_box("K1_wall_E", CX1, CX1+0.1, 22.8, 39.9, K1_FLOOR, K1_FLOOR+CORR_H, M_WALL, EV_CORR)
# 段差表現 (K1->X): 5段。1.375mはモデル仮定由来、歴史的段差ではない
EV_STEP = "推定表現(候補床差1.375mは地盤推定差そのもの。段差/斜路/階の数え方の差か不明。歴史的段差と称さない)"
for i in range(5):
    y1 = 22.8 - i*0.32; y0 = y1 - 0.32
    top = K1_FLOOR - (i+1)*(K1_FLOOR-XK2_FLOOR)/5
    est_box(f"step_{i+1}", CX0, CX1, y0, y1, XK2_FLOOR-0.15, top, M_STEP, EV_STEP)
    est_box(f"step_edge_{i+1}", CX0, CX1, y0, y0+0.05, top, top+0.012, M_WARN, EV_STEP)
est_box("junc_floor", CX0, CX1, EY0, 21.2, XK2_FLOOR-0.15, XK2_FLOOR, M_FLOOR, EV_CORR)
est_box("junc_wall_W", CX0-0.1, CX0, EY1, 22.8, XK2_FLOOR, K1_FLOOR+CORR_H, M_WALL, EV_CORR)
est_box("junc_wall_E", CX1, CX1+0.1, EY1, 22.8, XK2_FLOOR, K1_FLOOR+CORR_H, M_WALL, EV_CORR)
est_box("junc_ceil", CX0, CX1, EY0, 22.8, K1_FLOOR+CORR_H, K1_FLOOR+CORR_H+0.15, M_CEIL, EV_CORR)
# X/K2廊下 (東西)
est_box("XK2_floor", TERM_X, CX1, EY0, EY1, XK2_FLOOR-0.15, XK2_FLOOR, M_FLOOR, EV_CORR)
est_box("XK2_ceil", TERM_X, CX1, EY0, EY1, XK2_FLOOR+CORR_H, XK2_FLOOR+CORR_H+0.15, M_CEIL, EV_CORR)
est_box("XK2_wall_N", TERM_X, CX0, EY1, EY1+0.1, XK2_FLOOR, XK2_FLOOR+CORR_H, M_WALL, EV_CORR)
est_box("XK2_wall_S", TERM_X, CX1, EY0-0.1, EY0, XK2_FLOOR, XK2_FLOOR+CORR_H, M_WALL, EV_CORR)
est_box("terminus_wall", TERM_X-0.1, TERM_X, EY0, EY1, XK2_FLOOR, XK2_FLOOR+CORR_H, M_WALL,
        "推定(終点は試作の打ち切り。K2以遠・貫通路は未再現)")
est_box("terminus_sign", TERM_X+0.01, TERM_X+0.06, 19.2, 20.3, XK2_FLOOR+1.3, XK2_FLOOR+2.0, M_SIGN,
        "推定(解説札の位置。文言はビューア側)")
# 閉じた扉 (住戸内部=未再現)
EV_DOOR = "推定配置(扉位置不明。内部は未再現区域)"
for i, y in enumerate((26.0, 30.0, 34.0)):
    est_box(f"door_K1W_{i}", CX0-0.06, CX0+0.01, y, y+0.9, K1_FLOOR, K1_FLOOR+2.0, M_DOOR, EV_DOOR)
    est_box(f"door_K1E_{i}", CX1-0.01, CX1+0.06, y+1.5, y+2.4, K1_FLOOR, K1_FLOOR+2.0, M_DOOR, EV_DOOR)
for i, x in enumerate((-15.0, -20.0, -24.0)):
    est_box(f"door_XK2S_{i}", x, x+0.9, EY0-0.06, EY0+0.01, XK2_FLOOR, XK2_FLOOR+2.0, M_DOOR, EV_DOOR)
# 入口フレーム+看板 (北面、位置推定)
EV_ENT = "推定(入口位置不明。北面に推定配置、Girard北面写真の採録未了)"
est_box("entrance_frame_L", CX0-0.15, CX0, 39.6, 39.95, K1_FLOOR, K1_FLOOR+2.3, M_WALL, EV_ENT)
est_box("entrance_frame_R", CX1, CX1+0.15, 39.6, 39.95, K1_FLOOR, K1_FLOOR+2.3, M_WALL, EV_ENT)
est_box("entrance_lintel", CX0-0.15, CX1+0.15, 39.6, 39.95, K1_FLOOR+2.3, K1_FLOOR+2.6, M_WALL, EV_ENT)
est_box("entrance_sign", CX0-0.3, CX1+0.3, 39.9, 40.0, K1_FLOOR+2.65, K1_FLOOR+3.35, M_SIGN, EV_ENT)
# 東頭村道デッキ (道路同レベル=確定[記載]、形状=推定)
EV_ROAD = "推定(東頭村道と廊下が同標高=確定[記載]。道路形状・幅は新規作成の推定)"
est_box("road_deck", -22, 0, 39.7, 48.0, K1_FLOOR-0.3, K1_FLOOR, M_ROAD, EV_ROAD)
est_box("road_parapet_N", -22, 0, 47.7, 48.0, K1_FLOOR, K1_FLOOR+1.0, M_WALL, EV_ROAD)
est_box("road_curb_W", -22, -21.7, 39.7, 48.0, K1_FLOOR, K1_FLOOR+0.9, M_WALL, EV_ROAD)
est_box("road_curb_E", -0.3, 0, 39.7, 48.0, K1_FLOOR, K1_FLOOR+0.9, M_WALL, EV_ROAD)
for i in range(6):
    est_box(f"road_line_{i}", -18+i*3.2, -16.6+i*3.2, 43.6, 43.8, K1_FLOOR, K1_FLOOR+0.012, M_LINE, EV_ROAD)
est_box("ground", -46, 6, -2, 56, 7.7, 7.9, M_GROUND, "推定(地盤面。道路・対向側街並みは未再現)")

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
             (-12.05,-10.35,20.4,22.9,17.4,21.35),   # 段差/接続部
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
        print("context concrete cut:", o.name, len(o.data.polygons))
for cut in ALL_CUTS:
    try: bpy.data.objects.remove(cut, do_unlink=True)
    except ReferenceError: pass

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
