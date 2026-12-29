# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Contrast a plated rail proposal with a smaller switching island.

The widest proposal, ordinary control and any designer edits remain intact.
Area is only a search coordinate. Reprice the selected alternate on the
clipped sheets, with the declared drive and heat inputs if available.
"""
from collections import defaultdict
from copy import deepcopy
import math

import shapely as sh

from . import copper_overlay, copper_reflow, distribute, switch_area
from .summary import digest


SOURCE = "contact-compact"
_ERRORS = (ValueError, ArithmeticError, sh.errors.GEOSException)


def _held(snapshot, edit, net):
    """Undo only the proposed additions on this net. Never narrow input metal."""
    bare = deepcopy(edit)
    g = bare["geometry"]
    for k in ("tracks", "vias", "pours"):
        g[k] = [r for r in g.get(k, ()) if r["net"] != net]
    if "tracks" in bare:
        ids = {u for t in snapshot.board.tracks if t.net == net and t.uuid for u in (t.uuid, t.uuid[:8])}
        bare["tracks"] = {u:w for u,w in bare["tracks"].items() if u not in ids}
    if "width" in bare:
        bare["width"].pop(net, None)
    return bare


def _profile(snapshot, row, net, cases, pitch):
    """Allocate strip width in proportion to joint RMS current on each branch."""
    paid = defaultdict(float)
    for i, (drive, weight) in enumerate(cases):
        base = row if not i and "attribution" in row else None
        result = distribute._profile(snapshot, net, drive, pitch, base)
        if "error" in result:
            raise ValueError(result["error"])
        amps = math.fsum(v for v in drive.values() if v > 0.)
        for layer, paths in result["paths"].items():
            for line, width, share in paths:
                paid[layer, line, width] += weight*(amps*share)**2
    lanes = defaultdict(list)
    for (layer, line, width), value in paid.items():
        lanes[layer].append((line, width, math.sqrt(value)))
    return dict(paths=lanes)


def _recipes(snapshot, report, parent, cases, net, pitch, skipped):
    edit = parent["request"]
    bare = _held(snapshot, edit, net)
    yield "held", bare, {}
    donors = defaultdict(list)
    for pour in edit["geometry"]["pours"]:
        if pour["net"] == net:
            donors[pour["layer"]].append(sh.Polygon(pour["ring"]))
    if not donors:
        return
    if "branch" in parent:
        # Keep the *exact* width map. Staging independently regenerates it.
        stem = deepcopy(edit)
        stem["geometry"]["pours"] = bare["geometry"]["pours"]
        yield "stem", stem, dict(branch=parent["branch"])
    layers = {l:sh.union_all(parts) for l,parts in donors.items()}
    row = report["results"][net]
    try:
        profile = _profile(snapshot, row, net, cases, pitch)
    except _ERRORS as exc:
        skipped[SOURCE+"/paths"] = str(exc)
        return
    for mode in ("follow", "bridge"):
        added = []
        for layer, part in switch_area._shapes(snapshot, net, row, profile, layers, mode):
            added.append(dict(net=net, layer=layer, board_clearance=True,
                              ring=[list(p) for p in part.exterior.coords[:-1]]))
        if added:
            slope = deepcopy(bare)
            slope["geometry"]["pours"].extend(added)
            yield mode, slope, {}


def _price(view, net, states, original, pitch):
    """Measure only the changed island here. Final pricing also solves its returns."""
    extra = 0.
    for layer, old in original.items():
        metal = sh.union_all([g for n,g,_ in view._shapes[layer] if n == net])
        extra += metal.difference(old).area
    power = 0.
    for drive, weight in states:
        row = view.solve(net, drive, pitch=pitch)
        if "error" in row:
            raise ValueError(row["error"])
        power += row["loss_W"]*weight
    return extra, power


def choose(snapshot, view, report, parent, cases, net, pitch, editable, skipped):
    """Sample the knee of the conductor-loss versus new-area trade.

    The score is the vertical separation from the line joining no growth
    and full growth, in units of their loss difference. Use it only to pick
    an additional experiment. It never determines an accepted design.
    """
    if not parent.get("estimated_compact_added_mm2", {}).get(net):
        return
    if (parent.get("designer_edit") or parent.get("branch", {}).get("net", net) != net
            or "remove" in parent["request"]):
        return
    original = {l:sh.union_all([g for n,g,_ in snapshot._shapes[l] if n == net]) for l in snapshot.z}
    full, watts = _price(view, net, cases, original, pitch)
    seen = {digest(parent["request"])}
    candidates = []
    for mode, edit, branch in _recipes(snapshot, report, parent, cases, net, pitch, skipped):
        if digest(edit) in seen:
            continue
        seen.add(digest(edit))
        try:
            child, exposed = copper_overlay.build(snapshot, edit, editable)
            if any(copper_reflow._unfed(child, (net, l)) for l in snapshot.z):
                raise ValueError("unfed switching island")
            area, cost = _price(child, net, cases, original, pitch)
        except _ERRORS as exc:
            skipped[SOURCE+"/"+mode] = str(exc)
            continue
        if area < full:
            candidates.append((mode, edit, branch, area, cost, child, exposed))
    if not candidates or candidates[0][0] != "held":
        return
    low, high = candidates[0][3:5]
    def score(entry):
        fraction = (entry[3]-low)/(full-low)
        return (high-entry[4])/(high-watts)-fraction if high > watts else -fraction
    index = max(range(len(candidates)), key=lambda i: score(candidates[i]))
    detail = dict(conduction_route=candidates[index][0])
    spec = report["checks"].get("heat", {}).get("board", {}).get("assumptions", {}).get("input")
    # Thermal spreading can justify retaining a different subset of this
    # same island. Require at least as much electrical benefit as the knee.
    if spec and len(candidates) > 2 and high > watts:
        from . import copper_spread
        try:
            full_gain, *gains = copper_spread.benefits(
                candidates[0][5], [view, *(q[5] for q in candidates)], net, report, pitch, spec)
            if full_gain > 0.:
                eligible = [i for i,q in enumerate(candidates)
                            if q[4] <= candidates[index][4] and gains[i] >= gains[index]]

                def combined(i):
                    fraction = (candidates[i][3]-low)/(full-low)
                    return min(gains[i]/full_gain, (high-candidates[i][4])/(high-watts))-fraction

                index = max(eligible, key=combined)
                detail["spreading_fraction"] = gains[index]/full_gain
                detail["spreading_model"] = ("Fixed-source compliance sensitivity to added sheet conductance, "
                                             "relative to full growth. Recheck peak heat after refill.")
        except _ERRORS as exc:
            skipped[SOURCE+"/spreading"] = str(exc)
    mode, edit, branch, area, cost, child, exposed = candidates[index]
    detail.update(node=net, route=mode, sampled=len(candidates)+1, added_mm2=area,
                  full_added_mm2=full, held_conduction_W=high, full_conduction_W=watts,
                  island_conduction_W=cost)
    item = dict(kind=parent["kind"] if branch else "pulse-compact", request=edit,
                source=SOURCE, parent_edit_sha256=digest(parent["request"]),
                switch_trade=detail, exposed_planes=sorted(set(parent["exposed_planes"])|exposed),
                nets=sorted(set(parent["nets"])|exposed), model=parent["model"], **branch)
    for k in ("transition_array", "pending"):
        if k in parent:
            item[k] = parent[k]
    return item, child


def measure(view, row, report, loads, loops, pitch):
    """Recompute conditional pulse, charge, coupling and requested heat on the preview."""
    from . import electric, heat, switching
    from .loops import _one
    net = row["switch_trade"]["node"]
    data = report["checks"]["switching"][net]
    node = data["request"]
    if "bank" in node:
        return dict(unavailable="Bank sharing requires a new joint solve after refill.")
    if not loops or node["drive"] not in loops:
        return dict(unavailable="Missing declared loop geometry.")
    unit = _one(view, loops[node["drive"]], pitch, ac=True, passive=loads)
    if "error" in unit or unit.get("unverified_links"):
        return dict(unavailable=unit.get("error", "Unverified external links."))
    point = next(c for c in node["corners"] if c["name"] == data["operating"])
    # The readout covers one explicit operating path. Additional drives
    # remain unpriced until the normal verification on a saved copy.
    active = dict(node, corners=[point])
    active.pop("alternate_drives", None)
    caps = list(electric.sweep(view, net, refine=True, observations=node.get("observations")))[-1]
    sample = switching._sample(unit, active, data, caps, view.thickness)
    case = sample["corners"][data["operating"]]
    estimated = dict(charge_W=case["charge_W"], pulse_W=case["pulse_W"], pitch_mm=pitch,
                     panel_pitch_mm=caps["pitch_mm"], operating=data["operating"],
                     scope="One operating drive on predicted copper. Refine after refill.")
    if "injected_A" in case:
        estimated["peak_injected_A"] = case["injected_A"]
    for field, owner in (("carrier_area_mm2", case), ("linked_area_mm2", case.get("straight_links", {}))):
        if owner.get("magnetic_harmonics"):
            estimated[field] = owner["magnetic_harmonics"][0]["area_mm2"]
    temp = report["checks"].get("heat", {}).get("board", {})
    spec = temp.get("assumptions", {}).get("input")
    if spec and "error" not in temp:
        board = heat.analyze(view, spec, report["results"], {net:sample}, pitch, refine=False)
        if "error" in board:
            estimated["heat_unavailable"] = board["error"]
        else:
            estimated.update(board_rise_K=board["peak_rise_K"], contact_rise_K=board["contact_rise_K"])
    else:
        estimated["heat_unavailable"] = temp.get("error", "No operating heat scenario.")
    return estimated
