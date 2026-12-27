# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Which way current runs through a diode or a linear regulator whose pins may carry no names.

About half the corpus has pads without a name or a type (KiCad 5 boards, Eagle, Altium and code-generated ones). A diode's
direction then came from "pad 1 is the cathode", KiCad's own library convention, which other libraries reverse; and an
unnamed regulator had no output, so it became a load of the rail it makes. Here the direction comes from what the board
states, and where it states nothing the answer is None: the caller says so and plans no current on it.

diode_ends(nl, part) -> (anode net, cathode net, basis):
1. the pads' functions (A, K, ANODE, ...), or pads numbered by them ('A', 'K');
2. a net named after the diode's own terminal: KiCad's `Net-(D1-K)`, a code generator's `.D1 > .anode`;
3. the library's convention, where it has one: KiCad's own libraries number the cathode 1.

regulator_ends(nl, roles, ref) -> (input net, output net, basis) of a linear regulator or a module, by the first that answers:
1. its pins' names, or a net named after one of them;
2. the voltages its nets' names state against the output its part number states;
3. the lower of two stated voltages is the output (a linear regulator only steps down)."""
from __future__ import annotations

import re

from . import values as V

ANODE = ('A', 'ANODE', 'A1', 'A2', '+')
CATHODE = ('K', 'C', 'KA', 'CATHODE', 'KATHODE', 'K1', 'K2', '-')
# libraries whose footprints number a diode's cathode 1 (KiCad library convention F5.3, "pin 1 is the cathode")
CATHODE_1_LIBS = re.compile(r'^(Diode_(SMD|THT)|LED_(SMD|THT)|Diodes_(SMD|THT)|LEDs|LEDs_(SMD|THT))$')


def _named_by_net(ref: str, net: str) -> str | None:
    """The terminal of part `ref` an automatic net name states ('Net-(D1-K)', '.J1 > .pin1 to .D1 > .anode'), or None."""
    m = re.search(rf'(?:\(|\.|^){re.escape(ref)}(?:-| > \.)([\w+-]+)', net or '')
    return m.group(1).upper() if m and not re.match(r'PAD\w*$', m.group(1), re.I) else None


def _side(word: str) -> str | None:
    return 'A' if word in ANODE else 'K' if word in CATHODE else None


def diode_ends(nl, part) -> tuple[str, str, str] | None:
    """(anode net, cathode net, basis) of a two-net diode, or None where the board does not say (module docstring)."""
    t = nl.two_nets(part)
    if not t:
        return None

    def ends(side_of, basis):
        """The two ends from {net: 'A' | 'K'}: one side known gives the other; a contradiction gives none."""
        got = {n: {s for p in part.pins_on(n) if (s := side_of(p, n))} for n in t}
        for x, y in (t, t[::-1]):
            if got[x] | got[y] and got[x] <= {'A'} and got[y] <= {'K'}:
                return x, y, basis
        return None
    return (ends(lambda p, n: _side(p.fn), 'its pin names')
            or ends(lambda p, n: _side((p.number or '').upper()), 'its pads are numbered by terminal')
            or ends(lambda p, n: _side(_named_by_net(part.refdes, n) or ''), 'its net is named after its terminal')
            or (ends(lambda p, n: {'1': 'K', '2': 'A'}.get(p.number), f"library {part.lib} numbers the cathode 1")
                if CATHODE_1_LIBS.match(part.lib) else None))


def regulator_ends(nl, roles, ref) -> tuple[str | None, str, str] | None:
    """(input net or None, output net, basis) of a linear regulator or regulator module `ref`, or None where the board does
    not say (a module may step up: only its part number's voltage tells its output)."""
    from .roles import IN_PIN, OUT_PIN, part_number_text, regulator_vout
    part = nl.parts[ref]
    nets = sorted(n for n in part.nets if n not in roles.grounds and not nl.nets[n].nn.unconnected)
    word = {n: {p.fn for p in part.pins_on(n) if p.fn and not p.fn.isdigit()} | {w for w in [_named_by_net(part.refdes, n)] if w} for n in nets}
    outs = [n for n in nets if any(OUT_PIN.match(w) for w in word[n])]
    ins = [n for n in nets if any(IN_PIN.match(w) for w in word[n]) and n not in outs]
    if len(outs) == 1:
        rest = ins or [n for n in nets if n != outs[0]]
        return (rest[0] if len(rest) == 1 else None), outs[0], f"{part.refdes}'s output by name"
    if any(p.fn and not p.fn.isdigit() for p in part.active_pins()):
        return None                                  # named pins that name no output: not for this rule to guess
    vout = (regulator_vout(part_number_text(part)) or (None,))[0]
    volts = {n: v[0] for n in nets if (v := V.net_voltage(n))}
    if vout:
        hit = [n for n, v in volts.items() if abs(v - vout) <= 0.05 * abs(vout)]
        rest = [n for n in nets if n not in hit]
        if len(hit) == 1 and rest and all(abs(volts.get(n, 1e9)) > abs(vout) for n in rest):
            # its input: the net that states a higher voltage, else the one rail, else the one net left (the others are its
            # enable, bypass or adjust pin)
            ups = next((x for x in ([n for n in rest if n in volts], [n for n in rest if n in roles.rails], rest) if x), [])
            return (ups[0] if len(ups) == 1 else None), hit[0], f"{part.refdes} makes {vout:g} V, which '{nl.nets[hit[0]].short}' states"
    if roles.parts[ref].subtype == 'regulator_linear' and len(nets) == 2 and len(volts) == 2 and abs(volts[nets[0]]) != abs(volts[nets[1]]):
        lo, hi = sorted(nets, key=lambda n: abs(volts[n]))
        return hi, lo, f"{part.refdes} steps down from {volts[hi]:g} to {volts[lo]:g} V"
    return None
