# SPDX-License-Identifier: GPL-3.0-or-later
"""Opt-in, conditional, one-rail feedback with Stage 03, 04 and 08 installed."""
from copy import copy
import numpy as np

from haslam import materials
from haslam.route.critical_physics import via_current
from haslam.route.critical_modules import DT_MAX_K
from . import contact_temperature, cycle, operating_cases


def _without_rail(basis, plan):
    from .supply_heat import _check

    table = basis.table
    flows = [{k: v for k, v in row.items() if k in table["rail_ids"]}
             for row in table["patterns"]]
    ref = np.asarray(table["sheets"][table["rail"]])
    def heat(flow):
        if not flow:
            return np.zeros_like(basis.maps[0, 0])
        return basis.export.scene(plan, flow).q

    diag = [heat(flow) for flow in flows]
    other = {}
    for (i, j), total in basis.maps.items():
        if i == j:
            _check(diag[i].sum(), ref[i, i])
            old = diag[i]
        else:
            both = heat(cycle.combine(flows[i], flows[j]))
            # Check terminal work before subtracting nearly equal terms.
            _check(both.sum(), ref[i, i]+ref[j, j]+2*ref[i, j])
            old = both-diag[i]-diag[j]
        other[i, j] = total-old
    return other


def _cells(grid, layer, xy):
    x, y = np.floor((xy-[grid.x0, grid.y0])/grid.pitch).astype(int).T
    if (min(x) < 0 or min(y) < 0 or max(x) >= grid.nx or max(y) >= grid.ny
            or not grid.active[y, x].all()):
        raise ValueError("off-board thermal sample")
    return grid.names.index(layer.rsplit(":", 1)[0]), y, x


def _maps(grid, packets, keys):
    maps = {key: np.zeros_like(grid.lab, dtype=float) for key in keys}
    parts = {}
    for kind, layer, _, xy, f in packets:
        if kind == "lead":
            if f.any():
                raise ValueError("no lead allocation")
            continue
        k, y, x = _cells(grid, layer, xy)
        gram = f.transpose(0, 2, 1) @ f
        parts[kind] = parts.get(kind, 0.) + gram.sum(0)
        for (i, j), field in maps.items():
            np.add.at(field[k], (y, x), gram[:, i, j]*(1 if i == j else 2))
    return maps, parts


def solve(basis, plan, op, dev, case, *, faces, plating_mm, inset_mm, pitch_mm,
          specific, evidence, max_steps=12, tolerance_K=.001, count=256):
    """Replace only the chopped rail. All film heat assumed on land, zero leads.

    Supply an unchanged Stage 04 Basis and explicit Stage 03 wetting map.
    The caller retains independent geometry, evidence and capacity gates.
    """
    from . import plated_feed, supply_heat

    if (not isinstance(evidence, str) or not evidence.strip()
            or type(max_steps) is not int or max_steps < 2 or not 0 < tolerance_K <= .01):
        raise ValueError("need evidence and bounded iteration settings")
    export, table = basis.export, basis.table
    if (table["isolated"] or table["omitted_cell_caps"] != []
            or table["host"] != export._stamp.hex() or table["mesh"] != export.mesh._stamp.hex()
            or basis.stamp != operating_cases.stamp(table)):
        raise ValueError("need complete unchanged host")
    net = table["rail"]
    board = export.mesh.board
    grid = export.mesh(board, export.mesh.fills, export.options["pitch"], export.options["budget"])
    model, tags = plated_feed.feed_stack(board, export.mesh.fills, net, faces=faces,
                                        plating_mm=plating_mm, inset_mm=inset_mm, pitch_mm=pitch_mm)
    ids = table["rail_ids"]
    pins = list(dict.fromkeys(p for p, _ in tags))
    if (set(pins) != set(ids.values()) or len(pins) != len(ids)
            or [k for _, k in model.tags] != [f"{p}@{l}" for p, l in tags]):
        raise ValueError("unmatched physical contacts")
    names = {v: k for k, v in ids.items()}
    drive = [[row.get(names[p], 0.) for p in pins] for row in table["patterns"]]
    groups = [pins.index(p) for p, _ in tags]
    limits = {v.uuid: via_current(v.drill, dT=DT_MAX_K) for v in board.vias if v.net == net}
    other = _without_rail(basis, plan)
    history = []
    temperature = np.full(grid.lab.shape, materials.T_REF_C, dtype=float)

    class Point(supply_heat._Point):
        def _sources(self, scene, *args):
            mean, pulse = super()._sources(scene, *args)
            q = supply_heat._combine(maps, np.asarray(self.partition["total_A2"]))
            supply_heat._check(q.sum(), self.partition["sheet_W"][net])
            # Fixed heat in the inner solve. Outer iterations reprice it.
            scene.bypass_heat += q
            return mean, pulse

        def _balanced_field(self, scene, network, *args):
            if scene.solve_sources(network, capture=True)["state"] != "estimated":
                raise ArithmeticError("lost thermal field")
            self.temperature = scene.field+scene.plan["ambient"]

    for _ in range(max_steps):
        matrix, spans, packets = contact_temperature.resolve(
            model, lambda layer, xy: temperature[_cells(grid, layer, xy)],
            drive, specific, groups=groups)
        maps, parts = _maps(grid, packets, other)
        sections = [row for row in table["sections"] if row["net"] != net]
        if {k[0] for k in spans}-set(pins) != set(limits):
            raise ValueError("lost routing span")
        for (uid, start, end), (amps, _) in spans.items():
            if uid in limits:
                sections.append(dict(net=net, via_uuid=uid, start=start, end=end,
                                     response=amps.tolist(), capacity_A=limits[uid]))
        updated = copy(basis)
        updated.maps = other
        updated.table = table | dict(sheets=table["sheets"] | {net: matrix.tolist()},
                                     sections=sections)
        updated.stamp = operating_cases.stamp(updated.table)
        point = Point(updated, case, count)
        r = point.balance(plan, op, dev, None)
        if r["state"] != "conditional":
            return dict(state=r["state"], verified=False, history=history)
        delta = float(np.max(abs(temperature-point.temperature)))
        temperature = point.temperature
        moment = np.asarray(point.partition["total_A2"])
        watts = {k: float(np.sum(m*moment)) for k, m in parts.items()}
        supply_heat._check(sum(watts.values())+sum(r["bypass_by_ref_W"].values()), r["bypass_W"])
        history.append(dict(residual_K=delta, input_A=r["input_A"], rise_K=r["peak_rise_K"],
                            rail_W=watts, branch_A=point.partition["rms_A"],
                            section_ratio=r["supply"]["peak_utilization"]))
        if len(history) >= 2 and delta <= tolerance_K:
            return dict(state="conditional", verified=False, evidence=evidence,
                        scope="chopped rail feedback, film on copper, fixed return sharing",
                        history=history, nodes=model.n, other_copper_W=r["copper_W"],
                        bypass_esr_W=r["bypass_by_ref_W"], package_W=r["package_W"],
                        total_W=r["total_W"], external_ac_W=r["external_ripple_W"],
                        rail_spans=span_table(net, r["supply"]["sections"], packets, point.partition),
                        thermal_violations=r["violations"], high_parts=r["high_parts"],
                        junction_C=r["junction_C"], section_state=r["supply"]["state"],
                        energy_residual_W=r["energy_residual_W"])
    return dict(state="nonconverged", verified=False, history=history)


def span_table(net, sections, packets, point):
    """Return periodic current and both end powers per routing via.

    ContactStack sheet IDs in plated_feed end with a polygon index.
    Keep physical layer names for joining to Stage 07 signed cut keys.
    """
    power = {}
    for kind, layer, key, _, f in packets:
        if kind != "barrel":
            continue
        halves = power.setdefault(key, {})
        if layer in halves or layer not in key[1:]:
            raise ValueError("unmatched barrel end")
        halves[layer] = float(np.sum((f @ np.asarray(point["states_A"]).T)**2))
    result = []
    for row in sections:
        if row["net"] != net:
            continue
        key = row["via_uuid"], row["start"], row["end"]
        if key not in power:
            raise ValueError("missing plated heat")
        halves = power.pop(key)
        if set(halves) != set(key[1:]) or len(halves) != 2:
            raise ValueError("incomplete plated heat")
        layers = [k.rsplit(":", 1)[0] for k in key[1:]]
        amps = np.array(row["response"])
        signed = float(amps @ point["mean_A"])
        rms = float(np.linalg.norm(np.asarray(point["states_A"]) @ amps))
        lo, hi = row["rms_A"]
        if not lo-1e-8 <= rms <= hi+1e-8 or abs(signed) > rms+1e-8:
            raise ArithmeticError("inconsistent periodic section")
        result.append(dict(net=net, key=[key[0], *layers], mean_A=signed, rms_A=rms,
                           capacity_A=row["capacity_A"], utilization=rms/row["capacity_A"],
                           end_W={l: halves[k] for l, k in zip(layers, key[1:])}))
    return result
