"""v59 Vertical Slice Phase 1 on a COPY of v30 (base untouched).
Collections: VS59_DOCUMENTED / VS59_INFERRED / VS59_TEMPORARY (switchable,
hide_render toggle) + QUARANTINE_V59 (234/242/240/246 markers, hidden,
restorable, nothing deleted) + VS59_DECK_REFERENCE (notch unfilled).
Run: blender -b kowloon-base-v30.blend --python v59_blender.py
Optional render: append -- render  (Cycles CPU, 2 views)."""
import bpy, json, math, sys
from mathutils import Vector
DEV = "/home/hatch/workspace/video-studio/cloud-blender/dev"
led = json.load(open(f"{DEV}/vertical-slice-v59.json"))

def mat(name, rgba):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = rgba
    b.inputs["Alpha"].default_value = rgba[3]; m.diffuse_color = rgba
    if rgba[3] < 1: m.surface_render_method = 'DITHERED'
    return m
MATS = {
    "documented": mat("V59_documented_green", (0.1, 0.85, 0.3, 0.55)),
    "inferred": mat("V59_inferred_teal", (0.0, 0.65, 0.7, 0.95)),
    "temporary": mat("V59_temporary_orange", (1.0, 0.5, 0.05, 0.95)),
    "wall_inferred": mat("V59_wall_pale", (0.82, 0.78, 0.7, 1.0)),
    "wall_temporary": mat("V59_wall_temp", (0.9, 0.7, 0.45, 1.0)),
    "floor": mat("V59_floor_grey", (0.45, 0.45, 0.48, 1.0)),
    "ceiling": mat("V59_ceiling_white", (0.92, 0.92, 0.9, 1.0)),
    "door_closed": mat("V59_door_brown", (0.4, 0.25, 0.12, 1.0)),
    "handrail": mat("V59_rail_red", (0.85, 0.15, 0.1, 1.0)),
    "handrail_post": mat("V59_rail_red2", (0.85, 0.15, 0.1, 1.0)),
    "stair_step": mat("V59_step_concrete", (0.6, 0.58, 0.55, 1.0)),
    "landing": mat("V59_landing_concrete", (0.55, 0.53, 0.5, 1.0)),
}
def pick(e):
    if e["label"] == "documented": return MATS["documented"]
    if e["kind"] == "wall": return MATS["wall_temporary" if e["label"] == "temporary" else "wall_inferred"]
    return MATS.get(e["kind"], MATS[e["label"]])

colls = {}
for label in ("documented", "inferred", "temporary"):
    c = bpy.data.collections.new(f"VS59_{label.upper()}")
    bpy.context.scene.collection.children.link(c); colls[label] = c
    c["evidence_label"] = label
    c["switchable"] = "toggle hide_render / hide_viewport"

def add_mesh(coll, name, verts, faces, material, props):
    me = bpy.data.meshes.new(name); me.from_pydata(verts, [], faces); me.update()
    ob = bpy.data.objects.new(name, me); coll.objects.link(ob)
    ob.data.materials.append(material)
    for k, v in props.items(): ob[k] = v
    return ob

for e in led["elements"]:
    props = {"evidence": e["label"], "kind": e["kind"], "note": e["note"],
             "geometry": "inferred" if e["label"] == "documented" else e["label"],
             "switchable": True}
    if e["shape"] == "box":
        x0, x1, y0, y1, z0, z1 = e["box"]
        verts = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
                 (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
        faces = [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4),
                 (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
        add_mesh(colls[e["label"]], f"VS59_{e['name']}", verts, faces, pick(e), props)
    else:  # beam between p0 and p1, square section
        p0, p1 = Vector(e["p0"]), Vector(e["p1"]); t = e["thick"]/2
        d = (p1-p0).normalized()
        u = d.cross(Vector((0, 0, 1)))
        if u.length < 1e-6: u = d.cross(Vector((0, 1, 0)))
        u.normalize(); v = d.cross(u).normalized()
        verts = []
        for p in (p0, p1):
            for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                q = p + u*(a*t) + v*(b*t); verts.append(tuple(q))
        faces = [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4),
                 (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
        add_mesh(colls[e["label"]], f"VS59_{e['name']}", verts, faces, pick(e), props)

# reference decks, ear-clipped, notch unfilled
dcoll = bpy.data.collections.new("VS59_DECK_REFERENCE")
bpy.context.scene.collection.children.link(dcoll)
for d in led["decks_reference"]:
    ring, tris, z = d["ring"], d["triangles"], d["deck_z"]; n = len(ring)
    verts = [(x, y, z-0.15) for x, y in ring] + [(x, y, z) for x, y in ring]
    faces = []
    for t in tris:
        faces.append(tuple(reversed(t))); faces.append(tuple(i+n for i in t))
    for i in range(n):
        j = (i+1) % n; faces.append((i, j, n+j, n+i))
    ob = add_mesh(dcoll, f"VS59_DECKREF_{d['d04']}_{d['pid']}", verts, faces,
                  MATS["inferred"],
                  {"evidence": "inferred", "note": d["note"], "d04_id": d["d04"]})
    ob.hide_render = True
dcoll.hide_render = True

# quarantine markers 234/242/240/246, restorable, nothing deleted
FP = json.load(open(f"{DEV}/building-overlap-v45.json"))["footprints"]
slabs = {b["pid"]: b for b in json.load(open(f"{DEV}/slabs-all-v50.json"))["buildings"]}
qcoll = bpy.data.collections.new("QUARANTINE_V59")
bpy.context.scene.collection.children.link(qcoll)
M_Q = mat("V59_quarantine_red", (0.9, 0.1, 0.1, 0.35))
for pid in ("KWC_BLD_234_F12", "KWC_BLD_242_F12", "KWC_BLD_240_F12", "KWC_BLD_246_F12"):
    if pid not in FP:
        cands = [p for p in FP if f"_{pid.split('_')[2]}_" in p]
        pid = cands[0] if cands else pid
    ring = [tuple(p) for p in FP[pid]]; b = slabs[pid]; n = len(ring)
    verts = [(x, y, b["ground_m"]) for x, y in ring] + [(x, y, b["roof_z_m"]) for x, y in ring]
    faces = [tuple(range(n-1, -1, -1)), tuple(range(n, 2*n))]
    for i in range(n):
        j = (i+1) % n; faces.append((i, j, n+j, n+i))
    ob = add_mesh(qcoll, f"QUAR_{pid}", verts, faces, M_Q,
                  {"evidence": "quarantine A/B; not deleted, not integrated",
                   "building_id": pid})
    ob.hide_render = True
qcoll.hide_render = True

bpy.ops.wm.save_as_mainfile(filepath=f"{DEV}/kowloon-vertical-slice-v59.blend")
print("V59 objects", {k: len(c.objects) for k, c in colls.items()},
      "deckref", len(dcoll.objects), "quarantine", len(qcoll.objects))

if "render" in sys.argv:
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = 24
    scene.cycles.device = 'CPU'
    scene.render.resolution_x, scene.render.resolution_y = 960, 640
    # sun + corridor point lights (temporary visualisation only)
    sun_data = bpy.data.lights.new("V59_sun", 'SUN'); sun_data.energy = 3.0
    sun = bpy.data.objects.new("V59_sun", sun_data)
    scene.collection.objects.link(sun); sun.rotation_euler = (math.radians(50), 0, math.radians(-35))
    for i, loc in enumerate([(-11.2, 36, 20.9), (-11.2, 27, 20.9), (-16, 19.74, 19.5),
                             (-25.13, 20.05, 30), (-25.13, 20.05, 44)]):
        ld = bpy.data.lights.new(f"V59_light_{i}", 'POINT'); ld.energy = 60
        lo = bpy.data.objects.new(f"V59_light_{i}", ld)
        scene.collection.objects.link(lo); lo.location = loc
    cam_data = bpy.data.cameras.new("V59_cam"); cam_data.lens = 28
    cam = bpy.data.objects.new("V59_cam", cam_data)
    scene.collection.objects.link(cam); scene.camera = cam
    def look(cam, loc, target):
        cam.location = loc
        d = Vector(target) - Vector(loc)
        cam.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
    views = [("aerial", (-55, 75, 75), (-18, 24, 24)),
             ("corridor", (-11.2, 38.5, 20.4), (-11.2, 22, 18.6)),
             ("stair", (-21.5, 14.5, 26), (-25.13, 20.05, 26))]
    for name, loc, tgt in views:
        look(cam, loc, tgt)
        scene.render.filepath = f"{DEV}/vertical-slice-v59-render-{name}.png"
        bpy.ops.render.render(write_still=True)
        print("rendered", name)
