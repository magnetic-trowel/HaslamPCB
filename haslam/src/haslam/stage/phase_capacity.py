# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent current stress for direct external half-bridge phases.

A motor output may be absent from the DC supply tree. Exercise each driven
terminal group against its real exit at the declared phase load. This is a
resistive path test. It does not infer a motor waveform or add simultaneous
heat from unrelated switching states.
"""

from collections import Counter
from copy import copy, deepcopy
import math

from haslam.intent.facts import typical
from haslam.route.critical_modules import DT_MAX_K
from .dc_screen import screen
from .escape import _current_width


def phase_targets(board, cells, facts, exits):
    """Find directly connected bridge terminals, including parallel package pins."""
    facts = facts or {}
    facts = facts.get("facts", facts)
    ports = {e["net"]: e.get("port") for e in exits}
    counts = Counter(e["net"] for e in exits)
    rows = []
    for c in cells:
        if c.get("class") != "half_bridge":
            continue
        amps = typical(facts.get("cells", {}).get(c["id"], {}).get("I_out_A"))
        # A discrete cell owns one leg. Its nested bridge descriptor lists
        # the entire inverter, possibly on other stages. Integrated packages
        # list their own outputs directly on the cell.
        phases = c.get("sw_nets") or [c.get("sw")]
        for net in dict.fromkeys(phases):
            row = dict(net=net, cell=c["id"], declared_A=amps, state="unresolved", meets_full_output=False)
            rows.append(row)
            if not net or not ports.get(net) or counts[net] != 1:
                row["reason"] = "no unique direct phase exit"
                continue
            if not amps or amps <= 0 or not math.isfinite(amps):
                row["reason"] = "no positive declared phase current"
                continue
            controller = c.get("controller")
            discrete = c.get("switches") or {}
            owners = [discrete.get(k) for k in ("high", "low")] if discrete else [controller]
            groups = [
                sorted(
                    {
                        f"{f.ref}.{p.number}"
                        for f in board.footprints
                        if owner and f.uuid == owner
                        for p in f.pads
                        if p.net == net and p.number
                    }
                )
                for owner in owners
            ]
            if not all(groups):
                row["reason"] = "unidentified bridge terminal group"
                continue
            port = ports[net]
            load = max(amps, abs(port.get("current_A") or 0.0))
            width = _current_width(board, load, port["layer"])
            row.update(
                state="ready",
                load_A=load,
                terminal=groups,
                port_width_mm=port["w_mm"],
                full_output_width_mm=width,
                meets_full_output=port["w_mm"] + 0.0001 >= width,
            )
    common = Counter(r["net"] for r in rows)
    for row in rows:
        if common[row["net"]] > 1:
            row.update(state="unresolved", reason="shared phase requires a joint excitation")
    return rows


def stress(board, fills, cells, facts, exits, *, corners=False):
    """Direct phase paths. Split equally over parallel pins or test one at a time.

    Each discrete switch conducts separately. With corners=True, the hottest
    single-pin excitation bounds resistive heating under any nonnegative split
    on the same contact model. All cases must be solved and below both limits.
    """
    rows = phase_targets(board, cells, facts, exits)
    return screen_targets(board, fills, exits, rows, corners=corners, model="independent_phase_paths")


def _land_views(board, net, groups):
    """Name disjoint lands of a repeated SMD terminal only for the stress solve.

    The assembly, export and geometry audits retain the source pad numbers.
    Coalesced lands and thermal barrels remain with the compound contact model.
    """
    from haslam.route.critical_recheck import pad_poly
    from itertools import combinations

    wanted = {pin for group in groups for pin in group}
    aliases = {}
    view = board
    for i, fp in enumerate(board.footprints):
        indices = {}
        for j, p in enumerate(fp.pads):
            pin = f"{fp.ref}.{p.number}"
            if p.net == net and pin in wanted:
                indices.setdefault(pin, []).append(j)
        for pin, js in indices.items():
            if len(js) < 2 or any(getattr(fp.pads[j], "kind", "") != "smd" for j in js):
                continue
            side = f"{fp.side}.Cu"
            if any(set(fp.pads[j].layers).intersection(board.stackup.copper) != {side} for j in js):
                continue
            shapes = [pad_poly(fp, fp.pads[j], side) for j in js]
            if any(a.intersects(b) for a, b in combinations(shapes, 2)):
                continue
            ids = [fp.pads[j].uuid for j in js]
            if not all(ids) or len(set(ids)) != len(js):
                continue
            numbers = [f"stress-land-{uid}" for uid in ids]
            if any(p.number in numbers for p in fp.pads):
                continue
            if view is board:
                view = copy(board)
                view.footprints = list(board.footprints)
            if view.footprints[i] is fp:
                view.footprints[i] = copy(fp)
                view.footprints[i].pads = list(fp.pads)
            pads = view.footprints[i].pads
            for j, number in zip(js, numbers):
                pads[j] = copy(fp.pads[j])
                pads[j].number = number
            aliases[pin] = [f"{fp.ref}.{n}" for n in numbers]
    return view, aliases


def screen_targets(board, fills, exits, rows, *, corners, model):
    """Solve each source-to-port path in isolation. Retain every missing case."""
    by = {e["net"]: e for e in exits}
    for row in rows:
        if row["state"] != "ready":
            continue
        net, amps = row["net"], row["load_A"]
        e = deepcopy(by[net])
        e["port"]["current_A"] = amps
        solve_board, aliases = _land_views(board, net, row["terminal"]) if corners else (board, {})
        if aliases:
            row["parallel_lands"] = aliases
        cases = (
            [[name] for group in row["terminal"] for pin in group for name in aliases.get(pin, [pin])]
            if corners
            else row["terminal"]
        )
        results = []
        for group in cases:
            flows = dict.fromkeys(group, amps / len(group))
            (result,) = screen(solve_board, fills, [e], flows)
            if model == "independent_phase_paths":
                # Refine only a mesh pair straddling the design limit. If no
                # finer estimate can distinguish the limit, retain uncertainty.
                pitch = 0.25
                while result["state"] == "nominal" and 0 < result.get("rise_delta_K", 0.0) >= abs(
                    result["rise_K"] - DT_MAX_K
                ):
                    pitch /= 2
                    (fine,) = screen(solve_board, fills, [e], flows, pitch=pitch)
                    if fine["state"] == "nominal" and fine["nodes"] <= result["nodes"]:
                        result = dict(state="unresolved", reason="mesh did not resolve phase rise threshold")
                        break
                    result = dict(fine, pitch_mm=pitch / 2)
            results.append(dict(result, injection=flows))
        row["cases"] = results
        if any(r["state"] != "nominal" for r in results):
            row.update(
                state="unresolved",
                reason=next(r.get("reason", "no excitation") for r in results if r["state"] != "nominal"),
            )
            continue
        # Per-metric upper envelope, not a sum across mutually exclusive states.
        for key in ("rise_K", "rise_delta_K", "loss_W", "loss_delta_W", "drop_mV", "peak_A_mm2", "max_via_util"):
            row[key] = max(r.get(key, 0.0) for r in results)
        row.update(
            state="nominal", over_limit=any(r["over_limit"] for r in results) or not row["meets_full_output"]
        )
    state = "estimated" if rows else "not_applicable"
    if any(r.get("over_limit") for r in rows):
        state = "overload"
    if any(r["state"] == "unresolved" for r in rows) or (rows and all(r["state"] == "input_leg" for r in rows)):
        state = "unresolved"
    return dict(
        state=state,
        model=model,
        capacity_verified=False,
        sharing="single_pin_extremes" if corners else "equal_parallel_pins",
        results=rows,
    )
