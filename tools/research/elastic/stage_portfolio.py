# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Generate additional host trials without displacing qualified conventional layouts."""
import json


def attach(primary, pairs):
    def signature(m):
        return json.dumps([m[k] for k in ("parts", "ports", "lanes", "vias", "zone_objects", "copper")],
                          sort_keys=True, allow_nan=False)
    alts = list(primary.get("alternatives", []))
    known = {signature(primary), *(signature(dict(primary, **a)) for a in alts)}
    added = []
    for m, path in pairs:
        if (not m.get("interface_complete") or m.get("verification") != "isolated_refill"
                or m["cells"] != primary["cells"] or m["name"] != primary["name"]
                or set(m["parts"]) != set(primary["parts"])
                or m.get("thermal", {}).get("state") != "estimated"
                or m.get("path_screen", {}).get("state") in ("overload", "unresolved")):
            continue
        key = signature(m)
        if key in known:
            continue
        known.add(key)
        # Whole records, never inherit stale measurements from the primary.
        record = dict(m, portfolio_record=True)
        record.pop("alternatives", None)
        record["source"] = dict(record.get("source") or {}, stage_board=str(path))
        alts.append(record)
        added.append(len(alts))
    primary["alternatives"] = alts
    return added


def augment(primary, roots, full, facts, cells, checks, directory, steps, seed, poses, expired, report):
    from haslam.physics.feeds import pad_currents
    from haslam.stage import exploration, thermal
    from haslam.board.kicad_file import load
    from stage_capacity import qualify
    from stage_electrical import necks
    from stage_feedback import refine
    from stage_synth import approaches, screen_candidates

    heat = thermal.Screen(full, facts, opportunities=True)
    injection = pad_currents(full, facts)

    def planner(snapshot, members):
        return necks(snapshot, members, checks, injection=injection)

    for i, pair in enumerate(roots):
        m, path = pair
        if m["cells"] != primary["cells"] or not m.get("interface_complete"):
            continue
        row = dict(stage=m["name"], root=i, added=[], notes=[])
        report.append(row)
        if expired() or not steps:
            row["skipped"] = "deadline or feedback disabled"
            break
        try:
            active = [c for c in cells if c["id"] in m["cells"]]
            if len(active) != len(m["cells"]):
                raise ValueError("missing members")
            work = directory / str(i)
            aim = approaches(full, load(str(path)), active, poses) if poses else None
            trial = refine(pair, full, facts, active, checks, heat, work / "paired", steps,
                           aim=aim, expired=expired, pose_mode="paired", pose_seed=seed,
                           retain_pose_copper=True, probe_pose=True, planner=planner,
                           exploration_config=exploration.Config(exact_terminals=True))
            row["steps"] = len(trial[0].get("feedback", {}).get("steps", []))
            # Also allow the original interface when conventional refinement changed it.
            candidates = [trial] if trial[1] == path else [trial, pair]
            passed = qualify(candidates, full, active, facts, checks, work / "capacity", row["notes"], poses)
            passed = screen_candidates(passed, full, facts, checks, row["notes"])
            if passed:
                heat(passed)
                row["added"] = attach(primary, passed)
        except Exception as exc:  # isolate optional experiments, preserve the control
            row["error"] = f"{type(exc).__name__}: {exc}"
