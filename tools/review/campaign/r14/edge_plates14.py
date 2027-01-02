# SPDX-License-Identifier: GPL-3.0-or-later
"""Render all paired supplementary four-layer alternatives without a scalar score."""
from argparse import ArgumentParser
from collections import defaultdict
import csv
from math import isclose,isfinite
from pathlib import Path

from show_chime14 import load_jobs, check, title, interval
from showcase14 import label, artwork, span, paint

AXES=(("DC copper loss","loss_mW","mW"), ("Cut-face loss","fv_loss","mW"),
      ("Maximum drop","drop_mV","mV"),("Sense magnitude","sense_abs_uV","µV"),
      ("Drive inductance","drive_nH","nH"),("Magnetic pickup","absolute_inductive_mV","mV"),
      ("Common return","absolute_shared_mV","mV"),("Board rise","rise","K"))


def verified(records, aliases, fields):
    strict={k:r for k,r in records.items() if r["strict"]}
    output=defaultdict(dict)
    rates=set()
    for v in fields:
        j=v["job"]
        h=float(v["pitch_mm"])
        if (j not in strict or h in output[j] or not isfinite(h) or h<=0 or
                v["artifact_sha256"]!=strict[j]["file_sha"] or
                int(v["seed"])!=strict[j]["seed"] or set(v["arms"].split("|"))!=aliases[j]):
            raise ValueError("bad job, mesh or attribution")
        waveform=float(v["current_A"]),float(v["di_dt_A_per_s"])
        if not all(isfinite(a) and a>0 for a in waveform):
            raise ValueError("invalid excitation")
        rates.add(waveform)
        if not isclose(float(v["inductive_mV"]),float(v["mutual_pH"])*waveform[1]*1e-9,
                       rel_tol=1e-9,abs_tol=1e-11):
            raise ValueError("wrong magnetic excitation")
        for k in ("inductive_mV","shared_mV"):
            if not isclose(abs(float(v[k])),float(v["absolute_"+k]),rel_tol=1e-9,abs_tol=1e-11):
                raise ValueError("incorrect absolute transfer")
        output[j][h]=v
    supports={tuple(sorted(v)) for v in output.values()}
    if (set(output)!=set(strict) or len(rates)!=1 or len(supports)!=1
            or len(next(iter(supports)))!=2):
        raise ValueError("incomplete common support")
    return output,rates.pop(),supports.pop()


def ranges(table,fv):
    spans={}
    for _,key,_ in AXES:
        if key=="fv_loss":
            values=[x*1e3 for x in interval(fv,"loss")]
        else:
            keys=("area_rise_K","equal_supported_rise_K") if key=="rise" else (key,)
            values=[float(v[k]) for v in table.values() for k in keys]
        if not all(isfinite(x) and x>=0 for x in values):
            raise ValueError("bad physical value")
        spans[key]=min(values),max(values)
    return spans


def render(grade,fields,fv):
    observed,aliases,files=load_jobs(grade)
    check_dc,_=check(observed,aliases,fv)
    responses,(current,slew),grid=verified(observed,aliases,fields)
    data={k:ranges(responses[k],check_dc[k]) for k in responses}
    groups=defaultdict(list)
    for k in responses:
        groups[observed[k]["seed"]].append(k)
    pairs=[]
    for s in sorted(groups,reverse=True):
        group=groups[s]
        if len(group)>1:
            if len(group)!=2:
                raise ValueError("show all competing layouts")
            pairs.append(sorted(group,key=lambda k:title(aliases[k])))
    if len(pairs)!=2 or len(responses)!=5:
        raise ValueError("expected two paired starts and a sole drawing")
    w,h=1600,1798
    items=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">',
           f'<rect width="{w}" height="{h}" fill="#eef3f3"/>',
           label(30,48,"Chime   /   Four layers, 171 terminals",35,bold=True),
           label(w-30,47,"Paired layouts",24,"#216d71",True,True),
           label(30,86,"Read across each row. Green marks a lower range on that measure only. Each shared drawing is a single layout.",22)]
    for i,group in enumerate(pairs):
        for j,k in enumerate(group):
            x,y=30+j*781,111+i*780
            alt=group[1-j]
            phase="revision" if aliases[k]&{"hybrid","capacity2","retry"} else "first"
            items.extend([f'<rect x="{x}" y="{y}" width="760" height="758" fill="white"/>',
                label(x+20,y+40,title(aliases[k]),28,bold=True),
                label(x+740,y+39,f'Start {observed[k]["seed"]}   /   {phase}',21,"#465e68",right=True),
                f'<rect x="{x}" y="{y+59}" width="760" height="373" fill="#0b1c28"/>',
                artwork(files[k].read_text(),2*i+j,x+5,y+63,750,365)])
            for z,(name,key,unit) in enumerate(AXES):
                lo,hi=data[k][key]
                lower=hi<data[alt][key][0]
                yy=y+470+38*z
                if lower:
                    items.append(f'<rect x="{x+10}" y="{yy-26}" width="740" height="35" fill="#e0f4ea"/>')
                color="#0b6546" if lower else "#253a47"
                items.extend([label(x+22,yy,name,22,color),label(x+737,yy,span(lo,hi,unit),22,color,bold=True,right=True)])
    rate=f'{slew/1e6:g} MA/s'
    items.extend([label(30,1696,f"Supplementary solutions at {grid[0]:g} and {grid[1]:g} mm. Board rise spans both heat contacts. Cut-face loss uses three separate grids.",20),
        label(30,1733,f"Transfer magnitudes at {current:g} A and {rate}. Keep inductive and resistive terms separate. The voltages are coupling proxies.",20),
        label(30,1770,"These checks do not replace the registered grade. The unopposed start and the human mechanical hold are in the DC comparison.",20),
        "</svg>"])
    return "".join(items)


def rows(p):
    with p.open(newline="",encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    for k in ("grade","fields","fv","out"):
        p.add_argument(k,type=Path)
    a=p.parse_args()
    paint(render(a.grade,rows(a.fields),rows(a.fv)),a.out)
