# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
from types import SimpleNamespace as Obj

import numpy as np
import pytest

from haslam.stage import loop_pose as lp


def test_ideal_split_contacts_and_net_mismatch():
    def pad(n, net, uid):
        return Obj(number=n, net=net, uuid=uid)
    c = Obj(ref="C", uuid="c", pads=[pad("1", "P", "1"), pad("2", "N", "2")])
    u = Obj(ref="U", uuid="u", pads=[pad("1", "P", "3"), pad("2", "N", "4"),
                                     pad("2", "N", "5"), pad("3", "N", "6")])
    b = Obj(footprints=[c, u])
    e = Obj(name="C", kind="C", pa="C.1", pb="C.2", par=dict(C=1e-6, ESR=.01, ESL=1e-9))
    cell = dict(loop=[("c", "1"), ("u", "1"), ("u", ["2", "3"]), ("c", "2")], caps=["c"])
    shares = {"U.2": .4, "U.3": .6}
    bank = lp.bank(b, cell, [e], shares)
    assert bank.drives == ({"C.1": 1., "U.1": -1., "U.2": .4, "U.3": .6, "C.2": -1.},)
    with pytest.raises(ValueError):
        lp.bank(b, cell, [e], dict(shares, **{"U.2": .3}))
    u.pads[2].net = "P"
    with pytest.raises(ValueError):
        lp.bank(b, cell, [e], shares)


def test_shared_bank():
    paths = [{"p"+str(i): 1., "n"+str(j): -1.} for j in range(3) for i in range(5)]
    basis, t = lp.drive_basis(paths)
    assert len(basis) == 7
    keys = sorted({key for d in paths for key in d})
    def incidence(src):
        return np.asarray([[row.get(k, 0) for k in keys] for row in src])
    a, b = incidence(paths), incidence(basis)
    z = np.diag(np.arange(1, 9)*(1+2j))
    np.testing.assert_allclose(a@z@a.T, t@(b@z@b.T)@t.T, atol=1e-11)
    with pytest.raises(ValueError):
        lp.drive_basis([{"x": 1}])


def test_lateral_options():
    from haslam.stage.corridor_forces import _options
    args = ({"u": (1, 0, 1)}, {"u": None}, 2)
    regular = list(_options(*args))
    extra = list(_options(*args, slides=[(1, .5), (1, 4)]))
    assert extra == [{"u": (1., .5, 0.)}]+regular
    with pytest.raises(ValueError):
        list(_options(*args, slides=[(0, 1)]))


def test_native_zone_preservation(monkeypatch):
    from pathlib import Path
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2]/"tools/research/elastic"))
    from stage_corridor import pose_text
    src = ('(kicad_pcb\n\t(footprint "X" (uuid "x") (at 1 1))'
           '\n\t(zone (uuid "z") (priority 4))'
           '\n\t(footprint "Y" (uuid "y") (at 1 1))\n)')
    new = src.replace("1 1", "3 3").replace("priority 4", "priority 1")
    assert pose_text(src, new, ["x"]) == src.replace("1 1", "3 3", 1)
    assert pose_text(new, src, ["x", "y"]) == src.replace("priority 4", "priority 1")
    with pytest.raises(ValueError):
        pose_text(src, new, ["unknown"])
    with pytest.raises(ValueError):
        pose_text(src, new.replace('"y"', '"x"'), ["x"])
