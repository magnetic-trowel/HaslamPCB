# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Which of several finished boards that KiCad ranks equal to keep: the one with the better routed physics.

    python -m haslam.excite.rankpick --out OUT.json [--time T] BOARD.kicad_pcb...

Scores every board with haslam.excite.rankscore in one process (its imports and compiled kernels are paid once) and writes
{"scores": {BOARD: {score, log, parts}}, "pick": index, "done": bool} after each board, so a caller that stops it keeps what was
measured. No board is started once T budget seconds have passed (haslam.budget.now: counted work in work mode); "done" says that
it ended by itself. The boards are compared all together with haslam.rank.best_scored; the first given stays when nothing decides,
so callers give them in the order of their seeds. Callers ask only about boards of equal KiCad rank (haslam.rank.board_rank):
equal open connections, so that missing copper cannot read as better copper.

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

from haslam import budget, proc, rank

MARGIN = 0.05        # the relative difference that decides, restart.py --rank-score-margin's default
SCORE_S = 600.0      # counted work: nominal seconds per board, restart.py --rank-score-s's default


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
    recs = [r or {} for r in recs]
    return rank.best_scored([r.get("score") for r in recs], margin, next((r["log"] for r in recs if r.get("log")), None))


def choose(paths, workdir, timeout, log=print):
    """(index of the board to keep, the scores) of `paths`, all of one KiCad rank, scored in a process of its own for at most
    `timeout` budget seconds. Time mode: wall seconds, and what was scored by then decides. Counted work: `timeout` is counted by
    the scoring itself; the wall clock only bounds it as a run's ceiling does, and a scoring it cut decides nothing."""
    paths = [str(p) for p in paths]
    if len(paths) < 2 or timeout <= 0:
        return 0, [None] * len(paths)
    out = Path(workdir) / "rankpick.json"
    out.unlink(missing_ok=True)
    counted = budget.work_mode()
    wall = min(timeout * (budget.CEILING_FACTOR if counted else 1.0), budget.wall_left())
    with open(Path(workdir) / "rankpick.log", "w") as f:
        p = proc.start([sys.executable, "-m", "haslam.excite.rankpick", "--out", str(out),
                        *(["--time", f"{timeout:.0f}"] if counted else []), *paths], timeout=wall,
                       stdout=f, stderr=subprocess.STDOUT)
        try:
            p.wait(timeout=max(0.0, wall))
        except subprocess.TimeoutExpired:
            log(f"physics scores of {len(paths)} boards of equal rank stopped after {wall:.0f}s")
        finally:
            if p.poll() is None:
                proc.stop(p)
    try:
        d = json.loads(out.read_text())
        got = d["scores"] if d.get("done") or not counted else {}
    except (OSError, ValueError, KeyError):
        got = {}
    recs = [got.get(x) for x in paths]
    return pick(recs), recs


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m haslam.excite.rankpick", description=__doc__.split("\n\n")[0])
    ap.add_argument("board", nargs="+")
    ap.add_argument("--out", required=True)
    ap.add_argument("--time", type=float, default=float("inf"), help="budget seconds after which no further board is scored")
    a = ap.parse_args(argv)
    got, end = {}, budget.now() + a.time

    def write(done):
        tmp = f"{a.out}.part"
        Path(tmp).write_text(json.dumps(dict(scores=got, pick=pick([got.get(x) for x in a.board]), done=done)))
        os.replace(tmp, a.out)
    for b in a.board:
        if budget.now() > end:
            break
        got[b] = score(b)
        write(False)
    write(True)
    print(json.dumps(dict(scores=got)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
