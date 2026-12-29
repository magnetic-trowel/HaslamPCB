# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Replay the reviewer against selected, already sealed independent spectra.

A private plan specifies receipt roots, fixture folders and paired arm names.
No layout edits, native programs, solver-side rankings or new reference runs.
"""
from collections import defaultdict
from pathlib import Path
import argparse
import json
import math
import statistics
import sys
import time

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"referee"))
import lock10 as lock

try:
    from haslam_review.review import dc, electric, loops, switching
except ModuleNotFoundError as exc:
    if exc.name != "haslam_review":
        raise
    from haslam.review import dc, electric, loops, switching


def selected(item, arms):
    root = Path(item["receipts"])
    manifest = lock.read(root/"manifest.json")
    signals = lock.read(root/"signals.json")
    if (signals["manifest_sha256"] != manifest["manifest_sha256"]
            or lock.digest(manifest["rows"]) != manifest["manifest_sha256"]):
        raise ValueError("unmatched manifest and spectral report")
    labels = [r for r in manifest["rows"] if r["chosen"]]
    if signals["labels"] != [{k:v for k,v in r.items() if k!="lock"} for r in labels]:
        raise ValueError("changed spectral labels")
    for board, folder in item["fixtures"].items():
        files = lock.fixture(folder)
        hashes = lock.hashes(files)
        matched = [r for r in labels if r["board"] == board and r["arm"] in arms]
        if not matched:
            raise ValueError("no selected fixture: "+board)
        for row in matched:
            key = row["job"]
            if (lock.digest(row["lock"]) != key or row["lock"]["fixture"] != hashes
                    or lock.digest(hashes) != row["case"]):
                raise ValueError("changed fixture")
            ref = signals["records"][key]
            native = lock.read(root/key/"native.json")
            stamp = native.pop("sha256")
            path = root/key/"native"/"refill.kicad_pcb"
            if (stamp != lock.digest(native) or native["job"] != key
                    or native["code"] != signals["programs"]["native"]
                    or not native["result"]["strict"] or not ref["strict"]
                    or lock.sha(path) != native["result"]["saved_sha256"]):
                raise ValueError("missing or stale physical board receipt")
            for ext in lock.SIDES:
                side = path.with_suffix(ext)
                if (lock.sha(side) if side.exists() else None) != native["result"]["rules"].get(ext):
                    raise ValueError("changed board sidecar")
            if not ref.get("spectra"):
                raise ValueError("missing reference field result")
            yield row, ref, path, files


def score_vector(drive, row, expected):
    """Account for opposite z conventions by transforming an *axial* vector."""
    ref = expected["magnetic"]
    grids = (np.asarray(ref["real_vectors_mm2"])+1j*np.asarray(ref["imag_vectors_mm2"]))*[-1., -1., 1.]
    v = grids.mean(axis=0)
    norm = ref["area_mm2"]["median"]
    if not norm or not np.linalg.norm(v):
        raise ValueError("null reference needs absolute comparison")
    def err(x):
        return dict(area_mm2=float(np.linalg.norm(x)), relative=abs(float(np.linalg.norm(x))/norm-1),
                    vector_relative=float(np.linalg.norm(x-v)/np.linalg.norm(v)))
    out = dict(reference=ref["area_mm2"], dc=err(np.asarray(drive["area_vector_mm2"])))
    for key, result in (("nominal", row), ("links", row["straight_links"])):
        by_n = {h["n"]: h for h in result["magnetic_harmonics"]}
        h = by_n[expected["n"]]
        if not math.isclose(h["rms_A"], expected["rms_A"], rel_tol=1.e-10, abs_tol=1.e-14):
            raise ValueError("mismatched current waveform")
        out[key] = dict(err(np.array(h["real_mm2"])+1j*np.array(h["imag_mm2"])),
                        closure_mm=h["closure_mm"], moment_A_mm2=h["source_moment_rms_A_mm2"])
    return out


def evaluate(row, ref, path, files, pitches):
    snap = dc.Snapshot(path)
    checks = lock.read(files["checks.json"])
    loads = lock.read(files["loads.json"])
    obs = lock.read(files["observations.json"]) if "observations.json" in files else {}
    for net, reference in ref["spectra"].items():
        point = reference["nominal"]
        request = checks["loops"][reference["loop"]]
        seen = []
        for pitch in pitches:
            start = time.process_time()
            unit = loops._one(snap, request, pitch, ac=True, passive=loads)
            if unit.get("unverified_links") or "error" in unit:
                raise ValueError(unit.get("error", "unverified package closure"))
            drive = unit["drive"]
            result = switching.pulse(drive["legs"], point, snap.thickness, drive["ac"])
            cpu = time.process_time()-start
            samples = {h["n"]:score_vector(drive, result, h) for h in reference["harmonics"]}
            seen.append(dict(pitch_mm=pitch, field_pitch_mm=drive["ac"]["patch_mm"],
                             cpu_seconds=cpu, samples=samples))
        victims = []
        if obs.get("victims"):
            panels = list(electric.sweep(snap, net, refine=True, observations=obs))
            for mode, data in ref["electric"][net].items():
                for victim, q in data["victims"].items():
                    if q.get("unavailable"):
                        raise ValueError("unresolved reference victim")
                    target = q["fixed_potential_peak_A"]
                    slope = point["swing_V"]/min(point["rise_s"], point["fall_s"])
                    field = {"fixed":"pF", "tracking":"tracking_pF"}[mode]
                    peaks = [p["coupling"][victim][field]*1.e-12*slope for p in panels]
                    victims.append(dict(net=victim, mode=mode, reference=target, estimates_A=peaks))
        yield dict(board=row["board"], seed=row["seed"], arm=row["arm"], source=net,
                   job=row["job"], case=row["case"], current_sha256=lock.digest(point), grids=seen, victims=victims)


def metrics(rows, arms):
    pairs = defaultdict(dict)
    stats = defaultdict(list)
    for row in rows:
        k = row["board"], row["seed"], row["source"], row["case"], row["current_sha256"]
        if row["arm"] in pairs[k]:
            raise ValueError("duplicate arm")
        pairs[k][row["arm"]] = row
        for g in row["grids"]:
            for h, sample in g["samples"].items():
                for method in ("nominal", "dc", "links"):
                    key = f"{g['pitch_mm']}mm/n{h}/{method}"
                    stats[key+"/magnitude"].append(sample[method]["relative"])
                    stats[key+"/vector"].append(sample[method]["vector_relative"])
        for vic in row["victims"]:
            for i, amp in enumerate(vic["estimates_A"]):
                stats[f"electric/{vic['mode']}/mesh{i}"].append(abs(amp/vic["reference"]["median"]-1))
    if not pairs:
        raise ValueError("no paired spectra")
    directions = defaultdict(list)

    def compare(key, ref_a, ref_b, differences):
        truth = np.sign(ref_a["median"]-ref_b["median"])
        certain = ref_a["low"] > ref_b["high"] or ref_b["low"] > ref_a["high"]
        signed = set(np.sign(differences))
        decision = signed.pop() if len(signed) == 1 else 0
        directions[key].append((certain, bool(decision), bool(decision and decision == truth)))

    for pair in pairs.values():
        if set(pair) != set(arms):
            raise ValueError("unpaired board, seed or operating point")
        a, b = [pair[k] for k in arms]
        for n in a["grids"][0]["samples"]:
            diffs = []
            for first, second in zip(a["grids"], b["grids"], strict=True):
                x, y = first["samples"][n], second["samples"][n]
                for mode in ("dc", "nominal", "links"):
                    change = x[mode]["area_mm2"]-y[mode]["area_mm2"]
                    compare(f"{first['pitch_mm']}mm/n{n}/{mode}", x["reference"], y["reference"], [change])
                    if mode != "dc":
                        diffs.append(change)
            compare(f"paired_drivers/n{n}", x["reference"], y["reference"], diffs)
        for x, y in zip(a["victims"], b["victims"], strict=True):
            if (x["net"], x["mode"]) != (y["net"], y["mode"]):
                raise ValueError("different victims")
            for i, (u, v) in enumerate(zip(x["estimates_A"], y["estimates_A"], strict=True)):
                compare(f"electric/{x['mode']}/mesh{i}", x["reference"], y["reference"], [u-v])

    def count(group):
        return dict(pairs=len(group), decided=sum(q[1] for q in group), correct=sum(q[2] for q in group))
    return dict(errors={k:dict(median=statistics.median(g), maximum=max(g), n=len(g)) for k,g in stats.items()},
                directions={k:dict(all=count(g), disjoint=count([q for q in g if q[0]])) for k,g in directions.items()})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    plan = lock.read(args.plan)
    arms = plan["arms"]
    if len(arms) != 2 or len(set(arms)) != 2 or not plan["pitches_mm"]:
        parser.error("specify two distinct arms and at least one pitch")
    rows = [r for item in plan["runs"] for entry in selected(item, arms)
            for r in evaluate(*entry, plan["pitches_mm"])]
    out = dict(summary=metrics(rows, arms), records=rows)
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(out, stream, allow_nan=False, indent=1)
