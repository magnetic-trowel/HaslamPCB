# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Explicit width experiments for compact outputs without edge waveforms.

A compact node is still compact. Price the metal, disclose unmodeled edge
energy and keep a no-growth counterfactual. No new path or via permissions.
"""
from collections import Counter
from math import sqrt

import shapely as sh

from . import access_guard, branch_width, refine
from .probe import _clearance
from .summary import digest


def _editable(report,policy):
    checks = report.get("checks",{})
    enabled = checks.get("compact_widths",{})
    if (not isinstance(enabled,dict) or not enabled or not policy.get("compact_declared")
            or policy.get("compact_widths_sha256")!=digest(sorted(enabled))
            or not enabled.keys()<=set(policy["compact_nets"])-set(policy["preserve_nets"])
            or enabled.keys() & checks.get("switching",{}).keys()
            or any(not isinstance(r,dict) or r.get("allowed") is not True for r in enabled.values())):
        return set()
    return set(policy["editable_nets"]) & enabled.keys()


def targets(snapshot,report,policy,edit):
    """Normalize designer widths to complete UUIDs. Keep invalid geometry out."""
    return {t.uuid:w for t,w in refine._requests(snapshot,edit,_editable(report,policy),set(),[])}


def _mouth(land):
    ring = list(land.minimum_rotated_rectangle.exterior.coords)
    return min(sh.LineString([a,b]).length for a,b in zip(ring,ring[1:]))


def _limits(snapshot,report,enabled):
    """Use explicit source/sink pairs. Omit branches that could be unloaded taps."""
    board = snapshot.board
    counts = Counter(t.uuid for t in [*board.tracks,*board.vias])
    out = {}
    for net in sorted(enabled):
        amps = report["results"][net].get("injection_A",{})
        if not amps or not _clearance(board,net)>0:
            continue
        for pins,tracks in branch_width._arms(snapshot,net):
            if amps.get(pins[0],0)*amps.get(pins[1],0)>=0:
                continue
            mouth = max(_mouth(g) for p,g,_ in snapshot.pads[net] if p in pins)
            for t in tracks:
                if counts[t.uuid]==1 and not t.locked and not t.mid:
                    out[t.uuid] = (t,mouth)
    return out


def _area(snapshot,tracks,widths):
    """Union before subtracting existing metal. This is not a refill."""
    from collections import defaultdict
    added = defaultdict(list)
    for t in tracks:
        if t.uuid in widths:
            add = sh.LineString([t.start,t.end]).buffer(widths[t.uuid]/2,quad_segs=24)
            added[t.net,t.layer].append(add)
    area = defaultdict(float)
    for (net,layer),rows in added.items():
        before = [g for name,g,_ in snapshot._shapes.get(layer,()) if name==net]
        area[net] += sh.union_all(rows).difference(sh.union_all(before)).area
    return dict(area)


def _parent_space(space,snapshot,parent,editable,compact):
    """Treat the parent projection as obstacles, never silently resize it."""
    from .stage import _geometry, _widths, via_width_limit
    from haslam.route import critical_write as writer
    fixed = editable - set(compact)
    limits = {}
    allowed = _widths(snapshot.board,parent,fixed)
    for t in snapshot.board.tracks:
        if t.uuid in allowed:
            space.added[t.layer].append((t.net,sh.LineString((t.start,t.end)),allowed[t.uuid]/2))
    with writer.seeded_uuids(writer.uuid_seed(snapshot.saved.board_sha256,digest(parent)[:16])):
        for kind,_,item in _geometry(parent.get("geometry",{}),snapshot,fixed,set(),0):
            if kind=="tracks":
                space.added[item.layer].append((item.net,sh.LineString((item.start,item.end)),item.width/2))
            elif kind=="vias":
                for t in snapshot.board.tracks:
                    if t.net in compact:
                        width = via_width_limit(snapshot.board,t,item)
                        limits[t.uuid] = min(width,limits.get(t.uuid,width))
    return limits


def extend(snapshot,report,policy,projection,prior):
    """Offer the authored layout plus a width trade on exactly the permitted branches."""
    from .assist import _identity
    if prior["kind"]!="projected" or prior.get("id")!=_identity(report,policy,prior):
        raise ValueError("unverified projection")
    parent = prior["edit"]
    if not parent or parent.keys()-{"tracks","geometry"}:
        return
    for item in propose(snapshot,report,policy,projection,parent=parent):
        item.update(kind="compact-extension",designer_edit=True,parent_edit_sha256=digest(parent))
        widths = {**parent.get("tracks",{}),**item["request"]["tracks"]}
        item["request"] = dict(parent,tracks=widths)
        yield item


def propose(snapshot,report,policy,projection,*,parent=None):
    board = snapshot.board
    if (not board.outline or not board.rules.track_min or board.rules.dru_rejected
            or snapshot.saved.teardrops):
        return
    editable = set(policy["editable_nets"]) - set(policy["preserve_nets"])
    locked = {o.net for group in (board.tracks,board.vias,board.zones) for o in group if o.locked}
    editable -= locked
    enabled = _editable(report,policy) & editable
    bounds = _limits(snapshot,report,enabled)
    if not bounds:
        return
    space = branch_width._movable(snapshot,editable)
    limits = (_parent_space(space,snapshot,parent,editable,policy["compact_nets"])
              if parent is not None else {})
    tracks = [t for t,_ in bounds.values()]
    design = projection.get("compact_targets_mm",{})
    original = {k:w for k,w in design.items() if k in bounds}
    full = {k:cap for k,(t,cap) in bounds.items() if cap>t.width}
    seen = set()
    for mode,desired in (("requested",original),("terminal",full),("intermediate",None)):
        # The geometric midpoint is an alternate width between the original
        # and attainable cap. It is never treated as a pass/fail criterion.
        if desired is None:
            desired = {k:sqrt(bounds[k][0].width*w) for k,w in resized.items()}
        changes = []
        for uid in desired.keys() & limits.keys():
            if desired[uid]>limits[uid]:
                desired[uid] = max(bounds[uid][0].width,limits[uid])
                changes.append(dict(uuid=uid,reason="retain proposed via and drill clearance"))
        resized = refine._widths(snapshot,report,dict(tracks=desired),enabled,set(),changes,space)
        if not resized or digest(resized) in seen:
            continue
        exposed = branch_width._exposed(snapshot,tracks,resized)
        if not set(exposed)<=editable:
            continue
        area = _area(snapshot,tracks,resized)
        if not any(area.values()):
            continue
        seen.add(digest(resized))
        yield dict(kind="compact-width",request=dict(tracks=resized),profile=mode,
                   designer_edit=mode=="requested", compact_nodes=sorted(area),
                   estimated_compact_added_mm2=area, changes=len(changes),
                   exposed_planes=exposed,
                   pending=["Compare actual exposed metal after refill, return coverage, "
                            "pickup and land balance. Unpriced edge energy."])


def replay(live,report,handoff):
    """Re-evaluate the exact request under the unchanged policy and obstacle map."""
    item = handoff["trial"]
    regions = access_guard.regions(access_guard.bound_intent(report))
    live = access_guard.constrained(live,regions)
    args = live,report,handoff["policy"],report["assist"].get("projection",{})
    if item["kind"]=="compact-extension":
        parents = [r for r in report["assist"]["variants"] if r["kind"]=="projected"
                   and digest(r["edit"])==item.get("parent_edit_sha256")]
        if len(parents)!=1:
            raise ValueError("compact extension lacks its verified projection")
        tests = extend(*args,parents[0])
    else:
        tests = propose(*args)
    for row in tests:
        if (row["profile"]==item.get("profile") and row["request"]==item["edit"]
                and row["exposed_planes"]==item.get("exposed_planes")
                and row["compact_nodes"]==item.get("compact_nodes")):
            return set(row["compact_nodes"])
    raise ValueError("width map does not match an approved compact path")
