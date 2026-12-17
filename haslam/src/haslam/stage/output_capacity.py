# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent load test at a converter's declared output, before downstream placement."""

from collections import Counter
import math
import re
from haslam.intent.facts import typical
from .escape import _current_width
from .phase_capacity import screen_targets


def output_targets(board, cells, facts, exits):
    """Follow the actual output element to the boundary. Never treat a sense pin as a power source."""
    facts = facts or {}
    specs = facts.get("facts", facts).get("cells", {})
    ports = {e["net"]: e["port"] for e in exits}
    counts = Counter(e["net"] for e in exits)
    rows = []
    for c in cells:
        if c.get("class") not in ("boost", "buck"):
            continue
        amps = typical(specs.get(c["id"], {}).get("I_out_A"))
        net = c.get("vout")
        module = c.get("integrated_inductor")
        outputs = []
        if c.get("topology") == "buck_boost_4switch":
            # Two commutation loops share one converter output. The buck
            # leg switches the input, never the far end of the inductor.
            if c["class"] == "buck":
                rows.append(
                    dict(
                        net=None,
                        cell=c["id"],
                        declared_A=amps,
                        state="input_leg",
                        reason="output belongs to the boost leg",
                    )
                )
                continue
            net = net or c.get("rail")
        elif module:
            outputs = [
                p
                for f in board.footprints
                if f.uuid == c.get("controller")
                for p in f.pads
                if re.fullmatch(r"[+]?VOUT(?:_?\d+)?", p.pinfunction or "", re.I)
            ]
            rails = {p.net for p in outputs}
            # An inverted module with +OUT at board ground needs a
            # two-terminal return test, never a generic GND excitation.
            net = (
                next(iter(rails))
                if len(rails) == 1 and not rails.intersection((c.get("rail"), c.get("gnd")))
                else None
            )
        row = dict(net=net, cell=c["id"], declared_A=amps, state="unresolved", meets_full_output=False)
        rows.append(row)
        if not net or counts[net] != 1:
            row["reason"] = "no unique direct output"
            continue
        if not amps or amps <= 0 or not math.isfinite(amps):
            row["reason"] = "no positive declared output current"
            continue
        sw = c.get("switches") or {}
        owner = c.get("inductor") if c["class"] == "buck" else sw.get("rectifier") or sw.get("high")
        # An integrated boost's power output is the rail-side loop contact.
        # Skip other contacts (especially FB tied to the output).
        integrated = c["class"] == "boost" and not owner
        if integrated:
            owner = c.get("controller")
        numbers = {
            num for ref, pp in c.get("loop", []) if ref == owner for num in ([pp] if isinstance(pp, str) else pp)
        }
        if module:
            integrated, owner, numbers = True, c.get("controller"), {p.number for p in outputs}
        pins = sorted(
            {
                f"{f.ref}.{p.number}"
                for f in board.footprints
                if f.uuid == owner
                for p in f.pads
                if p.net == net and p.number and (not integrated or p.number in numbers)
            }
        )
        if not pins:
            row["reason"] = "ambiguous output source"
            continue
        port = ports[net]
        load = max(amps, abs(port.get("current_A") or 0.0))
        width = _current_width(board, load, port["layer"])
        row.update(
            state="ready",
            load_A=load,
            terminal=[pins],
            port_width_mm=port["w_mm"],
            full_output_width_mm=width,
            meets_full_output=port["w_mm"] + 0.0001 >= width,
        )
    shared = Counter(r["net"] for r in rows)
    for r in rows:
        if r["net"] and shared[r["net"]] > 1:
            r.update(state="unresolved", reason="multiple output sources on one rail")
    return rows


def stress(board, fills, cells, facts, exits, *, corners=True):
    """A separate design scenario. Does not change DC-plan currents or assert source feasibility."""
    return screen_targets(
        board,
        fills,
        exits,
        output_targets(board, cells, facts, exits),
        corners=corners,
        model="independent_output_paths",
    )
