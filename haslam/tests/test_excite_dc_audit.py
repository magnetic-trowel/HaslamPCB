# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.excite.dc plan() inference and current scaling: the cases of the math audit's not-checked list
(docs/research/math-audit-2612.md; tools/research/math-audit-2612/nc_dc_*.py reproduce each)."""
from types import SimpleNamespace as NS

import pytest

from haslam.excite import dc as DC
from haslam.excite.beliefs import Param

GND = dict(role="ground")
CONN = [("1", "VIN", "passive", ""), ("2", "GND", "passive", "")]


def build(pads, kind, nets, structures=(), cellI=None, facts=None, eta=0.9):
    """(plan, ledger) of pads {ref: [(number, net, pintype, pinfunction)]}, kind {ref: (kind, subtype)}, the brief's
    nets and commutation cells, through the real dc.plan(); cellI {cell id: (typ, lo, hi)} is a cell's ledger I_A."""
    fps = [NS(ref=r, uuid=f"u{r}", attrs=[], value="X", lib_id="", fields={},
              pads=[NS(number=n, net=net, pintype=pt, pinfunction=fn, drill=0.0) for n, net, pt, fn in pp])
           for r, pp in pads.items()]
    parts = {f"u{r}": dict(ref=r, kind=k, subtype=s) for r, (k, s) in kind.items()}
    sts = [dict(kind="commutation_cell", switches={}, loop=[], caps=[], **s) for s in structures]
    srcs = [NS(name=f"cell:{s['id']}", kind="cell", meta={"cell": s["id"], "eta": eta}) for s in sts]
    P = {f"cell:{s['id']}": {"I": Param(f"cell:{s['id']}", "I_A", *(cellI or {}).get(s["id"], (1.0, 0.1, 2.0)), "A",
                                        "prior", "test")} for s in sts}
    bd = NS(grounds={n for n, d in nets.items() if d.get("role") == "ground"}, circuit=NS(elems=[]))
    return DC.plan(NS(footprints=fps), dict(parts=parts, nets=nets, structures=sts), bd, P, srcs, facts or {}), P


def corner(pl, P, D=None):
    cv = {(p.subject, p.name): p.typ for p in pl.params}
    for c, ps in P.items():
        cv[c] = {"I_A": ps["I"].typ, "D": (D or {}).get(c, 0.5)}
    return cv


def injections(pl, cv):
    lost = []
    inj = DC.injections(pl, cv, lost)
    assert not DC.imbalance(pl, inj, lost)
    return inj


def test_a_load_behind_a_feed_that_passes_nothing_upstream_is_not_counted_on_its_input_rail():
    """A "linear" feed between rails of opposite signs delivers at its own pads (flow_external). Its 0.2 A load
    was still summed onto +12V, whose 1 A connector then scaled both loads by 1 / 1.1."""
    pads = {"J1": [("1", "+12V", "passive", ""), ("2", "GND", "passive", "")],
            "U1": [("1", "+12V", "power_in", "VIN"), ("2", "-5V", "power_out", "VOUT"), ("3", "GND", "power_in", "GND")],
            "U2": [("1", "+12V", "power_in", "VDD"), ("2", "GND", "power_in", "GND")],
            "U3": [("1", "-5V", "power_in", "VEE"), ("2", "GND", "power_in", "GND")]}
    kind = {"J1": ("connector", "power"), "U1": ("ic", "regulator_linear"), "U2": ("ic", "mcu"), "U3": ("ic", "opamp")}
    nets = {"+12V": dict(role="rail", volts=12.0, source={"part": "uJ1"}),
            "-5V": dict(role="rail", volts=-5.0, source={"part": "uU1"}), "GND": GND}
    pl, P = build(pads, kind, nets, facts={"parts": {"U2": {"I_A": 0.9}, "U3": {"I_A": 0.2}}})
    assert pl.feeds["-5V"].get("flow_external") and pl.feeds["+12V"]["rating"] == 1.0
    cv = corner(pl, P)
    assert DC.load_currents(pl, cv) == pytest.approx([0.9, 0.2])
    assert injections(pl, cv)["J1.1"] == pytest.approx(0.9)
