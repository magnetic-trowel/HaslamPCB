# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Seal and grade matched submitted layouts outside all designing processes."""
from __future__ import annotations

import argparse
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
from functools import lru_cache
from importlib.metadata import version
import os
from pathlib import Path
import resource
import shutil
import subprocess
import sys
import tempfile
import time

import lock10 as lock


class ReviewFree:
    """Fail closed on any accidental import from the compact skill."""
    @staticmethod
    def find_spec(name, path=None, target=None):
        if name == "haslam.review" or name.startswith(("haslam.review.", "haslam_review")):
            raise ImportError("compact reviewer cannot participate in grading")


def independent():
    for name in list(sys.modules):
        ReviewFree.find_spec(name)
    if ReviewFree not in sys.meta_path:
        sys.meta_path.insert(0, ReviewFree)


@lru_cache(maxsize=1)
def backend():
    """Bind the immutable full-solver tree and native toolchain to every receipt."""
    independent()
    import cold8, fv8, gate9, measure9, matrix9, verify, haslam
    source = Path(haslam.__file__).resolve().parent
    code = {str(p.relative_to(source)):lock.sha(p) for p in sorted(source.rglob("*.py"))
            if "review" not in p.relative_to(source).parts}
    for module in (cold8, fv8, gate9, gate9.proof, measure9, matrix9, verify):
        code[module.__name__] = lock.sha(module.__file__)
    versions = {n:version(n) for n in ("numpy", "shapely", "scipy")}
    versions["python"] = list(sys.version_info[:3])
    versions["kicad"] = subprocess.run([os.environ["HASLAM_KICAD_CLI"], "version"],
                                      capture_output=True, check=True, text=True).stdout.strip()
    snapshot = Path(__file__).with_name("snapshot10.py")
    versions["pcbnew"] = subprocess.run(
        [os.environ["HASLAM_KICAD_PYTHON"], str(snapshot), "--version"],
        capture_output=True, check=True, text=True, timeout=120).stdout.strip()
    if versions["kicad"].split("-")[0] != versions["pcbnew"].split("-")[0]:
        raise ValueError("KiCad CLI and Python versions differ")
    return dict(sources_sha256=lock.digest(code), versions=versions)


def fingerprint(stage):
    here = Path(__file__).resolve().parent
    modules = ["lock10", "snapshot10", "native10", "inputs10", "run10"]
    if stage != "native":
        modules += ["dc10"]
    if stage == "field":
        modules += ["fields10"]
    return lock.digest([backend(), {m:lock.sha(here/(m+".py")) for m in modules}])


def read_cached(dest, code, job, name):
    path = dest/(name+".json")
    if not path.exists():
        return None
    row = lock.read(path)
    stamp = row.pop("sha256")
    if stamp != lock.digest(row) or row["code"] != code or row["job"] != job:
        raise ValueError("stale or changed "+name+" cache, use separate output directory")
    return row["result"]


def native_sources(dest, result):
    import native10
    path = dest/"native"/"refill.kicad_pcb"
    images = dest/"native"/"islands.json"
    if lock.sha(path) != result["saved_sha256"] or lock.sha(images) != result["snapshot_sha256"]:
        raise ValueError("changed native evidence")
    for key, stem in (("original", "submitted"), ("refill", "refill"), ("saved", "saved")):
        if lock.sha(path.parent/(stem+".json")) != result[key]["report_sha256"]:
            raise ValueError("changed native DRC report")
    for suffix in lock.SIDES:
        ref = path.with_suffix(suffix)
        if result["rules"].get(suffix) != (lock.sha(ref) if ref.exists() else None):
            raise ValueError("changed saved sidecar")
    board = native10.load(path)
    fills, _ = native10.saved_copper(lock.read(images)[1])
    return path, board, fills


def restore(roots, dest, key, stage, code, pitches):
    for folder in roots:
        src = folder/key
        old = read_cached(src, code, key, stage)
        if old is None:
            continue
        if stage == "field" and [g["pitch_mm"] for g in old["grids"]] != pitches:
            continue
        if stage == "native":
            native_sources(src, old)
            shutil.copytree(src/"native", dest/"native")
        shutil.copyfile(src/(stage+".json"), dest/(stage+".json"))
        return old
    return None


def timing(start, usage):
    cpu, child = resource.getrusage(resource.RUSAGE_SELF), resource.getrusage(resource.RUSAGE_CHILDREN)
    consumed = sum(q.ru_utime+q.ru_stime for q in (cpu, child))
    return dict(seconds=time.perf_counter()-start, cpu_s=consumed-usage,
                worker_peak_KiB=cpu.ru_maxrss, child_peak_KiB=child.ru_maxrss)


def plan(root, jobs):
    """Select common clean grids before seeing loss or coupling values."""
    from fields10 import common_pitches
    start = time.perf_counter()
    usage = timing(start, 0.)["cpu_s"]
    boards = {}
    for key in sorted(jobs):
        result = read_cached(root/key, fingerprint("native"), key, "native")
        # A failed submission has no authority to change the matched mesh
        # or to withhold valid physical evidence from other submissions.
        if result["strict"]:
            boards[key] = native_sources(root/key, result)
    row = common_pitches(boards) if boards else dict(pitches_mm=[], complete=False, jobs=[])
    return dict(**row, **timing(start, usage))


def job(row, rec, root, through, reuse=(), pitches=None):
    independent()
    start = time.perf_counter()
    usage = timing(start, 0.)["cpu_s"]
    import native10 as native
    import inputs10
    from verify import plain
    key = rec["job"]
    directory = root/key
    directory.mkdir(parents=True, exist_ok=True)
    if rec != lock.bind(row):
        raise ValueError("manifest mismatch")
    result, stages = {}, {}
    for stage in ("native", "dc", "field"):
        code = fingerprint(stage)
        cached = read_cached(directory, code, key, stage)
        restored = False
        if cached is None and reuse:
            cached = restore(reuse, directory, key, stage, code, pitches)
            restored = cached is not None
        if cached is not None:
            stages[stage] = "reused" if restored else "cached"
            result[stage] = cached
            if stage == "field" and [g["pitch_mm"] for g in cached["grids"]] != pitches:
                raise ValueError("existing field cache has different matched support")
        else:
            if stage == "native":
                with tempfile.TemporaryDirectory(dir=directory) as temp:
                    audit = Path(temp)/"audit"
                    record, b, fills = native.check(row, rec, audit)
                    audit.rename(directory/"native")
            else:
                if not result["native"]["strict"]:
                    stages[stage] = "withheld"
                    break
                path, b, fills = native_sources(directory, result["native"])
                cfg = inputs10.inputs(row["data"], b)
                if stage == "dc":
                    import dc10
                    record = dc10.dc_study(b, fills, cfg)
                else:
                    import fields10
                    if not pitches or len(pitches) < 2:
                        stages[stage] = "no-common-mesh"
                        break
                    record = fields10.study(path, b, fills, cfg, pitches=pitches)
            independent()
            if rec != lock.bind(row) or code != fingerprint(stage):
                raise ValueError("changed sources during audit")
            record = plain(record)
            packet = dict(code=code, job=key, result=record)
            lock.write(directory/(stage+".json"), dict(packet, sha256=lock.digest(packet)))
            stages[stage] = "measured"
            result[stage] = record
        if stage == through:
            break
    return dict(job=key, strict=result["native"]["strict"], stages=stages,
                **timing(start, usage))

def run(manifest, root, through, workers, sha, chosen, reuse=()):
    independent()
    start = time.perf_counter()
    if sha and lock.sha(manifest) != sha:
        raise ValueError("wrong input manifest")
    rows = lock.read(manifest)
    if chosen:
        rows = [r for r in rows if r["chosen"]]
    sealed = lock.seal(rows)
    root.mkdir(exist_ok=True, parents=True)
    path = root/"manifest.json"
    if path.exists() and lock.read(path) != sealed:
        raise ValueError("changed manifest or sources")
    lock.write(path, sealed)
    print("seal", sealed["manifest_sha256"], len(rows), flush=True)
    if through == "seal":
        return
    codes = {k:fingerprint(k) for k in ("native", "dc", "field")}
    unique = {}
    groups = defaultdict(set)
    for r, rec in zip(rows, sealed["rows"], strict=True):
        unique.setdefault(rec["job"], (r, rec))
        groups[rec["case"]].add(rec["job"])

    def gather(pending):
        done = {}
        for future in as_completed(pending):
            k = pending[future]
            try:
                done[k] = future.result()
            except Exception as error:
                import traceback
                traceback.print_exc()
                done[k] = dict(exception=type(error).__name__)
            print(len(done), k[:12], done[k].get("seconds"), flush=True)
        if any("exception" in v for v in done.values()):
            raise RuntimeError("incomplete audit, inspect worker diagnostics")
        return done

    phases = {}
    with ProcessPoolExecutor(max_workers=workers) as pool:
        stage = "native" if through == "native" else "dc"
        phases[stage] = gather({pool.submit(job, r, rec, root, stage, reuse):k
                                for k,(r,rec) in unique.items()})
        if through == "field":
            plans = phases["plans"] = gather({pool.submit(plan, root, sorted(jobs)):case
                                               for case, jobs in groups.items()})
            lock.write(root/"grids.json", plans)
            phases["field"] = gather({pool.submit(job, r, rec, root, "field", reuse,
                                      plans[rec["case"]]["pitches_mm"]):k
                                      for k,(r,rec) in unique.items()})
    backend.cache_clear()
    if lock.seal(rows) != sealed or any(fingerprint(k) != v for k,v in codes.items()):
        raise ValueError("sources changed during run")
    lock.write(root/(through+"-timing.json"), dict(manifest_sha256=sealed["manifest_sha256"],
               workers=workers, phases=phases, elapsed_s=time.perf_counter()-start,
               backend=backend(), programs=codes))


if __name__ == "__main__":
    for env in ("OPENBLAS_NUM_THREADS", "NUMBA_NUM_THREADS", "OMP_NUM_THREADS",
                "HASLAM_EM_THREADS", "MKL_NUM_THREADS"):
        os.environ[env] = "1"
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("manifest", type=Path)
    ap.add_argument("output", type=Path)
    ap.add_argument("--through", choices=("seal", "native", "dc", "field"), default="field")
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--sha256")
    ap.add_argument("--reuse", type=Path, action="append", default=[])
    ap.add_argument("--chosen", action="store_true")
    args = ap.parse_args()
    run(args.manifest, args.output.resolve(), args.through, args.workers, args.sha256,
        args.chosen, args.reuse)
