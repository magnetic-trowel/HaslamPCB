# SPDX-License-Identifier: GPL-3.0-or-later
"""Report panel complexity from the actual sealed boards without revealing project data."""
from argparse import ArgumentParser
from collections import Counter
import csv
from pathlib import Path

from corpus.identity9 import physical
from experiment9 import read
from haslam.review.dc import Snapshot
from sources12 import verify


def panel(directory,study):
    pins=verify(directory)
    files=read(directory/"inputs.json")
    for name,p in sorted(pins.items(),key=lambda i:(i[1]["movable"],i[0])):
        d=Path(files[name])
        start=d/"start.kicad_pcb"
        board=Snapshot(start).board
        reset=read(d/"reset.json")
        free=p["movable"]
        fixed=len(reset["fixed"])
        managed=set(reset["fixed"])|set(reset["free"])
        extra=[q for q in board.footprints if q.ref not in managed]
        accounted=Counter(q.ref for q in board.footprints if q.ref in managed)
        if (any(q.pads for q in extra) or set(accounted)!=managed or max(accounted.values())!=1
                or free+fixed+len(extra)!=len(board.footprints) or free!=len(reset["free"])):
            raise ValueError("pose counts do not match native design")
        nets=Counter(physical(start).values())
        nets.pop("",None)
        bounds=[p.bounds for p in board.outline if not p.is_empty]
        x,y,u,v=zip(*bounds)
        if not name.isalnum() or len(p["source"])!=8 or int(p["source"],16)<0:
            raise ValueError("unexpected identifier")
        yield dict(study=study,circuit=name,source=p["source"],starts=len(p["seeds"]),
            group="small" if free<=14 else "medium" if free<=25 else "large",
            free=free,fixed=fixed,footprints=len(board.footprints),layers=len(board.stackup.copper),
            padless_unassigned=len(extra),
            width_mm=round(max(u)-min(x),4),height_mm=round(max(v)-min(y),4),
            assigned_nets=len(nets),routable_nets=sum(v>1 for v in nets.values()),
            terminals=sum(nets.values()),loads=len(read(d/"loads.json")),probes=len(read(d/"checks.json")["loops"]))


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("placement",type=Path)
    p.add_argument("drawing",type=Path)
    p.add_argument("destination",type=Path)
    a=p.parse_args()
    rows=[*panel(a.placement,"placement"),*panel(a.drawing,"drawing")]
    if len({r["circuit"] for r in rows})!=len(rows):
        raise ValueError("circuit name collision")
    with a.destination.open("x",encoding="utf-8",newline="") as stream:
        w=csv.DictWriter(stream,fieldnames=list(rows[0]),lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    print(Counter((r["study"],r["group"]) for r in rows))
