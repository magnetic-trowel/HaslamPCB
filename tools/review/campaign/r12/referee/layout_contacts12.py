# SPDX-License-Identifier: GPL-3.0-or-later
"""Separate matched-contact check of frozen paired layout decisions."""
import argparse
from collections import defaultdict
from pathlib import Path
import edit_sensitivity12 as e
from warm12 import g,l,plain
import human_contacts12 as h


def original(root,folder,item):
    f=folder/(item["job"]+".json")
    if not f.exists():
        return None
    q=g.readpacket(f)
    source=root/item["job"]/"submitted_dc.json"
    receipt=g.readpacket(source)
    assert q["job"]==item["job"] and q["original"]==l.sha(source)
    assert q["program"]==l.sha(h.__file__) and q["contact_program"]==l.sha(h.c.__file__)
    assert q["supplement"]==plain(h.c.merge(receipt["dc"],q["sweep"]))
    return q["supplement"]


def additional_axes(item,scope):
    measure=item["measurements"][scope]
    probes=[item["fields"][str(x)]for x in measure["probe_mm"]]
    assert len(probes)==2 and len({x["mesh"]for x in probes})==2
    data={}
    for key in ("loss_weighted_rms_A_mm2","maximum_A_mm2","via_W","via_peak_A","via_peak_A_mm2"):
        values=[q["concentration"].get(key)for q in probes]
        if all(v is not None for v in values):
            data[key]=h.c.s.interval(values)
    for tag in set(probes[0]["loops"])&set(probes[1]["loops"]):
        q=[pr["loops"][tag]for pr in probes]
        data["moment_mm2/"+tag]=h.c.s.interval([x["moment"]["norm_mm2"]for x in q])
        if all(x.get("coupling")for x in q):
            for key in ("copper_mutual_H","shared_ohm"):
                data[key+"/"+tag]=h.c.s.interval([abs(x["coupling"][key])for x in q])
    for key,methods in measure["electric"].items():
        for method,v in methods.items():
            data[key+"/"+method]=v
    return data


def detail(root,item,scope,heat,extras):
    item_job=item["job"]
    obs=dict(artifact=item["artifact_sha"],receipt=item_job,arm=item["arm"],id=item["id"],
             strict=item["strict"],submitted=item.get("submitted_human"))
    eligible=item["strict"] if item["arm"]!="human" else item.get("submitted_human")
    if not eligible:
        return obs
    adjusted=extras.get(item_job)
    mm,raw=e.fv(item,adjusted)
    obs.update(fv_mm=mm,adjusted=bool(adjusted),
               finite_volume={axis:raw[axis]for axis in e.AXES if axis in raw})
    q=heat["split"][e.alias(item)]["scopes"].get(scope,{})
    obs.update(thermal=q.get("secondary"),split=q.get("includes_split",False),
               field_mm=q.get("pitches",[]))
    solved=e.fields(root,item,scope)
    if solved:
        obs["field"]=solved[1]
        obs["field_extra"]=additional_axes(item,scope)
    return obs


def build(root,area,split,contact,human_contact,baseline,arms):
    primary=g.readpacket(root/"judgments.json")
    records=primary["records"]
    labels=defaultdict(dict)
    cases={(r["board"],r["seed"])for r in records if r["arm"]=="human"}
    assert cases
    for r in records:
        if not r["chosen"]:
            continue
        case=r["board"],r["seed"]
        assert case in cases and r["arm"] not in labels[case]
        labels[case][r["arm"]]=r
    stable=g.readpacket(area)
    assert stable["primary"]==primary["manifest"] and stable["fieldplan"]==primary["fieldplan"]
    current=stable
    if split.exists():
        current=g.readpacket(split)
        assert current["preceding_summary"]==l.sha(area)
    heat={}
    for tag,study in (("area",stable),("split",current)):
        heat[tag]={}
        for r,v in zip(records,study["records"],strict=True):
            assert r["job"]==v["job"]and r["chosen"]==v["chosen"]and r["artifact_sha"]==v["artifact"]
            assert e.alias(r) not in heat[tag]
            heat[tag][e.alias(r)]=v
    extra={}
    for r in records:
        if r["strict"] and r["arm"]!="human" and r["job"] not in extra:
            extra[r["job"]]=e.contact_record(root,contact,r)
        if baseline=="human" and r["arm"]=="human" and r.get("submitted_human") and r["job"] not in extra:
            extra[r["job"]]=original(root,human_contact,r)
    rows=[];missing=[]
    for board,seed in sorted(cases):
        eligible=labels[board,seed]
        for arm in arms:
            if baseline not in eligible or arm not in eligible:
                missing.append(dict(board=board,seed=seed,arm=arm,absent=[q for q in (arm,baseline)if q not in eligible]))
                continue
            a,v=eligible[arm],eligible[baseline]
            scope="paired" if baseline=="human" else "nominated"
            reference=dict(v,strict=v["submitted_human"]) if baseline=="human" else v
            row=e.observations(root,a,reference,baseline,heat,extra,scope)
            row["supports"]=[detail(root,t,scope,heat,extra) for t in (a,v)]
            x,y=row["supports"]
            dirs={}
            if x.get("field_mm") and x.get("field_mm")==y.get("field_mm"):
                left=x.get("field_extra",{});right=y.get("field_extra",{})
                for k in sorted(left.keys()|right.keys()):
                    if k in left and k in right:
                        dirs[k]=e.direction({"field":left[k]},{"field":right[k]},row["same"])
                    else:
                        dirs[k]="missing"
            row["field_directions"]=dirs
            rows.append(row)
    return dict(primary=primary["manifest"],baseline=baseline,cases=len(cases),no_pair=missing,
                records=rows,totals=e.summarize(rows),precedence="supplement only")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("folder",type=Path)
    parser.add_argument("name")
    parser.add_argument("baseline")
    parser.add_argument("arms",nargs="+")
    args=parser.parse_args()
    b,n=args.folder,args.name;f=n+"-balance.json"
    doc=build(b/"sealed12"/n,b/"area12"/f,b/"split12"/f,b/"contact12"/n,b/"human-contact12"/n,args.baseline,args.arms)
    g.save(b/(n+"-contacts-"+args.baseline+".json"),doc)
    for group in doc["totals"]:
        print(group["arm"],"missing ballot",doc["cases"]-group["count"])
        for k in ("original_both/dc_W","contact_both/dc_W","contact_both/max_drop_V","split"):
            print(k,{key:v for key,v in group["directions"][k].items()if v})
