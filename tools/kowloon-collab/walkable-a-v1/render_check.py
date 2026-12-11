import bpy, os, math
from mathutils import Vector
OUT = "/home/hatch/workspace/video-studio/cloud-blender/dev/walkable-a-v1"
bpy.ops.wm.open_mainfile(filepath=os.path.join(OUT, "walkable-a-v1.blend"))
for o in bpy.data.objects:
    if o.name.startswith("L3_"):
        o.hide_render = True
scene = bpy.context.scene
scene.render.engine = "BLENDER_WORKBENCH"
scene.display.shading.light = "STUDIO"
scene.display.shading.color_type = "MATERIAL"
scene.display.shading.show_cavity = True
scene.render.resolution_x, scene.render.resolution_y = 960, 600
scene.render.resolution_percentage = 100
# 太陽＋環境
sun_data = bpy.data.lights.new("sun", "SUN"); sun_data.energy = 3.0
sun = bpy.data.objects.new("sun", sun_data); scene.collection.objects.link(sun)
sun.rotation_euler = (math.radians(50), 0, math.radians(30))
world = bpy.data.worlds.new("w"); world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = (0.62, 0.71, 0.77, 1)
world.node_tree.nodes["Background"].inputs[1].default_value = 0.9
scene.world = world
for i, (x, y, z) in enumerate([(-11.2,32,20.9),(-11.2,25,20.9),(-14,19.74,19.5),(-21,19.74,19.5),(-26.5,19.74,19.5)]):
    d = bpy.data.lights.new(f"p{i}", "POINT"); d.energy = 30
    o = bpy.data.objects.new(f"p{i}", d); scene.collection.objects.link(o); o.location = (x, y, z)

cam_data = bpy.data.cameras.new("cam"); cam_data.lens = 22; cam_data.clip_start = 0.05
cam = bpy.data.objects.new("cam", cam_data); scene.collection.objects.link(cam); scene.camera = cam
def shot(name, loc, target, lens=22):
    cam_data.lens = lens
    cam.location = loc
    d = Vector(target) - Vector(loc)
    cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    scene.render.filepath = os.path.join(OUT, name)
    bpy.ops.render.render(write_still=True)
    print("rendered", name)

shot("check-1-road-entrance.png", (-11.2, 46.5, 20.4), (-11.2, 38, 19.8))
shot("check-2-k1-corridor.png", (-11.2, 37.5, 20.4), (-11.2, 24, 19.6))
shot("check-3-steps.png", (-11.2, 26.5, 20.6), (-11.2, 20.8, 17.6))
shot("check-3b-steps-up.png", (-11.2, 19.9, 19.0), (-11.2, 24, 19.4))
shot("check-4-xk2-corridor.png", (-13.5, 19.74, 19.05), (-28, 19.74, 18.6))
shot("check-5-aerial.png", (-19, 62, 62), (-17, 26, 14), lens=28)
