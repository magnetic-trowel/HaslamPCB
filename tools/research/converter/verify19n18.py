# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Fresh mesh ladder, full vertical control, host convergence and exact cache replay."""
from pathlib import Path
import json,sys,time
from haslam.stage import convergence,population,polygon
from operators19n15 import inputs,paired
from verify19n17 import probe


def audit(f):
    board,fills=inputs(f,f.parent)
    p=f.with_suffix(".kicad_pcb")
    levels=[polygon.extract(board,fills,h) for h in convergence.SPANS]
    population.save(f.with_suffix(".levels.json"),levels)
    population.save(f.with_suffix(".verified.json"),convergence.interval(levels))
    population.save(f.with_suffix(".paired.json"),paired(f,f.parent))
    probe(f)
    def fetch(h):
        return levels[convergence.SPANS.index(h)]
    def miss(h):
        raise AssertionError(f"missing replay level {h}")
    convergence.ladder(f.parent,p,fills,fetch)
    start=time.perf_counter()
    replay,hits=convergence.ladder(f.parent,p,fills,miss)
    # A concurrent or prior cold solve can have published the same physical
    # result with different timings. Check every physical field exactly.
    def physical(rows):
        return [{k:v for k,v in r.items() if k not in ("seconds","setup")} for r in rows]
    if physical(replay)!=physical(levels) or tuple(hits)!=convergence.SPANS:
        raise ValueError("changed mesh replay")
    population.save(f.with_suffix(".reuse.json"),dict(seconds=time.perf_counter()-start,
                    cold=sum(v["seconds"] for v in levels)))


def summarize(folder,arm="m18"):
    from itertools import combinations
    from statistics import median
    from compare19n16 import AXES,read
    rows={f.name.split(".")[0]:read(f) for f in folder.glob(arm+"-*.probe.json")}
    if not rows or set(rows)!={f.name.split(".")[0] for f in folder.glob(arm+"-*.axes.json")}:
        raise ValueError("incomplete probe set")
    def results(ext):
        return [read(folder/(k+"."+ext+".json")) for k in rows]
    def front(level):
        points={k:tuple(r["values"][a][level] for a in AXES) for k,r in rows.items()}
        return sorted(k for k,a in points.items() if not any(k.split("-")[1]==j.split("-")[1]
                      and all(x<=y for x,y in zip(b,a)) and b!=a for j,b in points.items()))
    stats={}
    for a in AXES:
        series={k:r["values"][a] for k,r in rows.items()}
        checks=[r["diagnostics"][a] for r in rows.values()]
        pairs=[(x[1]-y[1])*(x[-1]-y[-1]) for (i,x),(j,y) in combinations(series.items(),2)
               if i.split("-")[1]==j.split("-")[1]]
        stats[a]=dict(held=sum(x["held_out"] for x in checks),
            contracted=sum(x["trend"]=="contracting" for x in checks),
            median_relative_change=median(abs(v[1]-v[-1])/v[-1] for v in series.values() if v[-1]),
            reversed=sum(x<0 for x in pairs),agree=sum(x>0 for x in pairs),ties=pairs.count(0))
    population.save(folder/"convergence.json",dict(eligible=len(rows),axes=stats,
        front_024=front(1),front_014=front(-1),held=sum(r["held_out"] for r in results("verified")),
        maximum_error=max(r["error"] for r in results("paired")),
        median_replay_s=median(r["seconds"] for r in results("reuse"))))


if __name__=="__main__":
    if sys.argv[1]=="--summary":
        summarize(Path(sys.argv[2]))
    else:
        for item in sys.argv[1:]:
            audit(Path(item))
