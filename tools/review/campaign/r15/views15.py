# SPDX-License-Identifier: GPL-3.0-or-later
"""Show simulated intervals on real submitted copper, retaining unsupported cases."""
from argparse import ArgumentParser
from pathlib import Path
from html import escape
from collections import defaultdict
from ablate15 import heat
from showcase14 import span

from assess15 import BOARDS, METHODS, SEEDS, submissions, paired, eligible, reference, leader
from showcase14 import label, artwork, value, paint
from report14 import CSS
from blind15 import HERE, read

FIELDS=("loss","drop","j","drive","pickup","shared","charge","heat")
LABELS={"raw":"Astra · first","retry":"Astra · revision","fit":"R14 · first","hybrid":"R14 · revision",
        "capacity":"R15 · first","capacity2":"R15 · revision","human":"Human"}
KEYS={"loss":"dc_W","drop":"max_drop_V","j":"concentration_A_mm2","drive":"loop_H/transient",
      "pickup":"copper_mutual_H/transient","shared":"shared_ohm/transient","heat":"thermal_rise_K"}


def comparison(study, seed, phase,*,seeds=SEEDS,folder=HERE,edition=15):
    labels={k:v.replace("R15",f"R{edition}").replace("R14",f"R{edition-1}") for k,v in LABELS.items()}
    rows=[x for x in submissions(study,seeds) if x["seed"]==seed]
    heat(study, rows)
    arm={x["arm"]:x for x in rows}
    if len(rows)!=len(arm) or len(rows)!=7 or len({v["case"] for v in rows})!=1:
        raise ValueError("incorrect seed or arm count")
    diagnostic=study.parent.name=="installed"
    board=rows[0]["board"]
    src,=read(folder/f"sources{edition}.json")[board]["sources"]
    receiver,=src["victims"]
    request=dict(KEYS,charge="victim_F/"+src["net"]+"/"+receiver)
    show=[arm[names[phase]] for names in METHODS.values()]+[arm["human"]]
    valid=[v for v in show if eligible(v) or reference(v)]
    title=("First attempt","Revised attempt")[phase]
    body=['<svg xmlns="http://www.w3.org/2000/svg" width="2076" height="1076" viewBox="0 0 2076 1076">',
          '<rect width="2076" height="1076" fill="#eff5f5"/>',
          label(28,44,board.title()+"   /   "+str(seed)+"   ·   "+title,32,bold=True),
          label(2044,44,("Installed layers only    /    " if diagnostic else "")+f"HaslamPCB   /   R{edition}",24,right=True),
          label(28,82,"Copper layers in orange and cyan   ·   Components in white   ·   Green marks separated minima within this row only",21)]
    best={f:leader(valid,"electric" if f=="charge" else "axes",k)[1] for f,k in request.items()}
    for i,r in enumerate(show):
        x=28+510*i
        body.append(f'<rect x="{x}" y="106" width="490" height="846" fill="white"/>')
        state=("installed" if diagnostic else "strict") if eligible(r) else "as saved" if reference(r) else "ineligible"
        body.extend([label(x+12,142,labels[r["arm"]],24,bold=True),
                     label(x+476,142,state,19,"#15724f" if eligible(r) else "#994a21",right=True)])
        if r not in valid:
            body.append(label(x+17,302,"No eligible layout",24))
            continue
        h=r["artifact_sha"]
        svg=(study/"gallery/boards"/(h[:24]+".svg")).read_text()
        body.extend([f'<rect x="{x}" y="158" width="490" height="411" fill="#0e1b2a"/>',
                     artwork(svg,i,x+6,164,478,399)])
        for j,f in enumerate(FIELDS):
            caption,text=value(paired(r),f+"="+request[f])
            if f=="heat" and text=="—" and "aux" in r:
                caption,text="Rise (aux.)",span(*r["aux"][2:],"K")
            y=607+45*j
            if r in best[f]:
                body.append(f'<rect x="{x+4}" y="{y-29}" width="482" height="41" fill="#d8f2e8"/>')
            body.extend([label(x+13,y,caption,20),label(x+476,y,text,20,bold=True,right=True)])
    aliases=defaultdict(list)
    for r in valid:
        aliases[r["file_sha"]].append(labels[r["arm"]].split(" ")[0])
    same=[" + ".join(v) for v in aliases.values() if len(v)>1]
    repeated="Identical copper for "+" and ".join(same) if same else "Distinct eligible submissions"
    body.extend([label(28,986,repeated+".  A dash indicates unavailable grid evidence. As saved means the original is a conditional reference.",19),
        label(28,1021,"Magnetic transfer is mutual inductance. The receiver is "+receiver+". Aux. rise tests heat-contact sensitivity only and cannot win.",19),
        label(28,1056,"The comparison uses actual copper from this attempt. Inspect both attempts before selecting a design. DC ranges show PEEC. Green requires all applicable models.",19),
        "</svg>"])
    return "".join(body)


def render(grade,out,partial,*,boards=BOARDS,seeds=SEEDS,folder=HERE,edition=15):
    out.mkdir(exist_ok=True,parents=True)
    pages=[]
    for b in boards:
        study=grade/("both-"+b)
        if partial and not (study/"gallery/index.html").is_file():
            continue
        for seed in seeds:
            for idx in (0,1):
                name=f"{b}-{seed}-{idx+1}"
                paint(comparison(study,seed,idx,seeds=seeds,folder=folder,edition=edition),out/name)
                pages.append(f'<h2>{escape(b.title())} · {seed} · attempt {idx+1}</h2>'
                             f'<a href="{name}.png"><img loading="lazy" src="{name}.png" alt="{name}"></a>')
    if pages:
        (out/"index.html").write_text('<!doctype html><html lang="en"><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>R{edition} paired boards</title><style>'+CSS+f'</style><body><h1>R{edition} paired boards</h1>'
            '<p>Each group shows the actual attempt for each method on the same starting board. '
            'The human layout repeats across seeds. Colors compare one physical quantity at a time. '
            'Open a panel for the full resolution.</p>'+"\n".join(pages)+'</body></html>', encoding="utf8")
    print(len(pages),"panels")


if __name__=="__main__":
    p=ArgumentParser()
    p.add_argument("grade",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("--partial",action="store_true")
    render(**vars(p.parse_args()))
