# SPDX-License-Identifier: GPL-3.0-or-later
"""Audit a sealed R14 portable run against its independent physics receipts.

The screen command starts the unchanged assessor under the installed wheel.
The contours diagnostic runs only the geometric part of mesh allocation.
The compare command uses the standard library and reads sealed artifacts.
"""
from collections import Counter
from hashlib import sha256
from importlib import metadata
from pathlib import Path
from statistics import median
from zipfile import ZipFile
import argparse
import csv
import json
import math
import os
import subprocess
import sys
import time


WHEEL = "bcb7fbd186b19146356eacd189c32c5db89555c2a5f02441d54898ac127290cd"
ASSESSOR = "b2a44fb7345d4197abf73e60acfd832b22ea52c3fb52d5d75d8c0ba45f54eb40"
PLAN = "b35aafdcc5015cd2a88920e8811432ad1d9d4a5e351363df1136ca5524f75ac3"
DC_METHODS = {"land", "overlay_land", "wall", "overlay_wall", "peec"}
AXES = ("thermal_primary", "thermal_secondary", "dc_primary")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                             allow_nan=False).encode()).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def checked(path):
    data = read(path)
    require(data.pop("sha256") == digest(data), f"invalid packet {path.name}")
    return data


def save(path, data):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(dict(data, sha256=digest(data)), stream, allow_nan=False,
                  sort_keys=True, indent=2)
        stream.write("\n")


def close(a, b, rel=1e-7):
    return math.isclose(a, b, rel_tol=rel, abs_tol=1e-12)


def verify_inputs(root):
    """Bind the original assay, files, declared powers, native gate and scorer."""
    plan_path = root.parent / "plan" / "fieldplan.json"
    require(sha(plan_path) == PLAN, "different field plan")
    plan = checked(plan_path)
    primary = checked(root / "judgments.json")
    manifest = read(root / "manifest.json")
    ref = root.parent / "ref12"
    require(primary["manifest"] == manifest["manifest_sha256"] == digest(manifest["rows"])
            and primary["fieldplan"] == digest(plan)
            and primary["file"] == sha(ref / "rate12.py")
            and primary["program"] == sha(ref / "probe12.py")
            and plan["program"] == sha(ref / "plan12.py")
            and plan["sources"] == digest(read(plan_path.with_name("sources.json"))),
            "changed manifest, source or reference program")
    native, eligible, specs = {}, {}, {}
    audit = root / "audit.json"
    for row, rec, result in zip(read(audit), manifest["rows"], primary["records"], strict=True):
        job, lock = rec["job"], rec["lock"]
        require(job == digest(lock) and rec["case"] == digest(lock["fixture"])
                and rec["case"] == plan["boards"][rec["board"]]["case"]
                and result["artifact_sha"] == digest(lock["files"])
                and all(row[k] == rec[k] == result[k] for k in ("board", "arm", "seed", "id", "chosen"))
                and result["job"] == job and result["case"] == rec["case"],
                "changed case or artifact")
        packet = root / job / "native.json"
        n = checked(packet)
        require(n["job"] == job and n["code"] == plan["native"]
                and n["result"]["strict"] == result["strict"]
                and n["result"]["submitted_clean"] == result["submitted_clean"],
                "incorrect native gate")
        native[job] = sha(packet)
        folder = Path(row["data"])
        for name in ("thermal.json", "loads.json"):
            require(sha(folder / name) == lock["fixture"][name], "changed physics inputs")
        specs[job] = read(folder / "thermal.json"), read(folder / "loads.json")
        gate = "submitted_clean" if row["arm"] == "human" else "strict"
        if n["result"][gate]:
            pcb = sha(row["file"])
            require(pcb == result["file_sha"] == lock["files"][".kicad_pcb"]
                    and row["files"] == lock["files"], "changed board")
            eligible[job] = pcb
    seal = dict(manifest=primary["manifest"], study=root.name, audit=sha(audit),
                primary=sha(root / "judgments.json"), fieldplan=PLAN,
                native=native, eligible=eligible)
    return seal, primary, plan, specs, manifest["rows"]


def wheel_check(wheel, assessor):
    require(sys.flags.isolated, "screen requires python -I")
    require(sha(wheel) == WHEEL and sha(assessor) == ASSESSOR, "unexpected build or assessor")
    dist = metadata.distribution("haslam-review")
    require(dist.version == "0.12.1", "unexpected installed package")
    with ZipFile(wheel) as archive:
        files = [n for n in archive.namelist() if n.startswith("haslam_review/") and not n.endswith("/")]
        require(files and all(dist.locate_file(n).read_bytes() == archive.read(n) for n in files),
                "installed files differ from wheel")
        actual = {p.relative_to(dist.locate_file("")).as_posix()
                  for p in dist.locate_file("haslam_review").rglob("*.py")}
        require(actual == {n for n in files if n.endswith(".py")}, "unexpected package module")
    return dict(wheel=WHEEL, program=ASSESSOR, version=dist.version, workers=1,
                verified_files=len(files), python=sys.version.split()[0],
                deps={k: metadata.version(k) for k in ("numpy", "scipy", "shapely")})


def check_records(seal, data):
    records = {v["job"]: v for v in data["records"]}
    require(data["manifest"] == seal["manifest"] and len(records) == len(data["records"])
            and {k: v["sha256"] for k, v in records.items()} == seal["eligible"],
            "missing, extra, duplicate or changed portable job")
    return records


def reusable_key(row):
    """Exact fixture and all submitted files, including rules and board bytes."""
    return row["case"], row["artifact_sha"], row["file_sha"]


def cached_scores(sources, installed):
    cached = {}
    for directory, name in sources:
        root, report = Path(directory).resolve(strict=True), Path(name)
        seal, primary, *_ = verify_inputs(root)
        receipt = report.with_suffix(".receipt.json")
        proof = checked(receipt)
        require(proof["inputs"] == seal and sha(report) == proof["output"]
                and all(proof["installed"].get(k) == v for k, v in installed.items()),
                "incompatible replay source")
        scores = check_records(seal, read(report))
        for row in primary["records"]:
            job = row["job"]
            if job not in scores:
                continue
            value = scores[job]
            require(value["board"] == row["board"] and value["sha256"] == row["file_sha"],
                    "invalid prior artifact")
            key = reusable_key(row)
            stamp = digest({k: v for k, v in value.items() if k not in
                            ("arm", "seed", "job", "seconds", "cpu_s", "worker_peak_KiB")})
            link = dict(study=root.name, receipt=sha(receipt), report=proof["output"],
                        source_job=job, case=row["case"], artifact=row["artifact_sha"],
                        record=digest(value), result=stamp)
            _, prior = cached.setdefault(key, (value, link))
            require(stamp == prior["result"], "conflicting prior responses for one artifact")
    return cached


def fresh_tasks(assessor, tasks):
    """Run the unmodified single-artifact function in a separate worker."""
    from importlib.util import module_from_spec, spec_from_file_location
    module = spec_from_file_location("grade_portable", assessor)
    grade = module_from_spec(module)
    module.loader.exec_module(grade)
    return [grade.study(task) for task in tasks]


def replay_screen(root, out, assessor, env, installed, sources):
    from concurrent.futures import ProcessPoolExecutor
    prior = cached_scores(sources, installed)
    seal, primary, _, _, locked = verify_inputs(root)
    tasks, rows, links = {}, {}, {}
    for row, rec, sample in zip(read(root / "audit.json"), locked, primary["records"], strict=True):
        job = rec["job"]
        if job not in seal["eligible"] or job in tasks or job in rows:
            continue
        key = reusable_key(sample)
        if key in prior:
            value, link = prior[key]
            require(value["board"] == rec["board"] and value["sha256"] == seal["eligible"][job],
                    "mismatched source geometry")
            rows[job] = dict(value, job=job, arm=rec["arm"], seed=rec["seed"])
            links[job] = link
        else:
            tasks[job] = (row, rec)
    if tasks:
        os.environ.update(env)
        with ProcessPoolExecutor(max_workers=1) as pool:
            results = pool.submit(fresh_tasks, assessor, list(tasks.values())).result()
        for job, value in zip(tasks, results, strict=True):
            require(job == value["job"], "out-of-order measurement")
            rows[job] = value
    require(prior == cached_scores(sources, installed), "source changed during replay")
    with out.open("x", encoding="utf-8") as stream:
        json.dump(dict(manifest=seal["manifest"], records=[rows[k] for k in seal["eligible"]],
                       replay=links), stream, indent=2, allow_nan=False)
        stream.write("\n")
    return links


def screen(root, wheel, out, sources=()):
    """Keep the reviewed implementation out of the referee process."""
    root = root.resolve(strict=True)
    assessor = Path(__file__).with_name("grade_portable.py")
    installed = wheel_check(wheel, assessor)
    seal = verify_inputs(root)[0]
    require(out.suffix == ".json" and not out.name.endswith(".receipt.json"),
            "supply a new .json screen output")
    receipt = out.with_suffix(".receipt.json")
    require(not out.exists() and not receipt.exists()
            and root.parent not in out.resolve().parents, "use a new file outside the study")
    out.parent.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    for key in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS",
                "NUMEXPR_NUM_THREADS", "BLIS_NUM_THREADS", "NUMBA_NUM_THREADS",
                "VECLIB_MAXIMUM_THREADS", "HASLAM_WORKERS", "HASLAM_EM_THREADS"):
        env[key] = "1"
    start = time.monotonic()
    links = {}
    if sources:
        links = replay_screen(root, out, assessor, env, installed, sources)
    else:
        subprocess.run([sys.executable, "-I", "-B", "-u", str(assessor), str(root),
                        str(out), "--workers", "1"], check=True, env=env)
    check_records(seal, read(out))
    require(seal == verify_inputs(root)[0] and installed == wheel_check(wheel, assessor),
            "changed inputs during assessment")
    save(receipt, dict(schema="haslam.audit.portable/1", inputs=seal, installed=installed,
                       wrapper=sha(__file__), output=sha(out), seconds=time.monotonic()-start, replay=links))


def bounds(values):
    require(len(values) == 2 and all(math.isfinite(v) and v >= 0 for v in values),
            "invalid two-grid result")
    return dict(low=min(values), median=median(values), high=max(values))


def interval(samples):
    """Outer range across both depositions. Center uses area weighting only."""
    a = [v["area_weighted"]["rise_K"] for v in samples]
    b = [v["equal_supported"]["rise_K"] for v in samples]
    bounds(a)
    bounds(b)
    return dict(low=min(a+b), median=median(a), high=max(a+b), grid_span=abs(a[0]-a[1]),
                contact_span=max(abs(i-j) for i, j in zip(a, b, strict=True)))


def power_check(peak, power, area, h):
    require(all(math.isfinite(v) and v > 0 for v in (power, area, h)), "invalid heat input")
    # The maximum must bound the two-film area-weighted mean temperature rise.
    minimum = power * 1e6 / (2*h*area)
    require(math.isfinite(peak) and peak >= minimum*(1-1e-6), "peak below two-film mean")
    return minimum


def portable(record, ref, spec):
    require(record["board"] == ref["board"] and record["sha256"] == ref["file_sha"]
            and record["job"] == ref["job"], "mismatched portable board")
    if record["issues"]:
        return {}
    for k in ("mesh_sha256", "grid_mm"):
        require(len(record[k]) == len(set(record[k])) == 2, "repeated portable mesh")
    require(all(math.isfinite(k) and k > 0 for k in record["grid_mm"])
            and record["triangles"][1] > record["triangles"][0]
            and close(*record["board_mm2"], rel=2e-6), "unresolved portable refinement")
    for key in ("balance", "residual"):
        require(len(record[key]) == 2 and all(0 <= x <= 1e-6 for x in record[key]),
                "unbalanced portable result")
    for t, w, area in zip(record["peak_rise_K"], record["dc_W"], record["board_mm2"], strict=True):
        power_check(t, math.fsum(spec["part_W"].values()) + w, area, spec["h_W_m2K"])
    return dict(thermal=bounds(record["peak_rise_K"]), dc=bounds(record["dc_W"]))


def verify_heat(answer, spec, dc):
    area = answer.get("area_relative", answer.get("relative_area"))
    restore = answer["dc"]
    error = max(v for k, v in restore.items() if k.startswith("relative_"))
    require(0 <= area <= 1e-6 and 0 <= error <= 1e-4 and close(restore["original_W"], dc)
            and close(restore["restored_W"], dc, 1e-4), "invalid substrate or DC replay")
    parts = math.fsum(spec["part_W"].values())
    if answer["status"] == "solved":
        require(close(answer["part_W"], parts) and
                all(answer["heater_contacts_mm2"][k] > 0 for k, v in spec["part_W"].items() if v > 0),
                "unsupported heat source")
    else:
        require(answer["status"] == "passive split solved" and answer["split_cells"] > 0
                and answer["added_nodes"] > 0 and 0 <= answer["relative_faces"] <= 1e-6,
                "unsupported passive split")
    residual, energy = [], []
    for contact in ("area_weighted", "equal_supported"):
        v = answer[contact]
        r = v.get("residual", v.get("relative_residual"))
        require(0 <= v["relative_energy"] <= 1e-6 and 0 <= r <= 1e-6
                and close(v["input_W"], parts + restore["restored_W"])
                and close(v["released_W"], v["input_W"], 1e-6), "thermal balance failed")
        power_check(v["rise_K"], v["input_W"], answer["surface_mm2"], spec["h_W_m2K"])
        residual.append(r)
        energy.append(v["relative_energy"])
    return dict(area_error=area, dc_error=error, residual=max(residual), energy_error=max(energy))


def heat_inputs(root, primary):
    """An absent secondary packet leaves the original decision intact."""
    split_path = root / "balance-split.json"
    if not split_path.exists():
        return None
    summary_path = root / "balance.json"
    before, after = checked(summary_path), checked(split_path)
    ref = root.parent / "ref12"
    require(after["primary"] == primary["manifest"] == before["primary"]
            and before["fieldplan"] == primary["fieldplan"]
            and after["preceding_summary"] == sha(summary_path)
            and after["program"] == sha(ref / "split_balance12.py")
            and after["split"] == sha(ref / "split12.py")
            and before["code"]["mesh"] == sha(ref / "gates12.py")
            and before["code"]["script"] == sha(ref / "warm12.py")
            and before["code"]["thermal"] == sha(ref / "area12.py")
            and before["code"]["legacy"] == sha(root.parent / "lines2" / "fields10.py")
            and len(after["records"]) == len(primary["records"]), "stale heat summary")
    return before, after


def heating(root, pair, row, point, path, spec):
    before, after = pair
    pitch, job = str(point["pitch_mm"]), row["job"]
    heat_path = root / "heat" / job / path.name
    area = checked(heat_path)
    require(area["primary"] == sha(path) and area["grid"] == point["mesh_sha256"]
            and area["job"] == job and area["board"] == row["board"]
            and area["binding"] == before["code"] and area["pitch_mm"] == point["pitch_mm"]
            and {k: v for k, v in area.items() if k not in ("binding", "heater_contacts_mm2")}
            == before["probes"][job][pitch], "unbound heat replay")
    answer = area
    if area.get("reason") == "cell would join disconnected substrate" and area["status"] != "solved":
        answer = checked(root / "split" / job / path.name)
        require(answer["area"] == sha(heat_path) and answer["script"] == after["split"]
                and answer == after["additional_probes"][job][pitch]
                and all(answer[k] == area[k] for k in ("grid", "pitch_mm", "job", "primary", "board")),
                "unbound passive split")
    info = dict(area_status=area["status"], area_reason=area.get("reason"),
                off_center_W=area.get("off_center_W"), off_area_W=area.get("off_area_W"),
                status=answer["status"], reason=answer.get("reason"),
                split_cells=answer.get("split_cells"))
    if answer["status"] not in ("solved", "passive split solved"):
        return info, None
    info.update(verify_heat(answer, spec, point["terminal"]["dc"]["loss_W"]))
    info.update(area_mm2=answer["surface_mm2"], area_K=answer["area_weighted"]["rise_K"],
                equal_K=answer["equal_supported"]["rise_K"])
    return info, answer


def check_grids(root, row, plan, spec, loads, heat, measurement):
    """Recheck every logged probe. Select only the predeclared paired pitches."""
    job, board = row["job"], row["board"]
    geometry = plan["boards"][board]["geometry"]
    ref = root.parent / "ref12"
    pitches = measurement.get("probe_mm", [])
    observations, solved, points = [], {}, {}
    for key, field in row["fields"].items():
        path = root / job / f"probe-{key}.json"
        point = checked(path)
        stamp, p = point["binding"], point["pitch_mm"]
        require(stamp["fieldplan"] == digest(plan) and stamp["board"] == board
                and stamp["job"] == job and stamp["program"] == sha(ref / "probe12.py")
                and stamp["gates"] == sha(ref / "gates12.py")
                and str(p) == key and point["mesh_sha256"] == field["mesh"]
                and point["window_mm"] == geometry["window_mm"]
                and digest(point["stackup"]) == geometry["stackup_sha256"]
                and point["inputs"]["loads"] == loads and point["inputs"]["thermal"] == spec
                and not point["inputs"]["drives"], "incompatible terminal probe")
        points[p] = point
        terminal = point.get("terminal")
        notice = dict(study=root.name, board=board, job=job, artifact=row["artifact_sha"],
                      pitch_mm=p, paired=p in pitches, mesh=field["mesh"],
                      thermal_error=field.get("thermal_error"), terminal_error=field.get("terminal_error"))
        if terminal:
            dc = terminal["dc"]["loss_W"]
            require(close(dc, field["dc"]) and field.get("thermal") == terminal.get("thermal")
                    and field.get("thermal_error") == terminal.get("thermal_error"),
                    "original terminal differs")
            notice["dc_W"] = dc
            t = terminal.get("thermal")
            if t:
                require(close(t["part_W"], math.fsum(spec["part_W"].values()))
                        and close(t["copper_W"], dc) and 0 <= t["energy_relative"] <= 1e-6,
                        "original thermal imbalance")
                notice["primary_K"] = t["rise_K"]
            if heat:
                detail, sample = heating(root, heat, row, point, path, spec)
                notice.update(detail)
                if sample:
                    solved[p] = sample
        observations.append(notice)
    require(len(pitches) <= 2 and all(p in points for p in pitches), "missing paired probe")
    if len(pitches) == 2:
        a, b = (points[p] for p in pitches)
        require(a["mesh_sha256"] != b["mesh_sha256"]
                and all(a[k] == b[k] for k in ("inputs", "stackup", "window_mm")),
                "inconsistent paired reference")
    return observations, solved


def compare_intervals(x, y):
    if x["high"] < y["low"]:
        return "lower"
    if x["low"] > y["high"]:
        return "higher"
    if x["low"] == x["high"] == y["low"] == y["high"]:
        return "equal"
    return "overlap"


def across_methods(a, b):
    if not a or a.keys() != b.keys():
        return "unavailable"
    signs = {compare_intervals(a[k], b[k]) for k in a}
    if {"higher", "lower"} <= signs:
        return "reversal"
    if "overlap" in signs:
        return "overlap"
    return next(iter(signs - {"equal"}), "equal")


def outcome(reference, screen_direction):
    if reference == "unavailable":
        return "missing_reference"
    if screen_direction == "unavailable":
        return "missing_portable"
    if reference == "reversal":
        return "reference_method_reversal"
    ordered = {"higher", "lower"}
    if reference in ordered and screen_direction in ordered:
        return "agree" if reference == screen_direction else "opposite"
    if reference in ordered:
        return "portable_overlap"
    if screen_direction in ordered:
        return "reference_overlap"
    return "both_overlap"


def eligibility(record):
    if record["arm"] == "human":
        if not record["submitted_human"]:
            return " | ".join(record.get("submitted_issues", [])) or "human as-saved gate"
    elif not record["strict"]:
        return " | ".join(map(str, record.get("issues", []))) or "native gate"
    elif record["changed_fill"]:
        return "refill changed"
    return ""


def prefix(key, record):
    return {f"{key}_{k}": v for k, v in record.items() if k != "count"}


def sample_job(root, row, measurement, secondary, spec, score, solved):
    portable_values = portable(score, row, spec) if score else {}
    pitches = measurement.get("probe_mm", [])
    hold = eligibility(row)
    original = measurement.get("axes", {})
    complete = measurement.get("complete", False)
    info = dict(study=root.name, board=row["board"], job=row["job"], artifact=row["artifact_sha"],
                pcb_sha256=row["file_sha"], first_arm=row["arm"], first_seed=row["seed"],
                eligible=not hold, hold=hold, primary_complete=complete,
                primary_missing=" | ".join(measurement.get("missing", ["no paired record"])),
                fv_complete=row.get("fv_complete", False), reference_mm=" ".join(map(str, pitches)),
                part_W=math.fsum(spec["part_W"].values()), film=spec["h_W_m2K"],
                portable=(" | ".join(score["issues"]) or "ok") if score else "native hold")
    if score:
        for k in ("seconds", "cpu_s", "worker_peak_KiB"):
            info[k] = score[k]
    if portable_values:
        t, w = portable_values["thermal"], portable_values["dc"]
        a, b = score["grid_mm"]
        info.update(prefix("portable_K", t))
        info.update(prefix("portable_W", w))
        info.update(portable_spread_K=t["high"]-t["low"], coarse_step_mm=a, fine_step_mm=b,
                    spacing_ratio=a/b, portable_area_mm2=score["board_mm2"][0],
                    coarse_mesh=score["mesh_sha256"][0], fine_mesh=score["mesh_sha256"][1],
                    max_balance=max(score["balance"]), max_residual=max(score["residual"]))
    if secondary:
        require(secondary["pitches"] == pitches and secondary["original_complete"] == complete
                and secondary["original_missing"] == measurement["missing"]
                and secondary["original_thermal"] == original.get("thermal_rise_K"),
                "inconsistent thermal scope")
        if len(pitches) == 2 and all(p in solved for p in pitches):
            samples = [solved[p] for p in pitches]
            require(secondary["secondary"] == interval(samples)
                    and secondary["includes_split"] ==
                    any(s["status"] == "passive split solved" for s in samples),
                    "sensitivity range differs from source grids")
        else:
            require(secondary["secondary"] is None, "unsupported secondary range")
    if not hold and len(pitches) == 2:
        sensitivity = secondary.get("secondary")
        if sensitivity:
            info.update(prefix("secondary_K", sensitivity))
            info.update(includes_split=secondary["includes_split"],
                        reference_area_mm2=solved[pitches[0]]["surface_mm2"])
            if portable_values:
                info["secondary_offset_K"] = t["median"] - sensitivity["median"]
        thermal = original.get("thermal_rise_K", {}).get("steady")
        if thermal and complete:
            info.update(prefix("primary_K", thermal))
            if portable_values:
                info["primary_offset_K"] = t["median"] - thermal["median"]
        for method, v in original.get("dc_W", {}).items():
            info.update(prefix(f"ref_W_{method}", v))
            if portable_values and v["median"] > 0:
                info[f"dc_gap_{method}_pct"] = 100*(w["median"]/v["median"] - 1)
    return dict(row=row, job=info, portable=portable_values, score=score,
                secondary=secondary, original=original, pitches=pitches)


def compare_pair(axis, context, signed, left, right):
    """Read the paired decision once, preserving all method-specific reversals."""
    q = dict(context, axis=axis, reference="unavailable", portable="unavailable", reason="")
    if left["job"]["hold"] or right["job"]["hold"]:
        return dict(q, result="ineligible", reason=left["job"]["hold"] or right["job"]["hold"])
    if q["same"] or q["duplicate"]:
        return dict(q, result="same_artifact" if q["same"] else "duplicate")
    if len(signed["common_mm"]) != 2:
        return dict(q, result="missing_reference", reason="two common reference grids unavailable")
    require(signed["common_mm"] == left["pitches"] == right["pitches"], "unmatched grids")
    if axis == "thermal_secondary":
        a, b = (s["secondary"].get("secondary") for s in (left, right))
        if a and b:
            q["reference"] = compare_intervals(a, b)
            q["includes_split"] = any(s["secondary"]["includes_split"] for s in (left, right))
            q.update(sensitivity_delta_low=a["low"]-b["high"],
                     sensitivity_delta_high=a["high"]-b["low"])
    else:
        key = "dc_W" if axis == "dc_primary" else "thermal_rise_K"
        a, b = (s["original"].get(key, {}) for s in (left, right))
        sign = across_methods(a, b)
        require(sign == signed["direction"].get(key, "unavailable"), "different primary decision")
        supported = set(a) == DC_METHODS if key == "dc_W" else signed["full"]
        if supported and sign != "unavailable":
            q["reference"] = sign
            for method in a:
                q[f"{method}_delta_low"] = a[method]["low"] - b[method]["high"]
                q[f"{method}_delta_high"] = a[method]["high"] - b[method]["low"]
    if q["reference"] == "unavailable":
        q["reason"] = "reference axis unavailable"
    if not left["portable"] or not right["portable"]:
        q["reason"] = " | ".join(s["job"]["portable"] for s in (left, right) if not s["portable"])
    elif axis != "dc_primary" and left["score"]["grid_mm"] != right["score"]["grid_mm"]:
        q["reason"] = "portable thermal spacing mismatch"
    else:
        key = "dc" if axis == "dc_primary" else "thermal"
        x, y = left["portable"][key], right["portable"][key]
        q.update(portable=compare_intervals(x, y), portable_delta_low=x["low"]-y["high"],
                 portable_delta_high=x["high"]-y["low"])
    q["result"] = outcome(q["reference"], q["portable"])
    return q


def comparisons(study, primary, lookup, samples):
    seen = set()
    for pair in primary["comparisons"]:
        if pair["scope"] != "paired" or not pair["selected"]:
            continue
        board, seed = pair["board"], pair["seed"]
        x, y = (lookup[board, seed, pair[side]] for side in ("left", "right"))
        left, right = (samples[r["job"]] for r in (x, y))
        a, b = x["artifact_sha"], y["artifact_sha"]
        require(x["case"] == y["case"] and (a == b) == pair["same"], "different matched case")
        arms = {x["arm"], y["arm"]}
        kind = "human" if "human" in arms else "parent" if "parent" in arms else "automatic"
        key = board, x["case"], tuple(sorted((a, b)))
        context = dict(study=study, board=board, seed=seed, left=x["arm"], right=y["arm"],
                       left_id=x["id"], right_id=y["id"], left_artifact=a, right_artifact=b,
                       kind=kind, same=a == b, duplicate=key in seen, primary_full=pair["full"],
                       reference_mm=" ".join(map(str, pair["common_mm"])))
        if left["job"]["eligible"] and right["job"]["eligible"]:
            seen.add(key)
        for axis in AXES:
            yield compare_pair(axis, context, pair, left, right)


def audit(root, report):
    root = root.resolve(strict=True)
    seal, primary, plan, specs, locked = verify_inputs(root)
    receipt = report.with_suffix(".receipt.json")
    proof = checked(receipt)
    package = proof["installed"]
    require(proof["inputs"] == seal and proof["output"] == sha(report)
            and package["version"] == "0.12.1" and package["wheel"] == WHEEL
            and package["program"] == ASSESSOR and package["workers"] == 1, "changed portable receipt")
    response = read(report)
    scores = check_records(seal, response)
    replay = response.get("replay", {})
    require(replay == proof.get("replay", {}) and replay.keys() <= scores.keys(),
            "unbound replay metadata")
    heat = heat_inputs(root, primary)
    support, lookup, samples = {}, {}, {}
    probes = []
    for pos, record in enumerate(primary["records"]):
        board, job = record["board"], record["job"]
        name = record["arm"] + "/" + record["id"]
        key = board, record["seed"], name
        require(key not in lookup, "repeated label")
        lookup[key] = record
        if board not in support:
            held = checked(root / "support" / (board + ".json"))
            require(held["program"] == sha(root.parent / "ref12" / "gates12.py")
                    and held["fieldplan"] == primary["fieldplan"]
                    and held["config"] == plan["boards"][board]["geometry"]
                    and held["lock"] == digest([r for r in locked if r["board"] == board]),
                    "stale support")
            support[board] = held
        selected = record["measurements"].get("paired", {})
        if selected:
            require(job in support[board]["groups"]["paired"]
                    and all(p in support[board]["selected"]["paired"] for p in selected["probe_mm"]),
                    "different paired scope")
        scope = {}
        if heat:
            s = heat[1]["records"][pos]
            require(all(s[k] == record[k] for k in ("job", "seed", "board", "arm", "id", "chosen", "strict"))
                    and s["artifact"] == record["artifact_sha"]
                    and s.get("submitted_human") == record.get("submitted_human"),
                    "different heat artifact")
            scope = s["scopes"].get("paired", {})
            require(bool(scope) == bool(selected), "missing heat scope")
        if job in samples:
            saved = samples[job]
            require(saved["row"]["measurements"] == record["measurements"]
                    and saved["secondary"] == scope and saved["job"]["hold"] == eligibility(record),
                    "contradictory repeated job")
            continue
        spec, loads = specs[job]
        cells, solved = check_grids(root, record, plan, spec, loads, heat, selected)
        probes.extend(cells)
        samples[job] = sample_job(root, record, selected, scope, spec, scores.get(job), solved)
        if job in replay:
            src = replay[job]
            require(src["artifact"] == record["artifact_sha"] and src["case"] == record["case"],
                    "incorrect replay artifact")
            samples[job]["job"].update(reused_from=src["study"], source_job=src["source_job"],
                                       source_receipt=src["receipt"])
    provenance = dict(study=root.name, primary=seal["primary"], portable=proof["output"],
                      portable_receipt=sha(receipt), portable_wrapper=proof["wrapper"],
                      manifest=seal["manifest"], fieldplan=PLAN, wheel=WHEEL)
    if heat:
        provenance.update(area=sha(root / "balance.json"), split=sha(root / "balance-split.json"))
    return (provenance, [s["job"] for s in samples.values()], probes,
            list(comparisons(root.name, primary, lookup, samples)))


def summarize(jobs, decisions):
    for board in sorted({r["board"] for r in jobs}):
        items = [r for r in jobs if r["board"] == board]
        unique = {r["artifact"]: r for r in items if r["eligible"]}
        supported = list(unique.values())
        base = dict(study=items[0]["study"], board=board, jobs=len(items),
                    eligible_artifacts=len(supported),
                    portable_ok=sum(r["portable"] == "ok" for r in supported),
                    primary_complete=sum(r["primary_complete"] for r in supported),
                    secondary=sum("secondary_K_low" in r for r in supported),
                    split=sum(r.get("includes_split", False) for r in supported))
        for k in ("primary_offset_K", "secondary_offset_K", "secondary_K_contact_span",
                  "secondary_K_grid_span", "portable_spread_K", "dc_gap_peec_pct",
                  "dc_gap_land_pct", "spacing_ratio"):
            values = [r[k] for r in supported if k in r]
            if values:
                base.update({f"{k}_{n}": f(values) for n, f in
                             (("min", min), ("median", median), ("max", max))})
        for axis in AXES:
            counts = Counter(r["result"] for r in decisions if r["board"] == board and r["axis"] == axis)
            metrics = ("agree", "opposite", "reference_overlap", "portable_overlap",
                       "both_overlap", "reference_method_reversal", "missing_reference",
                       "missing_portable", "same_artifact", "duplicate", "ineligible")
            yield dict(base, axis=axis, label_pairs=sum(counts.values()),
                       both_decisive=counts["agree"]+counts["opposite"],
                       **{k: counts[k] for k in metrics})


def compare(studies, out):
    require(not out.exists(), "use a new comparison directory")
    tables = {k: [] for k in ("sources", "jobs", "probes", "pairs", "summary")}
    seen = set()
    for folder, report in studies:
        root = Path(folder).resolve(strict=True)
        require(root.name not in seen and root.parent not in out.resolve().parents,
                "use distinct cohorts and an external output directory")
        seen.add(root.name)
        witness, jobs, probes, pairs = audit(root, Path(report))
        tables["sources"].append(witness)
        tables["jobs"].extend(jobs)
        tables["probes"].extend(probes)
        tables["pairs"].extend(pairs)
        tables["summary"].extend(summarize(jobs, pairs))
    out.mkdir(parents=True)
    hashes = {}
    for name, rows in tables.items():
        if not rows:
            continue
        path = out / (name + ".csv")
        with path.open("x", newline="", encoding="utf-8") as stream:
            fields = list(dict.fromkeys(k for row in rows for k in row))
            writer = csv.DictWriter(stream, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)
        hashes[path.name] = sha(path)
    save(out / "provenance.json", dict(program=sha(__file__), files=hashes, independent_grade=False))


def graph_stats(lines):
    """Count removable degree-two points on an integer lattice without rounding angles."""
    adjacent = {}
    repeated = 0
    for line in lines:
        for u, v in zip(line, line[1:]):
            if u == v:
                repeated += 1
                continue
            adjacent.setdefault(u, set()).add(v)
            adjacent.setdefault(v, set()).add(u)
    removable = 0
    for (x, y), neighbors in adjacent.items():
        if len(neighbors) != 2:
            continue
        (xa, ya), (xb, yb) = neighbors
        a, b, c, d = xa-x, ya-y, xb-x, yb-y
        if a*d == b*c and a*c + b*d < 0:
            removable += 1
    return set(adjacent), removable, repeated


def contours(root, wheel, board):
    """Diagnose a node refusal with no interior lattice lines. No temperature is solved."""
    root = root.resolve(strict=True)
    wheel_check(wheel, Path(__file__).with_name("grade_portable.py"))
    seal, primary, *_ = verify_inputs(root)
    choices = {r["job"]: row for r, row in zip(primary["records"], read(root / "audit.json"), strict=True)
               if r["board"] == board and r["job"] in seal["eligible"]}
    require(len(choices) == 1, "select a study with one native-eligible job on the requested board")
    job, row = next(iter(choices.items()))
    import numpy as np
    import shapely as sh
    from haslam_review.review import heat_mesh as fem
    from haslam_review.review.dc import Snapshot

    domain, metal, _ = fem.geometry(Snapshot(row["file"]))
    x, y, right, top = domain.bounds
    pitch = 2*max(right-x, top-y)
    require(fem.grid(domain, metal, pitch)["divisions"] == [1, 1], "unexpected diagnostic grid")
    try:
        fem.tessellate(domain, metal, pitch)
    except fem.GridBudget as exc:
        require(str(exc) == "thermal node budget exceeded", "another limit prevented the diagnostic")
    else:
        raise ValueError("minimum grid fits the node budget")
    # Replay only the geometry preceding that same refusal. Verify the actual
    # planar triangulation retains every noded boundary point and no others.
    lines = [domain.boundary, *(p.boundary for p in metal.values() if not p.is_empty)]
    network = fem.merge(lines)
    def lattice(coords):
        return [tuple(map(int, p)) for p in np.rint(coords/fem.SNAP)]
    vertices, count, duplicates = graph_stats(lattice(sh.get_coordinates(part))
                                               for part in sh.get_parts(network))
    cells = sh.get_parts(sh.polygonize([network]))
    cells = cells[sh.contains(domain, sh.point_on_surface(cells))]
    faces = sh.get_parts(sh.constrained_delaunay_triangles(cells))
    triangle = sh.get_coordinates(faces).reshape(-1, 4, 2)[:, :3].round(7)
    points, _ = fem.index_vertices(triangle.reshape(-1, 2), dtype=np.intp)
    require(vertices == set(lattice(points)) and len(vertices) == len(points), "graph differs from mesh")
    layers = len(metal)
    require(len(triangle)*layers <= 2*fem.MAX_UNKNOWNS and len(points)*layers > fem.MAX_UNKNOWNS,
            "inconsistent allocation refusal")
    require(sha(row["file"]) == seal["eligible"][job], "changed diagnostic board")
    print(json.dumps(dict(layers=layers, grid=[1, 1], budget=fem.MAX_UNKNOWNS,
                          vertices=len(points), unknowns=len(points)*layers, triangles=len(triangle),
                          consecutive_duplicates=duplicates, collinear_degree_two=count,
                          best_case_unknowns=(len(points)-count)*layers, precision_mm=fem.SNAP),
                     sort_keys=True))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("screen")
    run.add_argument("root", type=Path)
    run.add_argument("wheel", type=Path)
    run.add_argument("out", type=Path)
    run.add_argument("--reuse", nargs=2, action="append", default=[], metavar=("ROOT", "REPORT"))
    diagnose = sub.add_parser("contours")
    diagnose.add_argument("root", type=Path)
    diagnose.add_argument("wheel", type=Path)
    diagnose.add_argument("board")
    group = sub.add_parser("compare")
    group.add_argument("out", type=Path)
    group.add_argument("--study", nargs=2, action="append", required=True, metavar=("ROOT", "REPORT"))
    args = parser.parse_args()
    if args.command == "screen":
        screen(args.root, args.wheel, args.out, args.reuse)
    elif args.command == "contours":
        contours(args.root, args.wheel, args.board)
    else:
        compare(args.study, args.out)


if __name__ == "__main__":
    main()
