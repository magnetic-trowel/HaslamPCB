# SPDX-License-Identifier: GPL-3.0-or-later
"""Measured nominations and sealed comparisons. No access to human or reference scores."""
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
from time import perf_counter

from experiment9 import read, save, sha, files
from public10 import options
import vote10


def assay(data):
    # The blank has no preserved routing. Sensitive nets remain under observation.
    # The actual host checks protected traces at edit time, after routing.
    checks = read(data/"checks.json")
    roles = read(data/"roles.json")
    if roles["compact"]:
        checks["compact_nets"] = roles["compact"]
    if (data/"thermal.json").is_file():
        checks["heat"] = read(data/"thermal.json")
    return dict(checks=checks,loads=read(data/"loads.json"))


def compare(root,key,job,exe,priority,nomination="nominations"):
    out = root/nomination/key
    out.mkdir(parents=True)
    paths = dict(fit=root/"first"/key/"fit",contest=root/"contest"/key/"layout")
    boards, cases, failures = {}, [], {}
    baseline = Path(job["data"])
    t = perf_counter()
    for name, folder in paths.items():
        p = folder/"result.json"
        if not p.exists():
            failures[name] = "missing placement"
            continue
        r = read(p)
        if r["start_sha256"]!=job["pcb"] or job["seed"]!=r["seed"] or not r["source_intact"]:
            raise ValueError("different paired trial")
        if r.get("errors")!={} or r.get("opens")!=0 or not r.get("sha256"):
            failures[name] = r["status"]
            continue
        f = folder/"board.kicad_pcb"
        if sha(f)!=r["sha256"]:
            raise ValueError("changed route")
        boards[name] = str(f)
        cases.append(dict(board=job["board"],seed=job["seed"],file=str(f),files=files(f),
                          arm="r11",stage="layout",assisted=True,chosen=False,
                          id=name,data=str(baseline),pcb_sha256=sha(f)))
    note = dict(eligible=len(cases),failures=failures,choice=None)
    if boards:
        payload = dict(boards=boards,blank=str(baseline/"start.kicad_pcb"),
                       priorities=priority,pitch_mm=.5,**assay(baseline))
        observe = read(baseline/"roles.json")["preserve_nets"]
        if observe:
            payload["observe_nets"] = observe
        save(out/"comparison.json",payload)
        with (out/"choice.json").open("xb") as f,(out/"run.log").open("xb") as log:
            code = subprocess.run([exe,"--portfolio",out/"comparison.json"],stdout=f,stderr=log).returncode
        if code not in (0,1):
            raise RuntimeError("invalid comparison for "+key)
        r = read(out/"choice.json")
        if r.get("recommended") is not None or set(boards)!=r["records"].keys():
            raise ValueError("unknown or promoted nomination")
        note.update(choice=r["nominee"],held=r["unresolved"],prefer=r["prefer"],frontier=r["frontier"])
        for event in cases:
            if r["records"][event["id"]]["board_sha256"]!=event["pcb_sha256"]:
                raise ValueError("stale assessment")
            event["chosen"] = event["id"]==note["choice"]
    note["comparison_s"] = perf_counter()-t
    save(out/"nomination.json",dict(events=cases,note=note))
    print(key,"sealed",flush=True)


def seal(root,votes,nomination="nominations"):
    for name,digest in read(votes/"seal.json").items():
        if sha(votes/name)!=digest:
            raise ValueError("changed earlier selection")
    events = read(votes/"audit.json")
    picks = read(votes/"picks.json")
    for key in read(root/"origin/inputs.json"):
        entry = read(root/nomination/key/"nomination.json")
        events.extend(entry["events"])
        picks[key+"-r11"] = entry["note"]
    for row in events:
        if files(Path(row["file"]))!=row["files"]:
            raise ValueError("stale project")
        if row["arm"]=="literal":
            row["arm"]="unaided"
        elif row["arm"]=="hybrid":
            row["arm"]="r10"
    save(root/"selections.json",picks)
    save(root/"candidates.json",events)
    print("SHA-256",sha(root/"candidates.json"))


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("action",choices=("prepare","compare","freeze"))
    p.add_argument("root",type=Path)
    p.add_argument("votes",type=Path)
    p.add_argument("--exe",type=Path)
    p.add_argument("--workers",type=int,default=3)
    p.add_argument("--nominations",choices=("nominations","corrected"),default="nominations")
    args=p.parse_args()
    r=args.root.resolve()
    if args.action=="prepare":
        vote10.build(options(r/"origin",r/"first",r/"second")[:2],args.votes)
    elif args.action=="freeze":
        vote10.freeze(args.votes)
        seal(r,args.votes,args.nominations)
    else:
        priority=read(r/"priorities.json")["priorities"]
        jobs=read(r/"origin/inputs.json")
        with ThreadPoolExecutor(args.workers) as pool:
            list(pool.map(lambda k:compare(r,k,jobs[k],args.exe,priority[jobs[k]["board"]],args.nominations),jobs))
