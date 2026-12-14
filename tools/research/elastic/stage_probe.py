# SPDX-License-Identifier: GPL-3.0-or-later
"""Matched first-layout and no-module placement + coarse routing probe. No electrical signoff."""
import json
import resource
import sys
import time
from haslam.elastic import stages


def probe(board, modules):
    start = time.monotonic()
    d, score = stages._board_trial(board, modules, 0, None, True)
    score.update(seconds=time.monotonic()-start, rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                 held=len(stages.stage_bodies(d)), rejected=len(d.stage_rejections))
    if not getattr(d, "physics", None):
        score["physics"] = None
    if not score["thermal_targets"]:
        score["thermal"] = None
    return score


if __name__ == "__main__":
    print(json.dumps(probe(sys.argv[1], stages.load_specs(sys.argv[2]) if len(sys.argv) > 2 else [])))
