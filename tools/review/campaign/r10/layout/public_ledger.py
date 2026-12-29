# SPDX-License-Identifier: GPL-3.0-or-later
"""Audit the paired public transfer panel after all ballot files are sealed.

Model sessions are charged to their respective workflows, not to an oracle
pool. Native copies can be shared between identical logical attempts. Check
all shared receipts, charge each logical attempt, count physical work once.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
import math
from pathlib import Path
import re

import ledger as L
from ledger import check, read, sha, digest


NAMES = ("auto","raw","fit","retry","coach")
TRIALS = dict(literal=(False,["raw","retry"]), hybrid=(True,["fit","coach"]),
              literalview=(True,["raw","retry"]), hybridblind=(False,["fit","coach"]),
              deterministic=(True,["auto"]))
STAGES = L.STAGES | {"reserve","prewire"}


def policy(case, assisted, offered, choice, ballot):
    """Separate model feedback cost, chooser information and offline inspection."""
    slots = {k:case["slots"][k] for k in offered}
    if offered==["auto"]:
        check(ballot["sessions"]==0,"model-free control called a selector")
        sketches = []
    else:
        sketches = [case["models"]["first"],case["models"][offered[1]]]
    measured = set(offered) if assisted else set()
    if "coach" in offered:
        # Even a native-only vote received a second sketch based on this meter.
        measured.add("fit")
    first = {offered[0]:slots[offered[0]]} if sketches else {}
    model = L.combine(sketches+[ballot])
    extra = [row["extra_planning"] for row in slots.values() if "extra_planning" in row]
    total = L.cost(slots,measured)
    lab = L.cost(slots,slots)
    return dict(offered=offered,estimated_menu=assisted,choice=choice,measured=sorted(measured),
                eligible=sum(s["eligible"] for s in slots.values()),
                sketch_cost=L.combine(sketches),selector_cost=ballot,model=model,
                retry_feedback=L.cost(first,measured),additional_slots=["planning"]*len(extra),
                additional_cost=L.totals([L.cost({"plan":r}) for r in extra]),
                workflow=total,instrumented=lab,total_s=model["seconds"]+total["wall_s"],
                instrumented_total_s=model["seconds"]+lab["wall_s"])


def share(folder,row,previous):
    """Reconcile an alias with the exact physical files of an earlier attempt."""
    r = read(folder/"result.json")
    if "shared_trial_sha256" not in r:
        return
    peer = digest(r["shared_trial_sha256"])
    check(peer in previous,"unknown or later route credit")
    owner,name = previous[peer]
    proof = read(owner/"result.json")
    check("reservation" not in proof and "reservation" not in r and r["shared_arm"]==proof["arm"]
          and all(r.get(k)==proof.get(k) for k in
                  ("budget_s","rounds","pitch","source_files","pose_sha256","review_inputs_sha256",
                   "seed","fixed","native_policy_sha256","placed_sha256","status","sha256")),
          "different physical trial")
    stages = [k for k in ("preflight","route","refill","drc","measure") if k in proof["stages"]]
    check(stages and proof["attempted"]==("route" in stages)
          and "shared_trial_sha256" not in proof and stages==r["shared_stages"]
          and all(r["stages"][k]==proof["stages"][k] for k in stages),
          "incorrect shared stages")
    for filename in ("placed.kicad_pcb","preflight.json","route.json","board.kicad_pcb",
                     "drc.json","record.json","identity.json"):
        a,b = folder/filename,owner/filename
        check(a.exists()==b.exists() and (not a.exists() or sha(a)==sha(b)),"changed shared evidence")
    check(sha(folder/"independent_placed.kicad_pcb")==r["independent_placed_sha256"]
          and sha(folder/"placed.kicad_pcb")==r["placed_sha256"],"changed placement copy")
    charged = sum(row["stages"][k]["wall_s"] for k in stages)
    check(math.isclose(L.number(r["shared_s"]),charged)
          and math.isclose(L.number(r["executed_s"])+charged,r["total_s"]),"incorrect route debit")
    row.update(shared_with=name,shared_stages=stages,shared_s=charged)


def reservation(folder,row,request):
    """A missing option may cost planning. Never replace an attempted route."""
    run = read(folder/"result.json")
    extra = folder.parent/"reservation-unavailable"
    if not request.is_file():
        check("reserve" not in run["stages"] and not extra.exists(),"undeclared reservation")
        return
    order = read(request)
    check(order.get("opens") and set(order.get("route_sensitive",()))<=set(order["opens"]),
          "reservation does not name a prior open")
    row["reservation_sha256"] = sha(request)
    if extra.is_dir():
        r = read(extra/"result.json")
        check(r["status"]=="no reservation" and not r["attempted"] and r["reservation_count"]==0
              and "reserve" in r["stages"] and set(r["stages"])<={"reserve","layout","stage"}
              and "reserve" not in run["stages"] and read(extra/"reserve.json")==order
              and read(extra/"lanes.json")["reservations"]==[]
              and all(r[k]==run[k] for k in ("source_files","pose_sha256","seed","review_inputs_sha256")),
              "reservation fallback changed placement or retried a physical attempt")
        stages = L.timing(r["stages"],allowed=STAGES)
        total = L.number(r["total_s"])
        check(total+1.e-6>=sum(v["wall_s"] for v in stages.values()),"missing planning overhead")
        row.update(reservation="unavailable",extra_planning=dict(stages=stages,trial_s=total,
                   result_sha256=sha(extra/"result.json")))
        row["trial_s"] += total
        row["stages"].update({"unavailable_"+k:v for k,v in stages.items()})
    elif "reservation" in run:
        receipt = read(folder/"prewire.json")
        check(run["reservation"]==receipt and receipt["variant"]=="R1"
              and receipt["parent_sha256"]==run["placed_sha256"]
              and receipt["board_sha256"]==sha(folder/"prewired.kicad_pcb")
              and set(receipt["nets"])<=set(order["opens"])
              and read(folder/"reserve.json")==order and "shared_trial_sha256" not in run,
              "reservation differs from the first available option")
        row["reservation"] = "staged"
    else:
        check(not run["attempted"],"unaccounted placement reservation")
        row["reservation"] = "not_staged"


def verify_sources(origin,retry,coach):
    frozen = read(origin/"frozen.json")
    policy = frozen["protocol"]
    check(policy["literal"]==["raw","retry"] and policy["hybrid"]==["fit","coach"] and
          policy["deterministic"]==["auto"] and policy["router_s"]==150 and policy["rounds"]==2
          and policy["pitch_mm"]==.5,"changed public trial contract")
    sources = {k:read(p/"inputs.json") for k,p in (("first",origin),("retry",retry),("coach",coach))}
    labels = [(n,s) for n,board in frozen["cases"].items() for s in board["seeds"]]
    keys = {f"{n}-{s}" for n,s in labels}
    check(len(keys)==len(labels) and all(set(m)==keys for m in sources.values()),"missing or duplicate input")
    for n,s in labels:
        key = f"{n}-{s}"
        check(re.fullmatch("[a-z0-9_-]+",n) and type(s) is int and s>=0,"invalid public label")
        meta = sources["first"][key]
        check((meta["board"],meta["seed"])==(n,s)
              and all(all(other[key][k]==meta[k] for k in ("board","seed","data","pcb"))
                      for other in sources.values()),"different retry input")
        expected = frozen["cases"][n]["files"]
        base = Path(meta["data"])
        check(expected["start.kicad_pcb"]==meta["pcb"] and
              all((base/p).resolve().is_relative_to(base.resolve()) and sha(base/p)==digest(h)
                  for p,h in expected.items()),"changed fixture")
    return frozen,sources


def build(origin,retry,coach,first,second,ballots):
    frozen,sources = verify_sources(origin,retry,coach)
    params = dict(time_s=150,rounds=2,pitch_mm=.5)
    cases,paths,actual = {},{},[]
    for key,meta in sorted(sources["first"].items()):
        models,poses = {},{}
        for name,root in (("first",origin),("retry",retry),("coach",coach)):
            job = root/"jobs"/key
            info = sources[name][key]
            models[name],poses[name] = L.model_session(job,info)
            if "previous" in info:
                check(sha(job/"previous.json")==info["previous"],"different feedback")
        reserves = coach/"jobs"/key/"reserve.json"
        check((sha(reserves) if reserves.is_file() else None)==sources["coach"][key].get("reserve"),
              "changed reservation input")
        case = cases[key] = dict(board=meta["board"],seed=meta["seed"],pcb_sha256=meta["pcb"],
                                 models=models,slots={},arms={})
        previous = {}
        for name in NAMES:
            tag = "refit" if name=="coach" else name
            root = second if tag in L.SECOND else first
            folder = root/key/L.SECOND.get(tag,tag)
            paths[key,name] = (folder/"board.kicad_pcb").resolve()
            requested = {} if name=="auto" else poses[name if name in poses else "first"]
            row = case["slots"][name] = L.slot(folder,tag,meta,requested,params,allowed=STAGES,allow_shared=True)
            share(folder,row,previous)
            if name=="coach":
                reservation(folder,row,coach/"jobs"/key/"reserve.json")
            else:
                check(not {"reserve","prewire"}.intersection(row["stages"]),"wrong reservation arm")
            if name in ("raw","fit"):
                session = retry if name=="raw" else coach
                evidence = read(session/"jobs"/key/"previous.json")
                if "requested" in evidence and (folder/"decision.json").is_file():
                    check(evidence["requested"]==read(folder/"decision.json")["place"],
                          "feedback came from another proposal")
                if name=="fit" and reserves.is_file():
                    check(row.get("native",{}).get("opens",0)>0
                          and evidence.get("try_escape")==read(reserves)["opens"],
                          "reservation was not requested by an open route")
            previous[row["result_sha256"]] = folder,name
            physical = {k:v for k,v in row["stages"].items() if k not in row.get("shared_stages",())}
            actual.append(dict(trial_s=row["trial_s"]-row.get("shared_s",0.),stages=physical))
        check(len({r["review_inputs_sha256"] for r in case["slots"].values()})==1,
              "electrical conditions changed")
    seals = L.apply_ballots([ballots],cases,paths,sources["first"],TRIALS,account=policy)
    rows = list(cases.values())
    all_slots = [r for c in rows for r in c["slots"].values()]
    model = L.combine([m for row in rows for m in row["models"].values()]
                       +[a["selector_cost"] for row in rows for a in row["arms"].values()])
    stages = L.totals([L.cost({"r":x},["r"]) for x in actual])
    return dict(schema="haslam.layout.public/1",frozen_sha256=sha(origin/"frozen.json"),
                wheel_sha256=digest(frozen["wheel"]),ballot_sha256=seals,
                parameters=params,cases=rows,slots={n:L.yields([r["slots"][n] for r in rows]) for n in NAMES},
                arms={n:L.summary(rows,n) for n in TRIALS},
                unique=dict(model=model,physical=stages,
                            shared_slots=sum("shared_stages" in r for r in all_slots),
                            native_executions=sum("route" in a["stages"] for a in actual),
                            reservation_statuses=dict(Counter(r["reservation"] for r in all_slots
                                                               if "reservation" in r)),
                            instrumented_s=model["seconds"]+stages["wall_s"]),
                basis=["Pre-referee native gates. Keep solver gaps separate from successful routing.",
                       "Both paired policies pay for shared routing. Unique costs count the execution once.",
                       "The hybrid sketch uses its first measurement even in the native-only chooser ablation.",
                       "The native control excludes both offline estimates. The automatic control has one trial.",
                       "Planning an unavailable reservation costs time and permits no second physical route.",
                       "Serial durations exclude concurrency, queues and referee runs. CPU and peak single-process"
                       " resident memory cover timed stages only. Token subsets are included in their totals."])


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for n in ("origin","retry","coach","first","second","ballots","out"):
        ap.add_argument(n,type=Path)
    args = ap.parse_args()
    result = build(args.origin,args.retry,args.coach,args.first,args.second,args.ballots)
    with args.out.open("x",encoding="utf-8") as stream:
        json.dump(result,stream,sort_keys=True,allow_nan=False,indent=2)
    print(len(result["cases"]),sha(args.out))


if __name__=="__main__":
    main()
