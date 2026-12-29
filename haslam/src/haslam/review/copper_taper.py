# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Additive current spreading on ordinary outer-face nets.

The projection supplies *signed* terminal currents per face, including
barrels. A constant current density minimizes the loss of parallel uniform
ribbons at fixed copper volume. Use it to size a search, then solve the
actual clipped shapes. A new shunt changes every current in the network.
"""
from collections import defaultdict
import math

import numpy as np
import shapely as sh

from haslam.materials import RHO_CU_OHM_MM
from . import (commutate, copper_channels, copper_ports, copper_reflow,
               copper_transfer, crowding, distribute)
from .probe import _clearance
from .summary import digest

SOURCE = "contact-taper"
_ERROR = (ArithmeticError, ValueError, sh.errors.GEOSException)


def _probes(report, loads):
    """Keep a signed common leg separate from magnetic and electric pickup."""
    ports, values = {}, {}
    checks = report.get("checks", {})
    for name, q in checks.get("sense", {}).items():
        if "error" in q or "sense_V" not in q:
            raise ValueError("resolve the sense measurement on "+name)
        key = "sense_V/"+name
        net = q["net"]
        ports[key] = {net:(loads[net], q["positive"], q["negative"])}
        values[key] = q["sense_V"]
    for name, q in checks.get("loops", {}).items():
        if "error" in q or q.get("unverified_links"):
            raise ValueError("resolve the loop contacts on "+name)
        shared = copper_ports._ports(q)
        if shared:
            key = "shared_ohm/"+name
            ports[key] = shared
            values[key] = q["shared_ohm"]
    return ports, values


def _plan(s, n, drive, ports, pitch):
    """Recover the electrode flux and reciprocal fields from one common mesh."""
    mesh = None
    cache = {}

    def project(load):
        nonlocal mesh
        key = tuple(sorted(load.items()))
        if key not in cache:
            r = s.solve(n, load, pitch=pitch, _closed=True, _projection=True)
            if "error" in r:
                raise ValueError(n+" "+str(r["error"]))
            _, assembly, y = r["projection"]
            if mesh is not None and assembly is not mesh:
                # The bounded mesh cache may evict an assembly. Reuse a
                # reconstructed grid only when every index and vertex agrees.
                if (assembly[:2]!=mesh[:2] or assembly[3]!=mesh[3] or
                    len(assembly[2])!=len(mesh[2]) or
                    any(a[5]!=b[5] or not np.array_equal(a[0],b[0]) or
                        not np.array_equal(a[4],b[4]) for a,b in zip(assembly[2],mesh[2]))):
                    raise ValueError(n+" needs the same mesh for source and receiver")
            mesh = assembly
            cache[key] = y*math.fsum(a for a in load.values() if a>0), r.get("dc_one_ports", ())
        return cache[key]

    u, _ = project(drive)
    nodes, size, blocks, barrels, *_ = mesh
    protected = np.zeros(size, dtype=bool)
    matrix = None
    fields = {}
    for name, legs in ports.items():
        if n not in legs:
            continue
        source, x, y = legs[n]
        a, witnesses = project(source)
        b, _ = project({x:1., y:-1.})
        fields[name] = a, b
        # Include the full unloaded electrode, not just the adjacent trace.
        # A second contact on its far side would bypass the original tap.
        for k in (x,y):
            if not source.get(k):
                protected[nodes[k]] = True
        pins = {nodes[k] for keys,_,_ in witnesses if x in keys or y in keys for k in keys}
        if pins:
            from haslam.physics.copper_sheet import _one_ports
            if matrix is None:
                matrix = copper_transfer._matrix(mesh)
            owners = _one_ports(matrix,len(nodes),{nodes[k] for k,v in source.items() if v})
            if owners is None or any(owners[k]<0 for k in pins):
                raise ValueError(n+" lacks a stable one-port witness")
            protected |= np.isin(owners,[owners[k] for k in pins])

    contacts = defaultdict(list)
    for key,g,layers in s.pads[n]:
        if key in nodes:
            for layer in layers:
                contacts[layer,nodes[key]].append(g)
    vias = [v for v in s.board.vias if v.net==n]
    for k,i in nodes.items():
        if isinstance(k,tuple) and len(k)==2:
            index,layer = k
            v = vias[index]
            contacts[layer,i].append(sh.Point(v.x,v.y).buffer(v.size/2))

    faces = {}
    loss = burden = 0.
    for ix, K, area, grad, tri, layer, t, _ in blocks:
        local = u[ix] - u[ix[:,:1]]
        vector = -np.einsum("ni,nij->nj",local,grad)/RHO_CU_OHM_MM
        norm2 = (vector**2).sum(axis=1)
        watts = area*norm2*t*RHO_CU_OHM_MM
        loss += float(watts.sum())
        burden += float(watts@norm2)
        j = np.sqrt(norm2)
        if layer not in ("F.Cu","B.Cu") or not np.any(j):
            continue
        hold = protected[ix].any(axis=1)
        reciprocal = {}
        for key,(a,b) in fields.items():
            va = a[ix]-a[ix[:,:1]]
            vb = b[ix]-b[ix[:,:1]]
            reciprocal[key] = np.einsum("ij,ijk,ik->i", va, K, vb)
            hold |= np.all(va==0.,axis=1) & np.any(vb!=0.,axis=1)
        rows,cols = np.nonzero(ix<len(nodes))
        ids = ix[rows,cols]
        amps = np.einsum("ni,ni->n", K[rows,cols], local[rows])*(t/RHO_CU_OHM_MM)
        current = np.bincount(ids, weights=amps, minlength=len(nodes))
        pads = {i:sh.union_all(contacts[layer,i]) for i in np.unique(ids) if contacts[layer,i]}
        blocked = [g for (l,i),gs in contacts.items() if l==layer and protected[i] for g in gs]
        faces[layer] = dict(tri=tri, j=j, area=area, t=t, pads=pads, current=current,
                            blocked=blocked, hold=hold, reciprocal=reciprocal)
    for a,b,section,length,*_ in barrels:
        amp = (u[a]-u[b])*section/(RHO_CU_OHM_MM*length)
        watts = amp*amp*RHO_CU_OHM_MM*length/section
        loss += watts
        burden += watts*(amp/section)**2
    return u, fields, faces, (loss, burden)


def _paths(face, u, fields, target, values, quiet):
    """Prioritize useful voltage drops, accounting for each ampere once.

    Adding a conductance between i,j alters a transfer by a positive
    factor times -ΔV_source ΔV_receiver. In the quiet search, favor
    paths pointing toward zero. This is a direction, not a guarantee.
    """
    I = face["current"].copy()
    pads = face["pads"]
    capacity = target*face["t"]
    live = [i for i in pads if abs(I[i])>=distribute._ZONE_WEB*capacity]
    sources, sinks = [i for i in live if I[i]>0], [i for i in live if I[i]<0]
    def adverse(i,j):
        for name,(a,b) in fields.items():
            change = (a[i]-a[j])*(b[i]-b[j])
            if values[name]*change<0 or (values[name]==0 and change!=0):
                return True
        return False
    pairs = sorted((-min(I[i],-I[j])*abs(u[i]-u[j]), i,j) for i in sources for j in sinks
                   if not quiet or not adverse(i,j))
    for _,i,j in pairs:
        amps = min(I[i],-I[j])
        if amps<distribute._ZONE_WEB*capacity:
            continue
        I[i] -= amps
        I[j] += amps
        radius = amps/(2*capacity)
        discs = [p.centroid.buffer(max(radius,math.sqrt(p.area/math.pi)),quad_segs=6)
                 for p in (pads[i],pads[j])]
        yield sh.union_all(discs).convex_hull


def _shape(face, u, fields, target, values, quiet, margin):
    shapes = list(_paths(face,u,fields,target,values,quiet))
    for i,g in face["pads"].items():
        radius = abs(face["current"][i])/(2*face["t"]*target)
        if radius>=distribute._ZONE_WEB/2:
            shapes.append(g.buffer(radius,quad_segs=6))
    high = face["j"]>target
    if high.any():
        # Additional area at this trial density with currents held fixed.
        # Use Steiner's convex offset as a width estimate, never as a score.
        excess = face["area"][high]@(face["j"][high]/target-1)
        hot = sh.coverage_union_all(sh.polygons(face["tri"][high]))
        if not hot.is_valid:
            hot = sh.make_valid(hot)
        w = 2*excess/(math.sqrt(hot.length**2+4*math.pi*excess)+hot.length)
        if w>=distribute._ZONE_WEB/2:
            shapes.append(hot.buffer(w,quad_segs=4).simplify(margin))
    return sh.union_all(shapes)


def _guard(face, values, quiet, gap):
    hold = face["hold"].copy()
    if quiet:
        for k,x in face["reciprocal"].items():
            hold |= values[k]*x<0
    fixed = list(face["blocked"])
    if hold.any():
        shape = sh.coverage_union_all(sh.polygons(face["tri"][hold]))
        fixed.append(sh.make_valid(shape))
    return [sh.union_all(fixed).buffer(gap,quad_segs=6)] if fixed else []

def _draw(s, plans, prices, values, target, quiet):
    """Same-face shunts only. Treat existing foreign planes as obstacles."""
    relief = commutate._relief_regions(s) if s.saved.layers else {}
    gap = {n:_clearance(s.board,n) for n in set(s.board.nets)|set(plans)|{""}}
    web = distribute._ZONE_WEB
    margin = max(web/32,s.board.rules.max_error)
    claims = defaultdict(dict)
    pours = []
    def rank(n):
        return not (quiet and plans[n][1]), -prices[n], n
    for n in sorted(plans,key=rank):
        u, fields, faces, _ = plans[n]
        for layer, face in faces.items():
            desired = _shape(face,u,fields,target,values,quiet,margin)
            if desired.is_empty:
                continue
            held = [g for _,g in relief.get(layer,())]
            held.extend(face["quiet"] if quiet else face["reserve"])
            free, own = copper_channels._aperture(s,n,layer,desired,held,{},claims[layer],gap,margin)
            parts = list(copper_channels._parts(free,own,margin))
            if not parts:
                continue
            claims[layer][n] = sh.union_all(parts)
            for piece in distribute._zone_parts(claims[layer][n])[0]:
                pours.append(dict(net=n,layer=layer,board_clearance=True,
                                  ring=[list(x) for x in piece.exterior.coords[:-1]]))
    if not pours:
        raise ValueError("no printable additions in the open apertures")
    return dict(geometry=dict(pours=pours))


def _anchors(rows, ports):
    """Identity of unloaded observed DC branches, independent of voltage."""
    result = {}
    for key, legs in ports.items():
        if not key.startswith("sense_V/"):
            continue
        for n,(_,x,y) in legs.items():
            for witness in rows[n].get("dc_one_ports",()):
                if {x,y}.intersection(witness["unloaded_pads"]):
                    result.setdefault(key,[]).append(witness)
    return result


def _combine(snapshot, parent, request, editable, plans):
    """Keep power-side reinforcements outside the tap's entire support.

    A via and its access tracks are one proposal. If a reservation cuts
    through either or a widened landing, omit those additions on that net.
    Existing tracks and drills are never removed.
    """
    from copy import deepcopy
    from . import reinforce, stage
    source = deepcopy(parent["edit"])
    widths = stage._widths(snapshot.board,source,editable)
    source.pop("tracks",None)
    source.pop("width",None)
    g = source.setdefault("geometry",{})
    held = {}
    for n,(_,fields,faces,_) in plans.items():
        if fields:
            for layer,face in faces.items():
                if face["reserve"]:
                    held[n,layer] = face["reserve"][0]
    omitted = set()
    for t in snapshot.board.tracks:
        if t.uuid not in widths:
            continue
        guard = held.get((t.net,t.layer))
        if guard is not None and guard.distance(reinforce._reserve(t))<=(widths[t.uuid]-t.width)/2:
            omitted.add(t.net)
        else:
            source.setdefault("tracks",{})[t.uuid] = widths[t.uuid]
    for v in g.get("vias",()):
        for layer in snapshot.z:
            guard = held.get((v["net"],layer))
            if guard is not None and guard.distance(sh.Point(v["at"]))<=v["size"]/2:
                omitted.add(v["net"])
    for t in g.get("tracks",()):
        guard = held.get((t["net"],t["layer"]))
        if guard is not None and guard.distance(sh.LineString([t["start"],t["end"]]))<=t["width"]/2:
            omitted.add(t["net"])
    for key in ("tracks","vias"):
        g[key] = [x for x in g.get(key,()) if x["net"] not in omitted]
    copper_ports._subtract(g,held)

    # Merge overlapping pours once, retaining the stricter original gap.
    zones = defaultdict(list)
    defaults = set()
    for z in g["pours"]+request["geometry"]["pours"]:
        key = z["net"],z["layer"]
        zones[key].append(sh.Polygon(z["ring"]))
        if not z.get("board_clearance"):
            defaults.add(key)
    g["pours"] = []
    for (n,layer),pieces in zones.items():
        for patch in distribute._zone_parts(sh.union_all(pieces))[0]:
            z = dict(net=n,layer=layer,ring=[list(x) for x in patch.exterior.coords[:-1]])
            if (n,layer) not in defaults or _clearance(snapshot.board,n)>distribute._ZONE_GAP:
                z["board_clearance"] = True
            g["pours"].append(z)
    return source


def _boundaries(snapshot, report):
    """Union of supported contact variations on measured nets.

    Reserve local spreading room out to the greatest observed boundary
    displacement. This is one search radius, never an assembly tolerance.
    """
    from .contacts import prepare
    checks = report["checks"]
    probes = {p["net"] for p in checks["sense"].values()}
    cases, guards = {}, defaultdict(list)
    for name,study in checks.get("contacts",{}).items():
        case = cases[name] = dict(source=study.get("source"))
        if study.get("error") or not study.get("assumed_pads"):
            case["error"] = study.get("error") or "missing declared contact patches"
            continue
        try:
            alt,details,nets = prepare(snapshot,study["assumed_pads"])
            spans = {}
            for key,q in details.items():
                n,l = q["net"], q["layer"]
                if n not in probes:
                    continue
                land = next(g for k,g,_ in snapshot.pads[n] if k==key)
                window = next(g for k,g,_ in alt.pads[n] if k==key)
                gap = land.hausdorff_distance(window)
                if gap>0:
                    guards[n,l].append(land.buffer(gap))
                    spans[key] = gap
            case.update(setback_mm=spans,measured_nets=sorted(probes.intersection(nets)))
        except _ERROR as exc:
            case["error"] = str(exc)
    return cases, {k:sh.union_all(v) for k,v in guards.items()}


def _responses(view, checks, cases, rows, changed, pitch):
    """Preserve signed finite-contact offsets as separate study results."""
    from .contacts import prepare, _measurement
    out = {name:dict(case) for name,case in cases.items()}
    for name, case in out.items():
        if "error" in case or not case["measured_nets"]:
            continue
        study = checks["contacts"][name]
        try:
            before, after = {}, {}
            alt,_,_ = prepare(view,study["assumed_pads"])
            for n in case["measured_nets"]:
                samples = study.get("nets",{}).get(n)
                if not samples or samples[0].get("pitch_mm")!=pitch:
                    raise ValueError("missing matching-pitch contact baseline on "+n)
                before.update(samples[0]["taps"])
                sample = (_measurement(alt,n,rows[n]["injection_A"],pitch,checks["sense"])
                          if n in changed else samples[0])
                after.update(sample["taps"])
            if not after or set(before)!=set(after):
                raise ValueError("missing corresponding sense probe")
            case.update(input_sense_V=before,trial_sense_V=after)
        except _ERROR as exc:
            case["error"] = str(exc)
    return out


def _score(snapshot, request, report, editable, cases, switch, ports, prior, pitch, mode, target, studies):
    """Price all affected nets, including clipped returns, on fresh fields."""
    from .copper_hybrid import _price
    view, exposed = copper_ports._clip_and_prune(snapshot,request,editable)
    from .copper_overlay import affected
    nets = affected(view,request,exposed)
    if not nets or not nets<=editable:
        raise ValueError("unsupported or protected copper after clipping")
    trial = dict(kind=SOURCE,source=SOURCE,request=request,nets=sorted(nets),
                 exposed_planes=sorted(exposed),model=(
                     "DC sheet and plated section estimates on provisional clipped pours. "
                     "Ideal contact boundaries. Recheck actual fill, tap resistance, field pickup, "
                     "thermal connections and native DRC. No hard density limit."))
    _price(snapshot,view,trial,report,cases,switch,pitch)
    rows = {n:view.solve(n,cases[n][0][0],pitch=pitch) if n in nets else row
            for n,row in report["results"].items()}
    sums = [crowding._sample(r) for r in rows.values()]
    anchors = _anchors(report["results"],ports)
    retained = _anchors(rows,ports)
    if any(digest(retained.get(k))!=digest(v) for k,v in anchors.items()):
        raise ValueError("would alter the measured unloaded tap topology")
    observed = {k:math.fsum(copper_ports._legs(view,legs,pitch).values()) for k,legs in ports.items()}
    trial["estimated_reflow"], _ = copper_reflow.predict(view,report)
    trial["taper_forecast"] = dict(
        profile=mode, target_A_mm2=target, pitch_mm=pitch,
        j_eff_A_mm2=crowding._rms(sums), concentration_W_A2_mm4=math.fsum(c for _,c in sums),
        input_probes=prior, trial_probes=observed, retained_dc_branches=sorted(anchors),
        scope="Single pitch, simultaneous DC. Transfer and loaded sense are signed. "
              "Compare more than one pitch after refill.")
    if studies:
        trial["taper_forecast"]["contact_studies"] = _responses(
            view,report["checks"],studies,rows,nets,pitch)
    return trial


def propose(snapshot,report,loads,policy,pitch,*,variants,skipped,drive_rows=None):
    """Compare spreads on the same input, preserving unrelated controls."""
    from .copper_hybrid import _drives
    editable = set(policy["editable_nets"])-set(policy["compact_nets"])-set(policy["preserve_nets"])
    if not editable or not any(row.get("net") in editable for row in report.get("checks",{}).get("sense",{}).values()):
        return
    board = snapshot.board
    if (not board.outline or snapshot.saved.teardrops or board.rules.dru_rejected or
            any(not _clearance(board,n)>0 for n in editable)):
        raise ValueError("need an outline, known clearances and ordinary supported geometry")
    base = {n:crowding._sample(r) for n,r in report["results"].items()}
    density = crowding._rms(list(base.values()))
    if not density>0:
        raise ValueError("no positive concentration measure")
    ports, prior = _probes(report,loads)
    cases,switch = _drives(snapshot,report,loads,sorted(editable),pitch,drive_rows)
    plans = {n:_plan(snapshot,n,loads[n],ports,pitch) for n in sorted(editable)}
    prices = {n:q[3][1] for n,q in plans.items()}
    # Size the search from the integrated fields of the editable copper.
    # The output always uses all simultaneous loads, including fixed nets.
    target = crowding._rms([q[3] for q in plans.values()])
    if not target>0:
        raise ValueError("no driven sheet on editable nets")
    for n,(_,fields,faces,_) in plans.items():
        gap = max(distribute._ZONE_WEB/32,board.rules.max_error)+max(
            distribute._ZONE_WEB/2,_clearance(board,n))
        for face in faces.values():
            face["reserve"] = _guard(face,prior,False,gap)
            face["quiet"] = _guard(face,prior,True,gap) if any(prior[k] for k in fields) else face["reserve"]

    parents = {q.get("source"):q for q in variants if not (
        q.get("branch") or q.get("designer_edit") or q.get("corridors_from_edit") or
        set(q.get("nets",()))-editable)}
    contact = parents.get("contact-transfer") or parents.get("contact-channels")
    reference = parents.get("contact-reference") or contact
    # Sample the existing concentration and a fourfold cross-section.
    # These are search widths, not ratings or acceptance limits.
    recipes = [("wide",target/4,False,None)]
    if _anchors(report["results"],ports) or not reference:
        recipes.append(("spread",target,False,None))
    if reference:
        recipes.append(("reinforced",target/4,False,reference))
    if any(prior.values()):
        recipes.append(("quiet",target/4,True,contact))
    studies, guards = _boundaries(snapshot,report)
    if guards:
        recipes.append(("setback",target/4,False,None))
    seen, rows, shapes = set(), [], {}
    for mode,level,quiet,parent in recipes:
        try:
            if (level,quiet) not in shapes:
                shapes[level,quiet] = _draw(snapshot,plans,prices,prior,level,quiet)
            if parent:
                req = _combine(snapshot,parent,shapes[level,quiet],editable,plans)
            else:
                from copy import deepcopy
                req = deepcopy(shapes[level,quiet])
            if mode=="setback":
                copper_ports._subtract(req["geometry"],guards)
                if not req["geometry"]["pours"]:
                    raise ValueError("no copper outside the declared contact regions")
            key = digest(req)
            if key in seen:
                continue
            seen.add(key)
            trial = _score(snapshot,req,report,editable,cases,switch,ports,prior,pitch,mode,level,studies)
            trial["taper_forecast"]["input_j_eff_A_mm2"] = density
            if parent:
                trial["parent_edit_sha256"] = digest(parent["edit"])
            rows.append(trial)
        except _ERROR as exc:
            skipped[SOURCE+"/"+mode] = str(exc)

    def order(row):
        data = row["taper_forecast"]
        adverse = any(abs(w)>abs(prior[k]) for k,w in data["trial_probes"].items())
        studies = data.get("contact_studies",{})
        missing = sum("error" in q for q in studies.values())
        increase = max((abs(v)-abs(q["input_sense_V"][k]) for q in studies.values()
                        for k,v in q.get("trial_sense_V",{}).items()),default=0.)
        return (missing, adverse, max(0.,increase),
                math.fsum(row["estimated_delta_W"].values()), data["j_eff_A_mm2"])

    # A convenient handle is not a rejection of the other width/return
    # tradeoffs. Keep the measured alternatives inspectable.
    yield from sorted(rows,key=order)
