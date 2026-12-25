# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""A net the circuit brief calls a plain signal is judged by the pins that receive it (haslam.excite.receivers)."""
from types import SimpleNamespace as NS

import pytest

from haslam.excite import receivers as RX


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


def test_nets_that_feed_a_reference_an_adc_or_an_oscillator_are_sensitive():
    pins = {"U1.1": ("Net-(U1-AREF)", "AREF"), "U1.2": ("/CPU/ADC0", "GPIO26_ADC0"), "U1.3": ("/LED", "GPIO26_ADC0"),
            "U1.4": ("/SDA", "SDA"), "U1.5": ("+3V3", "VREF"), "C1.1": ("Net-(U1-AREF)", "")}
    pads = {}
    for tok, (net, _) in pins.items():
        pads.setdefault(net, []).append(tok)
    bd = NS(pads_of=pads, pin_fn={k: v[1] for k, v in pins.items()}, rails={"+3V3": 3.3}, grounds=set(),
            part_kind={"U1": ("ic", "mcu", ""), "C1": ("capacitor", None, "")})
    assert RX.sensitive_nets(bd) == {"Net-(U1-AREF)", "/CPU/ADC0"}
