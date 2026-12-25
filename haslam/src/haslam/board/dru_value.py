# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The (min), (opt) and (max) values of a .kicad_dru constraint, for every reader of rules files.

KiCad joins everything inside the parentheses into one expression and evaluates it, so `(min 10 mil)`
is 10 mil and `(min 0.2mm + 0.1mm)` 0.3 mm. The arithmetic here follows its compiler (10.0.7,
libeval_compiler: grammar.lemon): numbers in nm, a bare number taken as it stands, a sign binding
looser than * and /. What this cannot evaluate stays text, and `unread` lists it for a notice.
"""
import math
import re

_TOK = re.compile(r"\s*(?:((?:\d+(?:[.,]\d*)?|[.,]\d+)(?:[eE][-+]?\d+)?)\s*(?:(mm|mil|in|um|nm|deg)(?![A-Za-z0-9]))?|([-+*/()]))")
_NM = {"mm": 1e6, "mil": 25400.0, "in": 25.4e6, "um": 1e3, "nm": 1.0, "deg": 1.0, None: 1.0}
UNITLESS = ("via_count", "min_resolved_spokes", "track_angle", "via_dangling", "bridged_mask")
KEYS = ("min", "opt", "max")


def _text(items):
    return " ".join(f"({_text(a)})" if isinstance(a, list) else a for a in items)


def _tokens(text):
    out, i, text = [], 0, text.rstrip()
    while i < len(text):
        m = _TOK.match(text, i)
        if not m:
            raise ValueError(text)
        out.append(m.group(3) or (float(m.group(1).replace(",", ".")), m.group(2)))
        i = m.end()
    return out


def _evaluate(toks):
    """The value of a token list, consumed from the front; ValueError when it is not plain arithmetic."""
    def total():
        x = product()
        while toks and toks[0] in ("+", "-"):
            x = x + product() if toks.pop(0) == "+" else x - product()
        return x

    def product():
        x = factor()
        while toks and toks[0] in ("*", "/"):
            x = x * factor() if toks.pop(0) == "*" else x / factor()
        return x

    def factor():
        t = toks.pop(0) if toks else None
        if isinstance(t, tuple):
            return t[0] * _NM[t[1]]
        if t in ("+", "-"):
            return product() if t == "+" else -product()
        if t == "(":
            x = total()
            if toks and toks.pop(0) == ")":
                return x
        raise ValueError(t)

    x = total()
    if toks:
        raise ValueError(toks[0])
    return x


def constraint_value(constraint, key):
    """Value `key` of a parsed (constraint ...): None when absent, a float in mm (a count or an angle as
    written), else the text of what it cannot evaluate (a time, a function)."""
    node = next((c for c in constraint if isinstance(c, list) and c and c[0] == key), None)
    if node is None or len(node) < 2:
        return None
    text = _text(node[1:]).strip()
    try:
        toks = _tokens(text)
        if len(toks) == 1 and isinstance(toks[0], tuple) and toks[0][1] is None:
            return toks[0][0]       # a lone bare number: a count or an angle; KiCad rejects it on a length
        x = _evaluate(toks)
    except (ValueError, ZeroDivisionError):
        return text
    if constraint[1:2] and constraint[1] in UNITLESS:
        return x
    # KiCad keeps whole nm in 32 bits; mm * mm does not fit
    return round(x) / 1e6 if math.isfinite(x) and abs(x) < 2 ** 31 else text


def unread(constraints):
    """['clearance min "5 ps"', ...]: the values of `constraints` ({'type', 'min', ...}) left as text."""
    return [f'{c.get("type")} {k} "{c[k]}"' for c in constraints or () for k in KEYS if isinstance(c.get(k), str)]
