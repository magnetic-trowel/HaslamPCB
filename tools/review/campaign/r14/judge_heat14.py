# SPDX-License-Identifier: GPL-3.0-or-later
"""Post hoc heat-only intervention, with no substitution of reference evidence."""
from argparse import ArgumentParser
from collections import Counter
from math import isfinite
from pathlib import Path

from compare14 import PRIMARY, LARGE, SMALL, write, validated, eligible
from copper14 import collect
from options14 import read, stamp
from owner14 import outcome
from picked14 import check, load_actions
from pin_compare14 import sign
from review_heat14 import cases, identity, CLIENTS
from saved_menus14 import digest, check_summary
from saved_verdict14 import direct


def limits(values):
    if not values:
        return {}
    if (len(values)!=2 or not all(isfinite(v) for v in values) or
            values[0]<0 or values[0]>values[1]):
        raise ValueError("invalid heat range")
    return {"min": values[0], "max": values[1]}


def evidence(doc, picked, arms):
    initial, revision = arms
    if doc["holds"]:
        if picked:
            raise ValueError("false heat direction on a refused portfolio")
        return {}
    if set(doc["heat_coverage"]["board"]) != set(arms):
        raise ValueError("heat coverage mismatch")
    values = dict(zip(doc["order"],doc["measurements"]["board_K"],strict=True))
    for arm in arms:
        limits(values[arm])
    ordering = sign(values[revision],values[initial])
    if picked and (picked not in arms or ordering != ("lower" if picked==revision else "higher")):
        raise ValueError("direction is not supported by displayed ranges")
    return values


def reference_interval(r, name):
    keys=[name+"_rise_K_low",name+"_rise_K_high"]
    if not any(k in r for k in keys):
        return None
    values=[r[k] for k in keys]
    limits(values)
    return values


def examine(work, output, entry, action, state, ref, version="0.12.7"):
    b,s,m=entry["board"],entry["seed"],entry["method"]
    key="-".join([b,s,m])
    path=output/key
    previous=work/"author127"/key
    inputs=read(previous/"own.json")
    thermal=Path(inputs["blank"]).parent/"thermal.json"
    spec=dict(read(thermal),solver="layered",pin_sharing="area_and_equal")
    menu=dict(inputs,checks=dict(inputs["checks"],heat=spec))
    charge=read(previous/"charge.json")
    case=digest(dict(portfolio=menu,sources=charge))
    fields=read(path/"observation.json")
    if (menu!=read(path/"heat.json") or fields["case"]!=case or fields["inputs"]!=stamp(thermal)
            or [fields[k] for k in ("board","seed","method")]!=[b,s,m]):
        raise ValueError("different paired scenario")
    arms=PRIMARY[m]
    files={k: state[k]["file_sha"] for k in arms if eligible(state.get(k))}
    if len(set(files.values()))!=2 or action["picked"] or not action["handoff"]:
        raise ValueError("changed original opportunities")
    identity(read(path/"preflight/screen.json"),case,files,version)
    if stamp(previous/"handoff.json")!=action["handoff"]:
        raise ValueError("unexpected baseline")
    earlier=read(previous/"run/screen.json")
    main=path/"run/screen.json"
    short=path/"handoff.json"
    menu_doc, brief = read(main),read(short)
    identity(menu_doc,case,files,version)
    receipt=read(path/"handoff.receipt")
    if (receipt["who"]!=dict(program=CLIENTS[version],menu=stamp(main),label=None) or
            receipt["output"]!=stamp(short) or fields["screen"]!=stamp(main) or
            fields["view"]!=stamp(short) or fields["state"]!=menu_doc["status"]):
        raise ValueError("wrong reader receipt")
    choice=check_summary(menu_doc,brief).get((None,"board_K"),("",))[0]
    if choice!=fields["heat_pick"]:
        raise ValueError("wrong recorded choice")
    intervals=evidence(menu_doc,choice,arms)
    old=check_summary(earlier,read(previous/"handoff.json"))
    new=check_summary(menu_doc,brief)
    changes={k for k in set(old)|set(new) if old.get(k)!=new.get(k)}
    contacts={k for k in changes if k[0] is None and k[1].startswith("contact_K/")}
    other=changes-contacts-{(None,"board_K")}
    shared=set(earlier["measurements"]) & set(menu_doc["measurements"])
    def columns(report):
        return {k:dict(zip(report["order"],report["measurements"][k],strict=True)) for k in shared}
    same_readings=columns(earlier)==columns(menu_doc)
    result=dict(fields, prior_status=entry["state"], changed_contacts=len(contacts),
                other_changes=len(other), identical_shared_readings=same_readings,
                old_s=entry.get("solve_s",""),activity=key, initial=action["initial"],
                revision=action["revision"])
    spans=[]
    for k in arms:
        r=ref[b,int(s),k]
        if r["artifact_sha"]!=state[k]["artifact_sha"]:
            raise ValueError("wrong thermal board")
        obs=dict(board=b,seed=s,method=m,arm=k,sha256=files[k])
        bounds={"local":intervals.get(k)}
        for kind in ("primary","aux"):
            bounds[kind]=reference_interval(r,kind)
        for kind,pair in bounds.items():
            obs.update({kind+"_"+key:value for key,value in limits(pair).items()})
        spans.append((obs,bounds))
    rev=arms[1]
    for kind in ("primary","aux"):
        direction=sign(spans[1][1][kind],spans[0][1][kind])
        if kind=="primary" and direction!=direct(state[rev],state[arms[0]],"axes","thermal_rise_K"):
            raise ValueError("incorrect matched temperature support")
        result[kind]=direction
        result[kind+"_check"]=outcome(choice,rev,direction) if intervals else "held"
    chosen=dict(action, picked=choice,pcb=files.get(choice,""),
                action=("first" if choice==arms[0] else "revision") if choice else "abstained")
    return result,[d for d,_ in spans],chosen


def audit(grade, work, output, decisions, out, partial, version="0.12.7"):
    members=cases(work/"author127")
    enrollment={(r["board"],r["seed"],r["method"]):r for r in members}
    measurements={}
    entries={}
    for b in sorted(LARGE|SMALL):
        g=grade/("both-"+b)
        for r in validated(g/"judgments.json")["records"]:
            entries.setdefault((b,int(r["seed"])),{})[r["arm"]]=r
        for row in collect(g):
            measurements[b,int(row["seed"]),row["arm"]]=row
    results,plots,matched=[],[],[]
    for a in load_actions(decisions,False):
        if a["axis"]!="thermal_rise_K":
            continue
        b,s,m=a["board"],a["seed"],a["method"]
        selected=enrollment.get((b,s,m))
        state=entries[b,int(s)]
        if selected:
            if partial and not (output/"-".join([b,s,m])/"observation.json").exists():
                continue
            d,obs,a=examine(work,output,selected,a,state,measurements,version)
            results.append(d)
            plots.extend(obs)
        matched.extend(check(a,state))
    if not partial and (len(results)!=len(members) or len(matched)!=72*4):
        raise ValueError("missing thermal observations")
    out.mkdir()
    for name,items in [("pairs",results),("measurements",plots),("selection",matched)]:
        if items:
            write(out/(name+".csv"),items)
    print(len(results),"of",len(members),"eligible heat menus")
    for k in ("state","primary_check","aux_check","other_changes"):
        print(k,dict(Counter(r[k] for r in results)))
    for method in ("Astra","R13","human","as_saved"):
        print(method,dict(Counter(r["identified"] for r in matched
                                  if r["method"]=="R14" and r["opponent"]==method)))


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    for name in ("grade","work","output","decisions","out"):
        p.add_argument(name,type=Path)
    p.add_argument("--partial",action="store_true")
    p.add_argument("--version",choices=sorted(CLIENTS),default="0.12.7")
    audit(**vars(p.parse_args()))
