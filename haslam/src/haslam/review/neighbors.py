# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Show changed neighbors of a possible receiver without assigning a cost.

The same surface may be useful shielding, a noisy supply or an intended
reference. The schematic, excitation and return path decide its meaning.
"""
from collections import defaultdict


def unpaired(report):
    """Only a successfully reported drive can be identified as unpaired."""
    loops = report.get("checks", {}).get("loops", {})
    return sorted(k for k,row in loops.items() if "drive" in row and "receiver" not in row)


def watch(snapshot, loads, report, compact):
    """Observe other terminals from the driven side, including supply and return."""
    from .trade import exposure
    if any(z["status"]!="saved_unverified" for z in report.get("zone_layers",())):
        return {}
    checks = report.get("checks",{})
    driven = set(loads) | set(compact)
    declared = set(checks.get("returns",{})) | set(checks.get("preserve_nets",{}))
    loops = checks.get("loops",{})
    for loop in loops.values():
        drive = {leg["net"] for leg in loop.get("drive",{}).get("legs",())}
        driven.update(drive)
        # A receiver sharing the drive's return can include the entire
        # reference plane. Shared impedance is a separate measurement.
        declared.update(leg["net"] for leg in loop.get("receiver",{}).get("legs",())
                        if leg["net"] not in drive)
    targets = (set(snapshot.pads)-driven) | declared
    targets.discard("")
    sources = driven-set(compact)
    if not targets or not sources:
        return {}
    rows = exposure(snapshot,sources,opposite=targets)
    faces = []
    for net, row in sorted(rows.items()):
        for f in row.get("facing",()):
            faces.append(dict(net=f["net"],neighbor=net,layer=f["opposite"],opposite=f["layer"],
                              mm2=f["mm2"],plate_pF=f["plate_pF"]))
    return dict(contacts={net:sorted({key for key,_,_ in snapshot.pads.get(net,())})
                          for net in sorted({f["net"] for f in faces})},
                named=sorted(declared),faces=faces,observed=sorted(n for n,v in rows.items() if "error" not in v))


def changes(before, after):
    """Bind each face to its two layers. Do not assume an unmeasured net is clear."""
    if not (before and after):
        return []
    observed = set(before["observed"]) & set(after["observed"])
    def index(row):
        return {(f["net"],f["layer"],f["neighbor"],f["opposite"]): f for f in row["faces"]
                if f["neighbor"] in observed}
    old, new = index(before),index(after)
    changed = defaultdict(list)
    for key in sorted(old.keys() | new.keys()):
        net,layer,neighbor,opposite = key
        a,b = old.get(key),new.get(key)
        u,v = (row["mm2"] if row else 0. for row in (a,b))
        if u==v:
            continue
        changed[net,layer].append(dict(neighbor=neighbor,opposite=opposite,before_mm2=u,after_mm2=v))
    rows = []
    for (net,layer),items in changed.items():
        pads = after["contacts"].get(net) or before["contacts"].get(net,[])
        rows.append(dict(net=net,layer=layer,pads=pads,declared=net in after["named"],
                         changes=sorted(items,key=lambda c:(c["before_mm2"]!=0,
                                       -abs(c["after_mm2"]-c["before_mm2"])))))
    def priority(r):
        new_neighbor = any(f["before_mm2"]==0 for f in r["changes"])
        delta = max(abs(f["after_mm2"]-f["before_mm2"]) for f in r["changes"])
        return (not r["declared"],not new_neighbor,-delta,r["net"],r["layer"])
    return sorted(rows,key=priority)


def brief(before,after,limit):
    """Cap the short handoff. Retain every change and contact in the full table."""
    def show(r):
        out = dict(net=r["net"],layer=r["layer"],pads=r["pads"][:limit or None])
        if len(out["pads"])<len(r["pads"]):
            out["pad_count"] = len(r["pads"])
        items = r["changes"]
        out["changes"] = []
        for item in items[:limit or None]:
            u,v = item["before_mm2"],item["after_mm2"]
            out["changes"].append(dict(net=item["neighbor"],layer=item["opposite"],
                   delta_mm2=float(f"{v-u:.6g}"),change="new" if not u else "lost" if not v else
                   "increase" if v>u else "decrease"))
        if len(out["changes"])<len(items):
            out["change_count"] = len(items)
        return out
    return [show(r) for r in changes(before,after)]


def annotate(view,before,after,limit):
    """One bounded view for cards and an exhaustive view for tables."""
    rows = brief(before,after,limit)
    if rows:
        view["check_neighbors"] = rows[:limit or None]
        if len(view["check_neighbors"])<len(rows):
            view["neighbor_count"] = len(rows)


def direct(change, view, limit):
    """Add the same evidence to a --before comparison."""
    if change and "neighbors" in change:
        annotate(view,*change["neighbors"],limit)
