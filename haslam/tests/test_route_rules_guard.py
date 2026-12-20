# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.route.rules: rules indexed by their conditions' guards (rules._guard), with each condition memoized on
what it reads (rules._cond_memo), resolve every pair exactly as walking and evaluating every rule does, and a
pair whose nets and classes no rule names evaluates no custom condition."""
import itertools

import pytest

from haslam.route import rules as R

from test_route_rules import board, pad, track, via


CONDITIONS = [
    "A.NetName == 'A' && (B.NetName == 'B' || B.NetName == 'PWR' || B.NetName == 'D_*')",
    "(A.NetName == 'a' && (B.NetName == 'B')) || (B.NetName == 'A' && (A.NetName == 'B'))",
    "A.hasNetclass('Power') || B.hasNetclass('HS')",
    "A.hasNetclass('Pow*') && B.Type == 'Via'",
    "A.NetClass == 'power' || A.NetClass == 'HS,Default'",
    "A.hasExactNetclass('HS,Default') && !(B.NetName == 'A')",
    "!(A.Type == 'Via') && B.isPlated()",
    "A.Type == 'Pad' && A.isPlated()",
    "A.Layer == 'In?.Cu' && A.NetName == 'A'",
    "A.Width > 0.15mm && B.Width < 10mil",
    "'PWR' == A.NetName || A.Width + B.Width > 0.4mm",
    "A.intersectsArea('X') && A.NetName == 'A'",
    "A.NetName == 'B' || A.intersectsCourtyard('U1')",
    "A.isCoupledDiffPair() || A.NetName == 'PWR'",
    "A.inDiffPair('D_*') && B.NetName != 'A'",
    "A.memberOfFootprint('U*') && B.Type == 'Track'",
    "A.existsOnLayer('B.Cu') && B.NetName == 'D_N'",
    "A.unknownFunction('x') && B.NetName == 'A'",
    "B.NetName == 'A' && A.unknownFunction('x')",
    "A.NetName == 'nope' && A.unknownFunction('x')",
    "A.NetName == 'nope' && A.NetName == 'A'",
    "A.Net != B.Net",
    "A.NetClass == B.NetClass",
    "A.getField('Value') == 'x' || B.Pad_Type == 'Through-hole'",
]

ITEMS = [None, track("A"), track("B", layer="In1.Cu", width=0.3), track("PWR", "Power", width=0.5),
         via("D_P", "HS,Default"), via("D_N", "HS,Default"), pad("A"), pad("B", pad_type="Through-hole"),
         pad("PWR", "Power", ref="J3", layers=["F.Cu", "B.Cu"]), track("D_P", "HS,Default", layer="B.Cu")]


def _resolve_all(bd, a, b, layer, geometric, monkeypatch):
    """The resolution with every rule walked and every condition evaluated (no guards, no memo)."""
    with monkeypatch.context() as m:
        m.setattr(R, "_by_type", lambda board, ctype: ([i for i, r in enumerate(board.rules)
                                                         if any(c.type == ctype for c in r.constraints)], {}))
        m.setattr(R, "_memo_of", lambda board, i, rule: None)
        bd.__dict__.pop("_guard_index", None)
        got = R.evaluate(bd, "clearance", a, b, layer, geometric=geometric)
        bd.__dict__.pop("_guard_index", None)
    return got


@pytest.mark.parametrize("text", CONDITIONS)
def test_guarded_resolution_is_the_full_walk(text, monkeypatch):
    bd = board(nets=("A", "B", "D_P", "D_N", "PWR"))
    bd.rules.append(R.Rule("t", R.compile_condition(text), None, [R.Constraint("clearance", min=0.77)],
                           source="custom"))
    for a, b in itertools.product(ITEMS[1:], ITEMS):
        for layer, geometric in itertools.product((None, "F.Cu", "In1.Cu"), (False, True)):
            want = _resolve_all(bd, a, b, layer, geometric, monkeypatch)
            got = R.evaluate(bd, "clearance", a, b, layer, geometric=geometric)
            assert (got.min, got.rule) == (want.min, want.rule), (text, a, b, layer, geometric)


def _creepage_dru(nets, k):
    """Net-by-net rules as a creepage generator writes them: each net against the next k."""
    out = ["(version 1)"]
    for i, n in enumerate(nets):
        others = nets[i + 1:i + 1 + k]
        if not others:
            continue
        ors = " || ".join(f"B.NetName == '{o}'" for o in others)
        back = " || ".join(f"A.NetName == '{o}'" for o in others)
        out.append(f"(rule \"c{i}\" (constraint clearance (min {0.3 + 0.01 * i:.2f}mm))\n"
                   f"  (condition \"(A.NetName == '{n}' && ({ors})) || (B.NetName == '{n}' && ({back}))\"))")
    return "\n".join(out) + "\n"


def test_net_by_net_rules_resolve_as_the_full_walk(tmp_path, monkeypatch):
    nets = [f"N{i}" for i in range(40)]
    bd = board(_creepage_dru(nets, 6), tmp_path, nets=nets + ["FREE1", "FREE2"])
    assert not bd.errors and not bd.dru_rejected
    items = [track(n) for n in nets[:20]] + [via(n) for n in nets[:20:3]]
    for a, b in itertools.combinations(items, 2):
        got = R.evaluate(bd, "clearance", a, b, "F.Cu")
        want = _resolve_all(bd, a, b, "F.Cu", False, monkeypatch)
        assert (got.min, got.rule) == (want.min, want.rule)

    # two nets no rule names: no custom condition is evaluated for the pair
    calls = []
    real = R.ev
    monkeypatch.setattr(R, "ev", lambda node, ctx: (calls.append(node), real(node, ctx))[1])
    R.evaluate(bd, "clearance", track("FREE1"), track("FREE2"), "F.Cu")
    custom = {id(r.condition) for r in bd.rules if r.source == "custom"}
    assert not [c for c in calls if id(c) in custom]


def test_condition_is_evaluated_once_per_value_of_what_it_reads(monkeypatch):
    """A net-class chain reads net classes only: tracks of other widths, nets and layers in the same two
    classes reuse its value."""
    bd = board(nets=("A", "B", "PWR"))
    chain = " || ".join(f"A.hasNetclass('C{i}')" for i in range(50)) + " || A.hasNetclass('Power')"
    bd.rules.append(R.Rule("t", R.compile_condition(f"({chain}) && B.hasNetclass('Default')"), None,
                           [R.Constraint("clearance", min=0.77)], source="custom"))
    cond = bd.rules[-1].condition
    calls = []
    real = R.ev
    monkeypatch.setattr(R, "ev", lambda node, ctx: (node is cond and calls.append(1), real(node, ctx))[1])
    got = {R.evaluate(bd, "clearance", track("PWR", "Power", layer=l, width=w), track(n, layer=l), l).min
           for l in ("F.Cu", "In1.Cu", "B.Cu") for w in (0.3, 0.5, 0.8) for n in ("A", "B")}
    assert got == {0.77}
    assert len(calls) == 1   # once for the one pair of net-class values (it holds in the first order)
