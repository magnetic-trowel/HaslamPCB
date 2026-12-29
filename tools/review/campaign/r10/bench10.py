# SPDX-License-Identifier: GPL-3.0-or-later
"""Stage offline, independently refill copies, then measure in isolation.

The standalone package has no native DRC dependency. Keep CAD on the lab side
of the boundary. Score exactly the preassigned draft and saved, legal edits.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from shutil import copyfile

from experiment9 import PCB, execute, native, checked, read, save, sha, files
from fidelity.admission9 import check
from retry9 import evidence

MODES = {
    "native": ("m1","m2","m3","m4"),  # four model attempts, native feedback
    "tools": ("t1","t2","t3"),        # three deterministic variants
    "single": ("m1","t1","t2","t3"),
    "contact": ("m1","t1","t2","t4"),
    "portfolio": ("t1","t2","t3","t4"),
    "automatic": ("t1","t2","t3","t4"),  # same menu, no extra model call
    "paired": ("m1","m2","t1","t2"),
    "first": ("m1","m2"),             # two-turn native prefix
    "judged": ("m1","m2","m3","m4"),  # identical menu with measurement
}
ORDER = tuple(dict.fromkeys(k for row in MODES.values() for k in row))
REVIEW = ("-m","haslam_review.review")


def offline(out, python, label, *argv):
    row = execute(out,label,["/usr/bin/env", "PATH=/nonexistent", python, "-I", *argv])
    if row["exit"] not in (0,1):
        raise ValueError(f"offline {label} exit {row['exit']}")
    return read(out/(label+".out"))


def propose(work, key, python, driver, pitch, *, machine_count=3):
    base, meta = checked(work,key)
    out = work/"machine"/key
    out.mkdir(parents=True)
    flags = (base/PCB,"--loads",base/"loads.json","--checks",base/"r9.json")
    r = offline(out,python,"review",*REVIEW,*flags,"--pitch",pitch,"--refine","--assist")
    if r["board_sha256"]!=meta["files"][".kicad_pcb"] or files(base/PCB)!=meta["files"]:
        raise ValueError("wrong parent")
    step = offline(out,python,"step",*REVIEW,"--report","review.out","--next")
    # Preserve policy abstentions. Do not force the first listed edit.
    ok = isinstance(step.get("trial"),dict)
    result = dict(parent=meta["files"], pitch=pitch, driver=sha(driver), version=r["solver_version"],
                  offered=ok, step=step.get("step"), staged={}, machine_count=machine_count)
    if ok:
        if machine_count==3:
            policy=("--count",3)
        elif machine_count==4:
            # Take the first three plus the reference or compact contrast.
            # IDs are exact. Do not let a selector silently reorder these slots.
            rows=r["assist"]["variants"]
            policy=tuple(v for row in rows[:4] for v in ("--variant",row["id"]))
        else:
            raise ValueError("expected three or four machine slots")
        materialize(out,python,driver,r,flags,policy,result)
    result["hashes"] = {x.name:sha(x) for x in out.glob("*.out")}
    save(out/"manifest.json",result)
    return result


def materialize(out,python,driver,r,flags,policy,result):
    """Build exactly the requested copies from a bound review."""
    machine_count = result["machine_count"]
    offline(out,python,"stage",driver,*flags,"--report","review.out",*policy,"--out","copies")
    stage = read(out/"copies"/"result.json")
    options = {v["id"]:v for v in r["assist"]["variants"]}
    if stage["parent_sha256"] != r["board_sha256"]:
        raise ValueError("unbound stage")
    choices = [(k,v) for k,v in stage["rows"].items() if k!="input"]
    # Driver row names are the trial number, including failed stages.
    for i,(name,item) in enumerate(sorted(choices),1):
        if i>machine_count or item["id"] not in options:
            raise ValueError("unplanned proposal")
        slot = "t"+str(i)
        opt = options[item["id"]]
        outcome = result["staged"][slot] = dict(kind=opt["kind"],id=opt["id"],status=item["status"])
        if name in stage["boards"]:
            child = out/"copies"/name
            if (child/PCB).resolve()!=(out/"copies"/stage["boards"][name]).resolve():
                raise ValueError("unexpected staged path")
            save(child/"request.json",opt["edit"])
            outcome.update(folder=name, files=files(child/PCB), request=sha(child/"request.json"),
                           inventory=item["routes"])

def lab(work,key):
    """A separate native process never alters either parent or offline staging."""
    base,meta = checked(work,key)
    directory = work/"machine"/key
    manifest = read(directory/"manifest.json")
    if (manifest["parent"]!=meta["files"] or
            any(sha(directory/k)!=v for k,v in manifest["hashes"].items())):
        raise ValueError("changed draft or proposal")
    for label,item in manifest["staged"].items():
        if "folder" not in item:
            continue
        src = directory/"copies"/item["folder"]
        if files(src/PCB)!=item["files"] or sha(src/"request.json")!=item["request"]:
            raise ValueError("changed staged copy")
        trial = directory/label
        trial.mkdir()
        copyfile(src/PCB,trial/PCB)
        copyfile(src/"request.json",trial/"request.json")
        v = native(trial,base/PCB)
        info = dict(native=v,files=files(trial/PCB),request=item["request"])
        valid = check(base,meta,trial,info,read(trial/"request.json"),record=True,assisted=True)
        info.update(selected="candidate" if valid and v["clear"] else "input")
        save(trial/"outcome.json",info)
    return manifest


def cases(work,key, *, n=4):
    base,meta = checked(work,key)
    machine = work/"machine"/key
    manifest = read(machine/"manifest.json")
    boards, attempts, inventory = dict(input=base/PCB), {}, {}
    for i in range(1,n+1):
        _, record, board = evidence(work,key,i,meta)
        label = "m"+str(i)
        attempts[label] = record["status"]
        if board is not None:
            boards[label] = board
    for label in ORDER:
        if not label.startswith("t") or int(label[1:])>manifest.get("machine_count",3):
            continue
        attempts[label] = "no proposal"
        entry = manifest["staged"].get(label)
        if not entry:
            continue
        trial = machine/label
        attempts[label] = entry["status"]
        if "folder" not in entry:
            continue
        item = read(trial/"outcome.json")
        if item["request"] != entry["request"] or sha(trial/"request.json") != entry["request"]:
            raise ValueError("changed request")
        if item["selected"]!="candidate":
            attempts[label] = "native" if not item["native"]["clear"] else "fidelity"
            continue
        if (not item["native"]["clear"] or files(trial/PCB)!=item["files"] or not check(
                base,meta,trial,item,read(trial/"request.json"),assisted=True)):
            raise ValueError("changed trial")
        attempts[label] = "checked"
        boards[label] = trial/PCB
        inventory[label] = entry["inventory"]
    return boards,attempts,inventory


def measure(work,key,python, *, n=4, refine=False):
    base, meta = checked(work,key)
    directory = work/"evidence"/key
    directory.mkdir(parents=True)
    manifest = read(work/"machine"/key/"manifest.json")
    boards, attempts, inventory = cases(work,key,n=n)
    if any(not p.is_absolute() for p in boards.values()):
        raise ValueError("expected absolute paths")
    save(directory/"attempts.json",attempts)
    save(directory/"boards.json",{k:files(p) for k,p in boards.items()})
    if len(boards)>1:
        spec = dict(boards={k:str(p) for k,p in boards.items()},baseline="input",loads=read(base/"loads.json"),
                    checks=read(base/"r9.json"),pitch_mm=manifest["pitch"])
        if inventory:
            spec["routes"] = inventory
        save(directory/"portfolio.json",spec)
        result = offline(directory,python,"physical",*REVIEW,"--portfolio","portfolio.json",
                         *(["--refine"] if refine else []))
        if (set(result["records"])!=set(boards) or any(
                sha(v)!=result["records"][k]["board_sha256"] for k,v in boards.items())):
            raise ValueError("changed copper")
    return attempts


def run(args):
    keys = read(args.work/"inputs.json")
    if args.keys and set(args.keys)-set(keys):
        raise ValueError("unknown job")
    work = args.work.resolve()
    def single(key):
        if args.step == "stage":
            propose(work,key,args.python.absolute(),args.driver.resolve(),args.pitch,machine_count=args.slots)
        elif args.step == "lab":
            lab(work,key)
        else:
            measure(work,key,args.python.absolute(),n=args.count,refine=args.refine)
        print(key,args.step,"complete",flush=True)
    with ThreadPoolExecutor(args.workers) as pool:
        list(pool.map(single,args.keys or keys))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("step",choices=("stage","lab","measure"))
    p.add_argument("work",type=Path)
    p.add_argument("--python",type=Path)
    p.add_argument("--driver",type=Path)
    p.add_argument("--pitch",type=float,default=.50)
    p.add_argument("--workers",type=int,default=2)
    p.add_argument("--count",type=int,choices=range(5),default=4,
                   help="number of literal CAD trials, zero for a skill-only menu")
    p.add_argument("--slots",type=int,choices=(3,4),default=3)
    p.add_argument("--refine",action="store_true")
    p.add_argument("--keys",nargs="+")
    run(p.parse_args())
