#!/usr/bin/env python3
"""segment-a.glb をバイナリ直接パースして再計測する（報告値の転記ではない）。"""
import json, struct, hashlib, gzip, os, collections, sys

path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "segment-a.glb")
data = open(path, "rb").read()
magic, version, length = struct.unpack("<III", data[:12])
assert magic == 0x46546C67, "not GLB"
clen, ctype = struct.unpack("<II", data[12:20])
gltf = json.loads(data[20:20 + clen])

def acc_count(idx):
    return gltf["accessors"][idx]["count"]

by_layer = collections.defaultdict(lambda: {"objects": 0, "primitives": 0, "triangles": 0})
extras_ok = 0
mesh_nodes = 0
for node in gltf.get("nodes", []):
    if "mesh" not in node:
        continue
    mesh_nodes += 1
    name = node.get("name", "")
    layer = "_".join(name.split("_")[:2]) if "_" in name else name
    d = by_layer[layer]
    d["objects"] += 1
    for prim in gltf["meshes"][node["mesh"]]["primitives"]:
        d["primitives"] += 1
        idx = prim.get("indices")
        n = acc_count(idx) if idx is not None else acc_count(prim["attributes"]["POSITION"])
        mode = prim.get("mode", 4)
        d["triangles"] += n // 3 if mode == 4 else max(0, n - 2)
    ex = node.get("extras") or {}
    if all(k in ex for k in ("evidence", "zone", "source_id")):
        extras_ok += 1

out = {
    "bytes": len(data),
    "gzip_bytes": len(gzip.compress(data, 9)),
    "sha256": hashlib.sha256(data).hexdigest(),
    "generator": gltf.get("asset", {}).get("generator"),
    "mesh_nodes": mesh_nodes,
    "primitives_total": sum(d["primitives"] for d in by_layer.values()),
    "triangles_total": sum(d["triangles"] for d in by_layer.values()),
    "materials_in_glb": len(gltf.get("materials", [])),
    "textures_in_glb": len(gltf.get("textures", [])),
    "images_in_glb": len(gltf.get("images", [])),
    "extras_coverage": f"{extras_ok}/{mesh_nodes} メッシュノードに evidence/zone/source_id の extras あり",
    "by_layer": dict(sorted(by_layer.items())),
}
print(json.dumps(out, ensure_ascii=False, indent=1))
