# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare untouched, authored and path-constrained compact growth on released drafts."""
import argparse
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

from shutil import copytree
from bench10 import REVIEW, materialize, offline
from experiment9 import PCB, checked, files, read, save, sha
from retry9 import case_dir,evidence


def eligible(checks,trial):
    if trial=="return":
        return sorted(k for k,v in checks.get("loops",{}).items() if v.get("receiver"))
    return sorted(set(checks.get("compact_nets",()))-set(checks.get("preserve_nets",()))-
                  set(checks.get("switching",{}).get("nodes",{})))


def prepare(a):
    jobs = read(a.origin/"inputs.json")
    picked = {}
    for key,row in jobs.items():
        src,_ = checked(a.origin,key)
        checks = read(src/"r9.json")
        if eligible(checks,a.trial):
            picked[key]=row
    a.out.mkdir(parents=True)
    for key in ("starts","ordinary","retry"):
        for label in picked:
            copytree(a.origin/key/label,a.out/key/label)
    save(a.out/"inputs.json",picked)
    return picked


def run(key,a):
    base,meta = checked(a.out,key)
    out = a.out/"machine"/key
    out.mkdir(parents=True)
    checks = read(base/"r9.json")
    if a.trial=="return":
        checks["return_trials"] = dict(loops=eligible(checks,"return"))
    else:
        checks["compact_widths"] = eligible(checks,a.trial)
    save(out/"permit.json",checks)
    args = (base/PCB,"--loads",base/"loads.json","--checks",out/"permit.json")
    idea = []
    evidence(a.out,key,1,meta)
    original = case_dir(a.out,key,1)/"request.json"
    if original.exists():
        edit = {k:v for k,v in read(original).items() if k in ("width","tracks","geometry")}
        if edit:
            save(out/"idea.json",edit)
            idea.extend(["--edit",out/"idea.json"])
    r = offline(out,a.python,"review",*REVIEW,*args,*idea,"--pitch",.5,"--refine","--assist")
    if r["board_sha256"]!=meta["files"][".kicad_pcb"] or files(base/PCB)!=meta["files"]:
        raise ValueError("parent changed")
    menu = offline(out,a.python,"menu",*REVIEW,"--report","review.out","--variant","all")
    if a.trial=="return":
        slots = [v["id"] for v in menu["trials"] if v.get("source")=="contact-return"]
    else:
        slots = [v["id"] for v in menu["trials"] if v["kind"]=="compact-"+a.trial]
    original_ids = [v["id"] for v in menu["trials"] if v["kind"]=="projected"]
    slots = (slots+original_ids)[:4]
    plan = dict(parent=meta["files"],pitch=.5,driver=sha(a.driver),version=r["solver_version"],
                permission=sha(out/"permit.json"),staged={},machine_count=4,requested=slots)
    if slots:
        tests=tuple(t for slot in slots for t in ("--variant",slot))
        materialize(out,a.python,a.driver,r,args,tests,plan)
    plan["hashes"] = {f.name:sha(f) for f in out.glob("*.out")}
    save(out/"manifest.json",plan)
    print(key,len(slots),[r["status"] for r in plan["staged"].values()],flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("origin","out","python","driver"):
        p.add_argument(k,type=Path)
    p.add_argument("--trial",choices=("width","extension","return"),default="width")
    a=p.parse_args()
    a.origin,a.out=a.origin.resolve(),a.out.resolve()
    jobs=prepare(a)
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(lambda k:run(k,a),jobs))
