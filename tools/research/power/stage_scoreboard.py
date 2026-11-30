# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Converter scoreboard (PST6, docs/topics/architecture/power-stage-synthesis.md): every commutation cell's stage
terms, for the human layout and a method's stored runs, under ONE evaluator (the code this script runs from).

    stage_scoreboard.py OUT.jsonl BOARD [--method 85993b60] [--attempts 0,1] [--no-human] [--board-file PATH:ARM]

PYTHONPATH = this checkout's haslam/src; KiCad env (HASLAM_KICAD_WRAP). One JSON line per (board, arm, attempt):
cells (haslam.excite.hotloop rows: state, L_loop_nH, R_loop_mohm, overshoot_V) and, per cell, the loss-scope
observations it owns (loss.loop, loss.loop_ac, loss.copper_ac, loss.swnode, overshoot.peak, temp.junction) as
typ / worst / bound / open. Each board is scored with its stored KiCad DRC report (so open cells are open), and at
the evaluator's default cell pitch (no coarsening). A line already in OUT without an error is not redone.
"""
import argparse
import glob
import gzip
import json
import os
import shutil
import sys
import tempfile
import time
import traceback
from pathlib import Path

RESULTS = Path(os.environ.get("HASLAM_RESULTS", Path.home() / "haslam-baselines"))
CORPUS = Path(os.environ.get("HASLAM_CORPUS", Path.home() / "haslam-boards"))
TERMS = ("loss.loop", "loss.loop_ac", "loss.copper_ac", "loss.swnode", "overshoot.peak", "temp.junction")


def _newest(paths):
    paths = [p for p in paths if os.path.exists(p)]
    return max(paths, key=os.path.getmtime) if paths else None


def items_for(board, method, attempts, human=True, extra=()):
    """[(arm, attempt, board file, drc report or None)]"""
    out = []
    runs = RESULTS / "boards" / board / "runs"
    if human:
        h = sorted(glob.glob(str(runs / "human.*.a0")))
        drc = _newest(glob.glob(str(Path(h[-1]) / "evals" / "*.drc.json.gz"))) if h else None
        out.append(("human", "-", str(CORPUS / "boards" / board / "board.kicad_pcb"), drc))
    for a in attempts:
        for d in sorted(glob.glob(str(runs / f"*.{method}*.a{a}"))):
            ev = Path(d) / "evals"
            drc = _newest(glob.glob(str(ev / "*.routing-drc.json.gz")) + glob.glob(str(ev / "*.drc.json.gz")))
            out.append((method, str(a), str(Path(d) / "output.kicad_pcb.gz"), drc))
    for spec in extra:
        p, arm = spec.rsplit(":", 1)
        out.append((arm, "-", p, None))
    return out


def _unzip(src, dst):
    if str(src).endswith(".gz"):
        with gzip.open(src) as f, open(dst, "wb") as g:
            shutil.copyfileobj(f, g)
    else:
        shutil.copy2(src, dst)


def score(path, drc):
    """One board under the evaluator: {cells: [...], terms: {cell: {id: {...}}}, notes}."""
    from haslam.excite.evaluate import evaluate
    ev = evaluate(str(path), scope="losses", drc=drc if drc else False, log=lambda *a: None)
    terms = {}
    for o in ev.get("observations") or []:
        if o.get("id") not in TERMS:
            continue
        sc = o.get("scope") or {}
        cell = sc.get("from_struct") or sc.get("struct") or o.get("label", "")[:60]
        vals = sorted(v for v in (o.get("values") or []) if v is not None)
        terms.setdefault(cell, {}).setdefault(o["id"], []).append(dict(
            typ=o.get("typ"), worst=o.get("worst"), median=vals[len(vals) // 2] if vals else None,
            bound=o.get("bound"), unit=o.get("unit"), open=bool(o.get("open")), label=o.get("label", "")[:80]))
    cells = []
    for r in ev.get("cells") or []:
        cells.append({k: r.get(k) for k in ("source", "state", "why", "L_loop_nH", "R_loop_mohm", "overshoot_V",
                                            "R_harmonics", "window")})
    return dict(cells=cells, terms=terms, evaluator_notes=(ev.get("notes") or [])[:20])


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("board")
    ap.add_argument("--method", default="85993b60", help="stored method id prefix (default: control-w48 staged)")
    ap.add_argument("--attempts", default="0,1")
    ap.add_argument("--no-human", action="store_true")
    ap.add_argument("--board-file", action="append", default=[], help="PATH:ARM, an extra board to score")
    a = ap.parse_args(argv)
    done = set()
    if os.path.exists(a.out):
        for line in open(a.out):
            r = json.loads(line)
            if "error" not in r:
                done.add((r["arm"], r["attempt"]))
    tmp = Path(os.environ.get("HASLAMQ_SCRATCH") or tempfile.mkdtemp())
    items = items_for(a.board, a.method, [x for x in a.attempts.split(",") if x], not a.no_human, a.board_file)
    with open(a.out, "a") as fh:
        for arm, att, src, drc in items:
            if (arm, att) in done:
                continue
            rec = dict(board=a.board, arm=arm, attempt=att, src=str(src), drc=drc)
            t0 = time.time()
            try:
                d = tmp / f"{arm}-{att}"
                d.mkdir(parents=True, exist_ok=True)
                p = d / "board.kicad_pcb"
                _unzip(src, p)
                drc_p = None
                if drc:
                    drc_p = d / "drc.json"
                    _unzip(drc, drc_p)
                rec.update(score(p, str(drc_p) if drc_p else None))
            except Exception as e:  # noqa: BLE001 (one board's failure is recorded, the rest go on)
                rec["error"] = f"{type(e).__name__}: {e}"[:300]
                rec["tb"] = traceback.format_exc()[-800:]
            rec["s"] = round(time.time() - t0, 1)
            fh.write(json.dumps(rec, default=str) + "\n")
            fh.flush()


if __name__ == "__main__":
    sys.exit(main())
