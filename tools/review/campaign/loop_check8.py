# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Check the control1-local bypass resistance on the exact R8 finite-ring copies."""
import argparse
import math
from pathlib import Path
import time

import fv8
from annulus_verify8 import finite_sheets
from haslam.review import __version__, dc, loops
from sense8 import digest, direction, read, require, write


DRIVE = [["VDD_RAW","C2.1","U$1.1"], ["VSS","U$1.2","C2.2"]]
BOARDS = {
    "input":"b5d4aacb2e14ddc6d30f62b6be8bf5f8180ccacaf9784d1368065c748ad4c200",
    "trial-02":"9c7e4bc5478fe76d53919da662f33c7dfce2221398e740d162349e02ee382a45",
}
AXIS = "drive_resistance_ohm/bypass"
PITCHES = (.085,.065,.050)


def inputs(where):
    folder = where/"trials"
    manifest,source = read(folder/"portfolio.json"),read(folder/"comparison.json")
    require(manifest["checks"]["loops"]["bypass"]=={"drive":DRIVE}
            and manifest["pitch_mm"]==.5 and not source["unresolved"], "different loop")
    for name,expected in BOARDS.items():
        path = folder/name/"board.kicad_pcb"
        record = source["records"][name]
        require(manifest["boards"][name]==name+"/board.kicad_pcb" and not record["issues"]
                and expected==digest(path)==record["board_sha256"], "mismatched native file")
        snap = dc.Snapshot(path)
        require(snap.saved.board_sha256==expected and not snap.warnings and not snap.connectivity["split_nets"]
                and not snap.connectivity["possible_shorts"], "incomplete copper")
        yield name,snap,record["samples"][AXIS]


def cartesian(snap, finite=True):
    models = {}
    for net,a,b in DRIVE:
        drive = {a:1.,b:-1.}
        sheets,links = fv8.net_model(snap.saved,snap.board,net,drive)
        if finite:
            sheets = finite_sheets(sheets,snap.board,net)
        models[net] = (sheets,drive,links)
    rows = []
    for h in PITCHES:
        for origin in fv8.PHASES:
            legs = {}
            for net,(sheets,drive,links) in models.items():
                result = fv8.solve(sheets,drive,h,phase=origin,links=links)
                require(math.isclose(result["loss_W"],result["drop_V"],rel_tol=1e-7),
                        "unit-current resistance mismatch")
                legs[net] = result
            # One ampere in each leg. The external component links are ideal.
            rows.append(dict(pitch_mm=h,phase=origin,legs=legs,
                             resistance_ohm=math.fsum(v["loss_W"] for v in legs.values())))
            print(h,origin,rows[-1]["resistance_ohm"]*1e6,flush=True)
    return rows


def triangulated(snap, reference):
    rows = []
    seen = set()
    for i,h in enumerate((.5,.25,.125,.0625,.03125)):
        result = loops.analyze(snap,{"bypass":{"drive":DRIVE}},pitch=h)["bypass"]
        require("error" not in result and not result.get("unverified_links"),"invalid bypass path")
        value = result["drive_resistance_ohm"]
        if i<2:
            require(math.isclose(value,reference[i],rel_tol=1e-8), "different archived excitation")
        legs = {v["net"]:v for v in result["drive"]["legs"]}
        repeated = [net for net,leg in legs.items() if leg["mesh_sha256"] in seen]
        seen.update(v["mesh_sha256"] for v in legs.values())
        rows.append(dict(pitch_mm=h,legs=legs,resistance_ohm=value,repeated=repeated))
    return rows


def compare(results):
    a,b = (results[n] for n in BOARDS)
    def total(rows):
        return [r["resistance_ohm"] for r in rows]
    def grid(rows):
        return [(r["pitch_mm"],tuple(r.get("phase",()))) for r in rows]
    require(grid(a)==grid(b) and len(a)==len(set(grid(a))), "unmatched grids")
    x,y = total(a),total(b)
    values = dict(direction=direction(x,y),
                  ranges_ohm={n:[min(total(v)),max(total(v))] for n,v in results.items()},
                  paired_delta_ohm=[v-u for u,v in zip(x,y,strict=True)])
    if "phase" in a[0]:
        require(grid(a)==[(h,phase) for h in PITCHES for phase in fv8.PHASES], "incomplete grid")
        levels = []
        for h in PITCHES:
            pair = {n:[r for r in rows if r["pitch_mm"]==h] for n,rows in results.items()}
            means = {n:math.fsum(total(v))/len(v) for n,v in pair.items()}
            spread = {n:max(total(v))-min(total(v)) for n,v in pair.items()}
            legs = {n:{net:math.fsum(r["legs"][net]["loss_W"] for r in v)/len(v)
                       for net,_,_ in DRIVE} for n,v in pair.items()}
            levels.append(dict(pitch_mm=h,mean_ohm=means,origin_span_ohm=spread,legs_ohm=legs,
                               delta_ohm=means["trial-02"]-means["input"],
                               change_pct=100*(means["trial-02"]/means["input"]-1)))
        values.update(levels=levels,worst_residual=max(leg[k] for r in a+b for leg in r["legs"].values()
                                                      for k in ("energy_relative","kcl_relative")))
    else:
        values.update(initial=direction(x[:2],y[:2]),refined=direction(x[1:3],y[1:3]),
                      all_three=direction(x[:3],y[:3]))
    return values


def run(where, out, method):
    out.mkdir(parents=True)
    start,cpu = time.perf_counter(),time.process_time()
    results = {}
    for name,snap,reference in inputs(where):
        print(name,flush=True)
        rows = (triangulated(snap,reference) if method=="fem" else cartesian(snap,finite=method=="fv"))
        results[name] = rows
        write(out/(name+".json"),dict(board_sha256=BOARDS[name],drive=DRIVE,rows=rows))
    summary = dict(method=method,version=__version__,wall_s=time.perf_counter()-start,
                   cpu_s=time.process_time()-cpu,fv_sha256=digest(Path(fv8.__file__)),
                   dc_sha256=digest(Path(dc.__file__)),comparison=compare(results))
    write(out/"summary.json",summary)
    return summary


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("method",choices=("fv","fem","ideal"))
    parser.add_argument("where",type=Path,help="R8 host8-rings/control1-local folder")
    parser.add_argument("out",type=Path)
    args = parser.parse_args()
    print(run(args.where,args.out,args.method))
