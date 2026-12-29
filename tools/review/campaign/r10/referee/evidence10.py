# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Audit expected measurements against immutable fixture declarations.

A field parser or scorer that omits a probe from every candidate could otherwise
produce internally consistent comparisons. Rebuild expectations from the
original inputs, including polarity, thermal contacts and switching corners.
"""
from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

import lock10 as lock
from run10 import fingerprint, independent, read_cached
import score10
import signals10


def declared(folder):
    folder = Path(folder)
    def optional(name):
        path = folder/(name+".json")
        return lock.read(path) if path.is_file() else {}

    loads = lock.read(folder/"loads.json")
    checks = lock.read(folder/"checks.json")
    probes, loops = checks.get("sense", {}), checks.get("loops", {})
    switching = optional("switching").get("nodes", {})
    victims = optional("observations").get("victims", [])
    thermal = optional("thermal")
    axes = {"dc_W","max_drop_V","concentration_A_mm2","thermal_rise_K"}
    axes.update("sense_V/"+n for n in probes)
    for name, loop in loops.items():
        axes.update(("loop_H/"+name,"loop_area_mm2/"+name))
        if "receiver" in loop:
            axes.update(("shared_ohm/"+name,"copper_mutual_H/"+name))
    drives, points = {}, {}
    for net, source in switching.items():
        drive = drives[net] = source["drive"]
        axes.update(("switch_L_H/"+net,"switch_area_mm2/"+net,"pulse_W/"+net,"charge_W/"+net))
        if "receiver" in loops[drive]:
            axes.add("transfer_ohm/"+net)
        axes.update("victim_A/"+net+"/"+v for v in victims)
        for corner in source["corners"]:
            by_net = points.setdefault(corner["name"], {})
            if net in by_net:
                raise ValueError("ambiguous switching corner")
            by_net[net] = corner
    return dict(axes=sorted(axes), loads=loads, sense=probes, loops=loops, drives=drives,
                points=points, victims=victims, thermal=thermal)


def omissions(spec, metrics, inputs, signal):
    axes = metrics["axes"]
    issues = []
    for key in ("loads","sense","loops","drives","points"):
        if inputs.get(key) != spec[key]:
            issues.append("field "+key)
    if inputs.get("observations", {}).get("victims", []) != spec["victims"]:
        issues.append("victim list")
    declared_heat = spec["thermal"]
    actual_heat = inputs.get("thermal", {})
    if declared_heat and actual_heat != declared_heat:
        issues.append("thermal contract")
    if not declared_heat and actual_heat.get("part_W"):
        issues.append("undeclared package heat")
    for name in ("dc_W","max_drop_V", *("sense_V/"+n for n in spec["sense"])):
        variants = {"land","wall","overlay_land","overlay_wall","peec"}
        if set(axes.get(name, {})) != variants:
            issues.append("DC support "+name)
    for net in spec["drives"]:
        if set(axes.get("pulse_W/"+net, {})) != set(spec["points"]):
            issues.append("pulse corners "+net)
    for name in spec["axes"]:
        if not axes.get(name):
            issues.append("missing axis "+name)
    for name in sorted(axes.keys()-set(spec["axes"])):
        issues.append("undeclared axis "+name)
    if signal is not None:
        if signal.get("status") != "complete":
            issues.append("incomplete signals")
        for key, declaration in (("dc","loads"), ("peec_sense_V","sense"),
                                 ("fv_sense","sense"), ("loops","loops"), ("spectra","drives")):
            if set(signal.get(key, {})) != set(spec[declaration]):
                issues.append("signals "+key)
    return issues


def audit(root, source, chosen=False):
    independent()
    source_sha = lock.sha(source)
    manifest = lock.read(root/"manifest.json")
    rows = [q for q in lock.read(source) if q["chosen"] or not chosen]
    if lock.seal(rows) != manifest:
        raise ValueError("source does not match sealed experiment")
    scores = lock.read(root/"scores.json")
    signals = lock.read(root/"signals.json")
    for report in (scores,signals):
        if report["manifest_sha256"] != manifest["manifest_sha256"]:
            raise ValueError("report references another experiment")
    labels = [{k:v for k,v in x.items() if k != "lock"} for x in manifest["rows"] if x["chosen"]]
    if signals["labels"] != labels:
        raise ValueError("changed selection labels")
    if (scores["score_sha256"] != lock.sha(score10.__file__)
            or signals["scorer_sha256"] != scores["score_sha256"]
            or signals["profile_sha256"] != lock.sha(signals10.__file__)):
        raise ValueError("unexpected scoring or profile implementation")
    expected = {x["job"] for x in labels}
    if set(signals["records"]) != expected:
        raise ValueError("missing or extra chosen signal records")

    programs = {k:fingerprint(k) for k in ("native","dc","field")}
    if signals["programs"] != programs:
        raise ValueError("evaluate against the frozen implementations")
    cases, declarations, jobs = {}, {}, {}
    for row, ref, candidate in zip(rows,manifest["rows"],scores["candidates"],strict=True):
        if any(candidate[k] != v for k,v in ref.items() if k != "lock"):
            raise ValueError("changed candidate mapping")
        case, job = ref["case"], ref["job"]
        if case not in declarations:
            spec = declarations[case] = declared(row["data"])
            cases[case] = dict(board=ref["board"], axes=spec["axes"], nets=len(spec["loads"]),
                               taps=len(spec["sense"]), loops=len(spec["loops"]),
                               waveforms=len(spec["drives"]))
        summary = ("axes","strict","missing","projection")
        digest = lock.digest({key:candidate[key] for key in summary})
        if job in jobs:
            if jobs[job]["summary_sha256"] != digest:
                raise ValueError("inconsistent alias")
            continue
        native,dc,field = [read_cached(root/job,code,job,k) for k,code in programs.items()]
        if native is None:
            raise ValueError("missing native packet")
        metrics = score10.metrics(native,dc,field)
        if any(candidate[k] != metrics[k] for k in summary):
            raise ValueError("stored candidate summary differs from receipts")
        signal = signals["records"].get(job)
        if signal is not None and signal != signals10.profile(native,dc,field):
            raise ValueError("stored signal summary differs from receipts")
        status, issues = "ineligible", []
        if native["strict"]:
            issues = omissions(declarations[case],metrics,field["inputs"] if field else {},signal)
            status = "unsupported" if issues or metrics["missing"] else "complete"
        jobs[job] = dict(case=case,chosen=job in expected,status=status,issues=issues,
                         missing=metrics["missing"],summary_sha256=digest)
    if lock.sha(source) != source_sha or lock.seal(rows) != manifest:
        raise ValueError("sources changed during audit")
    return dict(manifest_sha256=manifest["manifest_sha256"], source_sha256=source_sha,
                audit_sha256=lock.sha(__file__),cases=cases,jobs=jobs)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("primary",type=Path)
    ap.add_argument("source",type=Path,help="original submission manifest with fixture paths")
    ap.add_argument("output",type=Path)
    ap.add_argument("--chosen",action="store_true",help="match a --chosen input filter")
    args = ap.parse_args()
    data = audit(args.primary,args.source,args.chosen)
    lock.write(args.output,data)
    counts = Counter(q["status"] for q in data["jobs"].values())
    print(dict(counts))
    raise SystemExit(int(bool(counts["unsupported"])))
