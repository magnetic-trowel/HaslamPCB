# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Command line of the feasibility check and of the rule-change records.

    python -m haslam.feasibility check BOARD [--reference HUMAN] [--fab NAME] [--movable unlocked|none]
                                             [-o FINDINGS.json]
    python -m haslam.feasibility apply BOARD CHANGES.json OUTDIR

`check` prints the report (JSON, last line) and writes it to -o; exit 0 when nothing blocks, 4 when a finding
blocks (the board cannot be built under its rules: see `findings[].relaxations`), 2 on an error.
`apply` writes a copy of BOARD with its project files, the rule changes of CHANGES.json applied to the copy's
.kicad_pro / .kicad_dru, and the record of them (haslam-overrides.json) beside it (haslam.feasibility.overrides).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def main(argv=None):
    ap = argparse.ArgumentParser(prog="haslam.feasibility")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check", help="the feasibility report of a board")
    c.add_argument("board")
    c.add_argument("--reference", help="a human layout of the board (check 3)")
    c.add_argument("--fab", help="fab profile (haslam.route.fab; default: the board's HASLAM_FAB, else haslam's)")
    c.add_argument("--movable", default="unlocked", choices=("unlocked", "none"),
                   help="unlocked: a placement task (unlocked parts move); none: a routing task")
    c.add_argument("-o", "--output")
    a_ = sub.add_parser("apply", help="write a copy of a board with recorded rule changes")
    a_.add_argument("board")
    a_.add_argument("changes")
    a_.add_argument("outdir")
    a = ap.parse_args(argv)
    if a.cmd == "check":
        from .core import check
        try:
            rep = check(a.board, reference=a.reference, fab=a.fab, movable=a.movable,
                        log=lambda m: print(m, file=sys.stderr, flush=True))
        except Exception as e:  # noqa: BLE001
            rep = dict(status="error", error=f"{type(e).__name__}: {e}")
            print(json.dumps(rep))
            return 2
        text = json.dumps(rep, default=str)
        if a.output:
            Path(a.output).write_text(text + "\n")
        print(text)
        return 4 if rep["blocked"] else 0
    from .overrides import apply
    out = apply(a.board, json.loads(Path(a.changes).read_text()), a.outdir)
    print(json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
