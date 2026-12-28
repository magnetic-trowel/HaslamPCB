# SPDX-License-Identifier: GPL-3.0-or-later
"""Select revisions using only the editor's receipts and the light reviewer.

Freeze selection before importing independent scores. Price each attempted
branch, including native failures. Never replace a failed selection using
a holdout measurement. Distinguish missing proposals from actual edits.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from editor8 import evaluate
from fixtures8 import read,save,sha
from haslam.review.trade import alternative, rank

# These are policy ablations. Several may legitimately issue the same edit.
PROGRAM=("default","balanced","v2distribution","v2joint","v2guarded")
HYBRID=("ordinary","fit")
# Link to proposals made by the isolated wheel. An unavailable option
# leaves the parent untouched. A projected request still costs a model call.
RELEASED=("release-auto","release-balanced","release-distribution",
          "release-joint","release-guarded","release-reinforced")
FITTED=("ordinary","release-projected")
RULES={
    "auto1":PROGRAM[:1],
    "auto2":PROGRAM[:2],
    "auto3":PROGRAM[:3],
    "auto5":PROGRAM,
    "prior3":("v2joint","v2distribution","v2sided"),
    "fit1":("fit",),
    "fit2":HYBRID,
    "retry2":("ordinary","retry"),
    "revise2":("ordinary","revise"),
    "compact2":("fit","default"),
    "duet3":HYBRID+("v2distribution",),
    "joint3":HYBRID+("default",),
    "hybrid4":HYBRID+("v2distribution","default"),
    "careful5":HYBRID+PROGRAM[:3],
    "extra7":HYBRID+PROGRAM,
    "portfolio":HYBRID+PROGRAM+("v2inside","v2spine","v2reverse","v2follow","v2sided",
                               "v2redistribute","v2focused","retry","revise","fit-flux","fit-tested"),
    "program1":RELEASED[:1],
    "driver1":("card1",),
    "driver2":("card1","card2"),
    "driver2alt":("card1","card2"),
    "program3":RELEASED[:3],
    "program6":RELEASED,
    "projected":("release-projected",),
    "real2":("release-projected","release-auto"),
    "real3":FITTED+("release-distribution",),
    "real4":FITTED+("release-distribution","release-auto"),
    "real5":FITTED+RELEASED[:3],
    "released":FITTED+RELEASED,
}

MODELS=("ordinary","retry","revise","flux","tested")
QUEUES={"combined":("paired","balanced","reinforced","default"),
        "fitted":("fit","fit-flux","fit-tested"),
        "shipped":(*RELEASED,"release-projected")}


def public_actions(key,external):
    """Replay the optional driver's two distinct choices from a no-model run.

    A blocked first step stays blocked even if some internal variants exist.
    Bind both choices by exact ID to receipts. Never use a score to resolve them.
    """
    root=Path("installed" if external else "autonomous")/key
    request=read(root/"request.json")
    card=read(root/"next.json")
    if request["board_sha256"]!=sha(Path("starts")/key/"board.kicad_pcb") or (
            card["board_sha256"]!=request["board_sha256"]):
        raise ValueError("wrong driver parent")
    choices={"card1":"start","card2":"start"}
    if not card.get("trial"):
        return choices
    ids=[x["id"] for x in request["assist"]["variants"]]
    if card["trial"]["id"]!=ids[0] or len(set(ids))!=len(ids):
        raise ValueError("changed proposal order")
    other=card["trial"].get("without_compact_additions")
    if other:
        ids.remove(other["id"])
        ids.insert(1,other["id"])
    receipts=read(Path("starts")/key/"shipped"/"dispatch.json")
    for name,ident in zip(choices,ids):
        choices[name],={v["branch"] for v in receipts.values() if v.get("id")==ident}
    return choices


def paths(key,kinds):
    info=read(Path("starts.json"))[key]
    aliases={}
    sources={}
    if {"card1","card2"}.intersection(kinds):
        choices=public_actions(key,info["group"]=="external")
        aliases.update({k:v for k,v in choices.items() if k in kinds})
    for group in ("combined","fitted","corrected","shipped"):
        subset=[k for k in kinds if k in QUEUES.get(group,()) or group=="corrected" and k.startswith("v2")]
        if not subset:
            continue
        path=Path("starts")/key/group/"dispatch.json"
        rows=read(path)
        for k in subset:
            label=k.removeprefix("release-") if group=="shipped" else k[2:] if group=="corrected" else k
            data=rows[label]
            aliases[k]=data["branch"]
            if group=="fitted":
                sources[k]=data["source"]
            if k=="release-projected":
                sources[k]="ordinary"
    for k in kinds:
        aliases.setdefault(k,k)
        if k in MODELS:
            sources[k]=k
    if sources and info["group"]=="external":
        raise ValueError("model policies cannot include external boards")
    return aliases,sources


def record(key,name,output):
    item=read(output/key/(name+".json"))
    if item["key"]!=key or item["arm"]!=name:
        raise ValueError("changed decision evidence")
    row=item.get("record")
    if row:
        p=Path("starts" if name=="start" else "live")/key
        if name!="start":
            p=p/name
        if row["board_sha256"]!=sha(p/"board.kicad_pcb"):
            raise ValueError("different revision used in editor")
    elif not item.get("editor_issue"):
        raise ValueError("unexplained exclusion")
    return item


def select(key,kinds,aliases,sources,saved,*,use_alternative=False):
    trials=list(dict.fromkeys(aliases[k] for k in kinds if aliases[k]!="start"))
    measurements={k:saved[k] for k in ("start",*trials)}
    records={n:r["record"] for n,r in measurements.items() if "record" in r}
    scored=rank(records,"start")
    option=alternative(scored)
    candidate=option["choice"] if use_alternative and option else scored.get("recommended") or "start"
    costs=dict.fromkeys(("model_s","input_tokens","output_tokens","cached_input_tokens"),0)
    used=list(dict.fromkeys(sources[n] for n in kinds if n in sources))
    for source in used:
        expense=read(Path("live")/key/source/"outcome.json")["cost"]
        for field in costs:
            costs[field]+=expense.get(field,0)
    costs["editor_s"]=sum(read(Path("live")/key/t/"outcome.json")["editor_s"] for t in trials)
    costs["review_s"]=sum(r.get("elapsed_s",0.) for r in measurements.values())
    return dict(branch=candidate,attempts=trials,requests=list(kinds),alternative=option,
                unavailable=[k for k in kinds if aliases[k]=="start"],
                retained=scored["frontier"],unresolved=scored["unresolved"],
                missing=scored["missing"],failed=sorted(measurements.keys()-records.keys()),
                sign_changes=scored.get("sign_changes"),cost=costs,models=used)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--measures",type=Path,default=Path("reviewed"))
    p.add_argument("--output",type=Path,default=Path("policies.json"))
    p.add_argument("--rules",nargs="+",choices=list(RULES))
    p.add_argument("--workers",type=int,default=1)
    p.add_argument("--keys",nargs="+")
    p.add_argument("--only-ready",action="store_true",help="interim inspection only")
    a=p.parse_args()
    results={}
    pending=[]
    with ProcessPoolExecutor(a.workers) as pool:
        for key,info in read(Path("starts.json")).items():
            if not info.get("source") or a.keys and key not in a.keys:
                continue
            include=a.rules or ([n for n in RULES if n in ("auto1","auto2") or n.startswith(("program","driver"))]
                                if info["group"]=="external" else RULES)
            kinds=list(dict.fromkeys(k for n in include for k in RULES[n]))
            try:
                aliases,sources=paths(key,kinds)
                attempts=list(dict.fromkeys(("start",*aliases.values())))
                for name in attempts:
                    if name!="start" and not (Path("live")/key/name/"outcome.json").exists():
                        raise FileNotFoundError(f"{key}/{name}")
            except FileNotFoundError:
                if a.only_ready:
                    pending.append(key)
                    continue
                raise
            list(pool.map(evaluate_in,[(key,name,a.measures) for name in attempts]))
            saved={k:record(key,k,a.measures) for k in attempts}
            results[key]={n:select(key,RULES[n],aliases,sources,saved,use_alternative=n=="driver2alt")
                          for n in include}
            print(key,len(attempts),{k:r["branch"] for k,r in results[key].items()},flush=True)
    if pending:
        print("Incomplete",pending,flush=True)
    save(a.output,results)


def evaluate_in(job):
    key,name,out=job
    return evaluate((key,name,True),output=out)


if __name__=="__main__":
    main()
