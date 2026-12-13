"""v60 Vertical Slice on a COPY of v30 (base untouched).
Collections VS60_DOCUMENTED / VS60_INFERRED / VS60_TEMPORARY (switchable)
+ QUARANTINE_V60 (234/242/240/246, hidden, restorable, nothing deleted)
+ VS60_DECK_REFERENCE (notch unfilled).
Run: blender -b kowloon-base-v30.blend --python v60_blender.py [-- render]
Materials are visualisation trials only [temporary], not historical
surface determination. Concrete = procedural noise colour/bump."""
import bpy, json, math, sys
from mathutils import Vector
DEV = "/home/hatch/workspace/video-studio/cloud-blender/dev"
led = json.load(open(f"{DEV}/vertical-slice-v60.json"))

def mat(name, rgba, rough=0.85, metallic=0.0, emission=None):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = rgba
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metallic
    b.inputs["Alpha"].default_value = rgba[3]; m.diffuse_color = rgba
    if emission:
        b.inputs["Emission Color"].default_value = emission
        b.inputs["Emission Strength"].default_value = 3.0
    if rgba[3] < 1: m.surface_render_method = 'DITHERED'
    return m

def concrete(name, base, dark):
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; b = nt.nodes["Principled BSDF"]
    tex = nt.nodes.new("ShaderNodeTexCoord")
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 6.0
    noise.inputs["Detail"].default_value = 5.0
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = dark
    ramp.color_ramp.elements[1].color = base
    bump = nt.nodes.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.35
    nt.links.new(tex.outputs["Object"], noise.inputs["Vector"])
    nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], b.inputs["Base Color"])
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], b.inputs["Normal"])
    b.inputs["Roughness"].default_value = 0.95
    m.diffuse_color = base
    return m

MATS = {
    "documented": mat("V60_documented_green", (0.1, 0.85, 0.3, 0.55)),
    "inferred": mat("V60_inferred_teal", (0.0, 0.65, 0.7, 0.95)),
    "temporary": mat("V60_temporary_orange", (1.0, 0.5, 0.05, 0.95)),
    "wall": concrete("V60_concrete_wall", (0.72, 0.68, 0.60, 1), (0.38, 0.36, 0.32, 1)),
    "wall_finish": mat("V60_tile_band", (0.55, 0.72, 0.68, 1), rough=0.35),
    "floor": concrete("V60_concrete_floor", (0.5, 0.5, 0.52, 1), (0.28, 0.28, 0.3, 1)),
    "ceiling": mat("V60_ceiling", (0.88, 0.86, 0.8, 1)),
    "door_closed": mat("V60_door_brown", (0.4, 0.25, 0.12, 1), rough=0.7),
    "door_open": mat("V60_door_open", (0.5, 0.32, 0.16, 1), rough=0.7),
    "handrail": mat("V60_rail_red", (0.85, 0.15, 0.1, 1), rough=0.5, metallic=0.4),
    "handrail_post": mat("V60_rail_red2", (0.85, 0.15, 0.1, 1), rough=0.5, metallic=0.4),
    "stair_step": concrete("V60_step_concrete", (0.62, 0.6, 0.56, 1), (0.4, 0.38, 0.35, 1)),
    "landing": concrete("V60_landing_concrete", (0.58, 0.56, 0.52, 1), (0.36, 0.34, 0.32, 1)),
    "pipe": mat("V60_pipe_metal", (0.45, 0.48, 0.5, 1), rough=0.45, metallic=0.8),
    "cable": mat("V60_cable_black", (0.05, 0.05, 0.05, 1), rough=0.6),
    "equipment": mat("V60_equipment", (0.75, 0.72, 0.66, 1), rough=0.5, metallic=0.2),
    "furniture": mat("V60_furniture_wood", (0.55, 0.4, 0.25, 1), rough=0.75),
    "light_fixture": mat("V60_light", (1, 1, 0.95, 1), emission=(1, 0.98, 0.9, 1)),
    "window_glass": mat("V60_glass", (0.7, 0.85, 0.9, 0.35), rough=0.1),
    "opening_frame": mat("V60_frame", (0.35, 0.3, 0.25, 1)),
    "sign": mat("V60_sign", (0.8, 0.2, 0.15, 1)),
}
def pick(e):
    if e["label"] == "documented": return MATS["documented"]
    return MATS.get(e["kind"], MATS[e["label"]])

colls = {}
for label in ("documented", "inferred", "temporary"):
    c = bpy.data.collections.new(f"VS60_{label.upper()}")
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
        add_mesh(colls[e["label"]], f"VS60_{e['name']}", verts, faces, pick(e), props)
    else:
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
        add_mesh(colls[e["label"]], f"VS60_{e['name']}", verts, faces, pick(e), props)

dcoll = bpy.data.collections.new("VS60_DECK_REFERENCE")
bpy.context.scene.collection.children.link(dcoll)
for d in led["decks_reference"]:
    ring, tris, z = d["ring"], d["triangles"], d["deck_z"]; n = len(ring)
    verts = [(x, y, z-0.15) for x, y in ring] + [(x, y, z) for x, y in ring]
    faces = []
    for t in tris:
        faces.append(tuple(reversed(t))); faces.append(tuple(i+n for i in t))
    for i in range(n):
        j = (i+1) % n; faces.append((i, j, n+j, n+i))
    ob = add_mesh(dcoll, f"VS60_DECKREF_{d['d04']}_{d['pid']}", verts, faces,
                  MATS["inferred"],
                  {"evidence": "inferred", "note": d["note"], "d04_id": d["d04"]})
    ob.hide_render = True
dcoll.hide_render = True

FP = json.load(open(f"{DEV}/building-overlap-v45.json"))["footprints"]
slabs = {b["pid"]: b for b in json.load(open(f"{DEV}/slabs-all-v50.json"))["buildings"]}
qcoll = bpy.data.collections.new("QUARANTINE_V60")
bpy.context.scene.collection.children.link(qcoll)
M_Q = mat("V60_quarantine_red", (0.9, 0.1, 0.1, 0.35))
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

bpy.ops.wm.save_as_mainfile(filepath=f"{DEV}/kowloon-vertical-slice-v60.blend")
print("V60 objects", {k: len(c.objects) for k, c in colls.items()},
      "deckref", len(dcoll.objects), "quarantine", len(qcoll.objects))

if "render" in sys.argv:
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = 24
    scene.cycles.device = 'CPU'
    scene.render.resolution_x, scene.render.resolution_y = 960, 640
    sun_data = bpy.data.lights.new("V60_sun", 'SUN'); sun_data.energy = 3.0
    sun = bpy.data.objects.new("V60_sun", sun_data)
    scene.collection.objects.link(sun)
    sun.rotation_euler = (math.radians(50), 0, math.radians(-35))
    for i, loc in enumerate([(-11.2, 38, 20.9), (-11.2, 34, 20.9), (-11.2, 29, 20.9),
                             (-8.25, 34, 20.9), (-16, 19.74, 19.5),
                             (-25.13, 20.05, 30), (-25.13, 20.05, 44),
                             (-23.5, 18.6, 51.3)]):
        ld = bpy.data.lights.new(f"V60_light_{i}", 'POINT'); ld.energy = 60
        lo = bpy.data.objects.new(f"V60_light_{i}", ld)
        scene.collection.objects.link(lo); lo.location = loc
    cam_data = bpy.data.cameras.new("V60_cam"); cam_data.lens = 24
    cam = bpy.data.objects.new("V60_cam", cam_data)
    scene.collection.objects.link(cam); scene.camera = cam
    def look(loc, target):
        cam.location = loc
        d = Vector(target) - Vector(loc)
        cam.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
    views = [("aerial", (-55, 75, 75), (-18, 24, 24)),
             ("entrance", (-11.2, 47.5, 20.6), (-11.2, 36, 19.4)),
             ("corridor", (-11.2, 38.6, 20.35), (-11.2, 27, 19.2)),
             ("room", (-10.05, 35.7, 20.5), (-6.6, 33.2, 19.2)),
             ("junction", (-11.2, 26.5, 20.6), (-14, 19.5, 17.9)),
             ("stair", (-21.5, 14.5, 26), (-25.13, 20.05, 26)),
             ("roof", (-20.5, 15.5, 53.5), (-24.8, 19.5, 49.6))]
    for name, loc, tgt in views:
        look(loc, tgt)
        scene.render.filepath = f"{DEV}/vertical-slice-v60-render-{name}.png"
        bpy.ops.render.render(write_still=True)
        print("rendered", name)
