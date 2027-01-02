# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare sealed, predefined alternative placements with their exact first offers."""
from argparse import ArgumentParser
import csv
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
import sys

from grade15 import base, grade_registry, grade_publish, lock, render, gates12, PLAN, HEADER


def verify(work,ledger):
    if lock.sha(work/"plan/fieldplan.json")!=PLAN or lock.digest(gates12.pin(work/"plan"))!=HEADER:
        raise ValueError("changed plan")
    trials={(r["board"],r["seed"]):r["sha256"] for r in grade_registry.primary(work)
            if r["arm"]=="capacity"}
    with ledger.open() as stream:
        rows=list(csv.DictReader(stream))
    keys={(b,s,arm) for b,s in trials for arm in ("capacity","alternate")}
    actual={}
    for r in rows:
        key=r["board"],int(r["seed"]),r["arm"]
        keys.remove(key)
        digest=r["sha256"]
        if key[2]=="capacity" and digest!=(trials[key[:2]] or ""):
            raise ValueError("changed primary")
        actual[key]=digest
    if keys or len(actual)!=16:
        raise ValueError("incomplete paired registration")
    return actual


def one(work,out,b,manifest):
    src=work/("both-"+b)
    if not (src/"exported").exists():
        raise ValueError("primary incomplete")
    dest=work/("independent-"+b)
    with (work/(dest.name+".log")).open("a") as stream:
        def call(module,*args):
            subprocess.run([sys.executable,"-u",str(base/module),*map(str,args)],
                           check=True,stdout=stream,stderr=subprocess.STDOUT)
        if not (dest/"complete").exists():
            call("grade_queue.py",work,dest.name,"--automatic",manifest,"--reuse",src,"--workers",2)
        if not (dest/"heat.csv").exists():
            call("grade_heat.py",work,dest.name,"--reuse",src,"--reuse",work/"human","--workers",1)
        call("grade_evidence.py",dest/"intervals.csv",dest)
        call("grade_automated.py",dest/"generated.csv",dest)
    render(dest)
    grade_publish.copy(dest,out/dest.name)
    (dest/"exported").touch()
    print("done",b,flush=True)


def run(work,out,ledger,manifests,boards_only=None):
    actual=verify(work,ledger)
    boards=sorted({b for b,_,_ in actual})
    for b in boards:
        signed=lock.read(manifests/(b+".json"))
        entries={(r["board"],r["seed"],r["arm"]):r["sha256"] for r in signed}
        if (entries!={k:v for k,v in actual.items() if k[0]==b and v}
                or len(entries)!=len(signed)):
            raise ValueError("unexpected alternate slate")
    if boards_only and not set(boards_only)<=set(boards):
        raise ValueError("unregistered board")
    eligible=[b for b in boards if not boards_only or b in boards_only]
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs=[pool.submit(one,work,out,b,manifests/(b+".json")) for b in eligible
              if not (work/("independent-"+b)/"exported").exists()]
        for job in jobs:
            job.result()
    if actual!=verify(work,ledger):
        raise ValueError("changed trial ledger")
    if not all((work/("independent-"+b)/"exported").exists() for b in boards):
        return
    gates={b:grade_registry.index(work/("independent-"+b)) for b in boards}
    evidence=[grade_registry.outcome("independent-"+k[0],k,sha,gates[k[0]],
              "submitted" if sha else "no submission") for k,sha in actual.items()]
    if any(gates.values()):
        raise ValueError("unmatched native packet")
    fields=list(dict.fromkeys(k for r in evidence for k in r))
    with (work/"alternate-gates.csv").open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=fields)
        w.writeheader()
        w.writerows(evidence)


if __name__=="__main__":
    p=ArgumentParser()
    for key in ("work","out","ledger","manifests"):
        p.add_argument(key,type=Path)
    p.add_argument("--boards-only",nargs="+")
    run(**vars(p.parse_args()))
