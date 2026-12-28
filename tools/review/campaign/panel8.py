# SPDX-License-Identifier: GPL-3.0-or-later
"""Render frozen placement and first-edit pairs. Keep failed starts visible."""
import argparse
from collections import Counter
import csv
from pathlib import Path

from fixtures8 import read, sha
from render import render


CASES = {"buck5-211-ordinary":"TPS5430 buck", "down1-569-ordinary":"LM2596 buck",
         "linear-211-ordinary":"Linear supply"}
VIEWS = [("human","Human"), ("joint","Joint placement"), ("stock","Seed placement"),
         ("stock-public","Seed + review"), ("joint-public","Joint + review")]


def comparison(root, *, first=None):
    info=read(root/"manifest.json")
    if first is not None and info["first"]!=sha(first/"cases.csv"):
        raise ValueError("supplement belongs to another experiment")
    if info["cases"]!=sha(root/"cases.csv"):
        raise ValueError("changed case table")
    with (root/"cases.csv").open(encoding="utf-8",newline="") as f:
        rows=list(csv.DictReader(f))
    index={(r["case"],r["layout"]):r for r in rows}
    if len(index)!=info["rows"] or len(index)!=len(rows):
        raise ValueError("missing rows or ambiguous layout")
    for r in rows:
        if first is not None and not r["path"] and r["status"]=="not_offered" and not r["board_sha256"]:
            continue
        path=root/r["path"]
        if (r["path"]!="boards/"+r["board_sha256"]+"/board.kicad_pcb"
                or sha(path)!=r["board_sha256"]):
            raise ValueError("changed board")
    if first is None and len({r["path"] for r in rows})!=info["boards"]:
        raise ValueError("different physical board count")
    return index


def choices(panel,supplement,output):
    before=comparison(panel)
    after=comparison(supplement,first=panel)
    for board,seed in (("buck5",211),("down1",569),("up3",347),("analog1",211),("usb1",211)):
        key=f"{board}-{seed}-ordinary"
        title=before[key,"joint"]["title"]
        items=[]
        for name,label in (("human","Human"),("stock","Seed placement"),("joint","Joint placement"),
                           ("joint-chosen","Joint + review"),("joint-alternate","Lower switch or land impact")):
            parent=(key,name) in before
            row=(before if parent else after)[key,name]
            if row["clean"]!="True" or row["dc_complete"]!="True" or not row["path"]:
                raise ValueError("missing native or numerical evidence")
            loss=float(row["probe_fine_uW"])
            drop=float(row["worst_fine_mV"])
            units=f"{loss:.3f} µW" if board in ("analog1","usb1") else f"{loss/1000:.3f} mW"
            notes=[]
            if row["compact_delta_mm2"]:
                notes.append(f'{float(row["compact_delta_mm2"]):+.2f} mm² SW')
            if row["land_complete"]=="True":
                count=len(list(filter(bool,row["added_land_warnings"].split("|"))))
                notes.append(f'{count} new land flag'+('s' if count!=1 else ''))
            if name=="joint-alternate" and not row["avoids"]:
                raise ValueError("expected a measured alternative")
            caption="   /   ".join([units,f"{drop:.3f} mV",*notes])
            items.append(dict(label=label,caption=caption,path=str((panel if parent else supplement)/row["path"])))
        render(dict(board=board+"-choices",title=title,items=items),output)
        print(key,items[-2]["caption"],items[-1]["caption"])


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("panel",type=Path)
    ap.add_argument("output",type=Path)
    ap.add_argument("--supplement",type=Path)
    args=ap.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    if args.supplement:
        choices(args.panel,args.supplement,args.output)
        return
    index=comparison(args.panel)
    for key,title in CASES.items():
        items=[]
        for layout,label in VIEWS:
            row=index[key,layout]
            if row["clean"]!="True" or row["dc_complete"]!="True":
                raise ValueError("chosen example needs complete two-grid evidence")
            if row["status"]=="retained":
                label=label.split(" +")[0]+" retained"
            loss=float(row["probe_fine_uW"])/1000
            drop=float(row["worst_fine_mV"])
            items.append(dict(label=label,caption=f"{loss:.3f} mW   /   {drop:.3f} mV",
                              path=str(args.panel/row["path"])))
        render(dict(board=key.split("-")[0]+"-placement",title=title,items=items),args.output)
    for technique in ("raw","stock","joint","stock-public","joint-public"):
        panel=[r for (_,name),r in index.items() if name==technique]
        valid=[r for r in panel if r["eligible_human"]=="True"]
        print(technique,len(panel),"clean",sum(r["clean"]=="True" for r in panel),
              "eligible",len(valid), Counter((r["human_loss"],r["human_drop"]) for r in valid))


if __name__=="__main__":
    main()
