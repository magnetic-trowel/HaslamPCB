# SPDX-License-Identifier: GPL-3.0-or-later
"""Optional thermal spreading experiment for an already-routed board.

Insert positive thermal conductances into an unchanged coarse mesh. This
prioritizes locations before drilling. It never certifies the resulting
metal. Refill and recompute all declared physics on the actual edit.
"""
from collections import defaultdict
from math import isclose

import numpy as np
import shapely as sh
from scipy.sparse.linalg import splu

from haslam.board.model import Via
from haslam.materials import K_CU, barrel_area_mm2
from . import access_guard, commutate, copper_channels, copper_transfer, distribute, edit_screen, heat, heat_mesh
from .stage import protected_zone_conflicts
from .summary import digest
from .copper_reuse import ContactScreen
from .probe import _clearance


def _loads(snapshot, report):
    """Assemble the same steady nominal case as heat.analyze, including RMS heat."""
    checks = report.get("checks",{})
    row = checks.get("heat",{}).get("board")
    if not row or "error" in row:
        raise ValueError("need a solved board heat case")
    spec = row["assumptions"]["input"]
    films = heat.validate(spec)
    pitch = row["pitch_mm"]
    step = row.get("thermal_grid",{}).get("step_mm",pitch)
    mesh = heat_mesh.Mesh(snapshot,*heat_mesh.geometry(snapshot),step,films,
                          shift=bool(row.get("mesh_recovery")))
    if mesh.hash!=row["mesh_sha256"]:
        raise ValueError("changed heat mesh")
    heat.contacts(snapshot,mesh,spec)
    for net,state in report["results"].items():
        if "injection_A" not in state:
            raise ValueError("unresolved mean current on "+net)
        field = snapshot.solve(net,state["injection_A"],pitch=pitch,field=True)
        heat.transport(mesh,[field],state["loss_W"])
    heat.switching(snapshot,mesh,checks.get("switching"),pitch,fine=False)
    factor = splu(mesh.matrix)
    theta,data = mesh.solve(factor=factor)
    if not all(isclose(data[k],row[k],rel_tol=1.e-6,abs_tol=1.e-10) for k in ("board_W","peak_rise_K")):
        raise ValueError("source power or temperature mismatch")
    return mesh,theta,factor


def _sites(s, mesh, theta, rails):
    """Both face lands fit inside existing copper. Do not displace a foreign pour."""
    rules = s.board.rules
    margin = max(2.e-6,rules.max_error)
    faces = mesh.layers[0],mesh.layers[-1]
    steps = np.diff([s.z[l] for l in mesh.layers])
    if not (steps>0).all():
        raise ValueError("unknown conductor spacing")
    # d(P^T T)/dg = -(Ttop - Tbottom)^2 for a two-layer incremental link.
    # Include every layer pair for a filled stack of thermal sheet nodes.
    slopes = np.sum(np.diff(theta,axis=0)**2/steps[:,None],axis=0)
    xy = np.concatenate((mesh.pts,mesh.pts[mesh.ix].mean(axis=1)))
    proxy = np.concatenate((slopes,slopes[mesh.ix].mean(axis=1)))
    sites = []
    for net in sorted(rails):
        style = copper_transfer._style(s,net)
        if not style or _clearance(s.board,net)<=0:
            continue
        size,drill = style
        if not size>drill>0:
            continue
        overlap = [heat_mesh.merge(g for n,g,_ in s._shapes.get(l,()) if n==net) for l in faces]
        interior = overlap[0].intersection(overlap[1]).buffer(-size/2-margin)
        if interior.is_empty:
            continue
        sh.prepare(interior)
        ids = np.flatnonzero(sh.contains_xy(interior,*xy.T))
        k = K_CU*barrel_area_mm2(drill)*1.e-3
        for i in ids:
            if proxy[i]<=0:
                continue
            x,y = np.round(xy[i],6).tolist()
            sites.append((-proxy[i]*k,net,x,y,size,drill))
    screen = ContactScreen(s)
    for _,net,x,y,size,drill in sorted(sites):
        via = Via("",net,x,y,size,drill,list(mesh.layers))
        if not set(faces).issubset(screen.contacts(via) or ()):
            continue
        yield dict(net=net,at=[x,y],size=size,drill=drill,layers=list(faces))


def _link(s, mesh, via):
    """Average temperatures over the finite annulus on every laminate level."""
    p = sh.Point(via["at"])
    weights = mesh.land([p.buffer(via["size"]/2).difference(p.buffer(via["drill"]/2))])
    weights /= weights.sum()
    count = len(mesh.layers)-1
    edge = np.zeros((count,*mesh.power.shape))
    for i in range(count):
        edge[i,i] = weights
        edge[i,i+1] = -weights
    length_mm = np.diff([s.z[l] for l in mesh.layers])
    resistance = length_mm/(1.e-3*K_CU*barrel_area_mm2(via["drill"]))
    return edge.reshape(count,-1).T, resistance


def _update(theta, edge, response, resistance):
    """Finite via update by Woodbury, including the board's spreading resistance."""
    schur = np.diag(resistance)+edge.T @ response
    return theta-response @ np.linalg.solve(schur,edge.T @ theta)


def _design(snapshot, report, rails, budget, drills):
    mesh,theta,factor = _loads(snapshot,report)
    original = theta.ravel()
    power = mesh.power.ravel()
    offered = []
    legal = dict(editable=rails)
    for via in _sites(snapshot,mesh,theta,rails):
        x,y = via["at"]
        # Cover independent sites before trying near-identical coordinates.
        if any((x-w["at"][0])**2+(y-w["at"][1])**2 < ((via["size"]+w["size"])/2)**2
               for w,*_ in offered):
            continue
        check = edit_screen.evaluate(snapshot,dict(geometry=dict(vias=[via])),**legal)
        if check["conflict_count"] or check["displaced_fill_candidates"]:
            continue
        edge,r = _link(snapshot,mesh,via)
        offered.append((via,edge,factor.solve(edge),r))
        if len(offered)==budget:
            break
    if not offered:
        raise ValueError("no paired face metal with legal drill access")
    state = original
    chosen = []
    edit = None
    for _ in range(drills):
        best = (state.max(),power @ state)
        found = None
        for i,row in enumerate(offered):
            if i in chosen:
                continue
            group = [offered[j] for j in chosen]+[row]
            vias,edge,response,resistance = zip(*group)
            proposal = dict(geometry=dict(vias=list(vias)))
            check = edit_screen.evaluate(snapshot,proposal,**legal)
            if check["conflict_count"] or check["displaced_fill_candidates"]:
                continue
            after = _update(original,np.hstack(edge),np.hstack(response),np.concatenate(resistance))
            # Keep physically passive, lower-peak trials with reduced thermal compliance.
            peak,weighted = float(after.max()),float(power @ after)
            if (np.isfinite(after).all() and after.min()>=0 and weighted<power @ state and
                    peak<state.max() and (peak,weighted)<best):
                best = peak,weighted
                found = i,after,proposal,check
        if found is None:
            break
        i,state,edit,preview = found
        chosen.append(i)
    if not edit:
        raise ValueError("no lower predicted nominal peak")
    return dict(edit=edit,sites_tested=len(offered),advisories=preview["advisories"],
                peak_rise_K=[float(original.max()),float(state.max())],
                mean_source_rise_K=[float(power @ v/power.sum()) for v in (original,state)],
                board_W=float(power.sum()))


def _gradient(mesh,theta):
    """Integrate |grad(T)|² by triangle, in K². Shape ranking only."""
    tri = mesh.pts[mesh.ix]
    edge = np.roll(tri,1,axis=1)-np.roll(tri,-1,axis=1)
    flux = np.einsum("ij,ijk->ik",theta[mesh.ix],edge)
    return np.einsum("ij,ij->i",flux,flux)/(4*mesh.area)


def _fin(snapshot, report, rails):
    """Grow on the warm side of the film-weighted mean temperature contour."""
    mesh,theta,_ = _loads(snapshot,report)
    board = report["checks"]["heat"]["board"]
    spec = board["assumptions"]["input"]
    contacts = sorted((ref for ref,p in spec["part_W"].items() if p>0),
                      key=lambda ref:(-board["contact_rise_K"][ref],ref))
    if not contacts:
        raise ValueError("no declared heat terminals for a fin")
    room = distribute._Room(snapshot,())
    reserve = commutate._relief_regions(snapshot) if snapshot.saved.layers else {}
    contour = {}
    mean = float(mesh.power.sum()/mesh.sink.sum())
    def warm(layer):
        if layer not in contour:
            field = theta[mesh.layers.index(layer)]
            hot = field[mesh.ix].mean(axis=1)>mean
            mass = sh.coverage_union_all(mesh.faces[hot])
            area = sh.make_valid(mass).simplify(board["pitch_mm"]/2)
            blocked = [g for _,g in reserve.get(layer,())]
            if blocked:
                area = area.difference(sh.union_all(blocked))
            contour[layer] = area,_gradient(mesh,field)
        return contour[layer]

    for ref in contacts:
        selection = spec.get("contacts",{}).get(ref)
        plans = []
        for net in sorted(rails):
            if _clearance(snapshot.board,net)<=0:
                continue
            pads = snapshot.pads.get(net,())
            for layer in (mesh.layers[0],mesh.layers[-1]):
                source = [g for pos,g,layers in pads if pos.rpartition(".")[0]==ref and layer in layers
                          and (not selection or selection.get(pos.rpartition(".")[2],0)>0)]
                if not source:
                    continue
                land = heat_mesh.merge(source)
                desired,gradient = warm(layer)
                clear = room.free(net,layer,desired,{},False)
                if not clear:
                    continue
                free,own,_ = clear
                for part in distribute._areas(free):
                    if not part.intersection(land).area:
                        continue
                    pieces = list(copper_channels._parts(part,own,room.tol))
                    if not pieces:
                        continue
                    union = heat_mesh.merge(pieces)
                    attached = [p for p in distribute._areas(union) if p.intersection(land).area]
                    shape = heat_mesh.merge(attached)
                    added = shape.difference(own)
                    if not added.area:
                        continue
                    ids = mesh.index.query(added,predicate="intersects")
                    area = sh.area(sh.intersection(mesh.faces[ids],added))
                    weight = float((area/mesh.area[ids]) @ gradient[ids])*snapshot.thickness[layer]
                    if not weight>0:
                        continue
                    pours=[dict(net=net,layer=layer,
                                ring=[list(x) for x in g.exterior.coords[:-1]])
                           for g in pieces if shape.covers(g.representative_point())]
                    if not pours:
                        continue
                    proposal = dict(geometry=dict(pours=pours))
                    check = edit_screen.evaluate(snapshot,proposal,editable=rails)
                    if check["conflict_count"] or check["displaced_fill_candidates"]:
                        continue
                    plans.append((weight,dict(edit=proposal,source_contact=ref,
                        mean_rise_K=mean,board_W=float(mesh.power.sum()),
                        nominal_added_mm2=float(added.area),advisories=check["advisories"])))
        if plans:
            return dict(max(plans,key=lambda item:item[0])[1],sites_tested=len(plans))
    raise ValueError("no unblocked source contact and printable warm expansion")


def _roles(report, policy):
    roles = defaultdict(set)
    checks = report.get("checks",{})
    for n in policy.get("compact_nets",()):
        roles[n].add("compact")
    for n in policy.get("preserve_nets",()):
        roles[n].add("preserve")
    for case in checks.get("loops",{}).values():
        for kind in ("drive","receiver"):
            for leg in case.get(kind,{}).get("legs",()):
                roles[leg["net"]].add(kind)
    for row in checks.get("sense",{}).values():
        if "net" in row:
            roles[row["net"]].add("sense")
    for n,obs in checks.get("switching",{}).items():
        roles[n].add("switching")
        q=obs.get("request",{}).get("observations") or {}
        for key in ("victims","followers"):
            for other in q.get(key,()):
                roles[other].add(key)
    for n,row in checks.get("returns",{}).items():
        roles[n].add("signal")
        if "reference" in row:
            roles[row["reference"]].add("return")
    return roles


def _exposure(s, report, plan, policy):
    """Same-layer edge spacing plus adjacent-face overlap of the *addition*."""
    from .fills import drill_mask
    pours=plan["edit"]["geometry"]["pours"]
    (net,layer), = {(p["net"],p["layer"]) for p in pours}
    roles=_roles(report,policy)
    stack=s.board.stackup
    clip=drill_mask(s)
    own=heat_mesh.merge(g for n,g,_ in s._shapes.get(layer,()) if n==net)
    new=clip(layer,heat_mesh.merge(sh.Polygon(p["ring"]) for p in pours).difference(own))
    closest={}
    for n,g,_ in s._shapes.get(layer,()):
        if n==net:
            continue
        gap=float(new.distance(g))
        if n not in closest or gap<closest[n]:
            closest[n]=gap
    facing=defaultdict(list)
    i=stack.copper.index(layer)
    for j in (i-1,i+1):
        if not 0<=j<len(stack.copper):
            continue
        other=stack.copper[j]
        k=min(i,j)
        gap,er=stack.gaps[k],stack.er[k]
        near=defaultdict(list)
        for n,g,_ in s._shapes.get(other,()):
            if n!=net and new.intersects(g):
                near[n].append(g)
        for n,items in near.items():
            a=float(new.intersection(clip(other,heat_mesh.merge(items))).area)
            if a:
                cap=.0088541878128*a*er/gap if gap and gap>0 and er and er>=1 else None
                facing[n].append(dict(layer=other,mm2=a,plate_pF=cap))
    selected=sorted(closest,key=lambda n:(closest[n],n))[:3]
    observed=set(facing)|set(closest).intersection(roles)|set(selected)
    rows=[]
    for n in sorted(observed,key=lambda n:(not roles.get(n),-sum(v["mm2"] for v in facing[n]),closest.get(n,np.inf),n)):
        rows.append(dict(net=n,roles=sorted(roles[n]),same_layer_gap_mm=closest.get(n),opposite=facing[n],
                         contacts=sorted({p for p,_,_ in s.pads.get(n,())})[:4]))
    recheck=[]
    for case,loop in report.get("checks",{}).get("loops",{}).items():
        for kind in ("drive","receiver"):
            if any(leg["net"]==net for leg in loop.get(kind,{}).get("legs",())):
                recheck.append(dict(loop=case,leg=kind))
    return dict(net=net,layer=layer,source_roles=sorted(roles[net]),added_mm2=float(new.area),
                changed_paths=recheck,
                nearest=selected,matched=rows,
                scope="Nearest same-face conductors, declared roles and all newly facing other nets. "
                      "Geometric plate estimates omit fringing and shielding. Unknown clock, sensor "
                      "and impedance roles need schematic review. Air clearance, creepage, contamination "
                      "and coating requirements need separate checks. Re-solve drive and victim fields.")


def spread(snapshot, report, *, budget=8, drills=2, policy=None, mode="fin"):
    """One opt-in hypothesis. Limits bound work, never a fabrication target."""
    if type(budget) is not int or type(drills) is not int or not 0<drills<=budget:
        raise ValueError("expected positive trial budget and drill count <= budget")
    if report.get("board_sha256")!=snapshot.saved.board_sha256:
        raise ValueError("wrong report for this board")
    if mode not in ("via","fin"):
        raise ValueError("expected via or fin")
    if report.get("fill_inputs_sha256")!=digest(snapshot.saved.inputs):
        raise ValueError("changed project settings")
    request = access_guard.bound_intent(report)
    snapshot = access_guard.constrained(snapshot,access_guard.regions(request))
    declared = report.get("assist",{}).get("policy",{})
    if policy is None:
        policy = declared
    b = snapshot.board
    locked = {x.net for group in (b.tracks,b.vias,b.zones) for x in group if x.locked}
    active = set(report.get("results",{}))-locked
    protected = set()
    for p in (policy,declared or policy):
        if p.get("checks_sha256")!=report.get("checks_sha256"):
            raise ValueError("different checks")
        protected.update(p.get("preserve_nets",()))
        active &= set(p.get("editable_nets",()))
        active -= set(p.get("preserve_nets",())) | set(p.get("compact_nets",()))
    out = dict(schema="haslam.review.spreading/1",board_sha256=report["board_sha256"],
               retain_input=True,budget=budget,
               scope="Nominal fixed heat on the coarse mesh only. Via barrels model finite "
                     "annular thermal links through every sheet. Drilled void, new pad copper, "
                     "electrical redistribution and soldering are unpriced. Refill, check DRC, "
                     "drill access, continuity and remeasure all axes on the actual board.")
    out["mode"] = mode
    if mode=="fin":
        out["scope"] = ("Steady board heat. Candidate fill touches a heated contact and follows a warm "
                        "region. Nominal added area before refill. Temperature gradients prioritize sites, "
                        "with no prediction of Kelvin gain. Recheck solder balance, native DRC, actual fills, "
                        "receiver pickup, switching charge and shared returns on the resulting board.")
    if report.get("intent_conflicts") or "all" in report.get("assist",{}).get("skipped",{}):
        return dict(out,unavailable="resolve existing board or part constraints first")
    if not active or b.rules.dru_rejected or snapshot.saved.teardrops:
        return dict(out,unavailable="need eligible noncompact nets and supported fabrication rules")
    try:
        plan = (_design(snapshot,report,active,budget,drills) if mode=="via"
                else _fin(snapshot,report,active))
        if protected_zone_conflicts(snapshot,plan["edit"],protected):
            raise ValueError("protected fill may change")
        if mode=="fin":
            plan["exposure"] = exposure = _exposure(snapshot,report,plan,policy)
            plan["verify"] = dict(changed_driver=exposure["net"],
                neighbors=[r["net"] for r in exposure["matched"]],
                method="Compare both copies. Include the changed rail as an electric source even "
                       "when outside the original drive loop. Report charge per volt until the "
                       "rail waveform and victim termination are known.")
            if exposure["changed_paths"]:
                plan["field_warning"] = ("Changes a declared loop conductor. Lower resistance can increase "
                                         "pickup, loop area and heat at other terminals. Recheck signed "
                                         "mutual coupling, shared return and contact temperatures.")
        return dict(out,**plan)
    except (ValueError,ArithmeticError,sh.errors.GEOSException,RuntimeError,np.linalg.LinAlgError) as exc:
        return dict(out,unavailable=str(exc))
