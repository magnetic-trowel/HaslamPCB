# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.excite.receivers: each victim pin judged by what it responds to (docs/topics/physics/victim-pickup.md)."""
import math
from types import SimpleNamespace

import numpy as np
import pytest

from haslam.em.cprice import rx_gain
from haslam.excite import harm as HA
from haslam.excite import receivers as RX
from haslam.excite.beliefs import Ledger
from haslam.excite.observe import Observer


def test_single_pole_gains_closed_form():
    # a sinusoid at the pole's own frequency passes 1/sqrt(2); a pulse of t ends at 1 - exp(-2 pi f t)
    gf, ge = RX.gains(1e5, 1e5, 5e-9)
    assert gf == pytest.approx(1 / math.sqrt(2))
    assert ge == pytest.approx(1 - math.exp(-2 * math.pi * 1e5 * 5e-9))
    assert RX.gains(None, 1e6, 5e-9) == (1.0, 1.0)


def test_feedback_spike_through_the_loop_against_one_percent_of_vref():
    """A 5 ns spike of 0.2 V at a 0.6 V feedback pin, loop crossover 100 kHz, converter at 1 MHz.
    Old: 0.2 V against 6 mV, u = 33. Through the closed loop's pole the edge leaves 0.2 (1 - e^(-2 pi 1e5 5e-9))
    = 0.63 mV, the fundamental (1 mV at f_sw) 1 mV / sqrt(1 + 100) = 0.0995 mV: u = 0.121."""
    I, ti, f = 1.0, 5e-9, 1e6
    Le = 0.2 * ti / I                       # v_e = Le I / t_i = 0.2 V
    c1 = 2 / math.pi
    Zf = 1e-3 / (c1 * I)                    # v_f = |Z_f| c1 I = 1 mV (D = 0.5)
    val = dict(I_A=I, t_i_s=ti, f_sw_Hz=f, D=0.5)
    u_old, d_old = HA.pair_u("victim", 0.006, Zf, Le, val)
    assert u_old == pytest.approx(0.201 / 0.006)
    u, d = HA.pair_u("victim", 0.006, Zf, Le, val, rx=(0.006, 1e5))
    eff = 0.2 * (1 - math.exp(-2 * math.pi * 1e5 * ti)) + 1e-3 / math.sqrt(1 + 100)
    assert d["effect"] == pytest.approx(eff)
    assert u == pytest.approx(eff / 0.006)
    assert d["volts"] == pytest.approx(0.201)            # the pin's peak is unchanged
    assert d["bound"] == pytest.approx(0.201 / u)        # the pin peak this receiver tolerates
    # a logic pin (no pole) with a 1 V margin: the spike as it is
    u2, _ = HA.pair_u("victim", 1.0, Zf, Le, val, rx=(1.0, None))
    assert u2 == pytest.approx(0.201)


@pytest.mark.parametrize("fn, sub, cls, kind", [
    ("EN", "regulator_switching", "analog", "enable"),
    ("~{SHDN}", "regulator_switching", "sense", "enable"),
    ("EN", "mcu", "analog", "logic"),
    ("MODE", "regulator_switching", "analog", "logic"),
    ("GND", "interface", "sense", None),
    ("VSSA", "mcu", "sense", None),
    ("COM", "gate_driver", "sense", None),
    ("PGOOD", "regulator_switching", "analog", None),
    ("IMON", "charger", "analog", None),
    ("FB", "regulator_switching", "feedback", "loop"),
    ("COMP", "regulator_switching", "feedback", "loop"),
    ("ICHG", "charger", "analog", "loop"),
    ("PROG", "charger", "analog", "loop"),
    ("SRN", "charger", "sense", "loop"),
    ("CS", "regulator_switching", "sense", "comparator"),
    ("TS", "charger", "analog", "monitor"),
    ("+", "opamp", "analog", "amplifier"),
    ("PA3", "mcu", "analog", "amplifier"),
    ("ADC0/PA0", "mcu", "analog", "amplifier"),
    ("", "opamp", "analog", "amplifier"),
    ("", "regulator_switching", "feedback", "loop"),
    ("", "mcu", "crystal", "direct"),
])
def test_pin_kind_by_function(fn, sub, cls, kind):
    assert RX.pin_kind(RX.clean_fn(fn), sub, cls) == kind


def test_unnamed_pin_on_a_ground_net_is_no_receiver():
    assert RX.pin_kind("", "interface", "sense", on_ground=True) is None
    assert RX.pin_kind("SHDN", "regulator_switching", "sense", on_ground=True) == "enable"


def _bd(fn, sub, net, grounds=("GND",), rails=None):
    return SimpleNamespace(part_kind={"U1": ("ic", sub, "")}, pin_fn={"U1.3": fn}, grounds=set(grounds),
                           rails=dict(rails or {}), ic_nodes={"U1": {"g": "U1:g", "VIN": "U1:VIN"}})


def _obs(net, cls, bound=1e-3):
    return Observer(f"victim:{cls}:U1.3", "victim", "U1:g", net, None, "U1.3", bound, "", "prior",
                    dict(net=net, cls=cls))


def test_enable_held_by_a_divider_margin_to_its_falling_threshold():
    """EN on a divider from a 12 V input, ratio 0.15: the pin sits at 1.8 V; on, it turns off below the falling
    threshold 1.2 - 0.1 = 1.1 V: margin 0.7 V."""
    bd = _bd("EN", "regulator_switching", "EN_DIV", rails={"VIN": 12.0})
    st = {"class": "analog", "divider": {"sense_net": "VIN", "ratio": 0.15}}
    L = Ledger()
    rx = RX.build(L, _obs("EN_DIV", "analog"), bd, {"nets": {}}, st, None, lambda r: None, lambda r: None)
    assert rx.kind == "enable"
    B, f = rx.at()
    assert B == pytest.approx(1.8 - 1.1)
    assert f is None
    assert L.get("victim:analog:U1.3", "rx_budget_V").source == "physics"


def test_enable_thresholds_from_the_facts():
    bd = _bd("EN", "regulator_switching", "GND")
    intent = {"parts": {"U1": {"pins": {"EN": {"V_th_rise_V": 1.23, "V_hys_V": 0.1}}}}}
    rx = RX.build(Ledger(), _obs("GND", "sense"), bd, {"nets": {}}, {"class": "sense"}, intent,
                  lambda r: None, lambda r: None)
    assert rx.at()[0] == pytest.approx(1.23)         # held low: the rising threshold


def test_loop_pin_crossover_from_its_converters_switching_frequency():
    from haslam.excite.beliefs import Param
    bd = _bd("FB", "regulator_switching", "FB")
    fs = Param("cell:buck:U1", "f_sw_Hz", 600e3, 500e3, 700e3, "Hz", "part_table", "")
    st = {"class": "feedback", "divider": {"vref_V": 0.6, "vref_source": "table"}}
    rx = RX.build(Ledger(), _obs("FB", "feedback", 0.006), bd, {"nets": {}}, st, None, lambda r: fs,
                  lambda r: "cell:cell:buck:U1")
    B, f = rx.at()
    assert B == pytest.approx(0.006)
    assert f == pytest.approx(0.1 * 600e3)
    assert rx.f_rx.lo == pytest.approx(RX.LOOP_R[1] * 500e3) and rx.f_rx.hi == pytest.approx(RX.LOOP_R[2] * 700e3)
    # a corner point reads the receiver's own sampled values
    pt = {("victim:feedback:U1.3", "rx_f_Hz"): 2e5}
    assert rx.at(None, pt)[1] == 2e5


def test_ldo_adj_budget_from_its_dividers_reference():
    """An LDO's ADJ pin is its divider's tap: 1 % of the divider's V_ref (1.25 V), as main's feedback budget, not
    the 1 V converter prior; a linear loop gets no pole."""
    bd = _bd("ADJ", "regulator_linear", "ADJ")
    st = {"class": "feedback", "divider": {"vref_V": 1.25, "vref_source": "table"}}
    rx = RX.build(Ledger(), _obs("ADJ", "feedback", 0.0125), bd, {"nets": {}}, st, None, lambda r: None,
                  lambda r: None)
    B, f = rx.at()
    assert B == pytest.approx(0.0125)
    assert rx.budget.lo == pytest.approx(0.0125) and rx.budget.hi == pytest.approx(0.0125)
    assert f is None


def test_comparator_blanks_only_its_own_converters_edges():
    bd = _bd("CS", "regulator_switching", "CSNODE")
    rx = RX.build(Ledger(), _obs("CSNODE", "sense"), bd, {"nets": {}}, {"class": "sense"}, None,
                  lambda r: None, lambda r: "cell:cell:boost:U1")
    _, f_own = rx.at("cell:cell:boost:U1")
    _, f_other = rx.at("clock:X1")
    assert f_own == pytest.approx(1 / (2 * math.pi * RX.T_BLANK[0]))
    assert f_other == pytest.approx(1 / (2 * math.pi * RX.T_PD[0]))


def test_filtered_peak_of_one_harmonic():
    """One harmonic of 1 V at f: the pole at f leaves 1/sqrt(2) of it."""
    V, f = np.array([1.0 + 0j, 0j, 0j]), np.array([1e6, 2e6, 3e6])
    assert RX.filtered_peak(V, f, None, 64) == pytest.approx(1.0, rel=1e-3)
    assert RX.filtered_peak(V, f, 1e6, 64) == pytest.approx(1 / math.sqrt(2), rel=1e-2)


def test_capacitive_spike_lasts_the_edge_and_the_node_decay():
    assert rx_gain(None, 1e-9, 1e-7) == 1.0
    assert rx_gain(1e5, 1e-9, 1e-7) == pytest.approx(1 - math.exp(-2 * math.pi * 1e5 * 1.01e-7))


def _amp(value, sub, fn="IN+", cls="sense", facts=None):
    brief = {"parts": {"u": {"ref": "U1", "value": value, "lib_id": ""}}}
    intent = {"parts": {"U1": {"pins": {fn: facts}}}} if facts else {}
    return RX.build(Ledger(), _obs("SIG", cls), _bd(fn, sub, "SIG"), brief, {}, intent, lambda r: None, lambda r: None)


@pytest.mark.parametrize("value, sub, f, source", [
    ("INA282AIDR", "current_sense", (10e3, 10e3, 10e3), "part_table"),
    ("INA240A2PWR", "current_sense", (400e3, 400e3, 400e3), "part_table"),
    ("INA219AIDCNR", "current_sense", (0.442946 / 532e-6, 0.442946 / 532e-6, 0.442946 / 84e-6), "part_table"),   # one conversion's average
    ("LMV358IDR", "opamp", (1e6, 1e6, 1e6), "part_table"),              # its gain-bandwidth product
])
def test_an_amplifiers_recorded_bandwidth_is_its_inputs_pole(value, sub, f, source):
    r = _amp(value, sub)
    assert r.kind == "amplifier" and (r.f_rx.typ, r.f_rx.lo, r.f_rx.hi) == pytest.approx(f) and r.f_rx.source == source


def test_a_current_sense_amplifier_without_a_record_gets_the_recorded_range_assumed():
    r = _amp("LMP8640", "current_sense")
    assert r.f_rx.source == "prior" and r.f_rx.lo < 1e3 < r.f_rx.typ < 1e6 < r.f_rx.hi and "f_bw_Hz" in r.f_rx.basis
    assert _amp("LMP8640", "current_sense", facts={"f_bw_Hz": 5e4}).f_rx.source == "intent"
    assert _amp("LMP8640", "current_sense", fn="").f_rx is not None            # an unnamed pin on the shunt
    assert _amp("LMP8640", "current_sense", fn="", cls="analog").f_rx is None  # an unnamed pin elsewhere may be anything


@pytest.mark.parametrize("value, sub", [("LM393", "opamp"), ("ADS1115", "adc_dac")])
def test_a_comparator_and_an_adc_still_see_the_spike(value, sub):
    assert _amp(value, sub).f_rx is None


def test_far_above_the_pole_the_spikes_area_counts_not_its_peak():
    """The same L I at a 2 ns and a 12 ns edge: six times the peak, the same output of a 10 kHz amplifier."""
    r = _amp("INA282AIDR", "current_sense")
    u = {t: HA.pair_u("victim", 1e-3, 0.0, 1e-9, dict(I_A=5.0, t_i_s=t, f_sw_Hz=3e5, D=0.5), rx=r.at())[1] for t in (2e-9, 12e-9)}
    assert u[2e-9]["volts"] == pytest.approx(6 * u[12e-9]["volts"])
    assert u[2e-9]["effect"] == pytest.approx(5e-9 * 2 * math.pi * 1e4, rel=1e-3) == pytest.approx(u[12e-9]["effect"], rel=1e-3)
