"""v56 Section A prototype layer on a COPY of v30. Existence documented,
geometry estimate. Teal=deck, red=steps, orange=bridge, yellow=K2 shaft candidate."""
import bpy, json
DEV = "/home/hatch/workspace/video-studio/cloud-blender/dev"
led = json.load(open(f"{DEV}/sectionA-v56.json"))
coll = bpy.data.collections.new("SECTION_A_V56")
bpy.context.scene.collection.children.link(coll)

def mat(name, rgba):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = rgba
    b.inputs["Alpha"].default_value = rgba[3]; m.diffuse_color = rgba
    if rgba[3] < 1: m.surface_render_method = 'DITHERED'
    return m
M_DECK = mat("V56_deck_teal", (0.0, 0.75, 0.7, 0.85))
M_STEP = mat("V56_step_red", (0.9, 0.15, 0.1, 0.95))
M_BRIDGE = mat("V56_bridge_orange", (1.0, 0.45, 0.05, 0.95))
M_SHAFT = mat("V56_shaft_yellow", (0.95, 0.85, 0.25, 0.4))

def prism(name, poly, z0, z1, material, props):
    n = len(poly)
    verts = [(x, y, z0) for x, y in poly] + [(x, y, z1) for x, y in poly]
    faces = [tuple(range(n-1, -1, -1)), tuple(range(n, 2*n))]
    for i in range(n):
        j = (i+1) % n; faces.append((i, j, n+j, n+i))
    me = bpy.data.meshes.new(name); me.from_pydata(verts, [], faces); me.update()
    ob = bpy.data.objects.new(name, me); coll.objects.link(ob)
    ob.data.materials.append(material)
    for k, v in props.items(): ob[k] = v
    return ob

for d in led["decks"]:
    prism(f"SECA_DECK_{d['d04']}_{d['pid']}", d["poly"], d["deck_z"]-0.15, d["deck_z"],
          M_DECK, {"evidence": "estimate:geometry", "d04_id": d["d04"], "building_id": d["pid"]})
for s in led["steps"]:
    prism(f"SECA_STEP_{s['i']}", s["corners"], s["top_z"]-0.17, s["top_z"], M_STEP,
          {"evidence": "estimate:step placement in X", "top_z": s["top_z"]})
for b in led["bridges"]:
    # sloped prism approximated by two z levels
    poly = b["quad"]; n = 4
    zbot = [b["za"]-0.15, b["za"]-0.15, b["zb"]-0.15, b["zb"]-0.15]
    ztop = [b["za"], b["za"], b["zb"], b["zb"]]
    verts = [(poly[i][0], poly[i][1], zbot[i]) for i in range(n)] + \
            [(poly[i][0], poly[i][1], ztop[i]) for i in range(n)]
    faces = [(3,2,1,0), (4,5,6,7), (0,1,5,4), (1,2,6,5), (2,3,7,6), (3,0,4,7)]
    me = bpy.data.meshes.new(b["name"]); me.from_pydata(verts, [], faces); me.update()
    ob = bpy.data.objects.new(f"SECA_BRIDGE_{b['name']}", me); coll.objects.link(ob)
    ob.data.materials.append(M_BRIDGE)
    ob["evidence"] = "confirmed:existence / estimate:geometry"
sh = led["k2_shaft"]; cx, cy = sh["center"]; w, d = sh["size_m"]
rect = [(cx-w/2, cy-d/2), (cx+w/2, cy-d/2), (cx+w/2, cy+d/2), (cx-w/2, cy+d/2)]
prism("SECA_K2_SHAFT_CANDIDATE", rect, sh["z_from"], sh["z_to"], M_SHAFT,
      {"evidence": sh["evidence"]})
bpy.ops.wm.save_as_mainfile(filepath=f"{DEV}/kowloon-sectionA-v56.blend")
print("V56 objects", len(coll.objects))
