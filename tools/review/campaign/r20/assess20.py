# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare sealed scheduling decisions with matched independent field intervals."""
import csv
from pathlib import Path
import sys

from select19 import check,read,stamp


def save_table(dest,rows):
    with dest.open("x",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(dict.fromkeys(k for r in rows for k in r)))
        w.writeheader()
        w.writerows(rows)


def compare(root,out):
    menus=[]
    moves=[]
    for folder in sorted((root/"lead/menu").glob("*/*")):
        board,seed=folder.parent.name.rsplit("-",1)
        s=read(folder/"seal.json")
        steps=s["steps"]
        core=dict(board=board,seed=int(seed),release=folder.name)
        for task,item in steps.items():
            check(stamp(folder/(task+".json"))==item["sha256"])
        first=s.get("check_first")
        picked=first if s["status"]=="screen_only" else None
        menu=dict(**core,solver=s["wheel"],status=s["status"],eligible=len(s.get("boards",{})),
                  shared=s["shared"],inspection=first,first=picked,
                  diagnostic=(s.get("dc") or {}).get("inspect",{}).get("layout"),
                  holds=" ".join(s.get("holds",[])),preview_s=steps.get("preview",{}).get("wall"),
                  report_s=steps.get("report",{}).get("wall"),
                  total_s=sum(x["wall"] for x in steps.values()),
                  peak_KiB=max((x["kib"] for x in steps.values()),default=None),
                  alternatives=" ".join(t["layout"] for t in (s.get("choices") or {}).get("alternatives",[])))
        menus.append(menu)
        if not steps:
            continue
        raw=read(folder/"report.json")
        menu["isolated_loss"]=raw.get("dc_recheck",{}).get("isolated_minimum")
        d=root/"clean"/("edit-"+board)
        if not (d/"intervals.csv").exists():
            menu["reference"]="absent"
            continue
        truth={r["arm"]:r for r in read(d/"judgments.json")["records"] if str(r["seed"])==seed}
        for n,h in s["boards"].items():
            check(truth[n]["file_sha"]==h and truth[n]["strict"])
        groups=read(folder/"groups.json")
        samples=list(csv.DictReader((d/"intervals.csv").open()))
        def data(k):
            values={}
            for r in samples:
                n=r["arm"]
                if r["seed"]==seed and r["key"]==k and n in truth:
                    check(r["artifact"]==truth[n]["artifact_sha"])
                    values[n,r["method"]]=r
            return values
        if picked:
            for k in ("dc_W","loop_H/transient","thermal_rise_K","sense_V/reference","concentration_A_mm2"):
                row=data(k).get((picked,"steady" if k=="thermal_rise_K" else "peec"))
                menu[k]=row and row["median"]
        if not (folder/"preview.ticket").exists():
            continue
        screen=read(folder/"preview.json")
        menu["preview_holds"]=" ".join(screen["holds"])
        if screen["holds"]:
            continue
        queue=screen["compare_next"]
        menu["preview_n"]=len(queue)
        menu["retained"]=len(screen["retain"])
        for key,unit in (("dc_W","loss_W"),("max_drop_V","drop_V"),("concentration_A_mm2","j_eff_A_mm2")):
            fields=data(key)
            peers=[n for n in s["boards"] if (n,"peec") in fields]
            if set(peers)==set(s["boards"]):
                cutoff=min(float(fields[n,"peec"]["high"]) for n in peers)
                possible=[n for n in peers if float(fields[n,"peec"]["low"])<=cutoff]
                menu[key+"_possible"]=len(possible)
                menu[key+"_in_queue"]=len(set(possible)&set(queue))
            for n in peers:
                x=screen["by_layout"][n][unit]
                ref=fields[n,"peec"]
                val=float(ref["median"])
                row=dict(**core,layout=n,key=key,low=x[0],high=x[1],reference=val,
                         relative_error=abs((x[0]+x[1])/2-val)/val if val else None,
                         queued=n in queue)
                moves.append(row)
                for parent,kids in groups["groups"].items():
                    if n in kids and parent in peers:
                        y=screen["by_layout"][parent][unit]
                        before=fields[parent,"peec"]
                        check(ref["pitches_mm"]==before["pitches_mm"])
                        row.update(parent=parent,forecast=order(x,y),measured=order(
                            (float(ref["low"]),float(ref["high"])),
                            (float(before["low"]),float(before["high"]))))
    save_table(out/"decisions.csv",menus)
    save_table(out/"screen.csv",moves)


def order(x,y):
    return "lower" if x[1]<y[0] else "higher" if y[1]<x[0] else "overlap"


if __name__=="__main__":
    compare(Path(sys.argv[1]),Path(sys.argv[2]))
