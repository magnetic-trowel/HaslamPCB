# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only geometric feedback on the original requested operations.

A width ceiling is conditional on every coupled constraint. Positive clearance
does not certify net identity, island connectivity, mask or thermal spokes.
"""
from collections import Counter, defaultdict
from dataclasses import dataclass
import math

import shapely as sh

from ..route.arcs import track_coords
from ..place.legalize import ARC_ERR
from .guide import Space
from .probe import _clearance
from .refine import _point, _pour_clearance, _size


def _cap(mm):
    # Never round the suggested ceiling outward at the editor's nm grid.
    return math.floor(1e6 * mm + 1e-8) / 1e6


def _dim(mm):
    value = round(_size(mm), 6)
    if not value:
        raise ValueError("dimension below editor precision")
    return value


@dataclass(frozen=True)
class _Item:
    ref: dict
    net: str
    spine: object
    width: float
    drill: float = 0.
    gap: float = 0.

    @property
    def pour(self):
        return self.width == 0


class _Findings:
    def __init__(self, limit):
        if type(limit) is not int or limit < 0:
            raise ValueError("expected a nonnegative limit")
        self.limit = limit
        self.counts = Counter()
        self.rows = {"advisory": [], "conflict": []}
        self.fills = set()

    def add(self, kind, ref, *, advisory=False, **details):
        group = "advisory" if advisory else "conflict"
        self.counts[group] += 1
        if not self.limit or len(self.rows[group]) < self.limit:
            self.rows[group].append(dict(kind=kind, item=ref, **details))

    def report(self):
        return dict(conflict_count=self.counts["conflict"], conflicts=self.rows["conflict"][:self.limit or None],
                    advisory_count=self.counts["advisory"], advisories=self.rows["advisory"][:self.limit or None],
                    displaced_fill_candidates=sorted(self.fills),
                    scope="Original request. Addition indices start at zero. Width limits apply together. "
                          "A nonpositive limit needs rerouting. "
                          "Moving a fill is conditional. Check custom rules, masks, reliefs and islands "
                          "after native refill, then verify saved nets and terminal groups.")


def _requests(s, edit, allowed, compact, out):
    if not isinstance(edit, dict) or edit.keys() - {"width", "tracks", "geometry", "why"}:
        raise ValueError("expected width, tracks, geometry and optional why")
    nets, ids, geom = (edit.get(k, {}) for k in ("width", "tracks", "geometry"))
    if not all(isinstance(d, dict) for d in (nets, ids, geom)) or geom.keys() - {
            "tracks", "vias", "pours", "pending"}:
        raise ValueError("invalid edit mappings")
    index = defaultdict(list)
    for obj in s.board.tracks + s.board.vias:
        if obj.uuid:
            for key in {obj.uuid, obj.uuid[:8]}:
                index[key].append(obj)
    targets = {}
    for uid, width in ids.items():
        matches = index.get(uid, [])
        if len(matches) != 1 or not hasattr(matches[0], "width"):
            out.add("unknown or ambiguous track", {"uuid":uid})
            continue
        track = matches[0]
        if track.uuid in targets:
            out.add("duplicate target", {"uuid":uid})
            continue
        targets[track.uuid] = ({"uuid":uid}, _dim(width))

    items = defaultdict(list)
    replaced = set()
    untouched = set(nets)
    for t in s.board.tracks:
        if t.uuid in targets:
            ref, width = targets[t.uuid]
        elif t.net in nets:
            ref, width = {"width":t.net, "uuid":t.uuid}, _dim(nets[t.net])
        else:
            continue
        untouched.discard(t.net)
        if not t.uuid or len(index[t.uuid]) != 1 or t.net not in allowed or t.locked:
            out.add("protected or ambiguous track", ref, net=t.net)
            continue
        if t.mid:
            out.add("curved track needs separate review", ref)
            continue
        if width == t.width:
            continue
        if t.net in compact or width < t.width:
            out.add("branch permission or narrowing review", ref, net=t.net, advisory=True)
        replaced.add(t.uuid)
        items[t.layer].append(_Item(ref, t.net, sh.LineString(track_coords(t)), width))
    for net in sorted(untouched):
        out.add("no matching track", {"width":net})

    fields = {"tracks":{"net","layer","start","end","width"},
              "vias":{"net","layers","size","drill","at"}, "pours":{"net","layer","ring"}}
    for kind in fields:
        if not isinstance(geom.get(kind, []), list):
            raise ValueError("expected geometry arrays")
        for i, obj in enumerate(geom.get(kind, [])):
            if not isinstance(obj, dict) or not isinstance(obj.get("net"), str):
                raise ValueError("expected geometry by net")
            ref = {"kind":kind, "index":i}
            if kind=="pours":
                try:
                    gap = _pour_clearance(s.board,obj)
                except ValueError as exc:
                    out.add("invalid geometry fields",ref,reason=str(exc),expected=sorted(fields[kind]))
                    continue
            elif obj.keys() != fields[kind]:
                out.add("invalid geometry fields", ref, expected=sorted(fields[kind]))
                continue
            n, layer = obj["net"], obj.get("layer")
            if n not in allowed:
                out.add("protected or unavailable net", ref, net=n)
                continue
            if n in compact:
                out.add("review compact branch permission", ref, net=n, advisory=True)
            if kind == "vias":
                if obj.get("layers") != ["F.Cu", "B.Cu"] or not {"F.Cu","B.Cu"} <= s.z.keys():
                    out.add("expected through via", ref)
                    continue
                v = _Item(ref, n, sh.Point(_point(obj.get("at"))), _dim(obj.get("size")),
                          _dim(obj.get("drill")))
                r = s.board.rules
                if (v.drill >= v.width or v.drill < r.via_drill_min or v.width < r.via_min
                        or v.width < v.drill + 2*r.annular_min - 1e-12):
                    out.add("via dimensions", ref, land_min_mm=max(r.via_min, v.drill+2*r.annular_min),
                            drill_min_mm=r.via_drill_min)
                for face in s.z:
                    items[face].append(v)
            elif not isinstance(layer, str) or layer not in s.z:
                out.add("unknown layer", ref)
            elif kind == "tracks":
                line = sh.LineString((_point(obj.get("start")), _point(obj.get("end"))))
                if not line.length:
                    out.add("coincident ends", ref)
                    continue
                items[layer].append(_Item(ref,n,line,_dim(obj.get("width"))))
            else:
                from .stage import _polygon
                try:
                    p = sh.Polygon(_polygon(obj.get("ring")))
                except ValueError:
                    out.add("invalid pour polygon", ref)
                    continue
                items[layer].append(_Item(ref,n,p,0.,gap=gap))
    return items, replaced


class _Nearby:
    def __init__(self, rows):
        self.rows = list(rows)
        self.tree = sh.STRtree([row[0] for row in self.rows])

    def near(self, item, gap):
        ids = self.tree.query(item.spine, predicate="dwithin", distance=item.width/2 + gap)
        for i in sorted(ids):
            row = self.rows[i]
            yield item.spine.distance(row[0]), row


def _exceeds(request, cap):
    # Suppress round-off on exact clearance. Contacts are checked separately.
    return request > cap + 1e-12


def _pair(item, other, gap, r, layer, out):
    d = item.spine.distance(other.spine)
    if item.drill and other.drill:
        if _exceeds(item.drill+other.drill, 2*(d-r.hole_to_hole)):
            out.add("drill spacing",item.ref,other=other.ref,layer=layer,
                    min_center_mm=(item.drill+other.drill)/2+r.hole_to_hole)
        elif item.net == other.net and d <= (item.width+other.width)/2:
            out.add("same-net via lands overlap",item.ref,other=other.ref,layer=layer,advisory=True)
    if item.net == other.net:
        return
    cap = 2*(d-gap)
    total = item.width+other.width
    if _exceeds(total,cap) or total >= 2*d:
        out.add("combined width",item.ref,other=other.ref,layer=layer,
                sum_mm=round(total,6),sum_limit_mm=_cap(cap))
    for a,b in ((item,other),(other,item)):
        bore_cap = 2*(d-r.hole_clearance)-b.drill
        if b.drill and _exceeds(a.width,bore_cap):
            out.add("other drill",a.ref,other=b.ref,layer=layer,
                    width_mm=a.width,limit_mm=_cap(bore_cap))


def _background(s, space, layer, old, fills):
    """Reuse the reviewer's obstacle labels and arc errors. Treat artwork as fixed."""
    for n, g, node in s._shapes.get(layer, ()):
        key = id(g)
        if key in old or key in fills:
            continue
        detail = space.obstacles[key]
        if detail["kind"] == "fill" or not n:
            detail = {"kind":"artwork", "net":n}
        elif detail["kind"] == "copper" and node in s._electrodes:
            detail = dict(kind="via", net=n, contact=s._electrodes[node])
        yield g, n, detail, s._local_gap.get(key,0.), space.error[key]


def _layer(s, layer, items, space, old, saved, gaps, allowed, out):
    b, r = s.board, s.board.rules
    fills = {id(g) for row in saved.values() for g in row.polygons}
    fixed = _Nearby(_background(s, space, layer, old, fills))
    bores = _Nearby([(h,n) for n,h in s._plated.get(layer,())] + [(h,None) for h in s._holes])
    keepouts = _Nearby((k.outline,k) for k in b.keepouts if layer in k.layers)
    zones = _Nearby((z.outline,z,saved.get((z.uuid,layer))) for z in b.zones if layer in z.layers)
    # Interchange formats can supply actual copper without zone settings
    # or a refill outline. A missing editor object never removes the metal.
    matched = {id(row) for _,z,row in zones.rows if row and getattr(row,"net",z.net)==z.net}
    frozen = _Nearby((poly,row.net) for row in saved.values()
                     if row.layer==layer and id(row) not in matched
                     for poly in row.polygons)
    simultaneous = _Nearby((t.spine,i,t) for i,t in enumerate(items) if not t.pour)
    gap_max = max(gaps.values())
    reach = max([r.hole_clearance+ARC_ERR,r.hole_to_hole+ARC_ERR,gap_max,
                 *(max(gap_max,local,r.hole_clearance)+err for _,_,_,local,err in fixed.rows),
                 *(z.clearance for _,z,_ in zones.rows)])
    radius = max(t.width for t in items)/2
    for i,a in enumerate(items):
        def note(kind, **kw):
            out.add(kind, a.ref, layer=layer, net=a.net, **kw)

        is_via = a.drill > 0
        if not a.pour and not is_via and a.width < r.track_min:
            note("minimum track", width_mm=a.width, minimum_mm=r.track_min)
        if space.outline is not None:
            inside = space.outline.covers(a.spine)
            room = space.outline.boundary.distance(a.spine) if inside else 0.
            cap = 2*(room-r.edge_clearance)
            if not inside or _exceeds(a.width, cap):
                note("board edge", limit_mm=_cap(cap), advisory=inside and
                     (a.pour or r.severity("copper_edge_clearance") != "error"))
        for _,(_,k) in keepouts.near(a,0.):
            blocked = k.copperpour if a.pour else (k.vias if is_via else k.tracks)
            if blocked:
                note("keepout", name=k.name)
        for d,(_,n) in frozen.near(a,max(a.gap,reach)):
            if a.net == n:
                continue
            gap = max(gaps[a.net], gaps.get(n,0.), a.gap)
            cap = 2*(d-gap)
            if d <= a.width/2 or _exceeds(a.width,cap) or (
                    is_via and _exceeds(a.drill,2*(d-r.hole_clearance))):
                note("fixed fill", plane=n, limit_mm=_cap(cap),
                     reason="Saved copper without a matching refill outline")
        for _,(_,z,row) in zones.near(a,max(a.gap,reach)):
            if z.net == a.net:
                continue
            known = row and row.status == "saved_unverified" and row.polygons
            gap = max(gaps[a.net], gaps.get(z.net,0.), z.clearance, a.gap)
            margin = max(a.width/2+gap, a.drill/2+r.hole_clearance if is_via else 0.)
            regions = row.polygons if known and not a.pour else (z.outline,)
            if not any(poly.distance(a.spine) <= margin for poly in regions):
                continue
            if known and z.net in allowed and not z.locked:
                out.fills.add(z.net)
                note("may displace fill", plane=z.net, advisory=True)
            else:
                note("fixed fill" if known else "unknown fill", plane=z.net)
        if a.pour:
            continue

        # Drilled openings can constrain the edit independently of the annulus.
        for d,(_,n) in bores.near(a,reach):
            cap = 2*(d-r.hole_clearance)
            if n != a.net and _exceeds(a.width,cap-2*ARC_ERR):
                note("existing hole", limit_mm=_cap(cap-2*ARC_ERR), blocker=n,
                     advisory=a.width < 2*d and not _exceeds(a.width,cap))
            if is_via and _exceeds(a.drill,2*(d-r.hole_to_hole)):
                note("existing drill spacing", drill_limit_mm=_cap(2*(d-r.hole_to_hole)))
        for d,(_,n,detail,local,err) in fixed.near(a,reach):
            if n == a.net:
                if is_via and detail["kind"] in ("via","pad") and d <= a.width/2:
                    note("via land overlaps contact", blocker=detail, advisory=True)
                continue
            gap = max(gaps[a.net], gaps.get(n,0.), local)
            cap = 2*(d-gap-err)
            if _exceeds(a.width,cap) or a.width >= 2*d:
                note("solid clearance", blocker=detail, width_mm=a.width, limit_mm=_cap(cap),
                     advisory=a.width < 2*d and not _exceeds(a.width,2*(d-gap)))
            if is_via and _exceeds(a.drill,2*(d-r.hole_clearance-err)):
                note("drill to copper",blocker=detail,drill_limit_mm=_cap(2*(d-r.hole_clearance-err)),
                     advisory=a.drill < 2*d and not _exceeds(a.drill,2*(d-r.hole_clearance)))
        for _,(_,j,other) in simultaneous.near(a,radius+reach):
            if j <= i or (is_via and other.drill and layer != "F.Cu"):
                continue
            _pair(a,other,max(gaps[a.net],gaps[other.net]),r,layer,out)


def evaluate(snapshot, edit, *, editable, compact=(), protected=(), limit=5, preview_fill=False, fit=False):
    """Screen a request without applying or projecting it. Zero limit shows all."""
    out = _Findings(limit)
    if fit:
        # Never allocate against just the first page of conflicts.
        out.limit = 0
    if any(isinstance(nets, str) for nets in (editable, compact, protected)):
        raise ValueError("expected collections of net names")
    b = snapshot.board
    locked = {x.net for items in (b.tracks,b.vias,b.zones) for x in items if x.locked}
    allowed = (set(editable) & set(b.nets)) - set(protected) - locked
    items, replaced = _requests(snapshot, edit, allowed, set(compact), out)
    if not items:
        out.limit = limit
        return out.report()
    space = Space(snapshot)
    if space.outline is None:
        out.add("no board outline", {}, advisory=True)
    if b.rules.custom or b.rules.dru_rejected:
        out.add("native custom rules required", {}, advisory=True)
    old = {id(g) for rows in snapshot._strokes.values() for t,g in rows if t.uuid in replaced}
    saved = {(row.zone,row.layer):row for row in snapshot.saved.layers}
    gaps = {net:_clearance(b,net) for net in set(b.nets) | set(snapshot.pads) | {""}}
    for layer, batch in items.items():
        _layer(snapshot,layer,batch,space,old,saved,gaps,allowed,out)
    out.limit = limit
    report = out.report()
    if preview_fill and out.fills:
        from .fill_preview import preview
        try:
            prediction = preview(snapshot,items,old,out.fills,gaps,space.outline,limit)
        except (ArithmeticError, ValueError, sh.errors.GEOSException) as exc:
            prediction = dict(affected=sorted(out.fills),unavailable=str(exc))
        report["fill_preview"] = prediction
    if fit and report["conflict_count"]:
        from .width_fit import counterproposal
        from .summary import digest
        suggestion = counterproposal(snapshot,edit,items,out.rows["conflict"],set(compact))
        if suggestion:
            proposal,changes = suggestion
            again = evaluate(snapshot,proposal,editable=editable,compact=compact,protected=protected,
                             limit=limit,preview_fill=True)
            if not again["conflict_count"]:
                report["width_fit"] = candidate = dict(
                    change_count=len(changes),changes=changes[:limit or None],
                    edit_sha256=digest(proposal),conflict_count=0,advisory_count=again["advisory_count"],
                    scope="Only conflicting widths changed. Check branch currents, permission, "
                          "refill, native DRC and saved connectivity. Use --limit 0 for the complete proposal.")
                if "fill_preview" in again:
                    candidate["fill_preview"] = again["fill_preview"]
                if not limit:
                    candidate.update(edit=proposal,advisories=again["advisories"])
    return report


def connectivity_changes(before, after, *, limit=5):
    """Compare terminal groups of two saved snapshots independently of copper IDs."""
    if type(limit) is not int or limit < 0:
        raise ValueError("expected a nonnegative limit")
    a, b = before.connectivity, after.connectivity
    rows = []
    for net in sorted(a["terminal_groups"].keys() | b["terminal_groups"].keys()):
        old = a["terminal_groups"].get(net, [])
        new = b["terminal_groups"].get(net, [])
        # An exposed land can share its pin number with a lead. Unchanged
        # groups are comparable as multisets even when labels are repeated.
        if Counter(tuple(sorted(g)) for g in old) == Counter(tuple(sorted(g)) for g in new):
            continue
        old_pins = Counter(pin for group in old for pin in group)
        new_pins = Counter(pin for group in new for pin in group)
        if old_pins != new_pins:
            rows.append(dict(net=net, kind="terminal identities changed"))
        elif len(old) == 1 and len(new) > 1:
            rows.append(dict(net=net, kind="new split", groups=new))
        elif any(v > 1 for v in old_pins.values()):
            rows.append(dict(net=net, kind="ambiguous terminal identities"))
        else:
            lookup = {pin:i for i,group in enumerate(new) for pin in group}
            for group in old:
                parts = defaultdict(list)
                for pin in group:
                    parts[lookup[pin]].append(pin)
                if len(parts) > 1:
                    rows.append(dict(net=net, kind="new split", groups=list(parts.values())))

    def short_keys(c):
        return {(tuple(sorted(x["nets"])),x["layer"]) for x in c.get("possible_shorts",[])}
    for nets,layer in sorted(short_keys(b) - short_keys(a)):
        rows.append(dict(nets=list(nets), layer=layer, kind="new possible short"))
    return dict(count=len(rows), changes=rows[:limit or None],
                scope="Saved terminal connectivity only. Check requested nets, fill, DRC and dangling copper separately.")


def preflight(snapshot, *, edit=None, before=None, loads=None, checks=None, intent_issues=(), limit=5):
    """Check an unmodified request or compare two saved files. Never call a field solve."""
    from .summary import digest
    from .spokes import changes, observe
    board = dict(board_sha256=snapshot.saved.board_sha256, fill_inputs_sha256=digest(snapshot.saved.inputs))
    unavailable = sorted(n for n,v in snapshot.zones.items() if v-{"saved_unverified"})
    if before is not None:
        warnings = sorted(n for n,v in before.zones.items() if v-{"saved_unverified"})
        delta = connectivity_changes(before,snapshot,limit=limit)
        return dict(schema="haslam.review.terminals/1",**board,**delta,
                    thermal_relief=changes(observe(snapshot),observe(before),limit=limit),
                    before_sha256=before.saved.board_sha256,
                    unresolved_fill=dict(before=warnings,after=unavailable))
    from .assist import intent
    from .checks import roles, _parts
    from .intent import _scenarios
    _scenarios(snapshot,{"preflight":dict(source="--loads",confidence="declared",loads=loads)})
    if checks is not None:
        roles(checks)
    policy = intent(snapshot,loads,checks or {})
    parts = _parts(snapshot,(checks or {}).get("parts",{}))
    constraints = list(intent_issues) + [ref+": "+p["error"] for ref,p in parts.items() if "error" in p]
    screened = evaluate(snapshot,edit,editable=loads,protected=policy["preserve_nets"],
                        compact=policy["compact_nets"],limit=limit,preview_fill=True,
                        fit=not constraints and not unavailable)
    from . import edit_preview
    if constraints or unavailable or screened["conflict_count"]:
        board.update(edit_preview.unavailable("Resolve preflight holds before previewing the request"))
    else:
        b = snapshot.board
        locked = {x.net for items in (b.tracks,b.vias,b.zones) for x in items if x.locked}
        allowed = set(loads)-set(policy["preserve_nets"])-locked
        board.update(edit_preview.preview(snapshot,edit,allowed,policy=policy,declarations=checks))
    if snapshot.saved.layers:
        board["input_thermal_relief"] = changes(observe(snapshot),limit=limit)
    return dict(schema="haslam.review.preflight/1",**board,**screened,edit_sha256=digest(edit),
                policy=policy,blocked_by=constraints,unresolved_fill=dict(input=unavailable),
                evidence="Counts describe edit geometry. Inspect estimated_reflow and edit_exposure separately. "
                         "No field, load feasibility or native rule solve.")
