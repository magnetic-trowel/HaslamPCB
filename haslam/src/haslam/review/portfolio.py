# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Paired replay. Track all samples, even if a mesh budget stalls refinement."""
from .frontier import compare, _dominates
from .summary import digest, read_json
import math


def _present(rank):
    # An extreme per objective is a navigation aid. No weighted score.
    choices = {}
    for signature, group in rank["groups"].items():
        live = {k: r for k, r in group.items() if not r["dominated_by"]}
        choices[signature] = {
            "retained": sorted(live),
            "extremes": [min(live, key=lambda k: (live[k]["ranges"][i][1], k))
                         for i in range(len(rank["axes"]))] if live else [],
        }
    return choices


def _sample(row, metric):
    """Keep the sign and node counts even when ranking uses only magnitudes."""
    sample = {k:row[k] for k in ("pitch_mm", "nodes", "error", "sign_reversal", "same_node_counts") if k in row}
    value = row.get(metric)
    if type(value) in (float, int) and math.isfinite(value):
        sample["value"] = value
    else:
        sample.setdefault("error", "missing or invalid sample")
    for path in ("drive", "receiver"):
        if path in row:
            sample[path+"_nodes"] = {leg["net"]:leg["nodes"] for leg in row[path]["legs"]}
    return sample


def replay(keys, evaluate, axes, *, pitch=.125, attempts=4):
    """evaluate(key,pitch) must return a full report with refinement on a fixed board.

    Retry whole cohorts when the fine mesh repeats. Enlarge ranges with every
    matched observation so a coarser rerun cannot erase finer measurements.
    """
    keys = list(keys)
    if (len(set(keys)) != len(keys) or len(keys) < 2 or type(pitch) not in (int, float)
            or not math.isfinite(pitch) or pitch <= 0 or type(attempts) is not int or attempts < 1):
        raise ValueError("invalid comparison cohort or mesh budget")
    history, signatures, samples, blocked = [], {}, {}, {}
    for step in range(attempts):
        h = math.ldexp(pitch, step)
        reports = {key: evaluate(key, h) for key in keys}
        rank = compare(reports, axes)
        for key, reason in rank["unresolved"].items():
            if key not in rank["retryable"]:
                blocked[key] = reason
        trace = {}
        for key, report in reports.items():
            signature = digest([report.get(x) for x in (
                "solver_version", "loads_sha256", "checks_sha256", "assumptions", "intent",
                "design_sha256", "preserved_sha256", "board_sha256", "fill_inputs_sha256", "connectivity")])
            if signatures.setdefault(key, signature) != signature:
                raise ValueError("changed geometry or operating assumptions during replay")
            trace[key] = dict(board_sha256=report["board_sha256"], samples=[])
            for i, (section, name, metric) in enumerate(axes):
                row = (report["results"] if section == "results"
                       else report.get("checks", {}).get(section, {})).get(name, {})
                values = samples.setdefault((key, i), [])
                pair = [_sample(row, metric)]
                if section != "returns":
                    pair.append(_sample(row.get("refinement", {}), metric))
                trace[key]["samples"].append(pair)
                for sample, expected in zip(pair, (h, h/2)):
                    if sample.get("pitch_mm", expected) != expected:
                        raise ValueError(f"{key} inconsistent replay pitch on {name}")
                    if "value" in sample:
                        values.append(sample["value"])
                if values and min(values) < 0 < max(values):
                    blocked[key] = "sign reversal across samples"
        history.append(dict(pitch_mm=h, unresolved={**rank["unresolved"], **blocked}, trace=trace))
        if not set(rank["retryable"])-blocked.keys():
            break
    rank["unresolved"].update(blocked)
    rank["retryable"] = [key for key in rank["retryable"] if key not in blocked]
    for group in rank["groups"].values():
        for key in blocked:
            group.pop(key, None)
        for key, row in group.items():
            for i in range(len(axes)):
                v = list(map(abs, samples[key, i]))
                row["ranges"][i] = [min(v), max(v)]
        for key, row in group.items():
            row["dominated_by"] = [k for k, other in group.items() if k != key and
                                   _dominates(other["ranges"], row["ranges"])]
    return dict(history=history, ranking=rank, choices=_present(rank),
                scope="Observed sample ranges only. Signed trace follows axis order, coarse then fine. "
                      "Pitches are requested spacings. Confirm convergence and independent eligibility.")


def load(path):
    """Trusted local manifest. Keep editor eligibility separate from numerical ranking."""
    from pathlib import Path
    from .__main__ import inspect
    from .checks import analyze, protected
    from .session import Session
    from haslam.physics.incremental import quadratures

    spec = read_json(path)
    if not isinstance(spec, dict) or spec.keys() - {
            "boards", "axes", "loads", "checks", "pitch_mm", "attempts", "film", "baseline", "prefer", "intent"}:
        raise ValueError("expected boards, axes or baseline, loads, checks, pitch_mm, attempts, film, prefer or intent")
    request = spec.get("intent")
    if "intent" in spec and not isinstance(request,dict):
        raise ValueError("intent must be an inline JSON object")
    files = spec["boards"]
    if not isinstance(files, dict) or len(files) < 2 or not all(
            isinstance(v, str) and v for v in files.values()):
        raise ValueError("provide at least two named board paths")
    loads = spec.get("loads", {})
    checks = spec.get("checks", {})
    if not isinstance(loads, dict) or not isinstance(checks, dict):
        raise ValueError("expected named loads and checks")
    session = Session()
    if "baseline" in spec:
        from .trade import measure as assess, copper_identity, rank, record, verification
        if "axes" in spec or "attempts" in spec:
            raise ValueError("baseline comparison uses all available axes and one paired mesh check")
        if spec["baseline"] not in files or not loads:
            raise ValueError("provide explicit loads and name the unchanged baseline in boards")
        pitch = spec.get("pitch_mm",.125)
        if type(pitch) not in (int,float) or not math.isfinite(pitch) or pitch<=0:
            raise ValueError("provide a positive finite pitch")
        records, identities = {}, {}
        baseline = spec["baseline"]
        fixed = protected(checks)
        with quadratures():
            for key in dict.fromkeys([baseline,*files]):
                snapshot=session.snapshot(path.parent/Path(files[key]))
                report=assess(snapshot,loads,checks,pitch,spec.get("film"),request=request)
                records[key]=record(report)
                if key==baseline:
                    parent, stamp = snapshot,report["preserved_sha256"]
                elif report["preserved_sha256"]!=stamp:
                    from .access_guard import protected_changes
                    records[key]["protected_changes"]=protected_changes(parent,snapshot,fixed)
                identities[key]=copper_identity(snapshot)
        return verification(rank(records, spec["baseline"], prefer=spec.get("prefer","probe_W")), identities)
    if "prefer" in spec:
        raise ValueError("prefer requires an explicit baseline")
    fixed = protected(checks)

    def measure(key, pitch):
        snapshot = session.snapshot(path.parent / Path(files[key]))
        report = inspect(snapshot, loads, pitch=pitch, refine=True, film=spec.get("film"), fixed=fixed)
        if request is not None:
            from .access_guard import conflicts
            report["intent"] = request
            report["intent_conflicts"] = conflicts(snapshot,request,loads=loads)
        if checks:
            report["checks"] = analyze(snapshot, checks, pitch, True)
            report["checks_sha256"] = digest(checks)
        return report

    with quadratures():
        return replay(files, measure, spec["axes"], pitch=spec.get("pitch_mm", .125),
                      attempts=spec.get("attempts", 4))
