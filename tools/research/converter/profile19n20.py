# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Isolate the incremental proposal, preflight and scoring cost from full route time."""
from pathlib import Path
import sys
import shutil
import time
import json
from campaign19n20 import cpu
from haslam.stage import shared,population


def profile(base,arm,board,seed,repeat):
    src=base/"sources"/board
    root=base/"profile"/f"{arm}-{board}-{repeat}"
    root.mkdir(exist_ok=False,parents=True)
    key=(src/"parent").read_text().strip()
    for f in ("in.kicad_pcb","plane.kicad_pcb","dispatch.json"):
        shutil.copyfile(src/f,root/f)
    shutil.copytree(src/key,root/key)
    parent=json.loads((root/key/"fitness.json").read_text())
    start=time.monotonic()
    t0=cpu()
    child=shared.local(root,"trial",parent,seed,75,growth=True)
    t1=cpu()
    if not child:
        raise RuntimeError("no local child")
    scored=population.evaluate_member(root,"trial")
    t2=cpu()
    row=dict(arm=arm,board=board,seed=seed,repeat=repeat,parent=parent["output"],
             output=child["output"],attempts=child["local"]["attempts"],
             local_cpu=t1-t0,score_cpu=t2-t1,cpu=t2-t0,wall=time.monotonic()-start,
             clean=shared.clean(scored),axes=scored.get("axes"))
    population.save(root.with_suffix(".timing.json"),row)
    print(board,arm,repeat,round(t2-t0,2),row["clean"],flush=True)


if __name__=="__main__":
    profile(Path.cwd(),sys.argv[1],sys.argv[2],int(sys.argv[3]),int(sys.argv[4]))
