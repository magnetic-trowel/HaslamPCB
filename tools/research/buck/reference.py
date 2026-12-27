# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Periodic lossless synchronous buck with a constant current sink (SI units).

Each switch interval rotates (Z*(i-Iload), v-Vswitch) around the origin.
The orbit is symmetric about each interval midpoint. Matching its two arcs
at the switch gives radii Vin*sin(b)/sin(a+b) and Vin*sin(a)/sin(a+b),
where a,b are the high and low half angles. See the buck engine plan.
"""
from dataclasses import dataclass
from math import cos, isfinite, pi, sin, sqrt


@dataclass(frozen=True)
class Buck:
    vin_V: float
    vout_mean_V: float
    load_A: float
    inductance_H: float
    capacitance_F: float
    frequency_Hz: float

    def __post_init__(self):
        if not all(isfinite(x) and x > 0 for x in vars(self).values()):
            raise ValueError("finite positive inputs required")
        if self.vout_mean_V >= self.vin_V:
            raise ValueError("require step-down operation")
        if not 0 < self.half_angle < pi / 2:
            raise ValueError("reference requires switching above twice the LC resonance")
        if self.state(0)[0] <= 0 or self.state(self.duty / 2)[1] <= 0:
            raise ValueError("reference requires positive continuous current and voltage")

    @property
    def duty(self):
        return self.vout_mean_V / self.vin_V

    @property
    def half_angle(self):
        return 0.5 / self.frequency_Hz / sqrt(self.inductance_H) / sqrt(self.capacitance_F)

    def state(self, phase):
        """Return inductor current (A), output voltage (V) at a fraction of a cycle."""
        if not 0 <= phase <= 1:
            raise ValueError("phase outside [0, 1]")
        h, d = self.half_angle, self.duty
        z = sqrt(self.inductance_H) / sqrt(self.capacitance_F)
        if phase < d:
            theta = (2 * phase - d) * h
            radius = self.vin_V * sin((1 - d) * h) / sin(h)
            return self.load_A + radius * sin(theta) / z, self.vin_V - radius * cos(theta)
        theta = (2 * phase - 1 - d) * h
        radius = self.vin_V * sin(d * h) / sin(h)
        return self.load_A - radius * sin(theta) / z, radius * cos(theta)


if __name__ == "__main__":
    buck = Buck(12, 5, 3, 4.7e-6, 44e-6, 500e3)
    for phase in (0, buck.duty / 2, buck.duty, (1 + buck.duty) / 2, 1):
        i, v = buck.state(phase)
        print(f"{phase:.9f} cycles   {i:.9f} A   {v:.9f} V")
