# SPDX-License-Identifier: GPL-3.0-or-later
"""Join every manifest slot to both independent checks, retaining all failures."""
from collections import Counter
from pathlib import Path
import argparse
import csv
import hashlib
import json
import os
import math

ARMS = ("ordinary", "measure", "suggest", "combined")
LABEL = dict(ordinary="Astra alone", measure="Measurements", suggest="Suggestions", combined="Combined", human="Human")
SEEDS = ("211","347","569")


def read(p):
    return json.loads(p.read_text()) if p.exists() else {}


def save(path, records):
    with path.open("w", newline="") as f:
        out = csv.DictWriter(f, fieldnames=list(dict.fromkeys(k for r in records for k in r)))
        out.writeheader()
        out.writerows(records)


def valid(x):
    return type(x) in (int,float) and math.isfinite(x)


def action(reply):
    t=reply.get("text","")
    if not t:
        return None
    try:
        decision=json.loads(t[t.index("{"):t.rindex("}")+1])
        # Option zero is an explicit choice.
        return "+".join(sorted(k for k,v in decision.items() if k in ("option","addition") or
                                (k in ("reset","place","geometry","tracks","width") and v))) or "keep"
    except (ValueError,AttributeError):
        return "invalid"


def scale(x,factor=1):
    return x*factor if valid(x) else None


def observations(ev, name, *, nominal=False):
    traces = [o["values"] for o in ev.get("observations",[]) if o["id"]==name]
    if not traces or any(not v or not all(map(valid,v)) for v in traces):
        return None
    if nominal:
        return traces[0][0] if len(traces)==1 else None
    return max(abs(x) for trace in traces for x in trace)


def fingerprint(ev):
    facts = sorted((r["subject"],r["name"],str(r["typ"]),str(r.get("lo")),str(r.get("hi")))
                   for r in ev.get("ledger",[]) if r["name"] in ("I_A","V_V","f_sw_Hz"))
    return hashlib.sha256(json.dumps(facts).encode()).hexdigest()[:16]


def scope(ev, metric):
    def identity(o):
        # DC scope embeds the measured losses. Compare covered nets, not
        # the values being evaluated. Preserve all observer identities.
        s=dict(o.get("scope") or {})
        if metric=="loss.copper" and s.get("kind")=="dc_loss":
            for k in ("dc_other_W","ac_W"):
                s.pop(k,None)
            for k in ("by_net","nets"):
                if k in s:
                    s[k]=sorted(s[k])
        return s
    return sorted(json.dumps([identity(o),o.get("unit"),len(o.get("values",[]))],sort_keys=True)
                  for o in ev.get("observations",[]) if o.get("id")==metric)


def result(name, seed, arm, revision, path, human, selected):
    data = read(path / "stats.json")
    status = data.get("status","no layout" if (path/"failed.json").exists() else "pending")
    row = dict(board=name,seed=seed,arm=arm,revision=revision,selected=selected,
               status=status,native_errors=sum(data.get("errors",{}).values()) if "errors" in data else None,
               opens=data.get("opens"),mechanical=data.get("geometry",{}).get("feasible_2d"),
               clean=bool(data.get("clean") and status=="done"),via=data.get("via"),
               elapsed_verification_s=data.get("elapsed"),path=str(path/"board.kicad_pcb"))
    if status!="done":
        return row
    src = Path("data")/name/"human.kicad_pcb" if arm=="human" else Path("runs")/f"{name}-{seed}-{arm}"/revision/"board.kicad_pcb"
    if hashlib.sha256(src.read_bytes()).hexdigest()!=data["input_sha256"]:
        raise ValueError(f"input changed {src}")
    if hashlib.sha256(Path(row["path"]).read_bytes()).hexdigest()!=data["refilled_sha256"]:
        raise ValueError(f"refilled layout changed {path}")
    samples=data.get("dc",{})
    row["distinct"]=bool(data.get("distinct_mesh")) and all(data["distinct_mesh"].values())
    for pitch, tag in (("0.25",""),("0.5","coarse_")):
        sample=samples.get(pitch,{})
        row[tag+"probe_uW"]=scale(sample.get("sum_probe_loss_W"),1e6)
        row[tag+"area_mm2"]=sample.get("loop",{}).get("area_mm2")
        drops=[r.get("drop_V") for r in sample.get("nets",{}).values()]
        row[tag+"drop_mV"]=max(drops)*1e3 if drops and all(map(valid,drops)) else None
    for pitch,tag in (("0.32",""),("0.42","coarse_")):
        ev=data.get("excitation",{}).get(pitch,{})
        baseline=human.get("excitation",{}).get(pitch,{})
        complete=ev.get("total",{}).get("complete") and not ev.get("open_cells") and not ev.get("dc_open_rails")
        row[tag+"complete"]=bool(complete)
        row[tag+"facts"]=fingerprint(ev) if ev else None
        row[tag+"facts_match"]=bool(ev and baseline and fingerprint(ev)==fingerprint(baseline))
        row[tag+"cells_match"]=bool(ev and baseline and
            sorted(c["cell"] for c in ev.get("cells",[]))==sorted(c["cell"] for c in baseline.get("cells",[])))
        for key,metric,factor in (("loss.copper","loss_uW",1e6),("loss.copper_ac","ac_uW",1e6),
                                  ("pickup.peak","pickup_mV",1e3),("overshoot.peak","overshoot_V",1),
                                  ("temp.junction","temp_C",1)):
            row[tag+"worst_"+metric]=scale(observations(ev,key),factor)
            row[tag+metric+"_matched"]=bool(scope(ev,key) and scope(ev,key)==scope(baseline,key))
            if key.startswith("loss"):
                row[tag+metric]=scale(observations(ev,key,nominal=True),factor)
        cells=[c.get("L_loop_nH") for c in ev.get("cells",[])]
        row[tag+"nH"]=max(cells) if cells and all(map(valid,cells)) else None
    row["eligible"]=row["clean"] and row["distinct"] and valid(row["probe_uW"]) and valid(row["coarse_probe_uW"])
    row["qualified_excitation"]=bool(row["eligible"] and all(row[p+t] for p in ("","coarse_")
                                                          for t in ("complete","facts_match","cells_match")))
    return row


def compare(a,b,axis="probe_uW"):
    if not a.get("eligible") or not b.get("eligible"):
        return "unavailable"
    if axis in ("loss_uW","nH") and not (a.get("qualified_excitation") and b.get("qualified_excitation")):
        return "unavailable"
    if axis=="loss_uW" and not all(r.get(p+"loss_uW_matched") for p in ("","coarse_") for r in (a,b)):
        return "unavailable"
    sa=[a.get(axis),a.get("coarse_"+axis)]
    sb=[b.get(axis),b.get("coarse_"+axis)]
    if not all(map(valid,sa+sb)):
        return "unavailable"
    if max(sa)<min(sb):
        return "lower"
    if min(sa)>max(sb):
        return "higher"
    if sa==sb:
        return "same samples"
    return "overlap"


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("output",type=Path)
    ap.add_argument("--partial",action="store_true")
    args=ap.parse_args()
    out=args.output
    out.mkdir(parents=True,exist_ok=True)
    queue=Path(os.environ["T"])/"queue"
    jobs=read(Path("manifest.json"))
    names=sorted({j.split("-")[0] for j in jobs})
    if len(names)!=12 or len(jobs)!=144 or set(jobs)!={f"{b}-{s}-{a}" for b in names for s in SEEDS for a in ARMS}:
        raise ValueError("incomplete manifest")
    refs={n:read(Path("reference")/n/"stats.json") for n in names}
    human={n:result(n,"","human","",Path("reference")/n,refs[n],True) for n in names}
    rows=[]
    sessions=[]
    chosen={}
    for job in jobs:
        name, seed, arm=job.split("-")
        d=Path("runs")/job
        choice=read(d/"selected.json").get("select")
        turns=[read(queue/f"{job}.{i}.json") for i in (1,2,3)]
        # Resume reports cumulative usage. Counting all three would double bill.
        usage=next((t["usage"] for t in reversed(turns) if t.get("usage")),{})
        first=turns[0].get("usage",{})
        details=dict(job=job,board=name,seed=seed,arm=arm,choice=choice,turns=sum("text" in t for t in turns),
                     first_action=action(turns[0]),second_action=action(turns[1]),
                     first_s=turns[0].get("duration"),
                     first_tokens=first.get("input_tokens",0)+first.get("output_tokens",0) if first else None,
                     model_s=sum(t.get("duration",0) for t in turns),input=usage.get("input_tokens"),
                     cached=usage.get("cached_input_tokens"),output=usage.get("output_tokens"),
                     total=usage.get("input_tokens",0)+usage.get("output_tokens",0) if usage else None)
        trials=[]
        for label in "AB":
            r=result(name,seed,arm,label,Path("checks")/job/label,refs[name],label==choice)
            local=read(d/label/"result.json")
            r.update(editor_s=local.get("editor_s"),mm=local.get("length_mm"),
                     editor_failed="editor_failure" in local, screen_error="screen_unavailable" in local)
            r["screen_area_mm2"]=scale(local.get("loop_mm2"))
            r["editor_clean"]=bool(local.get("errors")==local.get("opens")==0 and local.get("mechanical"))
            r["repeated_mesh"]=bool(local.get("repeated_mesh"))
            probes=list(local.get("probes_uW_mV",{}).values())
            if probes and all(isinstance(p,list) and valid(p[0]) for p in probes):
                r["screen_uW"]=sum(p[0] for p in probes)
            rows.append(r)
            trials.append(r)
        selected=next((r for r in trials if r["selected"]),{})
        chosen[name,seed,arm]=selected
        details.update(clean=bool(selected.get("clean")),eligible=bool(selected.get("eligible")),
                       any_clean=any(r["clean"] for r in trials),editor_s=sum(r.get("editor_s") or 0 for r in trials),
                       selected_uW=selected.get("probe_uW"))
        sessions.append(details)
    if not args.partial:
        if (any(r["status"] not in ("done","no layout") for r in rows)
                or any(s["turns"]!=3 or s["choice"] not in ("A","B") for s in sessions)):
            raise RuntimeError("missing verification or incomplete session")
    for s in sessions:
        b,seed,arm=s["board"],s["seed"],s["arm"]
        a=chosen[b,seed,arm]
        for key,baseline in [("human",human[b]),("ordinary",chosen[b,seed,"ordinary"])]:
            for axis in ("probe_uW","loss_uW","nH","area_mm2","drop_mV"):
                s[key+"_"+axis]=compare(a,baseline,axis)
    save(out/"candidates.csv",[*human.values(),*rows])
    save(out/"sessions.csv",sessions)
    index=[]
    for board in names:
        items=[]
        for arm in ("human",*ARMS):
            pool=[human[board]] if arm=="human" else [chosen[board,s,arm] for s in SEEDS]
            if args.partial and arm!="human":
                pool=[r for r in rows if r["board"]==board and r["arm"]==arm and r["revision"]=="A"]
            candidates=[r for r in pool if r.get("eligible")]
            if not candidates and arm!="human":
                caption="No eligible first layout yet" if args.partial else "No clean measured selection"
                items.append(dict(label=LABEL[arm],caption=caption,path=None))
                continue
            best=min(candidates,key=lambda r:r["probe_uW"]) if candidates else pool[0]
            loss=best.get("probe_uW")
            text=(f"{loss/1e3:.3f} mW" if loss>=1000 else f"{loss:.2f} µW") if loss is not None else "Unresolved"
            if best.get("qualified_excitation") and valid(best.get("nH")):
                text+=f"  ·  {best['nH']:.2f} nH"
            if not best.get("clean"):
                text+="  ·  flagged"
            items.append(dict(label=(LABEL[arm]+" "+best["seed"]).strip(),caption=text,path=best["path"]))
        title=read(Path("data")/board/"brief.json")["title"]
        index.append(dict(board=board,title=title+(" · First pass" if args.partial else ""),items=items))
    (out/"index.json").write_text(json.dumps(index,indent=1))
    for arm in ARMS:
        group=[s for s in sessions if s["arm"]==arm]
        print(arm,sum(r["clean"] for r in group),sum(r["any_clean"] for r in group),sum(r["total"] or 0 for r in group),
              "vs human",dict(Counter(r["human_probe_uW"] for r in group)),
              "vs ordinary",dict(Counter(r["ordinary_probe_uW"] for r in group)))
    print("status",Counter(r["status"] for r in rows))


if __name__=="__main__":
    main()
