#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The feasibility check (haslam.feasibility) over the benchmark's prepared task inputs.

    scan.py run --boards LIST --out DIR [--cache DIR]    # one job's boards: DIR/boards/<id>.json
    scan.py summarize --out DIR [--store ~/haslam-baselines]   # DIR/flagged.csv, DIR/summary.json
    scan.py rules --boards LIST --out DIR [--corpus ~/haslam-boards] [--sources DIR] [-j N]
        # are the tasks' rules the designs' own? DIR/rules/<id>.json, DIR/rules.csv, DIR/changes/<id>.json

Per board and task kind, the newest prepared task in the haslamres task cache that holds that kind's input
(haslamres.task_cache_root(): one folder per board files, harness, KiCad and the inputs a job asked for, so one
folder may hold only some kinds) is checked as the benchmark runs it:
- route: route/input, nothing moves, the reference layout (reference/) for check 3;
- joint-fixed: place-fixed/input, the unlocked parts move.
rules compares each corpus board's rules with what its author's files state, what its source file says (the corpus's
source.* file, or SOURCES/<id>/ holding one project file read at the board's pinned commit) and what the human copper
keeps (haslam.feasibility.mismatch), and writes the correcting change set of every mismatched board, for a person or
the commanding LLM to look at before it goes into the results store as boards/<id>/overrides/<name>.json.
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


def _rules_one(job):
    bid, corpus, sources, out, by = job
    from haslam.feasibility.mismatch import DIMS, check, correction
    d = Path(corpus).expanduser() / "boards" / bid
    row = json.loads((d / "row.json").read_text())
    board = d / "board.kicad_pcb"
    src = next(iter(sorted(d.glob("source.*"))), None)
    where = f"{row['repo']} {row['pcb_path']} at {str(row.get('commit') or row.get('archive_sha256'))[:12]}"
    if sources and (Path(sources) / bid).is_dir():
        src = next(p for p in sorted((Path(sources) / bid).iterdir()) if p.is_file())
        where = f"{row['repo']} {src.name} at {str(row.get('commit'))[:12]}"
    try:
        rep = check(board, board, author=board, source=src, human_drc=d / "drc.json")
        cs = correction(rep, board, where, by)
    except Exception as e:   # noqa: BLE001 - recorded per board
        rep, cs = dict(error=f"{type(e).__name__}: {e}", trace=traceback.format_exc(limit=4)), None
    (out / "rules" / f"{bid}.json").write_text(json.dumps(dict(rep, provenance=where), indent=1) + "\n")
    if cs:
        (out / "changes" / f"{bid}.json").write_text(json.dumps(cs, indent=1) + "\n")
    rows = [dict(board=bid, rule=k, verdict=x["verdict"], task=x["task"], stated_by=x["stated_by"], source=x["source"],
                 users=x["human"]["users"], finer=x["human"]["below"], tightest=x["human"]["min"],
                 most_often=x["human"]["kept_among_below"])
            for k in DIMS if (x := rep.get("rules", {}).get(k)) and x["verdict"] != "ok"]
    return bid, rep.get("error"), rows, rep.get("broken_by_human") or []


def rules(a):
    from multiprocessing import Pool
    out = Path(a.out)
    for sub in ("rules", "changes"):
        (out / sub).mkdir(parents=True, exist_ok=True)
    ids = [l.split("#")[0].strip() for l in Path(a.boards).read_text().splitlines() if l.split("#")[0].strip()]
    rows, errs, broken = [], [], 0
    with Pool(a.jobs, maxtasksperchild=8) as pool:
        for bid, err, rs, bad in pool.imap_unordered(_rules_one, [(b, a.corpus, a.sources, out, a.by) for b in ids]):
            rows += rs
            errs += [(bid, err)] if err else []
            broken += bool(bad)
    rows.sort(key=lambda r: (r["board"], r["rule"]))
    with open(out / "rules.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["board", "rule", "verdict", "task", "stated_by", "source", "users", "finer",
                                           "tightest", "most_often"])
        w.writeheader()
        w.writerows(rows)
    print(json.dumps(dict(boards=len(ids), errors=errs, corrected=len(list((out / "changes").glob("*.json"))),
                          human_breaks_a_mismatched_rule=broken), indent=1))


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
    t = sub.add_parser("rules")
    t.add_argument("--boards", required=True)
    t.add_argument("--out", required=True)
    t.add_argument("--corpus", default="~/haslam-boards")
    t.add_argument("--sources", help="DIR/<board id>/<one project file fetched at the pinned commit>")
    t.add_argument("--by", default="commanding session", help="who decides (recorded in each change)")
    t.add_argument("-j", "--jobs", type=int, default=4)
    a = ap.parse_args()
    dict(run=run, summarize=summarize, rules=rules)[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
