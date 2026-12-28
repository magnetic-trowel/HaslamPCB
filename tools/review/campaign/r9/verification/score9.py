# SPDX-License-Identifier: GPL-3.0-or-later
"""Summarize sealed R9 cold evidence. No edits, optimizer scores or selections."""
from __future__ import annotations

import argparse
from collections import defaultdict
import itertools
import math
from pathlib import Path
from statistics import median

import cold8
import fv8
import measure9 as m
import matrix9
import verify


def interval(values):
    """An observed envelope, not an error bound or confidence interval."""
    if not values or any(type(v) not in (int, float) or not math.isfinite(v) for v in values):
        raise ValueError("missing or nonfinite measurement")
    lo, hi = min(values), max(values)
    return dict(low=lo, high=hi, median=median(values), count=len(values),
                span_fraction=(hi-lo) / max(abs(lo), abs(hi)) if hi or lo else 0.)


def dc(a):
    native, loads = a["native"], a["config"]["loads"]
    if not native["dc"] or not all(native["distinct_mesh"].values()):
        raise ValueError("DC triangle meshes missing or repeated")
    samples = list(native["dc"].values())
    fv = a["finite_volume"]
    if "error" in fv or set(fv["nets"]) != set(loads):
        raise ValueError(fv.get("error", "finite-volume rail set changed"))
    if (fv["board_sha256"] != native["refilled_sha256"] or
            fv["loads_sha256"] != a["key"]["fixture"]["files"]["loads.json"]):
        raise ValueError("finite-volume board or probe identity changed")
    support_required = {(h, tuple(phase)) for h in a["key"]["fv_mm"] for phase in fv8.PHASES}
    totals = defaultdict(float)
    nets = {}
    for net, inj in loads.items():
        tri = [s["nets"][net] for s in samples]
        alt = fv["nets"][net]
        if not alt["complete"] or alt["injection_A"] != inj or any(t["injection_A"] != inj for t in tri):
            raise ValueError(f"changed or unavailable current probes on {net}")
        rows = alt["samples"]
        support = {(r["pitch_mm"], tuple(r["phase"])) for r in rows}
        if len(rows) != len(support) or support != support_required:
            raise ValueError(f"missing or repeated FV samples on {net}")
        for r in rows:
            totals[r["pitch_mm"], tuple(r["phase"])] += r["loss_W"]
        for t in tri:
            for v in ("source_power_W", "dissipated_W"):
                if not math.isclose(t[v], t["loss_W"], rel_tol=1e-5):
                    raise ArithmeticError("terminal power mismatch")
        nets[net] = dict(triangle_W=interval([t["loss_W"] for t in tri]),
                         fv_W=interval([t["loss_W"] for t in rows]),
                         via_W=interval([t["via_loss_W"] for t in tri]),
                         loss_W=interval([t["loss_W"] for t in tri+rows]),
                         triangle_drop_V=interval([t["drop_V"] for t in tri]),
                         fv_drop_V=interval([t["drop_V"] for t in rows]),
                         fv_max_energy_relative=max(t["energy_relative"] for t in rows),
                         fv_max_kcl_relative=max(t["kcl_relative"] for t in rows))
    tri = [s["sum_probe_loss_W"] for s in samples]
    out = dict(nets=nets, triangle_W=interval(tri), fv_W=interval(list(totals.values())),
               loss_W=interval(tri+list(totals.values())), legs=[])
    loops = [s["loop"] for s in samples]
    if len(a["config"]["drives"]) == 1 and all("legs" in s for s in loops):
        sw = next(iter(a["config"]["drives"]))
        c = a["config"]["points"]["nominal"][sw]
        ac2 = c["current_A"]**2 * c["duty"] * (1-c["duty"])
        out.update(area_mm2=interval([s["area_mm2"] for s in loops]),
                   closure_mm=max(s["closure_residual_mm"] for s in loops))
        for i, leg in enumerate(a["config"]["drives"][sw]):
            r = [s["legs"][i]["unit_power_W"] for s in loops]
            out["legs"].append(dict(drive=leg, R_ohm=interval(r),
                                    rectangular_cold_W=interval([x*ac2 for x in r])))
    return out


def observations(ev, key, source=None):
    rows = [o for o in ev["observations"] if o["id"] == key and (
        not source or o["scope"].get("source") == source)]
    for o in rows:
        v = o["values"]
        if (any(o.get(k) for k in ("open", "implausible", "invalid", "invalid_why")) or
                len(v) != ev["capabilities"]["plan"]["corners"] or
                any(not isinstance(x, (int, float)) or not math.isfinite(x) for x in v)):
            raise ValueError(f"invalid {key} observation")
    return rows


def close(x, y):
    # Arithmetic identity only. This is never applied to competing designs.
    return math.isclose(x, y, rel_tol=1e-10)


def receiver(observation, corner, c, index):
    """Check the full model and also replay the specified rectangular commutation.

    Each transfer is the layout excess over the same ideal-copper circuit.
    Preserve the signed mutual term. Fundamental and edge magnitudes add
    conservatively, without applying a receiver-specific budget or limit.
    """
    transfer = observation["transfer"]
    fund, edge = transfer["fund"], transfer["edge"]
    if not close(fund["f_Hz"], c["frequency_Hz"]) or not m.positive(edge["f_Hz"]):
        raise ValueError("different receiver excitation")
    z = abs(complex(*fund["z"]))
    mutual = edge["z"][1] / (2*math.pi*edge["f_Hz"])
    peak = corner.get("I_pk_A",corner["I_A"])
    vf = z * (2/math.pi) * abs(math.sin(math.pi*corner["D"])) * corner["I_A"]
    ve = abs(mutual) * peak / corner["t_i_s"]
    if not close(vf+ve, observation["values"][index]):
        raise ArithmeticError("transfer and receiver voltages disagree")
    rf = z * (2/math.pi) * abs(math.sin(math.pi*c["duty"])) * c["current_A"]
    re = abs(mutual) * c["current_A"] / min(c["rise_s"], c["fall_s"])
    return dict(observer=observation["scope"]["observer"], nets=sorted(observation["scope"]["to_nets"]),
                fundamental_ohm=z, signed_mutual_H=mutual, edge_Hz=edge["f_Hz"],
                circuit_fundamental_V=vf, circuit_edge_V=ve, circuit_pickup_V=vf+ve,
                declared_fundamental_V=rf, declared_edge_V=re, declared_pickup_V=rf+re)


def static_metrics(st, sw, c, victims):
    if "error" in st:
        raise ValueError(st["error"])
    topo = st.get("topology")
    if topo is None or any(topo.get(k) for k in ("joins", "unresolved", "not_bridged")):
        raise ValueError("unresolved electrostatic connectivity")
    out = {}
    for method in ("full", "partial"):
        col = st["nets"][sw][method]
        q = m.charged(col, c)
        if col["residual"] > col["tolerance"] or col["world_F"] < 0:
            raise ValueError("unresolved Maxwell column")
        out[method] = dict(C_F=q["C_F"], hard_cycle_W=q["hard_cycle_W"],
                           hard_turnon_W=q["hard_turnon_W"], Q_edge_C=q["Q_edge_C"],
                           peak_displacement_A=q["peak_displacement_A"], residual=col["residual"],
                           nonphysical_offdiag_F=col["positive_offdiag_F"],
                           victim_A={n:q["induced_A"].get(n) for n in sorted(victims)})
    return out


def sample(ev, st, sw, source, c, index=0, observers=None):
    """Validate all source and harmonic receipts, keep unrelated physical terms separate."""
    if "error" in ev:
        raise ValueError(ev["error"])
    issues = cold8.field_issues(ev)
    if issues:
        raise ValueError(str(issues))
    row, = [r for r in ev["cells"] if r["source"] == source]
    win = row.get("window") or {}
    if not win.get("refined") or not win.get("skin") or win.get("dropped_injection") != 0.:
        raise ValueError("missing refined copper loss or truncated drive")
    actual = ev["corners"][source]
    q = actual[index]
    wanted = dict(f_sw_Hz=c["frequency_Hz"], V_V=c["swing_V"], I_A=c["current_A"],
                  t_i_s=min(c["rise_s"], c["fall_s"]))
    if not all(close(q[k], v) for k,v in wanted.items()):
        raise ValueError("different excitation from declared scenario")
    if not close(ev["bands"][source]["fund"], c["frequency_Hz"]):
        raise ValueError("wrong fundamental")
    hs = row["R_harmonics"]
    if [h["n"] for h in hs] != [1,3,5] or any(
            round(h["n"]*q["f_sw_Hz"]/1e6, 4) != h["f_MHz"] for h in hs):
        raise ValueError("missing or shifted harmonics")
    loss, = observations(ev, "loss.loop_ac", source)
    if loss["scope"].get("R_from") != "cell window":
        raise ValueError("missing AC refinement")
    legacy = m.pulse_loss(dict(c, duty=q["D"], rise_s=q["t_i_s"], fall_s=q["t_i_s"]), hs)
    if not close(legacy, loss["values"][index]):
        raise ArithmeticError("harmonic sum differs from full solver")
    pulse = m.pulse_loss(c, hs)
    cap, = observations(ev, "loss.swnode", source)
    retained = st["nets"][sw]["full"]["legacy_retained_F"]
    if not (close(retained, cap["scope"]["C_sw_F"]) and
            close(cap["values"][index], .5*retained*q["V_V"]**2*q["f_sw_Hz"])):
        raise ArithmeticError("switch-node column differs from full solver")
    pickups = observations(ev, "pickup.peak", source)
    victims = {n for o in pickups for n in o["scope"]["to_nets"]}
    static = static_metrics(st, sw, c, victims)
    term, = observations(ev, "loss.loop", source)
    i_pk = q.get("I_pk_A", q["I_A"])
    full = dict(L_nH=row["L_loop_nH"], R_mohm=[h["R_mohm"] for h in hs],
                peak_A=i_pk, current_edge_s=q["t_i_s"], internal_voltage_edge_s=q["t_v_s"],
                edge_band_Hz=ev["bands"][source]["edge"], duty_used=q["D"], duty_agrees=close(q["D"],c["duty"]),
                legacy_AC_W=legacy, pulse_W=pulse, pulse799_W=m.pulse_loss(c, hs, 799),
                legacy_charge_W=cap["values"][index], global_turnoff_W=term["values"][index],
                local_turnoff_W=.5*row["L_loop_nH"]*1e-9*i_pk**2*q["f_sw_Hz"],
                overshoot_V=row["overshoot_V"]["corners"][index], cell_pitch_mm=win["pitch"],
                global_pitch_mm=ev["mesh"]["pitch_mm"], static=static)
    for key, axis in (("pickup.peak","pickup_V"),("loss.copper_ac","ripple_W"),
                      ("temp.junction","max_temp_C"),("loss.copper","backend_hot_copper_W")):
        if c["name"] != "nominal" and key in ("temp.junction","loss.copper"):
            continue
        obs = observations(ev, key, source if key in ("pickup.peak","loss.copper_ac") else None)
        if obs:
            full[axis] = max(abs(o["values"][index]) for o in obs)
            full[axis+"_worst_part_corner"] = max(abs(x) for o in obs for x in o["values"])
    full["observer_id"] = sorted(cold8._scope(o) for o in pickups)
    full["receivers"] = [receiver(o, q, c, index) for o in pickups]
    if pickups:
        full["declared_pickup_V"] = max(r["declared_pickup_V"] for r in full["receivers"])
    if observers is not None:
        full["electrostatic_receivers"] = {}
        for model in ("full","partial"):
            columns = st["response"][model]["columns"]
            if any(col["residual"] > col["tolerance"] for col in columns.values()):
                raise ValueError("unresolved observer column")
            full["electrostatic_receivers"][model] = matrix9.sensitivity(columns, sw, observers, c)
    return full


def reduce_case(samples):
    if len({r["global_pitch_mm"] for r in samples}) != len(samples):
        raise ValueError("repeated global mesh")
    if len({r["cell_pitch_mm"] for r in samples}) != len(samples):
        raise ValueError("repeated cell mesh")
    if len({tuple(r["observer_id"]) for r in samples}) != 1:
        raise ValueError("receiver set changed with pitch")
    out = {k:interval([r[k] for r in samples]) for k in (
        "L_nH", "pulse_W", "overshoot_V", "pickup_V", "declared_pickup_V", "ripple_W", "local_turnoff_W",
        "legacy_charge_W", "max_temp_C", "backend_hot_copper_W")
        if all(k in r for r in samples)}
    out["pulse_W"] = interval([r[k] for r in samples for k in ("pulse_W", "pulse799_W")])
    # Separate the receiver-specific response from the largest magnetic
    # estimate over *all* observed receivers. E.g. FB and EN can differ.
    receivers = defaultdict(list)
    for s in samples:
        for r in s["receivers"]:
            receivers[r["observer"],tuple(r["nets"])].append(r)
    if any(len(rows) != len(samples) for rows in receivers.values()):
        raise ValueError("missing or repeated transfer at an observer")
    out["receivers"] = [dict(
        observer=name, nets=list(nets),
        **{k:interval([x[k] for x in rows]) for k in (
            "fundamental_ohm","edge_Hz","signed_mutual_H",
            "circuit_pickup_V","declared_fundamental_V","declared_edge_V","declared_pickup_V")})
        for (name,nets),rows in sorted(receivers.items())]
    cols = [x for r in samples for x in r["static"].values()]
    out.update({k:interval([x[k] for x in cols]) for k in
                ("C_F", "hard_cycle_W", "Q_edge_C", "peak_displacement_A")})
    if all(x["victim_A"] and all(v is not None for v in x["victim_A"].values()) for x in cols):
        out["victim_A"] = interval([max(x["victim_A"].values()) for x in cols])
    if all("electrostatic_receivers" in r for r in samples):
        projections = [p for r in samples for p in r["electrostatic_receivers"].values()]
        out["feedback"] = {}
        for mode in projections[0]["cases"]:
            states = [p["cases"][mode] for p in projections]
            sensitivity = {}
            for n in states[0]["feedback"]:
                estimates = [row["feedback"][n] for row in states]
                if all(q["physical_sign"] for q in estimates):
                    sensitivity[n] = {k:interval([q[k] for q in estimates]) for k in
                                      ("signed_F","absolute_C_per_edge","fixed_potential_peak_A")}
                else:
                    sensitivity[n] = None
            out["feedback"][mode] = dict(victims=sensitivity,
                group_C_F=interval([q["equivalent_F"] for q in states]))
        out["reciprocity_max_F"] = max((v["delta_F"] for p in projections
                                        for v in p["reciprocity"]), default=0.)
    return out


def prescribed(cfg, rows):
    """Independent all-contact EM solve using only the declared terminal drives."""
    pulses, detail = {}, {}
    for sw, drive in cfg["drives"].items():
        expected = defaultdict(float)
        for _,a,b in drive:
            expected[a] += 1.
            expected[b] -= 1.
        c = cfg["points"]["nominal"][sw]
        values = [s["drives"][sw] for s in rows]
        if any(r["injection_A"] != expected for r in values):
            raise ValueError("wrong prescribed loop current")
        impulses = []
        for item in values:
            hs = item["harmonics"]
            if [v["Hz"] for v in hs] != [k*c["frequency_Hz"] for k in (1,3,5)]:
                raise ValueError("wrong prescribed frequencies")
            samples = [dict(f_MHz=v["Hz"]/1e6,R_mohm=v["watts"]*1000) for v in hs]
            if not close(m.pulse_loss(c,samples), item["nominal_pulse_W"]):
                raise ValueError("wrong supplied pulse energy")
            impulses.append(item["nominal_pulse_W"])
        pulses[sw] = interval(impulses)
        detail[sw] = dict(drive=drive, injection_A=dict(expected),
                          harmonics=[r["harmonics"] for r in values])
    energy = [r["energy_relative"] for s in rows
              for r in [s["dc"], *[q for d in s["drives"].values() for q in d["harmonics"]]]]
    return dict(DC_W=interval([s["dc"]["watts"] for s in rows]),
                energy_relative=interval(energy)["high"], pulse_W=pulses, detail=detail,
                unassigned_DC_W=interval([s["dc"]["unconnected_island_W"] for s in rows]),
                by_net_W={n:interval([s["dc"]["by_net_W"][n] for s in rows]) for n in cfg["loads"]})


def nominal_subtotal(result):
    """Only explicitly disjoint terms. This quantity does not predict converter efficiency."""
    nodes = result["cases"]["nominal"]["nodes"]
    if len(nodes) != 1:
        # Different loops may be correlated. Do not add independent estimates.
        return None
    sw, node = next(iter(nodes.items()))
    ac = node["metrics"]["pulse_W"]
    charge = node["metrics"]["hard_cycle_W"]
    dc = result["dc"]
    direct = result.get("prescribed")
    triples = {"triangle":(dc["triangle_W"],ac,charge), "fv":(dc["fv_W"],ac,charge)}
    if direct:
        triples["terminal"] = (direct["DC_W"],direct["pulse_W"][sw],charge)
    if "drill_wall" in result:
        triples["drill_wall"] = (result["drill_wall"]["fv_W"],ac,charge)
    return {name:{k:math.fsum(t[k] for t in terms) for k in ("low","median","high")}
            for name,terms in triples.items()}


def field_only(a, grids):
    """Save independently available terms even if the coupled model fails.

    Never promote this diagnostic to a complete circuit observation.
    """
    result = {}
    observers = a["config"].get("observations") or {}
    for sw,c in a["config"]["points"]["nominal"].items():
        panels = []
        for h in grids:
            panels.extend(static_metrics(a["static"][h],sw,c,observers.get("victims",[])).values())
        result[sw] = {key:interval([p[key] for p in panels]) for key in
                      ("C_F","hard_cycle_W","Q_edge_C","peak_displacement_A")}
    return result


def summarize(a, *, nominal_only=False):
    if a.get("status") != "done":
        raise ValueError("board not sealed")
    n, cfg = a["native"], a["config"]
    result = dict(board=a["key"]["board"], pcb_sha256=n["input_sha256"], refilled_sha256=n["refilled_sha256"],
                  scope=a["key"].get("scope","all"), field_mm=a["key"]["field_mm"],
                  fv_mm=a["key"]["fv_mm"], cpu_s=a["cpu_s"],
                  measurement_cache=a.get("measurements", []),
                  native={k:n[k] for k in ("clean", "strict", "original", "errors", "opens", "excluded_errors",
                                            "contract_issues", "geometry", "via", "warnings", "ignored")},
                  provenance=a["key"]["fixture"]["source"], seconds=a["elapsed_s"],
                  worker_KiB=a["peak_worker_KiB"], model_inputs=a.get("model_inputs", []),
                  cases={}, issues=[], admissible=False)
    if nominal_only:
        result["scope"] = "nominal"
    if a.get("skipped"):
        result["issues"].append(a["skipped"])
        return result
    issues = result["issues"]
    try:
        result["dc"] = dc(a)
        if "drill_wall" in a:
            alternate = dc(dict(a,finite_volume=a["drill_wall"]))
            result["drill_wall"] = dict(fv_W=alternate["fv_W"],
                nets={k:{n:r for n,r in v.items() if n.startswith("fv_")}
                      for k,v in alternate["nets"].items()})
    except (ValueError, KeyError, ArithmeticError, TypeError) as exc:
        issues.append("incomplete DC verification: " + str(exc))
    result["plate"] = n.get("switch", {}).get("compact")
    source_scope = {}
    grids = [str(h) for h in a["key"]["field_mm"]]
    hashes = {s.get("mesh_sha256") for s in a["static"].values()}
    if len(hashes) != len(grids) or None in hashes:
        issues.append("repeated or missing electrostatic grid")
    else:
        try:
            result["field_only"] = field_only(a,grids)
        except (ValueError, KeyError, ArithmeticError, TypeError) as exc:
            issues.append("invalid panel solve: " + str(exc))
    fixed = [s.get("fixed_terminals") for s in a["static"].values()]
    if len(fixed)==len(grids) and all(fixed):
        try:
            result["prescribed"] = prescribed(cfg, fixed)
        except (ValueError, KeyError, ArithmeticError, TypeError) as exc:
            issues.append("invalid direct field port solve: " + str(exc))
    else:
        issues.append("direct field port solve incomplete")
    result["operating_inputs"] = {k:cfg[k] for k in
        ("op","switch","loads","drives","contact_layers","observations") if k in cfg}
    if a.get("recognition", {}).get("error"):
        issues.append("recognition: " + a["recognition"]["error"])
        return result
    for corner, points in cfg["points"].items():
        if result["scope"] == "nominal" and corner != "nominal":
            continue
        key = a["conditions"][corner]
        sub = a["full"][key]
        index = a.get("case_indices", {}).get(corner, 0)
        nominal = corner == "nominal"
        receipt = result["cases"][corner] = dict(current_is_nominal=sub["current"].get("matches", False),
                                              sample_index=index, nodes={})
        if nominal:
            result["nominal_plan"] = sub["current"]
        ids = {cold8.identity_of_field(s) for s in sub["samples"].values()}
        if len(ids) != 1:
            issues.append("changed excitation across grids for " + corner)
        for sw, c in points.items():
            source = "cell:" + a["recognition"][sw]["id"]
            try:
                samples = [sample(sub["samples"][h], a["static"][h], sw, source, c, index,
                                  cfg.get("observations")) for h in grids]
                receipt["nodes"][sw] = dict(samples=samples, metrics=reduce_case(samples))
                source_scope[sw,corner] = (sorted(ids), samples[0]["observer_id"])
            except (ValueError, KeyError, ArithmeticError, TypeError, IndexError) as exc:
                issues.append(f"{corner} {sw}: {exc}")
    if issues:
        return result
    nom = result["cases"]["nominal"]
    result["identity"] = cold8.digest([a["key"]["backend"], a["key"]["fixture"], cfg, result["scope"],
                                       result["field_mm"], result["fv_mm"],
                                       result["model_inputs"], sorted(source_scope.items())])
    result["admissible"] = n["clean"] and not n["original"]["errors"] and not n["original"]["opens"]
    result["operating_check"] = dict(
        exact_nominal_dc=bool(nom["current_is_nominal"]),
        duties_match=all(s["duty_agrees"] for r in result["cases"].values()
                         for v in r["nodes"].values() for s in v["samples"]),
        device_heat_supplied=all(cell.get("eta", 1.) < 1 for cell in
                                 a["full"][a["conditions"]["nominal"]]["facts"]["cells"].values()))
    result["conditional_layout_subtotal_W"] = nominal_subtotal(result)
    return result


def axes(result):
    if not result.get("identity") or result.get("issues"):
        return {}
    dc = result["dc"]
    out = {"dc_W":[dc["loss_W"]]}
    if "prescribed" in result:
        out["dc_W"].append(result["prescribed"]["DC_W"])
    if "drill_wall" in result:
        out["dc_W"].append(result["drill_wall"]["fv_W"])
    for corner, point in sorted(result["cases"].items()):
        for sw, node in sorted(point["nodes"].items()):
            for name in ("pulse_W","hard_cycle_W","L_nH","declared_pickup_V"):
                if name in node["metrics"]:
                    out.setdefault(name, []).append(node["metrics"][name])
            metrics = node["metrics"]
            if "feedback" in metrics:
                for scenario, data in sorted(metrics["feedback"].items()):
                    for net, response in sorted(data["victims"].items()):
                        if response is not None:
                            axis = f"induced_A/{scenario}/{net}"
                            out.setdefault(axis, []).append(response["fixed_potential_peak_A"])
            elif "victim_A" in metrics:
                out.setdefault("victim_A", []).append(metrics["victim_A"])
    if "prescribed" in result:
        out.setdefault("pulse_W", []).extend(r for _,r in sorted(result["prescribed"]["pulse_W"].items()))
    return out


def direction(x, y):
    if x["high"] < y["low"]:
        return "lower"
    if x["low"] > y["high"]:
        return "higher"
    if x["low"] == y["low"] == x["high"] == y["high"]:
        return "equal"
    return "overlap"


def pair(left, right):
    """Compare independent observables at identical excitation. Lower is preferable."""
    a,b = axes(left), axes(right)
    if (not a or not b or left["identity"] != right["identity"] or a.keys() != b.keys()
            or any(len(a[k]) != len(b[k]) for k in a)):
        return dict(unavailable="different or incomplete operating support")
    directions = {}
    for k in a:
        signs = {direction(x,y) for x,y in zip(a[k],b[k])}
        if len(signs) == 1:
            directions[k] = signs.pop()
        elif "lower" in signs and "higher" in signs:
            directions[k] = "reversal"
        else:
            directions[k] = "overlap"
    values = set(directions.values())
    dominates = "lower" in values and values <= {"lower", "equal"}
    dominated = "higher" in values and values <= {"higher", "equal"}
    eligible = left["admissible"] and right["admissible"]
    return dict(direction=directions, both_admissible=eligible,
                dominates=eligible and dominates, dominated=eligible and dominated)


def report(index, cache, *, nominal_only=False):
    results = {}
    arms = defaultdict(list)
    for r in index["candidates"]:
        code = r["code"]
        if code not in results:
            entry = index["records"][code]
            if "error" in entry:
                raise ValueError("failed measurement in the index. Inspect partial results with collect9.py")
            src = cache / code / "evidence.json"
            if cold8.digest(entry["key"]) != code or verify.sha(src) != entry["evidence_sha256"]:
                raise ValueError("changed evidence")
            results[code] = summarize(cold8.read(src), nominal_only=nominal_only)
            results[code]["cache_hit"] = bool(entry.get("cached"))
            results[code]["runtime"] = entry["key"].get("runtime")
        if results[code]["pcb_sha256"] != r["pcb_sha256"] or results[code]["board"] != r["board"]:
            raise ValueError("candidate identity changed")
        arms[r["board"],r["seed"]].append(r)
    comparisons = []
    for group in arms.values():
        for x,y in itertools.permutations(group, 2):
            if x["chosen"]:
                comparisons.append(dict(board=x["board"], seed=x["seed"], left=x["arm"], right=y["arm"],
                                       x=x["code"], y=y["code"], **pair(results[x["code"]],results[y["code"]])))
    return dict(schema="haslam.cold.results/9", manifest_sha256=index["manifest_sha256"],
                candidates=index["candidates"], boards=results, comparisons=comparisons)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("index", type=Path)
    parser.add_argument("cache", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--nominal-only", action="store_true", help="compare the common nominal point only")
    args = parser.parse_args()
    cold8._write(args.out, report(cold8.read(args.index), args.cache, nominal_only=args.nominal_only))
