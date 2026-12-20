#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The feasibility check (haslam.feasibility) over the benchmark's prepared task inputs.

    scan.py run --boards LIST --out DIR [--cache DIR]    # one job's boards: DIR/boards/<id>.json
    scan.py summarize --out DIR [--store ~/haslam-baselines]   # DIR/flagged.csv, DIR/summary.json

Per board and task kind, the newest prepared task in the haslamres task cache that holds that kind's input
(haslamres.task_cache_root(): one folder per board files, harness, KiCad and the inputs a job asked for, so one
folder may hold only some kinds) is checked as the benchmark runs it:
- route: route/input, nothing moves, the reference layout (reference/) for check 3;
- joint-fixed: place-fixed/input, the unlocked parts move.
summarize lists every board with a blocking finding, its codes, the relaxations proposed with their fab class,
the check's seconds, and the CPU the stored haslam runs of that board took (what a stop saves per run).
"""
import argparse
import csv
import json
import os
import statistics
import sys
import time
import traceback
from pathlib import Path


def _cache_root(a):
    if a.cache:
        return Path(a.cache)
    root = os.environ.get("HASLAMRES_TASK_CACHE")
    return Path(root) if root else Path("/var/tmp") / os.environ.get("USER", "") / "haslamres-task-cache"


KINDS = (("route", "route/input", "none", "reference"),
         ("joint-fixed", "place-fixed/input", "unlocked", "place-fixed/reference"))


def newest(cache, bid, sub=None):
    """The newest prepared task of the board in the cache (holding sub/board.kicad_pcb when sub is given)."""
    ds = [d for d in cache.glob(bid + ".*") if d.name.rsplit(".", 1)[0] == bid and (d / "task.json").exists()
          and (sub is None or (d / sub / "board.kicad_pcb").exists())]
    return max(ds, key=lambda d: (d / "task.json").stat().st_mtime) if ds else None


def run(a):
    from haslam.feasibility import check
    cache = _cache_root(a)
    out = Path(a.out) / "boards"
    out.mkdir(parents=True, exist_ok=True)
    for bid in [l.strip() for l in Path(a.boards).read_text().splitlines() if l.strip()]:
        dst = out / f"{bid}.json"
        if dst.exists():
            continue
        d = newest(cache, bid)
        rec = dict(board=bid, task_dir=str(d) if d else None, task_dirs={}, kinds={})
        if d is None:
            rec["error"] = "no prepared task in the cache"
        else:
            for kind, sub, mov, rsub in KINDS:
                dk = newest(cache, bid, sub)
                if dk is None:
                    continue
                rec["task_dirs"][kind] = str(dk)
                inp, kref = dk / sub / "board.kicad_pcb", dk / rsub / "board.kicad_pcb"
                t = time.perf_counter()
                try:
                    rec["kinds"][kind] = check(inp, reference=kref if kref.exists() else None,
                                               movable=mov)
                except Exception as e:   # noqa: BLE001 - recorded per board
                    rec["kinds"][kind] = dict(error=f"{type(e).__name__}: {e}", trace=traceback.format_exc(limit=4),
                                              seconds=round(time.perf_counter() - t, 3))
        dst.write_text(json.dumps(rec, default=str) + "\n")
        print(bid, {k: (v.get("blocked"), v.get("seconds")) for k, v in rec["kinds"].items()}, flush=True)


def _cpu(store, bid):
    """Median CPU s of the stored non-human runs of the board, and their count."""
    cs = []
    for rj in (store / "boards" / bid / "runs").glob("*/run.json"):
        try:
            r = json.loads(rj.read_text())
        except (OSError, ValueError):
            continue
        if str(r.get("method_name", "")).startswith("human"):
            continue
        c = (r.get("method_usage") or {}).get("cpu_s")
        if c:
            cs.append(c)
    return (round(statistics.median(cs)) if cs else None), len(cs)


def summarize(a):
    out = Path(a.out)
    store = Path(a.store).expanduser()
    rows, secs, n, errs = [], [], 0, []
    for f in sorted((out / "boards").glob("*.json")):
        rec = json.loads(f.read_text())
        n += 1
        for kind, rep in rec["kinds"].items():
            if "error" in rep:
                errs.append((rec["board"], kind, rep["error"]))
                continue
            secs.append(rep["seconds"])
            if not rep["blocked"]:
                continue
            cpu, nr = _cpu(store, rec["board"])
            for fd in rep["findings"]:
                if fd["severity"] != "block":
                    continue
                rel = [r for r in fd.get("relaxations") or [] if r.get("value") is not None]
                rows.append(dict(board=rec["board"], kind=kind, code=fd["code"], objects=" ".join(fd["objects"][:6]),
                                 message=fd["message"][:400],
                                 relaxations=" | ".join(f"{r['rule']} {r['value']} [{r.get('fab_class')}]"
                                                        for r in rel[:5]),
                                 seconds=rep["seconds"], stored_run_cpu_s=cpu, stored_runs=nr))
    with open(out / "flagged.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]) if rows else ["board"])
        w.writeheader()
        w.writerows(rows)
    secs.sort()
    q = (lambda p: secs[min(len(secs) - 1, int(p * len(secs)))]) if secs else (lambda p: None)
    flagged = {}
    for r in rows:
        flagged.setdefault(r["kind"], set()).add(r["board"])
    s = dict(boards=n, checks=len(secs), errors=len(errs), error_list=errs[:20],
             flagged={k: len(v) for k, v in flagged.items()},
             codes={c: len({(r["board"], r["kind"]) for r in rows if r["code"] == c}) for c in {r["code"] for r in rows}},
             seconds=dict(p50=q(0.5), p90=q(0.9), p99=q(0.99), max=secs[-1] if secs else None,
                          total=round(sum(secs), 1)))
    (out / "summary.json").write_text(json.dumps(s, indent=1) + "\n")
    print(json.dumps(s, indent=1))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--boards", required=True)
    r.add_argument("--out", required=True)
    r.add_argument("--cache")
    s = sub.add_parser("summarize")
    s.add_argument("--out", required=True)
    s.add_argument("--store", default="~/haslam-baselines")
    a = ap.parse_args()
    (run if a.cmd == "run" else summarize)(a)


if __name__ == "__main__":
    sys.exit(main())
