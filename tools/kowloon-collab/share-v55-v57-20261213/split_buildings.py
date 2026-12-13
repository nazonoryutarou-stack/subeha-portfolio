"""Phase: split base-v3 meshes into individual building islands (~350 target),
tag floor counts, color-code by floors, render verification aerial."""
import bpy, collections, math
from mathutils import Vector
SRC="/home/hatch/workspace/video-studio/cloud-blender/dev/kowloon-base-v3.blend"
OUT="/home/hatch/workspace/video-studio/cloud-blender/dev/kowloon-base-v4.blend"
bpy.ops.wm.open_mainfile(filepath=SRC)
scene=bpy.data.scenes["AI Bridge Studio"]
# collect islands
islands=[]
for o in list(scene.objects):
    if o.type!='MESH': continue
    verts=o.data.vertices; polys=o.data.polygons
    parent=list(range(len(verts)))
    def find(a):
        while parent[a]!=a: parent[a]=parent[parent[a]]; a=parent[a]
        return a
    for p in polys:
        vs=list(p.vertices)
        for v in vs[1:]:
            ra,rb=find(vs[0]),find(v)
            if ra!=rb: parent[ra]=rb
    groups=collections.defaultdict(lambda: ([],[]))
    for i,v in enumerate(verts):
        groups[find(i)][0].append(i)
    for p in polys:
        groups[find(p.vertices[0])][1].append(list(p.vertices))
    for idxs,faces in groups.values():
        if len(idxs)<4: continue
        remap={old:new for new,old in enumerate(idxs)}
        pts=[tuple(o.matrix_world@verts[i].co) for i in idxs]
        fcs=[[remap[v] for v in f] for f in faces]
        zs=[p[2] for p in pts]
        islands.append((pts,fcs,max(zs)-min(zs)))
# remove old meshes
for o in list(scene.objects):
    if o.type=='MESH':
        bpy.data.objects.remove(o,do_unlink=True)
# materials by floor band
def mat(name,rgb):
    m=bpy.data.materials.new(name); m.use_nodes=True
    m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value=(*rgb,1)
    return m
bands={0:mat("FLAT",(0.75,0.75,0.75)),8:mat("F8-9",(0.45,0.65,0.95)),10:mat("F10-11",(0.35,0.8,0.45)),
       12:mat("F12-13",(0.95,0.8,0.3)),14:mat("F14-15",(0.95,0.4,0.3))}
bld=0; flat=0
for pts,fcs,h in islands:
    floors=int(round(h/3.1))
    me=bpy.data.meshes.new("m"); me.from_pydata(pts,[],fcs); me.update()
    if h<1.0:
        flat+=1; name=f"KWC_FLAT_{flat:03d}"; m=bands[0]
    else:
        bld+=1; name=f"KWC_BLD_{bld:03d}_F{floors}"; 
        m=bands[8] if floors<=9 else bands[10] if floors<=11 else bands[12] if floors<=13 else bands[14]
    ob=bpy.data.objects.new(name,me); scene.collection.objects.link(ob)
    me.materials.append(m)
    ob["floors_est"]=floors; ob["height_m"]=round(h,1)
print("BUILDINGS",bld,"FLAT",flat)
scene.render.engine='BLENDER_EEVEE_NEXT' if 'BLENDER_EEVEE_NEXT' in {p.identifier for p in scene.render.bl_rna.properties["engine"].enum_items} else 'BLENDER_EEVEE'
scene.render.resolution_x,scene.render.resolution_y=1400,900
scene.render.resolution_percentage=100
cam_data=bpy.data.cameras.new("Cam"); cam_data.lens=40
cam=bpy.data.objects.new("Cam",cam_data); scene.collection.objects.link(cam)
cam.location=(-160,-240,180)
cam.rotation_euler=(Vector((0,0,8))-cam.location).to_track_quat('-Z','Y').to_euler()
scene.camera=cam
scene.render.filepath="/home/hatch/workspace/video-studio/cloud-blender/dev/base-v4-floors.png"
bpy.ops.render.render(write_still=True,scene=scene.name)
bpy.ops.wm.save_as_mainfile(filepath=OUT,check_existing=False,compress=True)
print("BASE_V4_DONE")
