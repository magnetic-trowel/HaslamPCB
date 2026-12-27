# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Render one compromise per arm. Keep projections and uncertainty separate."""
from pathlib import Path
import sys
from render19n15 import compromise, read, panels
from haslam.stage.population import save


def render(base,out,n):
    tags=[]
    rank=read(base/n/"rank.json")
    tags.append((base/n/rank["balanced"],"Archived balanced"))
    for arm,label in (("old","M19n.15"),("new","M19n.16")):
        choices={f.name.split(".")[0]:read(f)[-1] for f in out.glob(arm+"-"+n+"-*.axes.json")}
        if choices:
            k=compromise(choices)
            tags.append((out/k,label+"   /   "+" ".join(k.split("-")[2:])))
    if len(tags)==1:
        return []
    candidates={f.name.split(".")[0]:read(f)[-1] for f in out.glob("new-"+n+"-*.axes.json")}
    if candidates:
        best=min(candidates,key=lambda t:candidates[t]["loss.copper"])
        projected=read(out/"results.json")["audit"][n]["projected_after"]
        if best in projected and not any(p.name==best for p,_ in tags):
            tags.append((out/best,"M19n.16   /   lowest copper loss"))
    return panels(base,out,n,tags)


if __name__=="__main__":
    base,out=map(Path,sys.argv[1:])
    save(out/"winners.json",{n:render(base,out,n) for n in ("buck5","buck6","boost5")})
