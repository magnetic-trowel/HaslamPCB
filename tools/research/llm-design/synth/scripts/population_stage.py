# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Deliver evolutionary host challengers through the same fabrication gates as routed seeds."""
import argparse
import os
from pathlib import Path
import subprocess

from haslam.stage import production
from size_search import gates


def finish(source, target, seed):
    env = dict(os.environ, HASLAM_STAGE_DELIVERY="1", EVAL_ONLY="0", EVAL="1", HASLAM_EVAL="0")
    env.pop("HASLAM_POWER_MODULES", None)
    with (target / "layout.log").open("w") as log:
        done = subprocess.run(["bash", str(Path(__file__).with_name("layout.sh")),
                               str(source), str(target), str(seed)],
                              stdout=log, stderr=subprocess.STDOUT, env=env)
    if done.returncode:
        return "delivery failed, see " + str(target / "layout.log")
    failures = [reason for ok, reason in gates(target, require_modules=True).values() if not ok]
    return ", ".join(failures)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("parent", type=Path)
    p.add_argument("root", type=Path)
    p.add_argument("--seed", type=int, required=True)
    p.add_argument("--count", type=int, required=True)
    p.add_argument("--seconds", type=int, required=True)
    p.add_argument("--synthesized", action="store_true")
    p.add_argument("--recover-return", action="store_true")
    a = p.parse_args()
    if a.recover_return:
        production.recover_return(a.source,a.parent,a.root,finish,seed=a.seed)
        return
    production.challenge(a.source, a.parent, a.root, finish,
                         seed=a.seed, count=a.count, seconds=a.seconds, synthesized=a.synthesized)


if __name__ == "__main__":
    main()
