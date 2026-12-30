# SPDX-License-Identifier: GPL-3.0-or-later
"""Ablate the native writer and one submitted edit. Never return a modified offer."""
from argparse import ArgumentParser
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import subprocess


def rectangles(path):
    rows = {}
    for m in re.finditer(r'(?ms)^\t\(gr_rect\s.*?^\t\)$',path.read_text()):
        chunk = m[0]
        uid = re.search(r'\(uuid "([^"]+)"\)',chunk)[1]
        net = re.search(r'\(net "([^"]+)"\)',chunk)
        clean = re.sub(r'\s*\(net "[^"]+"\)','',chunk)
        rows[uid] = (sha256(clean.encode()).hexdigest(),net[1] if net else None)
    if not rows:
        raise ValueError("missing original rectangular drawing")
    return rows


def cases(edit):
    auth = {k:edit[k] for k in ("editable_nets","preserve_nets")}
    yield "refill",auth
    yield "widths",{**auth,**{k:edit[k] for k in ("width","tracks") if k in edit}}
    yield "added",dict(auth,geometry=edit["geometry"])
    for i,item in enumerate(edit["geometry"]["vias"]):
        yield "via"+str(i),dict(auth,geometry={"vias":[item]})
    yield "full",edit


def run(base, cad, out):
    original = base/"starts/flyup/board.kicad_pcb"
    edit = json.loads((base/"requested/flyup/plain/edit.json").read_bytes())
    rows = rectangles(original)
    result = {}
    for k,request in cases(edit):
        target = out/k/"board.kicad_pcb"
        target.parent.mkdir(parents=True)
        for suffix in (".kicad_pro",".kicad_dru"):
            if original.with_suffix(suffix).exists():
                shutil.copyfile(original.with_suffix(suffix),target.with_suffix(suffix))
        subprocess.run([os.environ["HASLAM_KICAD_PYTHON"],cad,original,target,json.dumps(request)],
                       check=True,timeout=120)
        after = rectangles(target)
        if {key:v[0] for key,v in rows.items()}!={key:v[0] for key,v in after.items()}:
            raise ValueError("drawing geometry or identity changed")
        result[k] = [[rows[u][1],v[1]] for u,v in after.items() if rows[u][1]!=v[1]]
        print(k,result[k],flush=True)
    if after!=rectangles(base/"trials/flyup/plain/board.kicad_pcb"):
        raise ValueError("changed reproduction")
    (out/"result.json").write_text(json.dumps(result,indent=1)+"\n")


if __name__=="__main__":
    p = ArgumentParser(description=__doc__)
    for f in ("work","cad","out"):
        p.add_argument(f,type=Path)
    a = p.parse_args()
    run(a.work,a.cad,a.out)
