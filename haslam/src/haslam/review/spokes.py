# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Observe thermal paths in saved zone polygons, independently of net continuity.

This is a local geometric advisory. A broad same-net overlap can carry current
while invalidating a thermal relief. Only explicit, resolved project rules set
a minimum count. Keep native relief and connectivity checks.
"""
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
import math

import shapely as sh

from ..board import sexpr as sx
from ..board.transform import place_geom
from ..place.legalize import pad_shape
from . import rule_inputs, trace_paths
from .fills import _areas, _fill_inputs, legacy_names

_GRID = 1e-6  # KiCad's integer nanometre grid, expressed in mm


def _relief(pad, fp, zone):
    """Resolve KiCad's zone connection enum with pad and footprint inheritance."""
    for item in (pad,fp):
        if sx.first(item,"zone_connect"):
            code = sx.value(item,"zone_connect")
            if code == "-1":
                continue
            if code in ("2","0"):
                return False
            if code in ("1","3"):
                return code == "1" or pad[2]=="thru_hole"
            return None
    mode = sx.first(zone,"connect_pads")
    if mode is None:
        return None
    names = [x for x in mode[1:] if isinstance(x,str)]
    if not names:
        return True
    if names in (["yes"],["no"]):
        return False
    if names == ["thru_hole_only"]:
        return pad[2]=="thru_hole"
    return None


def _dimension(field, *items):
    for item in items:
        value = sx.value(item,field)
        if value is not None:
            value = float(value)
            return value if math.isfinite(value) and value>0 else None
    return None


def _rules(rules):
    """Only accept a unique unconditional count with no competing selectors."""
    minimum = []
    for rule in rules.custom:
        for c in rule["constraints"]:
            if c["type"] in ("zone_connection","thermal_relief_gap","thermal_spoke_width"):
                return None,"unresolved thermal override"
            if c["type"]=="min_resolved_spokes":
                args = c.get("args",[])
                value = c.get("min",args[0] if len(args)==1 else None)
                if (rule.get("condition") or rule.get("layer") or value is None
                        or not float(value).is_integer() or float(value)<0):
                    return None,"unresolved spoke count"
                minimum.append(int(value))
    if len(set(minimum))>1:
        return None,"unresolved spoke count"
    return (minimum[0], "project min_resolved_spokes") if minimum else (None,"not specified")


def _crossings(land, gap, thermal, same_net=(), *, steps=32):
    """Paths across the requested gap, including exits onto a local same-net fill.

    Measure distance between opposing free sidewalls only on a two-sided
    bridge. A branched or encircling shape does not have one such width.
    """
    land = sh.set_precision(land,_GRID)
    rim = land.buffer(gap,quad_segs=steps)
    if land.is_empty or rim.equals(land):
        raise ValueError("unresolved pad or gap")
    def nearby(parts):
        return sh.set_precision(sh.union_all(parts),_GRID)
    # Count a secondary pour only where it is physically joined to this pad
    # inside the gap. Do not infer connections through remote parts of a net.
    overlay = [p for p in _areas(nearby(same_net).intersection(rim)) if land.intersection(p).area>0]
    contact = sh.union_all([land,*overlay],grid_size=_GRID) if overlay else land
    available = rim.difference(contact)
    if available.is_empty:
        return dict(state="covered by another pour", count=None, widths_mm=[], overlay=True)
    widths = []
    ambiguous = 0
    for segment in _areas(nearby(thermal).intersection(available)):
        inner = segment.intersection(contact.boundary)
        outer = segment.intersection(rim.boundary)
        if not inner.length or not outer.length:
            continue
        walls = sh.line_merge(segment.boundary.difference(inner).difference(outer))
        sides = sh.get_parts(walls)
        if len(sides) != 2 or sides[0].intersects(sides[1]):
            ambiguous += 1
            continue
        widths.append(round(sides[0].distance(sides[1]),6))
    return dict(state="complex junction" if ambiguous else "observed",
                count=None if ambiguous else len(widths), widths_mm=sorted(widths),
                overlay=bool(overlay))


def _identity(node):
    return sx.value(node,"uuid") or sx.value(node,"tstamp")


def capture(tree, sidecars):
    """Retain only connection policy and dimensions from an existing parser pass."""
    zones = {_identity(z): [z[0], *sx.kids(z,"connect_pads"), *sx.kids(z,"fill")]
             for z in sx.kids(tree,"zone") if not sx.first(z,"keepout") and _identity(z)}
    pads = {}
    def policy(item):
        return [field for field in item[1:] if isinstance(field,list) and field
                and field[0] in ("thermal_gap","thermal_bridge_width","zone_connect")]
    if zones:
        for fp in sx.kids(tree,"footprint"):
            key = _identity(fp)
            parent = ["footprint",*policy(fp)]
            for p in sx.kids(fp,"pad"):
                if key and _identity(p) and len(p)>=3:
                    pads[key,_identity(p)] = (parent, [*p[:3],*policy(p)])
    return pads,zones,dict(sidecars)


def _metadata(path,snapshot):
    raw = Path(path).read_bytes()
    if sha256(raw).hexdigest() != snapshot.saved.board_sha256:
        raise ValueError("board differs from snapshot")
    peers = rule_inputs.fingerprints(Path(path),validate=True)
    cached = getattr(snapshot.saved,"reliefs",None)
    if cached is not None:
        if cached[2] != peers:
            raise ValueError("checked rule inputs do not match snapshot")
        return cached[:2]
    tree = legacy_names(sx.parse(sx.strip_blocks(raw.decode("utf-8"))))
    if _fill_inputs(tree,peers,snapshot.z.keys()) != snapshot.saved.inputs:
        raise ValueError("checked rule inputs do not match snapshot")
    return capture(tree,peers)[:2]


def _island(g, pad, pin, index, electrodes):
    """A pad-only island provides no second route out of that land.

    An intersection with any other same-net conductor leaves the path
    potentially useful. This local test does not prove distant continuity.
    """
    rows, tree = index
    for i in tree.query(g,predicate="intersects"):
        peer,node = rows[i]
        if peer is g:
            continue
        if electrodes.get(node)==pin and pad.intersects(peer):
            continue
        if peer.intersection(g).length:
            return False
    return True


def measure(path, snapshot, *, steps=32):
    """Return per-pad saved thermal-zone observations for a native board snapshot."""
    b = snapshot.board
    minimum,source = _rules(b.rules)
    rows,skips = [],Counter()
    cached = getattr(snapshot.saved,"reliefs",None)
    if path is None and cached is None or path is not None and Path(path).suffix.lower() == ".json":
        skips["no native zone metadata"]+=1
    elif source=="unresolved thermal override":
        skips[source]+=1
    else:
        pads,zones = cached[:2] if path is None else _metadata(path,snapshot)
        active = defaultdict(list)
        islands = defaultdict(list)
        for row in snapshot.saved.layers:
            active[row.net,row.layer].append(row)
            for p in row.polygons:
                islands[row.net,row.layer].append((p,row.zone))
        trees,peers,tracks = {},{},{}
        zone_by_id = {z.uuid:z for z in b.zones}
        for fp in b.footprints:
            for pad in fp.pads:
                if not pad.net or pad.kind=="np_thru_hole":
                    continue
                for layer in pad.layers:
                    k = pad.net,layer
                    for row in active.get(k,()):
                        identity = fp.uuid,pad.uuid
                        z = zones.get(row.zone)
                        if (not all(identity) or identity not in pads or z is None
                                or row.zone not in zone_by_id):
                            skips["missing identity"]+=1
                            continue
                        f,p = pads[identity]
                        if not zone_by_id[row.zone].outline.covers(sh.Point(pad.x,pad.y)):
                            continue
                        thermal = _relief(p,f,z)
                        if thermal is False:
                            continue
                        if thermal is None or row.status != "saved_unverified":
                            skips["unresolved style or fill"]+=1
                            continue
                        fill = sx.first(z,"fill") or []
                        gap = _dimension("thermal_gap",p,f,fill)
                        width = _dimension("thermal_bridge_width",p,f,fill)
                        if not gap or not width or not fill[1:] or fill[1]!="yes":
                            skips["unresolved relief dimensions"]+=1
                            continue
                        land = place_geom(pad_shape(pad,layer),fp.x,fp.y,fp.rot,fp.side)
                        if k not in trees:
                            trees[k] = sh.STRtree([x[0] for x in islands[k]])
                        hit = trees[k].query(land,predicate="dwithin",distance=gap)
                        part,other = [],[]
                        for j in hit:
                            poly,uid = islands[k][j]
                            (part if uid==row.zone else other).append(poly)
                        if k not in peers:
                            metal = [(g,i) for n,g,i in snapshot._shapes[layer] if n==pad.net]
                            peers[k] = metal,sh.STRtree([g for g,_ in metal])
                        pin = f"{fp.ref}.{pad.number}"
                        linked = [g for g in part if not _island(g,land,pin,peers[k],snapshot._electrodes)]
                        obs = _crossings(land,gap,linked,other,steps=steps)
                        if len(linked)<len(part):
                            visible = _crossings(land,gap,part,other,steps=steps)
                            obs["including_islands"] = visible["count"]
                        obs = trace_paths.supplement(obs,snapshot,k,pin,land,gap,peers[k],tracks,steps=steps)
                        rows.append(dict(zone=row.zone,pad=pad.uuid,pin=pin,
                                         net=pad.net,layer=layer,xy_mm=[round(pad.x,6),round(pad.y,6)],
                                         gap_mm=gap,declared_width_mm=width,**obs))
    return dict(rows=rows,minimum_spokes=minimum,rule_source=source,skipped=dict(skips))


def changes(after, before=None, *, limit=5):
    """Flag a resolved rule shortfall or loss of observed branches on the same pad."""
    if type(limit) is not int or limit<0:
        raise ValueError("expected a nonnegative limit")
    def identity(x):
        return (x["pad"],x["zone"],x["layer"],x["net"],tuple(x["xy_mm"]),x["gap_mm"])
    previous = {identity(x):x for x in before["rows"]} if before else {}
    minimum = after["minimum_spokes"]
    warnings = []
    unverified = []
    observed = Counter()
    other_losses = 0
    states = Counter()
    for x in after["rows"]:
        states[x["state"]]+=1
        if x["count"] is None:
            continue
        observed[str(x["count"])] += 1
        old = previous.get(identity(x))
        prior = old["count"] if old else None
        below = minimum is not None and x["count"]<minimum
        reduced = prior is not None and x["count"]<prior
        # Losing the final alternative path is topologically different from
        # retaining parallel paths. Neither sets a manufacturing requirement.
        lost = reduced and x["count"] in (0,1)
        no_parallel = minimum is None and x["count"] in (0,1)
        if below or lost or no_parallel:
            detail = {k:x[k] for k in ("pin","net","layer","xy_mm","count","widths_mm","overlay",
                                       "including_islands","explicit_tracks") if k in x}
            if no_parallel and not lost:
                # No numerical minimum follows from absence of a project
                # override. Report the lack of redundancy on the first
                # snapshot too, without marking a rule violation.
                unverified.append(detail)
                continue
            reason = "single remaining path" if x["count"] else "no remaining path"
            warnings.append(dict(detail,previous_count=prior,previous_widths_mm=old["widths_mm"] if old else None,
                                 kind="check project minimum" if below else reason))
        elif reduced:
            other_losses += 1
    return dict(advisory_count=len(warnings),advisories=warnings[:limit or None],
                observed_counts=dict(observed),unverified_count=len(unverified),
                unverified=unverified[:limit or None],
                minimum_spokes=minimum,rule_source=after["rule_source"],
                states=dict(states),other_reductions=other_losses,skipped=after["skipped"],
                scope="Saved zone paths across the specified gap. Widths measure opposing sidewalls. "
                      "Explicit tracks can share the same copper. Never add counts. "
                      "Overlay indicates a joined pour. Verify reliefs "
                      "after native refill. Connectivity and solderability require separate checks.")


def observe(snapshot):
    """Use metadata bound to the already parsed file. Keep unknowns visible."""
    try:
        return measure(None,snapshot)
    except (ArithmeticError, ValueError, sh.errors.GEOSException) as exc:
        return dict(rows=[],minimum_spokes=None,rule_source="unavailable",
                    skipped={"relief geometry unresolved: "+str(exc):1})


def notice(report, out, *, limit=1):
    """Keep compact results small. The full record includes unresolved cases."""
    info = report.get("thermal_relief")
    if info and (info["advisory_count"] or info["other_reductions"] or info["skipped"] or
                 info.get("unverified_count") or any(k!="observed" for k in info.get("states",{}))):
        out["thermal_relief"] = dict(advisory_count=info["advisory_count"],
                                    advisories=info["advisories"][:limit or None],
                                    other_reductions=info["other_reductions"],
                                    skipped=info["skipped"],verify="Check thermal reliefs after native refill.")
        row = out["thermal_relief"]
        for key in ("minimum_spokes","rule_source","states","observed_counts"):
            if key in info:
                row[key] = info[key]
        if info.get("unverified_count"):
            row.update(unverified_count=info["unverified_count"],
                       unverified=info["unverified"][:limit or None],
                       reason="Zero or one saved relief path. Check the effective minimum in the editor. "
                              "A trace can connect a pad electrically while its relief remains incomplete.")
