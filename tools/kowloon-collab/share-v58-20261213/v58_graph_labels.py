"""v58: evidence-label audit / recount of the v55 network graph.

Chappy research inspection 03: v55 labelled stair_to_roof /
stair_to_corridor edges "documented:topology" whenever the shaft class
was documented, although roof openings and corridor access are not
recorded in the sources.  v58 separates, for every edge, five evidence
attributes, each documented / estimated / unknown:

  stair_existence, floor_range, connection_to_roof,
  connection_to_corridor, geometric_passability

Rules (no new historical determination; labels only):
- stair_existence / floor_range: documented only for the four shafts
  recorded in stairs-all-v53.json (K1, K3, X, K7C; K7B has no own stair
  and borrows K7C, also recorded).  All other candidate shafts are
  estimated (per-building existence/floor range unrecorded).
- connection_to_roof: never documented.  A stair_to_roof edge is
  estimated (shaft top reaches roof level in the model; the roof
  opening itself is unrecorded) -- downgraded from v55 documented.
  A gangway_candidate is estimated (geometric candidate only; gangway
  / ladder links are documented in aggregate but unlocated, so no
  specific edge may inherit "documented").
- connection_to_corridor: documented only where the connection's
  existence is recorded: K1-X, X-K2 and the K7B->K7C dependency.
  stair_to_corridor access is estimated for every shaft, documented
  shafts included (deck level falls inside the modelled shaft range;
  the opening/access is unrecorded).  Other corridor connectors are
  estimated candidates (gap <= 1 m in the model).
- geometric_passability: never documented (no opening width, corridor
  width, headroom, parapet or obstacle record for any edge).
  estimated where model geometry passes the v55 working thresholds
  (shaft reaches roof / deck inside shaft range / connector gap+dz /
  gangway gap+dz); unknown for K7B->K7C, whose geometric route was
  never measured.  "estimated" is a candidate statement, NOT a claim
  that the edge is walkable.
- Attributes an edge does not assert (e.g. connection_to_corridor on a
  stair_to_roof edge) are unknown and listed as not applicable, so
  evidence cannot leak across edges.  The strict confirmed-only graph
  requires all five attributes documented; an applicable-only variant
  is also counted and gives the same result (0 edges), because
  connection / passability are documented for no edge.

Tiers recounted, each with quarantine buildings 234/242/240/246
(v57 A/B) both included and provisionally hidden (restorable; nodes
and edges are flagged, never deleted):
  strict_confirmed   all five attributes documented
  applicable_confirmed  all applicable attributes documented
  existence_documented  primary existence attribute documented
                     (= the 9 edges v55 called documented)
  hypothesis         all v55 candidate edges (estimated/unknown
                     attributes allowed; = v55 estimate-inclusive)

Base v30 untouched (hash checked, read-only).  Outputs:
network-graph-v58.json, graph-v58-check.png.  Report is separate:
report-v58-graph.md.
"""
import json, hashlib
from collections import defaultdict, Counter

DEV = "/home/hatch/workspace/video-studio/cloud-blender/dev"
ATTRS = ["stair_existence", "floor_range", "connection_to_roof",
         "connection_to_corridor", "geometric_passability"]

g55 = json.load(open(f"{DEV}/network-graph-v55.json"))
stairs = json.load(open(f"{DEV}/stairs-all-v53.json"))
quar = json.load(open(f"{DEV}/ab-quarantine-v57.json"))
shaft = {s["pid"]: s for s in stairs["shafts"]}
quarantine_pids = quar["quarantine_pids"]
sha = hashlib.sha256(open(f"{DEV}/kowloon-base-v30.blend", "rb").read()).hexdigest()
assert sha == g55["base_sha256"] == quar["base_sha256"], "base v30 hash changed"

DOC, EST, UNK = "documented", "estimated", "unknown"


def pid_of(node_id):
    return node_id.split(":", 1)[1] if ":" in node_id else node_id


def label_edge(e):
    """Return (attributes, applicable, primary_existence_attr, rationale)."""
    kind = e["kind"]
    if kind in ("stair_to_roof", "stair_to_corridor"):
        s = shaft[pid_of(e["a"])]
        doc_shaft = s["class_"] == "documented"
        ex = DOC if doc_shaft else EST
        if kind == "stair_to_roof":
            attrs = dict(stair_existence=ex, floor_range=ex,
                         connection_to_roof=EST,      # opening unrecorded
                         connection_to_corridor=UNK,  # not asserted here
                         geometric_passability=EST)   # reaches roof in model
            applicable = ["stair_existence", "floor_range",
                          "connection_to_roof", "geometric_passability"]
            why = ("shaft recorded" if doc_shaft else "candidate shaft") + \
                  "; roof opening unrecorded -> connection estimated"
        else:
            attrs = dict(stair_existence=ex, floor_range=ex,
                         connection_to_roof=UNK,      # not asserted here
                         connection_to_corridor=EST,  # access unrecorded
                         geometric_passability=EST)   # deck in shaft range
            applicable = ["stair_existence", "floor_range",
                          "connection_to_corridor", "geometric_passability"]
            why = ("shaft recorded" if doc_shaft else "candidate shaft") + \
                  "; corridor access unrecorded -> connection estimated"
        return attrs, applicable, "stair_existence", why
    if kind == "corridor_connector":
        doc = e["evidence"].startswith("documented")
        attrs = dict(stair_existence=UNK, floor_range=UNK,
                     connection_to_roof=UNK,
                     connection_to_corridor=DOC if doc else EST,
                     geometric_passability=EST)  # gap/dz modelled; opening unknown
        why = ("connection existence recorded; geometry estimated"
               if doc else "gap<=1m geometric candidate")
        return attrs, ["connection_to_corridor", "geometric_passability"], \
            "connection_to_corridor", why
    if kind == "documented_dependency":
        attrs = dict(stair_existence=DOC,   # K7B no own stair; K7C stair recorded
                     floor_range=DOC,       # K7C recorded range
                     connection_to_roof=UNK,
                     connection_to_corridor=DOC,  # dependency recorded
                     geometric_passability=UNK)   # route never measured
        return attrs, ["stair_existence", "floor_range",
                       "connection_to_corridor", "geometric_passability"], \
            "connection_to_corridor", "K7B->K7C dependency recorded; route unknown"
    if kind == "gangway_candidate":
        attrs = dict(stair_existence=UNK, floor_range=UNK,
                     connection_to_roof=EST,  # unlocated aggregate record only
                     connection_to_corridor=UNK,
                     geometric_passability=EST)  # gap/dz candidate; width unknown
        return attrs, ["connection_to_roof", "geometric_passability"], \
            "connection_to_roof", "geometric candidate only; walkable unverified"
    raise ValueError(kind)


nodes = []
for n in g55["nodes"]:
    n2 = dict(n)
    n2["quarantine_provisional_hidden"] = n.get("pid") in quarantine_pids
    nodes.append(n2)
node_by_id = {n["id"]: n for n in nodes}

edges = []
for e in g55["edges"]:
    attrs, applicable, primary, why = label_edge(e)
    e2 = {k: v for k, v in e.items() if k != "evidence"}
    e2["evidence_v55"] = e["evidence"]
    e2["attributes"] = attrs
    e2["applicable_attributes"] = applicable
    e2["primary_existence_attribute"] = primary
    e2["label_rationale"] = why
    e2["strict_confirmed"] = all(attrs[a] == DOC for a in ATTRS)
    e2["applicable_confirmed"] = all(attrs[a] == DOC for a in applicable)
    e2["existence_documented"] = attrs[primary] == DOC
    e2["quarantine_touching"] = any(
        node_by_id[x].get("pid") in quarantine_pids for x in (e["a"], e["b"]))
    edges.append(e2)


def recount(edge_ok, hide_quarantine):
    """Component recount.  Metrics keep v55 definitions where they exist:
    isolated_roofs = components containing exactly one roof (v55 sense:
    no roof-roof link), roofs_in_largest = max roofs in any component.
    Clearer degree-based counts are added alongside."""
    ns = [n for n in nodes
          if not (hide_quarantine and n["quarantine_provisional_hidden"])]
    ids = {n["id"] for n in ns}
    es = [e for e in edges if edge_ok(e) and e["a"] in ids and e["b"] in ids]
    adj = defaultdict(set)
    for e in es:
        adj[e["a"]].add(e["b"]); adj[e["b"]].add(e["a"])
    seen, comps = set(), []
    for i in sorted(ids):
        if i in seen:
            continue
        stack, comp = [i], []
        while stack:
            x = stack.pop()
            if x in seen:
                continue
            seen.add(x); comp.append(x); stack += list(adj[x] - seen)
        comps.append(comp)
    roof_ids = [n["id"] for n in ns if n["kind"] == "roof"]
    roof_sizes = sorted((sum(1 for x in c if x.startswith("roof:"))
                         for c in comps), reverse=True)
    comp_of = {x: i for i, c in enumerate(comps) for x in c}
    north = max(roof_ids, key=lambda i: node_by_id[i]["xy"][1])
    south = min(roof_ids, key=lambda i: node_by_id[i]["xy"][1])
    # gangway-only roof graph (v55 north-south definition)
    gadj = defaultdict(set)
    for e in es:
        if e["kind"] == "gangway_candidate":
            gadj[e["a"]].add(e["b"]); gadj[e["b"]].add(e["a"])
    seen_g, stack = set(), [north]
    while stack:
        x = stack.pop()
        if x in seen_g:
            continue
        seen_g.add(x); stack += list(gadj[x] - seen_g)
    return {
        "nodes": len(ns),
        "nodes_by_kind": dict(Counter(n["kind"] for n in ns)),
        "edges": len(es),
        "edges_by_kind": dict(Counter(e["kind"] for e in es)),
        "components": len(comps),
        "largest_component_nodes": max(len(c) for c in comps),
        "roofs_in_largest": roof_sizes[0] if roof_sizes else 0,
        "roof_component_sizes_top10": roof_sizes[:10],
        "isolated_roofs_v55_def": sum(1 for s in roof_sizes if s == 1),
        "roofs_degree0": sum(1 for r in roof_ids if not adj[r]),
        "roofs_in_multi_roof_component": sum(s for s in roof_sizes if s > 1),
        "northmost_roof": north, "southmost_roof": south,
        "north_south_path_any_edge": comp_of[north] == comp_of[south],
        "north_south_path_gangway_only": south in seen_g,
    }


TIERS = {
    "strict_confirmed": lambda e: e["strict_confirmed"],
    "applicable_confirmed": lambda e: e["applicable_confirmed"],
    "existence_documented": lambda e: e["existence_documented"],
    "hypothesis": lambda e: True,
}
summary = {}
for tier, ok in TIERS.items():
    summary[tier] = {
        "quarantine_included": recount(ok, hide_quarantine=False),
        "quarantine_hidden": recount(ok, hide_quarantine=True),
    }

attr_dist = {}
for kind in sorted({e["kind"] for e in edges}):
    es = [e for e in edges if e["kind"] == kind]
    attr_dist[kind] = {"edges": len(es), **{
        a: dict(Counter(e["attributes"][a] for e in es)) for a in ATTRS}}

out = {
    "version": "v58 graph evidence-label audit 2026-12-13",
    "base": "kowloon-base-v30.blend (unchanged)", "base_sha256": sha,
    "source_graph": "network-graph-v55.json",
    "attributes": ATTRS,
    "label_rules": __doc__.split("Rules (no new historical determination; labels only):")[1]
                        .split("Base v30 untouched")[0].strip(),
    "quarantine": {"pids": quarantine_pids,
                   "treatment": "provisional hidden flag only; restorable, "
                                "not deleted (v57 A/B)"},
    "nodes": nodes, "edges": edges,
    "failures_v55_carried_over": g55["failures"],
    "attribute_distribution_by_kind": attr_dist,
    "summary": summary,
    "old_aggregates_for_diff": {
        "v55_documented_only": g55["summary"]["confirmed_only"],
        "v55_estimate_inclusive": g55["summary"]["estimate_inclusive"],
        "v55_nodes_edges_documented": [g55["summary"]["nodes"],
                                       g55["summary"]["edges"],
                                       g55["summary"]["documented_edges"]],
        "v57_A_all_graph": quar["A_all"]["graph"],
        "v57_B_quarantined_graph": quar["B_quarantined"]["graph"],
    },
}
json.dump(out, open(f"{DEV}/network-graph-v58.json", "w"),
          ensure_ascii=False, indent=1)

# ---- check plot: hypothesis (left) vs existence-documented (right) ----
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
fig, axes = plt.subplots(1, 2, figsize=(15, 7))
xy = {n["id"]: n["xy"] for n in nodes}
for ax, title, ok in [
        (axes[0], "hypothesis: all 552 candidate edges\n"
                  "(quarantine roofs = purple x)", lambda e: True),
        (axes[1], "existence-documented: 9 edges\n"
                  "(strict confirmed, all attrs documented: 0)",
         lambda e: e["existence_documented"])]:
    for e in edges:
        if not ok(e):
            continue
        (x1, y1), (x2, y2) = xy[e["a"]], xy[e["b"]]
        if e["existence_documented"]:
            ax.plot([x1, x2], [y1, y2], color="crimson", lw=1.6, zorder=3)
        elif e["kind"] == "gangway_candidate":
            ax.plot([x1, x2], [y1, y2], color="steelblue", lw=0.5, alpha=0.6)
        elif e["kind"] == "corridor_connector":
            ax.plot([x1, x2], [y1, y2], color="darkorange", lw=0.8, alpha=0.8)
        # stair edges are near-zero length (centroid placeholder): omitted
    roofs = [n for n in nodes if n["kind"] == "roof"]
    ax.scatter([n["xy"][0] for n in roofs], [n["xy"][1] for n in roofs],
               s=7, color="0.55", zorder=2, label="roof")
    q = [n for n in roofs if n["quarantine_provisional_hidden"]]
    ax.scatter([n["xy"][0] for n in q], [n["xy"][1] for n in q], s=90,
               marker="x", color="purple", zorder=4, label="quarantine 234/242/240/246")
    for lab, rid in [("N", "roof:KWC_BLD_030_F10"),
                     ("S", "roof:KWC_BLD_S017_3_F12")]:
        ax.annotate(lab, xy[rid], fontsize=11, fontweight="bold", zorder=5)
    ax.set_title(title, fontsize=11); ax.set_aspect("equal")
    ax.set_xlabel("x (m)"); ax.set_ylabel("y (m, north up)")
axes[0].legend(loc="lower left", fontsize=8)
fig.suptitle("v58 evidence-label audit: red = existence documented only "
             "(connection/passability never documented)\n"
             "stair edges omitted from plot (centroid placeholder, near-zero length)",
             fontsize=12)
fig.tight_layout()
fig.savefig(f"{DEV}/graph-v58-check.png", dpi=130)

for tier in TIERS:
    for q in ("quarantine_included", "quarantine_hidden"):
        s = summary[tier][q]
        print(tier, q, "nodes", s["nodes"], "edges", s["edges"],
              "comps", s["components"], "largest_nodes", s["largest_component_nodes"],
              "roofs_in_largest", s["roofs_in_largest"],
              "isolated_roofs_v55", s["isolated_roofs_v55_def"],
              "roofs_deg0", s["roofs_degree0"],
              "NS_any", s["north_south_path_any_edge"],
              "NS_gangway", s["north_south_path_gangway_only"])
print(json.dumps(attr_dist, ensure_ascii=False, indent=1))
