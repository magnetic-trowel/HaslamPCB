# SPDX-License-Identifier: GPL-3.0-or-later
"""Separate the model's interpretation from the geometry and the independent referee."""
import argparse
import csv
import json
from pathlib import Path

from assess15 import probes
from blind15 import AXES, BOARDS, SEEDS, read, stamp
from edits14 import validated, write
from saved_menus14 import axes, lower
from saved_verdict14 import direct

PROBES={"loss":"dc_W","hot_loop":"loop_H","magnetic":"copper_mutual_H",
        "temperature":"thermal_rise_K","receiver":"victim_F"}


def parse(text):
    try:
        v=json.loads(text)
    except (ValueError,TypeError):
        return None
    if not isinstance(v,dict) or set(v)!=set(AXES) or not all(q in ("A","B","?") for q in v.values()):
        return None
    return v


def minimum(samples,name):
    key=AXES[name]
    def matches(axis):
        return axis.startswith(key+"/") if name=="receiver" else axis==key
    readings=[values for _,axis,values in axes(samples) if matches(axis)]
    if len(readings)!=1:
        return "?"
    a,b=readings[0]["A"],readings[0]["B"]
    return "A" if lower(a,b) else "B" if lower(b,a) else "?"


def visible(report,name):
    key=AXES[name]
    candidates=[]
    for section in ("inspect","also_retained"):
        for tag,values in report.get(section,{}).items():
            if name=="receiver":
                if any(axis.startswith(key+"/") for axes_ in values.get("low_charge",{}).values()
                       for axis in axes_):
                    candidates.append(tag)
            elif key in values.get("low",{}) and key not in report.get("unresolved",[]):
                candidates.append(tag)
    return candidates[0] if len(candidates)==1 else "?"


def grade(pick,winner):
    if pick is None:
        return "invalid"
    if pick=="?":
        return "abstained" if winner=="?" else "missed"
    return ("unconfirmed" if winner=="?" else "confirmed" if pick==winner else "opposite")


def check(root,spool,grade_dir,out):
    schedules=read(spool/"digests.json")
    if set(schedules)!={p.parent.name for p in root.glob("*/seal.json")}:
        raise ValueError("unexpected prompts")
    stats=[]
    table=[]
    for board in BOARDS:
        records=validated(grade_dir/("both-"+board)/"judgments.json")["records"]
        for seed in SEEDS:
            key=f"{board}-{seed}"
            folder=root/key
            rows={v["arm"]:v for v in records if v["seed"]==seed and v["strict"]
                  and v["arm"] in ("capacity","capacity2")}
            header=dict(board=board,seed=seed)
            if key not in schedules:
                reason=("unpaired" if len(rows)<2 else "identical" if len({r["file_sha"] for r in rows.values()})==1
                        else "held" if (folder/"screen.json").exists() and read(folder/"screen.json")["holds"]
                        else "missing")
                stats.append(dict(header,state=reason))
                continue
            result=spool/"queue"/(key+".1.json")
            if stamp(result.with_suffix(".in"))!=schedules[key]:
                raise ValueError("altered prompt")
            seal=read(folder/"seal.json")
            if any(stamp(folder/file)!=seal[k] for file,k in (("screen.json","screen"),("handoff.json","reply"))):
                raise ValueError("altered report")
            reply=read(result)
            called=parse(reply.get("text"))
            credits=reply.get("usage") or {}
            stats.append(dict(header,state="parsed" if called else "invalid",duration=reply.get("duration"),
                              input_tokens=credits.get("input_tokens"),output_tokens=credits.get("output_tokens"),
                              cached=credits.get("cached_input_tokens")))
            labels=read(folder/"keys.json")
            screen=read(folder/"screen.json")
            if screen.get("holds") or screen["board_sha256"]!={k:rows[v]["file_sha"] for k,v in labels.items()}:
                raise ValueError("different author layout")
            for name,axis in PROBES.items():
                (group,ref),=[p for p in probes(board) if p[1].partition("/")[0]==axis]
                direction=direct(rows[labels["A"]],rows[labels["B"]],group,ref)
                answer={"lower":"A","higher":"B"}.get(direction,"?")
                rule=minimum(screen,name)
                shown=visible(read(folder/"handoff.json"),name)
                model=called[name] if called else None
                first=next(k for k,v in labels.items() if v=="capacity")
                table.append(dict(header,metric=name,reference=direction,first=first,model=model,local=rule,
                                  first_result=grade(first,answer),model_result=grade(model,answer),
                                  local_result=grade(rule,answer),shown=shown,shown_result=grade(shown,answer)))
    out.mkdir(parents=True)
    write(out/"starts.csv",stats)
    if table:
        write(out/"choices.csv",table)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    for k in ("root","spool","grade_dir","out"):
        parser.add_argument(k,type=Path)
    check(**vars(parser.parse_args()))
