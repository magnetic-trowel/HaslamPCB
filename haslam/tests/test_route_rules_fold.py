# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""DEAD END (tag dead-end/rule-fold-cache): rules._fold, a condition folded per item and cached on the board,
decides every pair exactly as the whole condition evaluated for that pair."""
import itertools

import pytest

from haslam.route import rules as R

from test_route_rules import board, pad, track, via


def _whole(bd, cond, ctype, a, b, layer, geometric):
    try:
        if R.truth(R.ev(cond, R.Ctx(a, b, layer, ctype, geometric, bd))):
            return True
        if b is not None and R.truth(R.ev(cond, R.Ctx(b, a, layer, ctype, geometric, bd))):
            return True
    except KeyError as e:
        bd.unsupported.add(str(e))
        return geometric
    return False


CONDITIONS = [
    "A.NetName == 'A' && (B.NetName == 'B' || B.NetName == 'PWR' || B.NetName == 'D_*')",
    "(A.NetName == 'A' && (B.NetName == 'B')) || (B.NetName == 'A' && (A.NetName == 'B'))",
    "A.hasNetclass('Power') || B.hasNetclass('HS')",
    "!(A.Type == 'Via') && B.isPlated()",
    "A.Layer == 'In?.Cu' && A.NetName == 'A'",
    "A.Width + B.Width > 0.4mm",
    "A.intersectsArea('X') && A.NetName == 'A'",
    "A.isCoupledDiffPair() || A.NetName == 'PWR'",
    "A.unknownFunction('x') && B.NetName == 'A'",
    "B.NetName == 'A' && A.unknownFunction('x')",
    "A.NetName == 'nope' && A.unknownFunction('x')",
    "A.Net != B.Net",
]

ITEMS = [None, track("A"), track("B", layer="In1.Cu", width=0.3), track("PWR", "Power", width=0.5),
         via("D_P", "HS,Default"), pad("A"), pad("B", pad_type="Through-hole")]


@pytest.mark.parametrize("text", CONDITIONS)
def test_folded_condition_decides_as_the_whole(text):
    bd = board(nets=("A", "B", "D_P", "D_N", "PWR"))
    rule = R.Rule("t", R.compile_condition(text), None, [])
    bd.rules.append(rule)
    for a, b in itertools.product(ITEMS[1:], ITEMS):
        for layer, geometric in itertools.product((None, "F.Cu", "In1.Cu"), (False, True)):
            want = _whole(bd, rule.condition, "clearance", a, b, layer, geometric)
            assert R._cond(bd, rule, "clearance", a, b, layer, geometric) == want, (text, a, b, layer, geometric)
            assert R._cond(bd, rule, "clearance", a, b, layer, geometric) == want
            off = R.Rule("t", rule.condition, None, [])
            assert R._cond(bd, off, "clearance", a, b, layer, geometric) == want
