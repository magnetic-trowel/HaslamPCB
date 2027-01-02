# SPDX-License-Identifier: GPL-3.0-or-later
"""Layer preservation and route occupancy, bound to each submitted board."""
from argparse import ArgumentParser
from pathlib import Path
import csv
from collections import Counter
from haslam.review.dc import Snapshot
from run18 import sha,read


def stack(board):
    return [key for key in board.layers if key.endswith(".Cu")]


def audit(root):
    jobs=read(root/"common/inputs.json")
    receipts=read(root/"primary.json")["trials"]
    sources={}
    for key,row in jobs.items():
        path=Path(row["data"])/"start.kicad_pcb"
        if sha(path)!=row["pcb"]:
            raise ValueError("source changed")
        board=Snapshot(path).board
        sources[key]={l:board.layers[l] for l in stack(board)}
    for event in receipts:
        key,slot=event["case"],event["slot"]
        source=sources[key]
        result=dict(case=key,slot=slot,submission=event.get("board_sha256"),
                    source_layers=" ".join(source),saved_layers=None,exact_names_types=None,
                    outer_tracks=None,inner_tracks=None,vias=None,inner_zones=None)
        if result["submission"]:
            p=root/"runs"/key/slot/"board.kicad_pcb"
            if sha(p)!=result["submission"]:
                raise ValueError("submission changed")
            board=Snapshot(p).board
            after=stack(board)
            tracks=Counter(t.layer for t in board.tracks)
            same=(list(source)==after and all(board.layers[l]==source[l] for l in source))
            result.update(saved_layers=" ".join(after),exact_names_types=same,
                          outer_tracks=sum(tracks[l] for l in ("F.Cu","B.Cu")),
                          inner_tracks=sum(tracks[l] for l in after if l.startswith("In")),
                          vias=len(board.vias),
                          inner_zones=sum(any(l.startswith("In") for l in z.layers) for z in board.zones))
        yield result


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    root=p.parse_args().root
    records=list(audit(root))
    with (root/"stack.csv").open("x",newline="") as f:
        w=csv.DictWriter(f,fieldnames=records[0])
        w.writeheader()
        w.writerows(records)
    if any(r["exact_names_types"] is False for r in records):
        raise ValueError("layer names, order or types changed")
