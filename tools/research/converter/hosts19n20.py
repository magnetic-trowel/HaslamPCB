# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Cold connector and layer-count challenges derived from the library board briefs."""
from pathlib import Path
import sys
import re
import shutil
from hosts19n18 import variant
from haslam.stage import dispatch, population, orient


CASES={
    "left":("buck6",{"J2":(-2.,0.),"J3":(-2.,0.)},2),
    "right":("buck6",{"J2":(6.,0.),"J3":(6.,0.)},2),
    "north":("buck5",{"J1":(0.,-1.),"J2":(0.,-1.)},2),
    "display":("boost5",{"J3":(-1.,0.)},2),
    "inner":("buck6",{},4),
    "stack":("buck5",{},4),
}


def fixed_check(path,out):
    """Isolate immutable errors from collisions between unplaced components."""
    from haslam.route import drc
    anchors={f.uuid for f in dispatch.load(path).footprints if f.locked}
    def retain(m):
        uid=re.search(r'\(uuid "([^"]+)"',m[0])
        return m[0] if uid and uid[1] in anchors else ""
    out.mkdir(exist_ok=True,parents=True)
    p=out/"fixed.kicad_pcb"
    p.write_text(orient._BLOCK.sub(retain,path.read_text()))
    if {f.uuid for f in dispatch.load(p).footprints}!=anchors:
        raise ValueError("changed anchor set")
    for suffix in (".kicad_pro",".kicad_dru"):
        if path.with_suffix(suffix).exists():
            shutil.copyfile(path.with_suffix(suffix),p.with_suffix(suffix))
    report=drc.run(str(p),str(out/"fixed.json"),cache=False)
    return [v for v in report["violations"] if v["severity"]=="error"]


def west(folder,name):
    """Additional diagnostic only, leaving the infeasible challenge in the study."""
    src=folder/"buck6"/"in.kicad_pcb"
    for i in range(7,0,-1):
        out=folder.parent/"fixed"/f"west{i}"
        out.mkdir(parents=True,exist_ok=True)
        delta={"J2":(-i/4,0.),"J3":(-i/4,0.)}
        p=out/"trial.kicad_pcb"
        p.write_text(variant(src.read_text(),delta))
        from compare19n6 import geometry
        if not fixed_check(p,out):
            b=dispatch.load(out/"fixed.kicad_pcb")
            if name=="westfit" and not geometry(b,b,{f.ref for f in b.footprints if f.pads})["feasible_2d"]:
                continue
            CASES[name]=("buck6",delta,2)
            population.save(folder.parent/(name+".json"),delta)
            return
    raise ValueError("no feasible shifted interface")


def prepare(folder,name):
    if name in ("west","westfit"):
        west(folder,name)
    original,delta,layers=CASES[name]
    root=folder/name
    root.mkdir()
    for f in ("in.kicad_pcb","plane.kicad_pcb"):
        src=folder/original/f
        text=variant(src.read_text(),delta)
        if layers==4:
            if "(stackup" in text:
                raise ValueError("explicit stackup requires a material schedule")
            text,n=re.subn(r'\(2 "B.Cu" signal\)',
                           '(4 "In1.Cu" signal)\n\t\t(6 "In2.Cu" signal)\n\t\t(2 "B.Cu" signal)',text)
            assert n==1
        (root/f).write_text(text)
        b=dispatch.load(root/f)
        assert len(b.stackup.copper)==layers
        pins={p.ref:p for p in b.footprints}
        for p in dispatch.load(src).footprints:
            if p.ref in delta:
                x,y=delta[p.ref]
                assert p.locked and abs(p.x+x-pins[p.ref].x)+abs(p.y+y-pins[p.ref].y)<1e-5
    src=root/"in.kicad_pcb"
    shutil.copyfile(src,root/"human.kicad_pcb")  # Pin identity only
    report=dispatch.prepare(src,root,dict(schema=dispatch.SCHEMA,trials=12))
    if not any(c.get("offers") for c in report["cells"]):
        raise ValueError("empty menu")
    population.save(root/"dispatch.json",report)


if __name__=="__main__":
    prepare(Path(sys.argv[1]).resolve(),sys.argv[2])
