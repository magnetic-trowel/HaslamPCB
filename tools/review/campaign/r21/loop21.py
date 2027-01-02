# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare only identical poses with a saved, signed two-grid generated-only field result."""
from pathlib import Path
import csv
import json
import sys
from runrender21 import draw, plt, sha, sh, Snapshot


def render(root,folder):
    with (folder/"data/video-intervals.csv").open() as f:
        table={(r["seed"],r["arm"],r["key"]):r for r in csv.DictReader(f)
               if r["scope"]=="all" and r["method"]=="peec" and r["strict"]=="True"}
    fig=plt.figure(figsize=(17,14),facecolor="#f4f7f8")
    def text(x,y,msg,size=13,c="#163348",bold=False):
        fig.text(x,y,msg,fontsize=size,color=c,weight="bold" if bold else "normal")
    text(.03,.951,"Video boost circuit   /   Same placements, different routing",23,bold=True)
    text(.03,.921,"Measured on saved boards at two meshes    •    Front in orange, back in blue    •    Inner planes omitted")
    for i,seed in enumerate(("41843","79357")):
        poses=None
        for j,arm in enumerate(("fit","capacity")):
            src=root/"runner/runs"/("video-"+seed)/arm
            path=src/"board.kicad_pcb"
            current=json.loads((src/"decision.json").read_bytes())["place"]
            if poses is not None and current!=poses:
                raise ValueError("placement changed")
            poses=current
            s=Snapshot(path)
            x=.028+j*.49
            y=.876-i*.409
            text(x,y,("R20 fit  ·  " if not j else "R21 reserved paths  ·  ")+seed,16,bold=True)
            ax=fig.add_axes([x-.003,y-.331,.46,.324])
            draw(ax,s,sh.union_all(s.board.outline).bounds)
            for n,(key,label) in enumerate((("loop_H/transient","Loop"),("copper_mutual_H/transient","Mutual"))):
                row=table[seed,arm,key]
                if row["pcb_sha256"]!=sha(path) or int(row["count"])<2:
                    raise ValueError("unbound physical result")
                lo,mid,hi=(1e9*float(row[k]) for k in ("low","median","high"))
                text(x+n*.238,y-.352,f"{label}   {mid:.3f} nH",14,"#006953" if j else "#163348",True)
                text(x+n*.238,y-.372,f"Range   {lo:.3f} – {hi:.3f}",11)
    text(.03,.033,"PEEC estimates on the specified drive and receiver. Lower coupling here does not establish emissions compliance.",12)
    text(.03,.012,"The human board lacks matched grid support. Each row holds placement fixed. The corrected host replay is a separate experiment.",11)
    fig.savefig(folder/"video-loops.png",dpi=130)
    plt.close(fig)


if __name__=="__main__":
    render(*map(Path,sys.argv[1:]))
