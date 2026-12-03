# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Replay the `balance` post step on finished runs of a control arm, without routing again.

    python balance_replay.py SRC_RESULTS BOARD SEED [--control rwrz+neck_selective] [--arm rwrz+neck_selective+balance]

Runs in the haslam venv (PYTHONPATH=<repo>/haslam/src). SRC_RESULTS holds a finished control run
(<control>/<board>/s<seed>/ with board.kicad_pcb, in/, report.json, metrics.json: a results folder of another
checkout). Copies it to this harness's results/<control>/... and rescored there (run_arm --rescore), and to
results/<arm>/... where haslam_arms.balance_post (pad_balance and the harness DRC gate) runs on the control's
final board before the same rescore. The arm's routing and earlier post steps are the control's: the router is
deterministic per board and seed (PYTHONHASHSEED=0, one worker; README "Selective necks": same routed boards across
neck arms), and balance is the last post step, so this equals running the arm when the routing reproduces.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import haslam_arms as HA  # noqa: E402
import run_arm as RA  # noqa: E402

KEEP = ("board.kicad_pcb", "metrics.json", "report.json", "log.txt")


def copy_run(src, dst):
    if dst.exists():
        shutil.rmtree(dst)
    dst.mkdir(parents=True)
    for n in KEEP:
        if (src / n).exists():
            shutil.copy2(src / n, dst / n)
    shutil.copytree(src / "in", dst / "in")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("src")
    ap.add_argument("board")
    ap.add_argument("seed", type=int)
    ap.add_argument("--control", default="rwrz+neck_selective")
    ap.add_argument("--arm", default="rwrz+neck_selective+balance")
    a = ap.parse_args(argv)
    src = Path(a.src) / a.control / a.board / f"s{a.seed}"
    res = HERE / "results"
    ctl = res / a.control / a.board / f"s{a.seed}"
    arm = res / a.arm / a.board / f"s{a.seed}"
    copy_run(src, ctl)
    copy_run(src, arm)
    inp = arm / "in" / f"{a.board}.kicad_pcb"
    wd = arm / "post"
    wd.mkdir(exist_ok=True)
    kept, rep = HA.balance_post(inp, arm / "board.kicad_pcb", wd)
    if Path(kept).resolve() != (arm / "board.kicad_pcb").resolve():
        shutil.copy2(kept, arm / "board.kicad_pcb")
    m = json.loads((arm / "metrics.json").read_text())
    m.update(arm=a.arm, command=RA.arms()[a.arm]["command"] + " (replayed: balance_replay.py on the control's board)",
             balance_post=rep)
    (arm / "metrics.json").write_text(json.dumps(m, indent=1) + "\n")
    for d in (ctl, arm):
        rm = RA.run(json.loads((d / "metrics.json").read_text())["arm"], a.board, a.seed, results=res, rescore=True)
        if d == arm:
            rm["balance_post"] = rep
            (d / "metrics.json").write_text(json.dumps(rm, indent=1) + "\n")
        print(d.relative_to(res), rm.get("n_errors"), rm.get("unrouted"), rm.get("tombstone", {}).get("warnings"),
              rm.get("tombstone_physics", {}).get("warnings"), rm.get("balance", {}).get("physics_warnings"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
