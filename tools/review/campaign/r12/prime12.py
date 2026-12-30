# SPDX-License-Identifier: GPL-3.0-or-later
"""Warm a measurement cache using locked artwork only, without consulting the referee."""
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from screen12 import measure, pitch_value, read, save, sha


def pool_of(paths):
    chosen={}
    for p in sorted(paths):
        record=read(p)
        for r in record["events"]:
            pcb=Path(r["file"])
            digest=r["pcb_sha256"]
            if not pcb.is_file() or sha(pcb)!=digest:
                raise ValueError("changed route")
            row=dict(file_sha=digest,file=str(pcb),data=r["data"],board=r["board"])
            old=chosen.get(digest,row)
            if any(old[k]!=row[k] for k in ("data","board")):
                raise ValueError("same artwork assigned to conflicting inputs")
            chosen.setdefault(digest,row)
    return chosen


def main(a):
    a.out.mkdir(exist_ok=True,parents=True)
    jobs=pool_of(a.nominations.glob("*/*/frozen.json"))
    save(a.receipt,dict(jobs=jobs,pitch=a.pitch,script=sha(Path(__file__))))
    print(len(jobs),sha(a.receipt),"submitted drawings",flush=True)

    def work(r):
        measure(a.exe,a.out,r,Path(r["data"]),Path(r["file"]),a.pitch)
    with ThreadPoolExecutor(a.workers) as pool:
        for i,_ in enumerate(pool.map(work,jobs.values()),start=1):
            print(i,flush=True)


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("nominations",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("exe",type=Path)
    p.add_argument("receipt",type=Path)
    p.add_argument("--pitch",type=pitch_value,default=.5)
    p.add_argument("--workers",type=int,default=2)
    main(p.parse_args())
