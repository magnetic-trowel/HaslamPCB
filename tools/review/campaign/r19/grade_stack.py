# SPDX-License-Identifier: GPL-3.0-or-later
"""Read layer and zone assignment from submitted boards, without modifying or refilling them."""
from argparse import ArgumentParser
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path

import pcbnew


def inspect(path):
    doc=pcbnew.LoadBoard(str(path))
    if not doc:
        raise ValueError("board unreadable")
    copper=[doc.GetLayerName(k) for k in doc.GetEnabledLayers().CuStack()]
    if len(copper)!=doc.GetCopperLayerCount():
        raise ValueError("unexpected layer table")
    wires=Counter()
    vias=0
    for item in doc.GetTracks():
        if isinstance(item,pcbnew.PCB_VIA):
            vias+=1
        else:
            wires[doc.GetLayerName(item.GetLayer())]+=1
    zones=sorted((doc.GetLayerName(k),z.GetNetname()) for z in doc.Zones() for k in z.GetLayerSet().Seq()
                 if doc.GetLayerName(k) in copper and not z.GetIsRuleArea())
    return dict(stack=json.dumps(copper),zone_assignments=json.dumps(zones),tracks=json.dumps(wires,sort_keys=True),
                vias=vias)


def read_cases(fresh,runs):
    for board,case in sorted(json.loads((fresh/"pins.json").read_text()).items()):
        for arm in ("human","start"):
            yield board,"",arm,fresh/"data"/board/(arm+".kicad_pcb"),None
        for seed in case["seeds"]:
            for arm in ("raw","fit","capacity","retry","hybrid","capacity2"):
                trial=runs/f"{board}-{seed}"/arm
                result=trial/"result.json"
                if result.exists():
                    digest=json.loads(result.read_text()).get("sha256")
                    if digest:
                        yield board,seed,arm,trial/"board.kicad_pcb",digest


def snapshot(fresh,runs):
    cache={}
    for board,seed,arm,path,digest in read_cases(fresh,runs):
        sha=hashlib.sha256(path.read_bytes()).hexdigest()
        if digest and digest!=sha:
            raise ValueError("different board")
        if sha not in cache:
            cache[sha]=inspect(path)
        yield dict(board=board,seed=seed,arm=arm,sha256=sha,**cache[sha])


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    for name in ("fresh","runs","output"):
        p.add_argument(name,type=Path)
    a=p.parse_args()
    data=list(snapshot(a.fresh,a.runs))
    with a.output.open("w",newline="") as f:
        w=csv.DictWriter(f,list(data[0]))
        w.writeheader()
        w.writerows(data)
