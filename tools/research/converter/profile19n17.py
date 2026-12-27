# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Profile actual proposal geometry with and without capacity probes."""
import cProfile,sys,json,time
from pathlib import Path
from statistics import median
from unittest.mock import patch
import numpy as np
from haslam.stage import pathways,dispatch,population


def sample(root):
    src=dispatch.load(root/"in.kicad_pcb")
    cell=next(c for c in json.loads((root/"dispatch.json").read_text())["cells"] if c.get("offers"))
    parent=json.loads((root/"p0/proposal.json").read_text())["parent"]
    hint=json.loads((root/parent/"feedback.json").read_text())[cell["cell"]]
    module=json.loads(next((root/"p0/offers").glob("*.module.json")).read_text())
    costs=[[],[]]
    answers=[]
    for flag in (False,True,True,False,False,True):
        start=time.process_time()
        poses=pathways.proposals(src,module,cell,avoid=hint["links"],capacity=flag)
        costs[flag].append(time.process_time()-start)
        answers.append(poses)
    assert answers[0]==answers[3]==answers[4] and answers[1]==answers[2]==answers[5]
    return dict(times=list(map(median,costs)),poses=answers[:2],links=len(hint["links"]))


def replay(root):
    def baseline(sp,at,pts,score):
        return np.argsort(score,kind="stable")
    with patch.object(pathways,"feasible_order",baseline):
        raw=sample(root)
    filtered=sample(root)
    if raw["poses"]!=filtered["poses"]:
        raise ValueError("rejection changed a proposal")
    return raw,filtered


if __name__=="__main__":
    root=Path(sys.argv[1])
    if "--replay" in sys.argv:
        results={d.name:replay(d) for d in sorted(root.glob("m17-*-2017")) if d.is_dir()}
        population.save(root/"speed.json",results)
        sys.exit(0)
    with cProfile.Profile() as p:
        results={d.name:sample(d) for d in sorted(root.glob("m17-*-2017")) if d.is_dir()}
    p.dump_stats(str(root/"channel.prof"))
    population.save(root/"channel.json",results)
    for k,v in results.items():
        print(k,v["times"],v["links"],v["poses"][0]!=v["poses"][1])
