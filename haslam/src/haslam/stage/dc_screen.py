# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Nominal DC response of isolated copper, including the actual exit as a contact.

An ideal circular contact occupies the trace end. Each rail is solved separately.
The film model cannot establish component, enclosure or combined board temperatures.
No contribution from this calculation is summed with the switching loop surrogate.
"""
import math
from collections import Counter

from shapely.geometry import Point

from haslam.physics import copper_sheet, width
from haslam.route.critical_modules import DT_MAX_K
from haslam.route.critical_physics import via_current
from haslam.route.critical_recheck import RoutedBoard
from .compound import normalize


def contacts(pads, injection, port):
    """Pad plan entries are per pad number. Never duplicate current on stacked pad primitives."""
    keys = [f"{f.ref}.{p.number}" for f, p, _ in pads]
    counts = Counter(keys)
    flow, sites = {}, []
    for index, (k, (_, p, shape)) in enumerate(zip(keys, pads)):
        token = f"pad{index}"
        if injection.get(k):
            if counts[k] != 1:
                raise copper_sheet.Unsupported("unspecified current split over duplicate pad numbers")
            flow[token] = float(injection[k])
        sites.append((token, shape, p.layers))
    balance = -math.fsum(flow.values())
    if port is not None:
        if port.get("current_A") is None:
            raise copper_sheet.Unsupported("no boundary current")
        if not math.isclose(abs(balance), port["current_A"], abs_tol=1e-6):
            raise copper_sheet.Unsupported("boundary current differs from full-board plan")
        flow["exit"] = balance
        sites.append(("exit", Point(port["x"], port["y"]).buffer(port["w_mm"]/2), (port["layer"],)))
    elif abs(balance) > 1e-8:
        raise copper_sheet.Unsupported("unbalanced internal injections")
    return sites, flow


def screen(board, fills, ports, injection, *, rise=DT_MAX_K, pitch=.25, heat_grid=None, heat_out=None, sections=False, detail_barrels=False, exact_pitch=False):
    routed = RoutedBoard(board, fills, brief={})
    st = board.stackup
    thickness = dict(zip(st.copper, st.cu_thickness))
    films = {l: width.film_g(width.W_SHEET, thickness[l], rise, l in (st.copper[0], st.copper[-1]),
                             "ipc2221") * 1e-3 / width.W_SHEET for l in st.copper}
    exits = {r["net"]: r["port"] for r in ports}
    nets = sorted(set(exits) | {p.net for f in board.footprints for p in f.pads
                               if p.net and injection.get(f"{f.ref}.{p.number}")})
    rows = []
    for net in nets:
        row = dict(net=net, external=net in exits)
        rows.append(row)
        try:
            sites, vias, sheets = normalize(routed.pads(net), board.vias, fills.get(net, {}), st.copper)
            pads, flow = contacts(sites, injection, exits.get(net))
            current = sum(v for v in flow.values() if v > 0)
            if not current:
                row.update(state="no_dc_excitation")
                continue
            def solve(step, grid=None):
                return copper_sheet.evaluate(net, board.tracks, vias, pads, sheets, flow,
                                             thickness, st.thickness, films, pitch=step, z=routed.z, heat_grid=grid,
                                             exact_pitch=exact_pitch)
            coarse = solve(pitch)
            fine = solve(pitch/2, heat_grid)
            if heat_grid is not None:
                if not math.isclose(sum(a.sum() for a in fine["heat_W"].values()), fine["power"],rel_tol=1e-6):
                    raise ArithmeticError("heat map failed energy balance")
                for layer, watts in fine["heat_W"].items():
                    heat_out[layer] += watts * current**2
            row.update(state="nominal", loss_W=fine["power"]*current**2, drop_mV=fine["drop"]*current*1000,
                       rise_K=fine["rise"]*current**2, peak_A_mm2=fine["j"]*current,
                       nodes=fine["nodes"], coarse_nodes=coarse["nodes"],
                       loss_delta_W=abs(fine["power"]-coarse["power"])*current**2,
                       rise_delta_K=abs(fine["rise"]-coarse["rise"])*current**2)
            drills = {(v.x, v.y): v.drill for v in vias if v.net == net}
            if sections:
                if len(drills) != sum(v.net == net for v in vias):
                    raise ValueError("ambiguous stacked via coordinates")
                row["sections"] = [
                    (x, y, top, bottom, drills[x, y], current*amp)
                    for x, y, top, bottom, amp in fine["dc_sections"]
                ]
                row["unrepresented"] = sorted(drills.keys() - {(s[0], s[1]) for s in row["sections"]})
            amps = fine["barrel_currents"]
            if detail_barrels:
                row["barrels"] = [
                    dict(x_mm=float(x), y_mm=float(y), layer=layer, drill_mm=drills[x, y],
                         current_A=a * current,
                         utilization=a * current / via_current(drills[x, y], dT=rise))
                    for x, y, layer, a in amps
                ]
            if amps:
                row["max_via_util"] = max(a*current / via_current(drills[x, y], dT=rise) for x, y, _, a in amps)
            row["over_limit"] = row["rise_K"] > rise or row.get("max_via_util", 0.) > 1
        except (copper_sheet.Unsupported, copper_sheet.OpenCircuit, ArithmeticError, ValueError) as exc:
            row.update(state="unresolved", reason=str(exc))
    return rows


def qualify(rows):
    """Triage only. Missing loads, AC and package temperatures still need board-level checks."""
    unresolved, excessive = [], []
    for r in rows:
        if r["state"] != "nominal":
            unresolved.append(r["net"])
        elif r["over_limit"]:
            excessive.append(r["net"])
    return dict(model="isolated_dc_sheet", capacity_verified=False, unresolved=unresolved,
                over_limit=excessive, results=rows)


def width_feedback(rows, tracks, *, limit=DT_MAX_K):
    """For a long strip with constant film conductance, rise scales as width^-2.
    Use the prediction only to propose new geometry. Require a new sheet solve.
    """
    widths = {}
    for r in rows:
        if r["state"] != "nominal" or r["rise_K"] <= limit:
            continue
        candidates = [t.width for t in tracks if t.net == r["net"]]
        if candidates:
            scale = math.sqrt((r["rise_K"] + r["rise_delta_K"]) / limit)
            widths[r["net"]] = math.ceil(max(candidates)*scale*1000)/1000
    return widths
