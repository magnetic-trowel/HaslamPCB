# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Bug: haslamsynth.units.parse_value reads a value written with a space before its unit as the bare number.

`parse_value` keeps only the first whitespace-separated token (so that "100n 50V" and "470R 1%" parse), which
turns "10 uF" into 10 (farads), "4.7 k" into 4.7 (ohms) and "2.2 nF" into 2.2 (farads) instead of None or the
value. Its consumers then compute with the wrong number:
- checks.check_power: P = V^2 / R with R 1000x low, a false rating.power error;
- checks.check_dc_bias: a 10 F "capacitor", estimated Ceff a few 1e-4 of nominal;
- checks._dividers (standby budget) and lib.ReversePMOS (zener clamp current): currents 1000x high.
Related, returning None (the check is skipped, no wrong number): "100Ω" (the unit is lower-cased to "ω" before the
comparison with "Ω"), "1μF" with a Greek mu (only the micro sign U+00B5 is a prefix); "4.7k5" raises ValueError.

Prints the parsed values and the two findings of a 5 V rail with "4.7 k" and "10 uF" across it, against the
same design written "4.7k" and "10uF".

Run from the repo root:
PYTHONPATH=tools/research/llm-design/synth/src python tools/research/math-audit-2612/nc_synth_value_space.py
"""
from haslamsynth import Design, PinDef
from haslamsynth.checks import Checker
from haslamsynth.lib import C, R
from haslamsynth.units import parse_value


def design(r_value, c_value):
    two = [PinDef(1, "1"), PinDef(2, "2")]
    d = Design("space")
    d.domain("LV", ref="GND")
    d.net("GND", domain="LV", v=0, kind="ground")
    d.net("RAIL", domain="LV", v=(0, 5), kind="power")
    b = d.block("x")
    r = b.add(R(r_value, pkg="0603").with_(symbol=None, pins=two), "R1")
    c = b.add(C(c_value, 10, pkg="0805", dielectric="X5R").with_(symbol=None, pins=two), "C1")
    for p in (r, c):
        d.nets["RAIL"].connect(p[1])
        d.nets["GND"].connect(p[2])
    return d.finalize()


if __name__ == "__main__":
    print("parse_value:")
    for s, right in (("10 uF", 10e-6), ("10uF", 10e-6), ("4.7 k", 4700.0), ("4.7k", 4700.0), ("2.2 nF", 2.2e-9),
                     ("1 M", 1e6), ("100n 50V", 100e-9), ("470R 1%", 470.0), ("100Ω", 100.0), ("1μF", 1e-6)):
        got = parse_value(s)
        bad = got is None or abs(got - right) > 1e-9 * right
        print(f"  {s!r:12} -> {got!r:24} expected {right:g}" + ("   <- wrong" if bad and got is not None else
                                                              "   <- not read" if bad else ""))
    try:
        parse_value("4.7k5")
    except ValueError as e:
        print(f"  '4.7k5' raises ValueError: {e}")
    for rv, cv in (("4.7 k", "10 uF"), ("4.7k", "10uF")):
        f = [x for x in Checker(design(rv, cv)).run() if x.check in ("rating.power", "rating.dc_bias")]
        print(f"\nR1 = {rv!r}, C1 = {cv!r} on a 0-5 V rail (0603 0.1 W resistor: 5^2/4700 = 5.3 mW; 10 uF 0805 at 5 V "
              f"keeps ~57 %):")
        for x in f:
            print(f"  [{x.severity}] {x.check}: {x.message[:150]}")
        if not f:
            print("  no rating.power or rating.dc_bias finding")
