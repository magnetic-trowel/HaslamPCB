# SPDX-License-Identifier: GPL-3.0-or-later
"""Time an isolated portfolio context check and audit its independent hypotheses.

The fast command never sees a field report. When some drawings have a
different protected context, rerun all remaining members as a secondary
comparison without changing the original portfolio or removing a hold.
"""
from argparse import ArgumentParser
from collections import Counter
import os
from pathlib import Path
from subprocess import run

from compare14 import SMALL,LARGE,SEEDS,write
from options14 import bundle,stamp,read,save
from blank_review14 import pin


def review(python,tool,source,log,mode,inputs):
    log.mkdir(exist_ok=True)
    result=log/"result.json"
    ticket=dict(tool=stamp(tool),inputs=inputs)
    pin(log/"ticket.json",ticket)
    if result.exists():
        if read(result)!=dict(**ticket,screen=stamp(log/"screen.json"),timing=stamp(log/"time")):
            raise ValueError("stale result")
        doc=read(log/"screen.json")
    else:
        flag=["--preflight"] if mode=="identity" else ["--tradeoffs","--refine"]
        pending=log/"pending.json"
        with pending.open("xb") as fp,(log/"log").open("xb") as err:
            proc=run(["/usr/bin/time","-f","%e %U %S %M","-o",log/"time",python,"-I",
                      tool,"--portfolio",source,"--charge",inputs["charge"],*flag],
                     env={**os.environ,"PATH":"/nonexistent"},stdout=fp,stderr=err)
        if proc.returncode not in (0,1):
            raise ValueError("isolated context run failed")
        doc=read(pending)
        if proc.returncode!=int(bool(doc["holds"])) or stamp(tool)!=ticket["tool"]:
            raise ValueError("inconsistent exit status")
        pending.rename(log/"screen.json")
        save(result,dict(**ticket,screen=stamp(log/"screen.json"),timing=stamp(log/"time")))
    if doc["status"]!=("held" if doc["holds"] else "context_only" if mode=="identity" else "screen_only"):
        raise ValueError("inconsistent status")
    wall,usr,sys,peak=map(float,(log/"time").read_text().splitlines()[-1].split())
    return doc,dict(elapsed_s=wall,cpu_s=usr+sys,rss_KiB=int(peak))


def restrict(menu,held):
    """Filter only per-board collections. Never invent or reassign a control."""
    if "independent" in menu or menu.get("baseline") in held or not set(held)<=menu["boards"].keys():
        raise ValueError("unfilterable review")
    copy=dict(menu)
    for k in ("boards","routes","proposals","refill_records"):
        if k in menu:
            copy[k]={n:v for n,v in menu[k].items() if n not in held}
            if not copy[k]:
                del copy[k]
    return copy


def expected(d):
    return {k for k,v in d["holds"].get("paired",{}).items()
            if any("from blank" in item or "protected geometry" in item or
                   item=="design, protected geometry, operating case, pins or mesh settings changed"
                   for item in v)}


def check(python,tool,case,out,kind):
    from haslam.review.summary import digest
    original=read(case/"screen.json")
    menu=case/"bound.json"
    charge=case/"charge.json"
    declared=read(menu)
    if not all(Path(f).is_absolute() for f in declared["boards"].values()):
        raise ValueError("secondary menu requires absolute board names")
    files={k:bundle(Path(f)) for k,f in declared["boards"].items()}
    proof=read(case/"proof.json")
    if files!={k:v["files"] for k,v in proof.items()}:
        raise ValueError("changed geometry or rules")
    if kind=="blank":
        from native_blank14 import bind
        if bind(case)!=(declared,read(case/"migration.json")):
            raise ValueError("changed no-zone evidence")
    if digest(dict(portfolio=declared,sources=read(charge)))!=original["case_sha256"]:
        raise ValueError("old menu changed")
    out.mkdir(parents=True,exist_ok=True)
    inputs=dict(charge=str(charge),case=original["case_sha256"],menu=stamp(menu),sources=stamp(charge))
    result,timing=review(python,tool,menu,out/"fast","identity",inputs)
    bad=set(result["holds"])
    left=set(result["same_context"])
    if (result["case_sha256"]!=original["case_sha256"] or
            result["board_sha256"]!=original["board_sha256"] or
            left!=set(files)-bad or result["native"]!="unchecked"):
        raise ValueError("context envelope changed")
    row=dict(case=case.name,kind=kind,old=original["solver_version"],new=result["solver_version"],
             inputs=len(files),matched=len(left),hold=" ".join(sorted(bad)),
             prior_status=original["status"],prior_context=" ".join(sorted(expected(original))),
             prior_wall_s=(case/"timing").read_text().splitlines()[-1].split()[0],
             lock_changes=" ".join(sorted({k for r in result["holds"].values() for k in r.get("locks",{})})),
             **timing)
    todo=None
    if bad and len(left)>=2:
        target=out/"matched.json"
        next_menu=restrict(declared,bad)
        pin(target,next_menu)
        todo=(target,dict(inputs,menu=stamp(target),case=digest(dict(portfolio=next_menu,sources=read(charge)))))
    # Do not pass any full or portable result to the client.
    return row,todo


def extra(python,tool,case,out,kind,grade,row,todo):
    from screen_audit14 import decisions
    from paired_screen14 import grade_case,comparisons
    board,s,*_=case.name.split("-")
    study=grade/("both-"+board if kind=="blank" else "edit-"+case.name)
    target,inputs=todo
    result,timing=review(python,tool,target,out/"matched","field",inputs)
    prior=read(case/"screen.json")
    expected_hash={k:prior["board_sha256"][k] for k in read(target)["boards"]}
    if result["case_sha256"]!=inputs["case"] or result["board_sha256"]!=expected_hash:
        raise ValueError("different problem")
    row.update(matched_status=result["status"],matched_wall_s=timing["elapsed_s"],
               matched_rss_KiB=timing["rss_KiB"],matched_cpu_s=timing["cpu_s"])
    if not (study/"judgments.json").is_file():
        return []
    report=grade_case(study,int(s))
    meta=decisions(report,result)
    row.update({"matched_"+k:v for k,v in meta.items()})
    header=dict(case=case.name,board=board,seed=s,version=result["solver_version"],screen=result["status"])
    return [d for t,d in comparisons(report,result,read(case/"charge.json"),header,meta)
            if t=="directions"]


def main(grade,work,out,python,tool,blank,edit,partial):
    out.mkdir(exist_ok=True)
    pin(out/"plan.json",dict(script=stamp(Path(__file__)),tool=stamp(tool),blank=blank,edit=edit))
    slots={"blank":sorted(f"{b}-{s}" for b in SMALL|LARGE for s in SEEDS),
           "edit":sorted(r["study"] for r in read(work/"controls.json"))}
    rows=[]
    directions=[]
    queue=[]
    for kind,folder in (("blank",blank),("edit",edit)):
        for name in slots[kind]:
            case=work/folder/name
            if (case/"solo.json").exists() or (case/"no-pair.json").exists():
                rows.append(dict(case=name,kind=kind,prior_status="unopposed"))
                continue
            if partial and not (case/("result.json" if kind=="blank" else "screen.json")).exists():
                continue
            dst=out/(kind+"-"+name)
            row,todo=check(python,tool,case,dst,kind)
            rows.append(row)
            if todo:
                queue.append((case,dst,kind,grade,row,todo))
            print(kind,name,row["elapsed_s"],row["hold"] or "match",flush=True)
    for args in queue:
        directions.extend(extra(python,tool,*args))
        print("second comparison",args[0].name,args[4]["matched_status"],flush=True)
    suffix="-partial-"+str(len(rows)) if partial else ""
    write(out/("checks"+suffix+".csv"),rows)
    if directions:
        write(out/("directions"+suffix+".csv"),directions)
    print(Counter(r.get("observed") for r in directions))


if __name__=="__main__":
    p=ArgumentParser()
    for name in ("grade","work","out","python","tool"):
        p.add_argument(name,type=lambda x:Path(x).absolute())
    p.add_argument("blank")
    p.add_argument("edit")
    p.add_argument("--partial",action="store_true")
    main(**vars(p.parse_args()))
