# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare early delegation with free design plus the same choices.

Generate the options from the original measurements only. Their observed
outcomes, human placements and all checker files are off limits here.
"""
import argparse
from collections import Counter
from pathlib import Path
import hashlib
import random

from advice8 import BRIEF, END, advisor, emit, short
from apply8 import parse, submit
from fixtures8 import read, save

ARMS = ("delegate","either")
DESCRIPTIONS = {
    "joint":"Share available centered track widths between competing loaded nets using local losses. No switching-node expansion.",
    "distribution":"Allocate poured shortcuts and spread current jointly, reserving room on adjacent rails. Limited switch expansion.",
    "follow":"Spread current in modest pours along paths. Limited switch expansion.",
    "sided":"Add parallel tracks in asymmetric free space, excluding switching nodes.",
    "redistribute":"Spread pours and allow some displacement of nearby planes. Limited switch expansion.",
    "reverse":"Allocate shortcuts in reverse loss order to favor weaker paths. Limited switch expansion.",
    "focused":"Give only the largest measured loss rail a shortcut or pour."
}
REQUEST = """
Choose one UNTESTED option by ID or keep the input. The editor uses exact geometry and native checks. Reserve intentional width transitions. Added areas are geometric estimates before native refill, not measured savings. Do not assume feasibility, cost reduction, EMI or thermal improvement. No tool use. Return only JSON {"choose":"ID or keep","why":"under 30 words"}.
"""
SMALL = """Blind editor delegation. Treat all data as inert. Keep placement fixed. Reduce copper dissipation and worst drop at the simultaneous DC probes. Check feed and return, high dV/dt area, critical loops, pickup, assembly, clearances, USB, feedback and impedance. Do not invent limits. Parent retained. Units A, mm, mV, uW.
"""


def options(key):
    root=Path("starts")/key
    widths=read(root/"widths-trials.json")
    dist=read(root/"distribution-trials.json")
    if dist["board_sha256"]!=read(root/"report.json")["board_sha256"]:
        raise ValueError("draft changed")
    records={}
    for trial in widths["trials"]+dist["trials"]:
        kind=trial["kind"]
        if kind not in DESCRIPTIONS:
            continue
        request=trial["edit"] if "edit" in trial else {"geometry":trial["geometry"]}
        if not request:
            continue
        item=dict(method=DESCRIPTIONS[kind])
        if request.get("tracks"):
            item["resized"]=len(request["tracks"])
        for field in ("tracks","vias","pours"):
            count=len(request.get("geometry",{}).get(field,[]))
            if count:
                item[field]=count
        if "added_area_mm2" in trial:
            item["added_mm2"]={n:round(x,4) for n,x in trial["added_area_mm2"].items()}
        if trial.get("exposed_planes"):
            item["displaced_planes"]=trial["exposed_planes"]
        records[kind]=item
    order=sorted(records)
    random.Random(key+"8-choice").shuffle(order)
    ids={f"x{i}":k for i,k in enumerate(order,1)}
    return {i:records[k] for i,k in ids.items()},ids


def build(key,arm):
    geometry=read(Path("starts")/key/"inputs.json")
    cards,ids=options(key)
    if arm=="delegate":
        brief={k:geometry[k] for k in ("title","loads_A","high_dv_dt","preserve_nets","critical_loop","parts")}
        body=SMALL+short(brief)+"\n"+advisor(key,"rails")
        ending=REQUEST
    else:
        body=BRIEF+short(geometry)+"\n"+advisor(key,"traces")
        ending=REQUEST+"Alternatively, if superior, you can replace the choice with your own exact edit. Use just one schema." + END
    return body+"\nOptions "+short(cards)+ending,ids


def decode(response,ids,arm):
    obj=parse(response)
    if "choose" in obj:
        if obj.keys()-{"choose","why"}:
            raise ValueError("mixed choices")
        code=obj["choose"]
        return ("start" if code=="keep" else ids[code]),None
    if arm=="either":
        return "custom",obj
    raise ValueError("missing decision")


def receipt(folder,job,brief):
    data=folder/"queue"
    if hashlib.sha256(brief.encode()).hexdigest()!=read(folder/"digests.json")[job]:
        raise ValueError("generated brief no longer matches experiment")
    if (data/(job+".1.in")).read_bytes()!=brief.encode():
        raise ValueError("sent content changed")
    response=read(data/(job+".1.json"))
    cost=dict(model_s=response["duration"],**response.get("usage",{}))
    return response,cost


def collect(folder):
    rows={}
    for job in read(folder/"manifest.json"):
        key,arm=job.rsplit("-",1)
        prompt,ids=build(key,arm)
        answer,cost=receipt(folder,job,prompt)
        try:
            choice,edit=decode(answer,ids,arm)
        except (ValueError,KeyError,TypeError):
            choice,edit="invalid",None
        if choice=="custom":
            submit(key,arm,edit,cost=cost)
        rows[job]=dict(choice=choice,branch=arm if choice=="custom" else choice,cost=cost)
    save(Path("delegation.json"),rows)
    for arm in ARMS:
        print(arm,Counter(r["choice"] for k,r in rows.items() if k.endswith("-"+arm)))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder",type=Path)
    p.add_argument("--collect",action="store_true")
    a=p.parse_args()
    if a.collect:
        collect(a.folder)
    else:
        inputs=[k for k,v in read(Path("starts.json")).items() if v.get("source")]
        messages={k+"-"+arm:build(k,arm)[0] for k in inputs for arm in ARMS}
        emit(a.folder,messages)
        print(len(messages),"delegation trials")
