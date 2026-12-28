# SPDX-License-Identifier: GPL-3.0-or-later
"""Cold independent R9 audit. Run each candidate in its own Linux process.

    python cold9.py data/name candidate.kicad_pcb evidence/name/variant

Requires the complete HaslamPCB environment and KiCad. The design/review
process should finish and seal the evaluated candidates before this runs.
"""
from __future__ import annotations

import argparse
from collections import Counter
import fcntl
import os
from pathlib import Path
import resource
import shutil
import subprocess
import tempfile
from time import perf_counter, process_time

import cold8
import fv8
import measure9
import matrix9
import rings9
import verify

FIELD = (.30, .20)
FV = (.10, .065)
SCHEMA = "haslam.cold/9"


def stage(src, out):
    """Stage only the contract and trusted manufacturing files, never design advice."""
    root = out / "data" / src.name
    root.mkdir(parents=True, exist_ok=True)
    # The legacy geometry checker calls the board supplying the part list
    # 'human'. Record the actual provenance even for unrouted templates.
    human = src / "human.kicad_pcb"
    ref = human if human.is_file() else src / "reference.kicad_pcb"
    files = {root / "human.kicad_pcb": ref}
    files.update({root / (n + ".json"): src / (n + ".json")
                  for n in ("fixed", "checks", "roles", "loads", "operating", "switching")})
    if (src/"observations.json").is_file():
        files[root/"observations.json"] = src/"observations.json"
    files.update({root / ("human" + ext): path for ext, path in cold8.trusted_projects(src).items()})
    for dest, source in files.items():
        if not dest.exists():
            shutil.copyfile(source, dest)
        elif verify.sha(dest) != verify.sha(source):
            raise ValueError(f"changed fixture {source.name}, use a fresh audit directory")
    if set(root.glob("*")) != {p for p in files if p.parent == root}:
        raise ValueError("unexpected fixture file in audit directory")
    return dict(source=ref.name, files={p.name: verify.sha(p) for p in files})


def drc_copy(path, dest, refill=False):
    cli = os.environ["HASLAM_KICAD_CLI"]
    args = [cli, "pcb", "drc", "--format", "json", "--all-track-errors", "--severity-all"]
    if refill:
        args += ["--refill-zones", "--save-board"]
    subprocess.run([*args, "--output", str(dest), str(path)], check=True, stdout=subprocess.DEVNULL)
    report = cold8.read(dest)
    errors = [v for v in report["violations"] if v["severity"] == "error"]
    return dict(errors=dict(Counter(v["type"] for v in errors if not v.get("excluded"))),
                excluded_errors=dict(Counter(v["type"] for v in errors if v.get("excluded"))),
                warnings=dict(Counter(v["type"] for v in report["violations"] if v["severity"] == "warning")),
                opens=len(report["unconnected_items"]), version=report.get("kicad_version"),
                ignored=report.get("ignored_checks"))


def native_dc(base, inp, dst, cfg):
    """Check the submitted copper and the native refill under immutable project rules."""
    dst.mkdir(parents=True, exist_ok=True)
    projects = cold8.trusted_projects(base)
    path = dst / "board.kicad_pcb"
    issues = []
    for ext in (".kicad_pro", ".kicad_dru"):
        submitted = inp.with_suffix(ext)
        if submitted.is_file() != (ext in projects):
            issues.append("unmatched project " + ext)
        elif ext in projects:
            compare = cold8.process if ext == ".kicad_pro" else verify.sha
            if compare(submitted) != compare(projects[ext]):
                issues.append("different project " + ext)
    # --save-board upgrades some project versions. Only the refilled board
    # is retained. All checks use an untouched copy of the supplied rules.
    with tempfile.TemporaryDirectory(dir=dst) as tmp:
        stage = Path(tmp) / "board.kicad_pcb"
        shutil.copyfile(inp, stage)
        for ext, pro in projects.items():
            shutil.copyfile(pro, stage.with_suffix(ext))
            shutil.copyfile(pro, path.with_suffix(ext))
        before = drc_copy(stage, dst / "submitted.json")
        refill = drc_copy(stage, dst / "refill.json", True)
        shutil.copyfile(stage, path)
    saved = drc_copy(path, dst / "drc.json")
    for k in ("errors", "excluded_errors", "opens"):
        if refill[k] != saved[k]:
            issues.append("native refill disagreement " + k)
    if any(verify.sha(path.with_suffix(ext)) != verify.sha(p) for ext, p in projects.items()):
        raise ValueError("native project changed")
    source = measure9.load(base / "human.kicad_pcb")
    anchors = cold8.read(base / "fixed.json")
    board = measure9.load(path)
    issues.extend(cold8.identity(source, board, anchors))
    geometry = verify.geometry(source, board, anchors)
    clean = not issues and not saved["errors"] and not saved["opens"] and geometry["feasible_2d"]
    row = dict(**saved, original=before, refill=refill, input_sha256=verify.sha(inp),
               refilled_sha256=verify.sha(path), drc_sha256=verify.sha(dst / "drc.json"),
               contract_issues=issues, geometry=geometry, via=len(board.vias),
               clean=clean, strict=clean and not saved["excluded_errors"], dc={}, distinct_mesh={})
    if not issues and not saved["errors"] and not saved["opens"]:
        probes = cold8.Probes(path)
        row["switch"] = cold8.switch_geometry(probes, list(cfg["drives"]))
        row["stackup"] = dict(tcu_mm=dict(probes.pc.sp.tcu), z_mm=dict(probes.z))
        drive = next(iter(cfg["drives"].values())) if len(cfg["drives"]) == 1 else None
        for h in cold8.DC:
            row["dc"][str(h)] = probes.sample(cfg["loads"], drive, h)
            if drive and any(cfg["contact_layers"].values()):
                row["dc"][str(h)]["loop"] = guard(measure9.closed_loop, probes, drive,
                                                   next(iter(cfg["contact_layers"].values())), h)
        for net in cfg["loads"]:
            grids = {s["nets"][net].get("mesh_sha256") for s in row["dc"].values()}
            row["distinct_mesh"][net] = None not in grids and len(grids) == len(cold8.DC)
    return row


def guard(task, *args):
    try:
        return task(*args)
    except Exception as exc:
        return dict(error=repr(exc))


def memo(directory, key, function, *args):
    """Share solver results at the *same* refilled bytes, process and excitation.

    The raw board's own identity, contracts and DRC are checked separately
    before this function is reached. Never silently repair a mismatched receipt.
    """
    digest = cold8.digest(key)
    folder = directory / digest
    folder.mkdir(parents=True, exist_ok=True)
    path, stamp = folder / "sample.json", folder / "receipt.json"
    with (folder / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if stamp.exists():
            record = cold8.read(stamp)
            if (record.get("key") != key or not path.is_file()
                    or record.get("sha256") != verify.sha(path)):
                raise ValueError("invalid shared measurement receipt " + digest)
            return cold8.read(path), dict(code=digest, reused=True)
        result = guard(function, *args)
        if "error" in result:
            return result, dict(code=digest, reused=False, error=result["error"])
        cold8._write(path, result)
        cold8._write(stamp, dict(key=key, sha256=verify.sha(path)))
        return cold8.read(path), dict(code=digest, reused=False)


def run(src, inp, out, *, field=FIELD, fv=FV, separate=False, nominal_only=False, shared=None):
    src, inp, out = (Path(p).resolve() for p in (src, inp, out))
    if not inp.is_file() or not src.is_dir() or out in inp.parents or out in src.parents:
        raise ValueError("use a distinct evidence directory outside the fixture and candidate")
    if not (len(set(field)) == len(field) >= 2 and len(set(fv)) == len(fv) >= 2
            and all(measure9.positive(p) for p in (*field, *fv))):
        raise ValueError("need distinct finite positive pitches")
    wall, cpu = perf_counter(), process_time()
    fixture = stage(src, out)
    base = out / "data" / src.name
    cfg = measure9.config(base)
    native = native_dc(base, inp, out / "native", cfg)
    scripts = [Path(m.__file__) for m in (measure9, matrix9, rings9, cold8, fv8, verify)] + [
        Path(__file__), Path(cold8.__file__).with_name("cad.py")]
    key = dict(schema=SCHEMA, board=src.name, fixture=fixture, field_mm=list(field), fv_mm=list(fv),
               separate=separate, scope="nominal" if nominal_only else "all",
               native_sha256=cold8.digest(verify.plain(
                   {k:v for k, v in native.items() if k not in ("drc_sha256", "dc")})),
               files={p.name: verify.sha(p) for p in scripts},
               backend=os.environ.get("HASLAM_R9_BACKEND", "local"))
    target = out / "evidence.json"
    result = cold8.read(target) if target.exists() else dict(
        key=key, status="begin", config=cfg, native=native, static={}, full={}, conditions={})
    if result["key"] != key:
        raise ValueError("changed input, mesh, or verifier, use a fresh evidence directory")
    if result["status"] == "done":
        return result
    elapsed = result.get("elapsed_s", 0.)
    active = result.get("cpu_s", 0.)

    def save(status):
        result.update(status=status, elapsed_s=elapsed + perf_counter()-wall,
                      cpu_s=active + process_time()-cpu,
                      peak_worker_KiB=max(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                                          result.get("peak_worker_KiB", 0)))
        cold8._write(target, result)
        print(src.name, out.name, status, round(result["elapsed_s"], 2), flush=True)

    if native["contract_issues"] or native["errors"] or native["opens"]:
        result["skipped"] = "native connectivity, DRC or design identity failure"
        save("done")
        return result
    path = out / "native" / "board.kicad_pcb"
    b, fills = measure9.read_board(path)
    b, result["model_inputs"] = measure9.model_board(b, cfg)
    basekey = dict(fixture=fixture, pcb=native["refilled_sha256"], version=native["version"],
                   scripts=key["files"], backend=key["backend"], cfg=cold8.digest(cfg),
                   model_inputs=result["model_inputs"])

    def measured(method, options, function, *args):
        if not shared:
            return guard(function, *args)
        if key["backend"] == "local":
            raise ValueError("the shared measurement cache requires an immutable solver tree")
        sample, receipt = memo(shared, dict(basekey, method=method, options=options), function, *args)
        result.setdefault("measurements", []).append(dict(method=method, options=options, **receipt))
        return sample

    match = result["recognition"] = guard(measure9.circuit, b, cfg)
    if "error" not in match:
        for corner, (facts, index) in measure9.plans(cfg, match, separate).items():
            if nominal_only and corner != "nominal":
                continue
            code = cold8.digest(facts)
            result["conditions"][corner] = code
            result.setdefault("case_indices", {})[corner] = index
            result["full"].setdefault(code, dict(facts=facts, samples={},
                current=guard(measure9.current_identity, b, facts, cfg["loads"])))
    save("native")
    for pitch in field:
        h = str(pitch)
        if h not in result["static"]:
            result["static"][h] = measured("electrostatic_and_direct", [pitch], measure9.static,
                                           path, b, fills, cfg, pitch)
            save(f"electrostatic {h}")
        for code, item in result["full"].items():
            if h not in item["samples"]:
                item["samples"][h] = measured("full", [pitch, code], measure9.solve,
                                             path, b, fills, pitch, item["facts"])
                save(f"field {h} {code[:8]}")
    if "finite_volume" not in result:
        result["finite_volume"] = measured("finite_volume", list(fv), fv8.study,
                                           path, base / "loads.json", None, fv)
    if "drill_wall" not in result and "nets" in result["finite_volume"]:
        result["drill_wall"] = measured("drill_wall", list(fv), rings9.study,
                                        path, base / "loads.json", fv, result["finite_volume"])
    if verify.sha(path) != native["refilled_sha256"] or verify.sha(inp) != native["input_sha256"]:
        raise ValueError("candidate changed during verification")
    save("done")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixture", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--field-mm", type=float, nargs="+", default=FIELD)
    parser.add_argument("--fv-mm", type=float, nargs="+", default=FV)
    parser.add_argument("--separate", action="store_true", help="solve each eligible edge vertex separately")
    parser.add_argument("--nominal-only", action="store_true")
    parser.add_argument("--shared", type=Path, help="verified submeasurement cache outside input directories")
    args = parser.parse_args()
    run(args.fixture, args.candidate, args.out, field=args.field_mm, fv=args.fv_mm,
        separate=args.separate, nominal_only=args.nominal_only, shared=args.shared)
