# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.route.rule_groups: nets share a routing class only when every custom rule treats them alike against every
partner on every layer, and are not split further than the rules ask."""
import itertools

import pytest

from haslam.board.kicad_file import load
from haslam.route import constraints as CN
from haslam.route import rule_groups as G
from haslam.route import rules as R

import critical_fixtures as F
from test_route_rules import SETTINGS

CU = ["F.Cu", "In1.Cu", "B.Cu"]
NETS = ["A", "B", "C", "D_P", "D_N", "PWR", "VBUS", "x1", "x2"]
CLASS_OF = {"PWR": "Power,Default", "VBUS": "Power,Default"}
CLASSES = {"Default": {"clearance": 0.2}, "Power,Default": {"clearance": 0.25}}


def pair(a, b):
    return f"(A.NetName == '{a}' && (B.NetName == '{b}')) || (B.NetName == '{a}' && (A.NetName == '{b}'))"


RULES = {   # conditions, each with its layer clause; a rule's clearance is 0.3 mm + its index x 0.1
    "pair": [(pair("A", "B"), "")],
    "layer in the condition": [("A.Layer == 'B.Cu' && A.NetName == 'A'", "")],
    "layer clause": [("A.NetName == 'A' && B.NetName == 'C'", '(layer "In1.Cu")')],
    "wildcard": [("A.NetName == 'x*' && B.NetName == 'PWR'", "")],
    "not": [("!(A.NetName == 'A') && B.NetName == 'B'", "")],
    "different nets": [("A.NetName != B.NetName && A.NetName == 'A' && B.hasNetclass('Power')", "")],
    "replaced by a later rule": [(pair("A", "B"), ""), ("A.hasNetclass('Default')", ""), (pair("A", "C"), "")],
    "with an item type": [("A.Type == 'Via' && A.NetName == 'A' && B.NetName == 'B'", "")],
    "with a pad's part": [("A.NetName == 'A' && B.memberOfFootprint('J1')", "")],
    "with an area": [("A.NetName == 'A' && B.NetName == 'B' && A.intersectsArea('X')", "")],
    "diff pair": [("A.inDiffPair('D_*') && B.NetName == 'A'", "")],
    "coupled": [("AB.isCoupledDiffPair() || (A.NetName == 'A' && B.NetName == 'B')", "")],
    "unknown function": [("A.unknownFunction('x') && B.NetName == 'A'", "")],
}


def rule_board(tmp_path, rules):
    p = tmp_path / "b.kicad_dru"
    p.write_text("(version 1)\n" + "\n".join(
        f'(rule "r{i}" {lay} (condition "{c}") (constraint clearance (min {0.3 + 0.1 * i:g}mm)))'
        for i, (c, lay) in enumerate(rules)))
    b = R.build(CU, SETTINGS, CLASSES, set(NETS))
    for i, r in enumerate(R.read_dru(p)):       # not build's own reading: KiCad would drop the unknown function's file
        b.rules.append(R.Rule(r["name"], R.compile_condition(r["condition"]), R._layer_test(r["layer"], CU),
                              r["constraints"], source="custom", text=r["condition"], severity=r["severity"]))
    return b


def item(net, kind, layer=None):
    nc = CLASS_OF.get(net, "Default")
    it = dict(type="Track" if kind == "track" else "Via", net=net, netclass=nc, constituents=nc.split(","),
              copper=True, connected=True, layers=[layer] if kind == "track" else list(CU))
    it.update(dict(width=0.2) if kind == "track" else dict(via_type="Through", drilled=True, plated=True))
    return it


def answers(b, net, others):
    out = []
    pad = dict(item("C", "track"), type="Pad", pad_type="SMD", ref="J1", lib="x:J")
    for l in CU:
        for kind in ("track", "via"):
            for geo in (False, True):
                out += [R.evaluate(b, "clearance", item(net, kind, l), x, l, geometric=geo).min
                        for x in [pad, *(item(o, k, l) for o in others for k in ("track", "via"))]]
    return out


@pytest.mark.parametrize("name", RULES)
def test_nets_with_one_key_get_one_answer(tmp_path, name):
    b = rule_board(tmp_path, RULES[name])
    keys = G.split(b, NETS, item, CU)
    split = False
    for x, y in itertools.combinations(NETS, 2):
        if CLASS_OF.get(x) != CLASS_OF.get(y) or {x, y} == {"D_P", "D_N"}:
            continue
        others = [n for n in NETS if n not in (x, y) and not (R.complement_net(n) in (x, y))]
        same = answers(b, x, others) == answers(b, y, others)
        if keys[x] == keys[y]:
            assert same, (x, y)
        split |= keys[x] != keys[y]
    assert split


def test_many_net_by_net_rules_split_by_what_they_ask(tmp_path):
    """Two hundred nets, a rule for each naming all of a second group: the nets the rules treat alike stay together."""
    left, right = [f"L{i}" for i in range(200)], [f"R{i}" for i in range(20)]
    ors = " || ".join(f"B.NetName == '{r}'" for r in right)
    b = R.build(CU, SETTINGS, CLASSES, set(left + right))
    for i, l in enumerate(left):
        b.rules.append(R.Rule(f"r{i}", R.compile_condition(f"A.NetName == '{l}' && ({ors})"), None,
                              [R.Constraint("clearance", min=0.6 if i % 2 else 0.8, implicit=False)], source="custom"))
    keys = G.split(b, left + right, item, CU)
    assert len(set(keys.values())) == 3
    assert keys["L1"] == keys["L3"] != keys["L2"] == keys["L4"]


def test_gap_rules_split_diff_pairs_by_their_gap_only(tmp_path):
    nets = [f"D{i}_{s}" for i in range(6) for s in "PN"]
    b = R.build(CU, SETTINGS, CLASSES, set(nets))
    for i in range(6):
        b.rules.append(R.Rule(f"r{i}", R.compile_condition(f"A.inDiffPair('D{i}')"), None,
                              [R.Constraint("diff_pair_gap", min=0.15 if i < 4 else 0.25, implicit=False)],
                              source="custom"))
    keys = G.split(b, nets, item, CU)
    assert len(set(keys.values())) == 2 and keys["D0_P"] == keys["D0_N"] == keys["D3_P"] != keys["D4_N"] == keys["D5_P"]


def test_a_physical_rule_between_two_nets_splits_them_too(tmp_path):
    b = rule_board(tmp_path, [(pair("A", "B"), "")])
    for r in b.rules:
        for c in r.constraints:
            if r.source == "custom":
                c.type = "physical_clearance"
    k = G.split(b, NETS, item, CU)
    assert k["A"] != k["C"] and k["B"] != k["C"] and k["C"] == k["x1"]


def test_no_rule_that_names_a_net_splits_nothing(tmp_path):
    b = rule_board(tmp_path, [("A.hasNetclass('Power') && B.Type == 'Pad'", ""), ("A.NetName != B.NetName", "")])
    assert set(G.split(b, NETS, item, CU).values()) == {()}


@pytest.mark.parametrize("cond,layer", [(pair("MM_A", "MM_B"), 0), ("A.Layer == 'B.Cu' && A.NetName == 'MM_A'", -1)])
def test_plan_holds_a_rule_between_two_nets_and_on_one_layer(tmp_path, cond, layer):
    land = ("1", None, 0, 0, 1.0, 1.5, "smd", 0.0, "", "passive")
    p = F.write_board(tmp_path, extra=[(f"X{i}", "Land", "x:Land", 112.0 + 3 * i, 116.0, 0.0,
                                        [("1", n, *land[2:])], (0.9, 0.9))
                                       for i, n in enumerate(("MM_A", "MM_B", "AA", "AB"))])
    p.with_suffix(".kicad_dru").write_text(
        f'(version 1)\n(rule hv (condition "{cond}") (constraint clearance (min 2mm)))\n')
    info = F.synth_info(load(p))
    plan = CN.plan(info, p, {})
    assert not plan.rule_board.dru_rejected
    l = info["copper"][layer]
    a, b = plan.net_class["MM_A"], plan.net_class["MM_B"]
    assert plan.matrix[(*sorted((a, b)), l)] == pytest.approx((2.0, 2.0, 2.0))
    assert plan.obstacle_classes[plan.pin_class[("X1", "1")]].values[(a, info["copper"][0])][0] == \
        pytest.approx(2.0 if layer == 0 else 0.2)
    assert plan.net_class["AA"] == plan.net_class["AB"]
