# SPDX-License-Identifier: GPL-3.0-or-later
from types import SimpleNamespace as Obj

import numpy as np
import pytest

from haslam.stage import loop_pose as lp


def test_series_and_independent_esr():
    hz = [1e6, 2e6]
    w = 2*np.pi*np.asarray(hz)
    copper = (.002+1j*w*1e-9)[:, None, None]
    parts = (.01+1j*w*2e-9+1/(1j*w*1e-6))[:, None]
    r = lp.response(copper, parts, hz)
    assert np.allclose(r["amps"], 1.)
    assert np.allclose(r["impedance"], copper[:, 0, 0]+parts[:, 0])
    np.testing.assert_allclose(r["copper_H"], 1e-9, atol=1e-18)
    assert np.allclose(r["copper_ohm"], .002)
    assert np.allclose(r["esr_ohm"], .01)


def test_mutual_and_resonance():
    z = np.array([[[.01+.03j, .005+.01j], [.005+.01j, .01+.03j]]])
    r = lp.response(z, [[.01-.02j, .01-.02j]], [1e6])
    assert np.allclose(r["amps"], .5)
    assert np.allclose(r["impedance"], .0125+.01j)
    # Two reactive branches can circulate more current than the total drive.
    r = lp.response(z, [[.001-.2j, .001+.16j]], [1e6])
    assert abs(r["amps"]).min() > 1.
    assert np.allclose(r["amps"].sum(), 1)
    assert np.allclose(r["impedance"].real, r["copper_ohm"]+r["esr_ohm"])


@pytest.mark.parametrize("z", [[[1, .5], [0, 1]], [[1, 2], [2, 1]],
                               [[1, 0], [0, -1j]], [[1, 0], [0, np.nan]]])
def test_invalid_basis(z):
    with pytest.raises(ValueError):
        lp.response([z], [[.1, .1]], [1e5])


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


def test_guard():
    def pair(key, a, b):
        return key, {.1: {"a": {"L": a}}, .2: {"a": {"L": b}}}
    rows = {"base": pair(1, 4, 4), "good": pair(1, 2, 2.5), "bad": pair(1, 5, 5),
            "noise": pair(1, 3, 5), "swap": pair(2, 2, 2)}
    review = lp.guard({"switch": rows.get}, ["L"])
    assert review("base", "good", {}) is None
    assert review("base", "noise", {}) == "loop unresolved"
    assert review("base", "bad", {}) == "loop regression"
    assert review("base", "swap", {}) == "changed loop basis"


def test_harmonic_accounting():
    b = lp.Bank(("C",), (), ((1e-6, .01, 1e-9),), ())
    def impedance(hz, parts):
        assert parts == [(.01, 1e-9, .5e-6)]
        return np.full((len(hz), 1), .01)
    r = lp.spectrum(b, [[[.002]], [[.003]]], [1e5, 2e5], [[.5]],
                    impedances=impedance, pulse=[3, 4j])[(.5,)]
    assert r["copper_W"] == pytest.approx(.066)
    assert r["esr_W"] == pytest.approx(.25)
    assert r["peak_cap_rms_A"] == pytest.approx(5.)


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


def test_joint_contacts(monkeypatch):
    one = lp.Bank(("one",), ({"a": 1, "b": -1, "idle": 0},), (), ())
    two = lp.Bank(("two",), ({"a": -1, "b": 1},), (), ())

    def extract(path, board, fills, drives, frequencies, *, pitch, contacts):
        assert len(drives) == 1
        assert contacts == {"a", "b", "idle", "fixed"}
        yield 1e6, np.array([[1+2j]])

    monkeypatch.setattr(lp, "extract", extract)
    (_, results), = lp.joint_fields(None, None, {}, [one, two], [1e6], pitch=.2, contacts=["fixed"])
    np.testing.assert_allclose(results, [[[1+2j]], [[1+2j]]])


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
