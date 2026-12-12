# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""A disposable Freerouting probe that supplies placement feedback to elastic."""
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory

from haslam.route.drc import DrcError

from . import io, negotiate
from .model import Drawn, Push


def blocked_pushes(design, records):
    """Turn local pad-to-pad bottlenecks into elastic gaps. Other diagnoses are report-only."""
    pads = {}
    for bi, body in enumerate(design.bodies):
        for pad in body.pads:
            if not pad.port:
                p = body.place(pad.shape).centroid
                pads[f"{pad.ref}.{pad.number}"] = (bi, (p.x, p.y))
    pushes = []
    for record in records:
        binding = record.get("binding") or {}
        owner = binding.get("against_pad")
        at = binding.get("at")
        if not owner or not at:
            continue
        obstacle = pads.get(".".join(owner))
        sources = [pads[p] for p in record.get("pads", ()) if p in pads]
        if obstacle is None or not sources:
            continue
        a, pa = min(sources, key=lambda pad: math.dist(pad[1], at))
        b, pb = obstacle
        # A bottleneck far from the reported pad is a global routing problem, not a pad escape.
        if a == b or math.dist(pa, at) > 3.0 or (design.bodies[a].fixed and design.bodies[b].fixed):
            continue
        gap = binding.get("clearance") or binding
        deficit = gap["required"] - gap["available"]
        if deficit > 0:
            pushes.append(Push(a, b, pa, pb, deficit, layer=binding.get("layer") or "", source="fanout"))
    return pushes


def checkpoint(output, seed):
    """Spend part of the current planning budget probing the initial placement."""
    parent = Path(output).resolve().parent

    def probe(design, plan, remaining, log):
        allowance = min(90.0, remaining / 2)
        if allowance < 45:
            return dict(status="skipped", reason="insufficient planning budget"), []
        parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(prefix="elastic-fanout-", dir=parent) as tmp:
            report = dict(status="completed", budget_s=round(allowance, 2), relaxed=False, moved_bodies=0)
            try:
                result = negotiate.bridge(design, plan, Drawn(), Path(tmp) / "probe.kicad_pcb", seed=seed,
                                          time_s=allowance, log=log, tag="probe", fanout=True, probe=True)
                report.update(router_rc=result["rc"], router_s=result["seconds"])
                if Path(result["report"]).is_file():
                    route = json.loads(Path(result["report"]).read_text())
                else:
                    route = {}
                diagnosis = route.get("blocked") or {}
                blocked = diagnosis.get("blocked") or []
                report["blocked"] = blocked
                report["congested_nets"] = sorted({r["net"] for r in diagnosis.get("congestion", []) if r.get("net")})
                report["route"] = (route.get("repair") or {}).get("final") or route.get("drc")
                report["route_settings"] = (route.get("router") or {}).get("report", {}).get("settings")
                if result["rc"] or not result["board"]:
                    report["status"] = "router_failed"
                elif report["route"] is None and not diagnosis:
                    # A short probe may return copper before the router's DRC.
                    # Measure it before its temporary directory goes away.
                    routed = io.judge(result["board"])
                    counts = routed["counts"]
                    report["route"] = dict(errors=sum(counts.values()), by_type=counts,
                                           unconnected=routed.get("unconnected_count", len(routed["unconnected"])))
                    report["route_source"] = "refill_drc"
                placement = io.judge(result["input"], design=design)
                pushes = placement["pushes"] + blocked_pushes(design, blocked)
                report["placement_errors"] = placement["counts"]
                report["placement_pushes"] = len(placement["pushes"])
                report["blocked_pushes"] = len(pushes) - len(placement["pushes"])
            except (DrcError, OSError, ValueError) as exc:
                report.update(status="failed", reason=str(exc))
                pushes = []
        log(f"fanout checkpoint: {report['status']}, {len(pushes)} placement pushes")
        return report, pushes

    return probe
