# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The (min), (opt) and (max) values of a .kicad_dru constraint, for every reader of rules files.

KiCad joins everything inside the parentheses into one expression, so `(min 10 mil)` is 10 mil
(measured with 10.0.7: `40mil`, `40 mil` and `"40 mil"` all give a 1.016 mm clearance).
"""
import re

_NUM = re.compile(r"([-+]?(?:\d+(?:[.,]\d*)?|[.,]\d+)(?:[eE][-+]?\d+)?)\s*(mm|mil|in|um|nm|deg)?")
_MM = {None: 1.0, "mm": 1.0, "mil": 0.0254, "in": 25.4, "um": 1e-3, "nm": 1e-6}


def constraint_value(constraint, key):
    """Value `key` of a parsed (constraint ...): None when absent, a float when it is one number (mm;
    a count or an angle as written), else its text (an expression, a time)."""
    node = next((c for c in constraint if isinstance(c, list) and c and c[0] == key), None)
    if node is None or len(node) < 2:
        return None
    text = " ".join(a for a in node[1:] if isinstance(a, str)).strip()
    m = _NUM.fullmatch(text)
    if not m:
        return text
    x = float(m.group(1).replace(",", "."))
    if m.group(2) == "deg":
        # on a length KiCad 10.0.7 reads degrees as a bare number, nm
        return x if constraint[1:2] == ["track_angle"] else x * 1e-6
    return x * _MM[m.group(2)]
