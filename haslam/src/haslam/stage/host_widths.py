# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Keep stated stage output scenarios available after a host releases a module."""
from collections import Counter
from dataclasses import replace
import math


def size(nets, targets, notes, target_width):
    """Raise routing targets only. Independent cases never become simultaneous DC."""
    counts = Counter(row["net"] for row in targets)
    for row in targets:
        net = row["net"]
        if not net or net not in nets:
            continue
        if row["state"] != "ready" or counts[net] != 1:
            notes.append(f"stage width unresolved on {net}")
            continue
        ns = nets[net]
        amps = row["load_A"]
        width = row["full_output_width_mm"]
        if not all(math.isfinite(x) and x > 0 for x in (amps, width)):
            raise ValueError("invalid output sizing scenario")
        need = max(width, target_width(replace(ns, current=max(ns.current, amps))))
        limit = (ns.power_limits or {}).get("max_width_mm", math.inf)
        if need > limit:
            notes.append(f"stage width exceeds configured maximum on {net}")
        ns.width = max(ns.width, min(need, limit))
        if row.get("drill_mm"):
            # Preserve the existing annulus. A sizing scenario grants no
            # permission to drill a pad or change a fixed module.
            delta = max(0., row["drill_mm"] - ns.via_drill)
            ns.via_drill += delta
            ns.via_size += delta
            notes.append(f"stage feed via {net} {ns.via_size:g}/{ns.via_drill:g} mm")
        notes.append(f"stage routing target {net} {amps:g} A, {ns.width:g} mm")


def apply(board, brief, facts, nets, notes, target_width):
    from .output_capacity import output_targets
    from .phase_capacity import phase_targets

    cells = [s for s in (brief or {}).get("structures", ()) if s["kind"] == "commutation_cell"]
    if not cells or not facts:
        notes.append("no stage output declarations available for host routing")
        return
    # Hypothetical external section on the thinner outer layer. This sizes a
    # trunk only. The emitted endpoint and complete path still require checks.
    stack = board.stackup
    layer = stack.copper[0 if stack.cu_thickness[0] <= stack.cu_thickness[-1] else -1]
    sections = [dict(net=n, port=dict(layer=layer, w_mm=ns.width, current_A=ns.current))
                for n, ns in nets.items()]
    targets = output_targets(board, cells, facts, sections) + phase_targets(board, cells, facts, sections)
    import json
    import os
    if scenario := os.environ.get("HASLAM_STAGE_FEEDS"):
        targets.extend(feed_targets(board, cells, json.loads(scenario), layer))
    size(nets, targets, notes, target_width)


def feed_targets(board, cells, loads, layer):
    """Caller-supplied feed scenarios in amperes. No inference of efficiency."""
    from .escape import _current_width
    if not isinstance(loads, dict) or loads.keys() - {c["id"] for c in cells}:
        raise ValueError("unknown feed scenario")
    counts = Counter(c.get("vin") for c in cells)
    for cell in cells:
        if cell["id"] not in loads:
            continue
        net = cell.get("vin")
        amps = loads[cell["id"]]
        minimum = 0.0
        drill = None
        if isinstance(amps, dict):
            drill = amps.get("drill_mm")
            if drill is not None and (isinstance(drill, bool) or not isinstance(drill, (int, float))
                                      or not math.isfinite(drill) or drill <= 0):
                raise ValueError("invalid feed drill")
            minimum = amps.get("min_width_mm", 0.0)
            amps = amps["current_A"]
            if (isinstance(minimum, bool) or not isinstance(minimum, (int, float))
                    or not math.isfinite(minimum) or minimum < 0):
                raise ValueError("invalid feed width")
        if (not net or counts[net] != 1 or net in (cell.get("gnd"), cell.get("sw"), cell.get("vout"))
                or cell.get("class") not in ("buck", "boost") or isinstance(amps, bool)
                or not isinstance(amps, (int, float)) or not math.isfinite(amps) or amps <= 0):
            raise ValueError("ambiguous source or invalid input current")
        yield dict(net=net, state="ready", load_A=amps, drill_mm=drill,
                   full_output_width_mm=max(minimum, _current_width(board, amps, layer)))
