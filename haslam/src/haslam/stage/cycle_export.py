# SPDX-License-Identifier: GPL-3.0-or-later
"""Conditional CCM export between named physical contacts on a routed host.

Reference planes are the feed and load contacts. This is an independent
full-load test. Retain background package heat but replace all rail currents.
"""
from collections import defaultdict
from copy import deepcopy
from types import SimpleNamespace
import hashlib
import json
import math

import numpy as np

from haslam import materials
from haslam.excite import heat
from haslam.route.critical_modules import DT_MAX_K
from . import cycle, cycle_barrels, operating_cases


def bind(board, cell, feed, load, split=None):
    """Return a private board and three closed current patterns.

    feed and load map each power or return contact to a positive share.
    split maps a logical pad to shares keyed by physical pad UUID.
    """
    board = deepcopy(board)
    pads = defaultdict(list)
    owners_by_pad = defaultdict(set)
    extra = set()
    for fp in board.footprints:
        for pad in fp.pads:
            if pad.number:
                key = f"{fp.ref}.{pad.number}"
                pads[key].append(pad)
                owners_by_pad[key].add(id(fp))
    replacements = {}
    for key, weights in (split or {}).items():
        group = pads[key]
        if (len(group) < 2 or len(owners_by_pad[key]) != 1 or len({p.net for p in group}) != 1
                or len(weights) != len(group) or {p.uuid for p in group} != set(weights)
                or not all(weights) or any(p.kind != "smd" for p in group)
                or not all(math.isfinite(x) and x >= 0 for x in weights.values())
                or not math.isclose(sum(weights.values()), 1., abs_tol=1e-12, rel_tol=0)):
            raise ValueError("invalid physical split")
        replacements[key] = {key: weights[group[0].uuid]}
        for i, pad in enumerate(group[1:], 1):
            alias = f"{key}~{i}"
            if alias in pads:
                raise ValueError("contact alias collision")
            extra.add(id(pad))
            pad.number += f"~{i}"
            replacements[key][alias] = weights[pad.uuid]
            pads[alias] = [pad]
        pads[key] = group[:1]

    # Resolve one logical contact first, including switch pins outside
    # the identified commutation loop. Keep all lands in the sheet solve.
    logical = SimpleNamespace(footprints=[
        SimpleNamespace(uuid=f.uuid, ref=f.ref, pads=[p for p in f.pads if id(p) not in extra])
        for f in board.footprints])
    a, b, c = cycle.paths(logical, cell)
    pins = a.keys() | b.keys() | c.keys()
    owners = {cell["controller"], cell["inductor"], *cell.get("caps", ())}
    owners.update(cell["switches"].get(k) for k in ("high", "low", "rectifier"))
    internal = {f"{fp.ref}.{p.number}" for fp in board.footprints if fp.uuid in owners for p in fp.pads}
    if not replacements.keys() <= pins or internal & (feed.keys() | load.keys()):
        raise ValueError("unmatched split or internal endpoint")
    for pattern in (a, b, c):
        for key, mapping in replacements.items():
            if key in pattern:
                amps = pattern.pop(key)
                pattern.update({k: amps*w for k, w in mapping.items()})

    def endpoint(weights, rail, sign):
        totals = {rail: 0., cell["gnd"]: 0.}
        currents = {}
        for key, w in weights.items():
            if len(pads[key]) != 1 or not math.isfinite(w) or w <= 0:
                raise ValueError("invalid endpoint")
            net = pads[key][0].net
            if net not in totals:
                raise ValueError("wrong endpoint rail")
            totals[net] += w
            currents[key] = sign*w if net == rail else -sign*w
        if any(abs(v-1.) > 1e-12 for v in totals.values()):
            raise ValueError("each endpoint needs unit power and return")
        return currents

    src = endpoint(feed, cell["vin"], 1)
    dst = endpoint(load, cell["vout"], -1)
    first, second = (dst, src) if cell["class"] == "buck" else (src, dst)
    flows = cycle.combine(a, first), cycle.combine(b, second), c
    for pattern in flows:
        balance = defaultdict(float)
        for key, value in pattern.items():
            if len(pads[key]) != 1:
                raise ValueError("ambiguous physical contact")
            balance[pads[key][0].net] += value
        if any(abs(v) > 1e-10 for v in balance.values()):
            raise ValueError("unbalanced rail")
    return board, flows


class Export(cycle.Cycle):
    """One independently checked host, refill, contact allocation and mesh."""
    host = True

    def __init__(self, board, fills, cell, plan, *, feed, load, split=None,
                 pitch=.35, budget=14500, sheet_pitch=.25):
        if not all(math.isfinite(x) and x > 0 for x in (pitch, budget, sheet_pitch)):
            raise ValueError("invalid grid")
        self.cell = deepcopy(cell)
        self.ports = None
        private, flows = bind(board, cell, feed, load, split)
        self.mesh = operating_cases.Mesh(private, fills)
        self.a, self.b, self.c = flows
        self.contacts = {}
        self.options = dict(grid_factory=self.mesh, pitch=pitch, budget=budget, sheet_pitch=sheet_pitch)
        self.maps = []
        self.rails = []
        self.sections = []
        self.options["sections"] = True
        self.terminals = deepcopy(dict(feed=feed, load=load, split=split or {}))
        for pattern in (self.a, self.b, cycle.combine(self.a, self.b), self.c, cycle.combine(self.a, self.c)):
            scene = self.scene(plan, pattern)
            self.maps.append(scene.q)
            self.sections.append(cycle_barrels.collect(scene.rows))
            self.rails.append({r["net"]: r["loss_W"] for r in scene.rows if r["state"] == "nominal"})
        self.maps = tuple(self.maps)
        for q in self.maps:
            q.setflags(write=False)
        self._stamp = self._signature()

    def _signature(self):
        return operating_cases.stamp(super()._signature(), self.a, self.b, self.c, self.terminals, self.rails, self.sections)

    def section_contract(self, point):
        # Bind the reduced replay to the actual operating point, including
        # contact currents and section data after a JSON round trip.
        data = [point[k] for k in ("mean_injection", "switching_Hz", "ripple_pp_A",
                                    "input_A", "output_A", "barrels")]
        payload = json.dumps(data, sort_keys=True, allow_nan=False).encode()
        return hashlib.sha256(self.mesh._stamp + self._stamp + payload).hexdigest()

    def solve(self, plan, op, dev, **kwargs):
        if kwargs.get("observe") is not None:
            raise ValueError("isolated loss gradient excludes host boundary conditions")
        result = super().solve(plan, op, dev, **kwargs)
        if result["state"] == "conditional":
            buck = self.cell["class"] == "buck"
            il = result["output_A" if buck else "input_A"]
            k = result["input_A" if buck else "output_A"] / il
            nets = sorted(set().union(*self.rails))
            maps = np.array([[row.get(n, 0.) for n in nets] for row in self.rails])
            mean, pulse = cycle.average(maps, il, k, result["ripple_pp_A"])
            for values, key in ((mean, "reference_mean_W"), (pulse, "reference_pulse_W")):
                if not math.isclose(values.sum(), result[key], rel_tol=1e-6, abs_tol=1e-10):
                    raise ArithmeticError("rail loss and deposited heat disagree")
            result["reference_rails_W"] = dict(zip(nets, (mean+pulse).tolist()))
            result["terminals"] = deepcopy(self.terminals)
            audit = cycle_barrels.evaluate(self.sections, il, k, result["ripple_pp_A"])
            cycle_barrels.tag(self.mesh.board, self.mesh.fills, audit, result["reference_rails_W"])
            result["barrels"] = audit
            result["switching_Hz"] = op["f"]
            result["section_contract"] = self.section_contract(result)
            if audit["state"] in ("over_limit", "unresolved"):
                result["violations"].append("barrels " + audit["state"])
        return dict(result, verified=False, scope="independent export, other rail currents excluded")


def cooling_floor(plan, kind, op, dev, *, goal=DT_MAX_K):
    """Necessary cooling for this CCM model, independent of routing and spreading.

    Use only the converter heat. All background power and thermal slopes
    must be nonnegative and the board can only reject heat through film.
    No ripple, switching energy, or copper losses are needed for the bound.
    """
    if kind not in ("buck", "boost") or (kind == "boost" and not dev["rect"]):
        raise ValueError("unsupported converter")
    operating_cases.check_point(kind, op)
    if not all(math.isfinite(x) and x > 0 for x in (goal, plan["h"], plan["area"], dev["dcr"], dev["ron"])):
        raise ValueError("invalid cooling or resistance")
    if not all(math.isfinite(x) and x >= 0 for x in (dev["alpha"], dev["vf"])):
        raise ValueError("invalid device")
    if (plan.get("unknown") or plan.get("sinks") or not math.isfinite(plan["ambient"])
            or any(p.get("sink_G") or not all(math.isfinite(x) and x >= 0
                   for x in (p["W"], p.get("slope", 0.))) for p in plan["parts"].values())):
        raise ValueError("requires complete passive film model")
    refs = [r for r in (dev["ctrl"], dev["ind"], dev["rect"]) if r]
    if (not dev["ctrl"] or not dev["ind"] or len(set(refs)) != len(refs)
            or any(plan["parts"].get(r, {}).get("source") != "model" for r in refs)):
        raise ValueError("requires modeled converter packages")
    ambient = plan["ambient"]
    winding = dev["dcr"] * (1 + materials.ALPHA_CU * (ambient - materials.T_REF_C))
    switch = dev["ron"] * (1 + dev["alpha"] * (ambient - heat.R_ON_T_REF_C))
    if min(winding, switch) <= 0:
        raise ValueError("nonpositive ambient resistance")
    vi, vo, io = op["V_in"], op["V_out"], op["I"]
    ideal = io * vo / vi
    if kind == "boost":
        # Input current can only exceed ideal. Both terms increase above Io.
        floor = ideal**2*winding + ideal*(ideal-io)*switch + io*dev["vf"]
    elif not dev["rect"]:
        # Synchronous: Io² (Rw + D Rh + (1-D) Rl), each switch its own R_on.
        # With Rh >= Rl the loss rises with D, which is at least its value
        # at these (lowest, ambient) resistances: D Vi = Vo + Io (Rw + Rl + D (Rh - Rl)).
        # With Rh < Rl it falls with D <= 1: Io² (Rw + Rh) bounds it.
        sync = dev["ron_sync"] * (1 + dev["alpha"] * (ambient - heat.R_ON_T_REF_C))
        if not math.isfinite(sync) or sync <= 0:
            raise ValueError("invalid synchronous switch resistance")
        if switch >= sync:
            room = vi - io*(switch - sync)
            duty = (vo + io*(winding + sync)) / room if room > 0 else math.inf
            if not duty < 1:
                raise ValueError("no passive power balance")
            floor = io**2 * (winding + sync + duty*(switch - sync))
        else:
            floor = io**2 * (winding + switch)
    else:
        # P >= Io² Rw + Iin Io Rs + (Io - Iin) Vf, Iin = (Vo Io + P)/Vi.
        slope = (io*switch - dev["vf"]) / vi
        if slope >= 1:
            raise ValueError("no passive power balance")
        floor = (io**2*winding + ideal*io*switch + (io-ideal)*dev["vf"]) / (1-slope)
    conductance = 2 * plan["h"] * plan["area"] * 1e-6
    if not math.isfinite(floor) or not math.isfinite(conductance) or conductance <= 0:
        raise ValueError("invalid heat budget")
    return dict(verified=False, scope="CCM converter conduction only, ideal film spreading",
                floor_W=floor, ideal_rise_K=floor/conductance, rise_goal_K=goal,
                minimum_extra_W_K=max(0., floor/goal-conductance),
                state="additional_cooling" if floor > goal*conductance else "not_ruled_out")


def contact_probe(sheet, basis, point, *, specific, groups, lead_ohm=0.):
    """Independent contact replay using Stage 08's ContactSheet.solve interface.

    Supply three rows A, B, C on the grouped sheet's nodes in that order.
    Two quadrature samples per state integrate every quadratic loss exactly
    for triangular CCM ripple and fixed linear conductances. The exported
    host heat already includes the switch sheet. Do not add these losses.
    """
    if point["state"] != "conditional":
        raise ValueError("requires a balanced operating point")
    if not all(math.isfinite(point[k]) for k in ("input_A", "output_A", "ripple_pp_A")):
        raise ValueError("invalid CCM point")
    il = max(point["input_A"], point["output_A"])
    port = min(point["input_A"], point["output_A"])
    pp = point["ripple_pp_A"]
    if not (0 < port < il < math.inf and 0 <= pp < 2*il):
        raise ValueError("invalid CCM point")
    patterns = np.asarray(basis, float)
    if (patterns.ndim != 2 or patterns.shape[0] != 3 or not np.isfinite(patterns).all()
            or np.any(abs(patterns.sum(axis=1)) > 1e-10)):
        raise ValueError("unbalanced sheet patterns")
    a, b, c = patterns
    k = port/il
    samples = [a*i + b*port + c*(s*i-port) for s in (0, 1)
               for i in (il-pp/math.sqrt(12), il+pp/math.sqrt(12))]
    weights = np.repeat([1-k, k], 2)/2
    r = sheet.solve(samples, specific, groups=groups, lead_ohm=lead_ohm)
    power = (r.volts*np.asarray(samples)).sum(axis=1)
    if not np.isfinite(power).all() or not np.allclose(power, r.total_W, rtol=1e-7, atol=1e-12):
        raise ArithmeticError("terminal work and dissipation disagree")
    return dict(verified=False, scope="independent sheet replay, no host heat update",
                mean_A=(weights @ r.contact_A).tolist(),
                rms_A=np.sqrt(weights @ (r.contact_A**2)).tolist(),
                rms_A_mm2=np.sqrt(weights @ (r.rms_contact_A_mm2**2)).tolist(),
                board_W=float(weights @ r.board_W), lead_W=float(weights @ r.lead_W.sum(axis=1)),
                total_W=float(weights @ power))


def feed_offer(cell, observations, *, width_mm, step_mm, goal=DT_MAX_K):
    """Suggest a wider input trunk from matched balanced host and path records.

    Use Stage 07 export_path on the feed only. A uniform strip with area
    cooling has rise proportional to inverse width squared at fixed current.
    Necks, vias and changed routing break that scaling. Recheck every path.
    """
    if cell["class"] != "buck" or not observations:
        raise ValueError("need measured buck input paths")
    if not all(math.isfinite(x) and x > 0 for x in (width_mm, step_mm, goal)):
        raise ValueError("invalid routing dimensions")
    worst = 0.
    amps = 0.
    for result, audit in observations:
        row = audit["path"]
        flow = audit["contacts"]
        if (result["state"] != "conditional" or row["state"] != "nominal"
                or any(not math.isfinite(v) or not v for v in flow.values())
                or abs(math.fsum(flow.values())) > 1e-9
                or not math.isclose(sum(v for v in flow.values() if v > 0), audit["load_A"], abs_tol=1e-9)
                or row["net"] != cell["vin"] or not audit["contacts"]
                or not math.isclose(audit["load_A"], result["input_A"], abs_tol=1e-9)
                or any(not math.isclose(result["mean_injection"].get(k, math.nan), v, abs_tol=1e-9)
                       for k, v in audit["contacts"].items())
                or not all(math.isfinite(v) and v >= 0 for v in (row["rise_K"], row["rise_delta_K"]))
                or not math.isfinite(audit["load_A"]) or audit["load_A"] <= 0):
            raise ValueError("unmatched host and input audit")
        worst = max(worst, row["rise_K"] + row["rise_delta_K"])
        amps = max(amps, audit["load_A"])
    if worst <= goal:
        return None
    width = step_mm * math.ceil(width_mm * math.sqrt(worst / goal) / step_mm)
    return dict(net=cell["vin"], state="ready", load_A=amps, full_output_width_mm=width,
                basis="independent input trunk scenario", path_rise_bound_K=worst, verified=False)
