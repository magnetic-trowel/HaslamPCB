# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Matched-budget replay on a directory of *released* starts.

For each input directory, compute one menu, then remeasure the union of
the original and augmented shortlists once. The two arms retain the same
number of slots. No editor runs unless a trusted absolute CLI is supplied.
This diagnostic is deliberately outside the distributable reviewer wheel.
"""
import argparse
import json
import math
from pathlib import Path
from subprocess import run
import sys
from time import perf_counter

HOST = Path(__file__).resolve().parents[3]/"review_trials.py"
SOURCES = {"contact-channels","contact-transfer","contact-reflow","contact-compact",
           "contact-reference","contact-layers"}


def shortlist(report,count):
    variants = report["assist"]["variants"]
    control = [v for v in variants if v.get("source") not in SOURCES]
    if count<1 or len(control)<count:
        raise ValueError("need a positive common budget available in both menus")
    menus = {"control":control[:count],"augmented":variants[:count]}
    return {k:[v["id"] for v in rows] for k,rows in menus.items()}


def assess(arms,result,comparison):
    from haslam_review.review.trade import rank
    by_id = {row["id"]:key for key,row in result["rows"].items() if key!="input" and row.get("id")}
    records = comparison.get("records",{})
    axis = "layout_W" if "layout_W" in records.get("input",{}).get("samples",{}) else "probe_W"
    def record(key):
        native = result["rows"][key]
        measured = records.get(key,{})
        issues = list(comparison.get("unresolved",{}).get(key,measured.get("issues",[])))
        values = measured.get("samples",{}).get(axis)
        if not values or not all(math.isfinite(x) for x in values):
            issues.append("no finite "+axis)
        eligible = native["status"]=="checked" and not issues
        return dict(native=native["status"],issues=issues,missing=measured.get("missing",[]),
                    eligible=eligible,nominal_W=values[-1] if eligible else None,
                    samples=measured.get("samples",{}))
    rows = {k:record(k) for k in ["input",*by_id.values()]}
    view = {}
    for name,ids in arms.items():
        keys = [by_id[i] for i in ids]
        eligible = [k for k in ["input",*keys] if rows[k]["eligible"]]
        best = min(eligible,key=lambda k:rows[k]["nominal_W"],default=None)
        available = {k:records[k] for k in ["input",*keys] if k in records and rows[k]["native"]=="checked"}
        choice = rank(available,"input",prefer=axis) if "input" in available else {}
        view[name] = dict(trials=keys,valid=sum(rows[k]["eligible"] for k in keys),
                          nominal_minimum=best,recommended=choice.get("recommended"),
                          frontier=choice.get("frontier",[]),unresolved=choice.get("unresolved",{}))
    return dict(axis=axis,rows=rows,arms=view,
                scope="Equal trial counts. Keep the unedited input, interval recommendation, frontier and nominal minimum. "
                      "Missing is unknown. "
                      "Read the full comparison for mesh, pickup, return and assembly trade-offs.")


def replay(source,out,args):
    out.mkdir(parents=True,exist_ok=False)
    board = source/"board.kicad_pcb"
    common = [board,"--loads",source/"loads.json","--checks",source/args.checks]
    t = perf_counter()
    path = out/"report.json"
    with path.open("xb") as stream:
        run([sys.executable,"-I","-m","haslam_review.review",*common,"--pitch",str(args.pitch),
             "--assist","--refine"],stdout=stream,check=True)
    elapsed = perf_counter()-t
    report = json.loads(path.read_bytes())
    arms = shortlist(report,args.count)
    plan = dict(board_sha256=report["board_sha256"],arms=arms,assist_s=elapsed)
    if args.kicad_cli:
        trials = out/"trials"
        ids = dict.fromkeys(i for group in arms.values() for i in group)
        flags = [s for i in ids for s in ("--variant",i)]
        with (out/"host.json").open("xb") as stream:
            process = run([sys.executable,"-I",HOST,*common,"--report",path,*flags,
                           "--out",trials,"--kicad-cli",args.kicad_cli],stdout=stream,check=False)
        # Exit 1 accompanies a saved, incomplete result. Keep the failure
        # visible in both the denominator and the individual trial records.
        if process.returncode not in (0,1) or not (trials/"result.json").is_file():
            process.check_returncode()
        plan["host_exit"] = process.returncode
        result = json.loads((trials/"result.json").read_bytes())
        data = trials/"comparison.json"
        plan["measurement"] = assess(arms,result,json.loads(data.read_bytes()) if data.exists() else {})
    with (out/"copper.json").open("x",encoding="utf-8") as stream:
        json.dump(plan,stream,indent=2,allow_nan=False)


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("starts",nargs="+",type=Path)
    parser.add_argument("--out",required=True,type=Path)
    parser.add_argument("--checks",default="r9.json")
    parser.add_argument("--pitch",type=float,default=.5)
    parser.add_argument("--count",type=int,default=3)
    parser.add_argument("--kicad-cli",type=Path)
    args = parser.parse_args()
    if args.kicad_cli and not args.kicad_cli.is_absolute():
        parser.error("--kicad-cli requires a trusted absolute path")
    for folder in args.starts:
        replay(folder,args.out/folder.name,args)
