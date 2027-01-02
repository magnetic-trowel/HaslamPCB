# SPDX-License-Identifier: GPL-3.0-or-later
"""Side by side comparison on a single stated objective, never an aggregate win."""
from argparse import ArgumentParser
from pathlib import Path

from cross18 import cohort,GROUPS
from results18 import BOARDS,SEEDS,eligible,reference
from showcase14 import label,value,artwork,paint
from assess15 import paired,leader


def sheet(root,board,seed,axis="dc_W"):
    choices=cohort(root,board,seed)
    items=[]
    for name in ("as_saved","Astra","R17","R18"):
        title="Published original" if name=="as_saved" else name+" revision" if name=="Astra" else name
        group=[choices[n] for n in GROUPS[name] if eligible(choices[n]) or
               (choices[n] and reference(choices[n]))]
        status,winners=leader(group,"axes",axis)
        if len(group)<=1:
            winners=group
        if not winners and group:
            # Label a fixed fallback for ambiguous version frontiers.
            winners=[next((x for x in group if x["arm"].endswith("combined")),group[0])]
            title+=" · example"
        row=winners[0] if winners else None
        if row and name.startswith("R"):
            caption={"fit":"draft","hybrid":"pose","capacity2":"pose"}.get(row["arm"],row["arm"][3:])
            title+=" · "+caption
        items.append((title,row))
    metric="Copper loss" if axis=="dc_W" else "Copper transfer"
    body=['<svg xmlns="http://www.w3.org/2000/svg" width="2000" height="1030">',
          '<rect width="100%" height="100%" fill="#f1f5f5"/>',
          label(30,49,f"{board.title()}  /  {seed}    •    {metric} comparison",37,bold=True),
          label(30,87,"Each version shows its lowest separated option or an explicitly marked example. Astra has one literal revision. Human uses the original fill.",21)]
    for idx,(title,row) in enumerate(items):
        x=28+490*idx
        body.append(label(x+6,145,title,27,bold=True))
        if not row:
            body.append(label(x+6,253,"No eligible layout",23))
            continue
        case="edit-" if row["arm"].startswith("r1") else "both-"
        svg=(root/(case+board)/"gallery/boards"/(row["artifact_sha"][:24]+".svg")).read_text()
        body.append(f'<rect x="{x}" y="164" width="474" height="406" fill="#0e1b2a"/>')
        body.append(artwork(svg,idx,x+6,170,462,394))
        for j,field in enumerate(("loss","drop","j","drive","pickup","charge","heat","sense")):
            k,v=value(paired(row),field)
            y=609+43*j
            color="#076659" if field==("loss" if axis=="dc_W" else "pickup") else "#183642"
            body.extend([label(x+8,y,k,20,color),label(x+466,y,v,20,color,True,True)])
    body.append(label(30,988,"Copper faces in orange and cyan. Values show simulated grid ranges. DC wins also require the four finite-volume checks. No overall score.",21))
    return "".join(body)+"</svg>"


if __name__=="__main__":
    p=ArgumentParser()
    p.add_argument("root",type=Path)
    p.add_argument("out",type=Path)
    a=p.parse_args()
    a.out.mkdir(exist_ok=True)
    for b in BOARDS:
        for s in SEEDS:
            for kind,axis in (("loss","dc_W"),("pickup","copper_mutual_H/transient")):
                paint(sheet(a.root,b,s,axis),a.out/f"{b}-{s}-{kind}")
