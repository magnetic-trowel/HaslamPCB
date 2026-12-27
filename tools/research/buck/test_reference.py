# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with python -m unittest discover -s tools/research/buck."""
import math
import unittest
from dataclasses import replace

from reference import Buck


class ReferenceTests(unittest.TestCase):
    nominal = Buck(12, 5, 3, 4.7e-6, 44e-6, 500e3)

    def test_periodic_balance(self):
        for vin in (9, 12, 16):
            for load in (1, 3):
                with self.subTest(vin=vin, load=load):
                    b = replace(self.nominal, vin_V=vin, load_A=load)
                    for x, y in zip(b.state(0), b.state(1)):
                        self.assertAlmostEqual(x, y, places=12)
                    # Integrate each interval separately, including the input current step.
                    charge = volt_seconds = input_power = output_power = 0.
                    for lo, hi, source in ((0, b.duty, vin), (b.duty, 1, 0)):
                        n = 256
                        for k in range(n + 1):
                            weight = (1 if k in (0, n) else 4 if k % 2 else 2) * (hi - lo) / (3 * n)
                            i, v = b.state(lo + k * (hi - lo) / n)
                            charge += weight * (i - load) / b.frequency_Hz
                            volt_seconds += weight * (source - v) / b.frequency_Hz
                            input_power += weight * source * i
                            output_power += weight * v * load
                    self.assertAlmostEqual(charge, 0, delta=1e-16)
                    self.assertAlmostEqual(volt_seconds, 0, delta=1e-16)
                    self.assertAlmostEqual(input_power, 5 * load, delta=1e-10)
                    self.assertAlmostEqual(output_power, input_power, delta=1e-10)

    def test_local_device_equations(self):
        b = self.nominal
        dp = 1e-5
        for p in (.05, .32, .51, .93):
            i, v = b.state(p)
            im, vm = b.state(p - dp)
            ip, vp = b.state(p + dp)
            dt = 2 * dp / b.frequency_Hz
            source = b.vin_V if p < b.duty else 0
            self.assertAlmostEqual(b.inductance_H * (ip - im) / dt, source - v, delta=1e-8)
            self.assertAlmostEqual(b.capacitance_F * (vp - vm) / dt, i - b.load_A, delta=1e-8)

    def test_half_duty_closed_form(self):
        b = replace(self.nominal, vin_V=10)
        z = math.sqrt(b.inductance_H / b.capacitance_F)
        peak = 5 * math.tan(b.half_angle / 2) / z
        self.assertAlmostEqual(b.state(0)[0], b.load_A - peak)
        self.assertAlmostEqual(b.state(.5)[0], b.load_A + peak)
        self.assertAlmostEqual(b.state(.75)[1], 5 / math.cos(b.half_angle / 2))

    def test_domain(self):
        for change in (dict(vin_V=5), dict(load_A=.1), dict(frequency_Hz=1e4),
                       dict(inductance_H=0), dict(capacitance_F=math.nan), dict(load_A=math.inf)):
            with self.assertRaises(ValueError):
                replace(self.nominal, **change)
        for p in (-.1, 1.1, math.nan):
            with self.assertRaises(ValueError):
                self.nominal.state(p)
