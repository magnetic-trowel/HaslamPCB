# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Prepare independent, local diagnostic fixtures from earlier circuit archives.

The placement benchmark must never receive the reference copper. The paired
copper study uses only the candidate.kicad_pcb in each resulting directory.
Currents are reproducible tests on named paths, not measured operating ratings.
"""
import argparse
import json
from pathlib import Path
import shutil
import os
import subprocess

from haslam.board.kicad_file import load
from haslam.stage.mechanics import interfaces


CASES = {
    "control1": dict(
        title="MCP1703 regulator",
        move="U$1 C1 C2", drive="C2.1 U$1.1 U$1.2 C2.2",
        legs=".025 JP3.PWR U$1.1 .025 U$1.3 JP1.1 .025 JP1.4 JP3.GND"),
    "boost5": dict(
        title="MCP1664 display booster",
        move="U1 C2 D1 L1", drive="U1.1 D1.2 D1.1 C2.1 C2.2 U1.2",
        legs=".2 J3.1 L1.1 .2 L1.2 U1.1 .04 D1.1 J2.10 .2 U1.2 J3.2",
        compact=["Net-(D1-A)"], preserve_nets=["DISP_LEDK","DISP_BL"]),
    "motor3": dict(
        title="TB6612 dual bridge",
        move="U1.B1 C6 C7", drive="C6.1 U1.B1.13 U1.B1.3 C6.2",
        legs=".5 J3.1 U1.B1.13 .5 U1.B1.1 J1.5 .5 J1.4 U1.B1.5 .5 U1.B1.3 J3.3 .01 J6.1 U1.B1.15",
        compact=["/A01B","/A02B"], preserve_nets=["/AIN1B","/AIN2B"]),
    "down3": dict(
        title="MIC2103 discrete buck",
        move="Q1 Q2 C1 L1", drive="C1.1 Q1.1 Q1.3 Q2.1 Q2.3 C1.2",
        legs=".3 J1.1 Q1.1 1 Q1.3 L1.1 1 L1.2 J2.1 1 J2.2 Q2.3",
        compact=["/SW"], preserve_nets=["AGND","/FB","/DH","/DL","/BST","/ILIM"]),
}


_RESTORE = """
import sys,pcbnew
source,work = (pcbnew.LoadBoard(p) for p in sys.argv[1:])
fixed = {str(f.m_Uuid.AsString()):f for f in source.GetFootprints() if not f.GetPadCount()}
for f in work.GetFootprints():
    key = f.m_Uuid.AsString()
    if not f.GetPadCount():
        old = fixed.pop(key)
        if f.GetLayer()!=old.GetLayer():
            raise ValueError("different auxiliary layer")
        f.SetOrientationDegrees(old.GetOrientationDegrees())
        f.SetPosition(old.GetPosition())
if fixed:
    raise ValueError("missing auxiliary footprints")
if pcbnew.SaveBoard(sys.argv[2],work) is False:
    raise RuntimeError("save failed")
"""


def fixture(name, original, start, target, common_project=None):
    spec = CASES[name]
    folder = target/"data"/name
    folder.mkdir(parents=True)
    ref = folder/"human.kicad_pcb"
    candidate = folder/"candidate.kicad_pcb"
    shutil.copyfile(original,ref)
    shutil.copyfile(start,candidate)
    if start!=original:
        # Prior flows allowed moving e.g. logos. Restore every padless
        # feature to its original pose before native checking.
        subprocess.run([os.environ["HASLAM_KICAD_PYTHON"],"-c",_RESTORE,ref,candidate],check=True)
    if common_project:
        for stem in ("reference","human","candidate"):
            shutil.copyfile(common_project,folder/(stem+".kicad_pro"))
    b = load(ref)
    pins = {f.ref+"."+p.number:p.net for f in b.footprints for p in f.pads}
    def leg(a,z):
        if not pins[a] or pins[a]!=pins[z]:
            raise ValueError((a,z,pins[a],pins[z]))
        return [pins[a],a,z]
    def write(key, data):
        (folder/(key+".json")).write_text(json.dumps(data,indent=1))
    pins_drive = iter(spec["drive"].split())
    drive = [leg(a,z) for a,z in zip(pins_drive,pins_drive,strict=True)]
    plan = dict(drive=drive,move=spec["move"].split(),feed=[],rounds=2,limit=4)
    plan["return"] = []
    loads = {}
    tests = iter(spec["legs"].split())
    for amps,a,z in zip(tests,tests,tests,strict=True):
        net = leg(a,z)[0]
        if net in loads:
            raise ValueError("merge duplicate load legs")
        loads[net] = {a:float(amps),z:-float(amps)}
        plan["return" if net in ("PGND","GND","VSS") else "feed"].append(leg(a,z))
    roles = {k:spec.get(k,[]) for k in ("compact","preserve_nets")}
    write("brief", dict(title=spec["title"], diagnostic_only=True, initial="human" if start==original else "machine"))
    write("roles",roles)
    write("loads",loads)
    write("fixed",interfaces(b))
    write("checks",dict(loops=dict(bypass=dict(drive=drive))))
    write("plan",plan)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name",choices=CASES)
    parser.add_argument("reference",type=Path)
    parser.add_argument("initial",type=Path)
    parser.add_argument("target",type=Path)
    parser.add_argument("--common-project",type=Path)
    args=parser.parse_args()
    fixture(args.name,args.reference,args.initial,args.target,args.common_project)
