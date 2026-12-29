# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Offer a conservative alternative to a designer's copper edit.

Keep the original request separately. An alternative can omit or reduce
operations. It is never a screen approval or a native write command.
"""
from collections import Counter, defaultdict
from copy import copy
from dataclasses import replace
import math

import shapely as sh

from haslam.board.model import Track, Via
from .edits import _ranked, _via_screen
from .guide import Space, policy
from .probe import _clearance
from .summary import digest

_GRID = 1_000_000


def _size(value):
    if type(value) not in (float,int) or not math.isfinite(value) or value<=0 or value*_GRID>=2**31:
        raise ValueError("invalid positive mm dimension")
    return value


def _point(p):
    if not isinstance(p,(list,tuple)) or len(p)!=2 or any(
            type(x) not in (int,float) or not math.isfinite(x) or abs(x)*_GRID>=2**31 for x in p):
        raise ValueError("invalid point")
    return tuple(round(x,6) for x in p)


def _requests(snapshot, edit, allowed, compact, changes):
    """Only uniquely identified editable originals. Never narrow a trace implicitly."""
    if not isinstance(edit,dict) or edit.keys()-{"width","tracks","geometry","why"}:
        raise ValueError("expected width, tracks, geometry and optional why")
    by_net,by_id=edit.get("width",{}),edit.get("tracks",{})
    if not isinstance(by_net,dict) or not isinstance(by_id,dict):
        raise ValueError("expected track width maps")
    index=defaultdict(list)
    requested={}
    unmapped=set(by_net)
    for t in snapshot.board.tracks:
        if t.uuid:
            index[t.uuid].append(t)
            if len(t.uuid)>8:
                index[t.uuid[:8]].append(t)
        if t.net in by_net:
            unmapped.discard(t.net)
            if not t.uuid:
                changes.append(dict(net=t.net,reason="missing track ID"))
            else:
                requested[t.uuid]=_size(by_net[t.net])
    for n in sorted(unmapped):
        changes.append(dict(net=n,reason="no matching original tracks"))
    for key,value in by_id.items():
        if len(index[key])!=1:
            changes.append(dict(uuid=key,reason="unknown or ambiguous identifier"))
            continue
        requested[index[key][0].uuid]=_size(value)
    for uid,width in requested.items():
        tracks=index[uid]
        reason=None
        if len(tracks)!=1:
            reason="nonunique track"
        else:
            t=tracks[0]
            if t.net not in allowed or t.locked or t.mid:
                reason="unloaded, protected, locked or curved"
            elif t.net in compact:
                reason="compact node, review switching area separately"
            elif width<t.width:
                reason="intentional narrowing needs independent review"
            elif width==t.width:
                continue
        if reason:
            changes.append(dict(uuid=uid,reason=reason))
        else:
            yield t,width


def _allocate(board, candidates, changes, *, added=False):
    """Share available space using a separable local loss estimate.

    Each pair of parallel or crossing centerlines imposes an upper bound on
    the sum of the two widths. At fixed split, minimizing p_i*w_i/new_i +
    p_j*w_j/new_j gives widths in proportion to sqrt(p*w). Pair projections
    shrink only. Restore slack left by later conflicts in marginal-loss order.
    New tracks have no measured branch current yet. Share space in the
    requested ratio, subject to process minimums and the individual caps.
    The exact sheet solve after refill decides whether the joint edit helped.
    """
    answer={}
    for layer,items in candidates.items():
        if added:
            items=sorted(items,key=lambda r:(r[0].net,min(r[0].start,r[0].end),
                                             max(r[0].start,r[0].end),r[1],r[2]))
        spines=[sh.LineString((t.start,t.end)) for t,_,_ in items]
        radius=[width/2 for _,width,_ in items]
        gap=[_clearance(board,t.net) for t,_,_ in items]
        bounds=[2*r for r in radius]
        lower=[t.width for t,_,_ in items]
        scores=[p if added else math.sqrt(max(0.,p)*t.width) for t,_,p in items]
        original=list(bounds)
        tree=sh.STRtree(spines)
        edges=[]
        omit=set()
        reach=max(radius)+max(gap)+2e-6
        for i,line in enumerate(spines):
            for j in sorted(tree.query(line,predicate="dwithin",distance=radius[i]+reach)):
                if i>=j or items[i][0].net==items[j][0].net:
                    continue
                distance=line.distance(spines[j])
                clearance=max(gap[i],gap[j])
                cap=2*(distance-clearance-2e-6)
                if bounds[i]+bounds[j]>cap:
                    if added:
                        # Omit an irreconcilable pair, never silently choose
                        # which new endpoint or path the designer can lose.
                        feasible=cap>=lower[i]+lower[j]
                        if not feasible:
                            omit.update((i,int(j)))
                        changes.append(dict(kind="tracks",
                            indices=[int(items[n][0].uuid) for n in (i,j)],
                            nets=[items[n][0].net for n in (i,j)], layer=items[i][0].layer,
                            reason="share width" if feasible else "reroute both, no room at process minimum",
                            center_distance_mm=distance,clearance_mm=clearance,
                            max_sum_mm=2*(distance-clearance),requested_sum_mm=items[i][2]+items[j][2]))
                    edges.append((i,int(j),max(cap,lower[i]+lower[j])))
        adjacent=defaultdict(list)
        for i,j,cap in edges:
            if i in omit or j in omit:
                continue
            adjacent[i].append((j,cap))
            adjacent[j].append((i,cap))
            if bounds[i]+bounds[j]<=cap:
                continue
            best=cap*scores[i]/(scores[i]+scores[j]) if scores[i]+scores[j]>0 else cap/2
            lo=max(lower[i],cap-bounds[j])
            hi=min(bounds[i],cap-lower[j])
            bounds[i]=max(lo,min(hi,best))
            bounds[j]=cap-bounds[i]
        for i in sorted(adjacent,key=lambda k:-scores[k]/bounds[k]):
            bounds[i]=min(original[i],min(cap-bounds[j] for j,cap in adjacent[i]))
        for i,(t,target,_) in enumerate(items):
            if i in omit:
                continue
            width=math.floor(bounds[i]*_GRID+1e-8)/_GRID
            if width<target-1e-8:
                tag=dict(kind="tracks",index=int(t.uuid)) if added else dict(uuid=t.uuid)
                changes.append(dict(tag,reason="space shared with another requested rail",
                                    target_mm=target,alternative_mm=max(width,t.width)))
            if added or width>t.width:
                answer[t.uuid]=width
    return answer


def _widths(snapshot,report,edit,allowed,compact,changes,space,extra_watts=None):
    weight={t.uuid:w for n,r in report["results"].items()
            if n in allowed and "attribution" in r and all("error" not in d for d in r["attribution"].values())
            for w,t in _ranked(snapshot,r,n)}
    candidates=defaultdict(list)
    for t,width in _requests(snapshot,edit,allowed,compact,changes):
        proposal=space.screened(t,width/t.width)
        target=proposal.get("width_mm",t.width)
        if target<width-1e-7:
            changes.append(dict(uuid=t.uuid,target_mm=width,alternative_mm=target,by=proposal.get("blocker"),
                                reason=proposal.get("unavailable","width constrained by available space")))
        if target>t.width:
            paid = weight.get(t.uuid,0.) + (extra_watts or {}).get(t.uuid,0.)
            candidates[t.layer].append((t,target,paid))
    return _allocate(snapshot.board,candidates,changes)


def _pour_clearance(board, item):
    """The preflight, counterproposal and writer must interpret one rule."""
    from .distribute import _ZONE_GAP
    fields = {"net", "layer", "ring"}
    if item.keys() == fields:
        return _ZONE_GAP
    if item.keys() != fields | {"board_clearance"} or item.get("board_clearance") is not True:
        raise ValueError("invalid pours fields")
    if not isinstance(item["net"], str):
        raise ValueError("expected geometry by net")
    gap = _clearance(board, item["net"])
    if not math.isfinite(gap) or gap <= 0:
        raise ValueError("missing board clearance for the requested pour")
    return gap


def _additions(snapshot,req,allowed,compact,widths,changes,space):
    if not isinstance(req,dict) or req.keys()-{"tracks","vias","pours","pending"}:
        raise ValueError("invalid geometry")
    b=snapshot.board
    view=copy(snapshot)
    view._shapes=defaultdict(list,{k:list(v) for k,v in snapshot._shapes.items()})
    view._plated=defaultdict(list,{k:list(v) for k,v in snapshot._plated.items()})
    view.board=replace(b,vias=list(b.vias))
    def reserve(t):
        spine=sh.LineString((t.start,t.end))
        space.added[t.layer].append((t.net,spine,t.width/2))
        # Circumscribe the ends for clearance to new vias.
        view._shapes[t.layer].append((t.net,spine.buffer(t.width/2/math.cos(math.pi/64),quad_segs=16),None))
    for t in b.tracks:
        if t.uuid in widths:
            reserve(replace(t,width=widths[t.uuid]))
    additions=defaultdict(list)
    waiting=defaultdict(list)
    pending={}
    for kind in ("tracks","pours","vias"):
        items=req.get(kind,[])
        if not isinstance(items,list):
            raise ValueError("expected arrays of geometry")
        for index,r in enumerate(items):
            tag=dict(kind=kind,index=index)
            try:
                if not isinstance(r,dict) or not isinstance(r.get("net"),str):
                    raise ValueError("expected geometry by net")
                net=r["net"]
                if net not in allowed:
                    raise ValueError("unloaded, locked or protected net")
                if net in compact:
                    raise ValueError("compact node, review switching area separately")
                if kind=="vias":
                    if set(r)!={"net","layers","at","size","drill"} or r["layers"]!=["F.Cu","B.Cu"]:
                        raise ValueError("expected through via")
                    at=_point(r["at"])
                    v=Via("",net,*at,_size(r["size"]),_size(r["drill"]),list(snapshot.z))
                    choice=_via_screen(view,v)
                    if isinstance(choice,str):
                        raise ValueError(choice)
                    view.board.vias.append(v)
                    for layer in v.layers:
                        view._shapes[layer].append((net,sh.Point(*at).buffer(v.size/2),None))
                        view._plated[layer].append((net,sh.Point(*at).buffer(v.drill/2)))
                    additions[kind].append(dict(r,at=at))
                    continue
                layer=r.get("layer")
                if not isinstance(layer,str) or layer not in snapshot.z:
                    raise ValueError("unknown layer")
                if kind=="tracks":
                    if set(r)!={"net","layer","start","end","width"}:
                        raise ValueError("expected start, end, width")
                    a,c=_point(r["start"]),_point(r["end"])
                    if a==c:
                        raise ValueError("coincident ends")
                    requested=_size(r["width"])
                    t=Track("",net,layer,requested,a,c)
                    room,blocker=space.room(t)
                    width=math.floor(min(requested,room-2e-6 if room is not None else requested)*_GRID)/_GRID
                    if width<=0 or width<b.rules.track_min:
                        raise ValueError("no room at process minimum")
                    if width<requested-1e-7:
                        changes.append(dict(tag,reason="limited room",by=blocker,alternative_mm=width))
                    # Delay reservation until every new spine has an
                    # independent cap. A wide first request must not starve
                    # the next rail just because it appears earlier in JSON.
                    floor=max(1,math.ceil(b.rules.track_min*_GRID-1e-8))/_GRID
                    t=replace(t,uuid=str(index),width=floor)
                    waiting[layer].append((t,width,requested))
                    pending[t.uuid]=t
                else:
                    _pour_clearance(b,r)
                    if not isinstance(r["ring"],list) or not 3<=len(r["ring"])<=513:
                        raise ValueError("expected pour ring")
                    ring=[_point(x) for x in r["ring"]]
                    shape=sh.Polygon(ring)
                    if not shape.is_valid or not shape.area:
                        raise ValueError("invalid pour polygon")
                    # Remove collinear vertices on the editor's integer grid.
                    # GEOS simplify(0) misses floating round-off and the seam.
                    cleaned=_corners(ring)
                    if len(cleaned)>512:
                        raise ValueError("too many vertices")
                    if len(cleaned)!=len(ring):
                        changes.append(dict(tag,reason="redundant vertices removed"))
                    additions[kind].append(dict(r,ring=cleaned))
            except (ValueError,sh.errors.GEOSException) as exc:
                changes.append(dict(tag,reason=str(exc)))
        if kind=="tracks":
            answer=_allocate(b,waiting,changes,added=True)
            for uid,t in pending.items():
                if uid not in answer:
                    continue
                width=answer[uid]
                reserve(replace(t,width=width))
                additions[kind].append(dict(net=t.net,layer=t.layer,start=t.start,end=t.end,width=width))
    return dict(additions)


def _corners(ring):
    pts=[(round(x*_GRID),round(y*_GRID)) for x,y in ring]
    if pts[0]==pts[-1]:
        pts.pop()
    while len(pts)>2:
        for i,(x,y) in enumerate(pts):
            a,b=pts[i-1]
            u,v=pts[(i+1)%len(pts)]
            if (x-a)*(v-y)==(y-b)*(u-x):
                pts.pop(i)
                break
        else:
            return [(x/_GRID,y/_GRID) for x,y in pts]
    raise ValueError("degenerate pour polygon")


def project(snapshot, report, edit, *, fixed=(), compact=(), extra_watts=None):
    """Return an explicit counterproposal to an approximate additive edit.

    Existing widths use full UUIDs, input also accepts unambiguous 8-character
    IDs. Native clipping, disconnected pieces and protected fills must be checked
    before either the input or alternative is used.
    """
    results=report["results"]
    policy(snapshot,results,fixed,compact)
    if report["board_sha256"]!=snapshot.saved.board_sha256 or report["fill_inputs_sha256"]!=digest(snapshot.saved.inputs):
        raise ValueError("report does not match the board and rules")
    locked={obj.net for items in (snapshot.board.tracks,snapshot.board.vias,snapshot.board.zones)
            for obj in items if obj.locked}
    allowed={k for k,v in results.items() if "error" not in v}-set(fixed)-locked
    space=Space(snapshot)
    changes=[]
    widths=_widths(snapshot,report,edit,allowed,compact,changes,space,extra_watts)
    geom=_additions(snapshot,edit.get("geometry",{}),allowed,compact,widths,changes,space)
    proposal={}
    if widths:
        proposal["tracks"]=widths
    if geom:
        proposal["geometry"]=geom
    return dict(board_sha256=report["board_sha256"],fill_inputs_sha256=report["fill_inputs_sha256"],
                loads_sha256=report["loads_sha256"],edit_sha256=digest(edit),
                preserve_nets=sorted(fixed),compact_nets=sorted(compact),changes=changes,
                alternative=proposal,pending=["review requested intent and every omission",
                "native refill and DRC including unconnected additions and mask",
                "check protected copper, heat, loop and victim metrics under the same loads"])


def _fill_scope(snapshot,report,policy):
    held = set(policy["preserve_nets"]) | set(policy["compact_nets"])
    held.update(obj.net for group in (snapshot.board.tracks,snapshot.board.vias,
                                      snapshot.board.zones) for obj in group if obj.locked)
    solved = {n for n,row in report["results"].items() if "error" not in row}
    enabled = (set(policy["editable_nets"]) & solved)-held
    held.update(z.net for z in snapshot.board.zones if z.net and z.net not in enabled)
    rows = [r for r in snapshot.saved.layers if r.net and r.net in enabled and
            r.status=="saved_unverified"]
    movable = {id(g) for r in rows for g in r.polygons}
    if not movable:
        return
    view = copy(snapshot)
    view._shapes = defaultdict(list,{l:[r for r in items if id(r[1]) not in movable]
                                     for l,items in snapshot._shapes.items()})
    return view,enabled,held


def _refill_check(snapshot,proposal,enabled,held):
    from . import edit_screen
    review = edit_screen.evaluate(snapshot,proposal,editable=enabled,protected=held,preview_fill=True)
    if review["conflict_count"]:
        raise ValueError("joint trace and return clearance conflict")
    preview = review.get("fill_preview",{})
    if not preview or preview.get("unavailable"):
        raise ValueError("editable fill exposure could not be checked")
    if preview["split_count"]:
        raise ValueError("trace recovery may disconnect a return after refill")
    if set(preview["affected"])-enabled:
        raise ValueError("trace recovery may disturb an unapproved net")
    return sorted(preview["affected"])


def link_trial(snapshot,report,policy,edit,parent):
    """Offer missing connections as a group. Never displace the conservative trial."""
    from copy import deepcopy

    def key(t):
        if (not isinstance(t,dict) or not {"net","layer","start","end","width"}<=t.keys()
                or not isinstance(t["net"],str) or not isinstance(t["layer"],str)):
            raise ValueError("expected a named track and both endpoints")
        a,b = sorted(_point(t[k]) for k in ("start","end"))
        return t["net"],t["layer"],a,b

    links = edit.get("geometry",{}).get("tracks",[])
    if not links:
        return
    present = parent.get("geometry",{}).get("tracks",[])
    missing = {key(t) for t in links}-{key(t) for t in present}
    if not missing:
        return
    scope = _fill_scope(snapshot,report,policy)
    if not scope:
        return
    view,enabled,held = scope
    projected = project(view,report,edit,fixed=held,compact=())
    available = projected["alternative"].get("geometry",{}).get("tracks",[])
    restore = [t for t in available if key(t) in missing]
    if len(restore)!=len(missing) or {key(t) for t in restore}!=missing:
        raise ValueError("cannot fit the entire requested path")
    proposal = deepcopy(parent)
    proposal.setdefault("geometry",{}).setdefault("tracks",[]).extend(restore)
    return dict(kind="refill-links",request=proposal,designer_edit=True,restored=len(restore),
                parent_edit_sha256=digest(parent),
                exposed_planes=_refill_check(snapshot,proposal,enabled,held))


def refill_trial(snapshot,report,policy,edit,parent):
    """Recover authored width requests stopped by a saved, editable pour.

    Keep the original proposal. Restore only explicitly requested widths and
    branches. Reserve the parent's vias and copper before allocating width.
    This is a distinct trial that needs refill and full return verification.
    """
    from . import copper_overlay, stage

    scope = _fill_scope(snapshot,report,policy)
    if not scope or not (edit.get("width") or edit.get("tracks")):
        return
    view,enabled,held = scope
    # Do not grant authority for vias or pours based on a speculative fill.
    geometry = dict(parent.get("geometry",{}))
    if parent.keys()-{"tracks","geometry"} or any(item["net"] not in enabled
              for k in ("tracks","vias","pours") for item in geometry.get(k,())):
        return
    # Recheck the requested links if the conservative projection dropped them.
    if not geometry.get("tracks") and edit.get("geometry",{}).get("tracks"):
        trial = project(view,report,edit,fixed=held,compact=())
        links = trial["alternative"].get("geometry",{}).get("tracks")
        if links:
            geometry["tracks"] = links
    reserved = copper_overlay.build(view,{"geometry":geometry},enabled,solids_only=True)
    widths = _widths(snapshot,report,edit,enabled,(),[],Space(reserved))
    vias = [Via("",v["net"],*v["at"],v["size"],v["drill"],list(snapshot.z))
            for v in geometry.get("vias",())]
    for t in snapshot.board.tracks:
        if t.uuid in widths:
            width = min([widths[t.uuid]]+[stage.via_width_limit(snapshot.board,t,v) for v in vias])
            widths[t.uuid] = math.floor(width*_GRID)/_GRID
            if widths[t.uuid]<=t.width:
                del widths[t.uuid]
    for uid,w in stage._widths(snapshot.board,parent,enabled).items():
        widths[uid] = max(widths.get(uid,0.),w)
    if not widths or widths==parent.get("tracks",{}):
        return
    proposal = dict(tracks=widths)
    if geometry:
        proposal["geometry"] = geometry
    return dict(kind="refill-width",request=proposal,designer_edit=True,
                parent_edit_sha256=digest(parent),
                exposed_planes=_refill_check(snapshot,proposal,enabled,held))


def grow(snapshot,report,*,fixed=(),compact=(),scale=4.,extra_watts=None):
    """Try to allocate width jointly on active, editable strokes."""
    _size(scale)
    if scale<=1:
        raise ValueError("growth factor must exceed one")
    widths={t.uuid:t.width*scale for net,row in report["results"].items()
            if net not in fixed and net not in compact and "attribution" in row and
            all("error" not in d for d in row["attribution"].values())
            for w,t in _ranked(snapshot,row,net) if w>0 and t.uuid and not t.mid and not t.locked}
    if extra_watts:
        for t in snapshot.board.tracks:
            if (t.net in report["results"] and t.net not in fixed and t.net not in compact
                    and t.uuid and not t.mid and not t.locked and extra_watts.get(t.uuid,0.)>0):
                widths[t.uuid] = t.width*scale
    return project(snapshot,report,{"tracks":widths},fixed=fixed,compact=compact,extra_watts=extra_watts)
