"""Subdivide large building islands into ~350 total via XY k-means on faces."""
import bpy, collections, random, math
from mathutils import Vector
SRC="/home/hatch/workspace/video-studio/cloud-blender/dev/kowloon-base-v4.blend"
OUT="/home/hatch/workspace/video-studio/cloud-blender/dev/kowloon-base-v5.blend"
bpy.ops.wm.open_mainfile(filepath=SRC)
scene=bpy.data.scenes["AI Bridge Studio"]
random.seed(7)
def mat(name,rgb):
    m=bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes=True
    m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value=(*rgb,1)
    return m
bands={8:mat("F8-9",(0.45,0.65,0.95)),10:mat("F10-11",(0.35,0.8,0.45)),
       12:mat("F12-13",(0.95,0.8,0.3)),14:mat("F14-15",(0.95,0.4,0.3))}
new_objs=[]
removed=0
for o in list(scene.objects):
    if not o.name.startswith("KWC_BLD"): continue
    xs=[v.co.x for v in o.data.vertices]; ys=[v.co.y for v in o.data.vertices]
    area=(max(xs)-min(xs))*(max(ys)-min(ys))
    k=int(round(area/130))
    if k<2 or o["floors_est"]<5: continue
    faces=[list(p.vertices) for p in o.data.polygons]
    cents=[]
    for f in faces:
        cx=sum(o.data.vertices[v].co.x for v in f)/len(f)
        cy=sum(o.data.vertices[v].co.y for v in f)/len(f)
        cents.append((cx,cy))
    # k-means init: farthest point sampling
    centers=[cents[0]]
    while len(centers)<k:
        far=max(cents,key=lambda c:min((c[0]-x)**2+(c[1]-y)**2 for x,y in centers))
        centers.append(far)
    assign=[0]*len(faces)
    for _ in range(30):
        for i,c in enumerate(cents):
            assign[i]=min(range(k),key=lambda j:(c[0]-centers[j][0])**2+(c[1]-centers[j][1])**2)
        for j in range(k):
            pts=[cents[i] for i in range(len(cents)) if assign[i]==j]
            if pts: centers[j]=(sum(p[0] for p in pts)/len(pts),sum(p[1] for p in pts)/len(pts))
    base_floors=o["floors_est"]
    for j in range(k):
        fcs=[faces[i] for i in range(len(faces)) if assign[i]==j]
        if not fcs: continue
        used=sorted({v for f in fcs for v in f})
        remap={old:new for new,old in enumerate(used)}
        jitter=random.choice([-1,0,0,1])
        floors=max(8,min(15,base_floors+jitter))
        zscale=floors/base_floors if base_floors else 1
        pts=[(o.data.vertices[v].co.x,o.data.vertices[v].co.y,o.data.vertices[v].co.z*zscale) for v in used]
        me=bpy.data.meshes.new("m"); me.from_pydata(pts,[],[[remap[v] for v in f] for f in fcs]); me.update()
        ob=bpy.data.objects.new(f"KWC_BLD_S{removed:03d}_{j}_F{floors}",me)
        scene.collection.objects.link(ob)
        me.materials.append(bands[8] if floors<=9 else bands[10] if floors<=11 else bands[12] if floors<=13 else bands[14])
        ob["floors_est"]=floors
        new_objs.append(ob)
    bpy.data.objects.remove(o,do_unlink=True)
    removed+=1
total=sum(1 for o in scene.objects if o.name.startswith("KWC_BLD"))
print("SUBDIVIDED_FROM",removed,"TOTAL_BUILDINGS",total)
scene.render.engine='BLENDER_EEVEE_NEXT' if 'BLENDER_EEVEE_NEXT' in {p.identifier for p in scene.render.bl_rna.properties["engine"].enum_items} else 'BLENDER_EEVEE'
scene.render.resolution_x,scene.render.resolution_y=1400,900
scene.render.resolution_percentage=100
cam=bpy.data.objects.get("Cam")
scene.camera=cam
scene.render.filepath="/home/hatch/workspace/video-studio/cloud-blender/dev/base-v5-floors.png"
bpy.ops.render.render(write_still=True,scene=scene.name)
bpy.ops.wm.save_as_mainfile(filepath=OUT,check_existing=False,compress=True)
print("BASE_V5_DONE")
