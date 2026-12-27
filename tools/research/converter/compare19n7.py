# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Reopen a routed population, its human board and a frozen prior result.

Usage: python compare19n7.py POPULATION HUMAN PRIOR OUTPUT
"""
from pathlib import Path
import argparse
import json

from haslam.board.kicad_file import load
from haslam.stage import mechanics,population
from compare19n6 import comparison,verify
from verify19n5 import inspect_geometry


def paired(root,human,prior,output):
    source=load(human)
    anchors=mechanics.interfaces(source)
    output.mkdir(parents=True,exist_ok=False)
    state=json.loads((root/"population.json").read_text())
    paths={"human":human,"prior":prior}
    evidence={}
    for row in state["members"]:
        if not row.get("retained") or not row.get("output"):
            continue
        tag=row["tag"]
        folder=root/tag
        board=folder/"out.kicad_pcb"
        if population.dispatch.digest(board)!=row["output"]:
            raise ValueError("stale candidate "+tag)
        witnesses=[]
        for file in row["selected"].values():
            m=json.loads((folder/"offers"/file).read_text())
            witnesses.append(inspect_geometry(m,board))
        if not witnesses:
            raise ValueError("missing specialist witness")
        paths[tag]=board
        evidence[tag]=witnesses
    result=dict(evidence=evidence,comparisons={})
    for pitch in (.32,.24):
        measured={tag:verify(source,path,anchors,output/f"{tag}-{pitch}.json",pitch)
                  for tag,path in paths.items()}
        report={}
        candidates=[]
        for tag,row in measured.items():
            reports={ref:comparison(row,measured[ref]) for ref in ("human","prior")}
            if not all(r["matched"] for r in reports.values()):
                raise ValueError("incomparable operating conditions or geometry contract "+tag)
            report[tag]=reports
            if tag in evidence and row["verified"]:
                axes=population.objectives(dict(cells=row["loops"],observations=row["observations"]))
                candidates.append(dict(tag=tag,axes=axes,errors=sum(row["errors"].values()),
                    opens=row["opens"],retained=True,mechanical=dict(clear=row["feasible_2d"])))
        best=population.representative(candidates)
        result["comparisons"][str(pitch)]=dict(data=report,front=[r["tag"] for r in population.archive(candidates)],
            representative=best["tag"] if best else None,clean=bool(best and not best["errors"]))
    population.save(output/"summary.json",result)
    return result


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("root","human","prior","output"):
        parser.add_argument(name,type=Path)
    args=parser.parse_args()
    print(json.dumps({k:v["representative"] for k,v in paired(**vars(args))["comparisons"].items()}))
