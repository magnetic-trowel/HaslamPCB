# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Trade extra copper for less growth near explicitly named receivers.

Generate two nested current-spreading envelopes on the original centerlines.
Proximity guides a search, never certifies capacitance, charge or emissions.
"""
from collections import defaultdict
import math
from statistics import median

import shapely as sh

from . import copper_hybrid, copper_overlay, distribute, reinforce, stage
from .summary import digest


def _faces(snapshot, nets):
    return {n: {l: body for l in snapshot.z
                if not (body := sh.union_all([g for net, g, _ in snapshot._shapes[l]
                                              if net == n])).is_empty}
            for n in nets}


def _gap(snapshot, layer, shape, faces):
    return min(math.hypot(shape.distance(body), snapshot.z[layer] - snapshot.z[l])
               for l, body in faces.items())


def _envelopes(snapshot, pairs, faces):
    """Set the length scale per source from its local receiver distances."""
    receivers = defaultdict(set)
    for net, victim in pairs:
        receivers[net].add(victim)
    table = []
    distances = defaultdict(list)
    for t in snapshot.board.tracks:
        if t.net not in receivers:
            continue
        body = reinforce._reserve(t)
        gap = min(_gap(snapshot, t.layer, body, faces[n]) for n in receivers[t.net])
        table.append((t, body, gap))
        distances[t.net].append(gap)
    typical = {net: median(rows) for net, rows in distances.items()}
    for profile, strength in (("joint", 1.), ("quiet", .25)):
        sliders, growth = {}, defaultdict(list)
        for t, body, gap in table:
            # Soft distance weighting, continuous down to a tangent receiver.
            scale = max(typical[t.net], t.width)
            fraction = gap / (gap + scale / strength)
            sliders[t.uuid] = (t.width, fraction)
            growth[t.net, t.layer].append(body.buffer(t.width * fraction, quad_segs=4))
        yield profile, sliders, {k: sh.union_all(rows) for k, rows in growth.items()}


def _edit(snapshot, parent, sources, sliders, growth, policy):
    """Preserve whole non-source bundles. Don't orphan a source via or shunt."""
    editable = set(policy["editable_nets"])
    compact = set(policy["compact_nets"])
    req = parent["edit"]
    widths = stage._widths(snapshot.board, req, editable - compact)
    for uid in sliders.keys() & widths.keys():
        original, fraction = sliders[uid]
        target = round(original + (widths[uid] - original) * fraction, 6)
        if target <= original:
            widths.pop(uid)
        else:
            widths[uid] = target
    # When the proposal already widens a source, prefer direct resizing.
    # Pour slivers inside the widened metal can disappear at refill.
    widened = {t.net for t in snapshot.board.tracks if t.uuid in widths}
    geometry = req.get("geometry", {})
    out = {key: [r for r in geometry.get(key, ()) if r["net"] not in sources]
           for key in ("tracks", "vias")}
    pours = out["pours"] = []
    for r in geometry.get("pours", ()):
        if r["net"] not in sources:
            pours.append(r)
            continue
        area = growth.get((r["net"], r["layer"]))
        if area is None or r["net"] in widened:
            continue
        for g in distribute._rings(area.intersection(sh.Polygon(r["ring"]))):
            ring = [[round(x, 6), round(y, 6)] for x, y in g.exterior.coords[:-1]]
            pours.append(dict(r, ring=ring))
    if not any(out.values()):
        if widths:
            return dict(tracks=widths)
        raise ValueError("no supported growth left on the source rails")
    if "pending" in geometry:
        out["pending"] = geometry["pending"]
    # Validate the original compact envelope and ring representation now.
    list(stage._geometry(out, snapshot, editable, compact, 0))
    return dict(tracks=widths, geometry=out)


def _forecast(snapshot, view, pairs, before, profile):
    after = _faces(view, {n for n, _ in pairs})
    receivers = []
    for n, v in pairs:
        parts = []
        for layer, body in after[n].items():
            old = before[n].get(layer)
            extra = body if old is None else body.difference(old)
            for part in distribute._areas(extra):
                parts.append((part.area, _gap(view, layer, part, before[v])))
        receivers.append(dict(source=n, victim=v,
                              added_mm2=math.fsum(a for a, _ in parts),
                              nearest_added_mm=min((d for _, d in parts), default=None)))
    return dict(profile=profile, receivers=receivers,
                scope="Projected growth to original receivers. Refill and compare saved charge and copper.")


def propose(snapshot, report, loads, policy, pitch, variants, probes, skipped, drive_rows):
    pairs = [(p["net"], n) for p in probes for n in p.get("victims", [])]
    if not pairs:
        raise ValueError("name at least one victim for a source")
    sources = {n for n, _ in pairs}
    faces = _faces(snapshot, sources | {n for _, n in pairs})
    if any(not f for f in faces.values()):
        raise ValueError("missing copper on a source or victim")
    # Use only independent, replayable low-loss controls. Keep existing controls.
    candidates = [v for v in variants if v["kind"] in ("paired", "transfer")
                  and not v.get("designer_edit") and not v.get("corridors_from_edit")
                  and sources.intersection(v.get("nets", ())) and v.get("estimated_delta_W")]
    if not candidates:
        raise ValueError("no independent priced width or pour control on these sources")
    parent = min(candidates, key=lambda v: math.fsum(v["estimated_delta_W"].values()))
    rails = set(policy["editable_nets"])
    cases, switch = copper_hybrid._drives(snapshot, report, loads, rails, pitch, drive_rows)
    for mode, sliders, growth in _envelopes(snapshot, pairs, faces):
        try:
            edit = _edit(snapshot, parent, sources, sliders, growth, policy)
            view, exposed = copper_overlay.build(snapshot, edit, rails)
            nets = copper_overlay.affected(view, edit, exposed)
            if not nets <= rails:
                raise ValueError("would change unpriced copper")
            row = dict(kind="exposure-width", request=edit, parent_edit_sha256=digest(parent["edit"]),
                       nets=sorted(nets), exposed_planes=sorted(exposed),
                       coupling_forecast=_forecast(snapshot, view, pairs, faces, mode))
            copper_hybrid._price(snapshot, view, row, report, cases, switch, pitch)
            yield row
        except (ValueError, ArithmeticError, sh.errors.GEOSException) as exc:
            skipped["exposure-width/" + mode] = str(exc)
