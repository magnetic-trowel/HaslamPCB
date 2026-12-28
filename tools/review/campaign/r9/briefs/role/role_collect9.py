# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Check frozen role-discovery receipts and report measurements without model text."""
import argparse
from collections import Counter
from pathlib import Path
from statistics import median
import json
import math
import re

from role_queue9 import read,save
from role_score9 import grade,digest,dump

COUNTS=("received_object","declared_hypothesis","explicitly_unknown","network_valid","ordered_closure",
        "exact_primary","plausible_ordered","equivalent_after_rotation","global_reversal",
        "requires_other_capacitor","role_and_drive_consistent","named_capacitor_matches",
        "parallel_membership","contact_groups","all_technical_fields","complete_response",
        "has_unknowns","has_justification")
TOKENS=("input_tokens","cached_input_tokens","output_tokens","reasoning_output_tokens")


def reject_duplicate(pairs):
    obj={}
    for k,v in pairs:
        if k in obj:
            raise ValueError("duplicated key")
        obj[k]=v
    return obj


def parse(text):
    if not isinstance(text,str):
        raise ValueError("missing response")
    text=text.strip()
    m=re.fullmatch(r"\x60{3}(?:json)?\s*(.*?)\s*\x60{3}",text,re.I|re.S)
    raw=m[1] if m else text
    obj=json.loads(raw,object_pairs_hook=reject_duplicate)
    if not isinstance(obj,dict):
        raise ValueError("expected single object")
    dump(obj)  # reject non-finite scalars
    return obj


def verify(frozen,sha):
    if digest((frozen/"freeze.json").read_bytes())!=sha:
        raise ValueError("freeze receipt changed")
    receipt=read(frozen/"freeze.json")
    if receipt["private_key_sha256"]!=digest((frozen/"grading.json").read_bytes()):
        raise ValueError("answer inventory changed")
    for key,h in receipt["inputs"].items():
        if digest((frozen/key).read_bytes())!=h:
            raise ValueError("queue manifest changed")
    for key,h in receipt["methods"].items():
        if digest((Path(__file__).parent/key).read_bytes().replace(b"\r\n",b"\n"))!=h:
            raise ValueError("method changed after freeze")
    keys=read(frozen/"grading.json")
    jobs=read(frozen/"jobs"/"manifest.json")
    ids=[y for x in keys.values() for y in x["jobs"].values()]
    if len(keys)!=receipt["samples"] or len(ids)!=receipt["models"] or sorted(ids)!=sorted(jobs):
        raise ValueError("missing paired job")
    return keys,read(frozen/"jobs"/"digests.json")


def accounting(response):
    raw=response.get("usage") or {}
    count={k:raw.get(k) for k in TOKENS}
    sec=response.get("duration")
    if sec is not None and (type(sec) not in (int,float) or not math.isfinite(sec) or sec<0):
        raise ValueError("invalid timing")
    if any(type(t)!=int or t<0 for t in count.values() if t is not None):
        raise ValueError("invalid token count")
    return dict(count,elapsed_s=sec)


def collect(frozen,sha,queue):
    cases,inputs=verify(frozen,sha)
    if {p.name[:-7] for p in queue.glob("*.1.json")}!=set(inputs):
        raise ValueError("incomplete response set or unexpected job")
    results,blind=[],{}
    for case,test in cases.items():
        for arm,key in test["jobs"].items():
            if digest((queue/(key+".1.in")).read_bytes())!=inputs[key]:
                raise ValueError("dispatched text changed")
            response=(queue/(key+".1.json")).read_bytes()
            receipt=json.loads(response.decode("utf-8-sig"))
            ans={}
            if receipt.get("error"):
                status="service_failure"
            else:
                try:
                    ans=parse(receipt.get("text"))
                    status="valid_json"
                except (ValueError,TypeError):
                    status="invalid_json"
            flags=grade(ans,test["expected"],test["common"]["parts"])
            hidden=digest(("blind\0"+key).encode())[:16]
            blind[hidden]=dict(parts=test["common"]["parts"],answer=ans)
            results.append(dict(board=case,cohort=test["cohort"],arm=arm,status=status,job=hidden,
                                response_sha256=digest(response),metrics=flags,cost=accounting(receipt)))
    return results,blind


def summarize(rows):
    grouped={}
    for cohort in ("matched","pilot","overall"):
        group=[x for x in rows if x["cohort"]==cohort or cohort=="overall"]
        numbers={}
        for arm in ("unaided","assisted"):
            here=[x for x in group if x["arm"]==arm]
            metrics=[x["metrics"] for x in here]
            counts={k:sum(int(x[k]) for x in metrics) for k in COUNTS}
            for key in ("parallel","ambiguity"):
                field="parallel_membership" if key=="parallel" else "contact_groups"
                subset=[x for x in metrics if x[key+"_case"]]
                counts[key+"_subset"]=dict(n=len(subset),correct=sum(x[field] for x in subset))
            counts["roles"]={k:sum(z["role_fields"][k] for z in metrics) for k in metrics[0]["role_fields"]}
            costs={}
            for key in (*TOKENS,"elapsed_s"):
                seen=[x["cost"][key] for x in here if x["cost"][key] is not None]
                costs[key]=dict(n=len(seen),total=sum(seen) if seen else None,median=median(seen) if seen else None)
            numbers[arm]=dict(n=len(here),status=dict(Counter(x["status"] for x in here)),counts=counts,cost=costs)
        by_key={(r["board"],r["arm"]):r["metrics"] for r in group}
        paired={}
        for field in ("plausible_ordered","exact_primary","all_technical_fields","complete_response"):
            pairs=Counter()
            for case in sorted({x["board"] for x in group}):
                a,b=(by_key[case,k][field] for k in ("unaided","assisted"))
                pairs["both" if a and b else "unaided_only" if a else "assisted_only" if b else "neither"]+=1
            paired[field]=dict(pairs)
        grouped[cohort]=dict(arms=numbers,paired=paired)
    return grouped


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    for key in ("frozen","queue","output"):
        cli.add_argument(key,type=Path)
    cli.add_argument("--receipt",required=True)
    a=cli.parse_args()
    rows,blind=collect(a.frozen,a.receipt,a.queue)
    a.output.mkdir(parents=True)
    save(a.output/"blind.private.json",blind)
    save(a.output/"summary.json",dict(freeze=a.receipt,summary=summarize(rows),observations=rows))


if __name__=="__main__":
    main()
