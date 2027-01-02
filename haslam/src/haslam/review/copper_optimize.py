# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Reallocate a routed proposal's widening budget on the actual parent.

Use the loss attributed to each segment only to propose changes. Re-solve
the clipped, simultaneous edit, including any displaced return plane.
"""
from collections import defaultdict
from dataclasses import replace
import math

import shapely as sh

from . import copper_hybrid, copper_joint, copper_overlay, copper_reflow, reinforce, stage
from .summary import digest


def _contacts(snapshot, report):
    """Keep original width along the entry contours of two-land components."""
    pads = {(n, pin, layer): body for n, entries in snapshot.pads.items()
            for pin, body, layers in entries for layer in layers}
    limits = defaultdict(list)
    for row in report.get("lands", {}).get("rows", ()):
        for pad in row["pads"]:
            key = pad["net"], row["ref"] + "." + pad["number"], pad["layer"]
            if key in pads:
                limits[key[0], key[2]].append(pads[key].buffer(max(row["offsets_mm"])))
    return {key: sh.union_all(group) for key, group in limits.items()}


def _fractions(snapshot, report, widths, pairs):
    """Relative density for a fixed-thickness strip scales as sqrt(loss / volume)."""
    by_id = {r["uuid"]: r for rail in report["guide"]["nets"].values()
             for r in rail.get("tracks", ()) if r.get("uuid")}
    lands = _contacts(snapshot, report)
    receivers = defaultdict(set)
    for source, victim in pairs:
        receivers[source].add(victim)
    faces = copper_joint._faces(snapshot, {n for _, n in pairs})
    if any(not v for v in faces.values()):
        raise ValueError("Unresolved receiver copper.")
    weights = {}
    for track in snapshot.board.tracks:
        uid = track.uuid
        if uid not in widths or widths[uid] <= track.width:
            continue
        rec = by_id.get(uid)
        if not rec or rec["exclusive_loss_W"] <= 0 or rec["length_mm"] <= 0:
            continue
        density = math.sqrt(rec["exclusive_loss_W"] / (track.width * rec["length_mm"]))
        shape = reinforce._reserve(replace(track, width=widths[uid]))
        limit = lands.get((track.net, track.layer))
        entry = limit is not None and shape.intersects(limit)
        proximity = 1.
        if track.net in receivers:
            gap = min(copper_joint._gap(snapshot, track.layer, shape, faces[n])
                      for n in receivers[track.net])
            proximity = gap / (gap + widths[uid])
        weights[uid] = (track.width, density, proximity, entry)
    return weights


def _requests(parent, widths, weights, sensitive):
    """Trim only additions. Keep new vias and their feeding metal together."""
    maximum = max((r[1] for r in weights.values()), default=0.)
    if not maximum:
        return
    for label, keep, protect in (("entries", True, True), ("traces", False, True),
                                 ("density", False, False)):
        proposed = {}
        for uid, (old, density, proximity, entry) in weights.items():
            if entry and protect:
                continue
            fraction = math.sqrt(density / maximum) * proximity
            if entry:
                fraction = min(fraction, .25)
            target = min(widths[uid], round(old + (widths[uid] - old) * fraction, 6))
            if target > old:
                proposed[uid] = target
        edit = dict(tracks=proposed)
        if keep:
            g = parent.get("geometry", {})
            rows = {k: [v for v in g.get(k, ()) if v["net"] not in sensitive]
                    for k in ("tracks", "vias", "pours")}
            if any(rows.values()):
                if "pending" in g:
                    rows["pending"] = g["pending"]
                edit["geometry"] = rows
        if proposed or "geometry" in edit:
            yield label, edit


def _identity(board, edit, nets):
    """Ignore pending text, short ID aliases, unchanged widths and empty arrays."""
    widths = stage._widths(board, edit, nets)
    changed = {t.uuid: widths[t.uuid] for t in board.tracks if widths.get(t.uuid, t.width) > t.width}
    shapes = edit.get("geometry", {})
    return digest([changed, *(shapes.get(k, []) for k in ("tracks", "vias", "pours"))])


def propose(snapshot, report, loads, policy, pitch, variants, probes, drives):
    """Choose one extra trial after a bounded, deterministic search."""
    from . import copper_followup
    nets = set(policy["editable_nets"]) - set(policy["compact_nets"])
    results = report["results"]
    if not nets or not report.get("guide") or any("error" in v for v in results.values()):
        return
    loss = math.fsum(v["loss_W"] for v in results.values())
    drop = max(v["drop_V"] for v in results.values())
    if loss <= 0 or drop <= 0:
        return
    pairs = [(p["net"], v) for p in probes for v in p.get("victims", ())]
    usable = [v for v in variants if v["kind"] in ("paired", "transfer", "reinforced", "joint")
              and not v.get("designer_edit") and not v.get("corridors_from_edit")
              and v["edit"].get("tracks") and not (v["edit"].keys() - {"tracks", "geometry"})]
    if not usable:
        return
    base = min(usable, key=lambda v: math.fsum(v.get("estimated_delta_W", {}).values()))
    parent = base["edit"]
    widths = stage._widths(snapshot.board, parent, nets)
    if (len(nets) == 1 and not report.get("lands", {}).get("rows")
            and not {"sense", "loops"}.intersection(report.get("checks", {}))
            and len({(t.layer, t.width) for t in snapshot.board.tracks if t.uuid in widths}) < 2):
        # A uniform isolated strip already has direct width and exposure controls.
        return
    weights = _fractions(snapshot, report, widths, pairs)
    cases, switch = copper_hybrid._drives(snapshot, report, loads, nets, pitch, drives)
    seen = set()
    for variant in variants:
        edit = variant["edit"]
        if edit.keys() - {"tracks", "geometry"}:
            continue
        try:
            seen.add(_identity(snapshot.board, edit, nets))
        except ValueError:
            continue  # Separate permissions, such as compact widening.
    ranked = []
    refused = {}
    sensitive = {n for pair in pairs for n in pair}
    for label, edit in _requests(parent, widths, weights, sensitive):
        signature = _identity(snapshot.board, edit, nets)
        if signature in seen:
            continue
        seen.add(signature)
        try:
            copper_followup._screen(snapshot, report, policy,
                                    dict(id=signature, kind="balanced-copper", edit=edit))
            view, exposed = copper_overlay.build(snapshot, edit, nets)
            touched = copper_overlay.affected(view, edit, exposed)
            if not touched or not touched <= nets:
                raise ValueError("Unpriced or compact copper.")
            trial = dict(kind="balanced-copper", request=edit, nets=sorted(touched),
                         exposed_planes=sorted(exposed), parent_edit_sha256=digest(parent))
            copper_hybrid._price(snapshot, view, trial, report, cases, switch, pitch)
            estimate = loss + math.fsum(trial["estimated_delta_W"].values())
            worst = max(trial["estimated_drop_V"].get(n, v["drop_V"]) for n, v in results.items())
            if not (0 < estimate < loss and 0 <= worst <= drop * (1 + 1e-8)):
                raise ValueError("No projected loss reduction at the original maximum drop.")
            balance, _ = copper_reflow.predict(view, report)
            trial["estimated_reflow"] = balance
            # Missing coverage never outranks measured coverage. No charge
            # or assembly claim follows from the geometric keepback.
            rank = (not balance["available"], len(balance.get("new_flags", ())),
                    estimate / loss + worst / drop, signature)
            ranked.append((rank, label, trial))
        except (ValueError, ArithmeticError, sh.errors.GEOSException) as exc:
            refused[label] = str(exc)
    if not ranked:
        if refused:
            raise ValueError(next(iter(refused.values())))
        return
    _, label, trial = min(ranked)
    trial["allocation_forecast"] = dict(
        profile=label, tested=len(ranked) + len(refused), accepted=len(ranked), rejected=refused,
        scope="Segment loss density and receiver distance guide widening. Prefer covered land checks, "
              "fewer new warnings, then lower summed loss and drop ratios. Predicted DC only. "
              "Refill and check actual loss, drop, pickup, heat, assembly and receiver charge.")
    return trial
