# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Trade current spreading against coupling to declared receivers on the routed parent."""
from collections import defaultdict
import math

import shapely as sh

from . import copper_hybrid, copper_joint, copper_optimize, copper_overlay, reinforce, stage
from .summary import digest


def _requests(snapshot, parent, widths, pairs, victims):
    """Always preserve victims. Keep added vias with their complete non-source bundles."""
    sources = defaultdict(set)
    for net, victim in pairs:
        sources[net].add(victim)
    faces = copper_joint._faces(snapshot, victims)
    if not all(faces.values()):
        raise ValueError("Unresolved receiver copper.")
    other, remote = {}, {}
    for track in snapshot.board.tracks:
        uid, old = track.uuid, track.width
        if track.net in victims or widths.get(uid, old) <= old:
            continue
        if track.net not in sources:
            other[uid] = widths[uid]
            continue
        gap = min(copper_joint._gap(snapshot, track.layer, reinforce._reserve(track), faces[v])
                  for v in sources[track.net])
        # Protect the near end of an entire segment. Consume at most half
        # its edge gap, including a return or receiver on another layer.
        extra = min(gap, (widths[uid] - old) * (gap / (gap + 4 * old)) ** 2)
        target = min(widths[uid], math.floor((old + extra) * 1e6) / 1e6)
        if target > old:
            remote[uid] = target
    g = parent.get("geometry", {})
    bundle = {k: [x for x in g.get(k, ()) if x["net"] not in sources and x["net"] not in victims]
              for k in ("tracks", "vias", "pours")}
    if any(bundle.values()):
        if "pending" in g:
            bundle["pending"] = g["pending"]
        yield "other-rails", dict(tracks=other, geometry=bundle)
    if other:
        yield "other-widths", dict(tracks=other)
    if remote:
        yield "setback", dict(tracks={**other, **remote})


def _receivers(levels, probe, index):
    """Direct and reciprocal responses on both preselected grids, without sign repair."""
    if (len(levels) != 2 or len({p for p, _, _ in levels}) != 2
            or not all(math.isfinite(p) and p > 0 for p, _, _ in levels)):
        raise ValueError("Missing paired electrostatic support.")
    for victim in probe["victims"]:
        bounds = []
        for copy in (0, index):
            samples = []
            for _, _, columns in levels:
                data = columns[copy]
                readings = data["values"].get("victim_pF/" + victim, ())
                if (data["invalid_sign"] or len(readings) != 2 or
                        not all(math.isfinite(q) and q > 0 for q in readings)):
                    raise ValueError("Unresolved projected charge on " + victim)
                samples.extend(readings)
            bounds.append([min(samples), max(samples)])
        old, new = bounds
        yield dict(source=probe["net"], victim=victim, before_pF=old, projected_pF=new,
                   pitch_mm=[p for p, _, _ in levels], direction=(
                       "lower" if new[1] < old[0] else "higher" if new[0] > old[1] else "overlap"))


def _score(receivers, ratio, signature):
    # Avoid separated increases first. A wide uncertainty interval is not
    # itself an improvement. Rank the worst upper-bound growth across probes.
    change = max(v["projected_pF"][1] / v["before_pF"][1] for v in receivers)
    return (any(v["direction"] == "higher" for v in receivers),
            max(1., change), ratio, signature)


def _sign_holds(supports, count):
    """An explicit sign refusal is different from missing or malformed support."""
    held = set()
    for probe, levels in supports:
        if (len(levels) != 2 or len({p for p, _, _ in levels}) != 2 or
                not all(math.isfinite(p) and p > 0 for p, _, _ in levels)):
            return []
        labels = {"victim_pF/" + v for v in probe["victims"]}
        for _, _, columns in levels:
            if len(columns) != count:
                return []
            for column in columns:
                refused = set(column["invalid_sign"])
                if not refused <= labels | {"world_pF", "reference_pF"}:
                    return []
                held.update(refused)
                for name in labels:
                    if name in refused and name not in column["values"]:
                        continue  # The column intentionally omits a failed victim.
                    readings = column["values"].get(name, ())
                    if len(readings) != 2 or not all(math.isfinite(q) and q > 0 for q in readings):
                        return []
    return sorted(held)


def _return_widths(board, widths, probes, nets):
    """Only explicitly shared, editable return tracks. Never infer ground by name."""
    returns = set(nets)
    for probe in probes:
        returns.intersection_update(probe.get("reference", ()))
        returns.difference_update([probe["net"], *probe.get("victims", ())])
    wires = {t.uuid: widths[t.uuid] for t in board.tracks if t.net in returns
             and t.uuid in widths and widths[t.uuid] > t.width}
    return returns, wires


def propose(snapshot, report, loads, policy, pitch, variants, probes, drives):
    """Price a small number of simultaneous overlays under one electrostatic support."""
    from . import charge, copper_followup
    tests = [p for p in probes if p.get("victims")]
    pairs = [(p["net"], v) for p in tests for v in p["victims"]]
    if not pairs:
        return
    problems = charge.issues(snapshot)
    if problems:
        raise ValueError("Resolve the original charge screen first. " + problems[0])
    victims = {v for _, v in pairs}
    allowed = set(policy["editable_nets"]) - set(policy["compact_nets"])
    nets = allowed - victims
    results = report["results"]
    if not nets or not report.get("guide") or any("error" in v for v in results.values()):
        return
    loss = math.fsum(v["loss_W"] for v in results.values())
    drop = max(v["drop_V"] for v in results.values())
    if loss <= 0 or drop <= 0:
        return
    base = [v for v in variants if v["kind"] in ("paired", "transfer", "reinforced", "joint")
            and not v.get("designer_edit") and not v.get("corridors_from_edit")
            and v["edit"].get("tracks") and not v["edit"].keys() - {"tracks", "geometry"}]
    if not base:
        return
    parent = min(base, key=lambda v: math.fsum(v.get("estimated_delta_W", {}).values()))["edit"]
    widths = stage._widths(snapshot.board, parent, allowed)
    if (len(nets) == 1 and not report.get("lands", {}).get("rows")
            and not {"sense", "loops"}.intersection(report.get("checks", {}))
            and len({(t.layer, t.width) for t in snapshot.board.tracks if t.uuid in widths}) < 2):
        # The single uniform strip already has direct width and quiet controls.
        return
    seen = set()
    for row in variants:
        if not row["edit"].keys() - {"tracks", "geometry"}:
            try:
                seen.add(copper_optimize._identity(snapshot.board, row["edit"], allowed))
            except ValueError:
                continue  # Separate permissions, e.g. compact widening.
    cases, switch = copper_hybrid._drives(snapshot, report, loads, nets, pitch, drives)
    def checked(edit, permitted, signature):
        copper_followup._screen(snapshot, report, policy, dict(id=signature, kind="guarded-copper", edit=edit))
        view, exposed = copper_overlay.build(snapshot, edit, permitted)
        touched = copper_overlay.affected(view, edit, exposed)
        if not touched or not touched <= permitted or not set(exposed) <= permitted:
            raise ValueError("Unpriced, protected or receiver metal would change.")
        trial = dict(kind="guarded-copper", request=edit, parent_edit_sha256=digest(parent),
                     nets=sorted(touched), exposed_planes=sorted(exposed))
        copper_hybrid._price(snapshot, view, trial, report, cases, switch, pitch)
        total = loss + math.fsum(trial["estimated_delta_W"].values())
        worst = max(trial["estimated_drop_V"].get(n, v["drop_V"]) for n, v in results.items())
        if not (0 < total < loss and 0 <= worst <= drop * (1 + 1e-8)):
            raise ValueError("No projected loss reduction at the original maximum drop.")
        return view, trial, total / loss

    reserved = seen.copy()
    choices, rejected = [], {}
    for label, edit in _requests(snapshot, parent, widths, pairs, victims):
        try:
            signature = copper_optimize._identity(snapshot.board, edit, nets)
            if signature in seen:
                continue
            seen.add(signature)
            view, trial, ratio = checked(edit, nets, signature)
            choices.append((view, label, trial, ratio, signature))
        except (ValueError, ArithmeticError, sh.errors.GEOSException) as exc:
            rejected[label] = str(exc)
    if not choices:
        raise ValueError(next(iter(rejected.values()), "No distinct receiver-aware growth available."))
    copies = [snapshot, *(v[0] for v in choices)]
    # Every trial, including an unsuccessful one, uses the same grid per source.
    supports = [(p, charge.columns(copies, p, False)[2]) for p in tests]
    priced = []
    for i, (_, label, trial, ratio, signature) in enumerate(choices, 1):
        try:
            rows = [r for p, levels in supports for r in _receivers(levels, p, i)]
            priced.append((_score(rows, ratio, signature), label, trial, rows))
        except ValueError as exc:
            rejected[label] = str(exc)
    if not priced:
        signs = _sign_holds(supports, len(copies))
        returns, wires = _return_widths(snapshot.board, widths, probes, nets & set(loads))
        if signs and wires:
            edit = dict(tracks=wires)
            signature = copper_optimize._identity(snapshot.board, edit, returns)
            if signature not in reserved:
                # Keep DC screening internal. No charge estimate, rank or benefit
                # is attached to a fallback. Recheck the actual saved conductors.
                try:
                    _, trial, _ = checked(edit, returns, signature)
                except (ValueError, ArithmeticError, sh.errors.GEOSException) as exc:
                    raise ValueError(rejected[choices[0][1]] + ". Return trial held. " + str(exc)) from exc
                result = {k: trial[k] for k in ("kind", "request", "parent_edit_sha256", "nets", "exposed_planes")}
                result["guard_forecast"] = dict(
                    profile="return-widths", status="withheld", invalid_sign=signs,
                    receivers=[], accepted=0, rejected=rejected,
                    scope="Charge sign unresolved. Only declared return tracks widen. "
                          "Coupling and losses may rise. Refill and recheck the saved board "
                          "for clearance, loss, drop, sense, heat, pickup and receiver charge.")
                return result
        raise ValueError(rejected[choices[0][1]])
    _, label, result, rows = min(priced)
    result["guard_forecast"] = dict(
        profile=label, receivers=rows, accepted=len(priced), rejected=rejected,
        scope="Projected overlays only. Prefer no separated increases in clamped receiver charge, "
              "then minimize worst upper-bound growth and total DC loss. Coupling may still rise. "
              "Refill and recheck actual loss, drop, sense, heat, pickup and receiver charge.")
    return result
