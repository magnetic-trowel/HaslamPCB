# SPDX-License-Identifier: GPL-3.0-or-later
"""Per-axis leaders after routing, including copper variants and conditional originals."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
from cross18 import cohort
from results18 import BOARDS,SEEDS,HERE,probes,eligible,reference,verify,write,read
from assess15 import leader
from showcase14 import label,paint

TITLES={"fit":"Draft","retry":"Astra","hybrid":"R17 pose","capacity2":"R18 pose",
        "r17combined":"17 Comb","r17balanced":"17 Bal","r18combined":"18 Comb","r18balanced":"18 Bal","human":"Human*"}
COLORS=["#466473","#b25218","#624ca7","#006665","#3e5bbb","#7049a8","#155747","#12804b","#674530"]
METRICS={"dc_W":"Loss","max_drop_V":"Drop","concentration_A_mm2":"Crowding",
         "loop_H":"Self L","copper_mutual_H":"Pickup","shared_ohm":"Shared R",
         "sense_V":"Sense","victim_F":"Victim C","world_F":"Exterior C","thermal_rise_K":"Rise"}
EMPTY={"unresolved":"Overlap","missing":"Missing","empty":"None","unopposed":"Solo"}


def entries(root):
    for b in BOARDS:
        for s in SEEDS:
            alternatives=cohort(root,b,s)
            valid=[r for r in alternatives.values() if eligible(r) or (r and reference(r))]
            # A regenerated ID does not make copper different. The agent
            # bound these drill-aware identities before seeing any field grades.
            slate=read(root.parent/"copper/full"/(b+".registration.json"))["rows"]
            aliases={r["arm"]:r for r in slate if r["seed"]==s and r["status"]=="saved"}
            for row in valid:
                if row["arm"] in aliases:
                    item=aliases[row["arm"]]
                    if item["sha256"]!=row["file_sha"]:
                        raise ValueError("unbound physical identity")
                    row["artifact_sha"]=item["physical_sha256"]
            for section,key in probes(b,HERE,18):
                status,offers=leader(valid,section,key)
                if offers:
                    others=[r for r in valid if r["artifact_sha"]!=offers[0]["artifact_sha"]]
                    verify(section,key,offers,others)
                yield dict(board=b,seed=s,section=section,axis=key,status=status,
                           winners=" ".join(sorted(r["arm"] for r in offers)),
                           eligible=" ".join(sorted(r["arm"] for r in valid)),
                           distinct=len({v["artifact_sha"] for v in valid}))


def chart(rows):
    out=['<svg xmlns="http://www.w3.org/2000/svg" width="1570" height="790">',
         '<rect width="100%" height="100%" fill="#f0f5f7"/>',
         label(32,52,"Which drawing led on each measure?",36,bold=True),
         label(32,91,"Eight common drafts   /   Seven revision methods, the draft itself and the published board   /   Lower is better",21)]
    for i,title in enumerate(METRICS.values()):
        out.append(label(268+127*i,151,title,18,bold=True))
    idx={(r["board"],r["seed"],r["axis"].split("/")[0]):r for r in rows}
    for j,(b,s) in enumerate((b,s) for b in BOARDS for s in SEEDS):
        y=169+j*56
        out.extend([label(32,y+31,b.title(),22,bold=True),label(134,y+31,str(s),18),
                    label(205,y+31,str(idx[b,s,"dc_W"]["distinct"])+"×",18)])
        for i,k in enumerate(METRICS):
            x=260+127*i
            row=idx[b,s,k]
            ids=row["winners"].split()
            text=TITLES[ids[0]] if len(ids)==1 else "Shared" if ids else EMPTY[row["status"]]
            color=COLORS[list(TITLES).index(ids[0])] if len(ids)==1 else "#344150" if ids else "#dde7ea"
            out.extend([f'<rect x="{x}" y="{y}" width="121" height="46" rx="5" fill="{color}"/>',
                        label(x+9,y+30,text,18,"white" if ids else "#465b63",bool(ids))])
    for j,note in enumerate([
            "× counts distinct drawings compared. A win needs separated ranges on both meshes and agreement of all required models.",
            "Pose means placement and rerouting. Comb and Bal are combined and balanced copper after each revision. Human* uses the original fill.",
            "Shared marks identical winners. Overlap includes conflicting models. Missing means a required measurement was unavailable.",
            "These are scenario simulations. Pickup and exterior capacitance are proxies. Human references repeat across starts. Codec human is excluded."]):
        out.append(label(32,655+33*j,note,19))
    return "".join(out)+"</svg>"


if __name__=="__main__":
    p=ArgumentParser()
    p.add_argument("grade",type=Path)
    p.add_argument("out",type=Path)
    args=p.parse_args()
    rows=list(entries(args.grade))
    write(args.out/"leaders-all.csv",rows)
    paint(chart(rows),args.out/"leaders-all")
    for k in METRICS:
        print(k,Counter(r["winners"] or r["status"] for r in rows if r["axis"].split("/")[0]==k))
