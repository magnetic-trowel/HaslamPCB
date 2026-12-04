# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
import math
from haslam.circuit import values as V
from haslam.intent import units as U
def chk(fn, table):
    for s, want in table:
        got = fn(s)
        ok = (got is None and want is None) or (got is not None and want is not None and abs(got - want) <= 1e-9 * max(abs(want), 1e-30))
        print(f"  {'ok ' if ok else 'BAD'} {fn.__name__}({s!r}) = {got!r}  want {want!r}")
print("capacitance")
chk(V.capacitance, [("4u7", 4.7e-6), (".1uF", 1e-7), ("0.1", 1e-7), ("100nF/50V", 1e-7), ("100n", 1e-7), ("1µF", 1e-6), ("22p", 22e-12),
    ("1n0", 1e-9), ("10U", 1e-5), ("100NF", 1e-7), ("0u1", 1e-7), ("4,7uF", 4.7e-6), ("0,1uF", 1e-7), ("100", None), ("1mF", 1e-3), ("0.47F", .47),
    ("2p2", 2.2e-12), ("4n7/2kV", 4.7e-9), ("10 uF 25V X5R", 1e-5), ("C_100nF_0402", 1e-7), ("16V 100uF", 1e-4), ("100nH", None),
    ("1000pF 5%", 1e-9), ("10µF", 1e-5), ("100 nF", 1e-7), ("4.7µ", 4.7e-6), ("u1", None), ("1.0", None), ("47uF 6V3", 47e-6),
    ("100pF 50V NP0", 1e-10), ("10μF", 1e-5), ("1 uF", 1e-6), ("2.2uF 10% 16V", 2.2e-6), ("0.1uF 100V 10%", 1e-7), ("100n 50V 10% X7R 0603", 1e-7),
    ("1e-7", None), ("DNP", None), ("15pF 5%", 15e-12), ("3.3nF", 3.3e-9), ("220u/16V", 220e-6), ("47n", 47e-9), ("10 pcs", None)])
print("resistance")
chk(V.resistance, [("10k", 1e4), ("4K7", 4700), ("0R05", .05), ("R010", .01), ("50m", .05), ("2.2 kOhm", 2200), ("0", 0), ("1M", 1e6), ("1k5", 1500),
    ("0R1", .1), ("10k/0402", 1e4), ("100R 1%", 100), ("1% 4.7k", 4700), ("4k7Ω", 4700), ("10 mΩ", .01), ("1MEG", 1e6), ("100K@25C", 1e5), ("22R1", 22.1),
    ("0.005R", .005), ("5mR", .005), ("300µ", 3e-4), ("1.5M", 1.5e6), ("33", 33), ("10K 0.1%", 1e4), ("0R", 0), ("1R0", 1.0), ("120R", 120), ("4.7k 5%", 4700),
    ("10k 1% 0603", 1e4), ("0603 10k", 1e4), ("2512 0R010", .01), ("10m 1W", .01), ("1W 10m", .01), ("47k/1%", 47e3), ("5.1k", 5100), ("5k1", 5100),
    ("1M0", 1e6), ("0.1", .1), ("100", 100), ("1,5k", 1500), ("NTC 10k", 1e4), ("10kΩ", 1e4), ("49.9", 49.9), ("0Ω", 0), ("2m", .002), ("100mOhm", .1), ("1G", 1e9)])
print("inductance")
chk(V.inductance, [("10uH", 1e-5), ("4.7 uH", 4.7e-6), ("2u2", 2.2e-6), ("33n", 33e-9), ("IND_2.2UH_20%", 2.2e-6), ("4R7", 4.7e-6), ("1mH", 1e-3), ("2U2", 2.2e-6),
    ("10µH", 1e-5), ("100nH", 1e-7), ("10uH 3A", 1e-5), (".33uH", .33e-6), ("1m", None), ("470", None), ("2u2H", 2.2e-6), ("6.8µH", 6.8e-6), ("3A 10uH", 1e-5), ("10u 3A", 1e-5)])
print("frequency")
chk(V.frequency, [("8MHz", 8e6), ("32.768kHz", 32768), ("32768Hz", 32768), ("32k768", 32768), ("12M", 12e6), ("16mhz", 16e6), ("25.000MHZ", 25e6), ("2.4GHz", 2.4e9),
    ("32.768k", 32768), ("32.768K", 32768), ("12", None), ("8.000M", 8e6), ("100 kHz", 1e5), ("48MHz 20ppm", 48e6), ("26M", 26e6)])
print("rated_voltage")
chk(V.rated_voltage, [("10uF 25V", 25), ("100n/50V", 50), ("6.3V", 6.3), ("6V3", 6.3), ("16 V", 16), ("50VDC", 50), ("2kV", 2000), ("4n7/2kV", 2000), ("X7R", None), ("10uF", None), ("1uF 6.3V X5R", 6.3)])
print("net_voltage")
for s, want in [("+3V3", 3.3), ("3.3V", 3.3), ("1V8", 1.8), ("VCC_12V", 12), ("12V0", 12), ("P3V3", 3.3), ("-12V", -12), ("+5VA", 5), ("+12", 12), ("-5", -5), ("Net3V3_1", 3.3),
                ("VCC", None), ("N5V", -5), ("M3V3", 3.3), ("A-2V5", -2.5), ("18-50V", 50), ("/Power/+3V3", 3.3), ("VDD_1V05", 1.05), ("+1V0", 1.0), ("0V9", .9),
                ("+3.3V", 3.3), ("5V_NEG", -5), ("VBUS", None), ("+24V Bus", 24), ("USB_5V", 5), ("3V3_EN", 3.3), ("NEG5V", -5), ("-3.3V", -3.3), ("+1.2V", 1.2), ("+1", None),
                ("1.8V_IO", 1.8), ("VCC3V3", 3.3), ("5V0", 5), ("12P0V", 12), ("3P3V", 3.3), ("48V", 48), ("VDD_0V85", .85), ("+0.9V", .9), ("+0.9", .9), ("VIN_4V5_28V", 4.5)]:
    got = V.net_voltage(s)
    g = got[0] if got else None
    print(f"  {'ok ' if (g == want or (g is not None and want is not None and abs(g-want)<1e-9)) else 'BAD'} net_voltage({s!r}) = {got!r} want {want!r}")
print("package / si")
print(" ", V.package("Capacitor_SMD:C_0402_1005Metric").size, V.package("CAPC1608X90N").size, V.package("R_0603_1608Metric").size, V.package("C_1005").size,
      V.si(1e-7, "F"), V.si(4700, "Ohm"), V.si(0.99999e-6, "F"), V.si(0, "F"))
print("intent.units")
for s, want in [("27 mV", (0.027, "V")), ("-180 dBm/Hz", (-180, "dBm/Hz")), ("10 mOhm", (.01, "Ohm")), ("3 MHz", (3e6, "Hz")), ("2 ns", (2e-9, "s")), ("1.5", (1.5, "")),
                ("125 °C", (125, "C")), ("10 K", (10, "K")), ("10 mK", (.01, "K")), ("4.7 uF", (4.7e-6, "F")), ("5 mm", (5e-3, "m")), ("1 m", (1, "m")), ("2 mH", (2e-3, "H")),
                ("30 dBuV/m", (30, "dBuV/m")), ("1e-3 V", (1e-3, "V")), ("5 µA", (5e-6, "A")), ("1 kΩ", (1e3, "Ohm")), ("3 Gs", (3e9, "s")), ("1 mW", (1e-3, "W")),
                ("2 pF", (2e-12, "F")), ("7 MOhm", (7e6, "Ohm")), ("3 C", (3, "C")), ("5 mA", (5e-3, "A")), ("1 mm2", None), ("3 mil", None), ("2 cm", None), ("1 Mm", (1e6, "m")),
                (".5 V", (.5, "V")), ("+3 V", (3, "V")), ("3. V", (3, "V")), ("5 %", None), ("1 min", None), ("1 mHz", (1e-3, "Hz")), ("1 ms", (1e-3, "s"))]:
    try:
        got = U.quantity(s)
    except U.UnitError as e:
        got = None
    ok = (got is None and want is None) or (got and want and abs(got[0] - want[0]) <= 1e-12 * max(1, abs(want[0])) and got[1] == want[1])
    print(f"  {'ok ' if ok else 'BAD'} quantity({s!r}) = {got!r} want {want!r}")
for s, cur, want in [("2 mW_eq/mV", "mW_eq", (2000, "V")), ("1 mW_eq/mW", "mW_eq", (1, "W")), ("1 W_eq/W", "mW_eq", (1000, "W")), ("3 uW_eq/dB", "mW_eq", (3e-3, "dB")),
                     ("1 mW_eq/K", "mW_eq", (1, "K")), ("1 mW_eq/°C", "mW_eq", (1, "K")), ("5 mW_eq/dBuV/m", "mW_eq", (5, "dB")), ("5 mW_eq/dBm/Hz", "mW_eq", (5, "dB")),
                     ("5 mW_eq/dBuV", "mW_eq", (5, "dB")), ("2 mW_eq/mOhm", "W_eq", (2, "Ohm")), ("1 mW_eq/nH", "mW_eq", (1e9, "H"))]:
    try:
        got = U.rate(s, cur)
    except U.UnitError as e:
        got = f"UnitError: {str(e)[:70]}"
    print(f"  rate({s!r}, {cur}) = {got!r} want {want!r}")
for u, v in (("dBuV", 1e-3), ("dBV", 0.1), ("dBm", 1e-3), ("dBm", 1.0), ("dBuV/m", 31.62e-6), ("dB", 10.0)):
    print(f"  to_log({v}, {u}) = {U.to_log(v, u):.4f}")
# round trips fmt <-> quantity
import random
random.seed(0); bad = 0
for _ in range(20000):
    dim = random.choice(["V", "A", "W", "Ohm", "H", "F", "Hz", "s", "m"])
    x = 10 ** random.uniform(-12.5, 10.5) * random.choice([1, -1])
    s = U.fmt(x, dim)
    v, d = U.quantity(s)
    if d != dim or abs(v - x) > 6e-4 * abs(x):
        bad += 1
        if bad < 5: print("  roundtrip BAD", x, dim, s, v, d)
print("  fmt->quantity round trips failing (4 significant digits):", bad, "of 20000;  fmt(0,'V') =", U.fmt(0, "V"), "; fmt(85,'C') =", U.fmt(85, "C"), "; fmt(0.5,'K') =", U.fmt(.5, "K"), "; fmt(1500,'K')=", U.fmt(1500, 'K'))
