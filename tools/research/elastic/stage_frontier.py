# SPDX-License-Identifier: GPL-3.0-or-later
"""Optional paired host experiment. Never exports a winner."""

import json
import time
from copy import deepcopy
from dataclasses import replace

from haslam.stage import exploration, feedback, host_frontier as front
from stage_feedback import refine


def run(
    pair,
    full,
    facts,
    cells,
    checks,
    heat,
    directory,
    *,
    board,
    context,
    config,
    seeds,
    limit,
    seconds,
    aim=None,
    required=1,
    probe=None,
    expired=lambda: False,
    first_only=False,
    exhaustive=False,
):
    """Run once per immutable host, operating point, stack and permission set.

    pair must already carry the normal path annotations. The global limits
    include all branches. The time guard is cooperative, including placement.
    """
    import math

    if not context or type(limit) is not int or limit < 1 or not 0 < seconds < math.inf:
        raise ValueError("missing context or budget")
    directory.mkdir(parents=True, exist_ok=False)
    end = time.monotonic() + seconds

    def stop():
        return expired() or time.monotonic() >= end

    seed, source = pair
    if not all(field in seed for field in feedback.SCREENS):
        raise ValueError("annotated seed required")
    fixed = deepcopy(aim or {})
    plans = list(front.directions(seed, fixed))
    if not any(r["over_limit"] for _, r in feedback.paths(seed)):
        plans.extend((k, fixed) for k in ("infill", "spread", "bare"))
    arms, aliases = front.siblings(pair, [], context)
    branches = []
    trials = []

    def candidates():
        nonlocal limit
        remaining = config.solves
        for name, hints in plans:
            if stop() or not remaining or not limit:
                break
            thermal = name in ("infill", "spread", "bare")
            menu = front.first_move(name, source, cells) if thermal else None
            quota = 1 if thermal else 2
            nodes = []
            # Charge the actual attempts and solves to one shared budget. Never
            # allow the first local optimum to replace the parent of another arm.
            fresh = deepcopy(pair)
            fresh[0].pop("feedback", None)
            selected = refine(
                fresh,
                full,
                facts,
                cells,
                checks,
                heat,
                directory / name,
                min(quota, limit),
                aim=deepcopy(hints),
                expired=stop,
                exploration_config=replace(config, solves=min(quota, remaining)),
                promotions=nodes,
                options_for=menu,
            )
            if selected is fresh or "feedback" not in selected[0]:
                break
            history = selected[0]["feedback"]["steps"]
            solved = history[-1]["solves"] if history else 0
            limit -= len(history)
            remaining -= solved
            trials.append(
                dict(
                    branch=name,
                    attempts=len(history),
                    solves=solved,
                    promotions=[n.step for n in nodes],
                )
            )
            branches.append((name, nodes))
            current, duplicates = front.siblings(pair, branches, context)
            aliases.update(duplicates)
            # Late promotions first, then recover earlier verified alternatives.
            for label in reversed(list(current)):
                if label not in arms:
                    arms[label] = current[label]
                    yield label, current[label]

    if probe is None:
        probe = lambda module, s: front.placement(board, module, s)
    report = front.shortlist(
        arms,
        seeds,
        probe,
        required=required,
        expired=stop,
        exhaustive=exhaustive,
        candidates=candidates(),
        first_only=first_only,
    )
    report.update(
        context=context,
        trials=trials,
        aliases=aliases,
        geometry={k: exploration.geometry(v[0], context) for k, v in arms.items() if v},
        required=required,
        scope="placement only",
    )
    report["reserve"] = front.reserve(report)
    (directory / "frontier.json").write_text(json.dumps(report, allow_nan=False))
    return arms, report
