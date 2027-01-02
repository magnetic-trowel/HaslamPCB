# SPDX-License-Identifier: GPL-3.0-or-later
"""Supplemental fixed interface audit. Never change native evidence or move a pad."""
from pathlib import Path
import csv
import sys
from collections import Counter
import gates12 as g
import lock10 as l
import native10 as n
from mount21 import mounting


def pose(fp):
    return (round(fp.x*1e6),round(fp.y*1e6),round(fp.rot*1e6)%360000000,fp.side)


def signature(fp):
    return pose(fp),sorted((p.uuid,round(p.x*1e6),round(p.y*1e6),round(p.drill*1e6)) for p in fp.pads)


def bounds(board,fp):
    outline=n.sh.union_all(board.outline,grid_size=1e-6)
    land=n.sh.union_all([n.transform.place_geom(n.pad_shape(p,layer),fp.x,fp.y,fp.rot,fp.side)
                         for p in fp.pads for layer in p.layers if layer.endswith(".Cu")])
    local=n.sh.union_all(fp.courtyard or fp.body)
    region=n.transform.place_geom(local,fp.x,fp.y,fp.rot,fp.side)
    return dict(body_source="courtyard" if fp.courtyard else "proxy",
                body_outside_mm2=region.difference(outline).area,
                land_outside_mm2=land.difference(outline).area,
                land_to_edge_mm=land.distance(outline.boundary))


def read(root):
    plans={}
    for row,rec in g.frozen(root,root/"audit.json"):
        board=row["board"]
        folder=Path(row["data"])
        if board not in plans:
            human=n.load(folder/"human.kicad_pcb")
            declared=set(l.read(folder/"fixed.json"))
            extra={fp.ref for fp in human.footprints if mounting(fp)}
            plans[board]=({fp.ref:fp for fp in human.footprints if fp.ref in declared|extra},declared,extra)
        original,anchors,additional=plans[board]
        directory=root/rec["job"]
        native=g.readpacket(directory/"native.json")
        if native["job"]!=rec["job"] or l.bind(row)!=rec:
            raise ValueError("unbound candidate")
        report=native["result"]
        path=directory/"native/candidate.kicad_pcb"
        if l.sha(path)!=row["files"][l.PCB]:
            raise ValueError("changed input")
        pcb=n.load(path)
        parts={fp.ref:fp for fp in pcb.footprints}
        counts=Counter(fp.ref for fp in pcb.footprints)
        changed=[ref for ref,fp in original.items() if counts[ref]!=1 or signature(fp)!=signature(parts[ref])]
        outside=report["geometry"]["outside"]
        for ref in sorted(set(original)|set(outside)):
            q=parts.get(ref)
            details=bounds(pcb,q) if q and (ref in outside or ref in additional) else {}
            yield dict(board=board,seed=rec["seed"],arm=rec["arm"],job=rec["job"],
                       sha256=row["files"][l.PCB],ref=ref,declared=ref in anchors,
                       mount=ref in additional,changed=ref in changed,anchor_pass=not changed,
                       native_strict=report["strict"],outside=ref in outside,
                       **{k:details.get(k) for k in ("body_source","body_outside_mm2","land_outside_mm2","land_to_edge_mm")})


def export(work,name):
    panels=[work/"human",*(d.parent/"audit" for d in sorted(work.glob("batches/*/done")))]
    rows=[row for root in panels for row in read(root)]
    tmp=name.with_suffix(".partial")
    with tmp.open("w",newline="") as out:
        writer=csv.DictWriter(out,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    tmp.replace(name)
    print(len(rows),l.sha(name))
    for row in rows:
        if row["changed"] or row["outside"]:
            print(row["board"],row["arm"],row["seed"],row["ref"],row["changed"],row["body_outside_mm2"],row["land_outside_mm2"])


if __name__=="__main__":
    import time
    work,name=Path(sys.argv[1]).resolve(),Path(sys.argv[2])
    seen=-1
    while True:
        count=len(list(work.glob("batches/*/done")))
        if count!=seen:
            export(work,name)
            seen=count
        if "--watch" not in sys.argv:
            break
        if (work/"primary-gates.csv").exists() and seen==len(list(work.glob("batches/*/done"))):
            break
        time.sleep(15)

