# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Local decisions from a declared load case, with and without counterfactuals.

Do not infer that a narrow track is carrying its net's total injected current.
Use the actual sheet field for current, and exclusive area for attribution.
"""
from collections import Counter, defaultdict
import math

import shapely as sh

from haslam.materials import RHO_CU_OHM_MM
from haslam.route.arcs import SAG, track_coords
from haslam.place.legalize import ARC_ERR
from .probe import _change, _clearance, _direction, _screen
from .edits import _ranked, resolved_weight
from .assist import brief as brief
from .summary import digest


def policy(snapshot, loads, fixed, compact):
    for label, names in (("preserve_nets",fixed),("compact_nets",compact)):
        if not isinstance(names,(tuple,set,list,frozenset)) or any(
                not isinstance(n,str) or not n or n not in snapshot.board.nets for n in names):
            raise ValueError(f"unknown or invalid {label}")
    if not isinstance(loads,dict) or not loads:
        raise ValueError("supply at least one explicit load and include its return")


def _key(t):
    return (t.uuid,t.layer,t.start,t.mid,t.end,t.width)


def _match(snapshot, report):
    if (report.get("board_sha256")!=snapshot.saved.board_sha256 or
            report.get("fill_inputs_sha256")!=digest(snapshot.saved.inputs)):
        raise ValueError("report and board differ in geometry or fill inputs")
    for row in report["results"].values():
        fine=row.get("refinement")
        if fine and "error" not in fine and fine.get("pitch_mm")!=row["pitch_mm"]/2:
            raise ValueError("refinement pitch does not match the coarse sample")
    return {item.net for group in (snapshot.board.tracks,snapshot.board.vias,snapshot.board.zones)
            for item in group if item.locked}


class Space:
    """Geometric centered-width screen. Does not consume foreign zone fills."""

    def __init__(self, snapshot):
        self.snapshot = snapshot
        b = snapshot.board
        self.outline = sh.union_all(b.outline) if b.outline else None
        self.trees = {}
        self.clearances = {}
        self.added = defaultdict(list)
        terminals = {i:k for pins in snapshot._terminals.values() for k,i in pins}
        self.obstacles = {id(g):(dict(net=n,kind="pad",pin=terminals[i]) if i in terminals
                                 else dict(net=n,kind="copper")) for items in snapshot._shapes.values()
                          for n,g,i in items}
        # Native editors check true radii. The polygonal shapes are inscribed.
        # Reserve the maximum chord sagitta independently of the process gap.
        self.error={id(g):ARC_ERR for items in snapshot._shapes.values() for _,g,_ in items}
        vias=max((v.size/2 for v in b.vias),default=0.)*(1-math.cos(math.pi/64))
        for key,item in self.obstacles.items():
            if item["kind"]=="copper":
                self.error[key]=max(ARC_ERR,vias)
        for (net,layer),items in snapshot._strokes.items():
            for t,g in items:
                self.obstacles[id(g)] = dict(kind="track",net=net,uuid=t.uuid)
                self.error[id(g)] = t.width/2*(1-math.cos(math.pi/48))+(SAG if t.mid else 0.)
        for net,layers in snapshot.fills.items():
            for polys in layers.values():
                for poly in polys:
                    self.obstacles[id(poly)] = dict(kind="fill",net=net)

    def _groups(self, net, layer):
        k=(net,layer)
        if k not in self.trees:
            b = self.snapshot.board
            groups = defaultdict(list)
            for other,g,_ in self.snapshot._shapes.get(layer,()):
                if net!=other:
                    gap=max(_clearance(b,net),_clearance(b,other),self.snapshot._local_gap.get(id(g),0.))
                    groups[gap+self.error[id(g)]].append(g)
            for other,g in self.snapshot._plated.get(layer,()):
                if net!=other:
                    self.obstacles[id(g)]=dict(kind="plated hole",net=other)
                    diameter=max(g.bounds[2]-g.bounds[0],g.bounds[3]-g.bounds[1])
                    error=max(ARC_ERR,diameter/2*(1-math.cos(math.pi/64)))
                    groups[b.rules.hole_clearance+error].append(g)
            self.trees[k]=[(gap,sh.STRtree(gs)) for gap,gs in groups.items()]
        return self.trees[k]

    def room(self, track):
        b = self.snapshot.board
        layer,net=track.layer,track.net
        spine = sh.LineString(track_coords(track))
        margins = []
        if self.outline is not None:
            raw = self.outline.boundary.distance(spine) if self.outline.covers(spine) else 0.
            margins.append((raw-b.rules.edge_clearance-b.rules.max_error,dict(kind="board edge")))
        for k in b.keepouts:
            if k.tracks and layer in k.layers:
                margins.append((k.outline.distance(spine)-b.rules.max_error,dict(kind="keepout")))
        for h in self.snapshot._holes:
            margins.append((h.distance(spine)-b.rules.hole_clearance-ARC_ERR,dict(kind="hole")))
        for gap,tree in self._groups(net,layer):
            idx=tree.nearest(spine)
            if idx is not None:
                g=tree.geometries[idx]
                margins.append((g.distance(spine)-gap,self.obstacles[id(g)]))
        for other,g,radius in self.added[layer]:
            if net!=other:
                gap=max(_clearance(b,net),_clearance(b,other))
                margins.append((g.distance(spine)-gap-radius,dict(kind="new copper",net=other)))
        if not margins:
            return None,None
        radius,obstacle=min(margins,key=lambda r:r[0])
        return max(0.,2*radius),obstacle

    def screened(self,t,scale):
        room,obstacle=self.room(t)
        info=dict(centered_limit_mm=room,blocker=obstacle)
        if t.locked or t.mid or t.start==t.end or t.width<=0:
            return dict(info,unavailable="locked, arc or degenerate")
        # Stay inside the estimated bound by two 1 nm editor units.
        possible=t.width*scale if room is None else min(t.width*scale,room-2e-6)
        width=math.floor(possible*1e6+1e-8)/1e6
        if width<=t.width or width<self.snapshot.board.rules.track_min:
            return dict(info,unavailable="no centered expansion")
        result=_screen(self.snapshot,t,width,self.clearances)
        if isinstance(result,str):
            return dict(info,unavailable=result)
        return dict(info,width_mm=width,**result)


def _evidence(snapshot, net, base, space, state):
    if any("error" in a for a in base["attribution"].values()):
        return [],"incomplete attribution"
    lookup={_key(t):t for layer in base["attribution"]
            for t,_ in snapshot._strokes.get((net,layer),())}
    tracks=[]
    for layer,a in base["attribution"].items():
        for row in a["tracks"]:
            mid=tuple(row["mid_mm"]) if row["mid_mm"] else None
            t=lookup[row["uuid"],layer,tuple(row["start_mm"]),mid,tuple(row["end_mm"]),row["width_mm"]]
            length=sh.LineString(track_coords(t)).length
            current=[s["current_A"] for s in row.get("sections",())]
            trial=space.screened(t,2.) if state=="review" else dict(unavailable=state)
            info=dict(uuid=t.uuid,start_mm=t.start,end_mm=t.end,width_mm=t.width,layer=t.layer,
                      arc_mid_mm=t.mid,locked=t.locked,length_mm=length,trial=trial,
                      exclusive_loss_W=row["exclusive_loss_W"],
                      loss_fraction=row["exclusive_loss_W"]/base["loss_W"] if base["loss_W"] else None,
                      section_status=row.get("section_status","not sampled"),
                      signed_A_range=[min(current),max(current)] if current else None)
            if t.width>0:
                info["isolated_mohm_per_mm"]=1e3*RHO_CU_OHM_MM/(t.width*snapshot.thickness[t.layer])
            tracks.append((info,t))
    return sorted(tracks,key=lambda p:-p[0]["exclusive_loss_W"]),None


def _experiment(snapshot, net, base, track, width, film):
    h=base["pitch_mm"]
    def test(p):
        return snapshot.solve(net,base["injection_A"],pitch=p,film=film,_widen=(track,width))
    after=test(h)
    trial=_change(base,after)
    if "error" in trial:
        return trial
    fine=test(h/2)
    before=base.get("refinement")
    if before is None:
        before=snapshot.solve(net,base["injection_A"],pitch=h/2,film=film)
    trial["refined"]=_change(before,fine)
    trial["loss_direction"]=_direction(dict(base,refinement=before),trial)
    if "error" not in trial["refined"]:
        trial["nodes"]=[[base["nodes"],before["nodes"]],[after["nodes"],fine["nodes"]]]
        trial["reversal"]=[k for k in ("delta_W","delta_V","delta_K") if k in trial and
                           trial[k]*trial["refined"][k]<0]
        if any(a==b for a,b in trial["nodes"]):
            trial["loss_direction"]="unresolved_repeated_mesh"
    return trial


def analyze(snapshot, report, *, fixed=(), compact=(), experiments=0, film=None):
    """Use one load distribution per net. Screen every stroke, solve in round-robin order."""
    results=report["results"]
    policy(snapshot,results,fixed,compact)
    if type(experiments) is not int or experiments<0:
        raise ValueError("expected nonnegative experiment count")
    locked=_match(snapshot,report)
    assumptions=report["assumptions"]["effective_film_W_m2K"]
    if film is not None and film!=assumptions:
        raise ValueError("film must match the report")
    film=assumptions
    space=Space(snapshot)
    nets={}
    queue=[]
    for net,base in sorted(results.items(),key=lambda p:-p[1].get("loss_W",0)):
        state=("preserve" if net in fixed else "locked" if net in locked else
               "keep compact" if net in compact else "review")
        target=nets[net]=dict(policy=state)
        if "error" in base or "attribution" not in base:
            target["unavailable"]=base.get("error","requires track attribution")
            continue
        amps=math.fsum(a for a in base["injection_A"].values() if a>0)
        via=math.fsum(v[4] for v in base["vias"])
        target.update(injected_A=amps,loss_W=base["loss_W"],drop_V=base["drop_V"],
                      worst_sink=base["worst_sink"],via_loss_W=via,
                      distribution_mohm=1e3*base["loss_W"]/amps**2)
        if base["vias"]:
            target["largest_via_section"]=max(base["vias"],key=lambda v:v[4])
        rows,error=_evidence(snapshot,net,base,space,state)
        if error:
            target["unavailable"]=error
            continue
        target["shared_or_pour_W"]=math.fsum(a["shared_or_pour_W"] for a in base["attribution"].values())
        target["tracks"]=[r for r,t in rows]
        eligible=[(r,t) for r,t in rows if r["trial"].get("width_mm")
                  and resolved_weight(r["exclusive_loss_W"],base["loss_W"])]
        queue.extend((i,-r["exclusive_loss_W"],net,r,t) for i,(r,t) in enumerate(eligible))
    tested=0
    for _,_,net,r,t in sorted(queue,key=lambda p:p[:3])[:experiments]:
        trial=r["trial"]
        try:
            trial["measured"]=_experiment(snapshot,net,results[net],t,trial["width_mm"],film)
        except (ArithmeticError,ValueError,sh.errors.GEOSException) as exc:
            trial["measured"]=dict(error=str(exc))
        tested+=1
    return dict(nets=nets,experiments=tested,eligible=len(queue),
                interpretation=[
                    "At fixed current, an isolated trace has R proportional to length / (width × thickness), loss I²R.",
                    "distribution_mohm = 1000 × loss_W / injected_A² for this fixed load split.",
                    "signed_A_range samples transverse cuts along a stroke, positive from start to end. Missing is unknown.",
                    "Exclusive loss excludes overlaps and pours. Width trials vary one track at a time with fixed fills.",
                    "Honor RF, feedback and intentional necks. Check switching copper area, return cuts, refill and DRC."
                ])


def centered(snapshot, report, *, fixed=(), compact=(), scale=2.):
    """Joint width request for a CAD editor. Require full, unique track identities."""
    policy(snapshot,report["results"],fixed,compact)
    locked=_match(snapshot,report)
    if type(scale) not in (int,float) or not math.isfinite(scale) or scale<=1:
        raise ValueError("growth factor must exceed one")
    reserved=set(fixed)|set(compact)|locked
    ids=Counter(t.uuid for t in snapshot.board.tracks)
    space=Space(snapshot)
    work=[]
    for net,row in report["results"].items():
        if net in reserved or "error" in row or "attribution" not in row:
            continue
        work.extend((w,t) for w,t in _ranked(snapshot,row,net)
                    if w>0 and t.uuid and ids[t.uuid]==1)
    widths={}
    for _,t in sorted(work,key=lambda wt:-wt[0]):
        choice=space.screened(t,scale)
        if "width_mm" in choice:
            width=choice["width_mm"]
            widths[t.uuid]=width
            space.added[t.layer].append((t.net,sh.LineString(track_coords(t)),width/2))
    return widths
