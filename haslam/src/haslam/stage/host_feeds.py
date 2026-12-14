# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Whole-host diagnostic comparisons. Never export a winning module from these scores."""
from collections import Counter
import json


def signature(modules):
    return Counter((m["name"], tuple(sorted(m["cells"])), tuple(sorted(m["parts"])))
                   for m in modules)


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


def fingerprints(src, doc, work):
    """Detect changed rule, intent, source, pilot or operating files before replay."""
    import hashlib
    files = [src, doc, work / "board.kicad_pcb", work / "operating.json",
             *sorted(work.rglob("host-pilot.json"))]
    files.extend(src.with_suffix(ext) for ext in (".kicad_pro", ".kicad_dru", ".haslam_intent.json"))
    return {str(p.resolve()): hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None
            for p in files}


def tagged(module):
    """Track a forced geometry across Elastic's variant report."""
    import hashlib
    data = {k: module[k] for k in ("anchor", "parts", "copper", "vias", "ports", "lanes", "zone_objects")}
    digest = hashlib.sha256(json.dumps(data, sort_keys=True, allow_nan=False).encode()).hexdigest()
    return dict(module, variant=int(digest[:13], 16))


def port_signature(m):
    return Counter(tuple(p.get(k) for k in ("net", "w_mm", "current_A", "design_current_A"))
                   for p in m["ports"])
