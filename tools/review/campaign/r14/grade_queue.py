# SPDX-License-Identifier: GPL-3.0-or-later
"""Run the frozen R12 field ladder on complete board/round cohorts.

Primary and edit workspaces never share nominations or support selection.
Only replay immutable per-artifact packets through the referee's own checks.
"""
from argparse import ArgumentParser
from pathlib import Path
import os
import shutil
import subprocess
import sys

import grade14
import gates12
import lock10 as lock


def nominations(work, runs, board, second):
    policy=grade14.SECOND if second else grade14.FIRST
    refs=[q for q in lock.read(work/"plan/humans.json") if q["board"]==board]
    keys={(board,r["seed"],arm) for arm in policy if arm!="human" for r in refs}
    if not keys:
        raise ValueError("unknown circuit")
    frozen={}
    for done in sorted((work/"batches").glob("*/done")):
        root=done.parent/"audit"
        for r,k in gates12.frozen(root,root/"audit.json"):
            key=k["board"],k["seed"],k["arm"]
            if key in keys:
                if key in frozen:
                    raise ValueError("duplicate submission")
                frozen[key]=r
    for key in keys-frozen.keys():
        _,seed,arm=key
        folder=runs/f"{board}-{seed}"
        status=folder/arm/"result.json"
        if status.is_file():
            trial=lock.read(status)
            if trial.get("status")=="failed" and "sha256" not in trial:
                continue
        if (folder/arm/"board.kicad_pcb").exists():
            raise RuntimeError("wait for native binding")
        if not ((folder/arm/"result.json").exists() or (folder/(arm+".skip")).exists()):
            raise RuntimeError("incomplete trial")
    return refs+[frozen[k] for k in sorted(frozen)]


def bind(work, src, dest, include_human=None):
    """Independent deterministic starts on the same project rules."""
    rows=[]
    refs={(r["board"],r["seed"]):r for r in lock.read(work/"plan/humans.json")}
    seen=set()
    for spec in lock.read(src):
        key=spec["board"],spec["seed"]
        human=refs[key]
        arm=spec["arm"]
        if arm=="human" or (key,arm) in seen:
            raise ValueError("ambiguous arm")
        seen.add((key,arm))
        if human not in rows:
            rows.append(human)
        file=Path(spec["file"])
        files=lock.hashes(lock.board_files(file))
        if not file.is_absolute() or files!=dict(human["files"],**{lock.PCB:spec["sha256"]}):
            raise ValueError("ablation PCB or rule files differ")
        rows.append(dict(human,arm=arm,id="automatic",file=str(file),files=files,stage="layout"))
    # A complete cohort may have an empty generated slate for one or
    # more seeds. Include the signed controls without inventing a trial.
    if include_human is not None:
        controls=[v for (b,_),v in refs.items() if b==include_human]
        if not controls or any(r["board"]!=include_human for r in rows):
            raise ValueError("unmatched human registration")
        rows.extend(r for r in controls if r not in rows)
    save(rows,dest)


def save(rows,path):
    if not rows:
        raise ValueError("empty registration")
    lock.seal(rows)
    if path.exists() and lock.read(path)!=rows:
        raise ValueError("changed registration")
    lock.write(path,rows)


def execute(args):
    work=args.work.resolve()
    if (not args.board and args.until is None and (work/"fleet").is_file()
            and not args.secondary):
        print("full supplementary queue managed by grade_fleet")
        return
    if args.secondary and args.board:
        raise ValueError("acceleration disabled in primary studies")
    if args.secondary:
        # The frozen ladder reserves up to 7168 MiB for a single field job.
        # Control concurrent allocations at the fleet, not by cutting pitches.
        args.memory=7168
    ref=work/"ref12"
    # Only child process search paths change. The original interpreter,
    # binding, data, environment pins and working directory are retained.
    if (work/"linux-path").is_file():
        os.environ["PATH"]=os.pathsep.join(
            p for p in os.environ["PATH"].split(os.pathsep) if not p.startswith("/mnt/"))
        print("child PATH excludes Windows /mnt entries",flush=True)
    target=work/args.name
    target.mkdir(exist_ok=True)
    path=target/"nominations.json"
    if args.board:
        rows=nominations(work,work.parent/"runner/runs",args.board,args.second)
        if args.both:
            if args.second:
                raise ValueError("choose both or second")
            rows.extend(q for q in nominations(work,work.parent/"runner/runs",args.board,True)
                        if q["arm"]!="human")
        save(rows,path)
    elif args.automatic:
        bind(work,args.automatic,path,getattr(args,"include_human",None))
    else:
        from grade_offers import cohort
        cohort(work,args.intervention,path)
    labels=lock.read(path)
    jobs={q["job"] for q in lock.seal(labels)["rows"]}
    sources=[work/"human"]
    sources.extend(p.parent/"audit" for p in (work/"batches").glob("*/done"))
    sources.extend(Path(p) for p in args.reuse)
    reuse=[]
    for study in sources:
        if any((study/k/"native.json").exists() for k in jobs):
            reuse.extend(["--reuse",str(study)])
    def call(*parts):
        subprocess.run([sys.executable,*map(str,parts)],check=True)
    for stage in ("seal","native","fv","support","field","report","gallery"):
        opts=["--manifest",path,"--sha256",lock.sha(path)] if stage=="seal" else []
        if stage=="fv":
            for h in (work/"human").glob("*/submitted_dc.json"):
                if h.parent.name in jobs:
                    dest=target/h.parent.name/h.name
                    if not dest.exists():
                        shutil.copyfile(h,dest)
        workers=1 if stage=="native" and (work/"serialize-native").is_file() else args.workers
        if not (target/"history"/stage/"0000.json").is_file():
            if args.secondary and stage=="support":
                call(Path(__file__).with_name("grade_acceleration.py"),work/"plan",target,*args.reuse)
            call(ref/"run12.py","measure","--stage",stage,"--plan",work/"plan","--out",target,
                 "--workers",workers,"--memory-mib",args.memory,*opts,*reuse)
        if args.until==stage:
            return
    if args.board and not args.both:
        call(Path(__file__).with_name("grade14.py"),"plates",target,target/"plates","--runs",
             work.parent/"runner/runs",*(["--second"] if args.second else []))
    (target/"complete").touch()


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("work",type=Path)
    p.add_argument("name")
    g=p.add_mutually_exclusive_group(required=True)
    g.add_argument("--board")
    g.add_argument("--intervention",type=Path)
    g.add_argument("--automatic",type=Path)
    p.add_argument("--include-human",help="Include every registered seed's human for this automatic board")
    p.add_argument("--second",action="store_true")
    p.add_argument("--both",action="store_true")
    p.add_argument("--secondary",action="store_true")
    p.add_argument("--until",choices=["native","fv","support","field","report"])
    p.add_argument("--reuse",type=Path,action="append",default=[])
    p.add_argument("--workers",type=int,default=3)
    p.add_argument("--memory",type=int,default=7168)
    args=p.parse_args()
    if args.include_human and not args.automatic:
        p.error("--include-human applies only to --automatic")
    if not args.name.startswith(("first-","second-","both-","edit-","independent-")) or "/" in args.name:
        raise ValueError("use separate trial namespaces")
    # A resumed batch and an early priority launch can request the same
    # immutable stage. Never permit concurrent receipt writers.
    import fcntl
    with (args.work/("."+args.name+".lock")).open("a") as guard:
        fcntl.flock(guard,fcntl.LOCK_EX)
        execute(args)
