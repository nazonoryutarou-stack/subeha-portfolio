"""v55 Blender layer on a COPY of v30: network edges as ribbons.
Orange=documented, green=gangway candidate, cyan=corridor estimate,
yellow=stair-to-roof estimate. Nothing claimed walkable."""
import bpy, json, math
DEV="/home/hatch/workspace/video-studio/cloud-blender/dev"
g=json.load(open(f"{DEV}/network-graph-v55.json"))
xy={n["id"]:(n["xy"][0],n["xy"][1],n["z"]) for n in g["nodes"]}
coll=bpy.data.collections.new("NETWORK_V55"); bpy.context.scene.collection.children.link(coll)
def mat(name,rgba):
    m=bpy.data.materials.new(name); m.use_nodes=True
    b=m.node_tree.nodes["Principled BSDF"]; b.inputs["Base Color"].default_value=rgba
    b.inputs["Alpha"].default_value=rgba[3]; m.diffuse_color=rgba
    if rgba[3]<1: m.surface_render_method='DITHERED'
    return m
M={"doc":mat("V55_documented",(1,0.5,0.05,0.95)),
   "gang":mat("V55_gangway_est",(0.25,0.85,0.35,0.8)),
   "corr":mat("V55_corridor_est",(0.2,0.8,0.95,0.85)),
   "stair":mat("V55_stair_roof_est",(0.95,0.85,0.25,0.55))}
def ribbon(name,p,q,w,material,props):
    dx,dy=q[0]-p[0],q[1]-p[1]; L=math.hypot(dx,dy)
    if L<0.05: dx,dy,L=0.05,0,0.05
    nx,ny=-dy/L*w/2,dx/L*w/2
    verts=[(p[0]+nx,p[1]+ny,p[2]+0.3),(p[0]-nx,p[1]-ny,p[2]+0.3),
           (q[0]-nx,q[1]-ny,q[2]+0.3),(q[0]+nx,q[1]+ny,q[2]+0.3)]
    me=bpy.data.meshes.new(name); me.from_pydata(verts,[],[(0,1,2,3)]); me.update()
    ob=bpy.data.objects.new(name,me); coll.objects.link(ob); ob.data.materials.append(material)
    for k,v in props.items():
        if isinstance(v,(str,int,float)): ob[k]=v
for i,e in enumerate(g["edges"]):
    if e["kind"]=="stair_to_corridor": continue  # vertical, in JSON only
    doc=e["evidence"].startswith("documented")
    m=M["doc"] if doc else M[{"gangway_candidate":"gang","corridor_connector":"corr",
        "documented_dependency":"doc","stair_to_roof":"stair"}[e["kind"]]]
    w=0.9 if doc else 0.45
    ribbon(f"NET_{i}_{e['kind']}",xy[e["a"]],xy[e["b"]],w,m,
           {"kind":e["kind"],"evidence":e["evidence"],"a":e["a"],"b":e["b"],
            "gap_m":e.get("gap_m",-1),"dz_m":e.get("dz_m",0)})
bpy.ops.wm.save_as_mainfile(filepath=f"{DEV}/kowloon-network-v55.blend")
print("V55 objects",len(coll.objects))
