# SPDX-License-Identifier: GPL-3.0-or-later
"""Pin inputs before generation. Run staged, resumable assays only after nominations freeze."""
import argparse
import os
from pathlib import Path
from time import perf_counter

# The process pool, not BLAS or a nested FFT pool, owns concurrency.
for key in ("OPENBLAS_NUM_THREADS", "NUMBA_NUM_THREADS", "OMP_NUM_THREADS",
            "HASLAM_EM_THREADS", "MKL_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ[key] = "1"

import run10
run10.independent()
import lock10 as lock
import plan12
import gates12
import dispatch12
import rate12

STAGES = ("native", "fv", "support", "field", "report")
DEFAULT_MEMORY_MIB = 7168


def prepare(manifest, expected, plan, out, include_humans):
    """Seal exact artifacts and verify the frozen fixture and all edit-parent bindings."""
    if lock.sha(manifest) != expected:
        raise ValueError("candidate manifest checksum changed")
    data = gates12.pin(plan)
    rows = lock.read(manifest)
    if include_humans:
        if any(row["arm"] == "human" for row in rows):
            raise ValueError("human references already in nomination manifest")
        originals = lock.read(plan/"humans.json")
        if lock.seal(originals)["manifest_sha256"] != data["manifest"]:
            raise ValueError("changed original")
        rows += originals
    sealed = lock.seal(rows)
    for record in sealed["rows"]:
        for key in ("board", "id", "arm"):
            plan12.valid_label(record[key])
        spec = data["boards"][record["board"]]
        if record["case"] != spec["case"] or record["seed"] not in spec["seeds"]:
            raise ValueError("unenrolled board, seed or altered evidence")
        if record["arm"] == "human" and record["lock"]["files"] != spec["human"]:
            raise ValueError("unexpected human board")
    out.mkdir(parents=True, exist_ok=True)
    identity = dict(input_sha256=expected, fieldplan_sha256=lock.sha(plan/"fieldplan.json"),
                    manifest_sha256=sealed["manifest_sha256"], original_references=include_humans)
    for name, value in (("binding",identity), ("audit",rows), ("manifest",sealed)):
        path = out/(name+".json")
        if path.exists():
            if lock.read(path) != value:
                raise ValueError("separate output directory required for a different audit")
        else:
            lock.write(path, value)


def measure(args):
    out,plan = args.out.resolve(),args.plan.resolve()
    if args.prepare:
        if not args.manifest or not args.sha256:
            raise ValueError("bind the nomination manifest and its known SHA-256")
        prepare(args.manifest,args.sha256,plan,out,args.humans)
    binding = lock.read(out/"binding.json")
    if (binding["fieldplan_sha256"] != lock.sha(plan/"fieldplan.json") or
            binding["manifest_sha256"] != lock.seal(lock.read(out/"audit.json"))["manifest_sha256"]):
        raise ValueError("unbound input or changed files")
    if args.stage == "seal":
        return
    workers = args.workers
    reuse = [p.resolve() for p in args.reuse]
    for stage in (STAGES if args.stage=="all" else [args.stage]):
        then = perf_counter()
        if stage == "native":
            run10.run(out/"audit.json",out,"native",workers,lock.sha(out/"audit.json"),False,reuse)
        elif stage == "fv":
            run10.run(out/"audit.json",out,"dc",workers,lock.sha(out/"audit.json"),False,reuse)
            gates12.batch(out,plan,"submitted",workers)
        elif stage == "support":
            gates12.batch(out,plan,"topology",workers)
        elif stage == "field":
            dispatch12.dispatch(out,plan,workers,args.memory_mib,reuse)
        elif stage == "report":
            rate12.audit(out,plan,out/"judgments.json")
        elif stage == "changed":
            import changed12
            if not args.pairs or not args.pairs_sha256:
                raise ValueError("changed requires a sealed fin-pair manifest")
            changed12.run(out,plan,args.pairs,args.pairs_sha256,workers)
        elif stage == "gallery":
            import gallery12
            gallery12.write(out,plan,args.gallery or out/"gallery")
        run10.independent()
        stamp = dict(stage=stage,elapsed_s=perf_counter()-then,workers=workers,manifest=binding["manifest_sha256"])
        history = out/"history"/stage
        lock.write(history/f"{len(list(history.glob('*.json'))):04}.json",stamp)
        print(stage,round(stamp["elapsed_s"],2),"s",flush=True)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="operation",required=True)
    freeze = sub.add_parser("freeze")
    for label in ("inputs","pins","sources","plan"):
        freeze.add_argument("--"+label,type=Path,required=True)
    freeze.add_argument("--pins-sha256",required=True)
    run = sub.add_parser("measure")
    run.add_argument("--out",type=Path,required=True)
    run.add_argument("--plan",type=Path,required=True)
    run.add_argument("--stage",choices=(*STAGES,"seal","all","changed","gallery"),default="all")
    run.add_argument("--manifest",type=Path)
    run.add_argument("--sha256")
    run.add_argument("--humans",action="store_true")
    run.add_argument("--reuse",type=Path,action="append",default=[])
    run.add_argument("--pairs",type=Path)
    run.add_argument("--pairs-sha256")
    run.add_argument("--gallery",type=Path)
    run.add_argument("--workers",type=int,choices=range(1,5),default=2)
    run.add_argument("--memory-mib",type=int,default=DEFAULT_MEMORY_MIB)
    args = cli.parse_args()
    if args.operation=="freeze":
        plan12.freeze(args.inputs,args.pins,args.sources,args.plan,args.pins_sha256)
    else:
        args.prepare=bool(args.manifest or args.sha256)
        if args.humans and not args.prepare:
            cli.error("--humans is used when binding a manifest")
        measure(args)


if __name__=="__main__":
    main()
