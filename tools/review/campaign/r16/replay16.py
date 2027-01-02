# SPDX-License-Identifier: GPL-3.0-or-later
"""Replay exact placement requests from R16 using a self-contained offline release."""
import argparse
from pathlib import Path
import os
import subprocess
import sys

from results16 import BOARDS, SEEDS, read, write, forecast


def replay(root,cli,out):
    out.mkdir(parents=True,exist_ok=True)
    records=[]
    for b in BOARDS:
        for seed in SEEDS:
            ticket=f"{b}-{seed}"
            folder=root/"runner"/"runs"/ticket/"capacity"
            timing=out/(ticket+".time")
            report=out/(ticket+".json")
            if not report.exists():
                tmp=report.with_suffix(".pending")
                with tmp.open("xb") as f:
                    subprocess.run(["/usr/bin/time","-f","%e %M","-o",timing,
                        sys.executable,"-I",cli,"start.kicad_pcb","--layout","request.json",
                        "--checks","checks.json","--loads","loads.json"],cwd=folder,
                        env=dict(os.environ,PATH="/nonexistent"),stdout=f,check=True)
                tmp.rename(report)
            fresh=read(report)
            frozen=read(folder/"layout.json")
            if fresh["inputs"]!=frozen["inputs"] or fresh["solver_version"]!="0.14.1":
                raise ValueError("changed placements or stale version")
            plan=frozen["placement"]
            pair=plan["exit_plan"]["route_order"][:2]
            elapsed,rss=timing.read_text().strip().split()
            for mode,trial in (("frozen",plan),("retry",fresh["placement"])):
                entries={v["id"]:v for v in trial["alternatives"]}
                if any(entries[k]["place"]!=next(v["place"] for v in plan["alternatives"]
                        if v["id"]==k) for k in pair):
                    raise ValueError("different physical candidate")
                samples=[[v["nH"] for v in entries[k]["routing"]["preview"]["ports"].get("transient",[])] for k in pair]
                records.append(dict(board=b,seed=seed,mode=mode,original=pair[0],alternative=pair[1],
                    same_proposal=trial["exit_plan"]["route_order"][:2]==pair,
                    complete=all(len(a)==2 for a in samples),direction=forecast(*samples),
                    seconds=elapsed if mode=="retry" else "",peak_kib=rss if mode=="retry" else ""))
            print(ticket,records[-2]["direction"],records[-1]["direction"],elapsed,flush=True)
    write(out/"retry.csv",records)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    for name in ("root","cli","out"):
        p.add_argument(name,type=Path)
    replay(**{k:v.resolve() for k,v in vars(p.parse_args()).items()})
