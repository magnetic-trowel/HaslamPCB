# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Matched, dimensioned evidence. Lower is preferable on every declared axis.

No weighted utility, target thresholds or aggregate physical score. A conditional
layout subtotal is a reporting projection of disjoint power terms at a single
operating point and does not include the rest of the converter.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from itertools import combinations
import math
from pathlib import Path
from statistics import median

import lock10 as lock
from run10 import read_cached, fingerprint


def interval(values):
    if not values or not all(type(x) in (float, int) and math.isfinite(x) for x in values):
        raise ValueError("expected finite, nonempty numerical support")
    return dict(low=min(values), high=max(values), median=median(values), count=len(values))


def finite_volume(data):
    """Report native and quantization-sensitive finite-volume envelopes."""
    primary = _contact_models(data)
    alt = data.get("overlay_rails", {})
    overlay = _contact_models(dict(data, rails={**data["rails"], **alt})) if alt else primary
    result = dict(primary, overlay=data.get("overlay", {}))
    def combine(first, second):
        return {**first, **{"overlay_"+k:v for k,v in second.items()}}
    for key in ("dc_W", "max_drop_V"):
        result[key] = combine(primary[key], overlay[key])
    for key in ("rail_W", "sense_V"):
        result[key] = {k:combine(v, overlay[key][k]) for k,v in primary[key].items()}
    for key in ("max_kcl", "max_energy"):
        result[key] = max(primary[key], overlay[key])
    return result


def _contact_models(data):
    """Sum like-for-like support, including the cases with no explicit via."""
    if not data.get("complete"):
        raise ValueError("incomplete independent DC support")
    rails, sense, totals, drops = {}, {}, {}, {}
    variants = ("land", "wall")
    for n, rail in data["rails"].items():
        by_contact = defaultdict(dict)
        for x in rail["samples"]:
            key = (x["pitch_mm"], *x["phase"])
            if "error" in x or key in by_contact[x["contact"]]:
                raise ValueError("bad FV sample")
            by_contact[x["contact"]][key] = x
        if len(by_contact["land"]) != 2*len(data["pitches_mm"]):
            raise ValueError("missing FV phases")
        if "wall" in by_contact and by_contact["wall"].keys() != by_contact["land"].keys():
            raise ValueError("incomplete wall sensitivity")
        rails[n] = {}
        for tag in variants:
            samples = by_contact.get(tag, by_contact["land"])
            rails[n][tag] = samples
            totals.setdefault(tag, defaultdict(float))
            drops.setdefault(tag, defaultdict(float))
            for key, x in samples.items():
                totals[tag][key] += x["loss_W"]
                drops[tag][key] = max(drops[tag][key], x["drop_V"])
                for identifier, probe in x["sense"].items():
                    sense.setdefault(identifier, {}).setdefault(tag, []).append(abs(probe["V"]))
    return dict(dc_W={k:interval(list(d.values())) for k,d in totals.items()},
                max_drop_V={k:interval(list(d.values())) for k,d in drops.items()},
                rail_W={n:{k:interval([p["loss_W"] for p in rows.values()]) for k, rows in tags.items()}
                        for n, tags in rails.items()},
                sense_V={k:{t:interval(a) for t, a in v.items()} for k, v in sense.items()},
                max_kcl=max(v["kcl_relative"] for d in rails.values() for r in d.values() for v in r.values()),
                max_energy=max(v["energy_relative"] for d in rails.values() for r in d.values() for v in r.values()))


def metrics(native, dc, field):
    axes, projected, missing = {}, {}, {}
    summary = dict(strict=native["strict"], issues=native["issues"],
                   opens=native["saved"]["opens"], errors=native["saved"]["errors"],
                   excluded_errors=native["saved"]["excluded_errors"],
                   original_opens=native["original"]["opens"],
                   original_errors=native["original"]["errors"],
                   refilled_clean=native["refill_clean"],
                   edit=(native["edit"] or {}).get("status"), axes=axes,
                   missing=missing, projection=projected)
    summary["manufacturing"] = dict(
        submitted_clean=native["submitted_clean"], geometry=native["geometry"],
        changed_fill_mm2=native["changed_fill_mm2"],
        normalized_zones=len(native["snapshots"]["refill"]["repaired_zones"]),
        netless_zones=len(native["snapshots"]["refill"]["netless_zone_ids"]),
        ignored_checks=sorted(d["key"] for d in native["saved"]["ignored"]),
        saved_warnings=native["saved"]["warnings"],
        excluded_warnings=native["saved"]["excluded_warnings"],
        nets=len(native["nets"]), loaded_nets=sum(n["loaded"] for n in native["nets"].values()),
        protected_nets=sum(n["protected"] for n in native["nets"].values()))
    if summary["manufacturing"]["netless_zones"]:
        missing["floating_metal"] = "unassigned filled zones need explicit electrical identity"
    if not native["strict"]:
        missing["native"] = "failed qualification" if native["refill_clean"] else "unclean refill"
        return summary
    if dc and dc["complete"]:
        summary["fv_pitches_mm"] = dc["pitches_mm"]
        cv = finite_volume(dc)
        summary.update(fv=cv)
        for key in ("dc_W", "max_drop_V"):
            axes[key] = dict(cv[key])
        for key, row in cv["sense_V"].items():
            axes["sense_V/"+key] = dict(row)
    else:
        missing["dc_W"] = "missing full FV support"
    if not field:
        missing["field"] = "not evaluated"
        return summary
    cfg = field["inputs"]
    grids = field["grids"]
    if len(grids) < 2 or len({g["mesh_sha256"] for g in grids}) != len(grids):
        missing["field"] = "at least two distinct grids required"
        return summary
    summary["field_support"] = dict(
        grids=[[g["pitch_mm"], g["nsub"]] for g in grids], harmonics=field["harmonics"],
        stackup_sha256=lock.digest(field["stackup"]))
    summary["coverage"] = dict(
        loaded_nets=sorted(cfg["loads"]), sense=sorted(cfg["sense"]),
        loops=sorted(cfg["loops"]), closed_loops=sorted(
            name for name, spec in cfg["closure"].items() if spec["complete"]),
        drives=sorted(cfg["drives"]), observations=cfg["observations"],
        thermal=cfg["thermal"], corners=sorted(cfg["points"]))
    terminals = [g.get("terminal") for g in grids]
    if not all(terminals):
        missing["field"] = [g.get("terminal_error") or g.get("topology_error") for g in grids]
    else:
        def add(name, items, model="peec"):
            axes.setdefault(name, {})[model] = interval(items)
        add("dc_W", [t["dc"]["loss_W"] for t in terminals])
        add("max_drop_V", [max(t["dc"]["drop_V"].values()) for t in terminals])
        add("concentration_A_mm2", [t["dc"]["concentration"]["loss_weighted_rms_A_mm2"]
                                     for t in terminals])
        summary["diagnostic"] = dict(
            via_peak_A=interval([t["dc"]["concentration"]["via_peak_A"] for t in terminals]),
            bar_peak_A_mm2=interval([t["dc"]["concentration"]["maximum_A_mm2"] for t in terminals]))
        for key in cfg["sense"]:
            add("sense_V/"+key, [abs(t["dc"]["sense_V"][key]) for t in terminals])
        if all("thermal" in t for t in terminals):
            add("thermal_rise_K", [t["thermal"]["rise_K"] for t in terminals], "steady")
        else:
            missing["thermal"] = [t.get("thermal_error") for t in terminals]
        for loop, closure in cfg["closure"].items():
            rows = [t["loops"][loop] for t in terminals]
            add("loop_H/"+loop, [x["drive"]["copper_H"] for x in rows])
            if closure["complete"]:
                add("loop_area_mm2/"+loop, [x["drive"]["moment"]["norm_mm2"] for x in rows])
            else:
                missing["loop_area_mm2/"+loop] = closure
            if "receiver" in cfg["loops"][loop]:
                for key in ("copper_mutual_H", "shared_ohm"):
                    add(key+"/"+loop, [abs(x["coupling"][key]) for x in rows])
        for source in cfg["drives"]:
            rows = [t["switching"][source] for t in terminals]
            add("switch_L_H/"+source, [x["samples"][0]["copper_H"] for x in rows])
            if all("moment" in x["samples"][0] for x in rows):
                add("switch_area_mm2/"+source, [x["samples"][0]["moment"]["norm_mm2"] for x in rows])
            if all("transfer_ohm" in x["samples"][0] for x in rows):
                add("transfer_ohm/"+source,
                    [x["samples"][0]["transfer_ohm"]["magnitude"] for x in rows])
            for k in cfg["points"]:
                add("pulse_W/"+source, [x["pulse"][k]["loss_W"] for x in rows], k)
    if cfg["drives"]:
        electrostatic(grids, cfg, axes, missing)
    if len(cfg["drives"]) == 1 and "dc_W" in axes:
        sw = next(iter(cfg["drives"]))
        pulse = axes.get("pulse_W/"+sw, {}).get("nominal")
        charge = axes.get("charge_W/"+sw, {})
        if pulse and charge:
            for scenario, energy in charge.items():
                projected[scenario] = {name:{k:math.fsum((values[k], pulse[k], energy[k]))
                                             for k in ("low", "median", "high")}
                                       for name,values in axes["dc_W"].items()}
    return summary

def electrostatic(grids, cfg, axes, missing):
    for source in cfg["drives"]:
        matrices = [g.get("static", {}).get(tag, {}) for g in grids for tag in ("full", "partial")]
        if not all("excitation" in d for d in matrices):
            missing["electric/"+source] = [q.get("error") for q in matrices]
            continue
        response = [d["excitation"][source] for d in matrices]
        for mode in response[0]["cases"]:
            modes = [d["cases"][mode] for d in response]
            axes.setdefault("charge_W/"+source, {})[mode] = interval(
                [s["group_swing_scale_W"] for s in modes])
            for victim in cfg["observations"].get("victims", []):
                key = "victim_A/"+source+"/"+victim
                data = [s["feedback"][victim] for s in modes]
                # Both Maxwell directions are needed to sign a mutual
                # capacitance. Keep the reciprocity spread in the interval.
                if not all(d["physical_sign"] for d in data):
                    missing[key+"/"+mode] = "nonphysical Maxwell sign"
                    continue
                point = cfg["points"]["nominal"][source]
                slew = point["swing_V"]/min(point["rise_s"], point["fall_s"])
                reverse = [[d["matrix_F"][k][victim] for k in s["moving"]]
                           for d, s in zip(response, modes)]
                if any(any(v > 0 for v in a) for a in reverse):
                    missing[key+"/"+mode] = "nonphysical reciprocal sign"
                    continue
                axes.setdefault(key, {})[mode] = interval(
                    [d["fixed_potential_peak_A"] for d in data] +
                    [abs(math.fsum(q))*slew for q in reverse])


def direction(x, y):
    if x["high"] < y["low"]:
        return "lower"
    if x["low"] > y["high"]:
        return "higher"
    if x["low"] == y["low"] == x["high"] == y["high"]:
        return "equal"
    return "overlap"


def compare_axis(a, b):
    if not a or a.keys() != b.keys():
        return "unavailable"
    signs = {direction(a[k], b[k]) for k in a}
    if "higher" in signs and "lower" in signs:
        return "reversal"
    if "overlap" in signs:
        return "overlap"
    return next(iter(signs-{"equal"}), "equal")


def compare(a, b):
    if a["case"] != b["case"] or (a["board"], a["seed"]) != (b["board"], b["seed"]):
        raise ValueError("unmatched conditions")
    result = dict(board=a["board"], seed=a["seed"], left=a["arm"], right=b["arm"],
                  both_clean=a["strict"] and b["strict"], direction={}, subtotal={})
    def done(reason):
        return dict(result, outcome=reason)
    if not result["both_clean"]:
        return done("left-only-clean" if a["strict"] else "right-only-clean" if b["strict"] else "neither-clean")
    if (a["job"] == b["job"] or
            a.get("artifact_sha256") and a["artifact_sha256"] == b.get("artifact_sha256")):
        return done("same-artifact")
    for key in ("fv_pitches_mm", "field_support"):
        if a.get(key) and b.get(key) and a[key] != b[key]:
            result["support_mismatch"] = key
            return done("incomplete")
    fields = a["axes"].keys() | b["axes"].keys()
    for key in sorted(fields):
        result["direction"][key] = compare_axis(a["axes"].get(key, {}), b["axes"].get(key, {}))
    for key in sorted(a["projection"].keys() | b["projection"].keys()):
        result["subtotal"][key] = compare_axis(a["projection"].get(key, {}), b["projection"].get(key, {}))
    signs = set(result["direction"].values())
    if a["missing"] or b["missing"] or not signs or "unavailable" in signs:
        return done("incomplete")
    if "reversal" in signs or {"lower", "higher"} <= signs:
        return done("tradeoff")
    if "overlap" in signs:
        return done("unresolved")
    if "lower" in signs:
        return done("left-dominates")
    if "higher" in signs:
        return done("right-dominates")
    return done("equal")


def score(root):
    root = Path(root)
    manifest = lock.read(root/"manifest.json")
    if manifest["manifest_sha256"] != lock.digest(manifest["rows"]):
        raise ValueError("changed sealed manifest")
    scores, groups = [], defaultdict(list)
    for rec in manifest["rows"]:
        if rec["job"] != lock.digest(rec["lock"]) or rec["case"] != lock.digest(rec["lock"]["fixture"]):
            raise ValueError("invalid case or job binding")
        values = []
        for stage in ("native", "dc", "field"):
            path = root/rec["job"]
            data = (read_cached(path, fingerprint(stage), rec["job"], stage)
                    if (path/(stage+".json")).is_file() else None)
            values.append(data)
        if values[0] is None:
            raise ValueError("missing native receipt")
        row = dict(metrics(*values), **{k:v for k,v in rec.items() if k != "lock"})
        row.update(stage=rec["lock"]["stage"], submitted_sha256=rec["lock"]["files"][lock.PCB],
                   artifact_sha256=lock.digest(rec["lock"]["files"]))
        scores.append(row)
        if row["chosen"]:
            groups[row["board"], row["seed"]].append(row)
    comparisons, fronts = [], []
    for pair, rows in sorted(groups.items()):
        dominated = set()
        for a,b in combinations(sorted(rows, key=lambda r:r["arm"]), 2):
            q = compare(a,b)
            comparisons.append(q)
            if q["outcome"] == "left-dominates":
                dominated.add(b["arm"])
            if q["outcome"] == "right-dominates":
                dominated.add(a["arm"])
        fronts.append(dict(board=pair[0], seed=pair[1],
            eligible=[r["arm"] for r in rows if r["strict"] and not r["missing"]],
            not_ruled_out=[r["arm"] for r in rows if r["strict"] and r["arm"] not in dominated],
            incomplete=[r["arm"] for r in rows if r["missing"]]))
    return dict(manifest_sha256=manifest["manifest_sha256"], score_sha256=lock.sha(__file__),
                candidates=scores,
                comparisons=comparisons, fronts=fronts)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("output", type=Path)
    args = ap.parse_args()
    report = score(args.output)
    lock.write(args.output/"scores.json", report)
    print(dict(Counter(c["outcome"] for c in report["comparisons"])))
