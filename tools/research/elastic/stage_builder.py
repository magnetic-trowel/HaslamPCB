# SPDX-License-Identifier: GPL-3.0-or-later
"""Opt-in power-stage search. Returns an isolated candidate and a review record."""
import math
from pathlib import Path

from haslam.physics.feeds import pad_currents
from haslam.stage import builder, thermal
from haslam.stage.hosted import compare_modules, hosted_front, route_host
from stage_electrical import necks
from stage_feedback import refine


def build_stage(pair, full, facts, cells, checks, directory, attempts, *,
                config, scenarios, allowances, max_rise_K=None, host_check=None,
                aim=None, expired=lambda: False):
    """One isolated commutation cell per module. Keep the original on any evidence gap.

    Pass the full original host and a fresh private directory. The review record
    identifies diagnostic alternatives even when no candidate can be returned.
    """
    if not config.exact_terminals or (max_rise_K is not None and not 0 < max_rise_K < math.inf):
        raise ValueError("need exact terminal pitches and a positive optional cooling limit")
    if (len(cells) != 1 or set(pair[0]["cells"]) != {cells[0]["id"]}
            or {x["cell"] for x in scenarios.values()} != set(pair[0]["cells"])):
        raise ValueError("require one fully covered cell, shared rails need simultaneous loads")
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=False)
    report = dict(verified=False, selected=False, reasons=[], attempts=[])
    reasons = report["reasons"]
    try:
        review = builder.electrical_guard(scenarios, allowances)
        injection = pad_currents(full, facts)
        def planner(snapshot, members):
            return necks(snapshot, members, checks, injection=injection)
        trial = refine(pair, full, facts, cells, checks,
                       thermal.Screen(full, facts, opportunities=True), directory, attempts,
                       aim=aim, expired=expired, pose_mode="paired", retain_pose_copper=True,
                       probe_pose=True, exploration_config=config, planner=planner,
                       loop_guard=review, host_check=host_check)
        if trial is pair:
            reasons.append("search unavailable")
            return pair, report
        report["attempts"] = trial[0]["feedback"]["steps"]
        if Path(trial[1]) == Path(pair[1]):
            reasons.append("no admissible change")
        else:
            report["alternative"] = str(trial[1])
            incumbent = report["attempts"][-1].get("incumbent") if report["attempts"] else None
            accepted = [r for r in report["attempts"]
                        if r["step"] == incumbent and r["rejection"] is None]
            if not accepted or not accepted[-1].get("checks"):
                reasons.append("missing confirmation")
            else:
                last = accepted[-1]
                if host_check is None or last.get("host", {}).get("retained") is not True:
                    reasons.append("host replay required")
                for check in last["checks"]:
                    if set(check.get("coupled", {})) != set(scenarios):
                        reasons.append("missing electrical coverage")
                    if max_rise_K is not None and max(check["fine_after"]["peak_rise_K"],
                           trial[0]["thermal"]["peak_rise_K"]) > max_rise_K:
                        reasons.append("cooling limit exceeded")
                        break
    except (ValueError, ArithmeticError, RuntimeError, OSError, LookupError, StopIteration) as exc:
        reasons.append(f"{type(exc).__name__}: {exc}")
    if reasons:
        return pair, report
    report["selected"] = True
    return trial, report


if __name__ == "__main__":
    import argparse
    import json
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("unrouted", type=Path)
    parser.add_argument("request", type=Path)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    result = compare_modules(args.unrouted,args.request,args.directory)
    print(json.dumps({key:result[key] for key in ("frontier","diagnostic","failures")}))
