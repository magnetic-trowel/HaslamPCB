# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Conditional hard-switching costs of the saved *layout*.

Use mean DC loads exactly once. A harmonic of the on-minus-off current
travels around the bypass loop, which can be different from every DC
source/sink pair. Charging assumes stiff other conductors. Never add LI²f
or device switching energy without a circuit model.
"""
from functools import lru_cache
import math

import numpy as np

from haslam.em.skin import delta


SCHEMA = "haslam.review.switching/1"
MODEL = ("Specified centered trapezoid in the ordered loop. Passive reduction of lateral currents, "
         "complex one-sided slab impedance with DC barrels. Includes induced currents in other "
         "declared mean-probe sheets. Partial harmonics. "
         "No package impedance, component current sharing, semiconductor loss or EMI sign-off. "
         "Hard-edge board charging assumes other conductors fixed. Only the operating case "
         "can be combined with matching mean probes.")
FIELDS = ("frequency_Hz", "swing_V", "rise_s", "fall_s", "duty", "current_A")


def validate(spec, compact, loops):
    """Fail closed on accidental RMS + AC, silent defaults or unknown fields."""
    if (not isinstance(spec, dict) or set(spec) != {"schema", "nodes", "loads", "operating", "hard_edges"}
            or spec.get("schema") != SCHEMA):
        raise ValueError("switching needs schema haslam.review.switching/1, nodes, loads, operating and hard_edges")
    if spec["loads"] != "mean":
        raise ValueError("switching needs loads='mean'. Do not combine RMS, peak or mixed probes with AC power")
    if type(spec["hard_edges"]) is not int or spec["hard_edges"] not in (1, 2):
        raise ValueError("state 1 or 2 dissipative hard_edges per cycle")
    if not isinstance(spec["nodes"], dict) or not spec["nodes"]:
        raise ValueError("switching.nodes needs a declared switch net")
    if not isinstance(spec["operating"], str) or not spec["operating"]:
        raise ValueError("operating must name the corner matching the mean currents")
    for net, row in spec["nodes"].items():
        if net not in compact:
            raise ValueError(f"identify switching node {net} in compact_nets")
        if not isinstance(row,dict) or set(row)-{"observations","explore_width","explore_path","explore_vias"} != {
                "drive","corners","source","assumptions"}:
            raise ValueError("each switch net needs drive, corners, source and assumptions")
        for key in ("explore_width","explore_path","explore_vias"):
            if key in row and type(row[key]) is not bool:
                raise ValueError(key+" must be a boolean")
        if (row.get("explore_path") or row.get("explore_vias")) and "observations" not in row:
            raise ValueError("identify sensitive nets and followers before exploring replacement paths or vias")
        if "observations" in row:
            obs = row["observations"]
            if (not isinstance(obs,dict) or set(obs)!={"followers","victims","source","assumptions"}
                    or not isinstance(obs["source"],str) or not obs["source"].strip()
                    or not all(isinstance(obs[k],list) and
                               all(isinstance(s,str) and s.strip() for s in obs[k])
                               for k in ("followers","victims","assumptions"))):
                raise ValueError("observations needs followers, victims, source and assumptions")
            named = obs["victims"]+obs["followers"]
            if len(named)!=len(set(named)) or net in named:
                raise ValueError("switch rail, victims and followers must be distinct nets")
        if not isinstance(row["drive"], str) or row["drive"] not in loops:
            raise ValueError("switch drive must name an ordered loop in checks.loops")
        if (not isinstance(row["source"], str) or not row["source"].strip()
                or not isinstance(row["assumptions"], list)
                or not all(isinstance(a, str) and a.strip() for a in row["assumptions"])):
            raise ValueError("give the operating source and a list of assumptions, including estimated edges")
        if not isinstance(row["corners"], list):
            raise ValueError("expected a list of switching corners")
        names = set()
        for c in row["corners"]:
            if not isinstance(c, dict) or set(c) != {"name", *FIELDS}:
                raise ValueError("each switching corner needs name, "+", ".join(FIELDS))
            if not isinstance(c["name"], str) or not c["name"] or c["name"] in names:
                raise ValueError("give each switching corner a unique name")
            names.add(c["name"])
            if not all(type(c[k]) in (int, float) and math.isfinite(c[k]) and c[k] > 0 for k in FIELDS):
                raise ValueError("switching magnitudes and times must be finite and positive")
            # Duty is defined at the edge midpoints. No overlapping ramps.
            f, d = c["frequency_Hz"], c["duty"]
            if .5*f*(c["rise_s"]+c["fall_s"]) > min(d, 1-d) or d >= 1:
                raise ValueError("duty and edge times must fit both plateaus within one cycle")
        if spec["operating"] not in names:
            raise ValueError("all nodes need the operating corner")


@lru_cache(maxsize=96)
def spectrum(f, d, rise, fall, thickness_mm):
    """Mean-removed pulse. Integrate the ramps exactly for the DC-R term.

    The Fourier coefficients follow by integrating the two rectangular
    derivatives. Sum the excess over DC explicitly. Keep omitted variance
    visible even for edges much faster than the modeled harmonics.
    """
    r, t = f*rise, f*fall
    variance = d*(1-d) - (r+t)/6
    n = np.arange(1, 4097, dtype=float)
    # |a - b exp(-2j pi n d)|² with stable small-duty evaluation.
    a, b = np.sinc(n*r), np.sinc(n*t)
    energy = np.maximum(0., ((a-b)**2+4*a*b*np.sin(np.pi*n*d)**2)/(2*(np.pi*n)**2))
    if not thickness_mm:
        return variance, variance, energy, np.ones_like(n, dtype=complex)
    skin_depth = delta(f)
    ratio = thickness_mm*.001*np.sqrt(n)/skin_depth
    z = (1+1j)*ratio
    # tanh is one far past penetration. Clip its argument to avoid overflow.
    # Keep the penetration reactance in the circulation solve. Discarding
    # it drives excessive redistribution as the skin depth falls. Only
    # the real part dissipates power.
    factors = z/np.tanh((1+1j)*np.minimum(30., ratio))
    factors.real = np.maximum(1., factors.real)
    weighted = variance + float(energy @ (factors.real - 1.))
    return variance, weighted, energy, factors


def pulse(legs, corner, thickness, model=None):
    """Operating AC power per driven leg, including nets with zero DC load."""
    f, _, rise, fall, d, step = (corner[k] for k in FIELDS)
    parts = []
    variance, _, energy, factors = spectrum(f, d, rise, fall, 0.)
    unresolved = max(0., variance-float(energy.sum()))
    rdc = math.fsum(leg["resistance_ohm"] for leg in legs)
    effective = factors.copy()
    for leg in legs:
        weighted = variance * leg["resistance_ohm"]
        for layer, value in leg["sheet_ohm"].items():
            _, ac, _, scale = spectrum(f, d, rise, fall, thickness[layer])
            weighted += (ac-variance)*value
            effective += (scale-1.)*(value/rdc)
        parts.append(dict(net=leg["net"], source=leg["source"], sink=leg["sink"],
                          ac_W=weighted*step**2, dc_shape_W=leg["resistance_ohm"]*variance*step**2))
    diagnostics = {}
    induced = {}
    if model:
        from .eddy import redistribution
        currents = []
        extras, inductance = redistribution(model, f, energy, effective, currents=currents)
        if currents:
            names = [leg["net"] for leg in legs] + list(model.get("passive_nets",()))
            diagnostics["via_ac_rms_A"] = [(names[i], x, y, layer, step*rms)
                                           for i,x,y,layer,rms in currents]
        diagnostics.update(carrier_nH=inductance)
        if extras:
            for net,extra in zip(model.get("passive_nets",[]),extras[len(parts):],strict=True):
                induced[net] = extra*step**2
            for leg, extra in zip(parts, extras[:len(parts)], strict=True):
                leg["redistribution_W"] = extra*step**2
                leg["ac_W"] += leg["redistribution_W"]
    total = math.fsum(x["ac_W"] for x in parts)+math.fsum(induced.values())
    return dict(pulse_W=total, legs=parts, induced_W=induced, **diagnostics,
                rms_ac_A=step*math.sqrt(variance), harmonics=len(energy),
                unmodeled_variance_fraction=unresolved/variance)


def _sample(leg_set, node, spec, cap, thickness):
    values = {}
    for c in node["corners"]:
        ac = pulse(leg_set["drive"]["legs"], c, thickness, leg_set["drive"]["ac"])
        charge = cap["pF"]*1e-12*c["swing_V"]
        energy = .5*charge*c["swing_V"]*spec["hard_edges"]
        cost = energy*c["frequency_Hz"]
        values[c["name"]] = dict(ac, charge_W=cost, switching_W=cost+ac["pulse_W"],
                                  hard_edge_J=energy/spec["hard_edges"],
                                  peak_displacement_A=charge/min(c["rise_s"], c["fall_s"]))
        data = values[c["name"]]
        if "tracking_pF" in cap:
            data["tracking_charge_W"] = cost*cap["tracking_pF"]/cap["pF"]
        if "coupling" in cap:
            slope = c["swing_V"]/min(c["rise_s"],c["fall_s"])
            data["injected_A"] = {
                name:{k.removesuffix("_pF") if k=="tracking_pF" else "fixed":v*1e-12*slope
                      for k,v in measures.items()} for name,measures in cap["coupling"].items()}
        if not all(math.isfinite(x) for x in data.values() if isinstance(x, float)):
            raise ValueError("unrepresentable switching result")
    picked = values[spec["operating"]]
    return dict(pitch_mm=leg_set["pitch_mm"], capacitance=cap, corners=values,
                node_pF=cap["pF"], **{k:picked[k] for k in ("pulse_W", "charge_W", "switching_W")})


def analyze(snapshot, spec, compact, loops, refine, *, preserve=()):
    """Price the same physical case on both meshes. Do not sum unrelated edges."""
    from .electric import capacitance
    from .summary import uncertain_refinement
    import shapely as sh
    validate(spec, compact, loops)
    rows = {}
    for net, node in spec["nodes"].items():
        loop = loops[node["drive"]]
        try:
            if loop.get("error") or loop.get("unverified_links"):
                raise ValueError("resolve the ordered loop and all inter-component links")
            c0 = capacitance(snapshot, net, fine=False, observations=node.get("observations"))
            row = _sample(loop, node, spec, c0, snapshot.thickness)
            rows[net] = dict(row, operating=spec["operating"], hard_edges=spec["hard_edges"],
                             request=node, model=MODEL)
            if "coupling" in c0:
                from .witness import witness
                neighbors = [net,*node["observations"]["followers"]]
                rows[net]["witnesses"] = {
                    victim:witness(snapshot,neighbors,victim,preserve=preserve)
                    for victim in c0["coupling"]}
            if not refine:
                continue
            fine = loop["refinement"]
            if uncertain_refinement(fine):
                rows[net]["refinement"] = dict(error="unresolved loop refinement for "+node["drive"])
                continue
            c1 = capacitance(snapshot, net, fine=True, observations=node.get("observations"))
            sample = _sample(fine, node, spec, c1, snapshot.thickness)
            if c0["panels"] >= c1["panels"] or c0["pitch_mm"] <= c1["pitch_mm"]:
                sample["same_mesh"] = True
            rows[net]["refinement"] = sample
        except (ArithmeticError, ValueError, np.linalg.LinAlgError, sh.errors.GEOSException) as exc:
            rows[net] = dict(error=str(exc), drive=node["drive"])
    return rows


def _key(net, label):
    def esc(s):
        return s.replace("~","~0").replace("/","~1")
    return esc(net)+"/"+esc(label)


def _axes(net, sample):
    yield "node_pF/"+net, sample["node_pF"]
    cap = sample["capacitance"]
    if "tracking_pF" in cap:
        yield "tracking_pF/"+net, cap["tracking_pF"]
    for name,measure in cap.get("coupling",{}).items():
        yield "coupled_pF/"+_key(net,name), measure["pF"]
        if "tracking_pF" in measure:
            yield "coupled_tracking_pF/"+_key(net,name), measure["tracking_pF"]
    for m in ("pulse_W", "charge_W", "switching_W"):
        yield m+"/"+net, sample[m]
    for name, v in sample["corners"].items():
        yield "corner_switching_W/"+_key(net,name), v["switching_W"]
        yield "displacement_A/"+_key(net,name), v["peak_displacement_A"]


def record(report, axes, issues):
    """No cancellation between DC loss and the extra pulse or electrostatic terms."""
    nodes = report.get("checks", {}).get("switching", {})
    for net, row in nodes.items():
        if "error" in row:
            continue
        fine = row.get("refinement", {})
        from .summary import uncertain_refinement
        if (uncertain_refinement(fine) or not row.get("pitch_mm")
                or fine.get("pitch_mm") != row["pitch_mm"]/2):
            issues.append("unresolved switching pair on "+net)
            continue
        for sample in (row, fine):
            for k, v in _axes(net, sample):
                axes.setdefault(k, []).append(v)
    if len(nodes) == 1 and not issues and "probe_W" in axes:
        net = next(iter(nodes))
        axes["layout_W"] = [math.fsum([a, b]) for a, b in zip(
            axes["probe_W"], axes["switching_W/"+net], strict=True)]


def extend(snapshot, report, row, checks, readings):
    """A third loop solve extends the pulse estimate. Keep the fine electric mesh fixed."""
    axes = row["samples"]
    nodes = report["checks"]["switching"]
    for net, original in nodes.items():
        node = original["request"]
        loop = readings[node["drive"]]
        cap = original["refinement"]["capacitance"]
        sample = _sample(loop, node, checks["switching"], cap, snapshot.thickness)
        if net in row.get("switching_evidence",{}):
            row["switching_evidence"][net].update(_layout_case(sample,original["operating"]))
        for k, v in _axes(net, sample):
            if k.startswith(("pulse_W/", "switching_W/", "corner_switching_W/")):
                axes[k].append(v)
    if "layout_W" in axes:
        axes["layout_W"].append(math.fsum([axes["probe_W"][-1], axes["switching_W/"+next(iter(nodes))][-1]]))
    row["confirmation"]["electric"] = "Held at second panel mesh during third current solve."


def default_axis(checks):
    """Multiple nodes can couple. Do not silently add their energies."""
    spec = checks.get("switching", {})
    return "layout_W" if len(spec.get("nodes", {})) == 1 else "probe_W"


def _leg(case):
    powered = max(case["legs"],key=lambda leg:leg["ac_W"])
    return [powered["net"], powered["source"], powered["sink"], float(f"{powered['ac_W']*1e6:.5g}")]


def _layout_case(reading,operating):
    """Keep switching-only sensitivities distinct from a whole operating case."""
    op = reading["corners"][operating]
    return dict(operating=operating, pulse_leg_uW=_leg(op),
                corner_switching_uW={name:float(f"{item['switching_W']*1.e6:.5g}")
                                     for name,item in reading["corners"].items()})


def _transitions(report, case, fine):
    """Loaded barrel sections in the measured copy, without assuming parallel paths."""
    edges = case.get("via_ac_rms_A", ())
    if not edges:
        return {}
    dc = {}
    for net, original in report.get("results",{}).items():
        measurement = original.get("refinement",{}) if fine else original
        for x,y,l,amps,_ in measurement.get("vias",()):
            key = net,x,y,l
            dc[key] = amps if key not in dc else None
    rows = []
    for n,x,y,l,a in edges:
        mean = dc.get((n,x,y,l))
        amplitude = math.hypot(mean,a) if mean is not None else a
        rows.append((amplitude,dict(net=n,xy_mm=[x,y],layer=l,
            mean_A=float(f"{mean:.5g}") if mean is not None else None,
            pulse_rms_A=float(f"{a:.5g}"))))
    rows.sort(key=lambda r:-r[0])
    shown = rows if len(rows)<=4 else [*rows[:3],rows[-1]]
    return dict(via_sections=dict(count=len(rows),mesh="second" if fine else "first",
        examples=[entry for _,entry in shown],
        scope="Largest and smallest modeled sections by RMS. Signed mean toward increasing stack depth. "
              "AC only over resolved harmonics of this drive. Missing mean unknown. Check actual paths."))


def capture(report):
    """Retain post-refill evidence, not the geometry arrays or modal bases."""
    out = {}
    for net, obs in report["checks"]["switching"].items():
        reading = obs.get("refinement",{})
        if "corners" not in reading:
            continue
        op = reading["corners"][obs["operating"]]
        fields = out[net] = _layout_case(reading,obs["operating"])
        fields.update(_transitions(report,op,True))
        if "injected_A" in op:
            fields["clamped_uA"] = {n:{k:float(f"{a*1e6:.5g}") for k,a in row.items()}
                                    for n,row in op["injected_A"].items()}
            worst = max(op["injected_A"],key=lambda k:max(op["injected_A"][k].values()))
            fields["witness"] = obs["witnesses"][worst]
        if "tracking_charge_W" in op:
            fields["tracking_charge_uW"] = float(f"{op['tracking_charge_W']*1e6:.5g}")
    return out


def alternatives(result):
    """One choice per saved geometry that minimizes a relevant competing cost.

    Keep the nominated default and all unresolved directions intact. No
    thresholds for growth, loss, receiver coupling, drop or assembly.
    """
    from .trade import interval,direction
    key = result["recommended"]
    records = result["records"]
    primary = records[key]
    out = {}
    prefixes = ("node_pF/","coupled_pF/","coupled_tracking_pF/","tracking_pF/",
                "area_mm2/","pulse_W/","magnetic_V/","mutual_nH/","drive_area_mm2/")
    for metric in result["axes"]:
        if metric not in ("land_warnings","max_drop_V") and not metric.startswith(prefixes):
            continue
        def price(name):
            obs = records[name]
            return interval(obs,metric)[1],interval(obs,"layout_W")[1],name
        chosen = min(result["frontier"],key=price)
        row = records[chosen]
        if price(chosen)[0]>=price(key)[0]:
            continue
        delta = row["samples"]["layout_W"][-1]-primary["samples"]["layout_W"][-1]
        opt = out.setdefault(chosen,dict(layout_delta_uW=float(f"{delta*1e6:.5g}"),protects={}))
        opt["protects"][metric] = direction(interval(row,metric),interval(primary,metric))
    return out


def measured(result):
    """Like-for-like mesh deltas on the selected *saved* boards only."""
    from .trade import direction,interval
    rows = result["records"]
    base = rows[result["baseline"]]
    selected = rows[result["recommended"]]
    axes = selected["samples"]
    deltas = {}
    for k in result["axes"]:
        if k not in ("layout_W","probe_W") and not k.startswith(("pulse_W/","charge_W/")):
            continue
        sequences = base["samples"][k],axes[k]
        paired = [float(f"{(a-b)*1.e6:.5g}") for a,b in zip(*sequences)]
        change = direction(interval(selected,k),interval(base,k))
        deltas[k] = dict(savings_uW=paired,change=change)
    return dict(saved=selected.get("switching_evidence",{}),
                choice=result["recommended"], board_sha256=selected["board_sha256"],
                location_scope="Reload this saved board and re-index tracks before editing. "
                    "Witnesses and UUIDs refer to this copy only.",
                paired=deltas,alternatives=alternatives(result),
                interpretation="Positive savings vs input, coarse to fine. Ranges describe mesh sensitivity only. "
                    "Alternative cost relative to primary. Corner switching excludes mean DC. "
                    "Check input impedance and physical current sharing.")


def brief(report):
    """Keep one concrete editing target per switched node, including an idle DC branch."""
    out = {}
    for net, row in report.get("checks", {}).get("switching", {}).items():
        if "error" in row:
            out[net] = dict(error=row["error"])
            continue
        fine = row.get("refinement", {})
        value = fine if "corners" in fine else row
        name = row["operating"]
        sample = value["corners"][name]
        def uw(v):
            return float(f"{v*1e6:.5g}")
        fields = dict(operating=name, drive=row["request"]["drive"], hard_edges=row["hard_edges"],
                      pulse_uW=uw(sample["pulse_W"]), charge_uW=uw(sample["charge_W"]),
                      node_pF=round(value["node_pF"], 5), rms_ac_A=round(sample["rms_ac_A"], 6),
                      peak_displacement_mA=round(1000*sample["peak_displacement_A"], 4),
                      costliest_pulse_leg=_leg(sample),
                      sensitivity_uW={k:uw(v["switching_W"]) for k,v in value["corners"].items()})
        fields["mesh"] = "second" if value is fine else "first"
        fields.update(_transitions(report,sample,value is fine))
        if sample.get("induced_W"):
            fields["induced_uW"] = {k:uw(w) for k,w in sample["induced_W"].items()}
        if "corners" in fine:
            fields["first_mesh_pulse_uW"] = uw(row["pulse_W"])
        fields["sensitive_inputs"] = "No electric victim specified"
        if "tracking_charge_W" in sample:
            fields["if_following"] = dict(nets=row["request"]["observations"]["followers"],
                                           charge_uW=uw(sample["tracking_charge_W"]))
        if "injected_A" in sample:
            fields["sensitive_inputs"] = {
                k:{state+"_uA":float(f"{v*1e6:.4g}") for state,v in currents.items()}
                for k,currents in sample["injected_A"].items()}
            fields["injection"] = ("Peak displacement into a clamped net with other metal fixed, "
                                   "and if specified, followers tracking the edge. "
                                   "Check input impedance, timing and magnetic pickup separately.")
            worst = max(sample["injected_A"],key=lambda k:max(sample["injected_A"][k].values()))
            fields["geometry"] = row["witnesses"][worst]
        if sample["pulse_W"] > sample["charge_W"]:
            fields["try"] = ("Shorten or reinforce this pulsed leg together with its return. "
                             "A bypass capacitor can carry AC even with zero DC. Check pickup.")
        else:
            fields["try"] = ("Shorten switch copper and reduce facing metal before narrowing a loaded path. "
                             "Recheck the return, loss and pickup.")
        out[net] = fields
    return out


def next_costs(report, out):
    """Match estimates to the unedited screen's own pitch. Never mix coarse and fine."""
    records = report.get("checks",{}).get("switching",{})
    if len(records)!=1 or "total_uW" not in out:
        return
    node = next(iter(records.values()))
    if "error" in node:
        return
    base = math.fsum(r["loss_W"] for r in report["results"].values())
    costs = {k:float(f"{w*1e6:.6g}") for k,w in dict(
        mean_dc=base,pulse=node["pulse_W"],charge=node["charge_W"],
        layout=base+node["switching_W"]).items()}
    out["costs_uW"] = dict(before=costs,pitch_mm=out["pitch_mm"])
    trial = out.get("trial",{})
    columns = {"mean_dc":"total","pulse":"pulse","charge":"charge","layout":"layout"}
    priced = {key:trial["estimated_"+ref+"_uW"] for key,ref in columns.items()
              if "estimated_"+ref+"_uW" in trial}
    if priced:
        out["costs_uW"].update(proposed=priced,estimated_saving={
            k:float(f"{costs[k]-v:.5g}") for k,v in priced.items()})
    out["costs_uW"]["scope"] = ("total_uW is mean DC. Layout adds pulse and fixed-neighbor board charge. "
                                 "Proposals use resistance and area ratios before refill. Remeasure saved copies.")
    drive = report["checks"]["loops"][node["request"]["drive"]]
    out["coupling_coverage"] = dict(magnetic_receiver="receiver" in drive,
                                     return_checks=list(report["checks"].get("returns",{})))
