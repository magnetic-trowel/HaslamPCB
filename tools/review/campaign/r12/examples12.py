# SPDX-License-Identifier: GPL-3.0-or-later
"""Replay the quick start on trusted release artifacts and compare every JSON value.

Run in clean virtual environments, after verifying both archive hashes. Does
not read commands from the extracted guide. Retains all reports for diagnosis.
"""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
from shutil import copytree
from time import perf_counter
import json
import os
import subprocess

BLANK="example/blank.kicad_pcb"
ROUTED="example/input.kicad_pcb"
LOADS="--loads example/loads.json"
COOLING="--checks example/cooling.json"
MENU="--portfolio example/portfolio.json"
RUNS={
    "parts":f"{BLANK} --sketch example/peers.json {LOADS} --handoff",
    "heat":f"{ROUTED} {LOADS} {COOLING} --pitch 0.25 --refine --assist",
    "focused":"--report heat.json --handoff --priorities thermal,loss",
    "pour":f"{ROUTED} --report heat.json --spread fin",
    "brief":f"{BLANK} --sketch example/fixed.json {LOADS}",
    "draft-result":f"{BLANK} --draft example/drawing.json {COOLING} {LOADS} --stage trial",
    "readback":f"trial/board.kicad_pcb --receipt draft-result.json {LOADS} {COOLING} --pitch 0.5 --refine --guide rails --actions",
    "run":f"{ROUTED} {LOADS} --checks example/checks.json --refine --pitch 0.25 --edit example/idea.json --assist",
    "next":"--report run.json --next",
    "variants":"--report run.json --variant all",
    "pair":f"example/wider.kicad_pcb --before {ROUTED} {LOADS} --checks example/checks.json --charge example/signals.json --pitch 0.25 --refine --tradeoffs",
    "actions":f"{MENU} --actions",
    "comparison":MENU,
    "shared":f"{MENU} --tradeoffs --charge example/signals.json --refine",
    "winner":"--report comparison.json --next",
    "summary":"--report comparison.json --summary --limit 0",
    "deep":f"{MENU} --refine --next",
    "pwm":f"{ROUTED} {LOADS} --checks example/pwm.json --pitch 0.25 --refine --assist",
    "switch":"--report pwm.json --next",
    "table":"--portfolio example/switched.json --next",
}


def digest(p):
    return sha256(p.read_bytes()).hexdigest()


def invoke(root,name,prefix,args):
    env=dict(os.environ,PATH=str(root/"no-executables"),PYTHONDONTWRITEBYTECODE="1")
    env.pop("PYTHONPATH",None)
    dest=root/(name+".json")
    before=perf_counter()
    with dest.open("xb") as out,(root/(name+".log")).open("xb") as log:
        run=subprocess.run([*prefix,*args.split()],cwd=root,env=env,stdin=subprocess.DEVNULL,
                           stdout=out,stderr=log)
    duration=perf_counter()-before
    run.check_returncode()
    obj=json.loads(dest.read_text(encoding="utf8"))
    if not isinstance(obj,dict) or not obj:
        raise ValueError("expected a JSON object for "+name)
    return dict(command=args,elapsed_s=duration,digest=digest(dest))


def verify(o):
    o.out.mkdir()
    run={}
    before=digest(o.workshop/"example/input.kicad_pcb")
    guide=(o.workshop/"START.md").read_text(encoding="utf8")
    app=o.skill/"scripts/haslam-review.pyz"
    if not app.is_file():
        raise FileNotFoundError(app)
    common=["-I","-m","haslam_review.review"]
    for mode,cmd in (("installed",[o.installed,*common]),("portable",[o.python,"-I",app])):
        dest=o.out/mode
        copytree(o.workshop/"example",dest/"example")
        receipt=run[mode]={}
        for name,args in RUNS.items():
            if "haslam-review "+args not in guide:
                raise ValueError("expected example absent from the guide for "+name)
            receipt[name]=invoke(dest,name,cmd,args)
        if before!=digest(dest/"example/input.kicad_pcb"):
            raise ValueError("review modified the original")
    for name in RUNS:
        def load(mode):
            return json.loads((o.out/mode/(name+".json")).read_text(encoding="utf8"))
        if load("installed")!=load("portable"):
            raise ValueError("different reports for "+name)
    if (o.out/"installed/trial/board.kicad_pcb").read_bytes()!=(o.out/"portable/trial/board.kicad_pcb").read_bytes():
        raise ValueError("staged copper differs")
    for name in ("run","pwm","heat","comparison"):
        root=o.out/"portable"
        args="--report "+name+".json --handoff"
        invoke(root,"reader-"+name,[o.python,"-I","-S",app],args)
        invoke(root,"check-"+name,[o.installed,*common],args)
        if digest(root/("reader-"+name+".json"))!=digest(root/("check-"+name+".json")):
            raise ValueError("different standard-library handoff")
    # This is an explicit synthetic readback control, never gate evidence.
    native=dict(violations=[],unconnected_items=[],included_severities=["error","warning"])
    router=dict(status="routed",router=dict(timed_out=False,report=dict(final_state="TIMED_OUT")))
    for file,value in (("native.json",native),("router.json",router)):
        (root/file).write_text(json.dumps(value),encoding="utf8")
    args="--drc-report native.json --router-report router.json"
    invoke(root,"saved-attempt",[o.python,"-I","-S",app],args)
    invoke(root,"check-attempt",[o.installed,*common],args)
    observed=json.loads((root/"saved-attempt.json").read_text())
    if (observed["verified"] or not observed["route"]["interrupted"]
            or digest(root/"saved-attempt.json")!=digest(root/"check-attempt.json")):
        raise ValueError("different attempt readback")
    (o.out/"receipt.json").write_text(json.dumps(run,sort_keys=True,allow_nan=False),encoding="utf8")
    print(len(RUNS),"matching examples and five standard-library readbacks")


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    for key in ("workshop","skill","installed","python","out"):
        # Keep interpreter symlinks so the selected virtual environment remains active.
        p.add_argument(key,type=lambda s:Path(s).absolute())
    verify(p.parse_args())
