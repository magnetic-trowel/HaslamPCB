# SPDX-License-Identifier: GPL-3.0-or-later
"""Optional host placement veto for one independently checked isolated proposal."""

import math
from copy import deepcopy


def rejection(report, name):
    """Treat a placement probe as negative evidence only, never a route proof."""
    if len(report) != 1 or report[0].get("stage") != name:
        return "missing host stage"
    row = report[0]
    if row.get("chosen") != 0:
        return "host rejected placement"
    release = row.get("joint_release", {})
    if release.get("released"):
        return "host released stage"
    if "error" in release:
        return "unresolved host comparison"
    scores = [s for index, s in row.get("scores", ()) if index == 0]
    if len(scores) != 1:
        return "missing host score"
    score = scores[0]
    for field in ("violations", "stage_violations", "unrouted"):
        value = score.get(field)
        if type(value) not in (float, int) or not math.isfinite(value) or value < 0:
            return "invalid host score"
        if value:
            return "host " + field
    return None


def probe(board, trial, record, *, seed=0, ground="auto", pick=None):
    """Probe one rigid module with the rest of the host free to move.

    The output of stages.pick may retain a stage with unrouted connections
    when releasing it would cause illegal placement. Veto that outcome here.
    """
    if pick is None:
        from haslam.elastic.stages import pick
    module = deepcopy(trial[0])
    module.pop("alternatives", None)
    chosen, report = pick(board, [module], seed=seed, ground=ground, log=lambda _: None)
    record.update(seed=seed, scope="single_stage_placement", report=report)
    reason = rejection(report, module["name"])
    if reason:
        return reason
    if len(chosen) != 1 or chosen[0].get("name") != module["name"]:
        return "lost host stage"
    record["retained"] = True
    return None
