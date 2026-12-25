# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Spacing of widened power copper from what it couples (haslam.route.power_gap)."""
import math
from types import SimpleNamespace as NS

import pytest

from haslam.em.pnr import strip_L_per_mm
from haslam.route import power_copper as PC, power_gap as PG

ER = 4.5


def soft(**kw):
    a = dict(volts={"+5V": 5.0, "+3V3": 3.3}, ground={"GND"}, switch={"SW"}, victims={"CLK", "FB"},
             roles={"CLK": "clock", "FB": "analog", "SIG": "signal"}, keep=set(), swings={"SW": (12.0, 5e-9)},
             rail_mm={"+5V": 40.0, "+3V3": 40.0}, switch_mm={"SW": 10.0}, width=1.0, er=ER)
    a.update(kw)
    return PG.SoftGaps(**a)


@pytest.mark.parametrize("w,h", [(0.2, 0.2), (1.0, 0.2), (1.0, 1.5)])
def test_far_strips_uncouple_and_the_strip_alone_is_the_microstrip(w, h):
    near, far = PG.pair(w, w, h, ER, 0.1), PG.pair(w, w, h, ER, 24.0)
    assert 0 < far[0] < near[0] / 20 and 0 < far[2] < near[2] / 20
    # the capacitance of a strip alone: the microstrip formula the evaluator uses, both within the formula's accuracy
    from haslam.em.cprice import strip_C_per_mm
    assert far[1] == pytest.approx(strip_C_per_mm(w, h, ER, True), rel=0.05)


def test_pickup_falls_with_the_gap():
    v = [PG.pair(1.0, 0.3, 0.2, ER, g) for g in PG.GRID]
    assert all(a[0] > b[0] and a[2] > b[2] for a, b in zip(v, v[1:]))


def test_a_steady_rail_beside_a_logic_signal_needs_no_gap_of_its_own():
    """A 5 V rail inside its 5 % tolerance moves 0.25 V; no share of that reaches a 3.3 V input's 0.99 V margin."""
    assert soft().gap("+5V", "SIG", 0.2, 0.2) == 0.0


def test_a_signal_beside_a_high_voltage_rail_keeps_the_gap_its_margin_needs():
    s = soft(volts={"HV": 60.0, "+3V3": 3.3}, rail_mm={"HV": 40.0, "+3V3": 40.0})
    g = s.gap("HV", "SIG", 0.2, 1.5)
    assert g > 0
    i = PG.GRID.index(g)

    def pickup(x):
        cm, cg, kl = PG.pair(1.0, 0.2, 1.5, ER, x)
        return 0.05 * 60 * (cm / (cm + cg) + kl)
    assert pickup(g) <= 0.3 * 3.3 < pickup(PG.GRID[i - 1])


def test_a_switch_node_keeps_the_gap_the_rail_tolerance_needs():
    assert soft().gap("+5V", "SW", 0.5, 0.2) == 0.0
    s = soft(swings={"SW": (400.0, 2e-9)}, switch_mm={"SW": 40.0}, rail_mm={"+3V3": 200.0})
    g = s.gap("+3V3", "SW", 0.5, 1.5)
    assert g > 0.1
    L = strip_L_per_mm(1.0, 1.5, t=1e-6) * 200.0
    u = L * PG.pair(1.0, 0.5, 1.5, ER, g)[0] * 40.0 * 400.0 / 2e-9 ** 2 / (0.05 * 3.3)
    assert u <= 1 or g == PG.GRID[-1]


def test_missing_facts_keep_the_set_gap():
    assert soft(swings={}).gap("+5V", "SW", 0.5, 0.2) is None          # no edge known
    assert soft(volts={}).gap("+5V", "SIG", 0.2, 0.2) is None          # no rail voltage known
    assert soft(volts={}).gap("+5V", "SW", 0.5, 0.2) is None
    assert soft().gap("+5V", "NEW", 0.5, 0.2) == soft().gap("+5V", "SIG", 0.5, 0.2)


def test_what_is_not_modelled_keeps_the_set_gap():
    """Copper beside a clock changes its impedance, beside a crystal or RF node its tuning; a sensitive node's pickup
    from a rail rests on an unstated ripple."""
    s = soft(keep={"XTAL"})
    assert s.gap("+5V", "CLK", 0.2, 0.2) is None and s.gap("GND", "CLK", 0.2, 0.2) is None
    assert s.gap("+5V", "FB", 0.2, 0.2) is None
    assert s.gap("GND", "XTAL", 0.2, 0.2) is None


def test_ground_copper_has_no_swing():
    s = soft()
    assert s.gap("GND", "SIG", 0.2, 0.2) == 0.0 and s.gap("GND", "FB", 0.2, 0.2) == 0.0
    assert s.gap("GND", "SW", 0.5, 0.2) == 0.0


def test_the_pass_uses_the_derived_gap_and_never_goes_below_the_board_rule():
    pc = PC.PowerCopper.__new__(PC.PowerCopper)
    pc.o = dict(PC.DEFAULTS)
    pc.antenna_fps, pc.power, pc.ground, pc.switch, pc.victims = {"ANT"}, {"+5V"}, {"GND"}, {"SW"}, {"CLK"}
    pc.h = {"F.Cu": 0.2}
    pc.sp = NS(need=lambda it, net, kind, layer: 0.15)
    pc.soft = soft()
    sw = NS(net="SW", kind="track", width=0.5, fp=None)
    assert pc._extra(sw, "F.Cu", "F.Cu") == PC.DEFAULTS["victim_gap_max"]       # no net given: the set gap
    assert pc._extra(sw, "F.Cu", "F.Cu", "+5V") is None                         # the board's clearance is all
    sig = NS(net="SIG", kind="track", width=0.5, fp=None)
    assert pc._extra(sig, "F.Cu", "F.Cu", "+5V") is None
    clk = NS(net="CLK", kind="track", width=0.2, fp=None)
    assert pc._extra(clk, "F.Cu", "F.Cu", "+5V") == PC.victim_gap(0.2)
    assert pc._extra(NS(net="SW", kind="pad", width=0, fp="ANT"), "F.Cu", "F.Cu", "+5V") == PC.DEFAULTS["antenna_gap"]


def test_facts_come_from_the_board_and_every_leg_of_a_bridge_switches():
    from shapely.geometry import box

    def trk(net, x):
        return NS(net=net, start=(0.0, 0.0), end=(x, 0.0))
    pad = NS(kind="pad", net="OUT2", geom=box(0, 0, 2.0, 0.5))
    pc = NS(brief=dict(nets={"+5V": {"role": "rail"}, "CLK": {"role": "clock"}},
                       structures=[dict(kind="commutation_cell", sw="OUT1", sw_nets=["OUT1", "OUT2"]),
                                   dict(kind="crystal", nets=["X1"])]),
            swings={"OUT1": (5.0, 1e-9)}, power={"+5V"}, ground={"GND"}, switch={"OUT1", "OUT2"}, victims={"CLK", "X1"},
            board=NS(tracks=[trk("+5V", 30.0), trk("OUT1", 4.0), trk("OUT2", 3.0)], stackup=NS(er=[4.2, 4.4])),
            sp=NS(cu=["F.Cu"], items={"F.Cu": [pad]}), fills={"OUT1": {"F.Cu": [box(0, 0, 6.0, 1.0)]}}, path=None,
            o=dict(PC.DEFAULTS))
    s = PG.of(pc)
    assert s.swings == {"OUT1": (5.0, 1e-9), "OUT2": (5.0, 1e-9)}
    assert s.volts == {"+5V": 5.0} and s.er == 4.4
    assert s.rail_mm == {"+5V": 30.0} and s.switch_mm == {"OUT1": 10.0, "OUT2": 5.0}
    assert s.gap("GND", "X1", 0.2, 0.2) is None and s.gap("+5V", "OUT2", 0.5, 0.2) is not None
