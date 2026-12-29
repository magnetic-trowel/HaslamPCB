# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Prescribed-contact EM, leakage, pulse, concentration and thermal experiments.

Every electrical and thermal experiment sees the same KiCad-saved copper.
The full PEEC backend runs with every net present, regardless of the brief.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from hashlib import sha256
import math
from time import perf_counter

import numpy as np

import matrix9
import measure9
from haslam.em import solve as em, thermal
from haslam.em.kicad import BoardMesh, canonical_order
from haslam.excite import capacitive, evaluate, heat, hotloop


SOLVE_TOL = 1e-8


def extrema(current, power, section, ix, names, labels, grid):
    """Loss-weighted directional current density on bars and plated sections.

    Keep the raw maximum separate. Resolving sharper corners can increase it.
    """
    j = np.abs(current)/section
    k = int(np.argmax(j))
    a = np.average(j*j, weights=power)
    return dict(loss_weighted_rms_A_mm2=math.sqrt(a), maximum_A_mm2=float(j[k]),
                maximum_xy_mm=grid[k, :2], maximum_net=names[labels[k]],
                via_peak_A=float(np.max(np.abs(current[ix:]), initial=0.)),
                via_peak_A_mm2=float(np.max(j[ix:], initial=0.)), via_W=float(power[ix:].sum()))


class BranchMap:
    """Map every electrical branch back to its two heat cells and its 3D path."""
    def __init__(self, n):
        m = n.m
        if n.lump or m.internal:
            raise ValueError("unsupported electrical bridges")
        self.n = n
        start = np.zeros((n.n_br, 3), dtype=int)
        end = np.zeros_like(start)
        self.section = section = np.zeros(n.n_br)
        sub = np.asarray(n.subs)*1e3
        for axis, di, dj in (("x", 1, 0), ("y", 0, 1)):
            f = n.fil[axis]
            k = slice(n.off[axis], n.off[axis]+len(f["a"]))
            l = n.layer_of_sub[f["s"]]
            start[k] = np.column_stack([l, f["j"], f["i"]])
            end[k] = start[k]+(0,dj,di)
            width = np.stack([m.bars(t, axis)[0] for t in range(len(m.layers))])
            section[k] = width[l, f["j"], f["i"]]*sub[f["s"], 1]
        k = n.off["v"]
        for land in n.via_nodes:
            for (_, a), (_, b) in zip(land, land[1:]):
                if n.node[a] == n.node[b]:
                    continue
                start[k], end[k] = (a, b) if n.br_a[k] == n.node[a] else (b, a)
                k += 1
        if k != n.n_br:
            raise ValueError("unknown branch mapping")
        self.a, self.b = tuple(start.T), tuple(end.T)
        if (not np.array_equal(n.node[self.a], n.br_a)
                or not np.array_equal(n.node[self.b], n.br_b)):
            raise ArithmeticError("inconsistent branch end cells")
        self.labels = m.lab[self.a]
        if not np.array_equal(self.labels, m.lab[self.b]):
            raise ArithmeticError("branch crosses nets")
        via = slice(n.off["v"], None)
        section[via] = (n.vseg[:, 5] - n.vseg[:, 4])*1e6/(m.sigma*n.R[via])
        if not np.all(np.isfinite(section) & (section > 0)):
            raise ArithmeticError("invalid electrical cross-section")

        def xyz(idx):
            l, j, i = idx
            return np.column_stack([m.x0+(i+.5)*m.pitch, m.y0+(j+.5)*m.pitch,
                                    np.array([r.z+r.t/2 for r in m.layers])[l]])
        active = np.nonzero(n.node >= 0)
        ids = n.node[active]
        self.pos = (np.stack([np.bincount(ids, weights=v) for v in xyz(active).T])
                    / np.bincount(ids)).T
        a, b = xyz(self.a), xyz(self.b)
        for axis, f in n.fil.items():
            k = slice(n.off[axis], n.off[axis]+len(f["a"]))
            a[k, 2] = b[k, 2] = sub[f["s"], 0] + sub[f["s"], 1]/2
        a[via] = n.vseg[:, [2,3,4]]*1e3
        b[via] = n.vseg[:, [2,3,5]]*1e3
        # Connect every branch to its contracted electrical node, using a
        # straight path inside the equipotential contact. Centering avoids
        # cancellation at large board coordinates.
        self.mid = (a+b)*.5
        self.origin = self.pos.mean(axis=0)
        self.pos -= self.origin
        a -= self.origin
        b -= self.origin
        self.area = .5*(np.cross(self.pos[n.br_a], a) + np.cross(a, b)
                       + np.cross(b, self.pos[n.br_b]))

    def joule(self, power):
        q = np.zeros(self.n.m.lab.shape)
        for end in (self.a, self.b):
            np.add.at(q, end, power/2)
        if not np.isclose(q.sum(), power.sum(), rtol=1e-11, atol=0):
            raise ArithmeticError("heat map energy mismatch")
        return q

    def by_net(self, power):
        names = self.n.m.nets
        values = np.bincount(self.labels, weights=power, minlength=len(names))
        return {k: float(v) for k, v in zip(names, values)}

    def distribution(self, current, power, driven):
        summary = extrema(current, power, self.section, self.n.off["v"],
                          self.n.m.nets, self.labels, self.mid)
        by_net = summary["driven"] = {}
        via = self.n.off["v"]
        amplitude = np.abs(current)
        density = amplitude/self.section

        def point(index):
            a = self.n.m.layers[self.a[0][index]].name
            b = self.n.m.layers[self.b[0][index]].name
            return dict(xy_mm=self.mid[index, :2], layer_from=a, layer_to=b,
                        section_mm2=float(self.section[index]), plated=bool(index >= via),
                        magnitude_A=float(amplitude[index]), density_A_mm2=float(density[index]),
                        loss_W=float(power[index]))

        for label, net in enumerate(self.n.m.nets):
            if net not in driven:
                continue
            ix = np.flatnonzero(self.labels == label)
            plated = ix[ix >= via]
            p = power[ix]
            if not p.sum() > 0:
                continue
            # These locations are directional grid bars. Corner singularities
            # and varying cell area make them diagnostics, never design rules.
            by_net[net] = dict(
                loss_weighted_rms_A_mm2=math.sqrt(np.average(density[ix]**2, weights=p)),
                via_W=float(power[plated].sum()), plated_sections=len(plated),
                density_peak=point(ix[np.argmax(density[ix])]),
                branch_loss_peak=point(ix[np.argmax(p)]),
                via_current_peak=point(plated[np.argmax(amplitude[plated])]) if len(plated) else None)
        return summary

    def moment(self, bm, current, legs, layers):
        """Complex signed mm² per ampere for an ordered, explicitly closed loop."""
        n = self.n
        def pad(t):
            layer, g, _ = next(q for q in bm.pads[t] if not layers.get(t) or q[0] == layers[t])
            lay = n.m.layers[bm.li[layer]]
            return np.array([g.centroid.x, g.centroid.y, lay.z+lay.t/2])-self.origin
        vector = current @ self.area
        residual = current @ (self.pos[n.br_b]-self.pos[n.br_a])
        for leg, after in zip(legs, legs[1:]+legs[:1]):
            t, u = leg[2], after[1]
            path = np.array([self.pos[n.term_node[t]], pad(t), pad(u), self.pos[n.term_node[u]]])
            vector += .5*np.cross(path[:-1], path[1:]).sum(axis=0)
            residual += path[-1]-path[0]
        return dict(real_mm2=vector.real, imag_mm2=vector.imag,
                    norm_mm2=float(np.linalg.norm(vector)),
                    closure_mm=float(np.linalg.norm(residual)))


@dataclass
class Port:
    values: dict
    v: dict
    current: np.ndarray
    power: np.ndarray
    LI: np.ndarray


def ports(bm, cfg, nsub):
    """No hidden loads or internal current shortcuts from circuit recognition."""
    names = set(cfg["pins"].values())
    for token, pads in sorted(bm.pads.items()):
        if not pads or pads[0][2].net not in names:
            continue
        groups = defaultdict(list)
        for contact in pads:
            groups[id(contact[2])].append(contact)
        if len(groups) == 1:
            bm.pad(token)
            continue
        # Repeated passive pin labels are distinct physical lands. Record an
        # equipotential for each land without shorting them through its part.
        if token in cfg["pins"]:
            raise ValueError("ambiguous driven pad")
        for j, group in enumerate(groups.values()):
            label = f"physical:{j}:{token}"
            if label in bm.pads:
                raise ValueError("ambiguous passive pad")
            bm.pads[label], bm.fp_of[label] = group, bm.fp_of[token]
            try:
                bm.pad(label)
            finally:
                del bm.pads[label], bm.fp_of[label]
    n = em.Network(bm.m)
    if set(cfg["pins"])-n.term_node.keys():
        raise ValueError("missing terminal")
    if any(n.comp[n.term_node[t]] != n.comp[n.term_node[u]] for t, net in cfg["pins"].items()
           for u, net2 in cfg["pins"].items() if net == net2):
        raise ValueError("terminal network split")
    op = em.Operator(n)
    branches = BranchMap(n)

    def solve(patterns, hz):
        base = n.R
        try:
            if hz:
                n.R = hotloop._skin_R(n, hz, nsub)
            solutions = em.potentials_many(bm.m, patterns, hz, net=n, op=op, light=True,
                                           tol=SOLVE_TOL, leak=1e-12, skip_open=True)
        finally:
            n.R = base
        out = []
        for inj, (v, info) in zip(patterns, solutions, strict=True):
            if info["unbalanced"] or not info["converged"]:
                raise ArithmeticError("open terminal or solver did not converge")
            i = info["I"]
            power = np.real(info["sys"].zdiag)*np.abs(i)**2
            dissipated = float(power.sum())
            supplied = math.fsum(v[k].real*a for k, a in inj.items())
            if not (np.all(np.isfinite(power)) and np.min(power) >= 0 and dissipated > 0
                    and math.isfinite(supplied) and supplied > 0):
                raise ArithmeticError("non-passive terminal power")
            # Independent incidence assembly includes each island's eliminated reference.
            kcl = np.zeros(n.n_nodes, dtype=complex)
            np.add.at(kcl, n.br_a, i)
            np.add.at(kcl, n.br_b, -i)
            for k, a in inj.items():
                kcl[n.term_node[k]] -= a
            residual = float(np.linalg.norm(kcl)/np.linalg.norm(list(inj.values())))
            energy = abs(dissipated-supplied)/dissipated
            li = op.L_apply(i) + n.Lc_apply(i)
            inductance = float(np.vdot(i, li).real)
            if not math.isfinite(inductance) or inductance <= 0:
                raise ArithmeticError("nonpositive stored magnetic energy")
            if max(residual, energy) > math.sqrt(SOLVE_TOL):
                raise ArithmeticError("failed solver consistency checks")
            by_net = branches.by_net(power)
            row = dict(frequency_Hz=hz, loss_W=dissipated, by_net_W=by_net, port_W=supplied,
                       energy_relative=energy, kcl_relative=residual, iterations=info["iters"],
                       copper_H=inductance, concentration=branches.distribution(
                           i, power, {cfg["pins"][name] for name in inj}))
            out.append(Port(row, v, i, power, li))
        return out
    return solve, branches

def unit_pattern(legs):
    inj = defaultdict(float)
    for _, a, b in legs:
        inj[a] += 1.
        inj[b] -= 1.
    if not any(inj.values()):
        raise ValueError("loop cancels at every terminal")
    return dict(inj)


def harmonics(corner, samples, terms=199):
    """Log R(f) and linear interpolation of normalized branch loss patterns.

    The terminal total matches the independent trapezoidal spectral integration.
    High-frequency extrapolation is disclosed separately instead of hidden in P.
    """
    r = np.array([v.values["loss_W"] for v in samples])
    f = np.array([v.values["frequency_Hz"] for v in samples])
    if not (len(r) >= 2 and np.all(r > 0) and np.all(np.diff(f) > 0)):
        raise ArithmeticError("need increasing measured frequencies")
    n = np.arange(1, terms+1)
    frequency = n*corner["frequency_Hz"]
    ramps = (np.sinc(frequency*corner["rise_s"])
             - np.sinc(frequency*corner["fall_s"])*np.exp(-2j*np.pi*n*corner["duty"]))
    rms2 = (abs(ramps)*corner["current_A"]/(np.pi*n))**2/2
    basis = np.stack([np.interp(np.log(frequency), np.log(f), v) for v in np.eye(len(f))])
    resistance = np.exp(np.log(r)@basis)*np.sqrt(np.maximum(1., frequency/f[-1]))
    weighted = resistance*rms2
    coeff = (basis@weighted)/r
    power = sum(u.power*c for u, c in zip(samples, coeff))
    if not math.isclose(float(power.sum()), float(weighted.sum()), rel_tol=1e-12):
        raise ArithmeticError("spectral power does not map to copper")
    report = dict(loss_W=float(weighted.sum()), terms=terms, lower_unmeasured_W=float(weighted[frequency<f[0]].sum()),
                  upper_extrapolated_W=float(weighted[frequency>f[-1]].sum()),
                  sampled_A2=float(rms2.sum()), highest_measured_Hz=float(f[-1]),
                  interpolation_coeff_A2=coeff)
    return report, power


def thermal_map(bm, branches, settings, power):
    m = bm.m
    active = heat._substrate_mask(m, bm.b)
    air = settings["h_W_m2K"]
    model = thermal.Thermal(m, bm.b.stackup.gaps, h=air, substrate=active)
    copper = branches.joule(power)
    if np.any(copper[:, ~active] > 0):
        raise ArithmeticError("heat located outside the laminate")
    parts = np.zeros_like(copper)
    for ref, watts in settings.get("part_W", {}).items():
        if not watts:
            continue
        cells = np.zeros_like(copper, dtype=bool)
        for token, pads in bm.pads.items():
            if bm.fp_of[token].ref == ref:
                for layer, g, pad in pads:
                    l = bm.li[layer]
                    cells[l] |= m.cells_under(l, g, pad.net)
        cells[:, ~active] = False
        count = int(cells.sum())
        if not count:
            raise ValueError("unresolved part heat contact")
        parts[cells] += watts/count
    q = copper+parts
    temperature = model.solve(q)
    dissipated = float(q.sum())
    released = float(temperature[[0,-1]][:,active].sum()*air*(m.pitch*1e-3)**2)
    residual = abs(dissipated-released)/dissipated
    if not math.isfinite(residual) or residual > 1e-6:
        raise ArithmeticError("thermal energy did not balance")
    layer, j, i = np.unravel_index(temperature.argmax(), temperature.shape)
    return dict(rise_K=float(temperature.max()), peak_C=float(temperature.max()+settings["ambient_C"]),
                location_mm=[m.x0+(i+.5)*m.pitch, m.y0+(j+.5)*m.pitch],
                layer=m.layers[layer].name, copper_W=float(copper.sum()), part_W=float(parts.sum()),
                to_air_W=released, energy_relative=residual, active_cells=model.n_cells)


def terminal_experiment(bm, cfg, nsub, multipliers):
    solve, mapping = ports(bm, cfg, nsub)
    dc_pattern = {k: a for row in cfg["loads"].values() for k,a in row.items()}
    patterns = {(None, "drive"):dc_pattern}
    for name, spec in cfg["loops"].items():
        for kind in ("drive", "receiver"):
            if kind in spec:
                patterns[(name, kind)] = unit_pattern(spec[kind])
    results = dict(zip(patterns, solve(list(patterns.values()), 0.), strict=True))
    dc = results.pop((None, "drive"))
    by_net = {}
    for n, row in cfg["loads"].items():
        plus = [dc.v[t].real for t,i in row.items() if i>0]
        minus = [dc.v[t].real for t,i in row.items() if i<0]
        by_net[n] = max(plus)-min(minus)
    dc.values["drop_V"] = by_net
    dc.values["sense_V"] = {k: (dc.v[s["positive"]]-dc.v[s["negative"]]).real
                            for k,s in cfg["sense"].items()}
    out = dict(dc=dc.values, loops={}, switching={})
    for name, spec in cfg["loops"].items():
        path = out["loops"][name] = {}
        src = results[name, "drive"]
        for kind in ("drive", "receiver"):
            if kind not in spec:
                continue
            s = results[name, kind]
            path[kind] = s.values
            if cfg["closure"][name]["complete"]:
                path[kind]["moment"] = mapping.moment(bm, s.current, spec[kind],
                                                       spec.get("contact_layers", {}))
        if "receiver" in spec:
            r = results[name, "receiver"]
            xy = float(np.vdot(r.current, src.LI).real)
            yx = float(np.vdot(src.current, r.LI).real)
            limit = math.sqrt(src.values["copper_H"]*r.values["copper_H"])
            forward = math.fsum(src.v[t].real*v for t,v in patterns[name,"receiver"].items())
            reverse = math.fsum(r.v[t].real*v for t,v in patterns[name,"drive"].items())
            rlimit = math.sqrt(src.values["loss_W"]*r.values["loss_W"])
            magnetic = dict(copper_mutual_H=xy, reciprocal_H=yx, energy_bound_H=limit,
                            shared_ohm=forward, reciprocal_ohm=reverse, passivity_bound_ohm=rlimit)
            if "di_dt_A_per_s" in spec:
                magnetic["inductive_V"] = xy*spec["di_dt_A_per_s"]
            if "current_A" in spec:
                magnetic["shared_V"] = forward*spec["current_A"]
            path["coupling"] = magnetic
            if (abs(xy) > (1+SOLVE_TOL)*limit or abs(xy-yx) > SOLVE_TOL*limit or
                    abs(forward) > (1+SOLVE_TOL)*rlimit or abs(forward-reverse) > SOLVE_TOL*rlimit):
                raise ArithmeticError("passivity or reciprocity failed")
    power = dc.power.copy()
    for sw, name in cfg["drives"].items():
        spec = cfg["loops"][name]
        point = cfg["points"]["nominal"][sw]
        samples = []
        for k in multipliers:
            sol, = solve([patterns[name,"drive"]], point["frequency_Hz"]*k)
            if cfg["closure"][name]["complete"]:
                sol.values["moment"] = mapping.moment(bm, sol.current, spec["drive"],
                                                       spec.get("contact_layers", {}))
            if "receiver" in spec:
                z = sum(sol.v[t]*a for t,a in patterns[name,"receiver"].items())
                sol.values["transfer_ohm"] = dict(real=z.real, imag=z.imag, magnitude=abs(z))
            samples.append(sol)
        response = out["switching"][sw] = dict(loop=name, samples=[s.values for s in samples], pulse={})
        for corner, specs in cfg["points"].items():
            pulse, ac = harmonics(specs[sw], samples)
            pulse["by_net_W"] = mapping.by_net(ac)
            response["pulse"][corner] = pulse
            if corner == "nominal":
                power += ac
    if len(cfg["drives"]) > 1:
        out["thermal_error"] = "phase correlation required for simultaneous heating"
    else:
        try:
            out["thermal"] = thermal_map(bm, mapping, cfg["thermal"], power)
        except (ValueError, ArithmeticError, KeyError) as exc:
            out["thermal_error"] = str(exc)
    return out

DEFAULT_MM = (.30, .20)
# Generic interleaved pitches reduce phase locking against a repeated pad
# pitch. Exhaust these before falling back to sub-0.125 mm meshes.
ALTERNATE_MM = (.25, .175, .15, .125, .225, .1875, .1625, .1375, .1125, .10)


def preflight(path, board, fills, pitch):
    """Reject contact mergers, split returns and missing magnetic segments.

    Use the same pitch for every admissible matched layout. The permutation
    depends only on mesh topology, never on any measured objective.
    """
    canonical_order(board)
    board.stackup, _, _ = evaluate.assume_stackup(board)
    bm = BoardMesh(str(path), evaluate.board_window(board), pitch, nsub=2,
                   b=board, fills=fills, topology="check")
    diagnostics = {k:v for k,v in bm.topology.items() if k in ("splits","joins","unresolved") and v}
    if bm.n_bridges:
        diagnostics["lumped_links"] = bm.n_bridges
    if not diagnostics:
        return {}
    return diagnostics


def common_pitches(inputs, initial=DEFAULT_MM, alternate=ALTERNATE_MM):
    """Plan two topology-faithful grids for every member of the matched set."""
    accepted, rejected = [], {}
    for pitch in (*initial, *alternate):
        if not math.isfinite(pitch) or pitch <= 0 or pitch in accepted:
            raise ValueError("invalid field pitch")
        for job, args in inputs.items():
            verdict = preflight(*args, pitch)
            if verdict:
                rejected[str(pitch)] = dict(job=job, conflict=verdict)
                break
        else:
            accepted.append(pitch)
        if len(accepted) == len(initial):
            break
    return dict(pitches_mm=sorted(accepted, reverse=True), rejected=rejected,
                complete=len(accepted) >= len(initial), jobs=sorted(inputs))


def study(path, board, fills, cfg, pitches=DEFAULT_MM, nsub=2, multipliers=(1,3,5)):
    start = perf_counter()
    canonical_order(board)
    board.stackup, _, _ = evaluate.assume_stackup(board)
    rows = []
    for pitch in pitches:
        begin = perf_counter()
        bm = BoardMesh(str(path), evaluate.board_window(board), pitch, nsub=nsub,
                       b=board, fills=fills, topology="check")
        m = bm.m
        row = dict(pitch_mm=m.pitch, nsub=nsub, topology=bm.topology, shape=m.lab.shape,
                   mesh_sha256=sha256(m.lab.tobytes()+m.cov.tobytes()).hexdigest(),
                   mesh_s=perf_counter()-begin)
        rows.append(row)
        if bm.n_bridges or any(bm.topology[k] for k in ("splits", "joins", "unresolved")):
            row["topology_error"] = "mesh does not preserve all real pad and via islands"
            continue
        static = row["static"] = {}
        if cfg["drives"]:
            for tag, edge in (("full", False), ("partial", True)):
                tic = perf_counter()
                try:
                    es = capacitive._solver(board, bm, edge)
                    static[tag] = matrix9.evaluate(es, cfg["drives"], cfg["observations"],
                                                   cfg["points"]["nominal"])
                    static[tag]["seconds"] = perf_counter()-tic
                except (ValueError, ArithmeticError, RuntimeError, KeyError) as exc:
                    static[tag] = dict(error=str(exc))
        tic = perf_counter()
        try:
            with em.Operator.temporary_kernels():
                row["terminal"] = terminal_experiment(bm, cfg, nsub, multipliers)
        except (ValueError, ArithmeticError, RuntimeError, KeyError) as exc:
            row["terminal_error"] = str(exc)
        row.update(terminal_s=perf_counter()-tic, seconds=perf_counter()-begin)
    return dict(grids=rows, inputs=cfg, seconds=perf_counter()-start,
                stackup=board.stackup.to_dict(), solve_tolerance=SOLVE_TOL,
                harmonics=list(multipliers))
