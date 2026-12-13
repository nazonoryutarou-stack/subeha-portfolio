#!/usr/bin/env python3
"""Section A route clearance supplement to v55. Thresholds are working assumptions."""
import json, os
DEV = os.path.dirname(os.path.abspath(__file__))
SHARE = os.path.expanduser('~/workspace/kowloon-collab/tools/kowloon-collab/share-v47-v53-20261213')
g = json.load(open(f'{DEV}/network-graph-v55.json'))
v50 = json.load(open(f'{DEV}/slabs-all-v50.json'))
fps = json.load(open(f'{SHARE}/footprints-v45.json'))['footprints']
nodes = {n['id']: n for n in g['nodes']}
buildings = {b['pid']: b for b in v50['buildings']}
HEADROOM = 2.0  # working assumption

route_ids = ['corridor:K1', 'corridor:X', 'corridor:K2', 'roof:KWC_BLD_214_F13']
route = [{'id': i, 'xy': nodes[i]['xy'], 'z_m': nodes[i]['z']} for i in route_ids]
own = {'KWC_BLD_S023_1_F10','KWC_BLD_S023_0_F10','KWC_BLD_224_F12','KWC_BLD_214_F13'}

def in_ring(pt, ring):
    inside, j = False, len(ring)-1
    for i in range(len(ring)):
        xi, yi = ring[i]; xj, yj = ring[j]
        if ((yi > pt[1]) != (yj > pt[1])) and pt[0] < (xj-xi)*(pt[1]-yi)/(yj-yi)+xi: inside = not inside
        j = i
    return inside

segments, collisions = [], []
for a, b in zip(route, route[1:]):
    dz = round(b['z_m']-a['z_m'], 2)
    dist = round(((b['xy'][0]-a['xy'][0])**2+(b['xy'][1]-a['xy'][1])**2)**0.5, 2)
    seg_coll = []
    for t in [i/50 for i in range(1, 50)]:
        pt = [a['xy'][0]+(b['xy'][0]-a['xy'][0])*t, a['xy'][1]+(b['xy'][1]-a['xy'][1])*t]
        z = a['z_m']+(b['z_m']-a['z_m'])*t
        for pid, ring in fps.items():
            if pid in own: continue
            bb = buildings[pid]
            if bb['ground_m'] < z + HEADROOM and bb['roof_z_m'] > z and in_ring(pt, ring):
                seg_coll.append({'blocking_pid': pid, 'at_xy': [round(pt[0],1), round(pt[1],1)],
                                 'route_z_m': round(z,1), 'blocking_roof_z_m': bb['roof_z_m']})
                break
    segments.append({'a': a['id'], 'b': b['id'], 'plan_dist_m': dist, 'dz_m': dz,
                     'collision_samples': len(seg_coll), 'collisions': seg_coll[:5]})
    collisions += seg_coll

out = {'version': 'v55 supplement: section A route clearance 2026-12-13',
       'assumptions': {'headroom_m': HEADROOM, 'buildings_solid_ground_to_roof': True,
                       'footprints': 'v45 approximate rings [estimate]', 'route_geometry': 'node centroids [estimate]'},
       'route': route, 'segments': segments, 'collision_sample_count': len(collisions),
       'note': 'K1-X/X-K2 existence documented, geometry estimate; K2 stair to roof is estimate candidate. '
               'Centroid-to-centroid route is a probe, not the historical path; collisions indicate probe '
               'intersecting neighbouring massing, not proof the documented corridor is blocked.'}
json.dump(out, open(f'{DEV}/sectionA-clearance-v55.json','w'), ensure_ascii=False, indent=1)
print(json.dumps(out, ensure_ascii=False, indent=1))
