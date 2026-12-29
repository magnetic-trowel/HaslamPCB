# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Inspect local loss, signed pickup and magnetic sources in sealed receipts.

The diagnostics preserve physical units and signs. They never add a target,
radiated-emission prediction, inferred load or utility to the Pareto test.
"""
from __future__ import annotations

import argparse
import cmath
import math
from pathlib import Path

import lock10 as lock
import score10 as score
from run10 import independent, read_cached, fingerprint


def current_rms(n, point):
    """RMS amplitude of one harmonic from the two finite current ramps."""
    if type(n) is not int or n <= 0:
        raise ValueError("expected positive harmonic index")
    f = n*point["frequency_Hz"]

    def shape(seconds):
        x = math.pi*f*seconds
        return math.sin(x)/x if x else 1.
    phase = cmath.exp(-2j*math.pi*n*point["duty"])
    edges = shape(point["rise_s"]) - phase*shape(point["fall_s"])
    return point["current_A"]*abs(edges)/(math.sqrt(2.)*math.pi*n)


def sense_checks(dc):
    out = {}
    if not dc:
        return out
    for support in ("rails", "overlay_rails"):
        for net in dc.get(support, {}).values():
            for trial in net["samples"]:
                for name, sample in trial.get("sense", {}).items():
                    q = out.setdefault(name, dict(samples=[], residuals=[]))
                    q["samples"].extend((sample["V"], sample["reverse_V"]))
                    q["residuals"].append(sample["reciprocity"])
    return {name:dict(signed_V=score.interval(q["samples"]),
                      max_reciprocity_error=max(q["residuals"])) for name, q in out.items()}


def magnetic(drives):
    out = dict(partial_H=score.interval([s["copper_H"] for s in drives]))
    if all("moment" in s for s in drives):
        moments = [s["moment"] for s in drives]
        out.update(area_mm2=score.interval([s["norm_mm2"] for s in moments]),
                   real_vectors_mm2=[s["real_mm2"] for s in moments],
                   imag_vectors_mm2=[s["imag_mm2"] for s in moments],
                   max_closure_residual_mm=max(s["closure_mm"] for s in moments))
    return out


def loops(cfg, terminals):
    result = {}
    for name, spec in cfg["loops"].items():
        rows = [t["loops"][name] for t in terminals]
        entry = result[name] = dict(drive=magnetic([x["drive"] for x in rows]),
                                    closure=cfg["closure"][name])
        if "receiver" not in spec:
            continue
        entry["receiver"] = magnetic([x["receiver"] for x in rows])
        coupling = [x["coupling"] for x in rows]
        entry["mutual_H"] = score.interval([x[k] for x in coupling
                                          for k in ("copper_mutual_H", "reciprocal_H")])
        entry["shared_ohm"] = score.interval([x[k] for x in coupling
                                            for k in ("shared_ohm", "reciprocal_ohm")])
        for key in ("inductive_V", "shared_V"):
            if key in coupling[0]:
                entry[key] = score.interval([x[key] for x in coupling])
    return result


def spectra(field, terminals):
    cfg = field["inputs"]
    result = {}
    for source in cfg["drives"]:
        rows = [t["switching"][source] for t in terminals]
        point = cfg["points"]["nominal"][source]
        pulse = [x["pulse"]["nominal"] for x in rows]
        entry = result[source] = dict(
            loop=cfg["drives"][source], nominal=point, harmonics=[],
            copper_W=score.interval([p["loss_W"] for p in pulse]),
            estimated_tail_W=score.interval([p["upper_extrapolated_W"] for p in pulse]))
        for i, n in enumerate(field["harmonics"]):
            values = [x["samples"][i] for x in rows]
            hz = n*point["frequency_Hz"]
            if not all(x["frequency_Hz"] == hz for x in values):
                raise ValueError("frequency support changed")
            rms = current_rms(n, point)
            q = dict(n=n, frequency_Hz=hz, rms_A=rms, magnetic=magnetic(values))
            if "area_mm2" in q["magnetic"]:
                q["source_moment_rms_A_mm2"] = score.interval(
                    [x["moment"]["norm_mm2"]*rms for x in values])
            if all("transfer_ohm" in v for v in values):
                q["open_circuit_rms_V"] = score.interval(
                    [x["transfer_ohm"]["magnitude"]*rms for x in values])
            entry["harmonics"].append(q)
    return result


def electric(cfg, grids, summary):
    """Report source capacitance and signed reciprocal coupling separately."""
    out = {}
    for net in cfg["drives"]:
        if "electric/"+net in summary["missing"]:
            continue
        matrices = [g["static"][mode]["excitation"][net]
                    for g in grids for mode in ("full", "partial")]
        out[net] = {}
        for mode in matrices[0]["cases"]:
            response = [m["cases"][mode] for m in matrices]
            item = out[net][mode] = dict(
                moving=response[0]["moving"],
                effective_F=score.interval([s["equivalent_F"] for s in response]),
                victims={})
            for victim in cfg["observations"].get("victims", []):
                key = "victim_A/"+net+"/"+victim
                supported = summary["axes"].get(key, {}).get(mode)
                if not supported:
                    item["victims"][victim] = dict(unavailable=True)
                    continue
                mutual = [s["feedback"][victim]["signed_F"] for s in response]
                mutual += [math.fsum(m["matrix_F"][moving][victim] for moving in s["moving"])
                           for m,s in zip(matrices, response, strict=True)]
                swing = cfg["points"]["nominal"][net]["swing_V"]
                item["victims"][victim] = dict(
                    signed_mutual_F=score.interval(mutual),
                    absolute_charge_C_per_edge=score.interval([abs(c)*swing for c in mutual]),
                    fixed_potential_peak_A=supported)
    return out


def conductor(cfg, terminals):
    rows = [x["dc"] for x in terminals]
    out = {}
    for name, loads in cfg["loads"].items():
        entry = out[name] = dict(
            sourced_A=math.fsum(v for v in loads.values() if v > 0),
            loss_W=score.interval([q["by_net_W"][name] for q in rows]),
            drop_V=score.interval([q["drop_V"][name] for q in rows]))
        detail = [q["concentration"].get("driven", {}).get(name) for q in rows]
        if all(detail):
            entry.update(
                loss_weighted_rms_A_mm2=score.interval([q["loss_weighted_rms_A_mm2"] for q in detail]),
                plated_loss_W=score.interval([q["via_W"] for q in detail]),
                density_peaks=[q["density_peak"] for q in detail],
                via_current_peaks=[q["via_current_peak"] for q in detail],
                branch_loss_peaks=[q["branch_loss_peak"] for q in detail])
    return out


def pulse_by_net(cfg, terminals):
    result = {}
    for source in cfg["drives"]:
        grids = [t["switching"][source]["pulse"]["nominal"]["by_net_W"] for t in terminals]
        result[source] = {net:score.interval([g[net] for g in grids])
                          for net in sorted(grids[0]) if any(g[net] for g in grids)}
    return result


def profile(native, dc, field):
    s = score.metrics(native, dc, field)
    out = dict(strict=s["strict"], issues=s["issues"], missing=s["missing"],
               fv_sense=sense_checks(dc), status="incomplete")
    if not s["strict"]:
        out["status"] = "ineligible"
        return out
    if not field or "field" in s["missing"]:
        return out
    grids = field["grids"]
    cfg = field["inputs"]
    terms = [g["terminal"] for g in grids]
    out.update(status="partial" if s["missing"] else "complete",
               pitches_mm=[g["pitch_mm"] for g in grids],
               axes=s["axes"], dc=conductor(cfg, terms), pulse_W=pulse_by_net(cfg, terms),
               peec_sense_V={name:score.interval([t["dc"]["sense_V"][name] for t in terms])
                             for name in cfg["sense"]},
               loops=loops(cfg, terms), spectra=spectra(field, terms), electric=electric(cfg, grids, s),
               thermal=[q.get("thermal") for q in terms], thermal_assumptions=cfg["thermal"],
               peak_diagnostics=s["diagnostic"])
    return out


def report(root):
    independent()
    sealed = lock.read(root/"manifest.json")
    if sealed["manifest_sha256"] != lock.digest(sealed["rows"]):
        raise ValueError("invalid manifest")
    codes = {k:fingerprint(k) for k in ("native","dc","field")}
    labels, records = [], {}
    for row in sealed["rows"]:
        if not row["chosen"]:
            continue
        key = row["job"]
        if key != lock.digest(row["lock"]) or row["case"] != lock.digest(row["lock"]["fixture"]):
            raise ValueError("invalid case binding")
        labels.append({k:v for k,v in row.items() if k != "lock"})
        if key not in records:
            data = [read_cached(root/key, code, key, k) for k, code in codes.items()]
            if data[0] is None:
                raise ValueError("native checks missing")
            records[key] = profile(*data)
    return dict(labels=labels, records=records, programs=codes,
                scorer_sha256=lock.sha(score.__file__), profile_sha256=lock.sha(__file__),
                manifest_sha256=sealed["manifest_sha256"])


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("output", type=Path)
    args = ap.parse_args()
    result = report(args.output)
    lock.write(args.output/"signals.json", result)
    print(len(result["labels"]), "selected submissions,", len(result["records"]), "unique jobs")
