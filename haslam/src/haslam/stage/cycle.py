# SPDX-License-Identifier: GPL-3.0-or-later
"""Isolated single-phase CCM stress on a fixed, externally verified refill.

No change to the board plan. Contacts are ideal and sheets quasi-static.
The commutating capacitor carries all chopped current. Other filters, skin,
proximity, control currents and capacitor ESR are outside this screen.
"""
from copy import deepcopy
from dataclasses import dataclass
import math

import numpy as np

from haslam import materials
from haslam.excite import dc, heat
from . import escape, operating_cases, thermal


def paths(board, cell):
    """Return signed pad currents into copper, selected by original loop identity."""
    kind = cell["class"]
    ctrl, ind = cell["controller"], cell["inductor"]
    sw, vin, out, ground = (cell[k] for k in ("sw", "vin", "vout", "gnd"))
    switches = cell["switches"]
    diode = switches.get("rectifier")
    parts = {f.uuid: f for f in board.footprints}
    if len({vin, out, sw, ground} - {None, ""}) != 4 or cell.get("topology") not in (None, kind):
        raise ValueError("need four distinct rails on a plain buck or boost")
    if kind == "buck":
        if switches.get("high") != ctrl or switches.get("low") != (diode or ctrl):
            raise ValueError("need integrated high side with internal switch or catch diode")
    elif kind != "boost" or switches.get("low") != ctrl or not diode:
        raise ValueError("need integrated boost switch and separate rectifier")
    owners = {ctrl, ind, diode} - {None}
    loop = {(u, str(n)) for u, ns in cell["loop"] for n in ([ns] if isinstance(ns, str) else ns)}
    caps = {u for u, _ in loop} - owners
    if len(caps) != 1 or not (owners | caps) <= parts.keys():
        raise ValueError("ambiguous commutation loop")
    cap, = caps
    if cap not in (cell.get("caps") or []):
        raise ValueError("unconfirmed commutation capacitor")

    def pin(u, net, use_loop=True):
        f = parts[u]
        pads = [p for p in f.pads if p.net == net and p.number
                and (not use_loop or (u, str(p.number)) in loop)]
        if len(pads) != 1:
            raise ValueError(f"need one unambiguous contact on {f.ref} / {net}")
        return f"{f.ref}.{pads[0].number}"

    g = pin(diode if kind == "buck" and diode else ctrl, ground)
    cg = pin(cap, ground)
    if kind == "buck":
        # Freewheel path, change to high-side path, local chopped loop.
        free = pin(diode, sw) if diode else pin(ctrl, sw, False)
        a = {free: 1, pin(ind, sw, False): -1, pin(ind, out, False): 1, g: -1}
        b = {pin(ctrl, vin): -1, g: 1}
        if diode:
            b.update({free: -1, pin(ctrl, sw): 1})
        c = {**b, pin(cap, vin): 1, cg: -1}
    else:
        # Charge winding, redirect into diode, local chopped loop.
        low = pin(ctrl, sw)
        a = {pin(ind, vin, False): -1, pin(ind, sw, False): 1, low: -1, g: 1}
        b = {low: 1, g: -1, pin(diode, sw): -1, pin(diode, out): 1}
        c = {**b, pin(cap, out): -1, cg: 1}
    return a, b, c


def combine(a, b, x=1., y=1.):
    return {p: x*a.get(p, 0.) + y*b.get(p, 0.) for p in sorted(a.keys() | b.keys())}


def average(maps, current, fraction, ripple):
    """Exact second moment for a triangular CCM waveform on linear resistive sheets.

    With state s in {0,1}, E[s]=k and E[i|s]=I, instantaneous injection is
    A*i + B*k*I + C*(s*i-k*I). Polarization gives Q(A+kB) from three solves.
    """
    a, b, ab, c, ac = maps
    k = fraction
    if not (0 < k < 1 and 0 <= ripple < 2*current and math.isfinite(current)):
        raise ValueError("outside continuous conduction")
    mean = current**2 * ((1-k)*a + k*ab - k*(1-k)*b)
    pulsating = current**2*k*(1-k)*c + ripple**2/12*((1-k)*a + k*ac)
    if not np.isfinite(mean+pulsating).all() or np.min(mean) < -1e-9:
        raise ArithmeticError("inconsistent sheet basis")
    return np.maximum(mean, 0.), pulsating


def device(full, facts, cell, plan):
    """Use the same component priors as the parent plan. Never cap losses by efficiency."""
    bd, feeds, cv, *_ = dc._nominal_plan(deepcopy(full), deepcopy(facts), None, thermal_plan=True)
    key = "cell:" + cell["id"]
    matches = [f for f in feeds.feeds.values() if (f.get("cell") or {}).get("src") == key]
    if len(matches) != 1 or matches[0].get("eta") is not None:
        raise ValueError("need one feed without a specified efficiency budget")
    c = matches[0]["cell"]
    ctrl, ind, rect = c["ctrl"], c["ind"], c["rect"]
    if not ctrl or not ind:
        raise ValueError("missing converter controller or winding identity")
    vals = plan["vals"]
    # each switch's own on-resistance (thermal.switch_resistance): the main switch (a buck's high side, a boost's
    # low side) and the synchronous one, where no rectifier diode takes the freewheeling current
    switches = plan["switch_R"][key]
    main, sync = switches["main"], switches["sync"]
    result = dict(ctrl=ctrl, ind=ind, rect=rect, edge=cv[key], dcr=heat.winding_R(bd, ind),
                  ron=main["value"], ron_sync=sync["value"] if sync and not rect else None,
                  switch_R=switches, alpha=vals["heat:"+ctrl, "R_on_tc_per_K"],
                  vf=vals["heat:"+rect, "V_f_V"] if rect else 0.)
    if any(not math.isfinite(result[k]) or result[k] <= 0 for k in ("ron", "dcr")):
        raise ValueError("no finite winding or switch estimate")
    if not rect and not (result["ron_sync"] and math.isfinite(result["ron_sync"]) and result["ron_sync"] > 0):
        raise ValueError("no finite synchronous switch estimate")
    return result


@dataclass(frozen=True)
class SourceTangent:
    first: tuple
    second: tuple
    input_A: float
    output_A: float
    buck: bool
    ripple_scale: float

    def supports(self, current):
        winding, port = (self.output_A, current) if self.buck else (current, self.output_A)
        if not math.isfinite(current) or current <= 0:
            return False
        k = port/winding
        return 0 < k < 1 and self.ripple_scale*k*(1-k) < 2*winding

    def __iter__(self):
        return iter(self.first)


class Cycle:
    """One geometry, port set and mesh. Reuse only the five unit heat distributions."""
    host = False

    def __init__(self, mesh, exits, cell, plan, *, pitch=.35, budget=14500, sheet_pitch=.25):
        if not math.isfinite(sheet_pitch) or sheet_pitch <= 0:
            raise ValueError("invalid sheet pitch")
        self.cell = deepcopy(cell)
        self.exits = deepcopy(exits)
        self.mesh = mesh
        self.a, self.b, c = paths(mesh.board, cell)
        nets = [cell[n] for n in ("vin", "vout", "gnd")]
        self.ports = [e for e in self.exits if e["net"] in nets]
        if sorted(e["net"] for e in self.ports) != sorted(nets):
            raise ValueError("need unique input, output and return exits")
        self.c = c
        self.contacts = dict.fromkeys(self.a.keys() | self.b.keys() | c.keys(), 0.)
        self.maps = []
        self.options = dict(grid_factory=mesh, pitch=pitch, budget=budget, sheet_pitch=sheet_pitch)
        for flow in (self.a, self.b, combine(self.a, self.b), c, combine(self.a, c)):
            scene = self.scene(plan, flow)
            self.maps.append(scene.q)
        self._stamp = self._signature()

    def _signature(self):
        return operating_cases.stamp(self.cell, self.ports, self.options["pitch"],
                                     self.options["budget"], self.options["sheet_pitch"])

    def scene(self, plan, flow):
        scene = thermal.Scene(self.mesh.board, self.mesh.fills, dict(plan, injection=self.contacts | flow),
                              self.ports, **self.options)
        for r in scene.rows:
            if r["state"] not in ("nominal", "no_dc_excitation"):
                raise ValueError(f"{r['net']}: {r.get('reason', r['state'])}")
        return scene

    def _sources(self, scene, il, k, ripple, freq):
        scene.external_ripple_W = 0.0
        return average(self.maps, il, k, ripple)

    def solve(self, plan, op, dev, *, max_steps=48, tolerance_W=1e-5, observe=None,
              network_factory=None):
        """Call observe(scene, network, derivative) only at a balanced CCM point.

        The derivative is a local input-current linearization of reference
        copper heat, ambient package heat and package temperature slopes.
        network_factory supports controlled thermal-only perturbations.
        """
        if self._signature() != self._stamp:
            raise ValueError("changed terminals or mesh require new sheet maps")
        kind = self.cell["class"]
        operating_cases.check_point(kind, op)
        buck = kind == "buck"
        vi, vo, io, freq = op["V_in"], op["V_out"], op["I"], op["f"]
        if not 0 < tolerance_W <= 1e-5 or max_steps < 1:
            raise ValueError("invalid balance settings")
        source = (op.get("sources") or {}).get("I_switch_A")
        if op.get("I_switch") is not None and source != "class prior":
            if not buck or not math.isclose(op["I_switch"], io):
                raise ValueError("independent switch current requires a different model")
        if not op.get("L_ind") or not math.isfinite(op["L_ind"]) or op["L_ind"] <= 0:
            raise ValueError("unknown inductance")
        if not all(math.isfinite(dev[k]) and dev[k] > 0 for k in ("ron", "dcr")):
            raise ValueError("invalid resistance")
        if not dev["rect"] and not (dev.get("ron_sync") and math.isfinite(dev["ron_sync"]) and dev["ron_sync"] > 0):
            raise ValueError("invalid synchronous switch resistance")
        if not all(math.isfinite(dev[k]) and dev[k] >= 0 for k in ("vf", "alpha")):
            raise ValueError("invalid device parameters")
        p = dict(plan, parts=deepcopy(plan["parts"]))
        pa = p["parts"]
        ctrl, ind, diode = dev["ctrl"], dev["ind"], dev["rect"]
        by_id = {f.uuid: f.ref for f in self.mesh.board.footprints}
        if (ctrl, ind, diode) != (by_id[self.cell["controller"]], by_id[self.cell["inductor"]],
                                 by_id.get(self.cell["switches"].get("rectifier"))):
            raise ValueError("device identity mismatch")
        for ref in filter(None, (ctrl, ind, diode)):
            if ref not in pa or pa[ref]["source"] != "model":
                raise ValueError("cannot replace missing or specified package heat")
        # Obtain the boundary and thermal contacts once. The sheet heat below
        # replaces the scene's DC-only excitation on every iteration.
        scene = thermal.Scene(self.mesh.board, self.mesh.fills, dict(p, injection={}),
                              None if self.host else [], **self.options)
        grid = scene.grid
        gaps = grid.board.stackup.gaps
        if len(gaps) != len(grid.names)-1 or any(g <= 0 for g in gaps):
            raise ValueError("incomplete dielectric gaps")
        network = (network_factory or thermal.Thermal)(grid, gaps, h=p["h"], substrate=grid.active,
                                  junctions=scene.junctions, sinks=scene.sinks)
        owners = {ctrl, ind, diode} - {None}
        if (scene.missing or scene.unknown or not owners <= set(scene.refs)
                or (not self.host and set(scene.refs) != owners)):
            raise ValueError("incomplete or shared package model")
        amb = plan["ambient"]
        history = []
        pout = io*vo
        iin = pout/vi

        def excite(iin, io=io):
            il, port = (io, iin) if buck else (iin, io)
            k = port/il
            duty = k if buck else 1-k
            if not 0 < duty < 1:
                return "outside conversion region"
            ripple = (vi if buck else vo)*duty*(1-duty)/(op["L_ind"]*freq)
            if ripple >= 2*il:
                return "possible DCM"
            mean, pulse = self._sources(scene, il, k, ripple, freq)
            scene.q = mean + pulse
            i2 = il**2 + ripple**2/12
            # the main switch conducts for the duty, the synchronous one (no rectifier diode) for the rest, each
            # through its own on-resistance
            conduction = i2*(dev["ron"]*duty + (0. if diode else dev["ron_sync"]*(1-duty)))
            edge_data = dict(dev["edge"], f_sw_Hz=freq)
            if "t_i" in op:
                if not math.isfinite(op["t_i"]) or op["t_i"] <= 0:
                    raise ValueError("invalid current transition time")
                edge_data["t_i_s"] = op["t_i"]
            edge = heat.switching_loss(vi if buck else vo, il, edge_data)
            if not math.isfinite(edge) or edge < 0:
                raise ValueError("invalid switching loss")
            for ref, loss, slope, t0 in (
                (ctrl, conduction+edge, conduction*dev["alpha"], heat.R_ON_T_REF_C),
                (ind, i2*dev["dcr"], i2*dev["dcr"]*materials.ALPHA_CU, materials.T_REF_C),
                (diode, (io-iin if buck else io)*dev["vf"], 0., 25.),
            ):
                if ref:
                    pa[ref].update(W=loss+slope*(amb-t0), slope=slope, loss_W=loss)
            scene.p = np.array([pa[r]["W"] for r in scene.refs])
            scene.s = np.array([pa[r]["slope"] for r in scene.refs])
            return il, port, duty, ripple, mean, pulse, i2

        for _ in range(max_steps):
            point = excite(iin)
            if isinstance(point, str):
                return dict(state=point, history=history)
            il, port, duty, ripple, mean, pulse, i2 = point
            result = scene.solve_sources(network)
            if result["state"] != "estimated":
                return dict(state=result["state"], history=history)
            # Neighboring packages heat the host but are outside converter losses.
            loss = result["total_W"]
            if self.host:
                loss = result["copper_W"] + result.get("bypass_W", 0.) + math.fsum(result["packages"][r]["hot_W"] for r in owners)
                # Mean boundary voltage excludes DC lead drop. AC lead work
                # leaves the converter but does not heat the board.
                loss += scene.external_ripple_W
            error = vi*iin - pout - loss
            if not math.isfinite(error):
                return dict(state="nonfinite", history=history)
            history.append(dict(input_A=iin, residual_W=error))
            if abs(error) <= tolerance_W:
                break
            # Accelerate the low-current branch with bounded secant steps.
            step = -error/vi
            if len(history) > 1:
                last = history[-2]
                delta = error - last["residual_W"]
                if delta and error < 0 and last["residual_W"] < error:
                    secant = -error * (iin-last["input_A"]) / delta
                    step = max(step, min(4*step, secant))
            iin += step
        else:
            return dict(state="nonconverged", history=history)

        if getattr(self, "_balanced_field", None) is not None:
            self._balanced_field(scene, network, excite, iin, io, owners, vi, vo)
        if observe is not None:
            delta = iin * 1e-4
            samples = []
            for current in (iin-delta, iin+delta):
                if isinstance(excite(current), str):
                    raise ValueError("linearization crosses mode boundary")
                samples.append((scene.q, scene.p, scene.s))
            excite(iin)
            derivative = tuple((b-a)/(2*delta) for a, b in zip(*samples))
            centered = (scene.q, scene.p, scene.s)
            curvature = tuple(((a-x)+(b-x))/delta**2
                              for a, x, b in zip(samples[0], centered, samples[1]))
            scale = (vi if buck else vo)/(op["L_ind"]*freq)
            observe(scene, network, SourceTangent(derivative, curvature, iin, io, buck, scale))

        # The inductor-side boundary sees triangular ripple. The opposing
        # port is buffered by the commutation capacitor in this model.
        # Width of the single shared return is a lower bound where input and
        # output returns separate outside the stage.
        currents = dict(zip((self.cell[n] for n in ("vin", "vout", "gnd")), (iin, io, abs(iin-io))))
        rms = {net: math.hypot(i, ripple/math.sqrt(12) if net != self.cell["vin" if buck else "vout"] else 0.)
               for net, i in currents.items()}
        widths = {}
        for e in self.ports or ():
            net, pad = e["net"], e["port"]
            width = escape._current_width(self.mesh.board, rms[net], pad["layer"])
            widths[net] = dict(mean_A=currents[net], rms_A=rms[net], required_mm=width, actual_mm=pad["w_mm"],
                               narrow=width > pad["w_mm"]+.0001)
        flags = []
        if result["excess_K"] > 0:
            flags.append("thermal limit")
        if any(w["narrow"] for w in widths.values()):
            flags.append("exit width")
        return dict(result, state="conditional", violations=flags, history=history, pitch_mm=scene.grid.pitch,
                    conversion_loss_W=loss, widths=widths, duty=duty, input_A=iin, output_A=io, ripple_pp_A=ripple,
                    peak_A=il+ripple/2, rms_A=math.sqrt(i2), cap_rms_A=math.sqrt((port/il)*i2-port**2),
                    reference_mean_W=float(mean.sum()), reference_pulse_W=float(pulse.sum()),
                    mean_injection=combine(self.a, self.b, il, port), verified=False)
