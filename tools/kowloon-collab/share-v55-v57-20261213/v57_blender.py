"""v57 layers on a COPY of v30: QUARANTINE_V57 (234/242/240/246 markers,
hidden from render, nothing deleted) + SECTION_A_V57 decks regenerated with
ear-clipped triangles. Base v30 untouched."""
import bpy, json
DEV = "/home/hatch/workspace/video-studio/cloud-blender/dev"
led = json.load(open(f"{DEV}/ab-quarantine-v57.json"))
d45 = json.load(open(f"{DEV}/building-overlap-v45.json")); FP = d45["footprints"]
slabs = {b["pid"]: b for b in json.load(open(f"{DEV}/slabs-all-v50.json"))["buildings"]}

def mat(name, rgba):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = rgba
    b.inputs["Alpha"].default_value = rgba[3]; m.diffuse_color = rgba
    if rgba[3] < 1: m.surface_render_method = 'DITHERED'
    return m

def prism(coll, name, ring, tris, z0, z1, material, props):
    n = len(ring)
    verts = [(x, y, z0) for x, y in ring] + [(x, y, z1) for x, y in ring]
    faces = []
    for t in tris:
        faces.append(tuple(reversed(t)))                    # bottom
        faces.append(tuple(i + n for i in t))               # top, ear-clipped
    for i in range(n):
        j = (i + 1) % n; faces.append((i, j, n + j, n + i))
    me = bpy.data.meshes.new(name); me.from_pydata(verts, [], faces); me.update()
    ob = bpy.data.objects.new(name, me); coll.objects.link(ob)
    ob.data.materials.append(material)
    for k, v in props.items(): ob[k] = v
    return ob

# QUARANTINE layer: translucent red prisms over quarantined pieces, render-hidden
qcoll = bpy.data.collections.new("QUARANTINE_V57")
bpy.context.scene.collection.children.link(qcoll)
M_Q = mat("V57_quarantine_red", (0.9, 0.1, 0.1, 0.35))
# ear-clip via fan is unsafe for concave; reuse triangles from ledger only for decks,
# quarantine rings are small; triangulate with Blender's own tessellation by n-gon face.
for pid in led["quarantine_pids"]:
    ring = [tuple(p) for p in FP[pid]]; b = slabs[pid]; n = len(ring)
    verts = [(x, y, b["ground_m"]) for x, y in ring] + [(x, y, b["roof_z_m"]) for x, y in ring]
    faces = [tuple(range(n - 1, -1, -1)), tuple(range(n, 2 * n))]
    for i in range(n):
        j = (i + 1) % n; faces.append((i, j, n + j, n + i))
    me = bpy.data.meshes.new(pid); me.from_pydata(verts, [], faces); me.update()
    ob = bpy.data.objects.new(f"QUAR_{pid}", me); qcoll.objects.link(ob)
    ob.data.materials.append(M_Q)
    ob.hide_render = True
    ob["evidence"] = "quarantine A/B test CH-KOWLOON-RESEARCH-02; not deleted, not integrated"
    ob["building_id"] = pid
qcoll.hide_render = True

# Section A regenerated decks (ear-clipped top/bottom)
scoll = bpy.data.collections.new("SECTION_A_V57")
bpy.context.scene.collection.children.link(scoll)
M_DECK = mat("V57_deck_teal", (0.0, 0.75, 0.7, 0.85))
for d in led["regenerated_decks"]:
    prism(scoll, f"SECA57_DECK_{d['d04']}_{d['pid']}", d["ring"], d["triangles"],
          d["deck_z"] - 0.15, d["deck_z"], M_DECK,
          {"evidence": "estimate:geometry, ear-clipped; notch=ring concavity, opening unknown",
           "d04_id": d["d04"], "building_id": d["pid"]})

bpy.ops.wm.save_as_mainfile(filepath=f"{DEV}/kowloon-quarantine-sectionA-v57.blend")
print("V57 quarantine", len(qcoll.objects), "decks", len(scoll.objects))
