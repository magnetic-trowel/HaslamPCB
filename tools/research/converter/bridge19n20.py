# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Replay the joint stage check on a disposable copy without its last strap."""
import json
from pathlib import Path
import re
import shutil
import sys
from types import SimpleNamespace
from haslam.joint.stages import HaslamStages
from haslam.route.critical_write import _blocks
from haslam.route import drc
from haslam.stage.population import save


def geometry(text):
    return re.sub(r'\(uuid "[^"]+"\)',"",text).split()


def replay(source,out):
    if "Object of type ndarray is not JSON serializable" not in (source/"log").read_text():
        raise ValueError("not a failed bridge receipt")
    original=(source/"out.kicad_pcb").read_text()
    last=_blocks(original,("segment","via"))[-3:]
    if [x[0] for x in last]!=["segment","via","via"] or original[last[-1][2]:].strip()!=")":
        raise ValueError("unexpected suffix")
    if any(original[a[2]:b[1]].strip() for a,b in zip(last,last[1:])):
        raise ValueError("noncontiguous strap")
    d=out/(source.parent.name+"-"+source.name)
    d.mkdir(exist_ok=False,parents=True)
    p=d/"replay.kicad_pcb"
    p.write_text(original[:last[0][1]]+")\n")
    for ext in (".kicad_pro",".kicad_dru"):
        if (source/("out"+ext)).exists():
            shutil.copyfile(source/("out"+ext),p.with_suffix(ext))
    initial=drc.run(str(p),str(d/"before.json"),cache=False)
    result=HaslamStages._stage_check(SimpleNamespace(input=p,wd=d,log=print),p)
    report=json.loads((d/"stage_check/check.json").read_text())
    if result["unconnected"]>=len(initial["unconnected_items"]) or not report.get("bridges"):
        raise ValueError("no accepted bridge")
    save(d.with_suffix(".json"),dict(report=report,before=len(initial["unconnected_items"]),
         same_geometry=geometry(original)==geometry(p.read_text())))


if __name__=="__main__":
    replay(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve())
