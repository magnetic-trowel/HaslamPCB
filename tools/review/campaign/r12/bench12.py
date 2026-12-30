# SPDX-License-Identifier: GPL-3.0-or-later
"""Post-lock profiling. Replay a placement request through two installed distributions.

Run on Linux with GNU time. No model, router, solver outcome or independent
grade enters the replay. Compare the full JSON bytes, preserving input order.
"""

from argparse import ArgumentParser
from hashlib import sha256
import json
from os import environ
from pathlib import Path
from shutil import copyfile
import subprocess
from time import monotonic

INPUTS = ("start.kicad_pcb","start.kicad_pro","request.json","checks.json","loads.json")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def run(folder,cmd,key,limit):
    env=dict(environ,OPENBLAS_NUM_THREADS="1",OMP_NUM_THREADS="1",MKL_NUM_THREADS="1",
             PYTHONHASHSEED="0",PYTHONNOUSERSITE="1",PATH="/nonexistent")
    env.pop("PYTHONPATH",None)
    report=folder/(key+".json")
    timing=folder/(key+".time")
    args=["/usr/bin/time","-o",str(timing),"-f","%e %U %S %M",
          "/usr/bin/timeout","--kill-after=10s",str(limit),str(cmd),
          "start.kicad_pcb","--layout","request.json","--loads","loads.json","--checks","checks.json"]
    with report.open("xb") as stream, (folder/(key+".err")).open("xb") as errors:
        t=monotonic()
        rc=subprocess.run(args,cwd=folder,env=env,stdout=stream,stderr=errors).returncode
        wall=monotonic()-t
    elapsed,user,system,rss=map(float,timing.read_text().splitlines()[-1].split())
    try:
        valid=isinstance(json.loads(report.read_bytes()),dict)
    except ValueError:
        valid=False
    return dict(exit=rc,ok=rc==0 and valid,sha=digest(report),wall_s=wall,time_s=elapsed,
                cpu_s=user+system,peak_MiB=rss/1024)


def replay(args):
    out=args.output.resolve()
    out.mkdir()
    ledger=[]
    for index,name in enumerate(args.samples):
        if not name or not name.replace("-","").isalnum():
            raise ValueError("invalid sample")
        before=args.inputs/name/args.slot
        folder=out/name
        folder.mkdir()
        for file in INPUTS:
            copyfile(before/file,folder/file)
        files={file:digest(folder/file) for file in INPUTS}
        rows={}
        sequence=(("original",args.original),("new",args.new))
        for rep in range(args.repeat):
            for kind,cmd in sequence[::(-1 if (index+rep)%2 else 1)]:
                key=kind+str(rep+1)
                rows[key]=run(folder,cmd.resolve(strict=True),key,args.timeout)
                if any(digest(folder/file)!=h for file,h in files.items()):
                    raise ValueError("input mutation")
                print(name,key,rows[key]["exit"],round(rows[key]["wall_s"],1),
                      rows[key]["sha"][:10],flush=True)
        equal=all(v["ok"] for v in rows.values()) and len({v["sha"] for v in rows.values()})==1
        ledger.append(dict(sample=name,slot=args.slot,inputs=files,runs=rows,identical=equal))
        (folder/"pair.json").write_text(json.dumps(ledger[-1],indent=2,sort_keys=True)+"\n")
    (out/"ledger.json").write_text(json.dumps(ledger,indent=2,sort_keys=True)+"\n")
    if not all(row["identical"] for row in ledger):
        raise SystemExit("inspect differing or incomplete placement replays")


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    for arg in ("inputs","output","original","new"):
        p.add_argument(arg,type=Path)
    p.add_argument("samples",nargs="+")
    p.add_argument("--slot",choices=["hybrid","satellite","r11"],default="hybrid")
    p.add_argument("--timeout",type=int,default=3600)
    p.add_argument("--repeat",type=int,default=2)
    opt=p.parse_args()
    if min(opt.repeat,opt.timeout)<1:
        p.error("positive time and number of repeats required")
    replay(opt)
