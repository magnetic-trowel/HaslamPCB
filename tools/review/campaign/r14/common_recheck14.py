# SPDX-License-Identifier: GPL-3.0-or-later
"""Isolate allocator reservations from physics under the same 1200 MiB ceiling."""
from argparse import ArgumentParser
from collections import Counter
import json
import os
from pathlib import Path
import subprocess
import sys
from time import perf_counter

from common_fv14 import binding,sha,read,check_samples


def recheck(grade,source,out):
    out.mkdir(exist_ok=True)
    code=Path(__file__).with_name("common_fv14.py")
    version=[sha(code),sha(code.with_name("common_return14.py"))]
    old={p.stem:read(p) for p in source.glob("*.json")}
    # Only an allocator failure can enter this supplemental lane.
    pending={k for k,v in old.items() if v["result"].get("hold")=="memory"}
    print("memory probes",len(pending),flush=True)
    done=set()
    stats=Counter()
    for fn in sorted(grade.glob("*/judgments.json")):
        if not fn.parent.name.startswith(("both-","edit-")):
            continue
        for i,r in enumerate(read(fn)["records"]):
            lab=r["file_sha"]
            if lab not in pending or lab in done or old[lab]["key"]["job"]!=r["job"]:
                continue
            key=binding(fn.parent,r,version)
            if not r["strict"] or key!=old[lab]["key"]:
                raise ValueError("unmatched input")
            done.add(lab)
            dest=out/(lab+".json")
            if dest.exists():
                if read(dest)["key"]!=key:
                    raise ValueError("changed supplemental result")
                stats["cached"]+=1
                continue
            tmp=out/(lab+".reading")
            if tmp.exists():
                raise ValueError("interrupted result")
            env=dict(os.environ,MALLOC_ARENA_MAX="1",NUMEXPR_NUM_THREADS="1",NUMEXPR_MAX_THREADS="1")
            print(fn.parent.name,lab[:9],flush=True)
            start=perf_counter()
            with (out/(lab+".log")).open("a") as f:
                p=subprocess.run([sys.executable,code,fn.parent,tmp,"--index",str(i)],env=env,stdout=f,stderr=f)
            if p.returncode:
                raise RuntimeError("failed child, inspect log")
            elapsed=perf_counter()-start
            val=read(tmp)
            if val["complete"]:
                if val["file"]!=lab or val["job"]!=r["job"]:
                    raise ValueError("different file")
                check_samples(val)
            stats["measured" if val["complete"] else "still held"]+=1
            with dest.open("x") as f:
                json.dump(dict(key=key,result=val,seconds=elapsed,recheck=sha(source/(lab+".json"))),
                          f,allow_nan=False,sort_keys=True)
            print(val["complete"],val["peak_KiB"],round(elapsed,2),flush=True)
    if pending!=done:
        raise ValueError("unlocated measurement")
    print(dict(stats))


if __name__=="__main__":
    p=ArgumentParser()
    for k in ("grade","source","out"):
        p.add_argument(k,type=Path)
    recheck(**vars(p.parse_args()))
