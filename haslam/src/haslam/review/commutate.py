# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Generate independent power edits driven by mean and commutating currents."""
from collections import defaultdict
import math

import shapely as sh

from . import distribute as D
from . import bank
from . import reinforce as R
from .fills import _areas
from .probe import _clearance
from .summary import digest


def _drive(snapshot, observations, editable, pitch):
    # Each current is a *separate* solve. Adding pulse RMS to mean
    # injections would create a fictitious DC path and an I²R cross-term.
    pulses = {}
    for leg in observations["legs"]:
        net = leg["net"]
        if net not in editable:
            continue
        head,*rest = bank.transport(snapshot,leg,observations,pitch,sections=True)
        pulses[net] = dict(head,additional_states=rest) if rest else head
    return pulses


def _pulse_costs(snapshot, powers, pulses, rails):
    """Route a bypass conductor even when its DC probe reads zero.

    Apportion each measured leg's incremental AC dissipation according
    to its *own* unit sheet solution. No AC load is injected into the
    simultaneous mean solve. Only identifiable track metal gets credit.
    """
    from .edits import _ranked
    costs = defaultdict(float)
    for leg in powers["legs"]:
        net = leg["net"]
        if net not in rails or net not in pulses:
            continue
        rows = bank.states(pulses[net])
        total = math.fsum(row["loss_W"] for row in rows)
        if not total:
            continue
        for row in rows:
            if not row.get("attribution") or any("error" in part for part in row["attribution"].values()):
                continue
            for value,t in _ranked(snapshot,row,net):
                if t.uuid and not t.mid and not t.locked and value>0:
                    costs[t.uuid] += value*(leg["ac_W"]/total)
    return dict(costs)


def _corridors(snapshot, report, loads, pulses, order, compact, pitch):
    """Collect contacting metal, including vias actually used by the bypass."""
    wants = {}
    for net in order:
        by_layer = defaultdict(list)
        states = [report["results"][net]]
        if net in pulses:
            states.extend(bank.states(pulses[net]))
        for state in states:
            profile = D._profile(snapshot, net, loads[net], pitch, state)
            if "error" in profile:
                raise ValueError(profile["error"])
            for l,desired,_,_ in D._wants(profile,net in compact,True,1.):
                by_layer[l].append(desired)
            for l,p,q,share in R._contacts(snapshot, net, state):
                line = sh.LineString([p.centroid,q.centroid])
                size = min(math.sqrt(p.area),math.sqrt(q.area))
                width = math.sqrt(line.length*size*share)
                if width:
                    by_layer[l].append(line.buffer(width/2,quad_segs=4))
        for l,parts in by_layer.items():
            shape = sh.union_all(parts)
            if net in compact:
                if not snapshot._strokes.get((net,l)):
                    continue
                # A switching rail may have two via transitions and no
                # loaded pad on a face. Keep the full active face eligible,
                # bounded by the existing hull including its via lands.
                shape = sh.union_all([g for n,g,_ in snapshot._shapes[l] if n==net]).convex_hull
            wants[net,l] = shape
    return wants


def _fan(p,q,share,side):
    """An asymmetric spreading region between two loaded electrodes.

    Use the geometric mean of terminal size and path length as the trial
    width. The existing width, obstacle contours, contacts and plane
    connectivity still apply. Neither side is privileged.
    """
    line = sh.LineString([p.centroid,q.centroid])
    terminal = math.sqrt(min(p.area,q.area))
    depth = share*math.sqrt(terminal*line.length)/2
    if depth < D._GRID:
        return
    return line.buffer(side*depth,single_sided=True).buffer(terminal/2)


def _transfers(snapshot,report,wants,pulses,order,rails):
    """Open part of a yielding sheet even if the entire corridor cuts it.

    Keep original metal and a one-sided region linking active contacts.
    A loaded barrel and its opposite-side pad can be endpoints too. Let
    _donor check the union of cuts and _compose add a legal parallel via
    in the released area. Re-solve all displaced sheets in the screen.
    """
    planes = {(z.net,z.layer) for z in snapshot.saved.layers
              if z.net in rails and z.status=="saved_unverified"}
    if not planes:
        return
    owners = {n for n,_ in planes}
    layers = {l for _,l in planes}
    ordered = sorted(order,key=lambda n:n in owners)
    windows = defaultdict(list)
    for n in rails:
        if n in owners:
            continue
        states = [report["results"][n]]
        if n in pulses:
            states.extend(bank.states(pulses[n]))
        for state in states:
            for l,p,q,share in R._contacts(snapshot,n,state):
                if l in layers and (n,l) in wants:
                    windows[n,l].append((p,q,share))
    if not windows:
        return
    for side,kind in ((1,"pulse-left"),(-1,"pulse-right")):
        clipped = dict(wants)
        for (n,l),pairs in windows.items():
            fans = [g for p,q,share in pairs if (g:=_fan(p,q,share,side)) is not None]
            if fans:
                existing = [g for net,g,_ in snapshot._shapes[l] if net==n]
                clipped[n,l] = wants[n,l].intersection(sh.union_all(existing+fans))
        yield kind,ordered,clipped


def _donor(room, wants, order, cuts=None):
    claims = defaultdict(dict)
    pours = []
    for net in order:
        for (n,l),shape in wants.items():
            if n!=net:
                continue
            available = room.free(net,l,shape,claims[l],cuts is not None)
            if not available:
                continue
            clear, own, planes = available
            # A wider local path may move the edge of a known return.
            # Test the union of earlier edits and this clearance halo.
            if cuts is not None:
                for other,plane in planes:
                    key = other,l,id(plane)
                    margin = room.gap_for(net,other)+room.tol
                    change = D._halo(clear,margin)
                    if not plane.intersects(change):
                        continue
                    change = change.union(cuts[key]) if key in cuts else change
                    if not room.preserves(l,plane,change.buffer(D._ZONE_WEB/2),other):
                        clear = clear.difference(D._halo(plane,margin))
            pieces = []
            for p in _areas(clear):
                core = p.buffer(-D._ZONE_WEB/2,quad_segs=3)
                if core.is_empty:
                    continue
                allowed = core.buffer(D._ZONE_WEB/2,quad_segs=3).simplify(room.tol).intersection(shape)
                for g in _areas(allowed):
                    if g.intersection(own).area < D._ZONE_WEB**2:
                        continue
                    for part in D._zone_parts(g)[0]:
                        if part.difference(own).area <= D._ZONE_WEB**2:
                            continue
                        pieces.append(part)
                        pours.append(dict(layer=l, net=net, ring=[list(p) for p in part.exterior.coords[:-1]]))
            if pieces:
                area = claims[l][net] = sh.union_all(pieces)
                if cuts is not None:
                    for other,plane in planes:
                        margin = room.gap_for(net,other)+room.tol
                        halo = D._halo(area,margin)
                        if plane.intersects(halo):
                            key = other,l,id(plane)
                            cuts[key] = halo.union(cuts[key]) if key in cuts else halo
    return dict(geometry=dict(pours=pours))


def _reserve_branch(snapshot, branch):
    """Reserve the new power cross section before allocating any other rail.

    Cut an approximate opening only in the currently editable fills. A
    projected opening never certifies refill, spoke integrity or continuity.
    The original Snapshot and the editor's saved fills stay untouched.
    """
    from dataclasses import replace
    view = R._view(snapshot)
    tracks = branch["request"]["tracks"]
    solid = defaultdict(list)
    for index,t in enumerate(view.board.tracks):
        if t.uuid in tracks:
            larger = replace(t,width=tracks[t.uuid])
            view.board.tracks[index] = larger
            shape = R._reserve(larger)
            solid[t.layer].append(shape)
            view._shapes[t.layer].append((t.net,shape,None))
    if "geometry" in branch["request"]:
        from .branch_vias import reserve
        reserve(view,branch["request"]["geometry"],solid)
    added = 0.
    for layer,parts in solid.items():
        moved = sh.union_all(parts)
        net = branch["branch"]["net"]
        occupied = [g for n,g,_ in snapshot._shapes[layer] if n==net]
        occupied += [g for _,g in view._plated.get(layer,())]+list(view._holes)
        added += moved.difference(sh.union_all(occupied)).area
        for other in branch["exposed_planes"]:
            existing = view.fills.get(other,{}).get(layer,())
            if not existing:
                continue
            gap = max(_clearance(view.board,net),_clearance(view.board,other),
                      *(z.clearance for z in view.board.zones if z.net==other and layer in z.layers))
            hole = D._halo(moved,gap)
            changed = {id(p):list(_areas(p.difference(hole))) for p in existing if p.intersects(hole)}
            if changed:
                view.fills[other][layer] = [g for p in existing for g in changed.get(id(p),(p,))]
                view._shapes[layer] = [(n,p,node) for n,g,node in view._shapes[layer]
                                       for p in changed.get(id(g),(g,))]
                view._clipped_planes = (*getattr(view,"_clipped_planes",()),
                                        *((other,g,changed[id(g)]) for g in existing if id(g) in changed))
    return view,added


def _joint(snapshot, branch, rails, wants, report, fixed, compact, pulses, *, prepared=None,
           extra_watts=None, exchange=False):
    """Pair a regenerated two-terminal power branch with only compatible other work."""
    reserved,area = prepared or _reserve_branch(snapshot,branch)
    room = D._Room(reserved,set(rails) if exchange else set(),board_clearance=True)
    widths,cuts = R._released_widths(reserved,report,set(rails),fixed,compact,extra_watts=extra_watts)
    donor = _donor(room,wants,rails,cuts if exchange else None)
    paired = R._compose(reserved,report,rails,widths,cuts,donor,set(),"paired",({},{}),pulsed=pulses)
    exposed = set(branch["exposed_planes"])
    active = {branch["branch"]["net"]}|exposed
    if paired:
        view,item = paired
        item["kind"] = "branch-paired"
        item["edit"].setdefault("tracks",{}).update(branch["request"]["tracks"])
        item["nets"] = sorted(active.union(item["nets"]))
        item["exposed_planes"] = sorted(exposed.union(item["exposed_planes"]))
    else:
        view = reserved
        item = dict(kind="branch-width",edit=dict(branch["request"]),nets=sorted(active),
                    exposed_planes=sorted(exposed))
    if "geometry" in branch["request"]:
        item["kind"] = "branch-vias"
        if paired:
            for kind,group in branch["request"]["geometry"].items():
                item["edit"]["geometry"].setdefault(kind,[]).extend(group)
    item.update(branch=branch["branch"],pending=branch["pending"])
    return view,item,area


def _combine(view,item,proposal,rails):
    """Use the editor's approved regions as a second choice of current corridors.

    The original projected idea and automatic candidate remain intact.
    A requested chord or width supplies a desired region. Do not blindly
    concatenate independently dimensioned solids or omit clearance to
    the earlier power pours. Never infer new switch or via permissions.
    """
    from copy import deepcopy
    by_layer = defaultdict(list)
    geometry = proposal.get("geometry",{})
    for t in geometry.get("tracks",()):
        if t["net"] in rails:
            line = sh.LineString([t["start"],t["end"]])
            by_layer[t["net"],t["layer"]].append(line.buffer(t["width"]/2))
    for t in view.board.tracks:
        width = proposal.get("tracks",{}).get(t.uuid)
        if t.net in rails and not t.mid and width and width>t.width:
            line = sh.LineString([t.start,t.end])
            by_layer[t.net,t.layer].append(line.buffer(width/2))
    for p in geometry.get("pours",()):
        if p["net"] in rails:
            by_layer[p["net"],p["layer"]].append(sh.Polygon(p["ring"]))
    if not by_layer:
        return
    candidate = _with_pours(view,item)
    room = D._Room(candidate,set(),board_clearance=True)
    wants = {k:sh.union_all(parts) for k,parts in by_layer.items()}
    donor = _donor(room,wants,rails)
    changed,added = set(),[]
    for p in donor["geometry"]["pours"]:
        n,l = p["net"],p["layer"]
        free = room.free(n,l,sh.Polygon(p["ring"]),{},False)
        if free and not free[0].is_empty:
            candidate.fills.setdefault(n,{}).setdefault(l,[]).extend(_areas(free[0]))
            added.append(p)
            changed.add(n)
    if not added:
        return
    result = deepcopy(item)
    result["edit"].setdefault("geometry",{}).setdefault("pours",[]).extend(added)
    result.update(nets=sorted(changed|set(item["nets"])),
                  corridors_from_edit=dict(nets=sorted(changed),pours=len(added)))
    return candidate,result


def _with_pours(view,item):
    candidate = R._view(view)
    for p in item["edit"].get("geometry",{}).get("pours",()):
        candidate._shapes[p["layer"]].append((p["net"],sh.Polygon(p["ring"]),None))
    return candidate


def _flare(view,item,wants):
    """Let a locally narrow branch fan out into a wider terminal.

    The existing verified centerline supplies every original contact.
    Intersect the compact hull with the free region *after* reserving
    solid routes and opposing pours. Exclude overlapping area already
    charged by the widened core, including any holes.
    """
    from copy import deepcopy
    if item["kind"] not in ("branch-width","branch-paired"):
        return
    net = item["branch"]["net"]
    candidate = _with_pours(view,item)
    room = D._Room(candidate,set(),board_clearance=True)
    donor = _donor(room,wants,[net])
    seen = defaultdict(list)
    for request in donor["geometry"]["pours"]:
        l = request["layer"]
        free = room.free(net,l,sh.Polygon(request["ring"]),{},False)
        if free:
            seen[l].extend(_areas(free[0]))
    if not seen:
        return
    extra = 0.
    for l,parts in seen.items():
        occupied = [g for n,g,_ in candidate._shapes[l] if n==net]
        occupied += [g for _,g in view._plated.get(l,())]+list(view._holes)
        extra += sh.union_all(parts).difference(sh.union_all(occupied)).area
        candidate.fills.setdefault(net,{}).setdefault(l,[]).extend(parts)
    if extra<=0:
        return
    new = deepcopy(item)
    new["kind"] = "branch-flare"
    new["edit"].setdefault("geometry",{}).setdefault("pours",[]).extend(donor["geometry"]["pours"])
    return candidate,new,extra


def _screen(snapshot, view, trial, report, powers, pulses, loads, net, pitch, growth=0., *, states=None):
    base = report["results"]
    delta, drop = {}, {}
    for name in trial["nets"]:
        r = view.solve(name,loads[name],pitch=pitch)
        if "error" in r:
            raise ValueError(r["error"])
        delta[name] = r["loss_W"] - base[name]["loss_W"]
        drop[name] = r["drop_V"]
        if states is not None:
            states[name] = [(r,1.)]
    pulse = math.fsum(powers.get("induced_W",{}).values())
    for leg in powers["legs"]:
        name = leg["net"]
        factor = 1.
        if name in pulses and name in delta:
            rows = bank.states(pulses[name])
            old = math.fsum(r["loss_W"] for r in rows)
            changed = [view.solve(name,row["injection_A"],pitch=pitch) for row in rows]
            for r in changed:
                if "error" in r:
                    raise ValueError(r["error"])
                if states is not None:
                    states[name].append((r,leg["ac_W"]/old))
            factor = math.fsum(r["loss_W"] for r in changed)/old
        pulse += leg["ac_W"]*factor
    extra = growth if trial["kind"]=="branch-flare" else growth + R._compact_added(snapshot,view,net)
    original = math.fsum(sh.union_all([g for n,g,_ in items if n==net]).area
                         for items in snapshot._shapes.values())
    charge = powers["charge_W"]*(1+extra/original)
    dc = math.fsum(x["loss_W"] for x in base.values()) + math.fsum(delta.values())
    trial.update(estimated_delta_W=delta, estimated_drop_V=drop,
                 estimated_compact_added_mm2={net:extra} if extra else {}, estimated_pulse_W=pulse,
                 estimated_charge_W=charge, estimated_layout_W=dc+pulse+charge,
                 model="Trial screen using sheet resistance ratios per pulse leg and node area ratio. "
                       "Rerun projected AC and capacitance after actual refill.")
    if "through_Hz" in powers:
        trial["bank_through_Hz"] = powers["through_Hz"]
        trial["model"] += " Uses shared capacitor RMS modes in-band. Recompute sharing after each edit."
    for p in trial["edit"].get("geometry",{}).get("pours", []):
        p["board_clearance"] = True
    return trial

def _relief_regions(snapshot):
    """A spacing experiment around existing thermal mouths. No rule changes.

    Reserve the actual land and the gap, plus one declared web of exit
    copper. The outline, holes, missing side of a castellated contact and
    already present traces stay where they are. An observation with one
    surviving zone path is sensitive to refill even with no known minimum.
    """
    from ..board.transform import place_geom
    from ..place.legalize import pad_shape
    from .spokes import observe
    info = observe(snapshot)
    zones = {z.uuid:z for z in snapshot.board.zones}
    contacts = {(f"{fp.ref}.{p.number}",p.uuid):(fp,p)
                for fp in snapshot.board.footprints for p in fp.pads}
    reserve = defaultdict(list)
    for row in info["rows"]:
        minimum = info["minimum_spokes"]
        k = row["count"]
        if k is None or k>max(1,minimum or 0):
            continue
        layer = row["layer"]
        fp,pad = contacts[row["pin"],row["pad"]]
        shape = place_geom(pad_shape(pad,layer),fp.x,fp.y,fp.rot,fp.side)
        web = max(row["declared_width_mm"],zones[row["zone"]].min_thickness)
        reserve[layer].append((row["pin"],shape.buffer(row["gap_mm"]+web)))
    return dict(reserve)


def _relief_trial(snapshot, best, report, fixed, compact, rails, order, wants, pulses, extra):
    """Use the same clearance engine on a temporary, more constrained copy."""
    from .access_guard import constrained
    from .stage import access_conflicts
    areas = _relief_regions(snapshot)
    if not areas or not access_conflicts(snapshot,best[1]["edit"],areas):
        return
    local = constrained(snapshot,areas)
    branch = best[4] if isinstance(best[4],dict) else None
    if branch and not access_conflicts(snapshot,branch["request"],areas):
        view,item,growth = _joint(local,branch,rails,wants,report,fixed,compact,pulses,extra_watts=extra)
    else:
        room = D._Room(local,set(rails),board_clearance=True)
        widths,cuts = R._released_widths(local,report,set(rails),fixed,compact,extra_watts=extra)
        donor = _donor(room,wants,order,cuts)
        made = R._compose(local,report,rails,widths,cuts,donor,compact,"paired",({},{}),pulsed=pulses)
        if not made:
            return
        view,item = made
        item["kind"],growth = "pulse-relief",0.
    if access_conflicts(snapshot,item["edit"],areas):
        return
    labels = sorted({name for rows in areas.values() for name,_ in rows})
    item["thermal_reserve"] = dict(pads=len(labels),examples=labels[:3],
        scope="Reallocated around saved reliefs. Confirm spoke count and connectivity after native refill.")
    return view,item,growth


def propose(snapshot, report, loads, policy, pitch, *, skipped=None, proposal=None, drive_rows=None):
    """Make a full envelope and a held-node alternative with a common input."""
    switched = report["checks"]["switching"]
    if len(switched)!=1:
        raise ValueError("evaluate each switching stage separately before a joint pulse edit")
    net, obs = next(iter(switched.items()))
    if "error" in obs or any("error" in v for v in report["results"].values()):
        raise ValueError("resolve switching and load probes before proposing edits")
    powers = bank.pricing(obs)
    compact = set(policy["compact_nets"])
    editable = set(policy["editable_nets"])
    if not editable:
        raise ValueError("no editable loaded rails")
    if any(not _clearance(snapshot.board,n)>0 for n in editable):
        raise ValueError("check board and net clearances")
    pulses = _drive(snapshot, powers, editable, pitch)
    if drive_rows is not None:
        drive_rows.update(pulses)
    scores = {n:report["results"][n]["loss_W"] for n in editable}
    for leg in powers["legs"]:
        if leg["net"] in scores:
            scores[leg["net"]] += leg["ac_W"]
    order = sorted(editable, key=lambda n:(-scores[n], n))
    rails = [n for n in order if n not in compact]
    fixed = set(policy["preserve_nets"])
    wants = _corridors(snapshot, report, loads, pulses, order, compact, pitch)
    room = D._Room(snapshot, set(rails), board_clearance=True)
    widths, width_cuts = R._released_widths(snapshot,report,set(rails),fixed,compact)
    seen = set()
    best = leading_branch = None
    families = {}
    exchange_choices = []
    def screened(view,item,growth=0.,*,recipe=None):
        nonlocal best, leading_branch
        try:
            states = {}
            trial = _screen(snapshot,view,item,report,powers,pulses,loads,net,pitch,growth,states=states)
            key = digest(trial["edit"])
            if key not in seen:
                seen.add(key)
                if recipe is not None:
                    family = ("array" if trial["kind"]=="branch-vias" else
                              "branch" if isinstance(recipe,dict) else "plane")
                    if family not in families or trial["estimated_layout_W"]<families[family][0]:
                        families[family] = trial["estimated_layout_W"],recipe
                    if family=="plane" and recipe[0] not in ("pulse-envelope","pulse-held"):
                        exchange_choices.append((trial["estimated_pulse_W"],recipe))
                if best is None or trial["estimated_layout_W"] < best[1]["estimated_layout_W"]:
                    best = view,trial,growth,states,recipe
                if trial["kind"] in ("branch-width","branch-paired") and (
                        not leading_branch or trial["estimated_layout_W"]<leading_branch[1]["estimated_layout_W"]):
                    leading_branch = view,trial,growth
                yield trial
        except (ValueError, ArithmeticError, sh.errors.GEOSException) as exc:
            if skipped is None:
                raise
            skipped[item["kind"]] = str(exc)
    if obs["request"].get("explore_width"):
        from .branch_width import propose as branches
        for branch in branches(snapshot,report,policy):
            view,item,growth = _joint(snapshot,branch,rails,wants,report,fixed,compact,pulses)
            yield from screened(view,item,growth,recipe=branch)
    if obs["request"].get("explore_vias"):
        from .branch_vias import proposed
        for branch in proposed(snapshot,report,policy):
            view,item,growth = _joint(snapshot,branch,rails,wants,report,fixed,compact,pulses)
            yield from screened(view,item,growth,recipe=branch)
    def alternatives():
        yield "pulse-envelope", order, wants
        yield "pulse-held", rails, wants
        yield "pulse-share", order, wants
        yield from _transfers(snapshot,report,wants,pulses,order,rails)
    for kind, selected, regions in alternatives():
        cuts = dict(width_cuts)
        share = kind not in ("pulse-envelope","pulse-held")
        donor = _donor(room,regions,selected,cuts if share else None)
        built = R._compose(snapshot, report, rails, widths, cuts, donor,
                           compact.intersection(selected), "paired", ({},{}), pulsed=pulses)
        if not built:
            continue
        view, item = built
        item["kind"] = kind
        yield from screened(view,item,recipe=(kind,selected,regions))
    # Preserve the original controls. Compare a second allocation on
    # each leading topology, including a route whose width is set only
    # by commutation current. Rebuild and reprice the whole joint edit.
    extra = _pulse_costs(snapshot,powers,pulses,rails)
    if extra:
        for _,recipe in tuple(families.values()):
            if isinstance(recipe,dict):
                view,item,growth = _joint(snapshot,recipe,rails,wants,report,fixed,compact,pulses,
                                          extra_watts=extra)
            else:
                kind,selected,regions = recipe
                revised,openings = R._released_widths(snapshot,report,set(rails),fixed,compact,extra_watts=extra)
                donor = _donor(room,regions,selected,openings if kind not in ("pulse-envelope","pulse-held") else None)
                built = R._compose(snapshot,report,rails,revised,openings,donor,
                                   compact.intersection(selected),"paired",({},{}),pulsed=pulses)
                if not built:
                    continue
                view,item = built
                item["kind"],growth = kind,0.
            if digest(item["edit"]) not in seen:
                item["pulse_allocation"] = True
                yield from screened(view,item,growth,recipe=recipe)
    # Carry the leading pulse corridor across the best switch geometries.
    # A thermal or bypass route on the other face may need part of the
    # same sheet as a new switch barrel. Test all resulting cuts together.
    if extra and exchange_choices:
        _,(tag,selected,regions) = min(exchange_choices,key=lambda e:e[0])
        sequence = [rail for rail in selected if rail in rails]
        for family in ("branch","array"):
            if family not in families:
                continue
            _,recipe = families[family]
            view,item,growth = _joint(snapshot,recipe,sequence,regions,report,fixed,compact,pulses,
                                      extra_watts=extra,exchange=True)
            item.update(pulse_allocation=True,pulse_corridor=tag)
            yield from screened(view,item,growth,recipe=recipe)
    if best and rails:
        # Allocate barrels to measured crossings on the leading proposal.
        # Preserve its original edit and every independent alternative.
        from .pulse_array import extend, reserve_first, merge
        parent,trial,growth,states,recipe = best
        for view,item in extend(parent,trial,rails,states):
            yield from screened(view,item,growth)
        branch = recipe if isinstance(recipe,dict) else None
        base,area = _reserve_branch(snapshot,branch) if branch else (snapshot,0.)
        allocation = reserve_first(base,report,rails,powers,pulses)
        if allocation:
            reserved,groups = allocation
        if allocation and branch:
            view,item,growth = _joint(snapshot,branch,rails,wants,report,fixed,compact,pulses,
                                      prepared=(reserved,area))
        elif allocation:
            kind,selected,regions = recipe
            room = D._Room(reserved,set(rails),board_clearance=True)
            widths,cuts = R._released_widths(reserved,report,set(rails),fixed,compact)
            share = kind not in ("pulse-envelope","pulse-held")
            donor = _donor(room,regions,selected,cuts if share else None)
            rebuilt = R._compose(reserved,report,rails,widths,cuts,donor,
                                 compact.intersection(selected),"paired",({},{}),pulsed=pulses)
            if rebuilt:
                view,item = rebuilt
                item["kind"] = kind
            else:
                allocation = None
        if allocation:
            merge(item,groups)
            yield from screened(view,item,growth)
    if leading_branch:
        previous,trial,growth = leading_branch
        flared = _flare(previous,trial,wants)
        if flared:
            view,item,extra_area = flared
            yield from screened(view,item,growth+extra_area)
    if best and proposal:
        view,item,growth,_,_ = best
        alternative = _combine(view,item,proposal,rails)
        if alternative:
            yield from screened(*alternative,growth)
    if best and snapshot.saved.layers:
        try:
            safe = _relief_trial(snapshot,best,report,fixed,compact,rails,order,wants,pulses,extra)
            if safe:
                yield from screened(*safe)
        except (ArithmeticError, ValueError, sh.errors.GEOSException) as exc:
            if skipped is None:
                raise
            skipped["thermal_reserve"] = str(exc)


def prioritize(variants):
    """Preserve the original first trial as an independent control."""
    trials = [v for v in variants if "estimated_layout_W" in v]
    if not trials:
        return
    trials.sort(key=lambda v:v["estimated_layout_W"])
    rest = [v for v in variants if "estimated_layout_W" not in v]
    first = trials.pop(0)
    # When a branch has already widened, include the best same-node
    # alternative. Otherwise preserve one new branch topology if available.
    if "branch" in first:
        trials.sort(key=lambda v:bool(v.get("estimated_compact_added_mm2")))
    else:
        trials.sort(key=lambda v:"branch" not in v)
    variants[:] = [first, *rest[:1], *trials, *rest[1:]]
