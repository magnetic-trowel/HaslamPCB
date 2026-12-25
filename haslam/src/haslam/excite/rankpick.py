# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Which of several finished boards that KiCad ranks equal to keep: the one with the better routed physics.

    python -m haslam.excite.rankpick --out OUT.json BOARD.kicad_pcb...

Scores every board with haslam.excite.rankscore in one process (its imports and compiled kernels are paid once) and writes
{"scores": {BOARD: {score, log, parts}}, "pick": index} after each board, so a caller that stops it keeps what was measured.
The boards are compared in the order given with haslam.rank.score_decides: a later one replaces an earlier one only when its
score is clearly better, so the first stays when nothing decides. Callers ask only about boards of equal KiCad rank
(haslam.rank.board_rank): equal open connections, so that missing copper cannot read as better copper.

Users: haslam.route.portfolio (choose, below) and tools/haslamres/restart.py (the command)."""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from haslam import proc, rank

MARGIN = 0.05        # the relative difference that decides, restart.py --rank-score-margin's default


def score(path):
    """rankscore's {score, log, parts} of one board; {"error": ...} when it has none."""
    from . import rankscore
    try:
        with tempfile.TemporaryDirectory(prefix="haslam-rank-") as d, contextlib.redirect_stdout(io.StringIO()):
            f = Path(d) / "score.json"
            rankscore.main([str(path), "--score-out", str(f)])
            return json.loads(f.read_text())
    except (Exception, SystemExit) as e:  # noqa: BLE001 - an unscored board never decides, and never ends the run
        return dict(error=f"{type(e).__name__}: {e}"[:300])


def pick(recs, margin=MARGIN):
    """The index of the board to keep among `recs` (score() of each, None: not scored), the first unless one decides."""
    best = 0
    for i in range(1, len(recs)):
        a, b = recs[best] or {}, recs[i] or {}
        if rank.score_decides(a.get("score"), b.get("score"), margin, b.get("log") or a.get("log"))[1]:
            best = i
    return best


def choose(paths, workdir, timeout, log=print):
    """(index of the board to keep, the scores) of `paths`, all of one KiCad rank, scored in a process of its own for at most
    `timeout` wall seconds. Boards it did not reach have no score and do not decide."""
    paths = [str(p) for p in paths]
    if len(paths) < 2 or timeout <= 0:
        return 0, [None] * len(paths)
    out = Path(workdir) / "rankpick.json"
    out.unlink(missing_ok=True)
    with open(Path(workdir) / "rankpick.log", "w") as f:
        p = proc.start([sys.executable, "-m", "haslam.excite.rankpick", "--out", str(out), *paths], timeout=timeout,
                       stdout=f, stderr=subprocess.STDOUT)
        try:
            p.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            log(f"physics scores of {len(paths)} boards of equal rank stopped after {timeout:.0f}s")
        finally:
            if p.poll() is None:
                proc.stop(p)
    try:
        got = json.loads(out.read_text())["scores"]
    except (OSError, ValueError, KeyError):
        got = {}
    recs = [got.get(x) for x in paths]
    return pick(recs), recs


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m haslam.excite.rankpick", description=__doc__.split("\n\n")[0])
    ap.add_argument("board", nargs="+")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    got = {}
    for b in a.board:
        got[b] = score(b)
        tmp = f"{a.out}.part"
        Path(tmp).write_text(json.dumps(dict(scores=got, pick=pick([got.get(x) for x in a.board]))))
        os.replace(tmp, a.out)
    print(json.dumps(dict(scores=got)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
