# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent accounting for copper editing on paired routed drafts.

Opening a shared menu does not grant the control the other arm's measurements.
Keep the common measurement cost separate. Use an explicit upper charge for
a consumer of that menu. Bare native rows have no reviewer or measurement fee.
"""
from collections import Counter
import argparse
import math
from pathlib import Path
from statistics import mean, median

from bench10 import MODES
from experiment9 import PCB, files, read, save, sha


def metered(value):
    used = value.get("usage") or {}
    total, cached, output = (used.get(k,0) for k in ("input_tokens","cached_input_tokens","output_tokens"))
    reasoning = used.get("reasoning_output_tokens",0)
    if not (0<=cached<=total and 0<=reasoning<=output and total>0):
        raise ValueError("missing or invalid token accounting")
    return dict(model_s=value["seconds"], sessions=1, input_tokens=total, cached_input_tokens=cached,
                output_tokens=output, reasoning_output_tokens=reasoning, total_tokens=total+output)


def cost(model, stages):
    value = dict.fromkeys(("total_tokens","input_tokens","cached_input_tokens","output_tokens",
                           "reasoning_output_tokens","sessions","model_s"),0)
    for session in model:
        for k,v in metered(session).items():
            value[k]+=v
    value.update(cpu_s=math.fsum(r["cpu_s"] for r in stages),
                 stage_s=math.fsum(r["wall_s"] for r in stages),
                 peak_stage_MiB=max((r["max_rss_KiB"]/1024 for r in stages),default=0))
    value["serial_s"]=value["model_s"]+value["stage_s"]
    if not all(x>=0 and math.isfinite(x) for x in value.values()):
        raise ValueError("invalid timing")
    return value


def stages(path):
    out={}
    for child in path.glob("*-timing.json"):
        row = read(child)
        if child.name!=row["task"]+"-timing.json":
            raise ValueError("mislabelled timing")
        out[row["task"]]=row
    return out


def attempt(work, key, slot, boards):
    machine = slot.startswith("t")
    trial = ((work/"machine"/key/slot) if machine else
             work/"ordinary"/key if slot=="m1" else work/"retry"/key/slot[1:])
    session=None
    timing = stages(trial)
    if not machine:
        root = work/("first" if slot=="m1" else "attempt-"+slot[1:])
        answer = read(root/"queue"/(key+".1.json"))
        session = dict(usage=answer["usage"],seconds=answer["duration"])
    path = trial/"outcome.json"
    if not path.exists():
        if slot in boards or not machine or timing:
            raise ValueError("missing editor outcome")
        return [], []
    outcome = read(path)
    if not machine and (session["usage"]!=outcome["usage"] or session["seconds"]!=outcome["wall_s"]):
        raise ValueError("mismatched model usage")
    expected = {"refill","drc"} if "native" in outcome else set()
    if not machine and ("native" in outcome or "apply" in timing):
        expected.add("apply")
    if set(timing)!=expected:
        raise ValueError("incomplete stage timing")
    if (outcome["selected"]=="candidate")!=(slot in boards):
        raise ValueError("mismatched slot")
    if slot in boards and files(trial/PCB)!=boards[slot]:
        raise ValueError("candidate geometry changed")
    return ([session] if session else []),list(timing.values())


def ledger(work, spool):
    for name,d in read(spool/"seal.json").items():
        if sha(spool/name)!=d:
            raise ValueError("changed choice ledger")
    all_starts = read(work/"all.json")
    inputs = read(work/"inputs.json")
    picks = read(spool/"picks.json")
    numbered = {name.removesuffix("machine") for name in
                (key[len(start)+1:] for start in inputs for key in picks if key.startswith(start+"-"))}
    if not numbered or numbered-set(MODES):
        raise ValueError("unknown editor policy")
    # Reject an incomplete paired comparison. Automatically scored companions
    # have their own charges and no chooser call.
    policies = {arm for name in numbered for arm in
                ([name,name+"machine"] if name in ("single","paired","judged","contact","portfolio") else [name])}
    if set(picks)!={key+"-"+arm for key in inputs for arm in policies}:
        raise ValueError("unpaired editor arms")
    audit,chosen = {},{}
    for entry in read(spool/"audit.json"):
        k = (entry["board"],entry["seed"],entry["arm"])
        records = audit.setdefault(k,{})
        if entry["id"] in records or entry["files"][".kicad_pcb"]!=entry["pcb_sha256"]:
            raise ValueError("invalid audit row")
        records[entry["id"]]=entry["files"]
        if entry["chosen"]:
            if k in chosen:
                raise ValueError("duplicate pick")
            chosen[k]=entry["id"]
    groups = {}
    cases = {}
    for key,meta in all_starts.items():
        cases[key] = case = {k:meta[k] for k in ("board","seed","parent","statuses")}
        if key not in inputs:
            case["missing_draft"] = True
            continue
        if inputs[key]!=meta:
            raise ValueError("changed draft record")
        root = work/"evidence"/key
        attempts,boards = read(root/"attempts.json"),read(root/"boards.json")
        if meta["files"]!=boards["input"] or meta["files"]!=files(work/"starts"/key/PCB):
            raise ValueError("changed input")
        trial = {slot:attempt(work,key,slot,boards) for slot in attempts}
        automatic = work/"machine"/key
        propose=stages(automatic)
        shared=stages(root)
        if (set(propose)!={"review","step"}|({"stage"} if read(automatic/"manifest.json")["offered"] else set())
                or set(shared)!=({"physical"} if len(boards)>1 else set())):
            raise ValueError("missing measurement")
        case.update(attempts=attempts, tools=cost([],propose.values()), shared=cost([],shared.values()),arms={})
        for arm in sorted(policies):
            pick = picks.pop(key+"-"+arm)
            ids = MODES[arm.removesuffix("machine")]
            if set(ids)-set(attempts):
                raise ValueError("missing effort or unexercised comparison")
            menu = {"input",*ids}.intersection(boards)
            tag = (meta["board"],meta["seed"],arm)
            choice = pick["choice"]
            records = audit.pop(tag)
            if (records!={n:boards[n] for n in menu} or pick["eligible"]!=len(menu)
                    or choice!=chosen.get(tag) or (choice is None)!=bool(pick.get("failed"))):
                raise ValueError("choice does not match locked options")
            uses_judge = arm!="tools" and not arm.endswith("machine") and len(menu)>1
            if uses_judge!=("answer" in pick):
                raise ValueError("missing choice session")
            model = [s for slot in ids for s in trial[slot][0]]
            if uses_judge:
                model.append(pick)
            local = [s for slot in ids for s in trial[slot][1]]
            if any(i.startswith("t") for i in ids):
                local.extend(propose.values())
            fee = list(shared.values()) if arm not in ("native","first") and len(menu)>1 else []
            r = case["arms"][arm] = dict(choice=choice, offered=len(menu)-1, slots=len(ids),
                    local=cost(model,local), inclusive=cost(model,local+fee))
            groups.setdefault(arm,[]).append(r)
    if audit or picks or set(inputs)-set(all_starts):
        raise ValueError("unmatched evidence")
    return dict(all=len(cases), paired=len(inputs), cases=cases, audit_sha256=sha(spool/"audit.json"),
                summary={k:summary(v) for k,v in groups.items()},
                coverage="Serial process times on usable routed drafts. Layout and referee excluded. "
                         "Inclusive adds the entire shared portfolio measurement for nontrivial measured menus. "
                         "Local excludes that measurement. Machine proposal costs include full batch staging. "
                         "An unused staging slot is not reallocated. RSS is the largest reported stage peak. "
                         "Input includes cached tokens. Reasoning is part of output. No model memory data.")


def summary(rows):
    out = dict(n=len(rows), failed=sum(r["choice"] is None for r in rows),
               retained=sum(r["choice"]=="input" for r in rows),
               no_option=sum(r["offered"]==0 for r in rows),
               choices=dict(Counter(r["choice"] for r in rows if r["choice"])))
    for stage in ("local","inclusive"):
        out[stage]={}
        for key in rows[0][stage]:
            v=[r[stage][key] for r in rows]
            out[stage][key]=dict(mean=mean(v),median=median(v),max=max(v))
    return out


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("work","spool","output"):
        p.add_argument(k,type=Path)
    a=p.parse_args()
    results=ledger(a.work,a.spool)
    save(a.output,results)
    for name,r in results["summary"].items():
        t=r["inclusive"]
        print(name,r["n"],r["no_option"],r["failed"],r["retained"],
              round(t["serial_s"]["mean"],1),round(t["total_tokens"]["mean"]),round(t["peak_stage_MiB"]["max"]))
