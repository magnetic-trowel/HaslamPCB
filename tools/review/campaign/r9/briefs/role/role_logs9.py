# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify the independent single-turn runner receipts, returning counts only."""
import argparse
from collections import Counter
from pathlib import Path
import json
from role_collect9 import verify,reject_duplicate,parse
from role_queue9 import TASK,END,PRIVATE,FIELDS
from role_score9 import digest,dump


def audit(frozen,receipt,queue):
    cases,hashes=verify(frozen,receipt)
    if len(hashes)!=len(cases)*2:
        raise ValueError("expected one matched pair per schematic")
    for suffix in (".1.in",".1.log",".1.json"):
        if {p.name.removesuffix(suffix) for p in queue.glob("*"+suffix)}!=set(hashes):
            raise ValueError("missing or unexpected request, event log or response")
    threads=set()
    kinds=Counter()
    outcomes=Counter()
    for key,h in hashes.items():
        root=queue/(key+".1")
        if digest(root.with_suffix(".1.in").read_bytes())!=h:
            raise ValueError("mismatched request")
        receipt=json.loads(root.with_suffix(".1.json").read_text(encoding="utf-8-sig"),
                           object_pairs_hook=reject_duplicate)
        events=[json.loads(line,object_pairs_hook=reject_duplicate)
                for line in root.with_suffix(".1.log").read_text(encoding="utf-8-sig").splitlines() if line.strip()]
        expected=(queue/key/"thread").read_text(encoding="utf-8-sig").strip()
        started=[e["thread_id"] for e in events if e["type"]=="thread.started"]
        if started!=[expected] or not expected or expected in threads:
            raise ValueError("response came from a reused or unknown thread")
        threads.add(expected)
        if [e["type"] for e in events].count("turn.started")!=1:
            raise ValueError("not one independent turn")
        expected_types=["thread.started","turn.started","item.completed","turn.completed"]
        if [e["type"] for e in events]!=expected_types or events[2]["item"]["type"]!="agent_message":
            raise ValueError("unexpected tool, service event or extra turn in blinded trial")
        last=[e["item"]["text"] for e in events if e["type"]=="item.completed"
              and e["item"]["type"]=="agent_message"]
        usage=[e["usage"] for e in events if e["type"]=="turn.completed"]
        if receipt.get("error"):
            outcomes["failed"]+=1
        elif not last or last[-1]!=receipt.get("text") or usage!=[receipt.get("usage")]:
            raise ValueError("final message or usage differs")
        else:
            outcomes["matched"]+=1
        kinds.update(e.get("item",{}).get("type",e["type"]) for e in events)
    return dict(unique_threads=len(threads),events=dict(kinds),responses=dict(outcomes))


def paired_inputs(frozen,receipt,queue):
    """Check both arms against the pinned parts and actual skill excerpt."""
    cases,_=verify(frozen,receipt)
    seal=json.loads((frozen/"freeze.json").read_bytes())
    agreement=0
    for case in cases.values():
        prompt={}
        for arm,key in case["jobs"].items():
            text=(queue/(key+".1.in")).read_text(encoding="utf-8")
            if PRIVATE.search(text) or not text.endswith(END):
                raise ValueError("private or unexpected payload")
            prompt[arm]=text.removesuffix(END)
        prefix=TASK+dump(case["common"])
        extras=prefix+"\n\nReview instructions\n"
        if prompt["unaided"]!=prefix or not prompt["assisted"].startswith(extras):
            raise ValueError("different data in each arm")
        note,extra=prompt["assisted"].removeprefix(extras).split("\nUnverified local hypothesis for review\n")
        if digest(note.encode())!=seal["skill_excerpt_sha256"]:
            raise ValueError("skill excerpt changed")
        hint=json.loads(extra,object_pairs_hook=reject_duplicate)
        if set(hint)-{"candidates","needed","interpretation"}:
            raise ValueError("unsupported hint fields")
        candidates=hint.get("candidates",[])
        if any(set(v)-set(FIELDS) for v in candidates):
            raise ValueError("unexpected candidate evidence")
        response=json.loads((queue/(case["jobs"]["assisted"]+".1.json")).read_text(encoding="utf-8-sig"))
        if len(candidates)==1 and candidates[0].get("drive_to_confirm"):
            x=parse(response.get("text"))
            agreement+=int(candidates[0]["drive_to_confirm"]==x.get("drive"))
    return dict(schematic_pairs=len(cases),assisted_drive_equals_unique_hint=agreement)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("frozen",type=Path)
    cli.add_argument("queue",type=Path)
    cli.add_argument("--receipt",required=True)
    a=cli.parse_args()
    data=audit(a.frozen,a.receipt,a.queue)
    data.update(paired_inputs(a.frozen,a.receipt,a.queue))
    print(json.dumps(data,sort_keys=True))
