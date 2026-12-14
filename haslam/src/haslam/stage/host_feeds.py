# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Whole-host diagnostic comparisons. Never export a winning module from these scores."""
from collections import Counter
import json
import math


def signature(modules):
    return Counter((m["name"], tuple(sorted(m["cells"])), tuple(sorted(m["parts"])))
                   for m in modules)


def alternatives(modules, pilots):
    """Preserve the ordinary full set. Replace one complete module at a time."""
    yield "release", []
    if not modules:
        return
    yield "late", modules
    seen = set()

    def geometry(m):
        return json.dumps([m[k] for k in ("anchor", "parts", "copper", "vias", "ports", "lanes", "zone_objects")],
                          sort_keys=True, allow_nan=False)

    for i, m in enumerate(modules):
        if not m.get("interface_complete"):
            continue
        seen.add((i, geometry(m)))
        for j, pilot in enumerate(pilots):
            if not pilot.get("interface_complete") or pilot.get("verification") != "isolated_refill":
                continue
            if signature([pilot]) != signature([m]):
                continue
            def boundary(x):
                return Counter((e["net"], e["port"]["current_A"]) for e in x["escapes"])
            if boundary(m) != boundary(pilot):
                continue
            key = i, geometry(pilot)
            if key not in seen:
                seen.add(key)
                yield f"early-{i}-{j}", modules[:i] + [pilot] + modules[i+1:]


def check_host(report, modules):
    """The requested branch must actually be present on the delivered geometry."""
    if report["final"]["failed"] or report["placement_violations"]:
        raise ValueError("incomplete routing or illegal placement")
    judged = report["judge"]
    if judged["unconnected"] or judged["invalid"] or any(judged["counts"].values()):
        raise ValueError("host judge failed")
    stages = report.get("stages", {})
    placed = stages.get("placed", [])
    if signature(placed) != signature(modules) or any((m.get("fallback") or {}).get("nets") for m in placed):
        raise ValueError("unexpected release, substitution or membership")
    if modules:
        expected = {m["name"]: m for m in modules}
        if len(expected) != len(modules):
            raise ValueError("ambiguous module names")
        for actual in placed:
            spec = expected[actual["name"]]
            if (actual.get("dropped") or actual.get("variant", 0) != spec.get("variant", 0)
                    or port_signature(actual) != port_signature(spec)):
                raise ValueError("changed geometry or interface")
        final = stages["final"]
        if final["status"] != "connected_after_refill" or final["unauthorized_vias"]:
            raise ValueError("incomplete host interface")
        if Counter(x["stage"] for x in final["stages"]) != Counter(m["name"] for m in modules):
            raise ValueError("incomplete audit coverage")
        return sorted({n for x in final["stages"] for n in x["unknown_current"]})
    return []


def rank(row):
    """Construction priority only. Every declared load must pass independently."""
    if row.get("failure") or row.get("unknown") or row.get("hazards") != 0 or not row.get("screens"):
        return None
    if any(r["state"] != "nominal" or r["over_limit"] for r in row["screens"]):
        return None
    if not row.get("heat") or any(r["state"] != "estimated" or r["excess_K"] > 0
                                  or r["outside_class_limits"] for r in row["heat"]):
        return None
    scores = [row["loop_W"], max(r["peak_rise_K"] for r in row["heat"]),
              max(r["loss_W"] for r in row["screens"])]
    return tuple(scores) if all(math.isfinite(v) and v >= 0 for v in scores) else None


def host_paths(board, cell, paths, supply, load):
    """Close an isolated (winding, port, ripple) basis at explicit external pads.

    supply and load are each (positive, return). Positive current enters copper.
    Reject duplicated physical contacts. Explicit split scenarios must resolve
    contact identity before this operation. No excitation is added to ripple.
    """
    pins = {}
    for part in board.footprints:
        for pad in part.pads:
            pins.setdefault(f"{part.ref}.{pad.number}", []).append(pad.net)
    a, b, ripple = (dict(d) for d in paths)
    if cell["class"] not in ("buck", "boost"):
        raise ValueError("unsupported topology")
    incoming, outgoing = (b, a) if cell["class"] == "buck" else (a, b)
    internal = a.keys() | b.keys() | ripple.keys()
    for target, pair, sign, net in ((incoming, supply, 1, cell["vin"]),
                                    (outgoing, load, -1, cell["vout"])):
        pos, neg = pair
        if (pos in internal or neg in internal or pos == neg
                or pins.get(pos) != [net] or pins.get(neg) != [cell["gnd"]]):
            raise ValueError("ambiguous or incorrect external terminals")
        target.update({pos: sign, neg: -sign})
    for flow in (a, b, ripple):
        balance = Counter()
        for pin, value in flow.items():
            if len(pins.get(pin, [])) != 1 or not pins[pin][0] or not math.isfinite(value):
                raise ValueError("unresolved physical terminal")
            balance[pins[pin][0]] += value
        if any(abs(x) > 1e-10 for x in balance.values()):
            raise ValueError("unbalanced conductor")
    return a, b, ripple


def fingerprints(src, doc, work):
    """Detect changed rule, intent, source, pilot or operating files before replay."""
    import hashlib
    files = [src, doc, work / "board.kicad_pcb", work / "operating.json",
             *sorted(work.rglob("host-pilot.json"))]
    files.extend(src.with_suffix(ext) for ext in (".kicad_pro", ".kicad_dru", ".haslam_intent.json"))
    return {str(p.resolve()): hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None
            for p in files}


def repeated_contacts(board):
    """Keep physical terminals separate. Shared numbering grants no package tie."""
    pins = {}
    for part in board.footprints:
        for pad in part.pads:
            if pad.number and pad.net:
                key = (part.uuid, str(pad.number))
                pins.setdefault(key, []).append(dict(ref=part.ref, number=pad.number, net=pad.net,
                    footprint_uuid=part.uuid, pad_uuid=pad.uuid, xy_mm=[pad.x, pad.y],
                    layers=pad.layers))
    groups = []
    for contacts in pins.values():
        if len(contacts) < 2:
            continue
        ids = {c["pad_uuid"] for c in contacts}
        if len(ids) != len(contacts) or not all(ids) or not contacts[0]["footprint_uuid"]:
            raise ValueError("ambiguous physical pad identity")
        groups.append(dict(contacts=contacts, package_tie="unknown", evidence=[]))
    return groups


def propose_feeds(drives, screens, widths, existing, drills):
    """Preserve other cells and request a new route. Never credit unbuilt copper."""
    from haslam.route.critical_physics import via_current
    changes = {}
    for case, screen in zip(drives, screens, strict=True):
        if case["rail"] != "vin" or screen["state"] != "nominal":
            continue
        key = case["cell"]
        amps = case["current_A"]
        old = existing.get(key, {})
        spec = dict(old) if isinstance(old, dict) else {"current_A": old}
        target = max(amps, spec.get("current_A", 0.))
        if screen["net"] in widths:
            spec["min_width_mm"] = max(widths[screen["net"]], spec.get("min_width_mm", 0.))
        if screen.get("max_via_util", 0.) > 1:
            # Size for the complete feed through one barrel. Actual sharing
            # and whether a barrel can fit are determined by the next host.
            choices = [d for d in drills if math.isfinite(d) and d > spec.get("drill_mm", 0.)
                       and via_current(d) >= target]
            if choices:
                spec["drill_mm"] = min(choices)
        if spec != old and ("min_width_mm" in spec or "drill_mm" in spec):
            changes[key] = dict(spec, current_A=target)
    return existing | changes if changes else {}


def tagged(module):
    """Track a forced geometry across Elastic's variant report."""
    import hashlib
    data = {k: module[k] for k in ("anchor", "parts", "copper", "vias", "ports", "lanes", "zone_objects")}
    digest = hashlib.sha256(json.dumps(data, sort_keys=True, allow_nan=False).encode()).hexdigest()
    return dict(module, variant=int(digest[:13], 16))


def port_signature(m):
    return Counter(tuple(p.get(k) for k in ("net", "w_mm", "current_A", "design_current_A"))
                   for p in m["ports"])


def choices(modules, pilots, *, singles=False):
    """Try each distinct module alone on the same host, preserving all loads."""
    seen = set()
    for name, group in alternatives(modules, pilots):
        yield name, group
        if singles and len(group) > 1:
            for i, m in enumerate(group):
                key = (i, tagged(m)["variant"])
                if key not in seen:
                    seen.add(key)
                    yield f"single-{name}-{i}", [m]


def planar_trials(board, drives, screens, scales):
    """Optional Stage 04 zone arguments for failed output paths. Never credit the repair."""
    from . import thermal_export
    for drive, screen in zip(drives, screens, strict=True):
        if drive["rail"] != "vout" or screen["state"] != "nominal" or not screen["over_limit"]:
            continue
        amps = screen["injection"][drive["from"]]
        for scale in scales:
            zones = thermal_export.overlay(board, screen["net"], amps, scale=scale)
            if zones:
                yield dict(cell=drive["cell"], net=screen["net"], scale=scale, zones=zones, verified=False)
