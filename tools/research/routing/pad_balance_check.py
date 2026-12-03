# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""`python -m haslam.route.pad_balance check` as JSON: the land-balance judge, report only (nothing changed).

    pad_balance_check.py BOARD.kicad_pcb OUT.json [--ramp K/s]

OUT: pad_balance.summary (parts, ratio / physics warnings, would-be remedies neck / widen / patch / combo / hazard),
hazards counted by cause (the `hazard` text of each part no remedy balances, numbers removed), and the failing rows.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path


def cause(text):
    """A hazard's cause without its numbers (so parts with the same reason count together)."""
    t = re.sub(r"\([^)]*\d[^)]*\)", "", str(text or "?"))          # parenthesised numbers ("best 0.32 K, from 0.71")
    t = re.sub(r"\d+(\.\d+)?", "#", t)
    return re.sub(r"\s+", " ", t).strip() or "?"


def main(argv=None):
    from haslam.route import pad_balance as PB
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("board")
    ap.add_argument("out")
    ap.add_argument("--ramp", type=float, default=None)
    a = ap.parse_args(argv)
    opts = dict(ramp=a.ramp, len_max=PB.DEFAULTS["len_max"], margin=PB.DEFAULTS["margin"], legal=False)
    _n, rows = PB.plan(a.board, opts, PB.load_injections(None))
    causes = Counter(cause(r.get("hazard")) for r in rows if r.get("action") == "hazard")
    fail = [{k: r.get(k) for k in ("ref", "size", "kind", "dt", "allow", "ramp", "ratio", "physics", "action", "hazard")}
            for r in rows if r.get("physics") or r.get("ratio")]
    Path(a.out).write_text(json.dumps(dict(summary=PB.summary(rows), hazards_by_cause=dict(causes), failing=fail),
                                      indent=1, default=str))
    print(json.dumps(PB.summary(rows)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
