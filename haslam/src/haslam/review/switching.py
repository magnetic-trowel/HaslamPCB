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


SCHEMA = "haslam.review.switching/1"
MODEL = ("Specified centered trapezoid in the ordered loop. Passive reduction of lateral currents, "
         "complex one-sided slab impedance with DC barrels. Includes induced currents in other "
         "declared mean-probe sheets. Nominal drive at ideal electrodes. Partial harmonics. "
         "straight_links uses a separate source field with straight contact links and radial pad flux. "
         "Sharing only in separate bank results with explicit impedances. No other package "
         "impedance, semiconductor loss or EMI sign-off. "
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
        if not isinstance(row,dict) or set(row)-{"observations","alternate_drives","bank","explore_width","explore_path","explore_vias"} != {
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
        others = row.get("alternate_drives",[])
        if (not isinstance(others,list) or any(not isinstance(k,str) or not k or k not in loops for k in others)
                or len({row["drive"],*others})!=1+len(others)):
            raise ValueError("alternate_drives must name distinct additional loops")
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
        if "bank" in row:
            from . import bank
            bank.validate(row)


@lru_cache(maxsize=96)
def spectrum(f, d, rise, fall, thickness_mm):
    """Mean-removed pulse. Integrate the ramps exactly for the DC-R term.

    The Fourier coefficients follow by integrating the two rectangular
    derivatives. Sum the excess over DC explicitly. Keep omitted variance
    visible even for edges much faster than the modeled harmonics.
    """
    import numpy as np
    from haslam.em.skin import delta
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


def pulse(legs, corner, thickness, model=None, *, readout=True):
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
        if leg.get("same_package_contacts"):
            parts[-1]["same_package_contacts"] = leg["same_package_contacts"]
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
        if readout and "area" in model:
            from . import harmonics
            try:
                diagnostics["magnetic_harmonics"] = harmonics.magnetic(model, f, energy, effective, step)
            except (ArithmeticError, ValueError) as exc:
                diagnostics["magnetic_harmonics_unavailable"] = str(exc)
        if extras:
            for net,extra in zip(model.get("passive_nets",[]),extras[len(parts):],strict=True):
                induced[net] = extra*step**2
            for leg, extra in zip(parts, extras[:len(parts)], strict=True):
                leg["redistribution_W"] = extra*step**2
                leg["ac_W"] += leg["redistribution_W"]
        if "straight_links" in model:
            linked = dict(model)
            linked.update(linked.pop("straight_links"))
            other = pulse(legs,corner,thickness,linked,readout=readout)
            diagnostics["straight_links"] = {k:other[k] for k in (
                "pulse_W","via_ac_rms_A","carrier_nH","induced_W",
                "magnetic_harmonics","magnetic_harmonics_unavailable") if k in other}
    total = math.fsum(x["ac_W"] for x in parts)+math.fsum(induced.values())
    return dict(pulse_W=total, legs=parts, induced_W=induced, **diagnostics,
                rms_ac_A=step*math.sqrt(variance), harmonics=len(energy),
                unmodeled_variance_fraction=unresolved/variance)


def drives(spec):
    """All current paths that need a field solve, even at a third pitch."""
    return {name for node in spec.get("nodes",{}).values()
            for name in (node["drive"],*node.get("alternate_drives",()))}


def _sample(leg_set, node, spec, cap, thickness, *, other=None):
    from . import harmonics
    values = {}
    model = leg_set["drive"]["ac"]
    readout = "bank" not in node
    for c in node["corners"]:
        ac = pulse(leg_set["drive"]["legs"], c, thickness, model, readout=readout)
        charge = cap["pF"]*1e-12*c["swing_V"]
        energy = .5*charge*c["swing_V"]*spec["hard_edges"]
        cost = energy*c["frequency_Hz"]
        values[c["name"]] = dict(ac, charge_W=cost, switching_W=cost+ac["pulse_W"],
                                  hard_edge_J=energy/spec["hard_edges"],
                                  peak_displacement_A=charge/min(c["rise_s"], c["fall_s"]))
        data = values[c["name"]]
        if leg_set["drive"].get("possible_bypasses"):
            data["possible_bypasses"] = leg_set["drive"]["possible_bypasses"]
        for name in node.get("alternate_drives",()):
            path = other[name]
            if (path.get("error") or path.get("unverified_links")
                    or path.get("pitch_mm")!=leg_set["pitch_mm"]):
                raise ValueError("resolve the alternate path and package connections for "+name)
            result = pulse(path["drive"]["legs"],c,thickness,path["drive"]["ac"],readout=False)
            data.setdefault("alternate_pulse_W",{})[name] = result["pulse_W"]
        if "tracking_pF" in cap:
            data["tracking_charge_W"] = cost*cap["tracking_pF"]/cap["pF"]
        if "coupling" in cap:
            if readout:
                try:
                    data["electric_harmonics"] = harmonics.electric(c, cap["coupling"])
                except (ArithmeticError, ValueError) as exc:
                    data["electric_harmonics_unavailable"] = str(exc)
            slope = c["swing_V"]/min(c["rise_s"],c["fall_s"])
            data["injected_A"] = {
                name:{k.removesuffix("_pF") if k=="tracking_pF" else "fixed":v*1e-12*slope
                      for k,v in measures.items()} for name,measures in cap["coupling"].items()}
        if not all(math.isfinite(x) for x in data.values() if isinstance(x, float)):
            raise ValueError("unrepresentable switching result")
    picked = values[spec["operating"]]
    result = dict(pitch_mm=leg_set["pitch_mm"], capacitance=cap, corners=values,operating=spec["operating"],
                  node_pF=cap["pF"], **{k:picked[k] for k in ("pulse_W", "charge_W", "switching_W")})
    if not readout:
        result["harmonic_context"] = dict(unavailable="Bank current sharing needs a joint harmonic readout.")
    elif "area" in model or "coupling" in cap:
        result["harmonic_context"] = harmonics.context(model)
    return result


def _add_bank(sample, snapshot, node, loop, other, passive, *, refine=False):
    if "bank" in node:
        from . import bank
        sample["bank"] = bank.analyze(snapshot,node,loop,other,passive or {},refine=refine)


def analyze(snapshot, spec, compact, loops, refine, *, preserve=(), passive=None):
    """Price the same physical case on both meshes. Do not sum unrelated edges."""
    import numpy as np
    from .electric import sweep
    from .summary import uncertain_refinement, unresolved_drive
    import shapely as sh
    validate(spec, compact, loops)
    rows = {}
    for net, node in spec["nodes"].items():
        loop = loops[node["drive"]]
        try:
            if loop.get("error") or loop.get("unverified_links"):
                raise ValueError("resolve the ordered loop and all inter-component links")
            electric = sweep(snapshot,net,refine=refine,observations=node.get("observations"))
            c0 = next(electric)
            row = _sample(loop, node, spec, c0, snapshot.thickness,other=loops)
            _add_bank(row,snapshot,node,loop,loops,passive)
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
            blocked = uncertain_refinement if "bank" in node else unresolved_drive
            if blocked(fine):
                rows[net]["refinement"] = dict(error="unresolved loop refinement for "+node["drive"])
                continue
            c1 = next(electric)
            extra = {k:loops[k].get("refinement",{}) for k in node.get("alternate_drives",())}
            if any(blocked(v) for v in extra.values()):
                rows[net]["refinement"] = dict(error="unresolved alternate loop refinement")
                continue
            sample = _sample(fine, node, spec, c1, snapshot.thickness,other=extra)
            _add_bank(sample,snapshot,node,fine,extra,passive,refine=True)
            disputed = [k for k,v in {node["drive"]:fine,**extra}.items() if v.get("sign_reversal")]
            if disputed:
                sample["receiver_polarity_unresolved"] = disputed
            if "bank" in sample:
                a,b = row["bank"]["mesh"],sample["bank"]["mesh"]
                if a["patch_mm"]<=b["patch_mm"] or a["patches"]>=b["patches"]:
                    sample["same_mesh"] = True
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
    if "bank" in sample:
        active = sample["bank"]["corners"][sample["operating"]]
        yield "bank_copper_band_W/"+net,active["copper_W"]
        yield "bank_ESR_band_W/"+net,active["ESR_W"]
    for name, v in sample["corners"].items():
        if name==sample["operating"]:
            for label,power in v.get("alternate_pulse_W",{}).items():
                yield "alternate_pulse_W/"+_key(net,label),power
        if "straight_links" in v and name==sample["operating"]:
            yield "linked_pulse_W/"+net, v["straight_links"]["pulse_W"]
        yield "corner_switching_W/"+_key(net,name), v["switching_W"]
        yield "displacement_A/"+_key(net,name), v["peak_displacement_A"]


def _other_layout(axes,net):
    for key in list(axes):
        if key.startswith("alternate_pulse_W/"):
            name = key.replace("alternate_pulse_W/","alternate_layout_W/",1)
            axes.setdefault(name,[]).append(math.fsum(axes[k][-1] for k in ("probe_W","charge_W/"+net,key)))


def record(report, axes, issues, missing=None):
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
        from . import spectral_axes
        spectral_axes.record(net, (row,fine), axes, missing if missing is not None else [])
        for sample in (row, fine):
            for k, v in _axes(net, sample):
                axes.setdefault(k, []).append(v)
    # Diagnostic power remains defined when only receiver polarity failed.
    # The issue itself still blocks the record in trade.rank.
    if (len(nodes) == 1 and "probe_W" in axes
            and all(m.startswith("coupling polarity reversed on ") for m in issues)
            and "switching_W/"+next(iter(nodes)) in axes):
        net = next(iter(nodes))
        if "bank_copper_band_W/"+net in axes:
            axes["bank_layout_band_W"] = list(map(math.fsum,zip(
                axes["probe_W"],axes["charge_W/"+net],axes["bank_copper_band_W/"+net],strict=True)))
        axes["layout_W"] = [math.fsum([a, b]) for a, b in zip(
            axes["probe_W"], axes["switching_W/"+net], strict=True)]
        if "linked_pulse_W/"+net in axes:
            axes["linked_layout_W"] = list(map(math.fsum,zip(axes["probe_W"],axes["charge_W/"+net],
                                                            axes["linked_pulse_W/"+net],strict=True)))
        for key in list(axes):
            if key.startswith("alternate_pulse_W/"):
                name = key.replace("alternate_pulse_W/","alternate_layout_W/",1)
                axes[name] = list(map(math.fsum,zip(axes["probe_W"],axes["charge_W/"+net],axes[key],strict=True)))


def extend(snapshot, report, row, checks, readings):
    """A third loop solve extends the pulse estimate. Keep the fine electric mesh fixed."""
    axes = row["samples"]
    nodes = report["checks"]["switching"]
    cases = {}
    for net, original in nodes.items():
        node = original["request"]
        loop = readings[node["drive"]]
        cap = original["refinement"]["capacitance"]
        sample = _sample(loop, node, checks["switching"], cap, snapshot.thickness,other=readings)
        _add_bank(sample, snapshot, node, loop, readings,
                  {n:r["injection_A"] for n,r in report["results"].items() if r.get("injection_A")},
                  refine=True)
        cases[net] = sample
        from . import spectral_axes
        spectral_axes.extend(net, sample, row)
        if net in row.get("switching_evidence",{}):
            row["switching_evidence"][net].update(_layout_case(sample,original["operating"]))
        for k, v in _axes(net, sample):
            if k.startswith(("pulse_W/","alternate_pulse_W/", "linked_pulse_W/", "switching_W/", "corner_switching_W/",
                             "bank_copper_band_W/", "bank_ESR_band_W/")):
                axes[k].append(v)
    if "layout_W" in axes:
        axes["layout_W"].append(math.fsum([axes["probe_W"][-1], axes["switching_W/"+next(iter(nodes))][-1]]))
        _other_layout(axes,next(iter(nodes)))
    if "bank_layout_band_W" in axes:
        net = next(iter(nodes))
        axes["bank_layout_band_W"].append(math.fsum(axes[k][-1] for k in (
            "probe_W","charge_W/"+net,"bank_copper_band_W/"+net)))
    if "linked_layout_W" in axes:
        net = next(iter(nodes))
        axes["linked_layout_W"].append(math.fsum(axes[k][-1] for k in (
            "probe_W","charge_W/"+net,"linked_pulse_W/"+net)))
    row["confirmation"]["electric"] = "Held at second panel mesh during third current solve."
    return cases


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
    out = dict(operating=operating, pulse_leg_uW=_leg(op),**_closure(op),
               corner_switching_uW={name:float(f"{item['switching_W']*1.e6:.5g}")
                                    for name,item in reading["corners"].items()})
    if "bank" in reading:
        shared = reading["bank"]["corners"][operating]
        out["bank"] = dict(through_Hz=shared["through_Hz"],mesh=reading["bank"]["mesh"],
                           omitted_variance_fraction=shared["omitted_variance_fraction"],
                           copper_uW=shared["copper_W"]*1e6,ESR_uW=shared["ESR_W"]*1e6,
                           branches=shared["branches"])
    return out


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
    linked = {(n,x,y,l):a for n,x,y,l,a in case.get("straight_links",{}).get("via_ac_rms_A",())}
    for n,x,y,l,a in edges:
        mean = dc.get((n,x,y,l))
        amplitude = math.hypot(mean,a) if mean is not None else a
        scenario = linked.get((n,x,y,l))
        rows.append((amplitude,dict(net=n,xy_mm=[x,y],layer=l,
            mean_A=float(f"{mean:.5g}") if mean is not None else None,
            straight_links_rms_A=float(f"{scenario:.5g}") if scenario is not None else None,
            pulse_rms_A=float(f"{a:.5g}"))))
    rows.sort(key=lambda r:-r[0])
    shown = rows if len(rows)<=4 else [*rows[:3],rows[-1]]
    return dict(via_sections=dict(count=len(rows),mesh="second" if fine else "first",
        examples=[entry for _,entry in shown],
        scope="Largest and smallest modeled sections by RMS. Signed mean toward increasing stack depth. "
              "Pulse and straight links are separate AC scenarios, resolved harmonics only. Missing mean unknown."))


def _closure(case):
    if "straight_links" not in case:
        return {}
    return dict(**_contacts(case),**_bypasses(case),
                straight_links_pulse_uW=float(f"{case['straight_links']['pulse_W']*1.e6:.5g}"),
                source_fields="Nominal at pads. Straight links add the field of assumed direct paths through parts. "
                              "Compare separately. Package geometry unknown.")


def _bypasses(case):
    """Never assign shares. Name the two pads that move together."""
    out = {}
    if case.get("alternate_pulse_W"):
        out["alternate_pulse_uW"] = {k:float(f"{v*1.e6:.6g}") for k,v in case["alternate_pulse_W"].items()}
    rows = []
    for item in case.get("possible_bypasses",()):
        detail = {k:v for k,v in item.items() if k in ("assumed","also","drive","unavailable")}
        if "slope_ohm" in item:
            for k in ("slope","quadratic"):
                detail[k+"_mohm"] = float(f"{item[k+'_ohm']*1000:.6g}")
        rows.append(detail)
    if rows:
        rows.sort(key=lambda r:-max(abs(r.get("slope_mohm",0.)),r.get("quadratic_mohm",0.)))
        out["parallel_bypass"] = dict(count=len(rows),examples=rows[:3],
            scope="Possible parallel capacitors by connectivity. One in-phase transfer f at a time. "
                  "Delta loop mOhm = slope*f + quadratic*f² in a static sheet. "
                  "Confirm the capacitor, its impedance and sharing. To test a complete substitution, "
                  "declare the proposed drive in loops and add its name to alternate_drives.")
    return out


def _contacts(case):
    rows = []
    for leg in case["legs"]:
        for opt in leg.get("same_package_contacts",()):
            row = dict(net=leg["net"],assumed=opt["terminal"],also=opt["other"])
            row.update(assumed_function=opt.get("terminal_function"),also_function=opt.get("other_function"))
            if "dR_ohm_per_fraction" in opt:
                # Resistance derivative of the unit-current sheet response.
                row["slope_mohm"] = float(f"{opt['dR_ohm_per_fraction']*1000:.5g}")
                if "pair_ohm" in opt:
                    row["quadratic_mohm"] = float(f"{opt['pair_ohm']*1000:.5g}")
                if "quadratic_unavailable" in opt:
                    row["quadratic_unavailable"] = opt["quadratic_unavailable"]
            else:
                row.update(unavailable=opt["unavailable"])
            rows.append(row)
    if not rows:
        return {}
    rows.sort(key=lambda r:-max(abs(r.get("slope_mohm",0.)),r.get("quadratic_mohm",0.)))
    return dict(contact_sensitivity=dict(count=len(rows),examples=rows[:3],
        scope="Check package evidence. No suggested pin changes. For one confirmed same-role split f, "
              "delta DC leg mOhm = slope*f + quadratic*f² on this mesh. A negative slope is typical. "
              "Never drive a sense pin. Rerun actual simultaneous and AC loads."))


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
    prefixes = ("node_pF/","coupled_pF/","coupled_tracking_pF/","tracking_pF/","alternate_layout_W/",
                "bank_ESR_band_W/","bank_copper_band_W/",
                "area_mm2/","pulse_W/","magnetic_V/","mutual_nH/","drive_area_mm2/")
    for metric in result["axes"]:
        if metric not in ("land_warnings","max_drop_V","linked_layout_W","bank_layout_band_W") and not metric.startswith(prefixes):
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


def focus(result, *, limit=0):
    """Small display projection. Keep every saved result and the primary decision.

    Compare the matching single-node subtotal and every declared clamped
    victim separately. Identical point values can tie. Touching mesh ranges
    and even identical nonzero uncertainty intervals do not imply equality.
    """
    from .trade import interval
    cost = result["prefer"]
    if cost not in ("layout_W","linked_layout_W","bank_layout_band_W") and not cost.startswith("alternate_layout_W/"):
        cost = "layout_W"
    if cost not in result["axes"]:
        return dict(unavailable="No matched single-switch layout subtotal")
    active = {k:r for k,r in result["records"].items() if k not in result["unresolved"]}
    other = sorted({axis for r in active.values() for axis in r["samples"]
                    if axis.startswith("coupled_pF/")})
    axes = [cost,*other]
    if (set(axes)-set(result["axes"]) or any(k.startswith("coupled_pF/") for k in result.get("missing",()))
            or any(set(axes)-r["samples"].keys() for r in active.values())):
        return dict(unavailable="Unmatched exposure or loss. Inspect individual records.")
    if cost=="bank_layout_band_W":
        # ESR is an additional cost. It is not part of board copper.
        esr = sorted(k for k in result["axes"] if k.startswith("bank_ESR_band_W/"))
        if len(esr)!=1:
            return dict(unavailable="Missing bank ESR")
        axes.extend(esr)
    ranges = {k:[interval(r,m) for m in axes] for k,r in active.items()}

    def separated(x,y):
        return (all(a[1]<b[0] or a[0]==a[1]==b[0]==b[1] for a,b in zip(x,y,strict=True))
                and any(a[1]<b[0] for a,b in zip(x,y,strict=True)))

    options = [k for k,r in ranges.items() if not any(separated(p,r) for p in ranges.values())]
    options.sort(key=lambda k:(ranges[k][0][1],k))
    return dict(axes=axes,choices=options[:limit or None],count=len(options),measured=len(active),
                scope="Loss and fixed-potential victim screen only. Open the full table for "
                      "other trade-offs, unresolved cases and model changes.")


def measured(result, *, limit=0):
    """Like-for-like mesh deltas on the selected *saved* boards only."""
    from .trade import direction,interval
    rows = result["records"]
    base = rows[result["baseline"]]
    selected = rows[result["recommended"]]
    axes = selected["samples"]
    deltas = {}
    for k in result["axes"]:
        if k not in ("layout_W","probe_W","linked_layout_W","bank_layout_band_W") and not k.startswith(
                ("pulse_W/","charge_W/","alternate_layout_W/","bank_copper_band_W/","bank_ESR_band_W/")):
            continue
        sequences = base["samples"][k],axes[k]
        paired = [float(f"{(a-b)*1.e6:.5g}") for a,b in zip(*sequences)]
        change = direction(interval(selected,k),interval(base,k))
        deltas[k] = dict(savings_uW=paired,change=change)
    return dict(saved=selected.get("switching_evidence",{}),
                choice=result["recommended"], board_sha256=selected["board_sha256"],
                location_scope="Reload this saved board and re-index tracks before editing. "
                    "Witnesses and UUIDs refer to this copy only.",
                paired=deltas,alternatives=alternatives(result),focus=focus(result,limit=limit),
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
        from .spectral_axes import carrier
        fields.update(carrier(row,fine))
        fields["mesh"] = "second" if value is fine else "first"
        if value.get("receiver_polarity_unresolved"):
            fields["receiver_polarity_unresolved"] = value["receiver_polarity_unresolved"]
        if "discarded_mesh" in value["capacitance"]:
            fields["discarded_electric_mesh"] = value["capacitance"]["discarded_mesh"]
        if "bank" in value:
            shared = value["bank"]["corners"][name]
            heavy = max(shared["branches"].values(),key=lambda r:r["ac_rms_A"])
            peak = max(shared["branches"].values(),key=lambda r:r["peak_transfer"])
            fields["bank"] = dict(copper_uW=uw(shared["copper_W"]),ESR_uW=uw(shared["ESR_W"]),
                through_Hz=shared["through_Hz"],omitted_variance=shared["omitted_variance_fraction"],
                branch_rms_A={r["part"]:r["ac_rms_A"] for r in shared["branches"].values()},
                peak_transfer=dict(part=peak["part"],harmonic=peak["peak_harmonic"],
                                   A_per_A=peak["peak_transfer"]),
                check_path=heavy["part"],
                scope="Shared bank, covered band only. Replaces the imposed pulse in that band. "
                      "Check each impedance and any other conducting paths.")
            if value is fine:
                fields["bank"]["first_mesh_copper_uW"] = uw(row["bank"]["corners"][name]["copper_W"])
        fields.update(_closure(sample))
        if value is fine and "contact_sensitivity" in fields:
            coarse = {(leg["net"],v["terminal"],v["other"]):v
                      for leg in row["corners"][name]["legs"] for v in leg.get("same_package_contacts",())}
            for v in fields["contact_sensitivity"]["examples"]:
                old = coarse.get((v["net"],v["assumed"],v["also"]),{})
                for k,tag in (("dR_ohm_per_fraction","slope"),("pair_ohm","quadratic")):
                    if k in old:
                        v["first_mesh_"+tag+"_mohm"] = float(f"{old[k]*1e3:.5g}")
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
        if "bank" in fields:
            branch = fields["bank"]["check_path"]
            fields["try"] = ("Inspect both pads of "+branch+" and the shared return. Compare bank_layout_band_W "
                             "after refill. Check bias, bandwidth and impedance before trusting the split.")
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
    if "bank_through_Hz" in trial:
        band = node["bank"]["corners"][node["operating"]]
        costs.update(pulse=float(f"{1e6*band['copper_W']:.6g}"),
                     layout=float(f"{1e6*(base+band['copper_W']+node['charge_W']):.6g}"))
        out["costs_uW"]["bank_through_Hz"] = band["through_Hz"]
    columns = {"mean_dc":"total","pulse":"pulse","charge":"charge","layout":"layout"}
    priced = {key:trial["estimated_"+ref+"_uW"] for key,ref in columns.items()
              if "estimated_"+ref+"_uW" in trial}
    if priced:
        out["costs_uW"].update(proposed=priced,estimated_saving={
            k:float(f"{costs[k]-v:.5g}") for k,v in priced.items()})
    out["costs_uW"]["scope"] = ("total_uW is mean DC. Layout adds pulse and fixed-neighbor board charge. "
                                 "Proposals use resistance and area ratios before refill. Remeasure saved copies.")
    if "bank_through_Hz" in trial:
        out["costs_uW"]["scope"] += " Both pulse values cover only the shared bank band. Capacitor ESR is separate."
    drive = report["checks"]["loops"][node["request"]["drive"]]
    out["coupling_coverage"] = dict(magnetic_receiver="receiver" in drive,
                                     return_checks=list(report["checks"].get("returns",{})))
