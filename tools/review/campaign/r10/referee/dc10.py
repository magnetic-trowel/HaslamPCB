# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Cut-face finite volumes on native polygons, with independently varied contacts."""
from __future__ import annotations

from dataclasses import replace
import math
from time import perf_counter

import shapely as sh

import fv8
from native10 import fv_input


def wall(sheets, vias):
    """Move the equipotential via electrode to the finished drill wall."""
    result = []
    for sheet in sheets:
        metal, contacts = [sheet.metal], []
        for c in sheet.contacts:
            if c.name.startswith("via:"):
                v = vias[int(c.name.split(":")[1])]
                electrode = sh.Point(v.x, v.y).buffer(v.drill/2, quad_segs=24)
                if not c.shape.covers(electrode):
                    raise ValueError("drill outside annulus")
                metal.append(c.shape)
                c = replace(c, shape=electrode)
            contacts.append(c)
        result.append(replace(sheet, metal=sh.union_all(metal), contacts=tuple(contacts)))
    return result


def mesh_sizes(board, requested):
    """Shared R9 envelope rule depends only on the immutable board outline."""
    x, y, u, v = sh.union_all(board.outline).bounds
    layer_count = len(board.stackup.copper)
    if not (x < u and y < v and 0 < layer_count * 36 <= fv8.MAX_CELLS):
        raise ValueError("invalid outline or FV cell budget")
    unit = min(requested)
    if not unit > 0:
        raise ValueError("invalid FV pitch")
    index = math.floor(unit*1000)
    while ((math.ceil((u-x)/unit)+5)*(math.ceil((v-y)/unit)+5)*layer_count
           > fv8.MAX_CELLS):
        index += 1
        unit = index/1000
    return [round(p * unit / min(requested), 6) for p in requested]


def quantization(fills):
    """Same-net sensitivity to a one-nanometre overlay, KiCad's coordinate unit."""
    changed, details = {}, {}
    for net, layers in fills.items():
        for layer, parts in layers.items():
            if len(parts) < 2:
                continue
            original = sh.union_all(parts)
            rounded = sh.union_all(parts, grid_size=1e-6)
            if original.equals(rounded):
                continue
            changed.setdefault(net, dict(layers))[layer] = list(sh.get_parts(rounded))
            def info(g):
                pieces = list(sh.get_parts(g))
                return dict(components=len(pieces), holes=sum(len(q.interiors) for q in pieces),
                            perimeter_mm=g.length, area_mm2=g.area)
            details.setdefault(net, {})[layer] = dict(native=info(original), overlay=info(rounded),
                changed_mm2=original.symmetric_difference(rounded).area,
                edge_distance_mm=original.boundary.hausdorff_distance(rounded.boundary))
    return changed, details


def dc_study(board, fills, cfg, pitches=(.10, .065)):
    t = perf_counter()
    out = _sweep(board, fills, cfg, pitches)
    changed, details = quantization(fills)
    varied = {k:v for k,v in cfg["loads"].items() if k in changed}
    if varied:
        test = _sweep(board, changed, dict(cfg, loads=varied), pitches)
        out["overlay_rails"] = test["rails"]
        out["complete"] &= test["complete"]
    out.update(overlay=details, seconds=perf_counter()-t)
    return out


def _sweep(board, fills, cfg, pitches):
    start = perf_counter()
    pitches = mesh_sizes(board, pitches)
    saved = fv_input(fills)
    rails = {}
    for n, a in cfg["loads"].items():
        senses = {k: [s["positive"], s["negative"]] for k, s in cfg["sense"].items()
                  if s["net"] == n}
        probes = {k: 0. for pair in senses.values() for k in pair}
        samples = []
        rail = rails[n] = dict(injection_A=a, samples=samples)
        try:
            sheets, links = fv8.net_model(saved, board, n, {**probes, **a})
            models = {"land": sheets}
            if links:
                models["wall"] = wall(sheets, board.vias)
        except (ValueError, ArithmeticError, KeyError) as exc:
            rail["error"] = str(exc)
            continue
        for tag, geometry in models.items():
            for p in pitches:
                for phase in fv8.PHASES:
                    row = dict(contact=tag, pitch_mm=p, phase=phase)
                    samples.append(row)
                    try:
                        row.update(fv8.solve(geometry, {**probes, **a}, p, phase=phase, links=links))
                        row["sense"] = {}
                        for key, (pos, neg) in senses.items():
                            reply = fv8.solve(geometry, {**dict.fromkeys(a, 0.), pos: 1., neg: -1.},
                                              p, phase=phase, links=links)
                            x = row["port_V"][pos] - row["port_V"][neg]
                            y = math.fsum(i * reply["port_V"][k] for k, i in a.items())
                            bound = math.sqrt(row["loss_W"] * reply["loss_W"])
                            residual = abs(x-y)/bound
                            row["sense"][key] = dict(V=x, reverse_V=y, reciprocity=residual,
                                                    reverse_kcl=reply["kcl_relative"],
                                                    reverse_energy=reply["energy_relative"])
                            # Same passivity and numerical precision as fv8.transfer.
                            if residual > 1e-7 or abs(x) > bound*(1+1e-7):
                                raise ArithmeticError("reciprocity or passivity failed")
                    except (ValueError, ArithmeticError, KeyError, RuntimeError) as exc:
                        row["error"] = str(exc)
        rail["complete"] = all("error" not in row for row in samples)
    return dict(rails=rails, seconds=perf_counter()-start, rho_ohm_mm=fv8.RHO,
                barrel_wall_mm=fv8.PLATING, pitches_mm=list(pitches),
                thickness_mm=board.stackup.cu_thickness,
                complete=all(r.get("complete") for r in rails.values()))
