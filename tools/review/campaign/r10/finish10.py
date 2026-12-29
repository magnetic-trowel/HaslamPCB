# SPDX-License-Identifier: GPL-3.0-or-later
"""Chain each frozen placement choice to its own blind editing session.

No native editing call precedes the hybrid's four slots. On the literal
draft, the exact same first ungraded idea can also seed the shared control.
"""
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path

from advice8 import emit
from bench10 import REVIEW, materialize, offline
from compact10 import eligible
from experiment9 import PCB, checked, files, parse, read, request, save, sha, translate
from routed10 import prepare, message

ROLES = ("literal","hybrid")


def jobs(origin,vote,seal):
    if sha(vote/"seal.json")!=seal:
        raise ValueError("placement selection not sealed")
    receipt=read(vote/"seal.json")
    if set(receipt)!={"picks.json","private.json","audit.json","digests.json"} or any(
            sha(vote/k)!=v for k,v in receipt.items()):
        raise ValueError("changed placement ballot")
    picks=read(vote/"picks.json")
    inputs=read(origin/"inputs.json")
    choices={}
    for row in read(vote/"audit.json"):
        arm=row["arm"]
        if arm not in ROLES or not row["chosen"]:
            continue
        key=f'{row["board"]}-{row["seed"]}'
        spec=inputs[key]
        record=read(Path(row["file"]).parent/"result.json")
        if ((key,arm) in choices or row["stage"]!="layout" or
                spec["data"]!=row["data"] or spec["seed"]!=row["seed"] or
                picks[key+"-"+arm]["choice"]!=row["id"] or
                record.get("errors")!={} or record.get("opens")!=0 or
                record.get("seed")!=spec["seed"] or record["start_sha256"]!=spec["pcb"] or
                files(Path(row["file"]))!=row["files"] or
                not (record["sha256"]==row["pcb_sha256"]==row["files"][".kicad_pcb"])):
            raise ValueError("lost placement or eligibility binding")
        choices[key,arm]=row
    for key,spec in inputs.items():
        for arm in ROLES:
            selected=picks[key+"-"+arm]["choice"]
            if (selected is None)!=((key,arm) not in choices):
                raise ValueError("missing placement")
            yield arm,key,spec,choices.get((key,arm))


def prepare_all(origin,vote,seal,out,workers):
    tasks=list(jobs(origin,vote,seal))
    out.mkdir(parents=True)
    def start(task):
        arm,key,spec,choice=task
        data=dict(board=spec["board"],seed=spec["seed"],placement_seal=seal,parent=None)
        if choice:
            data.update(parent=choice["id"])
            data.update(prepare(out/arm,key,spec,Path(choice["file"])))
        return arm,key,data
    with ThreadPoolExecutor(workers) as pool:
        starts=list(pool.map(start,tasks))
    for arm in ROLES:
        all_rows={k:r for a,k,r in starts if a==arm}
        directory=out/arm
        directory.mkdir(exist_ok=True)
        save(directory/"all.json",all_rows)
        clean={k:r for k,r in all_rows.items() if r.get("native",{}).get("clear")}
        save(directory/"inputs.json",clean)
        print(arm,len(clean),"native inputs of",len(all_rows))


def first(work,spool):
    # One call only for the same case, exact project and exact message.
    prompts,roster={},{}
    for arm in ROLES:
        source=work/arm
        for key,meta in read(source/"inputs.json").items():
            body=message(source,key,1)
            if sha256(body.encode()).hexdigest()!=meta["prompt_sha256"]:
                raise ValueError("draft changed before first idea")
            stamp=sha256(repr((key,sorted(meta["files"].items()),body)).encode()).hexdigest()
            job="edit-"+stamp[:20]
            if job in prompts and prompts[job]!=body:
                raise ValueError("job collision")
            prompts[job]=body
            roster.setdefault(job,[]).append([arm,key])
    emit(spool,prompts)
    save(spool/"allocation.json",roster)
    print(len(prompts),"first proposals",sum(map(len,roster.values())),"charged")


def collect(work,spool,allocation):
    if sha(spool/"allocation.json")!=allocation:
        raise ValueError("changed first proposal allocation")
    roster=read(spool/"allocation.json")
    digests=read(spool/"digests.json")
    if roster.keys()!=digests.keys():
        raise ValueError("incomplete first slate")
    for arm in ROLES:
        source=work/arm
        queue=source/"first"/"queue"
        queue.mkdir(parents=True)
        receipts={}
        for job,labels in roster.items():
            for name,key in labels:
                if name!=arm:
                    continue
                src=spool/"queue"
                question=src/(job+".1.in")
                answer=src/(job+".1.json")
                body=message(source,key,1)
                _,meta=checked(source,key)
                tag=sha256(repr((key,sorted(meta["files"].items()),body)).encode()).hexdigest()
                if (key in receipts or job!="edit-"+tag[:20] or question.read_bytes()!=body.encode()
                        or sha(question)!=digests[job] or digests[job]!=meta["prompt_sha256"]):
                    raise ValueError("draft, role or prompt mismatch")
                for original,ext in ((question,".in"),(answer,".json")):
                    with (queue/(key+".1"+ext)).open("xb") as f:
                        f.write(original.read_bytes())
                receipts[key]=dict(prompt=sha(question),answer=sha(answer),shared=len(labels)>1,job=job)
        if receipts.keys()!=read(source/"inputs.json").keys():
            raise ValueError("unaccounted first slot")
        save(queue.parent/"manifest.json",sorted(receipts))
        save(queue.parent/"digests.json",{k:r["prompt"] for k,r in receipts.items()})
        save(queue.parent/"receipts.json",receipts)


def idea(work,key):
    base,meta=checked(work,key)
    first=work/"first"
    receipt=read(first/"receipts.json")[key]
    raw=first/"queue"/(key+".1.json")
    if (receipt["answer"]!=sha(raw) or
            sha(first/"queue"/(key+".1.in"))!=receipt["prompt"] or
            receipt["prompt"]!=meta["prompt_sha256"]):
        raise ValueError("changed first proposal")
    answer=read(raw)
    try:
        shown=request(parse(answer),read(base/"loads.json"),read(Path(meta["data"])/"roles.json"))
        original=translate(shown,meta["trackids"])
    except (ValueError, TypeError, OverflowError):
        return {},dict(receipt=receipt,status="invalid")
    supported={k:original[k] for k in ("width","tracks","geometry") if k in original}
    return supported,dict(receipt=receipt,status="authored" if supported else "empty",
                          omitted=sorted(original.keys()-supported.keys()))


def proposals(work,key,python,driver):
    base,meta=checked(work,key)
    directory=work/"machine"/key
    directory.mkdir(parents=True)
    requested,info=idea(work,key)
    # The editor grants centerline-width trials only on declared, loaded
    # compact outputs without edge models or holds. No added path authority.
    checks=read(base/"r9.json")
    permitted=set(eligible(checks,"width")) & read(base/"loads.json").keys()
    if permitted:
        checks["compact_widths"]=sorted(permitted)
    save(directory/"permit.json",checks)
    flags=(base/PCB,"--loads",base/"loads.json","--checks",directory/"permit.json")
    extra=[]
    if requested:
        save(directory/"idea.json",requested)
        extra=["--edit","idea.json"]
    review=offline(directory,python,"review",*REVIEW,*flags,*extra,"--pitch",.5,"--refine","--assist")
    if files(base/PCB)!=meta["files"] or review["board_sha256"]!=meta["files"][".kicad_pcb"]:
        raise ValueError("parent changed")
    step=offline(directory,python,"step",*REVIEW,"--report","review.out","--next")
    menu=offline(directory,python,"menu",*REVIEW,"--report","review.out","--variant","all")
    slots=menu["planned_tests"][:4] if isinstance(step.get("trial"),dict) else []
    result=dict(parent=meta["files"],pitch=.5,machine_count=4,driver=sha(driver),
                version=review["solver_version"],proposal=info,requested=slots,staged={})
    if slots:
        materialize(directory,python,driver,review,flags,("--diversify","--count",4),result)
        if [s["id"] for s in slots]!=[s["id"] for s in result["staged"].values()]:
            raise ValueError("different installed trial order")
    result["hashes"]={f.name:sha(f) for f in directory.iterdir()
                      if f.suffix==".out" or f.name in ("idea.json","permit.json")}
    save(directory/"manifest.json",result)
    print(key,len(slots),"skill slots",flush=True)


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("--workers",type=int,default=2)
    mode=p.add_subparsers(dest="action",required=True)
    prep=mode.add_parser("prepare")
    prep.add_argument("origin",type=Path)
    prep.add_argument("vote",type=Path)
    prep.add_argument("seal")
    mode.add_parser("first").add_argument("spool",type=Path)
    fetch=mode.add_parser("collect")
    fetch.add_argument("spool",type=Path)
    fetch.add_argument("allocation")
    host=mode.add_parser("skill")
    host.add_argument("python",type=Path)
    host.add_argument("driver",type=Path)
    mode.add_parser("literal")
    a=p.parse_args()
    root=a.root.resolve()
    if a.action=="prepare":
        prepare_all(a.origin,a.vote,a.seal,root,a.workers)
    elif a.action=="first":
        first(root,a.spool)
    elif a.action=="collect":
        collect(root,a.spool,a.allocation)
    else:
        from experiment9 import ordinary
        def apply(k):
            if a.action=="literal":
                idea(root,k)
                ordinary(root,k)
            else:
                proposals(root,k,a.python.absolute(),a.driver.resolve())
        with ThreadPoolExecutor(a.workers) as pool:
            list(pool.map(apply,read(root/"inputs.json")))
