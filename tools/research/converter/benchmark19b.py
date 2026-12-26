# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Paired main-path benchmark. Run in a fresh scratch folder with the Linux layout dependencies."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

from score19b import score
from host19 import bind_host

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parent/"llm-design/synth/scripts"
PY = sys.executable


def prepare(host):
    host.mkdir()
    shutil.copy(HERE/"power19.json",host/"power.json")
    shutil.copy(HERE/"fixture19b.py",host/"design.py")
    subprocess.run([PY,SCRIPTS/"pipeline.py",host,"power"],check=True)
    sys.path.insert(0,str(SCRIPTS))
    from pipeline import Ctx
    recipe = Path(Ctx(host).status["power"]["recipe"])
    env = dict(os.environ,HASLAM_POWER_RECIPE=str(recipe))
    subprocess.run([PY,host/"design.py"],env=env,check=True)
    subprocess.run(["haslamsynth","build",host/"design.py","-v"],env=env,check=True)
    subprocess.run([os.environ["HASLAM_KICAD_PYTHON"],SCRIPTS/"sch_to_board.py",host/"out",host/"board.json"],check=True)
    board = host/"out"/(host.name+".kicad_pcb")
    bind_host(board,recipe,host/"menu")
    return board


def compare(board, root, seed, budget):
    for arm in ("ordinary","module"):
        folder = root/f"{board.stem}-{arm}-{seed}"
        folder.mkdir()
        env = dict(os.environ,HASLAM_TIME=str(budget), HASLAM_EVAL="1")
        for key in ["HASLAM_POWER_MODULES","HASLAM_SET","HASLAM_LAYOUT_SET","EVAL_ONLY"]:
            env.pop(key,None)
        if arm=="module":
            env["HASLAM_POWER_MODULES"] = str(board.parents[1]/"menu")
        start = time.monotonic()
        with (folder/"layout.log").open("w") as log:
            result = subprocess.run(["bash",SCRIPTS/"layout.sh",board,folder,str(seed)],
                                    env=env,stdout=log,stderr=subprocess.STDOUT)
        record = dict(layout_returncode=result.returncode,wall_s=time.monotonic()-start,budget=budget)
        if not result.returncode:
            record.update(score(folder))
        (folder/"score19b.json").write_text(json.dumps(record,indent=2))


def rescore(folder, recipe):
    """Rebind operating facts and repeat physics without changing the routed board."""
    host = folder.name.split("-")[0]
    board = folder/(host+".kicad_pcb")
    intent = board.with_suffix(".haslam_intent.json")
    dest = folder/"eval"
    doc = json.loads(intent.read_text())
    source = json.loads(recipe.read_text())["parts"]["U1"]["ref"]
    from haslam.circuit.brief import build
    from haslam.board.kicad_file import load
    cells = doc["facts"]["cells"]
    short = "cell:buck:"+source
    ids = [s["id"] for s in build(load(board),facts=False)["structures"]
           if s["id"]==short or s["id"].startswith(short+":")]
    key, = ids
    if key!=short and short in cells:
        cells[key] = cells.pop(short)
    if key not in cells:
        raise ValueError(key)
    intent.write_text(json.dumps(doc,indent=1))
    for name,cmd in [("excite",["haslam.excite.evaluate",board,"--cell-pitch","0.125"]),
                     ("status",["haslam.intent","status",dest/"excite.json","--detailed"])]:
        with (dest/(name+"19b.log")).open("w") as log:
            subprocess.run([PY,"-u","-m",*cmd,"--intent",intent,"-o",dest/(name+".json")],
                           check=True,stdout=log,stderr=subprocess.STDOUT)
    row = score(folder)
    (folder/"score19b.json").write_text(json.dumps(row,indent=2))
    print(folder.name,row.get("status"),row.get("feed_uW"),row.get("retained"),flush=True)


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("--budget",type=int,default=100)
    p.add_argument("--seeds",type=int,nargs="+",default=[47,53])
    a = p.parse_args()
    root = a.root.resolve()
    root.mkdir(parents=True)
    for name in ("edge","split"):
        board = prepare(root/name)
        for seed in a.seeds:
            compare(board,root,seed,a.budget)
