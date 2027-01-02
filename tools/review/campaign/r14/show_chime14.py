# SPDX-License-Identifier: GPL-3.0-or-later
"""Render strict Chime controls with separately audited finite-volume intervals."""
from argparse import ArgumentParser
from collections import defaultdict
import csv
import json
from math import isfinite
from pathlib import Path

from compare14 import SEEDS,validated
from showcase14 import label,artwork,paint,span


def load_jobs(study):
    accepted={}
    by_job=defaultdict(set)
    sources={}
    for phase in ("first","second"):
        base=study/(phase+"-chime")
        report=validated(base/"judgments.json")
        for r in report["records"]:
            if r["board"]!="chime" or r["seed"] not in SEEDS:
                raise ValueError("different circuit")
            if not r["strict"] and r["arm"]!="human":
                continue
            job=r["job"]
            file=base/"gallery"/"boards"/(r["artifact_sha"][:24]+".svg")
            if file.exists():
                sources[job]=file
            if job in accepted and (accepted[job]["artifact_sha"]!=r["artifact_sha"] or
                    accepted[job]["strict"]!=r["strict"] or r["arm"]!="human" and
                    accepted[job]["seed"]!=r["seed"]):
                raise ValueError("ambiguous drawing")
            accepted[job]=r
            by_job[job].add(r["arm"])
    return accepted,by_job,sources


def interval(row,axis):
    low=float(row[axis+"_low_"+("W" if axis=="loss" else "V")])
    high=float(row[axis+"_high_"+("W" if axis=="loss" else "V")])
    if not (0<=low<=high and isfinite(high)):
        raise ValueError("invalid absolute FV envelope")
    return low,high


def check(accepted,by_job,rows):
    index={r["job"]:r for r in rows}
    if len(index)!=len(rows) or set(index)!={k for k,v in accepted.items() if v["strict"]}:
        raise ValueError("incorrect set of supplemental drawings")
    pitches={tuple(sorted(json.loads(r["pitches_mm"]))) for r in rows}
    if len(pitches)!=1 or len(set(next(iter(pitches))))<2:
        raise ValueError("different numerical support")
    for job,r in index.items():
        if set(r["arms"].split("|"))!=by_job[job] or int(r["seed"])!=accepted[job]["seed"]:
            raise ValueError("unmatched placement or author")
        for k in ("loss","sense","drop"):
            interval(r,k)
    return index,next(iter(pitches))


def title(arms):
    names={"raw":"Astra","retry":"Astra","capacity":"R14","capacity2":"R14",
           "fit":"R13","hybrid":"R13","human":"Human original"}
    return " + ".join(sorted(set(names[k] for k in arms)))


def render(grade,table):
    records,aliases,files=load_jobs(grade)
    with table.open(newline="",encoding="utf-8-sig") as f:
        index,pitches=check(records,aliases,list(csv.DictReader(f)))
    order={"human":0,"fit":1,"capacity":1,"raw":1,"retry":2,"hybrid":3,"capacity2":4}
    def key(k):
        return min(order[x] for x in aliases[k]),records[k]["seed"]
    by_alias=sorted(aliases,key=key)
    if len(by_alias)!=6 or len(index)!=5 or len(files)!=6:
        raise ValueError("this display needs all five strict drawings and the human original")
    width,height=1896,1414
    blocks=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
     f'<rect width="{width}" height="{height}" fill="#edf3f3"/>',
     label(26,43,"Chime  /  Four layers, 171 terminals",32,bold=True),
     label(1870,42,"Supplementary DC comparison",24,"#115e69",True,True),
     label(26,77,"Orange top  ·  Cyan bottom  ·  Violet inner layers  ·  White components  ·  Different starts are separate design trials",20)]
    for i,k in enumerate(by_alias):
        r=records[k]
        x,y=26+i%3*622,100+i//3*594
        tag=title(aliases[k])
        if k in index:
            tag+="  ·  "+str(r["seed"])
        blocks.append(f'<rect x="{x}" y="{y}" width="601" height="573" fill="white"/>')
        blocks.append(label(x+15,y+37,tag,24,bold=True))
        state="reference" if k not in index else (
               "revision" if aliases[k]&{"retry","hybrid","capacity2"} else "first, shared")
        blocks.append(label(x+585,y+36,state,18,"#11654d" if k in index else "#854c1a",right=True))
        blocks.append(f'<rect x="{x}" y="{y+54}" width="601" height="382" fill="#091826"/>')
        blocks.append(artwork(files[k].read_text(),i,x+4,y+58,593,374))
        if k not in index:
            if r["mechanical"] or not r["submitted_clean"]:
                raise ValueError("unexpected eligibility")
            for j,t in enumerate(("Native DRC passed. Courtyards intersect",
                                    "at U1 and TP_VBUS1 in the 2D model.",
                                    "Held for mechanical review.")):
                blocks.append(label(x+14,y+474+j*39,t,21,"#854c1a"))
            continue
        for j,(name,m,scale,unit) in enumerate((
             ("Copper loss","loss",1e3,"mW"),("Maximum drop","drop",1e3,"mV"),
             ("Sense magnitude","sense",1e6,"µV"))):
            a,b=interval(index[k],m)
            blocks += [label(x+14,y+474+j*39,name,21),
                       label(x+586,y+474+j*39,span(a*scale,b*scale,unit),21,bold=True,right=True)]
    mesh=", ".join(f"{p:g}" for p in pitches)
    blocks.extend([label(26,1324,f"Finite volumes  ·  Pitches {mesh} mm, two offsets and land / wall contacts. Values span the tested conditions.",21),
       label(26,1360,"Each route shown with values passed native, refill and mechanical checks. Electromagnetic and thermal ranking remains separate.",20),
       label(26,1393,"A shared result is one identical physical layout. Overlapping ranges do not decide a winner.",19,"#33575d"),"</svg>"])
    return "".join(blocks)


def shared_midpoint(seeds,extra):
    """A successful solve on just one end of a comparison is insufficient."""
    if not extra<=set(seeds):
        raise ValueError("unknown intermediate drawing")
    eligible={s for s in set(seeds.values()) if list(seeds.values()).count(s)>1}
    blocked={seeds[k] for k in seeds.keys()-extra}
    return {k for k,s in seeds.items() if s in eligible-blocked}


def field_tables(data,accepted,by_job):
    """Use identical supplementary supports for the two drawings in each row."""
    def read(name):
        with (data/name).open(encoding="utf8",newline="") as f:
            return list(csv.DictReader(f))
    fv,_=check(accepted,by_job,read("chime-fv/strict-fv-three.csv"))
    electric=read("chime-electric/strict-fields.csv")
    charge=read("chime-electric/strict-charge.csv")
    cells={}
    for r in electric:
        job=r["job"]
        key=(job,float(r["pitch_mm"]))
        if (job not in fv or r["artifact_sha256"]!=accepted[job]["file_sha"]
                or int(r["seed"])!=accepted[job]["seed"] or set(r["arms"].split("|"))!=by_job[job]
                or key in cells or r["primary_credit"]!="False"
                or float(r["current_A"])!=.3 or float(r["di_dt_A_per_s"])!=30e6):
            raise ValueError("different supplemental board or transient")
        cells[key]=r
    grids=sorted({g for _,g in cells})
    if len(grids)!=2 or set(cells)!={(k,g) for k in fv for g in grids}:
        raise ValueError("different electrical grids")
    checked={}
    for r in charge:
        key=r["job"],float(r["pitch_mm"])
        board=cells[key]
        if (r["mesh_sha256"]!=board["mesh_sha256"] or
                r["board_sha256"]!=board["artifact_sha256"] or r["status"]!="evaluated"
                or r["physical_pair"]!="True" or r["source_column_ok"]!="True"
                or (r["driver"],r["receiver"],r["reference"])!=("/SW","/FB","GND")):
            raise ValueError("unmatched coupling")
        test=(*key,r["panel_model"])
        if test in checked:
            raise ValueError("duplicate charge")
        checked[test]=r
    if set(checked)!={(*k,m) for k in cells for m in ("panel","coverage")}:
        raise ValueError("missing electrostatic comparison")
    holds=sum(r["receiver_column_ok"]!="True" for r in charge)
    # The extra geometry cannot clear an earlier failure. Extend the two-grid
    # envelope only where the intermediate pitch is present for both entries.
    centre=read("chime-electric/strict-fields-sensitivity.csv")
    mid=.25746875
    if len(centre)!=3 or not grids[0]<mid<grids[1]:
        raise ValueError("wrong intermediate sensitivity")
    for r in centre:
        job=r["job"]
        other=cells[job,grids[0]]
        if ((job,mid) in cells or float(r["pitch_mm"])!=mid or r["scope"]==other["scope"]
                or any(r[k]!=other[k] for k in ("seed","arms","artifact_sha256","primary_credit",
                    "current_A","di_dt_A_per_s","heaters_W","ambient_C","h_W_m2K"))):
            raise ValueError("intermediate stimulus changed")
        cells[job,mid]=r
    extend=shared_midpoint({k:accepted[k]["seed"] for k in fv},{v["job"] for v in centre})
    if {accepted[job]["seed"] for job in extend}!={12721}:
        raise ValueError("different pair completed")
    def limits(a):
        if not all(isfinite(z) and z>=0 for z in a):
            raise ValueError("invalid interval")
        return min(a),max(a)
    ranges={}
    for job in fv:
        matched=[*grids,mid] if job in extend else grids
        def domain(*keys):
            return limits([float(cells[job,g][k]) for g in matched for k in keys])
        caps=[float(checked[job,g,m][k])*1e15 for g in grids for m in ("panel","coverage")
              for k in ("mutual_F","reverse_F")]
        ranges[job]={
            ("DC copper loss","mW"):domain("loss_mW"),
            ("Cut-face loss","mW"):limits([x*1e3 for x in interval(fv[job],"loss")]),
            ("Maximum drop","mV"):domain("drop_mV"),
            ("Sense magnitude","µV"):domain("sense_abs_uV"),
            ("Drive inductance","nH"):domain("drive_nH"),
            ("Magnetic pickup","mV"):domain("absolute_inductive_mV"),
            ("Common return","mV"):domain("absolute_shared_mV"),
            ("SW → FB coupling","fF"):limits(caps),
            ("Board rise","K"):domain("area_rise_K","equal_supported_rise_K")}
    return ranges,grids,(holds,len(charge))


def paired_diagram(grade,data):
    accepted,by_job,sources=load_jobs(grade)
    ranges,grids,(holds,tests)=field_tables(data,accepted,by_job)
    groups=defaultdict(list)
    for k in ranges:
        groups[accepted[k]["seed"]].append(k)
    if sorted(map(len,groups.values()))!=[1,2,2]:
        raise ValueError("expected two paired starts and one single")
    def rect(x,y,w,h,fill):
        return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{fill}"/>'
    blocks=['<svg xmlns="http://www.w3.org/2000/svg" width="1600" height="1917" viewBox="0 0 1600 1917">',
        rect(0,0,1600,1917,"#edf3f3"),label(30,48,"Chime / Four layers, 171 terminals",35,bold=True),
        label(1570,47,"Paired layouts",24,"#196f73",True,True),
        label(30,86,"Compare across each row. Green marks a lower range on that measure. A shared drawing is one layout.",22)]
    for i,(seed,pair) in enumerate(sorted(((s,v) for s,v in groups.items() if len(v)==2),reverse=True)):
        pair.sort(key=lambda k:title(by_job[k]))
        for j,k in enumerate(pair):
            x,y=30+780*j,111+818*i
            arm=by_job[k]
            round_name="first" if arm<=set(("capacity","fit","raw")) else "revision"
            blocks.extend([rect(x,y,760,795,"white"),label(x+20,y+40,title(arm),28,bold=True),
                     label(x+740,y+39,f"Start {seed} / {round_name}",21,"#445e6c",right=True),
                     rect(x,y+59,760,373,"#0a1c28"),
                     artwork(sources[k].read_text(),2*i+j,x+10,y+69,740,353)])
            for n,((axis,unit),(a,b)) in enumerate(ranges[k].items()):
                yy=y+444+38*n
                leads=b<ranges[pair[1-j]][axis,unit][0]
                if leads:
                    blocks.append(rect(x+10,yy,740,35,"#dff4eb"))
                fill="#086849" if leads else "#243c4a"
                blocks.extend((label(x+22,yy+26,axis,21,fill),
                               label(x+738,yy+26,span(a,b,unit),21,fill,True,True)))
    blocks.extend((
        label(30,1771,f"Fields at {grids[0]:g} and {grids[1]:g} mm. Start 12721 adds 0.257469 mm for DC, magnetic and thermal results. Cut-face loss uses separate grids.",19),
        label(30,1808,"Transfer magnitudes at 0.3 A and 30 MA/s. Keep magnetic and shared-return pickup separate. These are coupling proxies.",19),
        label(30,1845,f"SW to FB uses two grids and both panel models. Other nets failed the sign test in {holds} of {tests} reverse columns.",19),
        label(30,1882,"Board rise spans both heat contacts. These supplementary tests do not clear a primary hold. See the DC view for the human board.",19),
        "</svg>"))
    return "".join(blocks)


if __name__=="__main__":
    p=ArgumentParser()
    for key in ("grade","table","out"):
        p.add_argument(key,type=Path)
    p.add_argument("--fields",action="store_true",help="use the full supplementary CSV directory")
    a=p.parse_args()
    paint(paired_diagram(a.grade,a.table) if a.fields else render(a.grade,a.table),a.out)
