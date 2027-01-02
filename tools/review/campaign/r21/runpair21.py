# SPDX-License-Identifier: GPL-3.0-or-later
"""Interleave independent revisers on one blind, balanced single-turn queue."""
import argparse
from hashlib import sha256
from pathlib import Path
from run18 import read,save,sha

ARMS=("retry","capacity2")


def orders(spool):
    """Reverse pair order on the second seed of each board."""
    digests={s:read(spool/s/"digests.json") for s in ARMS}
    if digests["retry"].keys()!=digests["capacity2"].keys():
        raise ValueError("arms need identical rosters")
    items=sorted(digests["retry"],key=lambda k:sha256(("r21:"+k).encode()).digest())
    out={}
    for k in items:
        name,seed=k.rsplit("-",1)
        index=(int(seed=="79357") ^ (sha256(name.encode()).digest()[0]&1))
        for slot in ARMS[::1-2*index]:
            out["revision-"+str(len(out))]=(k,slot,digests[slot][k])
    return out


def transfer(spool,collect):
    assignments=orders(spool)
    paired=spool/"paired"
    q=paired/"queue"
    manifest=list(assignments)
    hashes={i:h for i,(_,_,h) in assignments.items()}
    if collect:
        if read(paired/"manifest.json")!=manifest or read(paired/"digests.json")!=hashes:
            raise ValueError("changed paired manifest")
    else:
        q.mkdir(parents=True)
        save(paired/"manifest.json",manifest)
        save(paired/"digests.json",hashes)
    for alias,(key,arm,digest) in assignments.items():
        src=spool/arm/"queue"
        if sha(src/(key+".1.prompt"))!=digest:
            raise ValueError("source prompt altered")
        if collect:
            if sha(q/(alias+".1.in"))!=digest:
                raise ValueError("wrong submitted text")
            for suffix in (".1.in",".1.json"):
                with (src/(key+suffix)).open("xb") as f:
                    f.write((q/(alias+suffix)).read_bytes())
        else:
            with (q/(alias+".1.prompt")).open("xb") as f:
                f.write((src/(key+".1.prompt")).read_bytes())


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("spool",type=Path)
    p.add_argument("--collect",action="store_true")
    a=p.parse_args()
    transfer(a.spool,a.collect)
