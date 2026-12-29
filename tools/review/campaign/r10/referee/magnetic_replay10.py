# SPDX-License-Identifier: GPL-3.0-or-later
"""Replay the quick magnetic screen with CAD and terminal geometry only."""
from argparse import ArgumentParser
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path
import resource
import sys
import time

import lock10 as lock


def source():
    import haslam
    base=Path(haslam.__file__).resolve().parent
    return lock.digest({p.relative_to(base).as_posix():lock.sha(p)
                        for folder in ("physics","review") for p in (base/folder).glob("*.py")})


def screen(item, *, out,tag,pitch):
    from haslam.review import loops
    from haslam.review.dc import Snapshot
    key,spec=item
    path=Path(spec["path"])
    dest=out/(key+".json")
    if lock.sha(path)!=spec["sha256"]:
        raise ValueError("changed native save")
    if dest.exists():
        old=lock.read(dest)
        if old.pop("sha256")!=lock.digest(old) or old["tag"]!=tag or old["job"]!=key:
            raise ValueError("changed replay")
        return
    tic=time.perf_counter()
    snap=Snapshot(path)
    if "native_empty" in spec:
        from haslam.review.summary import digest
        snap=snap.with_refill(dict(board_sha256=spec["sha256"],refilled=True,
                              fill_inputs_sha256=digest(snap.saved.inputs),
                              producer="independent native refill and polygon readback",
                              empty_zone_layers=spec["native_empty"]))
    start=time.perf_counter()
    rows=loops.analyze(snap,spec["loops"],pitch=pitch,refine=True)
    if lock.sha(path)!=spec["sha256"]:
        raise ValueError("modified during run")
    record=dict(job=key,tag=tag,rows=rows,load_s=start-tic,analysis_s=time.perf_counter()-start,
                rss_KiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    lock.write(dest,dict(record,sha256=lock.digest(record)))
    print(key[:10],len(rows),round(record["analysis_s"],3),flush=True)


def run(plan,expected,out,workers,pitch):
    if sys.platform!="linux" or lock.sha(plan)!=expected or workers<1 or not pitch>0:
        raise ValueError("expected locked input and Linux timings")
    out.mkdir(parents=True,exist_ok=True)
    tag=dict(source=source(),program=lock.sha(__file__),plan=expected,pitch_mm=pitch)
    requests=lock.read(plan)["requests"]
    start=time.perf_counter()
    with ProcessPoolExecutor(workers) as pool:
        list(pool.map(partial(screen,out=out,tag=tag,pitch=pitch),requests.items()))
    if source()!=tag["source"] or lock.sha(plan)!=expected:
        raise ValueError("changed screen")
    print("complete",len(requests),round(time.perf_counter()-start,1))


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("plan",type=Path)
    p.add_argument("expected")
    p.add_argument("out",type=Path)
    p.add_argument("--workers",type=int,default=2)
    p.add_argument("--pitch",type=float,default=.5)
    a=p.parse_args()
    run(a.plan,a.expected,a.out,a.workers,a.pitch)
