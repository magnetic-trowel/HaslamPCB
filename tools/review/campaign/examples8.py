# SPDX-License-Identifier: GPL-3.0-or-later
"""Render blind skill usage and the installed trial host from cold receipts."""
import argparse
import csv
from pathlib import Path

import cold8
from fixtures8 import read,save,sha

CASES=(
    ("buck5-211","Buck converter",[("trial","More copper"),("balance2","Balanced entry")]),
    ("analog1-347","Low-current supply",[("trial","More copper"),("balance2","Balanced entry")]),
)
HOST=(
    ("down1-347","Step-down converter"),
    ("usb1-211","USB supply"),
)


def example(key,title,items,rows,*,customer=False):
    board=key.split("-")[0]
    before=Path("checks")/key
    old=read(before/"start/stats.json")
    fresh=Path("customers" if customer else "fresh")/key
    start=fresh/"input" if customer else before/"start"
    entries=[(Path("checks")/board/"human","Human layout"),(start,"Initial route"),
             (before/"ordinary","Astra, unaided edit"),*((fresh/k,label) for k,label in items)]
    if (fresh/"switch_fixed").exists():
        entries.append((fresh/"switch_fixed","Preserved switch"))
    result=[]
    for root,label in entries:
        if root.name=="ordinary" and (root/"failed.json").is_file():
            message=read(root/"failed.json")["reason"]
            rows.append(dict(key=key,label=label,branch=root.as_posix(),unavailable=message))
            result.append(dict(label=label,caption=message,path=None))
            continue
        r=read(root/"stats.json")
        path=root/"board.kicad_pcb"
        trial=cold8.pair(r,old)
        if (r["status"]!="done" or not r["clean"] or trial.get("unavailable")
            or sha(path)!=r["refilled_sha256"] or sha(root/"audit.json")!=r["audit_sha256"]
            or sha(root/"drc.json")!=r["drc_sha256"]):
            raise ValueError(f"not checked {path}")
        loss=[r["dc"][str(h)]["sum_probe_loss_W"] for h in cold8.DC]
        drop=[max(n["drop_V"] for n in r["dc"][str(h)]["nets"].values()) for h in cold8.DC]
        row=dict(key=key,label=label,branch=root.as_posix(),sha256=sha(path),opens=r["opens"],
                 errors=sum(r["errors"].values()),loss_coarse_W=loss[0],loss_fine_W=loss[-1],
                 drop_coarse_V=drop[0],drop_fine_V=drop[-1],loss_direction=trial["probe_W"])
        for k in ("loss.copper","loss.loop_ac","pickup.peak","overshoot.peak","temp.junction"):
            samples=[cold8.observe(r["excitation"][str(p)],k) for p in cold8.FIELD]
            if all(samples) and not trial.get("field_unavailable") and samples[0][0]==samples[1][0]:
                row[k+"_coarse"]=samples[0][1]
                row[k+"_fine"]=samples[1][1]
                row[k+"_direction"]=trial.get("worst_"+k,"unassessed")
        rows.append(row)
        if len(result)<5:
            value=f"{loss[-1]*1e3:.2f} mW" if board in ("buck5","down1") else f"{loss[-1]*1e6:.2f} µW"
            result.append(dict(label=label,caption=f"{value}   /   {drop[-1]*1e3:.3f} mV",path=path.as_posix()))
    return dict(board=board+"-review",title=title,items=result)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("output",type=Path)
    p.add_argument("--host",action="store_true",help="include the separate installed-driver examples")
    args=p.parse_args()
    out=args.output
    out.mkdir(parents=True,exist_ok=True)
    rows=[]
    entries=[example(*x,rows) for x in CASES]
    if args.host:
        for key,title in HOST:
            items=[(f"trial-{i:02d}",name) for i,name in enumerate(
                ["Lowest probe loss","Agent choice","Alternative 3","Alternative 4"],1)]
            group=example(key,title,items,rows,customer=True)
            costs={r["label"]:r["loss_fine_W"] for r in rows if r["key"]==key and "loss_fine_W" in r}
            if costs["Lowest probe loss"]!=min(costs.values()):
                raise ValueError("check the example's observed minimum")
            entries.append(group)
    with (out/"examples.csv").open("w",encoding="utf-8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(dict.fromkeys(k for r in rows for k in r)))
        w.writeheader()
        w.writerows(rows)
    save(out/"examples.json",entries)
