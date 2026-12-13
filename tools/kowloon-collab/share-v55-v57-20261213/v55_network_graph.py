"""v55: roof/stair/corridor candidate network graph (Chappy 71/72 reply).
Documented edges and estimate edges kept separate. No edge is claimed
walkable: gangway width/parapet/obstacles are unknown, thresholds are
working assumptions. Base v30 untouched; graph JSON + check plot only,
Blender layer built by v55_network_blender.py on a copy."""
import json, math, hashlib, heapq
from collections import defaultdict, Counter
DEV="/home/hatch/workspace/video-studio/cloud-blender/dev"
sha=hashlib.sha256(open(f"{DEV}/kowloon-base-v30.blend","rb").read()).hexdigest()
roof=json.load(open(f"{DEV}/roof-layer-v54.json"))
stairs=json.load(open(f"{DEV}/stairs-all-v53.json"))
circ=json.load(open(f"{DEV}/north19-circ-v49.json"))
slabs={b["pid"]:b for b in json.load(open(f"{DEV}/slabs-all-v50.json"))["buildings"]}
shaft={s["pid"]:s for s in stairs["shafts"]}
cent={s["pid"]:s["centroid"] for s in stairs["shafts"]}
# centroids for no-stair / fragments from footprint bbox centre (slabs ranges)
for pid,b in slabs.items():
    cent.setdefault(pid,[(b["x_range"][0]+b["x_range"][1])/2,(b["y_range"][0]+b["y_range"][1])/2])

nodes=[]; edges=[]
def node(nid,kind,evidence,**kw): nodes.append({"id":nid,"kind":kind,"evidence":evidence,**kw})
def edge(a,b,kind,evidence,**kw): edges.append({"a":a,"b":b,"kind":kind,"evidence":evidence,**kw})

for pid,r in sorted(roof["buildings"].items()):
    node(f"roof:{pid}","roof","estimate:roof layer v54",pid=pid,xy=cent[pid],z=r["roof_z_m"],
         obstacles_proxy={"tank":r["tank"],"hut":r["hut"],"antenna":r["antenna"],"laundry":r["laundry"]})
for s in stairs["shafts"]:
    node(f"stair:{s['pid']}","stair_top",s["class_"],pid=s["pid"],d04=s.get("d04"),
         xy=s["centroid"],z=s["z"][1],floors=s["floors"])
deck={}
for d in circ["decks"]:
    deck.setdefault(d["d04"],[]).append(d)
for d04,ds in sorted(deck.items()):
    xy=[sum(cent[d["pid"]][i] for d in ds)/len(ds) for i in range(2)]
    node(f"corridor:{d04}","corridor_deck","estimate:geometry / documented:network existence (14/19)",
         d04=d04,pids=[d["pid"] for d in ds],xy=xy,z=round(sum(d["deck_z"] for d in ds)/len(ds),2))

# stair -> roof (only where shaft top reaches roof level; else recorded failure)
failures=[]
for s in stairs["shafts"]:
    pid=s["pid"]
    if pid not in roof["buildings"]: continue
    dz=round(roof["buildings"][pid]["roof_z_m"]-s["z"][1],2)
    ev="documented:topology" if s["class_"]=="documented" else "estimate:candidate shaft"
    if abs(dz)<=0.05:
        edge(f"stair:{pid}",f"roof:{pid}","stair_to_roof",ev,dz_m=dz,
             note="roof opening unknown; not claimed walkable")
    else:
        failures.append({"type":"stair_does_not_reach_roof","pid":pid,"d04":s.get("d04"),
                         "class":s["class_"],"shortfall_m":dz,"floors":s["floors"]})
for ns in stairs["no_stair"]:
    failures.append({"type":"documented_no_own_stair","pid":ns["pid"],"d04":ns["d04"],
                     "depends_on":ns["depends_on"]})
    edge(f"corridor:{ns['d04']}",f"corridor:{ns['depends_on']}","documented_dependency",
         "documented:K7B borrows K7C stair",note="geometric route unknown, no connector measured")
for u in stairs["unknown"]:
    failures.append({"type":"unknown_internal_floors","pid":u["pid"],"reason":u["reason"]})

# stair -> corridor deck (north19): deck level inside shaft z-range
for d04,ds in deck.items():
    for d in ds:
        s=shaft.get(d["pid"])
        if s and s["z"][0]-0.05<=d["deck_z"]<=s["z"][1]+0.05:
            ev="documented:topology" if s["class_"]=="documented" else "estimate:candidate shaft"
            edge(f"stair:{d['pid']}",f"corridor:{d04}","stair_to_corridor",ev,deck_z=d["deck_z"])
        elif s:
            failures.append({"type":"deck_outside_shaft_range","pid":d["pid"],"d04":d04,
                             "deck_z":d["deck_z"],"shaft_z":s["z"]})

# corridor connectors (dedup pairs, keep smallest gap; record duplicates)
seen={}
for c in circ["connectors"]:
    k=tuple(sorted([c["a"],c["b"]]))
    if k in seen:
        failures.append({"type":"duplicate_corridor_connector","pair":list(k),
                         "kept_gap_m":seen[k]["gap_m"],"dup_gap_m":c["gap_m"],"dz_m":c["dz_m"]})
        if c["gap_m"]>=seen[k]["gap_m"]: continue
    seen[k]=c
for (a,b),c in sorted(seen.items()):
    doc=c["evidence"].startswith("confirmed")
    edge(f"corridor:{a}",f"corridor:{b}","corridor_connector",
         "documented:existence / estimate:geometry" if doc else "estimate:candidate (gap<=1m)",
         gap_m=c["gap_m"],dz_m=c["dz_m"],
         step_flag="step_or_stair_needed" if abs(c["dz_m"])>0.2 else "near_level")
    if abs(c["dz_m"])>1.0:
        failures.append({"type":"corridor_dz_over_1m","pair":[a,b],"dz_m":c["dz_m"],"gap_m":c["gap_m"]})

# gangways: inspect each candidate, never claim walkable
def stair_reaches(pid):
    s=shaft.get(pid)
    return bool(s and pid in roof["buildings"] and abs(roof["buildings"][pid]["roof_z_m"]-s["z"][1])<=0.05)
for g in roof["gangways"]:
    a,b=g["a"],g["b"]
    flags=[]
    if g["gap_m"]>1.5: flags.append("long_span_gt_1.5m")
    if g["dz_m"]>0.3: flags.append("step_gt_0.3m")
    if not stair_reaches(a) or not stair_reaches(b): flags.append("stair_exit_unconfirmed")
    if roof["buildings"][a]["hut"] or roof["buildings"][b]["hut"]: flags.append("hut_obstacle_proxy")
    edge(f"roof:{a}",f"roof:{b}","gangway_candidate","estimate:geometric candidate only",
         gap_m=g["gap_m"],dz_m=g["dz_m"],width_m=None,parapet="unknown",
         support="both ends on footprint vertices (v54 rule)",flags=flags,
         walkable="unverified")
gang=[e for e in edges if e["kind"]=="gangway_candidate"]
for e in gang:
    if "long_span_gt_1.5m" in e["flags"] and "step_gt_0.3m" in e["flags"]:
        failures.append({"type":"gangway_long_and_stepped","a":e["a"],"b":e["b"],
                         "gap_m":e["gap_m"],"dz_m":e["dz_m"]})

def components(edge_filter):
    adj=defaultdict(set); ids={n["id"] for n in nodes}
    for e in edges:
        if edge_filter(e): adj[e["a"]].add(e["b"]); adj[e["b"]].add(e["a"])
    seen=set(); comps=[]
    for i in sorted(ids):
        if i in seen: continue
        stack=[i]; comp=[]
        while stack:
            x=stack.pop()
            if x in seen: continue
            seen.add(x); comp.append(x); stack+=adj[x]-seen
        comps.append(comp)
    comps.sort(key=len,reverse=True)
    return comps,adj

doc=lambda e: e["evidence"].startswith("documented")
comps_doc,_=components(doc)
comps_all,adj_all=components(lambda e: True)
roof_ids=[n["id"] for n in nodes if n["kind"]=="roof"]
def roof_stats(comps):
    sizes=sorted((sum(1 for x in c if x.startswith("roof:")) for c in comps),reverse=True)
    return {"components_total":len(comps),"largest_component_nodes":len(comps[0]),
            "roofs_in_largest":sizes[0],"roof_component_sizes_top10":sizes[:10],
            "isolated_roofs":sum(1 for s in sizes if s==1)}
# north-south candidate path on estimate-inclusive roof graph (gangways only)
radj=defaultdict(list)
for e in gang:
    w=e["gap_m"]+2*abs(e["dz_m"])+1.0  # working-assumption cost
    radj[e["a"]].append((e["b"],w)); radj[e["b"]].append((e["a"],w))
xy={n["id"]:n["xy"] for n in nodes}
north=max(roof_ids,key=lambda i:xy[i][1]); south=min(roof_ids,key=lambda i:xy[i][1])
def dijkstra(src,dst):
    dist={src:0}; prev={}; pq=[(0,src)]
    while pq:
        d,x=heapq.heappop(pq)
        if x==dst: break
        if d>dist.get(x,1e18): continue
        for y,w in radj[x]:
            if d+w<dist.get(y,1e18): dist[y]=d+w; prev[y]=x; heapq.heappush(pq,(d+w,y))
    if dst not in dist: return None
    path=[dst]
    while path[-1]!=src: path.append(prev[path[-1]])
    return {"cost_working_assumption":round(dist[dst],2),"hops":len(path)-1,
            "path":path[::-1],"coords":[[round(xy[p][0],2),round(xy[p][1],2)] for p in path[::-1]]}
ns=dijkstra(north,south)
# section A representative route: corridor K1-X-K2 (documented) then K2 stair/roof
secA={"route":["corridor:K1","corridor:X","corridor:K2"],
      "edges":[e for e in edges if e["kind"]=="corridor_connector" and
               {e["a"],e["b"]} in ({"corridor:K1","corridor:X"},{"corridor:X","corridor:K2"})],
      "k2_stair_class":shaft["KWC_BLD_214_F13"]["class_"],
      "k2_stair_reaches_roof":stair_reaches("KWC_BLD_214_F13"),
      "note":"K1-X and X-K2 existence documented, geometry estimate; K2 own stair undocumented (estimate), headroom/collision not yet checked in 3D"}

# sensitivity: roof-height differences are mostly whole floors, so the
# dz<=0.6 gangway rule fragments the roof graph. Ladder/step links between
# different heights are documented in aggregate but unlocated; these rows
# are working-assumption geometry only, NOT added as edges above.
FP=json.load(open(f"{DEV}/building-overlap-v45.json"))["footprints"]
sens=[]
for dzmax,gapmax in [(0.6,2.0),(1.5,2.0),(3.0,2.0),(3.0,3.0)]:
    adj=defaultdict(set); n=0; rp=sorted(roof["buildings"])
    for i,a in enumerate(rp):
        for b in rp[i+1:]:
            if abs(roof["buildings"][a]["roof_z_m"]-roof["buildings"][b]["roof_z_m"])>dzmax: continue
            d=min(math.hypot(x2-x1,y2-y1) for x1,y1 in FP[a] for x2,y2 in FP[b])
            if 0.05<d<=gapmax: adj[a].add(b); adj[b].add(a); n+=1
    seen=set(); sizes=[]
    for p in rp:
        if p in seen: continue
        stack=[p]; c=0
        while stack:
            x=stack.pop()
            if x in seen: continue
            seen.add(x); c+=1; stack+=adj[x]-seen
        sizes.append(c)
    sens.append({"dz_max_m":dzmax,"gap_max_m":gapmax,"candidate_edges":n,
                 "components":len(sizes),"largest_roofs":max(sizes),
                 "isolated_roofs":sum(1 for s in sizes if s==1)})

out={"version":"v55 roof/stair/corridor candidate network 2026-12-13",
 "base":"kowloon-base-v30.blend (unchanged)","base_sha256":sha,
 "thresholds_working_assumptions":{"gangway_gap_max_m":2.0,"gangway_dz_max_m":0.6,
   "step_flag_m":0.3,"long_span_flag_m":1.5,"path_cost":"gap+2|dz|+1 per hop"},
 "nodes":nodes,"edges":edges,"failures":failures,
 "summary":{"nodes":len(nodes),"edges":len(edges),
   "edges_by_kind":dict(Counter(e["kind"] for e in edges)),
   "documented_edges":sum(1 for e in edges if doc(e)),
   "gangway_flags":dict(Counter(f for e in gang for f in e["flags"])),
   "confirmed_only":roof_stats(comps_doc),"estimate_inclusive":roof_stats(comps_all),
   "northmost_roof":north,"southmost_roof":south,"north_south_gangway_path":ns,
   "gangway_sensitivity_working_assumption":sens,
   "section_A":secA}}
json.dump(out,open(f"{DEV}/network-graph-v55.json","w"),ensure_ascii=False,indent=1)
print(json.dumps(out["summary"],ensure_ascii=False,indent=1)[:4000])
print("failures",Counter(f["type"] for f in failures))
