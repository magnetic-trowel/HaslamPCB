# SPDX-License-Identifier: GPL-3.0-or-later
"""Freeze offline menus with or without an independently authored topology."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from bench10 import REVIEW, offline
from experiment9 import checked, files, PCB, read, save, sha
from retry9 import case_dir, evidence


def propose(source, key, directory, python, *, pitch=.5, idea=None):
    base,meta = checked(source,key)
    work = directory/"machine"/key
    work.mkdir(parents=True)
    flags = (base/PCB,"--loads",base/"loads.json","--checks",base/"r9.json")
    plan = dict(parent=meta["files"],pitch=pitch,variant_input=idea)
    if idea is not None:
        _,record,_ = evidence(source,key,idea,meta)
        raw = case_dir(source,key,idea)
        proposed = read(raw/"request.json") if (raw/"request.json").is_file() else {}
        supplied = {k:proposed[k] for k in ("width","tracks","geometry") if k in proposed}
        plan.update(parent_attempt_status=record["status"],proposed=bool(supplied))
        if supplied:
            save(work/"idea.json",supplied)
            plan["idea_sha256"] = sha(work/"idea.json")
            flags += ("--edit","idea.json")
    report = offline(work,python,"review",*REVIEW,*flags,"--pitch",pitch,"--refine","--assist")
    if files(base/PCB)!=plan["parent"] or report["board_sha256"]!=plan["parent"][".kicad_pcb"]:
        raise ValueError("wrong draft")
    card = offline(work,python,"step",*REVIEW,"--report","review.out","--next")
    roster = offline(work,python,"menu",*REVIEW,"--report","review.out","--variant","all")
    if [v["id"] for v in roster["trials"]]!=[v["id"] for v in report["assist"]["variants"]]:
        raise ValueError("variant menu mismatch")
    plan.update(version=report["solver_version"],offered=isinstance(card.get("trial"),dict),
                step=card.get("step"),opportunities=len(roster["trials"]),
                hashes={p.name:sha(p) for p in work.glob("*.out")})
    save(work/"plan.json",plan)
    return plan


def stage(source,key,work,python,driver):
    from bench10 import materialize
    from haslam.review.trial_order import order
    base,meta = checked(source,key)
    directory = work/"machine"/key
    plan = read(directory/"plan.json")
    if (meta["files"]!=plan["parent"] or
            any(sha(directory/k)!=v for k,v in plan["hashes"].items())):
        raise ValueError("changed proposal or inputs")
    flags = (base/PCB,"--loads",base/"loads.json","--checks",base/"r9.json")
    menu = read(directory/"menu.out")
    result = dict(plan,driver=sha(driver),machine_count=4,staged={})
    chosen = order(menu["trials"])[:4] if plan["offered"] else []
    result["requested"] = chosen
    if chosen:
        review = read(directory/"review.out")
        policy = tuple(v for item in chosen for v in ("--variant",item["id"]))
        materialize(directory,python,driver,review,flags,policy,result)
        if [item["id"] for item in result["staged"].values()]!=[v["id"] for v in chosen]:
            raise ValueError("wrong slate")
    result["hashes"] = {p.name:sha(p) for p in directory.glob("*.out")}
    save(directory/"manifest.json",result)
    return result


def run(a):
    source = a.source.resolve()
    output = a.output.resolve()
    keys = read(source/"inputs.json")
    if a.keys and set(a.keys)-set(keys):
        raise ValueError("unknown start")
    def work(key):
        if a.driver is not None:
            row = stage(source,key,output,a.python.absolute(),a.driver.resolve())
        else:
            row = propose(source,key,output,a.python.absolute(),pitch=a.pitch,idea=a.idea)
        print(key,row["offered"],row["opportunities"],flush=True)
    with ThreadPoolExecutor(a.workers) as pool:
        list(pool.map(work,a.keys or keys))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source",type=Path)
    p.add_argument("output",type=Path)
    p.add_argument("--python",type=Path,required=True)
    p.add_argument("--driver",type=Path,help="stage previously reported menus with this installed host")
    p.add_argument("--idea",type=int,choices=(1,2,3,4))
    p.add_argument("--pitch",type=float,default=.5)
    p.add_argument("--workers",type=int,default=2)
    p.add_argument("--keys",nargs="+")
    run(p.parse_args())
