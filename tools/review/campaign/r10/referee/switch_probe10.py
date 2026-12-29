# SPDX-License-Identifier: GPL-3.0-or-later
"""Time-step and matrix solver sensitivity on the sealed switching-cell fixtures."""
from argparse import ArgumentParser
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
from pathlib import Path
import os
import shutil
import time
from unittest.mock import patch

import lock10 as lock
import run10
import sim10


def once(test,divisor=1,klu=True):
    """Make one waveform the source for *all* measurements, never rerun .tran."""
    if test.kind!="cell" or type(divisor) is not int or divisor<1:
        raise ValueError("expected a cell and a positive integer refinement")
    t=deepcopy(test)
    rows=[v for v in t.lines if v.startswith(".meas tran ")]
    names=["v_far","vsw_max","vsw_min"]
    probes=rows
    window=" from={8/F_SIM} to={12/F_SIM}"
    if not rows:
        # Current generated benches already measure everything in .control.
        from haslam.sim.ngspice import CELL_TRANSIENT
        if (CELL_TRANSIENT not in t.lines or t.lines.count("run")!=1
                or t.lines.count("quit")!=1 or "echo haslam_cell_complete" not in t.lines):
            raise ValueError("unsupported single transient")
        probes=[v for v in t.lines if v.startswith("meas tran ") and v.split()[2] in names]
        window=" from=$&haslam_t0 to=$&haslam_t1"
    if sorted(v.split()[2] for v in probes)!=names or any(
            not v.endswith(window) for v in probes):
        raise ValueError("unsupported measurement window")
    t.lines=[v for v in t.lines if v not in rows]
    trav=t.lines.index(".tran {min(T_SW/20,2.5e-10)} {12/F_SIM}")
    if divisor>1:
        t.lines[trav]=f".tran {{min(T_SW/20,2.5e-10)/{divisor}}} {{12/F_SIM}}"
    if klu:
        t.lines.insert(0,".option klu")
    where=t.lines.index("let haslam_t0 = haslam_t1*8/12")+1
    t.lines[where:where]=[v[1:].split(" from=")[0]+" from=$&haslam_t0 to=$&haslam_t1" for v in rows]
    if rows:
        t.lines.insert(t.lines.index(".endc"),"quit")
    if sorted(t.meas_names())!=sorted(test.meas_names()):
        raise ValueError("different probe list")
    return t


def worker(args):
    p,job,data,out,divisor,klu,stamp,corner=args
    run10.independent()
    from haslam.sim.evaluate import evaluate
    st=time.perf_counter()
    nat=run10.read_cached(p/job,stamp["native"],job,"native")
    if not nat["strict"]:
        return job,dict(hold="not_eligible")
    _,b,fills=run10.native_sources(p/job,nat)
    wd=out/job
    ctx,tests,notes=sim10.circuits(data,b,fills,wd,corner=corner)
    deck,=[once(t,divisor,klu) for t in tests if t.kind=="cell"]
    key=lock.digest([job,stamp,deck.lines,notes["test_sha256"],nat["saved_sha256"]])
    file=wd/"sample.json"
    if file.exists():
        r=lock.read(file)
        if (r["key"]!=key or lock.digest(r["result"])!=r["sha256"]
                or lock.sha(wd/"evaluation.json")!=r["result"]["report"]):
            raise ValueError("incompatible sample")
        return job,r["result"]
    # Force the selected solver on the deck, without host auto-selection.
    with patch.dict(os.environ,{"HASLAM_SIM_KLU":"0"}):
        result=evaluate([deck],ctx,jobs=1,timeout=1200)
    row,=result["tests"]
    signal=sim10.audit_measurements(row)
    logs=list(wd.glob("*/ngspice.log"))
    logs_ok=len(logs)==2
    receipts={}
    for log in logs:
        text=log.read_text()
        if (("Using KLU" in text)!=klu or text.count("Doing analysis at TEMP")!=1 or
            any(s in text.lower() for s in ("simulation(s) aborted","timestep too small","singular matrix"))):
            logs_ok=False
        receipts[log.parent.name]=dict(log=lock.sha(log),deck=lock.sha(log.with_name("deck.cir")))
    if not logs_ok:
        signal=dict(kind="cell",hold="log",values={})
    lock.write(wd/"evaluation.json",result)
    record=dict(signal=signal,report=lock.sha(wd/"evaluation.json"),receipts=receipts,
                bench=notes["test_sha256"],saved=nat["saved_sha256"],elapsed_s=time.perf_counter()-st)
    lock.write(file,dict(key=key,result=record,sha256=lock.digest(record)))
    print(job[:8],data.name,signal["hold"],round(record["elapsed_s"],2),flush=True)
    return job,record


def main():
    run10.independent()
    ap=ArgumentParser(description=__doc__)
    for name in ("root","data","out"):
        ap.add_argument(name,type=Path)
    ap.add_argument("--manifest",required=True)
    ap.add_argument("--arms",nargs="+",required=True)
    ap.add_argument("--workers",type=int,default=2)
    ap.add_argument("--divisor",type=int,default=1)
    ap.add_argument("--sparse",action="store_true")
    ap.add_argument("--corner",default="nominal")
    a=ap.parse_args()
    m=lock.read(a.root/"manifest.json")
    if lock.digest(m["rows"])!=a.manifest or m["manifest_sha256"]!=a.manifest:
        raise ValueError("changed fixture set")
    jobs=sim10.selection(m,a.data,a.arms)
    stamp=dict(source=lock.sha(__file__),sim=lock.sha(sim10.__file__),
               ngspice=lock.sha(shutil.which("ngspice")),native=run10.fingerprint("native"),
               divisor=a.divisor,klu=not a.sparse,corner=a.corner)
    cases=[(a.root,k,a.data/b,a.out,a.divisor,not a.sparse,stamp,a.corner)
           for k,b in sorted(jobs.items()) if (a.data/b/"operating.json").exists()]
    if not cases:
        raise ValueError("no supported converter workload")
    with ProcessPoolExecutor(max_workers=a.workers) as ex:
        results=dict(ex.map(worker,cases))
    lock.write(a.out/"steps.json",dict(jobs=results,source=stamp,manifest=a.manifest))
    print(len(results),sum(row.get("signal",{}).get("hold","absent") is None
                           for row in results.values()),"supported")


if __name__=="__main__":
    main()
