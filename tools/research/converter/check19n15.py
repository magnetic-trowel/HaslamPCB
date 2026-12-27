# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Fresh two-resolution check of retained whole-board outcomes."""
import sys,json,time
from pathlib import Path
import shapely as sh
from compare19n6 import verify,load,fills_of
from haslam.stage import population,dispatch,routed_feedback
from haslam.route import arcs


def audit(p,base,prev):
    n=p.stem.split("-")[1]
    b=load(p)
    source=load(base/n/"human.kicad_pcb")
    anchors={f.ref for f in load(prev/n/"in.kicad_pcb").footprints if f.pads and f.locked}
    power={n for c in dispatch.recognize(source) for n in c["nets"].values()}
    axes=[]
    fills=fills_of(p)
    for layer in b.stackup.copper:
        gs=[g for f in fills.values() for g in f.get(layer,[])]
        for t in b.tracks:
            if t.layer==layer:
                line=arcs.arc_coords(*arcs.sme_to_csa(t.start,t.mid,t.end)) if t.mid else [t.start,t.end]
                gs.append(sh.LineString(line).buffer(t.width/2))
        gs.extend(sh.Point(v.x,v.y).buffer(v.size/2) for v in b.vias)
        (p.parent/(p.stem+layer+'.wkb')).write_bytes(sh.to_wkb(sh.union_all(gs,grid_size=1e-6)))
    p.with_suffix('.fills').write_text(json.dumps({net:{l:[g.wkb_hex for g in gs] for l,gs in layers.items()}
                                                  for net,layers in fills.items()}))
    for h in (.32,.24):
        dest=p.with_suffix(f'.{h}.audit.json')
        row=verify(source,p,anchors,dest,h)
        if not row["clean"]:
            print("rejected",p.name,row["errors"],row["overlaps"],flush=True)
            return []
        axes.append(dict(population.objectives(dict(cells=row["loops"],observations=row["observations"])),
                         **routed_feedback.signals(b,power)))
    return axes


if __name__=="__main__":
    base,prev,out=map(Path,sys.argv[1:4])
    end=time.monotonic()+1800
    while True:
        for p in sorted(out.glob("*.kicad_pcb")):
            dest=p.with_suffix(".axes.json")
            if not dest.exists() and p.with_suffix('.json').exists():
                data=audit(p,base,prev)
                population.save(dest,data)
                print(p.name,str(data)[-350:],flush=True)
        if len(list(out.glob("*-????.json")))>=12 or time.monotonic()>end or "--watch" not in sys.argv:
            break
        time.sleep(4)
