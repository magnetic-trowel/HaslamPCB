# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Host-only CCM sensitivity at a fixed impedance. Never qualify a design."""

import math
from itertools import combinations

import numpy as np

from . import cycle, cycle_energy, cycle_supply, operating_cases, thermal_witness


def _check(actual, expected):
    if not np.allclose(actual, expected, rtol=2e-6, atol=1e-10):
        raise ArithmeticError("terminal and spatial power disagree")


def _combine(maps, moment):
    # Each off-diagonal map already contains twice the bilinear term.
    q = np.zeros_like(maps[0, 0])
    for (i, j), field in maps.items():
        q += field * moment[i, j]
    if not np.isfinite(q).all() or q.min() < -1e-10:
        raise ArithmeticError("nonphysical spatial power")
    return np.maximum(q, 0.0)


def cross_check(part, supply):
    """Require independent Fourier enclosures at the same balanced point."""

    def check(value, bounds):
        lo, hi = bounds
        tol = 1e-10 + 1e-7 * abs(value)
        if not lo - tol <= value <= hi + tol:
            raise ArithmeticError("periodic solution outside harmonic bounds")

    for value, bounds in zip(part["rms_A"], supply["rms_A"], strict=True):
        check(value, bounds)
    for key, value in part["sheet_W"].items():
        check(value, supply["reference_W"][key])
    for section in supply["sections"]:
        x = np.array(section["response"])
        check(math.sqrt(max(0.0, x @ part["total_A2"] @ x)), section["rms_A"])


def _resistance(case, n):
    r = cycle_supply.passive(case["resistance_ohm"], n)
    if r[0, 0] or np.any(r != np.diag(np.diag(r))) or np.any(r.diagonal() < 0):
        raise ValueError("need independent external and capacitor resistances only")
    return r.diagonal()


class Basis:
    """Polarize total host fields once. Bind to the private physical pad aliases."""

    def __init__(self, export, plan, *, extra=()):
        table = cycle_supply.extract(export, extra=extra)
        self._assemble(export, plan, table)

    def _assemble(self, export, plan, table):
        patterns = table["patterns"]
        if table["isolated"] or table["omitted_cell_caps"] or len(patterns) > 6:
            raise ValueError("need a full host with one to four explicit bypasses")
        rails = set(table["sheets"])
        pins = {
            f"{f.ref}.{p.number}": (f.ref, p.net)
            for f in export.mesh.board.footprints
            for p in f.pads
        }

        def other(flow):
            return {k: v for k, v in flow.items() if v and pins[k][1] not in rails}

        if other(export.b) != other(export.c):
            raise ValueError("incompatible switch path")
        flows = [export.a, export.b, export.c] + [
            other(export.c) | p for p in patterns[3:]
        ]
        refs = []
        for i, pattern in enumerate(patterns):
            if pattern != {
                k: v for k, v in flows[i].items() if v and pins[k][1] in rails
            }:
                raise ValueError("misaligned supply flows")
            if i >= 2:
                local = {pins[k][0] for k in pattern.keys() - patterns[1].keys()}
                if (
                    len(local) != 1
                    or local.intersection(plan["parts"])
                    or local.intersection(refs)
                ):
                    raise ValueError("ambiguous or already heated bypass")
                refs.append(local.pop())
        grid = export.mesh(
            export.mesh.board,
            export.mesh.fills,
            export.options["pitch"],
        )
        self.cells = {}
        for ref in refs:
            points = sorted(grid.contacts.get(ref, ()))
            if not points or any(not grid.active[y, x] for _, y, x in points):
                raise ValueError("missing bypass land")
            self.cells[ref] = tuple(np.array(points).T)
        maps = {}

        def add(i, j, field, loss):
            _check(field.sum(), sum(loss.values()))
            for net, sheet in table["sheets"].items():
                want = (
                    sheet[i][i]
                    if i == j
                    else sheet[i][i] + sheet[j][j] + 2 * sheet[i][j]
                )
                _check(loss.get(net, 0.0), want)
            maps[i, j] = field if i == j else field - maps[i, i] - maps[j, j]
            maps[i, j].setflags(write=False)

        for index, (i, j) in enumerate([(0, 0), (1, 1), (0, 1), (2, 2), (0, 2)]):
            add(i, j, export.maps[index], export.rails[index])
        for j in range(3, len(flows)):
            scene = export.scene(plan, flows[j])
            add(j, j, scene.q, {r["net"]: r.get("loss_W", 0.0) for r in scene.rows})
        for i, j in combinations(range(len(flows)), 2):
            if (i, j) not in maps:
                scene = export.scene(plan, cycle.combine(flows[i], flows[j]))
                add(i, j, scene.q, {r["net"]: r.get("loss_W", 0.0) for r in scene.rows})
        self.maps = maps
        self.export = export
        self.table = table
        self.stamp = operating_cases.stamp(table)

    def solve(self, plan, op, dev, case, *, count=256, network_factory=None):
        return _Point(self, case, count).balance(plan, op, dev, network_factory)

    def current_field(
        self,
        plan,
        op,
        dev,
        case,
        *,
        ref=None,
        drill_mm=0.3,
        count=256,
        network_factory=None,
    ):
        """Differentiate at this load. Use a bracketed endpoint for limit advice."""
        from .current_field import field

        point = _Point(self, case, count)
        result = {}

        def capture(*args):
            result.update(field(*args, ref=ref, drill_mm=drill_mm))

        point._balanced_field = capture
        balance = point.balance(plan, op, dev, network_factory)
        if balance["state"] != "conditional" or not result:
            raise ValueError("no balanced point for current sensitivity")
        return result


class _Point(cycle.Cycle):
    host = True

    def __init__(self, basis, case, count):
        e = basis.export
        if e._signature() != e._stamp or basis.stamp != operating_cases.stamp(
            basis.table
        ):
            raise ValueError("changed supply basis")
        if type(count) is not int or count < 1:
            raise ValueError("invalid harmonic count")
        self.resistance = _resistance(case, len(basis.table["patterns"]))
        self.basis, self.case, self.count = basis, case, count
        self.cell, self.mesh, self.options, self.ports = e.cell, e.mesh, e.options, None
        self.a, self.b = e.a, e.b
        self._stamp = self._signature()

    def _sources(self, scene, il, k, ripple, freq):
        b = self.basis
        if set(b.cells).intersection(scene.refs):
            raise ValueError("duplicate capacitor heat")
        self.args = dict(
            self.case,
            winding_A=il,
            port_A=k * il,
            ripple_pp_A=ripple,
            frequency_Hz=freq,
        )
        part = cycle_energy.partition(b.table, **self.args)
        self.partition = part
        moment = np.array(part["total_A2"])
        mean = np.outer(part["mean_A"], part["mean_A"])
        pulse = np.array(part["ac_A2"])
        _check(mean + pulse, moment)
        _check(pulse[0, 0], ripple**2 / 12)
        _check(pulse[1:, 1:].sum(), il**2 * k * (1 - k) + k * ripple**2 / 12)
        scene.bypass_heat = np.zeros_like(scene.q)
        self.local = {}
        for i, (ref, idx) in enumerate(b.cells.items(), 2):
            watts = float(moment[i, i] * self.resistance[i])
            self.local[ref] = watts
            scene.bypass_heat[idx] += watts / len(idx[0])
        _check(scene.bypass_heat.sum(), sum(self.local.values()))
        _check(list(self.local.values()), part["local_esr_W"])
        self.external = part["external_port_W"]
        self.ripple_work = float(self.resistance[1] * pulse[1, 1])
        if self.ripple_work < -1e-12:
            raise ArithmeticError("negative external ripple work")
        scene.external_ripple_W = self.ripple_work
        return _combine(b.maps, mean), _combine(b.maps, pulse)

    def balance(self, plan, op, dev, network_factory):
        result = super().solve(
            plan, op, dev, network_factory=network_factory, tolerance_W=1e-6
        )
        if result["state"] != "conditional":
            return result
        if not math.isclose(result["energy_residual_W"], 0.0, abs_tol=1e-5):
            raise ArithmeticError("heat balance did not close")
        result.pop("cap_rms_A")
        supply = cycle_supply.replay(self.basis.table, **self.args, count=self.count)
        cross_check(self.partition, supply)

        return dict(
            result,
            bypass_by_ref_W=self.local,
            external_excluded_W=self.external,
            supply=supply,
            external_ripple_W=self.ripple_work,
            scope="fixed impedance probe with land ESR heat",
        )


def _sweep(basis, plan, op, dev, request, row, rise, network):
    from copy import deepcopy

    from .operating_limits import boundary, number, point

    scenario = request["supply_cases"][row["name"]]
    limits = scenario.get("branch_limits_A", {})
    if not isinstance(limits, dict) or (
        "1" in limits and scenario.get("source_limit_A") is not None
    ):
        raise ValueError("invalid or duplicate branch limits")
    case = deepcopy(scenario["case"])
    case["inductance_H"][1][1] += row["witness_added_H"]
    count = max(256, row["harmonics"])
    lo, hi = map(number, request["search_A"])

    def evaluate(load, background=plan, factory=network):
        operating = dict(op, I=load)
        if basis.table["buck"] and op.get("I_switch") is not None:
            operating["I_switch"] = load
        r = basis.solve(
            background, operating, dev, case, count=count, network_factory=factory
        )
        p = point(r, rise)
        if p["state"] == "unknown":
            return p
        supply = r["supply"]
        lower, upper = supply["rms_A"][1]
        limit = scenario.get("source_limit_A", limits.get("1"))
        source_state = (
            "unknown"
            if limit is None
            else "over_limit"
            if lower > limit
            else "unresolved"
            if upper > limit
            else "screened"
        )
        return dict(
            p,
            input_A=r["input_A"],
            output_A=load,
            bypass_by_ref_W=r["bypass_by_ref_W"],
            external_excluded_W=r["external_excluded_W"],
            external_ripple_W=r["external_ripple_W"],
            tail_error_A=supply["tail_error_A"],
            section_state=supply["state"],
            source_state=source_state,
            branch_states=thermal_witness.branches(supply["rms_A"], limits),
            section_ratio=supply["peak_utilization"],
            external_rms_A=supply["rms_A"][1],
            energy_residual_W=r["energy_residual_W"],
            balance_residual_W=r["history"][-1]["residual_W"],
        )

    result = {
        "name": row["name"],
        "category": row["category"],
        "added_H": row["witness_added_H"],
        "drivers": row["drivers"],
        "harmonics": count,
        "output_A": boundary(evaluate, lo, hi, op["I"], 0.01),
    }

    if "sink_trials_W_K" in request:
        result["sink_trials"] = _trials(
            request["sink_trials_W_K"], plan, op["I"], evaluate, network
        )
    axis = result["output_A"]
    if axis["limit"] is not None:
        from .current_field import summary

        active = axis["next_point"]["failures"]
        if len(active) == 1:
            ref = (
                active[0].removeprefix("package:")
                if active[0] != "board_rise"
                else None
            )
            operating = dict(op, I=axis["limit"])
            if basis.table["buck"] and op.get("I_switch") is not None:
                operating["I_switch"] = axis["limit"]
            try:
                result["sensitivity"] = summary(
                    basis.current_field(
                        plan,
                        operating,
                        dev,
                        case,
                        ref=ref,
                        count=count,
                        network_factory=network,
                    )
                )
            except (ArithmeticError, ValueError, RuntimeError) as exc:
                result["field_error"] = str(exc)
        else:
            result["field_error"] = "multiple limiting targets"
    return result


def sweeps(
    export, plan, op, dev, request, witnesses, rise, network, tables, *, selected=None
):
    """Hold each distinct impedance witness fixed. Existing independent vetoes survive."""
    result = {
        "verified": False,
        "cases": [],
        "scope": "thermal only at distinct fixed witnesses, external lead heat excluded",
    }
    try:
        rows = thermal_witness.distinct(witnesses) if selected is None else selected
        if not rows:
            raise ValueError("no source, rating or loss witness")
        (table,) = tables
        if (
            table["host"] != export._stamp.hex()
            or table["mesh"] != export.mesh._stamp.hex()
        ):
            raise ValueError("stale supply basis")
        basis = Basis.__new__(Basis)
        basis._assemble(export, plan, table)
        if basis.table["active_nodes"] != witnesses["mesh"]["active_nodes"]:
            raise ValueError("witness mesh changed")
    except (
        ArithmeticError,
        KeyError,
        ValueError,
        RuntimeError,
        TypeError,
        IndexError,
    ) as exc:
        return dict(result, error=str(exc))
    for row in rows:
        try:
            bound = dict(row, category=request["supply_cases"][row["name"]]["category"])
            item = _sweep(basis, plan, op, dev, request, bound, rise, network)
        except (
            ArithmeticError,
            KeyError,
            ValueError,
            RuntimeError,
            TypeError,
            IndexError,
        ) as exc:
            item = dict(row, error=str(exc))
        result["cases"].append(item)
    return result


def attach(review, coarse, fine):
    """Summarize separately from the unbalanced band and original limits."""
    from .current_field import agreement

    notes = []
    fields = []
    review["fixed_impedance_thermal"] = notes
    for label, grid in (("coarse", coarse), ("fine", fine)):
        run = grid["fixed_impedance"]
        thermal_witness.review_bands(review, label, grid.get("supply", {}))
        if "error" in run:
            fields.append(None)
            review["incomplete"].append(label + " fixed impedance: " + run["error"])
        for case in run["cases"]:
            fields.append(case.get("sensitivity"))
            key = (
                label
                + "/fixed/"
                + case["name"]
                + "/"
                + str(case.get("added_H", case.get("witness_added_H", "")))
            )
            if "error" in case:
                review["incomplete"].append(key + ": " + case["error"])
                continue
            axis = case["output_A"]
            for tag in ("at_request", "edge"):
                if tag not in axis:
                    continue
                p = axis[tag]
                name = key + "/" + tag
                if (
                    "unresolved" in p.get("branch_states", {}).values()
                    or p["state"] == "unknown"
                    or p.get("section_state") == "unresolved"
                    or p.get("source_state") in ("unknown", "unresolved")
                ):
                    review["incomplete"].append(name)
                if (
                    "over_limit" in p.get("branch_states", {}).values()
                    or p["state"] == "exceeds"
                    or "over_limit"
                    in (
                        p.get("section_state"),
                        p.get("source_state"),
                    )
                ):
                    target = (
                        "required_vetoes"
                        if case["category"] == "required"
                        else "probe_alerts"
                    )
                    review[target].append(
                        {
                            "point": name,
                            "failures": p.get("failures", []),
                            "via_ratio": p.get("section_ratio"),
                            "source_rms_A": p.get("external_rms_A"),
                            "source_state": p.get("source_state"),
                            "branch_states": p.get("branch_states", {}),
                        }
                    )
            notes.append(
                {
                    "point": key,
                    "category": case["category"],
                    "added_H": case["added_H"],
                    "drivers": case.get("drivers", []),
                    "thermal_bracket_A": axis["bracket"],
                    "state": axis["state"],
                    "requested_rise_K": axis["at_request"].get("peak_rise_K"),
                    "field_error": case.get("field_error"),
                    "counterfactual_sink_trials": case.get("sink_trials", {}),
                }
            )

    review["hottest_observed_at_request"] = thermal_witness.hottest(notes)
    review["thermal_leads"] = agreement(fields)


def _trials(trials, plan, load, evaluate, network):
    """Only change ambient conductance. Keep the board, ratings and load fixed."""
    from copy import deepcopy

    from .operating_limits import number

    def variant(*args, **kw):
        base = network(*args, **kw)
        links = [(g, s) for _, g, s in kw["junctions"]]
        return base.variant(junctions=links)

    if not isinstance(trials, dict) or not trials:
        return {"error": "need named sink conductance trials"}
    output = {}
    for name, paths in trials.items():
        try:
            if not name.strip() or not isinstance(paths, dict) or not paths:
                raise ValueError("empty trial")
            trial = dict(plan, parts=deepcopy(plan["parts"]))
            for ref, g in paths.items():
                if ref not in trial["parts"] or number(g) <= 0:
                    raise ValueError(
                        "need positive additional W/K at a modeled junction"
                    )
                trial["parts"][ref]["sink_G"] += g
            sample = evaluate(load, trial, variant)
            output[name] = {
                k: sample[k]
                for k in (
                    "state",
                    "reason",
                    "peak_rise_K",
                    "failures",
                    "package_margin_K",
                    "source_state",
                    "branch_states",
                    "section_state",
                    "section_ratio",
                    "balance_residual_W",
                    "energy_residual_W",
                )
                if k in sample
            }
        except (ValueError, TypeError, ArithmeticError, RuntimeError, KeyError) as exc:
            output[name] = {"state": "unknown", "reason": str(exc)}
    return output
