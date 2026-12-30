# SPDX-License-Identifier: GPL-3.0-or-later
"""Validate local receipts and join sealed batches. No review or model invocations."""
from argparse import ArgumentParser
from pathlib import Path
from math import isfinite

from experiment9 import read, save, sha
from measure12 import ARMS
from pair12 import results
from routed12 import checked, receipt

ARMS_MODEL=("origin","plain","critic")
ACQUISITION=dict(control=None,guided="input",deterministic="input",hybrid="mixed")


def amount(value):
    if type(value) not in (int,float) or not isfinite(value) or value<0:
        raise ValueError("missing or malformed cost")
    return value


def costs(entry,solver):
    """Charge shared opportunities to each counterfactual method separately."""
    labels=("input_tokens","output_tokens","cached_input_tokens","reasoning_output_tokens")
    model=dict.fromkeys(labels,0)
    remote=0.
    create=[]
    verify=[]
    for trial,record in entry["attempts"].items():
        if trial in ARMS_MODEL:
            session=record["session"]
            remote+=amount(session["wall_s"])
            for field in labels:
                value=session["usage"].get(field)
                if field in ("input_tokens","output_tokens") or value is not None:
                    if model[field] is not None:
                        model[field]+=amount(value)
                else:
                    model[field]=None
        if trial!="input":
            create.extend(record["timing"].values())
        if "grade_sha256" in record:
            verify.extend(record["validation_timing"].values())
            verify.append(record)
    if solver is not None:
        create.append(solver)
    def totals(q):
        return {k:sum(amount(t[k]) for t in q) for k in ("cpu_s","wall_s")}
    return dict(board=entry["board"],seed=entry["seed"],arm=entry["arm"],
                model=dict(model,wall_s=remote),proposals=totals(create),validation=totals(verify))


def load(root):
    lock=read(root/"batch.json")
    freeze=root/"freeze"
    if {k:sha(freeze/(k+".json")) for k in ("ledger","rows")}!=read(freeze/"digests.json"):
        raise ValueError("changed frozen batch")
    rows,ledger,account=[],[],[]
    for key in read(root/"inputs.json"):
        _,parent=checked(root,key)
        timing={}
        for phase in ("input","mixed"):
            d=root/phase/key
            stamp=read(d/"stamp.json")
            if stamp["report"]!=sha(d/"assist.out"):
                raise ValueError("changed review")
            timing[phase]=read(d/"assist-timing.json")
        for task in ARMS_MODEL:
            _,session=receipt(root,task,key)
            folder=root/task
            job=session["job"]
            expected=sha(folder/"queue"/(job+".1.in"))
            if expected!=sha(folder/"queue"/(job+".1.prompt")):
                raise ValueError("submitted bytes differ")
            d=root/"requested"/key/task
            if any(sha(d/(k+".json"))!=v for k,v in read(d/"hashes.json").items()):
                raise ValueError("numeric bridge request changed")
            if read(d/"origin.json")["raw_sha256"]!=sha(folder/"queue"/(job+".1.json")):
                raise ValueError("changed response")
            if sha(root/"trials"/key/task/"request.json")!=sha(d/"edit.json"):
                raise ValueError("different saved numeric request")
        for arm,tags in ARMS.items():
            group,record=results(root,key,arm,tags)
            if sum(r["chosen"] for r in group)!=1 or not any(r["id"]=="input" for r in group):
                raise ValueError("ambiguous selection or missing retained parent")
            for k in ("origin","plain","critic"):
                if k in tags:
                    _,session=receipt(root,k,key)
                    actual=record["attempts"][k]["session"]
                    if not all(actual[q]==v for q,v in session.items()):
                        raise ValueError("different usage")
            rows.extend(group)
            ledger.append(record)
            account.append(costs(record,timing.get(ACQUISITION[arm])))
    if rows!=read(freeze/"rows.json") or ledger!=read(freeze/"ledger.json"):
        raise ValueError("evidence changed after freeze")
    return rows,ledger,account,dict(inputs=lock["inputs_sha256"],anchor=sha(root/"batch.json"),
                                  freeze=sha(freeze/"digests.json"))


def join(dest,pairs):
    boards=set()
    jobs=set()
    records=dict(rows=[],ledger=[],costs=[],batches=[])
    for root,anchor in pairs:
        if sha(root/"batch.json")!=anchor:
            raise ValueError("different registered batch")
        rows,ledger,account,batch=load(root)
        if not rows:
            raise ValueError("empty batch")
        names={r["board"] for r in rows}
        ids={j for task in ARMS_MODEL for j in read(root/task/"manifest.json")}
        if boards & names or jobs & ids:
            raise ValueError("repeated board or request across batches")
        boards.update(names)
        jobs.update(ids)
        records["rows"].extend(rows)
        records["ledger"].extend(ledger)
        records["costs"].extend(account)
        records["batches"].append(batch)
    if not boards:
        raise ValueError("no batches")
    dest.mkdir(parents=True)
    for k,v in records.items():
        save(dest/(k+".json"),v)
    save(dest/"digests.json",{k:sha(dest/(k+".json")) for k in records})
    return sha(dest/"digests.json")


if __name__=="__main__":
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("destination",type=Path)
    parser.add_argument("--batch",action="append",nargs=2,required=True,metavar=("PATH","SHA256"))
    args=parser.parse_args()
    print(join(args.destination.resolve(),[(Path(p).resolve(),dig) for p,dig in args.batch]))
