# SPDX-License-Identifier: GPL-3.0-or-later
"""Ablate one copper change on an independently rechecked common support."""
from pathlib import Path
import csv
import json
import sys
from runrender21 import draw, plt, sha, sh, Snapshot


def render(root,folder):
    with (folder/"data/combined1-intervals.csv").open() as f:
        data={(r["arm"],r["key"],r["method"]):r for r in csv.DictReader(f)
              if r["scope"]=="paired" and r["seed"]=="79357"}
    saved=json.loads((root/"copper/full/socket.json").read_bytes())
    paths={r["arm"]:Path(r["file"]) for r in saved if r["seed"]==79357}
    paths["human"]=root/"fresh/release/data/socket/human.kicad_pcb"
    fig=plt.figure(figsize=(21.8,10.4),facecolor="#f4f7f8")
    def text(x,y,msg,size=14,c="#163348",bold=False):
        fig.text(x,y,msg,fontsize=size,color=c,weight="bold" if bold else "normal")
    text(.023,.942,"Regulator socket   /   What deterministic copper adds to an Astra placement",24,bold=True)
    text(.023,.899,"Top view    •    Orange front, blue back    •    Saved copper, inner planes omitted    •    Same supply and receiver probes")
    for j,(arm,title) in enumerate((("human","Human reference"),("retry","Unaided revision"),("retrycombined","Same revision + copper edits"))):
        path=paths[arm]
        snapshot=Snapshot(path)
        fingerprint=sha(path)
        x=.023+j*.329
        text(x,.84,title,17,bold=True)
        draw(fig.add_axes([x,.354,.3,.468]),snapshot,sh.union_all(snapshot.board.outline).bounds)
        for i,(key,label,unit,factor) in enumerate((
                ("dc_W","Copper loss","µW",1e6),("max_drop_V","Maximum drop","mV",1e3),
                ("loop_H/transient","Loop inductance","nH",1e9),
                ("copper_mutual_H/transient","Magnetic coupling","nH",1e9),
                ("thermal_rise_K","Temperature rise","K",1),
                ("victim_F/+5V//RX","5 V to RX, panel","fF",1e15))):
            r=data[arm,key,"steady" if key=="thermal_rise_K" else "panel" if unit=="fF" else "peec"]
            if (r["pcb_sha256"]!=fingerprint or r["pitches_mm"]!="0.25 0.225" or
                    r["strict" if arm!="human" else "human_as_saved"]!="True"):
                raise ValueError((arm,key,r["pitches_mm"],r["pcb_sha256"]==fingerprint))
            y=.316-.039*i
            text(x,y,label)
            text(x+.19,y,f'{float(r["median"])*factor:.4g} {unit}',15,"#914610" if j==2 and unit=="fF" else "#006953" if j==2 else "#163348",True)
    text(.023,.067,"Supplemental paired field and thermal estimates   •   Seed 79357   •   PEEC grids 0.250 and 0.225 mm   •   Medians shown",13)
    text(.023,.031,"The original contact grid did not resolve all terminals. The finer contact check agrees on loss direction. No overall automatic selection.",12)
    fig.savefig(folder/"socket-comparison.png",dpi=135)
    plt.close(fig)


if __name__=="__main__":
    render(*map(Path,sys.argv[1:]))
