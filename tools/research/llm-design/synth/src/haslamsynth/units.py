# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Engineering-notation values: '4k7', '10u', '2.2nF', '0R1', '1M' -> float."""
import re

PREFIX = {"p": 1e-12, "n": 1e-9, "u": 1e-6, "µ": 1e-6, "m": 1e-3, "k": 1e3, "K": 1e3,
          "M": 1e6, "G": 1e9, "R": 1.0, "": 1.0}
_NUM = re.compile(r"^[0-9]*\.?[0-9]+$")
_UNIT = re.compile(r"^(?=.)[pnuµmkKMGR]?(F|H|[Oo]hms?|Ω|Hz|V|A|W)?$")
_RE = re.compile(r"^\s*([0-9]*\.?[0-9]+)\s*([pnuµmkKMGR]?)([0-9]*)\s*([A-Za-zΩ]*)\s*$")


def parse_value(s):
    """Numeric value of a component value string, or None if it is not a plain value."""
    if s is None:
        return None
    if isinstance(s, (int, float)):
        return float(s)
    toks = str(s).replace("μ", "µ").split()      # Greek mu reads as the micro sign
    head = toks[0] if toks else ""
    # the first token is the value ("100n 50V", "470R 1%"), unless it is a bare number and the next is its unit:
    # "10 uF" read as 10 F and "4.7 k" as 4.7 ohm
    if len(toks) > 1 and _NUM.match(head) and _UNIT.match(toks[1]):
        head += toks[1]
    m = _RE.match(head)
    if not m:
        return None
    num, pre, frac, unit = m.groups()
    if unit and unit.lower() not in ("f", "h", "ohm", "ohms", "ω", "r", "v", "a", "w", "hz"):   # "Ω".lower() is "ω"
        return None
    if frac and "." in num:
        return None                                  # "4.7k5": two decimal points
    if pre == "m" and unit == "" and frac == "":
        pass  # "10m" = milli
    val = float(num + ("." + frac if frac else ""))
    return val * PREFIX[pre]


def fmt_si(v, unit=""):
    if v == 0:
        return f"0{unit}"
    for p, f in (("G", 1e9), ("M", 1e6), ("k", 1e3), ("", 1), ("m", 1e-3), ("u", 1e-6), ("n", 1e-9), ("p", 1e-12)):
        if abs(v) >= f:
            return f"{v / f:.3g}{p}{unit}"
    return f"{v:.3g}{unit}"
