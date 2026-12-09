# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Converter scoreboard (PST6, docs/topics/architecture/power-stage-synthesis.md): every commutation cell's stage
terms, for the human layout and a method's stored runs, under ONE evaluator (the code this script runs from).

    stage_scoreboard.py OUT.jsonl BOARD [--method 85993b60] [--attempts 0,1] [--no-human] [--board-file PATH:ARM]

PYTHONPATH = this checkout's haslam/src; KiCad env (HASLAM_KICAD_WRAP). One JSON line per (board, arm, attempt):
per commutation cell the compact stage view of stage_terms.py (cell row, layout watts and its terms, limit u's:
overshoot, junction temperature, pickup, supply, cable CM, and with --wideband radiated loop emission and edge
pickup), from the full-scope evaluator. Each board is scored with its stored KiCad DRC report (so open cells are
open), at the evaluator's default cell pitch (no coarsening). A line already in OUT without an error is not redone.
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


def score(path, drc, wideband=False, facts=None):
    """One board under the evaluators: {cells: {cell id: compact view}} (stage_terms, full scope; wideband optional).
    `facts`: operating facts given to the evaluator (as search.py --facts), else the board's own."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import stage_terms as ST
    from p2_stage import _compact
    from haslam.board.kicad_file import load
    from haslam.circuit.brief import build
    from haslam.excite.evaluate import evaluate
    ev = evaluate(str(path), drc=drc if drc else False, log=lambda *a: None, **({"intent": facts} if facts else {}))
    wb = None
    if wideband:
        from haslam.excite import wideband as WB
        wb = WB.evaluate(str(path), log=lambda *a: None)
    ids = [s["id"] for s in build(load(path), facts=False).get("structures") or [] if s.get("kind") == "commutation_cell"]
    out = {}
    for cid in ids:
        v = ST.full_view(ev, cid)
        if wb is not None:
            v["wideband"] = ST.wideband_view(wb, cid)
        out[cid] = _compact(v)
    return dict(cells=out, evaluator_notes=(ev.get("notes") or [])[:20])


def _memory_cap(out, rec_base, cap_gb):
    """Stop the job when this process's resident memory passes cap_gb (the user's limit for the shared host): a
    'memory cap' error line is written so the board is counted as excluded, not lost."""
    import threading

    def rss_gb():
        try:
            for line in open("/proc/self/status"):
                if line.startswith("VmRSS:"):
                    return int(line.split()[1]) / 1048576
        except OSError:
            return 0.0
        return 0.0

    def watch():
        while True:
            g = rss_gb()
            if g > cap_gb:
                with open(out, "a") as fh:
                    fh.write(json.dumps(dict(rec_base, error=f"memory cap: {g:.1f} GB resident > {cap_gb:g} GB")) + "\n")
                os._exit(3)
            time.sleep(5)
    threading.Thread(target=watch, daemon=True).start()


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("board")
    ap.add_argument("--method", default="85993b60", help="stored method id prefix (default: control-w48 staged)")
    ap.add_argument("--attempts", default="0,1")
    ap.add_argument("--no-human", action="store_true")
    ap.add_argument("--board-file", action="append", default=[], help="PATH:ARM, an extra board to score")
    ap.add_argument("--wideband", action="store_true", help="also the wideband evaluator (radiated, edge pickup)")
    ap.add_argument("--arm", default="", help="only this arm: human, or METHOD:ATTEMPT (one job per arm)")
    ap.add_argument("--mem-cap-gb", type=float, default=0.0, help="stop (and record 'memory cap') past this RSS")
    ap.add_argument("--facts", default="", help="operating facts JSON given to the evaluator (as search.py --facts), "
                                                "so a yardstick is judged at the same operating point as the search")
    ap.add_argument("--thermal-facts", action="store_true",
                    help="add the cells' datasheet thermal facts to the evaluator's facts (as search.py --thermal-facts)")
    ap.add_argument("--set-value", action="append", default=[], metavar="REF=VALUE",
                    help="a part value written on the scored copy (as search.py --set-value)")
    a = ap.parse_args(argv)
    facts = None
    if a.facts:
        from haslam.intent.facts import facts_of
        facts = facts_of(json.loads(Path(a.facts).read_text()))
    done = set()
    if os.path.exists(a.out):
        for line in open(a.out):
            r = json.loads(line)
            if "error" not in r:
                done.add((r["arm"], r["attempt"]))
    tmp = Path(os.environ.get("HASLAMQ_SCRATCH") or tempfile.mkdtemp())
    items = items_for(a.board, a.method, [x for x in a.attempts.split(",") if x], not a.no_human, a.board_file)
    if a.arm:
        items = [it for it in items if (it[0] == "human" and a.arm == "human") or f"{it[0]}:{it[1]}" == a.arm]
    with open(a.out, "a") as fh:
        for arm, att, src, drc in items:
            if (arm, att) in done:
                continue
            rec = dict(board=a.board, arm=arm, attempt=att, src=str(src), drc=drc)
            if a.mem_cap_gb:
                _memory_cap(a.out, rec, a.mem_cap_gb)
            t0 = time.time()
            try:
                d = tmp / f"{arm}-{att}"
                d.mkdir(parents=True, exist_ok=True)
                p = d / "board.kicad_pcb"
                _unzip(src, p)
                # the board's own project rules (.kicad_pro/.kicad_dru) beside the scored copy, as search.py does for
                # its trials: KiCad's refill (zone fills the evaluator reads) and the DRC then use the board's rules,
                # not KiCad's defaults, so a yardstick and a search trial are judged on the same rules
                sys.path.insert(0, str(Path(__file__).resolve().parent))
                from p2_stage import set_project, with_project
                set_project(a.board)
                with_project(p)
                drc_p = None
                if drc:
                    drc_p = d / "drc.json"
                    _unzip(drc, drc_p)
                if a.set_value:
                    sys.path.insert(0, str(Path(__file__).resolve().parent))
                    from search import set_values
                    set_values(p, dict(kv.split("=", 1) for kv in a.set_value))
                    rec["set_values"] = a.set_value
                if facts:
                    rec["facts"] = a.facts
                f_ev = facts
                if a.thermal_facts:
                    sys.path.insert(0, str(Path(__file__).resolve().parent))
                    from search import evaluator_facts
                    from haslam.board.kicad_file import load as _load
                    from haslam.circuit.brief import build as _build
                    bb = _load(str(p))
                    cs = [s_ for s_ in _build(bb, facts=False).get("structures") or []
                          if s_.get("kind") == "commutation_cell"]
                    f_ev = evaluator_facts(src, bb, cs, base=facts)
                    rec["thermal_facts"] = True
                rec.update(score(p, str(drc_p) if drc_p else None, a.wideband, f_ev))
            except Exception as e:  # noqa: BLE001 (one board's failure is recorded, the rest go on)
                rec["error"] = f"{type(e).__name__}: {e}"[:300]
                rec["tb"] = traceback.format_exc()[-800:]
            rec["s"] = round(time.time() - t0, 1)
            fh.write(json.dumps(rec, default=str) + "\n")
            fh.flush()


if __name__ == "__main__":
    sys.exit(main())
