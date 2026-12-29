# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Post-selection circuit diagnostics. Never used to rank or to fill a missing field result.

Use only the benchmark's sealed, trusted fixture set. No model-supplied decks,
simulation cards or libraries. The full workflow requires ngspice on PATH.
"""
from __future__ import annotations

from argparse import ArgumentParser
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
from pathlib import Path
from math import isfinite, fsum, isclose
import re
import shutil
import time

import lock10 as lock
import run10


def positive(x):
    if type(x) not in (float,int) or not isfinite(x) or x <= 0:
        raise ValueError("missing positive finite operating value")
    return x


def copper(loads, design):
    """Impose each balanced current vector, observe sum(V * I) on each net.

    A high resistance fixes the gauge of floating conductors. Pairwise
    voltage differences eliminate that gauge. Passives are excluded from
    this isolated copper experiment. Their DC transfers are already specified
    by the terminal currents. The automatic signal and cell tests keep them.
    """
    from haslam.sim.testbench import Test
    if not loads:
        raise ValueError("empty workload")
    t=Test("prescribed_dc",kind="prescribed_dc",nets=sorted(loads),extract="power",
           exclude=sorted({p.ref for p in design.parts}))
    t.lines=["Vaxis haslam_axis 0 0"]
    for i,n in enumerate(t.nets):
        currents=loads[n]
        if not currents or any(type(v) not in (int,float) or not isfinite(v)
                               for v in currents.values()):
            raise ValueError("non-numeric or missing terminal loads")
        if not any(currents.values()) or abs(fsum(currents.values()))>1e-12*fsum(map(abs,currents.values())):
            raise ValueError("unbalanced terminal vector")
        # Avoid subtracting the largest term twice. Inject every other
        # current between the reference pad and its own local contact.
        ref=max(sorted(currents),key=lambda k:abs(currents[k]))
        for key in currents:
            if (not re.fullmatch(r"[A-Za-z0-9_+.-]+",key)
                    or design.pin_net.get("pin:"+key)!=n):
                raise ValueError("unsupported terminal or wrong rail")
        t.lines.append(f"Ranchor{i} <{ref}> 0 1e6")
        terms=[]
        for j,key in enumerate(sorted(currents)):
            if key==ref or currents[key]==0:
                continue
            amp=format(currents[key],".15g")
            t.lines.append(f"Iport{i}_{j} <{ref}> <{key}> DC {amp}")
            terms.append(f"({amp})*(v(<{key}>)-v(<{ref}>))")
        name=f"cu{i}"
        t.info.append(name)
        t.lines.extend([f"B{name} n{name} 0 V="+"+".join(terms),
                        f".meas dc {name} FIND v(n{name}) AT=1"])
    t.lines.append(".dc Vaxis 0 2 1")
    return t


def supported_point(brief,op,switching,name):
    """Bind a single declared endpoint, never infer voltage from a net label."""
    topology=op["topology"]
    if topology not in ("buck","boost"):
        raise ValueError("no validated cell stand-in")
    sw=op["switch"]
    if len({op['vin'],op['vout'],op['ground'],sw})!=4:
        raise ValueError("ambiguous rails")
    node=switching["nodes"][sw]
    corner,=[v for v in node["corners"] if v["name"]==name]
    freq=positive(corner["frequency_Hz"])
    edge=positive(corner["rise_s"])
    amp=positive(corner["current_A"])
    duty=positive(corner["duty"])
    if not isclose(edge, positive(corner["fall_s"]),rel_tol=1e-12):
        raise ValueError("stand-in needs equal edge times")
    if not 0<duty<1 or duty/freq<=2*max(5e-9,2*edge) or (1-duty)/freq<=2*edge:
        raise ValueError("edge or dead time does not fit a pulse")
    if freq<3e5:
        raise ValueError("cell stand-in would silently change the switching period")
    for key,value in (("vin","V_in_V"),("vout","V_out_V")):
        rail=brief["nets"][op[key]]
        rail["volts"]=positive(op[value])
        rail.pop("volts_assumed",None)
    match,=[s for s in brief["structures"] if s.get("id")==f"cell:{topology}:"+op["controller"]
            and sw in (s.get("sw_nets") or [s.get("sw")])]
    if (match.get("gnd")!=op["ground"] or match.get("rail")!=op["vin" if topology=="buck" else "vout"]
            or not isclose(corner["swing_V"],brief["nets"][match["rail"]]["volts"],rel_tol=1e-10)):
        raise ValueError("switching roles and reference disagree")
    match["excite"].update(I=amp,t_sw_ns=edge*1e9,f_sw_Hz=freq,
                           basis=["sealed comparison fixture"],assumed={})
    return match["id"],duty


def pin_point(test, duty=None, refine=False):
    """Use the requested value, without applying additional heuristic corners."""
    t=deepcopy(test)
    t.params={}
    if duty is not None:
        i=t.lines.index(".param D=0.5")
        t.lines[i]=f".param D={duty:.15g}"
    if refine:
        line,=[v for v in t.lines if v.startswith(".tran ")]
        if "{min(T_SW/20,2.5e-10)}" not in line:
            raise ValueError("unknown step control")
        t.lines[t.lines.index(line)]=line.replace("{min(T_SW/20,2.5e-10)}","{min(T_SW/40,1.25e-10)}")
    return t

def circuits(folder, b, fills, work, *, corner="nominal", refine=False):
    """Keep the same testbench and pin identities across a whole fixture."""
    run10.independent()
    from haslam.circuit.brief import build
    from haslam.sim import autotb, design
    from haslam.sim.cli import load_board
    from haslam.sim.evaluate import Context
    from haslam.route.critical_recheck import RoutedBoard

    files=lock.fixture(folder)
    source=load_board(files["source.kicad_pcb"])
    for board in (source,b):
        if any(re.search(r"[\r\n\x00]", token)
               for token in [*board.nets,*[fp.ref for fp in board.footprints]]):
            raise ValueError("invalid CAD label")
    br=build(source)
    orig=design.build(source,br)
    actual=design.build(b,br)
    if actual.pin_net!=orig.pin_net:
        raise ValueError("test circuit pin map changed")
    report=dict(auto_without_facts=Counter(t.kind for t in autotb.generate(source,br,orig)
                                          if t.unknown),drive="none")
    cell,duty=None,None
    if "operating.json" in files:
        cell,duty=supported_point(br,lock.read(files["operating.json"]),
                                  lock.read(files["switching.json"]),corner)
        report.update(drive="declared",corner=corner,duty=duty)
    loads=lock.read(files["loads.json"])
    tests=[copper(loads,actual)]
    for t in autotb.generate(source,br,orig):
        if t.kind=="cell" and (t.structure!=cell or t.unknown):
            # A prior peak rating does not imply a known switching workload.
            report.setdefault("withheld_cells",[]).append(t.unknown or ["no fixture drive"])
            continue
        if (refine or corner!="nominal") and t.kind!="cell":
            continue
        tests.append(pin_point(t,duty if t.kind=="cell" else None,refine))
    if cell and sum(t.kind=="cell" for t in tests)!=1:
        raise ValueError("declared cell could not be bound")
    if refine or corner!="nominal":
        tests=[t for t in tests if t.kind=="cell"]
    if not tests:
        raise ValueError("no supported test in this mode")
    report["test_sha256"]=lock.digest([[t.id,t.kind,t.nets,t.lines,t.exclude,t.info,t.unknown,
                                       [vars(q) for q in t.requires]] for t in tests])
    rb=RoutedBoard(b,fills=fills,brief=br)
    return Context(b,br,actual,rb=rb,workdir=work),tests,report


def audit_measurements(t):
    """An unevaluated test, stale scalar, or simulator error is never a pass."""
    issue=None
    if t["problems"]:
        issue="ngspice"
    elif t.get("incomplete"):
        issue="incomplete"
    elif t["unknown"]:
        issue="missing_facts"
    values={}
    for name,d in [(k,v) for k,v in t["info"].items()]+[(q["meas"],q) for q in t["requirements"]]:
        vals=[d.get(mode,{}).get("typ") for mode in ("ideal","routed")]
        if any(type(v) not in (float,int) or not isfinite(v) for v in vals):
            issue=issue or "measurement"
            continue
        values[name]=dict(ideal=vals[0],routed=vals[1],delta=vals[1]-vals[0])
    if not values:
        issue=issue or "no_measures"
    if t["kind"]=="prescribed_dc" and not issue:
        if (len(values)!=len(t["nets"]) or any(x["ideal"]!=0 or x["routed"]<0 for x in values.values())):
            issue="port_inconsistency"
        else:
            values["total_W"]=fsum(v["routed"] for v in values.values())
    return dict(kind=t["kind"],hold=issue,values=values if not issue else {})


def experiment(path, job, data, out, *, corner="nominal",refine=False):
    from haslam.sim.evaluate import evaluate
    now=time.perf_counter()
    rec=lock.read(path/job/"native.json")
    native=run10.read_cached(path/job,run10.fingerprint("native"),job,"native")
    if not native["strict"]:
        return dict(hold="not_eligible")
    saved,b,fills=run10.native_sources(path/job,native)
    ctx,tests,notes=circuits(data,b,fills,out,corner=corner,refine=refine)
    result=evaluate(tests,ctx,jobs=1,timeout=900)
    lock.write(out/"evaluation.json",result)
    return dict(board_sha256=lock.sha(saved),native_receipt=rec["sha256"],
                bench=notes,simulation_count=result["simulations"],
                tests=[audit_measurements(t) for t in result["tests"]],
                elapsed_s=time.perf_counter()-now)

def selection(m, data, arms):
    """Replay every chosen record in scope. Share only byte-identical saved boards."""
    seen=set()
    cases={}
    jobs={}
    for row in m["rows"]:
        if row["arm"] not in arms or not row["chosen"]:
            continue
        key=row["board"],row["seed"],row["arm"]
        if key in seen:
            raise ValueError("duplicate decision")
        seen.add(key)
        board=row["board"]
        if not re.fullmatch("[a-zA-Z0-9_-]+",board):
            raise ValueError("invalid fixture id")
        if board not in cases:
            cases[board]=lock.hashes(lock.fixture(data/board))
        if (cases[board]!=row["lock"]["fixture"] or row["case"]!=lock.digest(cases[board])
                or row["job"]!=lock.digest(row["lock"])):
            raise ValueError("altered test input")
        jobs[row["job"]]=board
    if {k[2] for k in seen}!=set(arms):
        raise ValueError("unknown arm")
    return jobs


def _task(args):
    root,job,data,out,corner,refine,stamp=args
    run10.independent()
    dest=out/job
    receipt=dest/"summary.json"
    rec=run10.read_cached(root/job,stamp["native"],job,"native")
    if not rec:
        raise ValueError("missing native result")
    key=lock.digest([stamp,job,lock.sha(root/job/"native.json")])
    if receipt.exists():
        if rec["strict"]:
            run10.native_sources(root/job,rec)
        cache=lock.read(receipt)
        if cache["code"]!=key or lock.digest(cache["result"])!=cache["sha256"]:
            raise ValueError("changed SPICE context")
        return job,cache["result"]
    result=experiment(root,job,data,dest,corner=corner,refine=refine)
    lock.write(receipt,dict(code=key,sha256=lock.digest(result),result=result))
    print(job[:8],data.name,round(result.get("elapsed_s",0),1),
          [(t["kind"],t["hold"]) for t in result.get("tests",[])],flush=True)
    return job,result


def main():
    run10.independent()
    p=ArgumentParser(description=__doc__)
    for k in ("root","data","out"):
        p.add_argument(k,type=Path)
    p.add_argument("--manifest",required=True)
    p.add_argument("--arms",nargs="+",required=True)
    p.add_argument("--workers",default=2,type=int)
    p.add_argument("--corner",default="nominal")
    p.add_argument("--refine",action="store_true")
    a=p.parse_args()
    m=lock.read(a.root/"manifest.json")
    if lock.digest(m["rows"])!=a.manifest or m["manifest_sha256"]!=a.manifest:
        raise ValueError("manifest digest")
    selected=selection(m,a.data,a.arms)
    stamp=dict(ngspice=lock.sha(shutil.which("ngspice")),source=lock.sha(__file__),
               native=run10.fingerprint("native"),corner=a.corner,refine=a.refine)
    chosen=[(a.root,k,a.data/b,a.out,a.corner,a.refine,stamp) for k,b in sorted(selected.items())
            if (not a.refine and a.corner=="nominal") or (a.data/b/"operating.json").exists()]
    if not chosen:
        raise ValueError("no eligible simulations")
    now=time.perf_counter()
    with ProcessPoolExecutor(max_workers=a.workers) as ex:
        results=dict(ex.map(_task,chosen))
    signatures={}
    for k,r in results.items():
        if not r.get("hold"):
            sha=r["bench"]["test_sha256"]
            if signatures.setdefault(selected[k],sha)!=sha:
                raise ValueError("different testbenches within a fixture")
    summary=dict(schema="haslam.review.circuit-check/1",manifest=a.manifest,arms=a.arms,
                 provenance=stamp,jobs=results,seconds=time.perf_counter()-now)
    lock.write(a.out/"circuit-results.json",summary)
    print("complete",len(results),"jobs",sum(r.get("simulation_count",0) for r in results.values()),
          "scheduled",round(summary["seconds"],2),"s")


if __name__=="__main__":
    main()
