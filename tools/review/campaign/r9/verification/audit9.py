# SPDX-License-Identifier: GPL-3.0-or-later
"""Run cold9 over a sealed external manifest. The verifier never selects a design."""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, as_completed
import fcntl
import math
import os
from pathlib import Path
import platform
from time import perf_counter

import numpy
import scipy
import shapely

import cold9
import cold8
import verify


def fv_grid(src, requested):
    """Choose the same two FV pitches for every arm before inspecting its copper.

    The reference outline and layer count bound a fully poured plane pair.
    Include the independent FV raster's origin shift and boundary stencil.
    """
    ref = src / "reference.kicad_pcb"
    if not ref.is_file():
        ref = src / "human.kicad_pcb"
    board = cold8.load(ref)
    x0,y0,x1,y1 = cold8.sh.union_all(board.outline).bounds
    fine = min(requested)
    if not all(cold9.measure9.positive(x) for x in requested):
        raise ValueError("invalid FV pitches")
    layers = len(board.stackup.copper)
    unit = fine
    if not (0 < layers * 36 <= cold9.fv8.MAX_CELLS and x0 < x1 and y0 < y1):
        raise ValueError("missing board outline or infeasible FV budget")
    index = math.floor(1000*unit)
    while (math.ceil((x1-x0)/unit)+5) * (math.ceil((y1-y0)/unit)+5) * layers > cold9.fv8.MAX_CELLS:
        index += 1
        unit = index/1000
    return [round(unit*x/fine,6) for x in requested]


def identity(src, candidate, field, fv, nominal_only=False):
    main = src / "human.kicad_pcb"
    if not main.is_file():
        main = src / "reference.kicad_pcb"
    engine = os.environ.get("HASLAM_R9_BACKEND")
    if not engine:
        raise ValueError("declare the immutable solver tree in HASLAM_R9_BACKEND")
    core = [Path(m.__file__) for m in
            (cold9, cold9.measure9, cold9.matrix9, cold9.rings9, cold8, cold9.fv8, verify)]
    core.extend([Path(cold8.__file__).with_name("cad.py"), Path(__file__)])
    fixture = [main, *cold8.trusted_projects(src).values()] + [src / (item + ".json")
              for item in ("fixed", "checks", "roles", "loads", "operating", "switching")]
    if (src/"observations.json").is_file():
        fixture.append(src/"observations.json")
    artifacts = [candidate] + [candidate.with_suffix(ext) for ext in (".kicad_pro", ".kicad_dru")
                               if candidate.with_suffix(ext).is_file()]
    if candidate.suffix != ".kicad_pcb":
        raise ValueError("expected a saved KiCad board")
    runtime = dict(python=platform.python_version(), numpy=numpy.__version__,
                   scipy=scipy.__version__, shapely=shapely.__version__,
                   geos=shapely.geos_version_string)
    cli = Path(os.environ["HASLAM_KICAD_CLI"])
    if cli.is_file():
        runtime["native_cli_sha256"] = verify.sha(cli)
    return dict(schema=cold9.SCHEMA, board=src.name, engine=engine, field_mm=list(field), fv_mm=list(fv),
                runtime=runtime,
                scope="nominal" if nominal_only else "all",
                verifier={p.name: verify.sha(p) for p in core},
                fixture={p.name: verify.sha(p) for p in fixture},
                files={p.suffix: verify.sha(p) for p in artifacts})


def worker(job):
    src, inp, out, field, fv, nominal_only, key = job
    out.mkdir(parents=True, exist_ok=True)
    with (out / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        path, receipt = out / "evidence.json", out / "receipt.json"
        if key != identity(src, inp, field, fv, nominal_only):
            raise ValueError("changed input after sealing")
        if receipt.exists():
            record = cold8.read(receipt)
            if record["key"] != key or record["evidence_sha256"] != verify.sha(path):
                raise ValueError("changed cache receipt")
            return dict(record, cached=True)
        result = cold9.run(src, inp, out, field=field, fv=fv, nominal_only=nominal_only,
                           shared=out.parent/"measurements"/cold8.digest(key["runtime"]))
        if result["status"] != "done" or identity(src, inp, field, fv, nominal_only) != key:
            raise ValueError("incomplete or changed candidate")
        samples = result.get("measurements", [])
        state = "ready_for_comparison"
        if result.get("skipped"):
            state = "native_rejection"
        elif (result.get("recognition",{}).get("error") or any(s.get("error") for s in samples)
              or any(any(v.endswith("_error") for v in t) for t in result["static"].values())
              or any(not v.get("complete") for k in ("finite_volume","drill_wall")
                     for v in result.get(k,{}).get("nets",{}).values())):
            state = "partial_measurement"
        elif not result["native"]["clean"]:
            state = "geometry_diagnostic"
        record = dict(key=key, evidence_sha256=verify.sha(path), elapsed_s=result["elapsed_s"], state=state,
                      sample_count=len(samples), sample_reuse=sum(s["reused"] for s in samples),
                      sample_failures=[s for s in samples if s.get("error")],
                      cpu_s=result["cpu_s"], peak_worker_KiB=result["peak_worker_KiB"])
        cold8._write(receipt, record)
        return dict(record, cached=False)


def schedule(manifest, cache, out, workers, field=cold9.FIELD, fv=cold9.FV,
             nominal_only=False):
    start = perf_counter()
    rows, jobs = [], {}
    manifest_sha = verify.sha(manifest)
    candidates = cold8.read(manifest)
    if type(candidates) is not list or not candidates:
        raise ValueError("expected a nonempty manifest")
    counts = Counter()
    by_fixture, sources = {}, []
    for entry in sorted(candidates, key=lambda x:not x["chosen"]):
        src, inp = (Path(entry[k]).resolve() for k in ("data", "file"))
        row = {k: entry[k] for k in ("board", "seed", "arm", "chosen")}
        if (row["board"] != src.name or type(row["seed"]) is not int or not isinstance(row["arm"], str)
                or not row["arm"] or type(row["chosen"]) is not bool):
            raise ValueError("invalid sealed arm")
        counts[(row["board"], row["seed"], row["arm"])] += int(row["chosen"])
        if src not in by_fixture:
            by_fixture[src] = fv_grid(src, fv)
        grid = by_fixture[src]
        key = identity(src, inp, field, grid, nominal_only)
        if "pcb_sha256" in entry and entry["pcb_sha256"] != key["files"][".kicad_pcb"]:
            raise ValueError("candidate no longer matches the supplied digest")
        sources.append((src,inp,grid,key))
        code = cold8.digest(key)
        rows.append(dict(row, code=code, pcb_sha256=key["files"][".kicad_pcb"]))
        jobs.setdefault(code, (src, inp, cache / code, field, grid, nominal_only, key))
    if any(v > 1 for v in counts.values()):
        raise ValueError("multiple selected candidates within an arm")
    if out.exists():
        saved = cold8.read(out)
        if saved.get("manifest_sha256") != manifest_sha or saved.get("candidates") != rows:
            raise ValueError("use a new index for changed inputs or audit scope")
    out.parent.mkdir(parents=True, exist_ok=True)
    index = dict(manifest_sha256=manifest_sha, candidates=rows, records={}, workers=workers,
                 scope="nominal" if nominal_only else "all")
    if not out.exists():
        cold8._write(out,index)
    with ProcessPoolExecutor(max_workers=workers, max_tasks_per_child=1) as pool:
        active = {pool.submit(worker, job): code for code, job in jobs.items()}
        for future in as_completed(active):
            code = active[future]
            try:
                result = future.result()
            except Exception as exc:
                result = dict(error=repr(exc))
            index["records"][code] = result
            index["elapsed_s"] = perf_counter() - start
            cold8._write(out, index)
            print(len(index["records"]), "/", len(jobs), code[:8], result.get("error",result.get("state")),
                  round(index["elapsed_s"], 1), flush=True)
    if verify.sha(manifest) != manifest_sha:
        raise ValueError("manifest changed during verification")
    if any(identity(src,p,field,grid,nominal_only)!=key for src,p,grid,key in sources):
        raise ValueError("source or rules changed during verification")
    if any("error" in r for r in index["records"].values()):
        raise ValueError("incomplete verification, see index for failures")
    return index


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("cache", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--field-mm", type=float, nargs="+", default=cold9.FIELD)
    parser.add_argument("--fv-mm", type=float, nargs="+", default=cold9.FV)
    parser.add_argument("--nominal-only", action="store_true")
    args = parser.parse_args()
    schedule(args.manifest, args.cache, args.out, args.workers, args.field_mm, args.fv_mm,
             args.nominal_only)
