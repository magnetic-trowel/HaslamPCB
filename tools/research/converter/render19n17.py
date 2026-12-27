# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Display a compromise from each arm against the archived incumbent."""
from pathlib import Path
import sys,csv
from render19n15 import compromise,read,panels
from haslam.stage.population import save


def render(base,out,board):
    rank=read(base/board/"rank.json")
    tags=[(base/board/rank["balanced"],"Archived balanced")]
    with (out/"campaign.csv").open() as file:
        rows=list(csv.DictReader(file))
    for arm,label in (("old","M19n.15"),("new","M19n.16"),("m17","M19n.17")):
        choices={}
        for r in rows:
            if r["arm"]!=arm or r["board"]!=board or r["eligible"]!="True":
                continue
            tag=r["run"]+"-"+r["tag"]
            choices[tag]=read(out/(tag+".axes.json"))[-1]
        if choices:
            k=compromise(choices)
            tags.append((out/k,label+"   /   "+" ".join(k.split("-")[2:])))
    if len(tags)==1:
        return []
    return panels(base,out,board,tags)


if __name__=="__main__":
    base,out=map(Path,sys.argv[1:])
    save(out/"winners.json",{n:render(base,out,n) for n in ("buck5","buck6","boost5")})
