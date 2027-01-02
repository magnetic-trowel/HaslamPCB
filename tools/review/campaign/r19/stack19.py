# SPDX-License-Identifier: GPL-3.0-or-later
"""Matched stack intervention on copies only. Hold all routed poses and outer tracks fixed."""
from pathlib import Path
import hashlib
import json
import shutil
import subprocess
import uuid

from haslam.review.dc import Snapshot


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path,obj):
    with path.open("x") as f:
        json.dump(obj,f,indent=2)


def transform(src,dst,rails,build,blank=False):
    doc=src.read_text()
    marker='(0 "F.Cu" signal)'
    if doc.count(marker)!=1 or '(stackup' in doc or '"In1.Cu"' in doc:
        raise ValueError("expected two faces without a custom stackup")
    doc=doc.replace(marker,marker+'\n (4 "In1.Cu" power)\n (6 "In2.Cu" power)')
    doc=doc.replace('(setup','(setup\n'+build,1)
    if not blank:
        outline=Snapshot(src).board.outline
        x,y,r,t=next(g.bounds for g in outline if not g.is_empty)
        zones=[]
        for i,net in enumerate(rails,1):
            tag=uuid.uuid5(uuid.NAMESPACE_OID,"stack19-"+net)
            zones.append(f"""(zone (net {json.dumps(net)}) (layer "In{i}.Cu")
               (uuid "{tag}") (hatch edge 0.5)
               (connect_pads yes (clearance 0.5)) (min_thickness 0.25)
               (fill yes (thermal_gap 0.5) (thermal_bridge_width 0.5) (island_removal_mode 0))
               (polygon (pts (xy {x} {y}) (xy {r} {y}) (xy {r} {t}) (xy {x} {t}))))""")
        doc=doc.rstrip()[:-1]+"\n"+"\n".join(zones)+"\n)"
    with dst.open("x") as out:
        out.write(doc)
    if not blank:
        subprocess.run(["kicad-cli","pcb","drc","--refill-zones","--save-board","--format","json",
                        "-o",str(dst.with_suffix(".drc.json")),str(dst)],check=True)
        after=dst.read_text()
        for i in (1,2):
            if '(filled_polygon\n\t\t\t(layer "In'+str(i)+'.Cu")' not in after:
                raise ValueError("no connected inner fill "+str(i))


def prepare(enroll,sources,directory,boards):
    directory.mkdir(exist_ok=True)
    text=(enroll/"data/sensors/human.kicad_pcb").read_text()
    build=text[text.index("(stackup"):text.index("(pad_to_mask_clearance")].strip()
    pins=json.loads((enroll/"pins.json").read_text())
    probes=json.loads(sources.read_text())
    inputs={}
    for board,rails in boards.items():
        source=enroll/"data"/board
        dest=directory/board
        dest.mkdir()
        inputs[board]=str(dest.resolve())
        for p in source.iterdir():
            if p.is_file() and p.suffix!=".kicad_pcb":
                shutil.copyfile(p,dest/p.name)
        for name in ("start","human"):
            file=name+".kicad_pcb"
            transform(source/file,dest/file,rails,build,name=="start")
        shutil.copyfile(dest/"human.kicad_pcb",dest/"reference.kicad_pcb")
        pin=pins[board]
        pin["original"]=sha(dest/"human.kicad_pcb")
        pin["inputs"]={k:sha(dest/k) for k in pin["inputs"]}
    write(directory/"pins.json",{b:pins[b] for b in inputs})
    write(directory/"inputs.json",inputs)
    write(directory/"sources.json",{b:probes[b] for b in inputs})
    write(directory/"build.json",dict(rails=boards,stack=build))


def extend(work,board,items):
    build=json.loads((work/"build.json").read_text())
    manifest=[]
    for seed,arm,path in items:
        target=work/"expanded"/board/str(seed)/arm
        target.mkdir(parents=True)
        for p in (work/board).glob("human.kicad_*"):
            if p.suffix!=".kicad_pcb":
                shutil.copyfile(p,target/("board"+p.suffix))
        out=target/"board.kicad_pcb"
        transform(path,out,build["rails"][board],build["stack"])
        manifest.append(dict(board=board,seed=seed,arm=arm,file=str(out.resolve()),sha256=sha(out)))
    write(work/(board+".json"),manifest)
