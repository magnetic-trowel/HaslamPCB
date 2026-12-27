# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Show only eligible deliveries available at the paired router CPU cutoff."""
import csv,sys
from pathlib import Path
from render19n15 import panels,read,compromise
from haslam.stage.population import save


def render(base,out,board,arms=("m17","m18")):
    with (out/"campaign.csv").open() as file:
        rows=list(csv.DictReader(file))
    winners=[]
    front=read(out/"results.json")["audit"][board]["matched"]["within_route_cpu"]
    for arm in arms:
        label="M19n."+arm[1:]
        choices={}
        for row in rows:
            if (row["board"]!=board or row["arm"]!=arm or row["eligible"]!="True" or
                    row["within_route_cpu"]!="True"):
                continue
            key=row["run"]+"-"+row["tag"]
            choices[key]=read(out/(key+".axes.json"))[-1]
        if choices:
            winner=compromise({k:v for k,v in choices.items() if k in front} or choices)
            winners.append((out/winner,label+"   /   "+" ".join(winner.split("-")[2:])))
            if arm=="m19":
                low=min(choices,key=lambda k:(choices[k]["loss.copper"],k))
                if low!=winner and low in front and choices[low]["loss.copper"]<choices[winner]["loss.copper"]:
                    winners.append((out/low,label+"   /   "+" ".join(low.split("-")[2:])+"   /   lower loss"))
    if not winners:
        return []
    return panels(base,out,board,winners)


if __name__=="__main__":
    base,out=map(Path,sys.argv[1:])
    save(out/"winners.json",{n:render(base,out,n) for n in read(out/"results.json")["audit"]})
