# SPDX-License-Identifier: GPL-3.0-or-later
"""Match independently sealed portable queues to the signed field comparisons.

A held or single-option menu makes no selection. The first board to inspect
is a screening result. Material benefit requires separate field evidence.
"""
import argparse
import csv
import json
from itertools import combinations
from math import isfinite
from pathlib import Path

from schedule21 import CONTROL, TREATMENT, STUDIES, check, read, stamp, subset
from copper_roles21 import BOARDS, POOLS, SEEDS
from copper_lock21 import snapshot

METRICS = {"dc_W": "loss_W", "max_drop_V": "drop_V", "concentration_A_mm2": "j_eff_A_mm2"}


def table(path):
    with path.open(encoding="utf-8",newline="") as f:
        return list(csv.DictReader(f))


def write(path,rows,*,empty_fields=()):
    with path.open("x",encoding="utf-8",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=list(dict.fromkeys(k for r in rows for k in r)) or empty_fields,lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def direction(x,y):
    return "lower" if x[1]<y[0] else "higher" if y[1]<x[0] else "overlap"


def check_case(root,board,seed,study,roster):
    key=f"{board}-{seed}"
    src=root/"portfolios"/key
    work=root/"menu"/key/study
    s=read(work/"seal.json")
    check(s["binding"]==stamp(src/"binding.json") and s["study"]==study)
    check(s["wheel"]==(CONTROL if study=="prior" else TREATMENT))
    if study=="prior":
        check(s["parity"]==stamp(root/"control"/key/"hybrid/parity.json"))
    aliases=read(src/"aliases.json")
    grouping=subset(aliases,study)
    base=dict(board=board,seed=seed,study=study)
    checks=s["steps"]
    total=0
    for k,t in checks.items():
        check(read(work/(k+".ticket"))==t and t["wheel"]==s["wheel"] and t["binding"]==s["binding"]
              and t["sha256"]==stamp(work/(k+".json")) and isfinite(t["wall"]) and t["wall"]>=0)
        total+=t["wall"]
    boards=s.get("boards",{})
    if boards:
        check(read(work/"groups.json")==grouping)
        check(set(boards)==set(grouping["roles"])|set(grouping["groups"]))
        check(all(roster[k]["saved"]==h and roster[k]["strict"]=="True" for k,h in boards.items()))
    row=dict(**base,version=s["wheel"],status=s["status"],eligible=len(boards),anchor=s.get("anchor"),
             inspection=s.get("check_first"),choice=None,choice_physical=None,choice_job=None,
             choice_labels=None,diagnostic=((s.get("dc") or {}).get("inspect") or {}).get("layout"),
             holds=" ".join(s.get("holds",[])),preview_s=checks.get("preview",{}).get("wall"),
             report_s=checks.get("report",{}).get("wall"),total_s=total,
             peak_KiB=max((t["kib"] for t in checks.values()),default=None),seal=stamp(work/"seal.json"),
             binding=s["binding"],report=checks.get("report",{}).get("sha256"),
             handoff=checks.get("handoff",{}).get("sha256"))
    if s.get("holds"):
        raw=read(work/"report.json")
        check(sorted(raw["holds"])==s["holds"] and raw["board_sha256"]==boards)
        details=json.dumps(raw["holds"],sort_keys=True,separators=(",",":"))
        check(all(f"/{folder}/" not in details for folder in ("home","mnt")))
        check(all(token not in details for token in ("AppData","Users")))
        row["hold_details"]=details
    if "charge" in s.get("holds",[]):
        row["charge_hold"]=json.dumps(raw["holds"]["charge"],sort_keys=True,separators=(",",":"))
        failures={}
        for source,entry in (raw.get("charge") or {}).get("sources",{}).items():
            missing=entry.get("unresolved",[])
            if not missing:
                continue
            check(all(r["id"] in boards and 0<=int(r["level"])<len(entry["pitch_mm"]) for r in missing))
            failures[source]=dict(pitch_mm=entry["pitch_mm"],unresolved=missing)
        row["charge_unresolved"]=json.dumps(failures,sort_keys=True,separators=(",",":"))
    detail=(s.get("dc") or {}).get("inspect") or {}
    if detail:
        handout=read(work/"handoff.json")
        advice=handout["dc_recheck"]
        check(advice["dc_choices"]==s["dc"] and s["dc"]["diagnostic_only"] is True
              and row["diagnostic"] in boards and set(advice["by_layout"])==set(boards))
        rootname=detail.get("against")
        check(rootname in boards)
        row["diagnostic_against"]=rootname
        row["diagnostic_pitch_mm"]=" ".join(map(str,advice["pitch_mm"]))
        for key,attr in METRICS.items():
            row["diagnostic_"+key]=direction(advice["by_layout"][row["diagnostic"]][attr],
                                             advice["by_layout"][rootname][attr])
    if s["status"]=="screen_only":
        output=read(work/"handoff.json")
        raw=read(work/"report.json")
        check(not raw["holds"] and not output.get("holds") and raw["status"]==output["status"]==s["status"]
              and output["case_sha256"]==raw["case_sha256"] and raw["board_sha256"]==boards
              and output["routed_feedback"].get("check_first")==s.get("check_first"))
        if s.get("check_first"):
            check(s["check_first"] in boards and len(boards)>1)
            row["choice"]=s["check_first"]
            row["choice_physical"]=roster[s["check_first"]]["physical"]
            row["choice_job"]=roster[s["check_first"]]["job"]
            family=POOLS["R20" if study=="prior" else study]
            row["choice_labels"]=" ".join(k for k in family if aliases.get(k)==s["check_first"])
            check(bool(row["choice_labels"]))
    screen=None
    if "preview" in checks and checks["preview"]["code"] in (0,1) and (work/"preview.json").stat().st_size:
        raw=read(work/"preview.json")
        check(raw["board_sha256"]==boards)
        row["preview_holds"]=" ".join(raw["holds"])
        if not raw["holds"]:
            screen=raw
            row["queued"]=" ".join(screen["compare_next"])
            check(set(screen["retain"])==set(boards))
    return row,screen,grouping


def compare(root,out):
    check(snapshot(root)==read(Path(__file__).resolve().parent/"copper-lock21.json"))
    trials=table(out/"copper-trials.csv")
    fields=table(out/"copper-fields.csv")
    decisions,screens,picks=[],[],[]
    for b in BOARDS:
        for s in SEEDS:
            def matches(r):
                return r["board"]==b and int(r["seed"])==s
            roster={r["arm"]:r for r in trials if matches(r)}
            refs={(r["before"],r["after"],r["axis"]):r for r in fields if matches(r)}
            axes=sorted({k[2] for k in refs})
            chosen={}
            for study in STUDIES:
                row,preview,groups=check_case(root,b,s,study,roster)
                decisions.append(row)
                chosen[study]=row["choice"]
                if not preview:
                    continue
                for parent,kids in groups["groups"].items():
                    for name in (parent,*kids):
                        for axis,key in METRICS.items():
                            source=refs["human",name,axis]
                            lo,hi=[source["shown_after_"+k] for k in ("low","high")]
                            estimate=preview["by_layout"][name][key]
                            pred_start=preview["by_layout"][parent][key]
                            screen=dict(board=b,seed=s,study=study,parent=parent,layout=name,axis=axis,
                                        job=roster[name]["job"],physical=roster[name]["physical"],
                                        unit=source["unit"],queued=name in preview["compare_next"],
                                        low=estimate[0]*float(source["field_scale"]),
                                        high=estimate[1]*float(source["field_scale"]),
                                        peec_low=lo,peec_high=hi)
                            if name!=parent:
                                screen["forecast"]=direction(estimate,pred_start)
                                screen["measured"]=relation(refs,parent,name,axis)
                            screens.append(screen)
            chosen["human"]="human"
            for left,right in combinations((*STUDIES,"human"),2):
                a,t=chosen[left],chosen[right]
                if not a or not t:
                    continue
                for axis in axes:
                    picks.append(dict(board=b,seed=s,left=left,right=right,axis=axis,left_board=a,right_board=t,
                                      independent=relation(refs,t,a,axis)))
    write(out/"decisions.csv",decisions)
    write(out/"screen.csv",screens)
    write(out/"queue-pairs.csv",picks,empty_fields=("board","seed","left","right","axis",
                                                   "left_board","right_board","independent"))


def relation(refs,before,after,axis):
    if before==after:
        return "same"
    direct=refs.get((before,after,axis))
    if direct:
        return direct["independent"]
    val=refs[after,before,axis]["independent"]
    return {"lower":"higher","higher":"lower"}.get(val,val)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path,help="copper workspace")
    parser.add_argument("out",type=Path,help="directory holding verified copper tables")
    opts=parser.parse_args()
    compare(opts.root,opts.out)
