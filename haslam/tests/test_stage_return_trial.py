# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
from types import SimpleNamespace as NS

import shapely as sh

from haslam.stage.return_trial import compare, domains, proposal


def test_missing_path_is_not_a_loss_reduction():
    old = dict(nets={"a": dict(loss_w=.1), "b": dict(loss_w=.3)}, fail=["b"])
    new = dict(nets={"a": dict(loss_w=.05), "b": {}}, fail=[])
    result = compare(old, new)
    assert result["missing"] == ["b"]
    assert result["delta_W"] is None
    new["nets"]["b"]["loss_w"] = .2
    assert compare(old, new)["delta_W"] < 0
    new["nets"]["b"]["i_max"] = 1
    assert not compare(old, new)["comparable"]


def test_split_domain_keeps_only_routed_new_pieces():
    ly = "B.Cu"
    name = "haslam-pst:cell:buck:U1:feed:P:B.Cu:spread"
    zone = NS(name=name, net="P", layers=[ly], priority=1, locked=False, outline=sh.box(0, 0, 2, 2))
    b = NS(zones=[zone], tracks=[NS(layer=ly, net="G", start=(3, 1), end=(4, 1), mid=None)], rules=None)
    owned = domains(b)[ly]
    assert owned[0][0] == "cell:buck:U1"
    rows = [(n, ly, [list(sh.box(x, 0, x+2, 2).exterior.coords)], name.replace(":P:", ":"+n+":"), 0, .15)
            for n, x in [("P", 0), ("G", 3), ("G", 7)]]
    result = proposal(b, ly, owned, rows)
    assert sorted(r[0] for r in result) == ["G", "P"]
    assert all(r[4] == 1 for r in result)
    zone.locked = True
    assert not proposal(b, ly, owned, rows)
