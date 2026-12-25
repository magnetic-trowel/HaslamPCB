# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""A net the circuit brief calls a plain signal is judged by the pins that receive it (haslam.excite.receivers)."""
from types import SimpleNamespace as NS

import pytest

from haslam.excite import receivers as RX
from haslam.route import power_copper as PC


@pytest.mark.parametrize("fn,sub,want", [
    ("AREF", "mcu", "sensitive"), ("VREF+", "mcu", "sensitive"), ("VREF", None, "sensitive"), ("AIN0", "adc_dac", "sensitive"),
    ("ADC0", "mcu", "sensitive"), ("XOUT", "mcu", "sensitive"), ("XTAL1", "mcu", "sensitive"), ("VDDA", "mcu", "sensitive"),
    ("FB", "regulator_switching", "sensitive"), ("CS", "led_driver", "sensitive"),
    ("SDA", "sensor", "logic"), ("RXD", "mcu", "logic"), ("~{RESET}", "mcu", "logic"), ("EN", "regulator_linear", "logic"),
    ("GPIO26_ADC0", "mcu", "either"), ("GPIO26/ADC0", "mcu", "either"), ("PA0", "mcu", "either"), ("GPIO4", "mcu", "either"),
    ("TIMEPULSE", "gnss", "unknown"), ("AIN1", "motor_driver", "unknown"), ("CSN", "rf", "either"), ("RA4/AN4/C2OUT", "mcu", "either"), ("PIO0_7/ADC_0", "mcu", "either"),
    ("", "mcu", "unknown"), ("FOO", "mcu", "unknown"), ("GND", "mcu", None), ("VDD", "mcu", None), ("PG", "regulator_linear", None)])
def test_what_a_pin_receives(fn, sub, want):
    assert RX.pin_class(fn, sub) == want


def circuit(pins, subs=None, grounds=("GND",)):
    """The parts of the evaluator's Board that sensitive_nets reads: {"U1.1": (net, pin name)}."""
    pads = {}
    for tok, (net, _) in pins.items():
        pads.setdefault(net, []).append(tok)
    refs = {t.split(".")[0] for t in pins}
    kinds = {"C": "capacitor", "L": "inductor", "R": "resistor"}
    return NS(pads_of=pads, net_of={k: v[0] for k, v in pins.items()}, pin_fn={k: v[1] for k, v in pins.items()},
              rails={"+3V3": 3.3}, grounds=set(grounds),
              part_kind={r: (kinds[r[0]], None, "") if r[0] in kinds else ("ic", (subs or {}).get(r, "mcu"), "") for r in refs})


def test_nets_that_feed_a_reference_an_adc_or_an_oscillator_are_sensitive():
    bd = circuit({"U1.1": ("Net-(U1-AREF)", "AREF"), "C1.1": ("Net-(U1-AREF)", ""), "U1.2": ("/CPU/ADC0", "GPIO26_ADC0"),
                  "C2.1": ("/CPU/ADC0", ""), "U1.3": ("/LED", "GPIO26_ADC0"), "C3.1": ("/LED", ""), "U1.4": ("/SDA", "SDA"),
                  "C4.1": ("/SDA", ""), "U1.5": ("+3V3", "VREF"), "C5.1": ("+3V3", "")})
    assert set(RX.sensitive_nets(bd)) == {"Net-(U1-AREF)", "/CPU/ADC0"}


def test_an_unconnected_pin_has_nothing_to_protect():
    assert RX.sensitive_nets(circuit({"U1.1": ("unconnected-(U1-VREF)", "VREF"), "U1.2": ("GND", "GND")})) == {}


def quiet(pins, subs=None, brief=None, grounds=("GND", "PGND")):
    return RX.sensitive_nets(circuit(dict({"U1.1": ("N", "AREF"), "C1.1": ("N", "")}, **pins), subs, grounds), brief)["N"]


def test_the_pins_own_quiet_ground_is_its_reference():
    """Copper of the ground a pin is referred to brings no voltage between the pin and its return."""
    assert quiet({"U1.2": ("GND", "GND")}) == {"GND"}
    assert quiet({"U1.2": ("GND", "GND"), "U2.1": ("PGND", "GND")}) == {"GND"}                    # not another part's ground
    assert quiet({}) == set()                                                                     # no known return
    assert quiet({"U1.2": ("GND", "GND"), "U2.1": ("N", "VREF"), "U2.2": ("PGND", "GND")}) == set()   # two references


def test_a_ground_that_returns_a_switching_stage_is_not_quiet():
    pins = {"U1.2": ("GND", "GND"), "U3.1": ("GND", "GND")}
    assert quiet(pins, {"U3": "sensor"}) == {"GND"}
    assert quiet(pins, {"U3": "regulator_switching"}) == set() and quiet(pins, {"U3": "motor_driver"}) == set()
    assert quiet(pins, brief=dict(structures=[dict(kind="commutation_cell", gnd="GND")])) == set()


@pytest.mark.parametrize("pin,want", [("-V", {"GND"}), ("-VO", {"GND"}), ("VOUT-", {"GND"}), ("-VOUT1", {"GND"}),
                                      ("-VIN", set()), ("VIN-", set()), ("GND", set()), ("", set())])
def test_an_isolated_converters_output_return_leaves_its_ground_quiet(pin, want):
    """An AC-DC module pulses current in its own input loop; through its output's return pin comes the load current."""
    pins = {"U1.2": ("GND", "GND"), "U3.1": ("LINE", "AC(L)"), "U3.2": ("NEUTRAL", "AC(N)"), "U3.3": ("GND", pin)}
    assert quiet(pins, {"U3": "regulator_module"}) == want
    both = dict(pins, **{"U3.4": ("GND", "-VIN")})
    assert quiet(both, {"U3": "regulator_module"}) == set()


@pytest.mark.parametrize("sub", ["charge_pump", "regulator_module", "pmic", "led_driver"])
def test_every_kind_of_switching_part_makes_its_ground_noisy(sub):
    assert quiet({"U1.2": ("GND", "GND"), "U3.1": ("GND", "GND")}, {"U3": sub}) == set()


@pytest.mark.parametrize("one,two,want", [
    ("AGND", "PGND", {"GND"}), ("VSSA", "VSS", {"GND"}), ("AVSS", "DGND", {"GND"}), ("GNDA", "GNDD", {"GND"}),
    ("PGND", "AGND", {"PGND"}),                     # by the IC's pin name, whatever the net is called
    ("GND", "EP", set()), ("GND1", "GND2", set()),  # nothing names the pin's side
    ("GNDA", "GNDB", set()), ("AVSS1", "AVSS2", set())])      # the sides of an isolator; two analog grounds
def test_an_ic_on_several_grounds_refers_an_analog_pin_to_its_analog_ground(one, two, want):
    assert quiet({"U1.2": ("GND", one), "U1.3": ("PGND", two)}) == want


# the pins of a linear charger (Microchip MCP73871) and of a switching one (TI BQ25306), each on a net of its own
MCP73871 = ("OUT VPCC SEL PROG2 THERM ~{PG} STAT2 STAT1/~{LBO} ~{TE} VSS VSS PROG3 PROG1 VBAT VBAT VBAT_SENSE CE IN IN "
            "OUT VSS").split()
BQ25306 = "VBUS REGN STAT ICHG POL EN TS FB_GND FB BAT GND GND SW SW BTST PMID EPAD".split()


def charger(names, **more):
    """The ground beside U1's reference, with a charger U3 of these pins on it; more: further pads {token: net}."""
    pins = {"U1.2": ("GND", "GND")}
    for i, n in enumerate(names, 1):
        pins[f"U3.{i}"] = ("GND" if n in ("VSS", "GND", "EPAD") else f"/U3_{i}", n)
    pins.update({t.replace("_", "."): (net, "") for t, net in more.items()})
    return quiet(pins, {"U3": "charger"})


def test_a_linear_charger_leaves_its_ground_quiet_and_a_switching_one_does_not():
    assert charger(MCP73871) == {"GND"}
    assert charger(BQ25306) == set()                                                  # its SW pin
    renamed = ["X" if n == "SW" else n for n in BQ25306]
    assert charger(renamed, L1_1="/U3_13", L1_2="/U3_10") == set()                    # the inductor alone tells


def test_a_charger_whose_pins_do_not_tell_is_taken_to_switch():
    assert charger([n if n != "PROG1" else "" for n in MCP73871]) == set()            # one unnamed pin
    assert charger([""] * 8 + ["VSS"]) == set()
    assert charger(["1", "2", "PIN_3", "VSS"]) == set()                               # numbers, not names


def test_a_chargers_loop_gets_no_filter_without_a_known_switching_stage():
    """The shared list says which parts may pulse their ground, not that a charger's loop has a switching frequency."""
    from haslam.circuit import roles
    assert set(roles.SWITCHER_SUBS) < set(roles.SWITCHING_SUBS) and not hasattr(RX, "SWITCHER_SUBS")
    assert {"charger", "charge_pump"} == set(roles.SWITCHING_SUBS) & set(RX.NO_LOOP_PRIOR)


def test_an_oscillator_keeps_its_gap_from_ground():
    """Ground copper beside an oscillator pin loads the crystal."""
    assert RX.sensitive_nets(circuit({"U1.1": ("N", "XOUT"), "C1.1": ("N", ""), "U1.2": ("GND", "GND")}))["N"] == set()


def test_the_pass_keeps_the_ordinary_gap_from_ground_and_the_larger_one_from_rails():
    pc = PC.PowerCopper.__new__(PC.PowerCopper)
    pc.o = dict(PC.DEFAULTS)
    pc.antenna_fps, pc.power, pc.ground, pc.switch = set(), {"+5V"}, {"GND", "PGND"}, set()
    pc.victims, pc.pin_victims, pc.h = {"AREF", "FB"}, {"AREF": {"GND"}}, {"F.Cu": 0.2, "B.Cu": 0.2}
    pc.sp = NS(need=lambda it, net, kind, layer: 0.15)

    def gap(net, own, w=0.2, layer="F.Cu"):
        return pc._extra(NS(net=net, kind="track", width=w, fp=None), layer, "F.Cu", own)
    sensitive = PC.victim_gap(0.2)
    assert gap("AREF", "GND") == PC.signal_gap(0.15, 0.2) and gap("AREF", "GND", layer="B.Cu") is None
    assert gap("AREF", "+5V") == gap("AREF", "PGND") == gap("AREF", None) == gap("AREF", "+5V", layer="B.Cu") == sensitive
    assert gap("AREF", "+5V", w=0.5) == 1.0 > sensitive                 # a wide net's ordinary gap is the larger
    assert gap("FB", "GND") == sensitive                                 # the brief's own victims: unchanged
