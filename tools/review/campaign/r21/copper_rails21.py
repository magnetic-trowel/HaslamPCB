# SPDX-License-Identifier: GPL-3.0-or-later
"""Audit the supply and return on signed meshes. Reads packets only.

Use the original reference environment with the R14 FV and R21 contact
helpers on the import path. Primary and supplemental lanes stay separate.
"""
import argparse
import csv
from collections import defaultdict
from math import fsum, isclose, isfinite
from pathlib import Path
import sys

from copper21 import (BOARDS, HERE, PARENTS, PLAN, SEEDS, SUPPLY, check, digest,
                      packet, read, stamp, verify_plan)
from copper_lock21 import snapshot


def close(x, y):
    return isfinite(x) and isfinite(y) and isclose(x, y, rel_tol=1e-9, abs_tol=1e-18)


def bind_envelope(values, reference):
    """Reproduce the stated total or per-rail range from all supports."""
    check(reference["count"]==len(values) and close(reference["low"],min(values))
          and close(reference["high"],max(values)), "loss envelope mismatch")


def fv_points(data, axes, model, loads):
    """Match the referee convention when a net has no explicit barrel."""
    variant = model.removeprefix("overlay_")
    check(data["complete"] and variant in {"land","wall"}, "incomplete FV contact model")
    rails = data["rails"]
    alt = data.get("overlay_rails", {}) if model.startswith("overlay_") else {}
    check(set(alt)<=set(rails)==set(loads), "different active nets")
    pitches = set(data["pitches_mm"])
    check(len(pitches)==2 and all(isfinite(p) and p>0 for p in pitches), "different FV support")
    points = {}
    nsets = set()
    for n,r in {**rails,**alt}.items():
        check(r["complete"] and r["injection_A"]==loads[n], "different terminal excitation")
        tags={a["contact"] for a in r["samples"]}
        check("land" in tags and tags<={"wall","land"}, "unknown contact")
        tag=variant if variant in tags else "land"
        values={}
        for x in r["samples"]:
            if x["contact"]!=tag:
                continue
            key = (x["pitch_mm"],*x["phase"])
            check(len(key)==3 and key not in values and "error" not in x, "bad FV sample")
            values[key]=x["loss_W"]
            q=points.setdefault(key,dict(rails={}, contacts={}, quantized={}, kcl=[], energy=[]))
            q["rails"][n]=x["loss_W"]
            q["contacts"][n]=tag
            q["quantized"][n]=n in alt
            q["kcl"].append(x["kcl_relative"])
            q["energy"].append(x["energy_relative"])
        phases={k[1:] for k in values}
        check(len(values)==4 and {k[0] for k in values}==pitches and len(phases)==2,
              "incomplete FV phase set")
        nsets.add(frozenset(values))
        bind_envelope(list(values.values()),axes["rail_W"][n][model])
    check(len(nsets)==1, "different FV phases by rail")
    for q in points.values():
        q.update(total=fsum(q["rails"].values()), kcl=max(q["kcl"]), energy=max(q["energy"]))
    bind_envelope([q["total"] for q in points.values()],axes["dc_W"][model])
    return points


def field_scope(record):
    """Never compare an automatic-only mesh with a human board."""
    measured = record["measurements"]
    if (record["arm"]!="human" and not measured.get("paired",{}).get("probe_mm")
            and len(measured.get("all",{}).get("probe_mm",[]))==2):
        return "all"
    return "paired"


def peec_points(study, record, plan, loads):
    """Use only the nominated common pitch pair. Never pick a grid by its sign."""
    scope = field_scope(record)
    measured = record["measurements"].get(scope,{})
    paired = measured.get("probe_mm",[])
    vals = measured.get("axes",{}).get("dc_W",{})
    if len(set(paired))!=2:
        return {}
    check(len(paired)==2 and sorted(paired)==sorted(record["declared"][scope]),"different selected support")
    points = {}
    for q in paired:
        file = study / record["job"] / ("probe-"+str(q)+".json")
        doc = packet(file)
        binding = doc["binding"]
        field = record["fields"][str(q)]
        check(binding["job"]==record["job"] and binding["board"]==record["board"]
              and binding["fieldplan"]==plan["sha256"] and doc["pitch_mm"]==q
              and doc["mesh_sha256"]==field["mesh"] and doc["inputs"]["loads"]==loads,
              "different field geometry or excitation")
        if doc.get("terminal_error"):
            return {}
        data=doc.get("terminal",{}).get("dc")
        if not data:
            return {}
        entries = {k:data["by_net_W"][k] for k in loads}
        check(field["by_net"]==entries and data["loss_W"]==field["dc"]
              and close(fsum(entries.values()),field["dc"]), "PEEC partition mismatch")
        points[q,"",""]=dict(rails=entries,total=field["dc"], contacts={},quantized={},
                              kcl=data["kcl_relative"],energy=data["energy_relative"],
                              mesh=field["mesh"],scope=scope,sha256=stamp(file))
    if "peec" in vals:
        bind_envelope([p["total"] for p in points.values()],vals["peec"])
    return points


CONTACTS = ("land","wall","overlay_land","overlay_wall")
LANES = (("primary","peec"),) + tuple((k,m) for k in ("primary","refined") for m in CONTACTS)


def extract(study, record, plan, native, field, *, include_submitted=False):
    """Build a complete sample ledger indexed by study, contact and mesh."""
    from grade_contacts import identity, l, fv
    work = study.parent
    row, rec = native
    base = identity(row,rec,study,work/"plan")
    check(base and record["job"]==rec["job"] and
          (row["arm"]!="human" or include_submitted and record["submitted_clean"]
           and record["mechanical"]), "different native board or unsupported submitted original")
    binding, prior = base
    check(record["file_sha"]==binding["pcb"],"different saved file")
    loads={n:r["injection_A"] for n,r in prior["rails"].items()}
    check(loads==field and loads and all(close(fsum(v.values()),0) or abs(fsum(v.values()))<1e-12
                                        for v in loads.values()),"unbalanced or changed currents")
    output={}
    paired=peec_points(study,record,plan,loads)
    if paired:
        output["primary","peec"]=paired
    extra=work/"contacts"/(l.digest(binding)+".json")
    if extra.is_file():
        packet2=packet(extra)
        check(packet2["binding"]==binding,"different supplemental grid")
        data=packet2.get("dc",{})
        if data:
            old,fine=prior["pitches_mm"]
            middle,newfine=data["pitches_mm"]
            check(old>middle>fine==newfine,"wrong refined FV pair")
            for name in ("rails","overlay_rails"):
                before=prior.get(name,{})
                after=data.get(name,{})
                check(before.keys()==after.keys(), "different overlay nets")
                for rail in before:
                    def shared(d):
                        return [x for x in d[rail]["samples"] if x["pitch_mm"]==fine]
                    check(shared(before)==shared(after),"changed shared fine samples")
    else:
        packet2={}
        data={}
    for name,core,token in (("primary",prior,binding["primary"]),("refined",data,stamp(extra) if packet2 else "")):
        if not core.get("complete"):
            continue
        axes=fv.score10.finite_volume(core)
        expected=record["fv"] if name=="primary" else packet2["axes"]
        check(axes["dc_W"]==expected["dc_W"]
              and (name=="primary" or axes["rail_W"]==expected["rail_W"]),
              "changed FV totals or rail assignments")
        for contact in CONTACTS:
            points=fv_points(core,axes,contact,loads)
            for point in points.values():
                point["sha256"]=token
            output[name,contact]=points
    return output


def details(board, seed, family, rails, entries, method, layout):
    study,model=method
    first,second=entries
    check(first.keys()==second.keys(),"different sample support")
    for key in sorted(first):
        pitch,x,y=key
        h,t=first[key],second[key]
        check(h["rails"].keys()==t["rails"].keys()==rails.keys(),"different rail definitions")
        for net in sorted(rails):
            row=dict(board=board,seed=seed,family=family,study=study,method=model,scope=h.get("scope","FV"),
                     pitch_mm=pitch,phase_x=x,phase_y=y,net=net,
                     role="supply" if net==SUPPLY[board] else "return" if net=="GND" else "other",
                     load_sha256=digest(rails[net]),
                     positive_A=fsum(a for a in rails[net].values() if a>0))
            for side,sample,member in zip(("before","after"),(h,t),layout,strict=True):
                check(0<=sample["rails"][net]<=sample["total"]+1.e-15,"bad loss partition")
                row[side+"_job"]=member["job"]
                row[side+"_file"]=member["saved"]
                row[side+"_packet"]=sample["sha256"]
                row[side+"_mesh"]=sample.get("mesh")
                row[side+"_contact"]=sample["contacts"].get(net,"peec")
                row[side+"_quantized"]=sample["quantized"].get(net,False)
                row[side+"_max_kcl"]=sample["kcl"]
                row[side+"_max_energy"]=sample["energy"]
                row[side+"_uW"]=sample["rails"][net]*1.e6
                row[side+"_total_uW"]=sample["total"]*1.e6
            row["delta_uW"]=row["after_uW"]-row["before_uW"]
            yield row


def audit(folder,root):
    """Join already verified copper trials to their own registered PEEC and FV receipts."""
    from grade_contacts import g
    from copper_rail_readback21 import derive
    with (folder/"copper-trials.csv").open(encoding="utf-8",newline="") as f:
        roster={(r["board"],int(r["seed"]),r["arm"]):r for r in csv.DictReader(f)}
    retained={(b,s,p) for b in BOARDS for s in SEEDS for p in PARENTS
              if all(roster[b,s,a]["usable"]=="True" for a in (p,p+"local"))}
    cases,holds=[],[]
    work=root/"clean"
    plan=read(work/"plan/fieldplan.json")
    check(stamp(work/"plan/fieldplan.json")==PLAN,"wrong study")
    for board in BOARDS:
        keys=sorted(k for k in retained if k[0]==board)
        if not keys:
            continue
        study=work/("edit-"+board)
        judge=packet(study/"judgments.json")
        check(judge["fieldplan"]==plan["sha256"] and
              judge["manifest"]==read(study/"manifest.json")["manifest_sha256"],"wrong field study")
        records={(r["seed"],r["arm"]):r for r in judge["records"]}
        native={(r["seed"],r["arm"]):(r,q) for r,q in g.frozen(study,study/"audit.json")}
        for b,s,p in keys:
            arms=(p,p+"local")
            ledger=[roster[b,s,a] for a in arms]
            loads=read(root/"copper/jobs"/f"{b}-{s}"/p/"loads.json")
            check(SUPPLY[b] in loads and "GND" in loads,"missing active supply/return")
            support=[]
            for name,member in zip(arms,ledger,strict=True):
                r=records[s,name]
                check(r["strict"] and r["job"]==member["job"] and r["file_sha"]==member["saved"]
                      and r["artifact_sha"]==member["artifact"],"unbound measurement")
                support.append(extract(study,r,plan,native[s,name],loads))
            for lane in LANES:
                a,z=[x.get(lane) for x in support]
                if (not a or not z or a.keys()!=z.keys()
                        or any(a[k].get("scope")!=z[k].get("scope") for k in a)):
                    holds.append((b,s,p,*lane))
                    continue
                cases.extend(details(b,s,p,loads,(a,z),lane,ledger))
    write(folder/"copper-rails.csv",cases)
    summary=list(derive(folder))
    write(folder/"copper-returns.csv",summary)
    print(len(cases),"rail samples",len(summary),"registered comparisons",len(holds),"missing paired supports")
    if holds:
        print(*holds,sep="\n")


def write(path,data):
    check(data,"missing published data")
    with path.open("x",encoding="utf-8",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=list(dict.fromkeys(k for r in data for k in r)),lineterminator="\n")
        writer.writeheader()
        writer.writerows(data)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    parser.add_argument("folder",type=Path)
    args=parser.parse_args()
    root=args.root.resolve()
    verify_plan(root)
    check(snapshot(root/"copper")==read(HERE/"copper-lock21.json"),"unsealed prospective screens")
    audit(args.folder,root)
