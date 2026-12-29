# SPDX-License-Identifier: GPL-3.0-or-later
"""Charge the complete placement-to-edit chain, including failed starts.

A reused proposal or layout is still charged to each policy using it.
Calibration-only stages and independent grading are kept separate. Never
charge model-only arms the software's offline scoring fee.
"""
from argparse import ArgumentParser
from collections import Counter
import math
from pathlib import Path
from statistics import mean,median

from cost10 import attempt,cost,stages
from experiment9 import PCB,files,read,save,sha
from finish10 import jobs
from bench10 import MODES
from carry10 import verify


def merge(*fees):
    fields=set(cost([],[]))
    if any(set(row)!=fields for row in fees):
        raise ValueError("missing resource field")
    return {k:(max(r[k] for r in fees) if k=="peak_stage_MiB" else sum(r[k] for r in fees))
            for k in sorted(fields)}


def total(rows):
    if not rows:
        return None
    return dict(n=len(rows),aggregate=merge(*rows),mean={k:mean(r[k] for r in rows) for k in rows[0]},
                median={k:median(r[k] for r in rows) for k in rows[0]})


def ballot(pick,choices, *, machine=False):
    chosen=pick["choice"]
    if (pick["eligible"]!=len(choices) or (chosen and chosen not in choices) or
        (len(choices)==1 and chosen!=next(iter(choices))) or
        (not choices and chosen is not None) or
        (len(choices)>1 and not machine)!=("answer" in pick)):
        raise ValueError("miscounted choice")
    if not machine and choices and (chosen is None)!=bool(pick.get("invalid_response") or pick.get("failed")):
        raise ValueError("missed decision failure")
    return cost([pick] if "answer" in pick else [],[])


def placement(folder,prior):
    verify(folder)
    choices=read(folder/"picks.json")
    starts={f'{r["board"]}-{r["seed"]}':r for r in prior["starts"]}
    if len(starts)!=len(prior["starts"]):
        raise ValueError("duplicate start")
    outcomes={}
    for name,group in prior["opportunities"].items():
        results=outcomes[name]={}
        for key,s in starts.items():
            valid=set()
            process=[]
            for slot in group["slots"]:
                trial=s["slots"][slot]
                if trial["eligible"]:
                    valid.add(slot)
                # trial_s includes orchestration outside the measured
                # subprocesses. Blind policies never consume the optional
                # offline score from the same physical trial.
                measured=slot in group["measured"]
                meters=[v for stage,v in trial["stages"].items() if stage!="measure" or measured]
                omitted=0. if measured else trial["stages"].get("measure",{}).get("wall_s",0.)
                process.append(dict(cpu_s=math.fsum(v["cpu_s"] for v in meters),
                                    wall_s=trial["trial_s"]-omitted,
                                    max_rss_KiB=max(v["peak_rss_KiB"] for v in meters)))
            pick=choices.pop(key+"-"+name)
            turns=[] if name=="deterministic" else ["first","retry" if "raw" in group["slots"] else "coach"]
            fee=cost([dict(usage=s["models"][t],seconds=s["models"][t]["seconds"]) for t in turns],process)
            decision=ballot(pick,valid)
            results[key]=dict(eligible=len(valid),chosen=pick["choice"],generation=fee,vote=decision,
                              total=merge(fee,decision))
        charged=merge(*(x["generation"] for x in results.values()))
        for key,n in (("stage_s","wall_s"),("cpu_s","cpu_s")):
            if not math.isclose(charged[key],group["charged"][n],abs_tol=1e-7):
                raise ValueError("placement stage omitted")
        if any(charged[k]!=group["sketches"].get(k,0) for k in ("sessions","input_tokens","output_tokens")):
            raise ValueError("changed placement model sessions")
        if sum(bool(r["eligible"]) for r in results.values())!=group["eligible_opportunities"]:
            raise ValueError("different placement yield")
    if choices:
        raise ValueError("unmatched placement ballot")
    return outcomes


def first(work,key):
    root=work/"first"
    rec=read(root/"receipts.json")[key]
    question=root/"queue"/(key+".1.in")
    response=question.with_suffix(".json")
    if rec["answer"]!=sha(response) or rec["prompt"]!=sha(question):
        raise ValueError("changed first turn")
    reply=read(response)
    return dict(usage=reply["usage"],seconds=reply["duration"]),rec


def edit_cost(work,key,parent,arm,spool):
    conditioned=arm!="native"
    use=MODES[arm.removesuffix("machine")]
    root=work/"evidence"/key
    tool=work/"machine"/key
    manifest=read(tool/"manifest.json")
    boards=read(root/"boards.json")
    attempts=read(root/"attempts.json")
    if (files(work/"starts"/key/PCB)!=boards["input"] or boards["input"]!=parent["files"]
            or manifest["parent"]!=parent["files"] or not set(use)<=attempts.keys()):
        raise ValueError("editor parent or slots changed")
    offered={"input",*use}&boards.keys()
    choice=read(spool/"picks.json")[key+"-"+arm]
    choices=[r for r in read(spool/"audit.json") if r["board"]==parent["board"]
             and r["seed"]==parent["seed"] and r["arm"]==arm]
    if (len(choices)!=len(offered) or {r["id"] for r in choices}!=offered or
            any(r["files"]!=boards[r["id"]] or r["chosen"]!=(choice["choice"]==r["id"])
                or files(Path(r["file"]))!=r["files"] or files(Path(r["before"]))!=parent["files"]
                for r in choices)):
        raise ValueError("selection outside eligible menu")
    vote=ballot(choice,offered,machine=arm.endswith("machine"))
    proposal,receipt=first(work,key)
    models,local=[],[]
    if conditioned:
        if manifest["proposal"]["receipt"]!=receipt or manifest["machine_count"]!=4:
            raise ValueError("wrong model idea or software trial count")
        models.append(proposal)
        prepared=stages(tool)
        expected={"review","step","menu"}|({"stage"} if manifest["requested"] else set())
        if set(prepared)!=expected:
            raise ValueError("incomplete proposal cost")
        local+=prepared.values()
    for slot in use:
        sessions,times=attempt(work,key,slot,boards)
        if slot=="m1" and sessions!=[proposal]:
            raise ValueError("unmatched literal first response")
        models+=sessions
        local+=times
    raw=cost(models,local)
    measure=stages(root)
    if set(measure)!=({"physical"} if len(boards)>1 else set()):
        raise ValueError("incomplete comparison timing")
    upper=cost([],list(measure.values()) if conditioned else [])
    return dict(statuses=[attempts[s] for s in use],offered=len(offered)-1,choice=choice["choice"],
                slots=len(use),first_answer=receipt["answer"],generation=raw,choice_fee=vote,
                measurement=upper,total=merge(raw,vote,upper))


CHAINS={
    "literal": ("literal","native","native"),
    "hybrid": ("hybrid","hybrid","portfolio"),
    "hybrid_power": ("hybrid","hybrid","portfoliomachine"),
    "shared": ("literal","shared","portfolio"),
    "shared_power": ("literal","shared","portfoliomachine"),
}


def delivery(root,prior_path,expected,placement_sha,seals):
    if sha(prior_path)!=expected:
        raise ValueError("changed placement costs")
    prior=read(prior_path)
    choices=root/"vote"
    work=root/"edit"
    support=placement(choices,prior)
    origin=root/"originb"
    for arm,key,spec,pick in jobs(origin,choices,placement_sha):
        state=read(work/arm/"all.json")[key]
        if (state["placement_seal"]!=placement_sha or
                support[arm][key]["chosen"]!=state["parent"] or
                bool(pick)!=(state["parent"] is not None) or
                pick and state["start"]!=pick["files"]):
            raise ValueError("unmatched placement decision")
    runs={}
    for track in ("native","shared","hybrid"):
        folder=root/track
        if sha(folder/"seal.json")!=seals[track]:
            raise ValueError("changed editor seal")
        verify(folder)
        runs[track]=folder
    arms={}
    lineage={}
    rows={}
    for label,(upstream,track,arm) in CHAINS.items():
        parent=work/upstream
        picks=read(runs[track]/"picks.json")
        cases=read(parent/"all.json")
        ok=read(parent/"inputs.json")
        if (cases.keys()!=support[upstream].keys() or
                {key+"-"+arm for key in ok}!={k for k in picks if k.endswith("-"+arm)}):
            raise ValueError("missing starts")
        starts=rows[label]={}
        for key,item in cases.items():
            before=support[upstream][key]
            charged=before["total"]
            result=starts[key]=dict(placement=before["chosen"],total=charged,ready=False)
            if before["chosen"] is None:
                if key in ok:
                    raise ValueError("attempted edit without a parent")
                continue
            times=stages(parent/"starts"/key)
            if set(times)!={"refill","drc"}:
                raise ValueError("unaccounted handoff")
            result["handoff"]=cost([],list(times.values()))
            result["total"]=merge(charged,result["handoff"])
            if bool(item["native"]["clear"])!=(key in ok):
                raise ValueError("changed eligibility")
            if key not in ok:
                continue
            if item!=ok[key]:
                raise ValueError("changed parent")
            editing=edit_cost(parent,key,item,arm,runs[track])
            if lineage.setdefault((upstream,key),editing["first_answer"])!=editing["first_answer"]:
                raise ValueError("first turn differs between controls")
            result.update(edit=editing,total=merge(result["total"],editing["total"]),
                          ready=editing["choice"] is not None)
        attempts=[s["edit"] for s in starts.values() if "edit" in s]
        arms[label]=dict(starts=len(starts),with_draft=sum(s["placement"] is not None for s in starts.values()),
                         edits=len(attempts),ready=sum(s["ready"] for s in starts.values()),
                         no_alternative=sum(s["offered"]==0 for s in attempts),
                         elected_input=sum(s["choice"]=="input" for s in attempts),
                         attempt_state=dict(Counter(t for s in attempts for t in s["statuses"])),
                         end_to_end=total([s["total"] for s in starts.values()]),
                         editor=total([s["total"] for s in attempts]))
    both=[k for k in rows["literal"] if rows["literal"][k]["ready"] and rows["hybrid"][k]["ready"]]
    for name in ("literal","hybrid"):
        arms[name]["paired"]=total([rows[name][k]["total"] for k in both])
    return dict(schema="haslam.review.end-costs/1",sources=dict(placements=placement_sha,generation=expected,
                 editor_seals=seals),arms=arms,placements={a:total([x["total"] for x in g.values()])
                 for a,g in support.items()},cases=rows,
                 accounting=("Logical costs per policy with all failed placements and paid attempts. "
                   "Serial seconds sum model and individual process times. Peak RSS is the largest "
                   "instrumented stage, excluding service and simultaneous process memory. "
                   "Inputs include cached tokens, outputs include reasoning. The shared control "
                   "pays for measurement of the full pooled comparison, even for unshown candidates. "
                   "Unaided decisions never consume those numbers. Referee excluded."))


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    for name in ("root","prior","out"):
        p.add_argument(name,type=Path)
    for name in ("prior-sha","placement","native","hybrid","shared"):
        p.add_argument("--"+name,required=True)
    a=p.parse_args()
    sealed={k:getattr(a,k) for k in ("native","hybrid","shared")}
    save(a.out,delivery(a.root,a.prior,a.prior_sha,a.placement,sealed))
