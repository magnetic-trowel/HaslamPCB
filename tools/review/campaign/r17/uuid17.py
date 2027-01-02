# SPDX-License-Identifier: GPL-3.0-or-later
"""Prove release copper differs from the frozen stage at most by fresh UUIDs."""
import re
import csv
from hashlib import sha256
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path

ID=re.compile(rb'\(uuid "([\da-f-]{36})"\)')


def compare(path,other,source):
    a,b,p=(f.read_bytes() for f in (path,other,source))
    if ID.sub(b"",a)!=ID.sub(b"",b):
        raise ValueError("geometry or metadata changed")
    existing=set(ID.findall(p))
    changed=[(x,y) for x,y in zip(ID.findall(a),ID.findall(b),strict=True) if x!=y]
    for k,d in enumerate((a,b)):
        values=[r[k] for r in changed]
        if (len(set(values))!=len(values) or any(v in existing or d.count(v)!=1 for v in values)):
            raise ValueError("nonlocal identifier change")
    return dict(identical=a==b,fresh_ids=len(changed),geometry_sha256=sha256(ID.sub(b"",a)).hexdigest(),
                frozen=sha256(a).hexdigest(),release=sha256(b).hexdigest())


if __name__=="__main__":
    p=ArgumentParser()
    for k in ("jobs","release","out"):
        p.add_argument(k,type=Path)
    opts=p.parse_args()
    data=[]
    for f in sorted(opts.jobs.glob("*/r17balanced/repeat/*/board.kicad_pcb")):
        case,role=f.parents[3].name,f.parent.name
        g=opts.release/case/"batch"/role/"board.kicad_pcb"
        data.append(dict(case=case,role=role,**compare(f,g,f.parents[2]/"board.kicad_pcb")))
    if len(data)!=32:
        raise ValueError("incomplete menu")
    with opts.out.open("w",newline="") as stream:
        writer=csv.DictWriter(stream,fieldnames=data[0])
        writer.writeheader()
        writer.writerows(data)
    print(Counter(r["identical"] for r in data))
