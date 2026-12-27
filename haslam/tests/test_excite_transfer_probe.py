# SPDX-License-Identifier: GPL-3.0-or-later
from types import SimpleNamespace as NS

import numpy as np
import pytest

from haslam.excite.decompose import by_net, check_probe, copper_labels


def test_probe_requires_all_sources_and_bands():
    bands = {k: {"net_work_ohm": {}} for k in ("fund", "edge")}
    ob = dict(id="pickup.peak", transfer=bands, scope=dict(source="a", observer="fb"))
    check_probe([ob], ["a"], "fb")
    with pytest.raises(ArithmeticError):
        check_probe([ob], ["a", "b"], "fb")
    with pytest.raises(ArithmeticError):
        check_probe([dict(ob, invalid=True)], ["a"], "fb")
    del bands["edge"]
    with pytest.raises(ArithmeticError):
        check_probe([ob], ["a"], "fb")


def test_reciprocal_partition_includes_sublayers_and_skips_shorted_vias():
    mesh = NS(lab=np.array([[[0, 1]], [[1, 1]]]), nets=["sense", "return"])
    def filament(s, x):
        return dict(s=np.array(s), j=np.zeros(len(s), dtype=int), i=np.array(x))
    top, bottom = (0, 0, 1), (1, 0, 1)
    net = NS(fil={"x": filament([0, 1], [0, 0]), "y": filament([2], [1])},
             layer_of_sub=np.array([0, 0, 1, 1]), node=np.array([[[0, 1]], [[2, 3]]]),
             via_nodes=[[(0, top), (0, top), (1, bottom)]], off={"l": 4})
    ids = copper_labels(mesh, net)
    assert ids.tolist() == [0, 0, 1, 1]
    # No conjugation and no contribution from the fifth (lumped) branch.
    probe = np.array([1j, 1, 2, -1j, 100])
    voltage = np.array([2j, 1j, 1, 1j, 100])
    result = by_net(mesh.nets, ids, probe, voltage)
    assert result == {"sense": [-2., 1.], "return": [3., 0.]}
    assert sum(complex(*value) for value in result.values()) == probe[:4] @ voltage[:4]
    mesh.lab[top] = -1
    with pytest.raises(ArithmeticError):
        copper_labels(mesh, net)


def test_nonfinite_transfer_is_rejected():
    with pytest.raises(ArithmeticError):
        by_net(["n"], np.array([0]), np.ones(1), np.array([np.nan]))


def test_stitch_slope_against_independent_circuit_resolve():
    from haslam.excite.decompose import stitch_gradients
    from haslam.stage.opportunities import stitch_directions
    mesh = NS(layers=[0, 1], nets=["g"], lab=np.zeros((2, 1, 1), int),
              cell=lambda x, y: (0, 0), nx=1, ny=1)
    net = NS(node=np.arange(2).reshape(2, 1, 1), comp=[0, 0], n_br=1)
    system = NS(net=net, free_idx=np.arange(2), kap=2.)
    site = dict(x=.5, y=.5, net="g")
    shunt = np.array([[1., -1.], [-1., 1.]])
    def matrix(f):
        return np.diag([1+.5j*f, 1.5-.1j*f]) + (.8+.4j*f)*shunt
    def band(f):
        inv = np.linalg.inv(matrix(f))
        a, b = [np.r_[0, system.kap*vec] for vec in inv.T]
        rows = stitch_gradients(mesh, system, a, b, [site])
        return dict(f_Hz=f, z=[inv[0, 1].real, inv[0, 1].imag], stitch_gradients=rows)
    def peak(g):
        z, e = [np.linalg.inv(matrix(f) + g*shunt)[0, 1] for f in (1., 3.)]
        return 2/np.pi*abs(z) + abs(e.imag)*1.5/(np.pi*6*.05)
    ob = dict(id="pickup.peak", scope=dict(observer="v", source="s"), values=[peak(0)],
              transfer=dict(fund=band(1.), edge=band(3.)))
    ev = dict(observations=[ob], corners={"s": [dict(I_A=1., I_pk_A=1.5, t_i_s=.05)]}, pitch=.2,
              board="fixture", mesh={"nsub": 2})
    row, = stitch_directions([ev], "s", "v")
    assert row["worst_slope"] == pytest.approx((peak(1e-5)-peak(-1e-5))/2e-5, rel=1e-7)
    with pytest.raises(ValueError):
        stitch_directions([ev, ev], "s", "v")
    with pytest.raises(ValueError):
        stitch_directions([ev, dict(ev, board="other", pitch=.1)], "s", "v")
    net.comp = [0, 1]
    ob["transfer"]["edge"] = band(3.)
    row, = stitch_directions([ev], "s", "v")
    assert row["unresolved"] == [.2] and "worst_slope" not in row
