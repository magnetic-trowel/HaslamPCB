# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Pair-dependent custom rules survive compression into routing classes."""
from itertools import combinations

import critical_fixtures as F
from haslam.board.kicad_file import load
from haslam.route import constraints as C, specctra as S, translate


def _case(tmp_path, condition, nets=("AUX", "BIAS", "Sense1", "Sense2", "SW", "Gate")):
    path = F.write_board(tmp_path)
    path.with_suffix(".kicad_dru").write_text(
        f'(version 1)\n(rule "spacing" (condition "{condition}") '
        '(constraint clearance (min 0.6mm)))\n')
    info = F.synth_info(load(path))
    info["nets"] = {n: dict(code=i, netclass="Default") for i, n in enumerate(nets, 1)}
    info["pads"] = []
    info["zones"] = []
    plan = C.plan(info, path)
    assert not plan.rule_board.dru_rejected
    for a, b in combinations(nets, 2):
        x, y = sorted((plan.net_class[a], plan.net_class[b]))
        for layer in plan.copper:
            r = C.pair_clearances(info, plan.rule_board, a, b, layer, .25, .25, (.6, .3), (.6, .3))
            assert plan.matrix[x, y, layer] == (r["ww"], max(r["wv"], r["vw"]), r["vv"])
    return info, plan


def test_pair_rule_preserved_in_dsn(tmp_path):
    info, plan = _case(tmp_path, "(A.NetName == 'Sense*' && B.NetName == 'SW') || "
                       "(B.NetName == 'Sense*' && A.NetName == 'SW')")
    classes = plan.net_class
    assert classes['Sense1'] == classes['Sense2']
    assert classes['AUX'] == classes['BIAS'] == classes['Gate']
    tree = S.parse("(pcb test (resolution um 10) (structure (layer F.Cu (type signal)) "
                   "(layer B.Cu (type signal))) (library) (network))")
    translate.apply(tree, plan, info)
    network = S.find(S.parse(S.dumps(tree)), "network")
    row = next(c for c in S.findall(network, "class_class")
               if set(S.find(c, "classes")[1:]) == {classes["Sense1"], classes["SW"]})
    assert [float(c[1]) for c in S.findall(S.find(row, "rule"), "clearance")] == [600] * 3


def test_layer_and_type_guards_do_not_hide_net_predicates(tmp_path):
    _, plan = _case(tmp_path, "(A.NetName == 'Gate' && A.Layer == 'B.Cu') && "
                    "(B.Type == 'Via' && B.NetName == 'SW')")
    x, y = sorted(plan.net_class[n] for n in ("Gate", "SW"))
    assert plan.matrix[x, y, "B.Cu"] == (.2, .6, .6)
    assert plan.matrix[x, y, "F.Cu"] == (.2, .2, .2)


def test_grouped_selectors_keep_shared_classes(tmp_path):
    _, plan = _case(tmp_path, "(A.NetName == 'Gate' || A.NetName == 'SW') && "
                    "(B.NetName == 'Sense1' || B.NetName == 'Sense2')")
    assert len(plan.classes) == 3
    assert plan.net_class["Gate"] == plan.net_class["SW"]
    assert plan.net_class["Sense1"] == plan.net_class["Sense2"]


def test_distinct_identity_keeps_peers_and_singleton_rules(tmp_path):
    info, plan = _case(tmp_path, "A.Net != B.Net")
    assert len(plan.classes) == 1
    assert C.pair_clearances(info, plan.rule_board, "SW", "SW", "F.Cu")["ww"] == .2
    _, plan = _case(tmp_path, "(B.NetName != A.NetName) && "
                   "(A.NetName == 'SW' || B.NetName == 'SW')")
    assert len(plan.classes) == 2
    k = plan.net_class["SW"]
    assert plan.classes[k].nets == ["SW"]
    assert (k, k, "F.Cu") not in plan.matrix
    _, plan = _case(tmp_path, "B.Net == A.Net", ("1",))
    assert len(plan.classes) == 1 and not plan.matrix


def test_case_alias_and_pattern_names_are_not_identity(tmp_path):
    for names in (("sense", "SENSE", "x"), ("sense", "s*", "x")):
        _, plan = _case(tmp_path, "A.NetName == B.NetName", names)
        assert len(plan.classes) == 3
