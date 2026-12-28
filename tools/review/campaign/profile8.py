# SPDX-License-Identifier: GPL-3.0-or-later
"""Summarize installed R8 startup and price saved-report views in matched pairs."""
import argparse
from collections import Counter, defaultdict
import csv
from pathlib import Path
from statistics import median

from fixtures8 import read, save, sha
from runtime8 import invoke

SCREENS = {
    "next": ["--next"],
    "actions": ["--actions","--limit","3"],
    "options": ["--variant","all"],
}


def percentile95(values):
    values = sorted(values)
    return values[(95*len(values)-1)//100]


def summarize(rows):
    summary = dict(n=len(rows), exits=dict(Counter(item["exit"] for item in rows)))
    for key in ("cpu_s","wall_s","max_rss_KiB","output_B"):
        values=[item[key] for item in rows]
        summary[key]=dict(median=median(values),p95=percentile95(values),max=max(values))
    return summary


def profile(folder, output, pair=None):
    receipts=read(Path("starts.json"))
    keys=[key for key,data in receipts.items() if data.get("source")]
    history=defaultdict(list)
    comparisons=defaultdict(list)
    output.mkdir(parents=True)
    for i,key in enumerate(keys):
        root=folder/key
        report=root/"request.json"
        run=read(root/"run.json")
        actual=sha(Path("starts")/key/"board.kicad_pcb")
        if run["key"]!=key or actual!=run["board_sha256"] or read(report)["board_sha256"]!=actual:
            raise ValueError("source mismatch")
        for row in run["timing"]:
            result=root/(row["task"]+".json")
            if row["exit"] not in (0,1) or result.stat().st_size!=row["output_B"] or not read(result):
                raise ValueError("failed or changed benchmark task")
            history[row["task"]].append(dict(key=key,**row))
        if not pair:
            continue
        for j,(name,flags) in enumerate(SCREENS.items()):
            entries={}
            for side in ([1,0] if (i+j)%2 else [0,1]):
                dest=output/key/("before","after")[side]
                dest.mkdir(exist_ok=True,parents=True)
                timing,data=invoke(pair[side],dest,name,"--report",report,*flags)
                if not data:
                    raise ValueError("no response")
                entries[side]=timing,data
            (u,before),(v,after)=entries[0],entries[1]
            fields=set(before)|set(after)
            changes=sorted(k for k in fields if before.get(k)!=after.get(k))
            exact=sha(output/key/"before"/(name+".json"))==sha(output/key/"after"/(name+".json"))
            if u["exit"]!=v["exit"]:
                raise ValueError("changed exit status")
            comparisons[name].append(dict(key=key,task=name,changes=" ".join(changes),same_bytes=exact,
                                        before=u,after=v))
    totals={k:summarize(rows) for k,rows in history.items()}
    for name,rows in comparisons.items():
        metrics=totals[name]["matched"]={k:summarize([r[k] for r in rows]) for k in ("before","after")}
        metrics.update(identical=sum(r["same_bytes"] for r in rows),
                      changes=dict(Counter(r["changes"] for r in rows)),
                      wall_faster=sum(r["before"]["wall_s"]>r["after"]["wall_s"] for r in rows),
                      lower_rss=sum(r["before"]["max_rss_KiB"]>r["after"]["max_rss_KiB"] for r in rows))
    with (output/"timing.csv").open("w",newline="",encoding="utf-8") as f:
        keys=list(next(iter(history.values()))[0])
        writer=csv.DictWriter(f,fieldnames=keys)
        writer.writeheader()
        for group in history.values():
            writer.writerows(group)
    save(output/"paired.json",comparisons)
    save(output/"summary.json",totals)
    for name,r in totals.items():
        print(name,r["n"],r["wall_s"]["median"],r["max_rss_KiB"]["median"],r.get("matched",{}).get("changes",""))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("runtime",type=Path)
    p.add_argument("output",type=Path)
    p.add_argument("--pair",nargs=2,type=Path,help="two installed interpreters, before and after")
    a=p.parse_args()
    profile(a.runtime,a.output,a.pair)
