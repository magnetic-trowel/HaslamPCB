# SPDX-License-Identifier: GPL-3.0-or-later
import numpy as np
import pytest

from haslam.em.mesh import Layer, Mesh
from haslam.stage import adjoint, loop_matrix


def reference(m, patterns, *, frequency_Hz):
    # Separate scalar solves to exercise the adapter without external peers.
    rows = []
    for drive in patterns:
        band = adjoint.forward(m, drive, frequency_Hz, tol=1e-11)
        rows.append([sum(i*band.phi[band.net.term_node[t]] for t, i in d.items())
                     for d in patterns])
    z = np.array(rows).T
    return z.real, z.imag/(2*np.pi*frequency_Hz)


def extract(*args, **kwargs):
    return loop_matrix.extract(*args, port_rl=reference, **kwargs)


def example():
    m = Mesh.over(0, 0, 6, 2, .25, [Layer("T", .235, .035), Layer("B", 0, .035)])
    for i, name in enumerate(("P", "G")):
        m.rect(i, name, 0, 0, 6, 2)
        for label, x in (("s", .4), ("c", 2.), ("t", 5.6)):
            m.terminal(name+label, i, xy=(x, 1.))
    return m, [(("Ps", "Pt"), ("Gt", "Gs")), (("Pc", "Pt"), ("Gt", "Gc"))]


@pytest.mark.parametrize("hz", [1e5, 1e6, 1e7])
@pytest.mark.parametrize("weights", [(1., -1.), (.6, .4), (1., .7j)])
def test_complete_drive_including_mutual(hz, weights):
    m, paths = example()
    result = extract(m, paths, hz)
    assert result.inductance_H[0, 1] > 0
    drive = {}
    for pair, weight in zip(paths, weights):
        for a, b in pair:
            drive[a] = drive.get(a, 0.) + weight
            drive[b] = drive.get(b, 0.) - weight
    band = adjoint.forward(m, drive, hz, tol=1e-10)
    for key, matrix in (("R", result.resistance_ohm), ("L", result.inductance_H)):
        value = np.vdot(weights, matrix @ weights).real
        assert value == pytest.approx(adjoint.value(band, key), rel=1e-6, abs=1e-19)


def test_polarity_and_validation():
    m, paths = example()
    a = extract(m, paths, 1e6)
    b = extract(m, [paths[0], tuple(pair[::-1] for pair in paths[1])], 1e6)
    assert a.inductance_H[0, 1] == pytest.approx(-b.inductance_H[0, 1], abs=1e-17)
    for invalid in ([], paths*2, [(("Ps", "Gt"), ("Pt", "Gs"))],
                    [(("Ps", "Ps"), ("Gt", "Gs"))], [(("Ps", "absent"), ("Gt", "Gs"))]):
        with pytest.raises(ValueError):
            extract(m, invalid, 1e6)
    m.part("Pt", "Gt", C=1e-6)
    with pytest.raises(ValueError):
        extract(m, paths, 1e6)


def test_supply_mapping_refuses_reversed_return():
    m, paths = example()
    extracted = extract(m, paths, 1e6)
    keys = {k: k for k in m.terminals}
    table = dict(patterns=[None, *paths], pulse_only=True)
    matrix = loop_matrix.supply_H(extracted, table, keys)
    assert np.all(matrix[0] == 0) and np.all(matrix[1:, 1:] == extracted.inductance_H)
    table["patterns"][1] = paths[0][0], paths[0][1][::-1]
    with pytest.raises(ValueError, match="direction"):
        loop_matrix.supply_H(extracted, table, keys)


def three_to_two(drives):
    return drives[:2], [[1, 0], [0, 1], [1, -1]]


def test_dependent_loops_reconstruct_full_transfer():
    m, paths = example()
    paths.append((("Ps", "Pc"), ("Gc", "Gs")))
    full = extract(m, paths, 1e6)
    small = extract(m, paths, 1e6, drive_basis=three_to_two)
    assert small.solved_columns == 2 and full.solved_columns == 3
    np.testing.assert_allclose(full.resistance_ohm, small.resistance_ohm, atol=1e-10)
    np.testing.assert_allclose(full.inductance_H, small.inductance_H, atol=1e-17)


def test_peer_on_dependent_drives():
    peer = pytest.importorskip("haslam.stage.copper_shield")
    m, paths = example()
    paths.append((("Ps", "Pc"), ("Gc", "Gs")))
    a = extract(m, paths, 1e6)
    pose = pytest.importorskip("haslam.stage.loop_pose")
    b = loop_matrix.extract(m, paths, 1e6, port_rl=peer.port_rl, drive_basis=pose.drive_basis)
    assert b.solved_columns == 2
    np.testing.assert_allclose(b.resistance_ohm, a.resistance_ohm, atol=1e-10)
    np.testing.assert_allclose(b.inductance_H, a.inductance_H, atol=1e-17)


@pytest.mark.parametrize("phase", [1, -1, 1j, -.6j])
def test_shared_bank_matches_independent_nodal_solution(phase):
    # Independent series arms for two sources and two sinks.
    paths = tuple((("p"+i, "t"+j), ("r"+j, "g"+i)) for j in "01" for i in "01")
    d = np.array([[1,0,1,0], [0,1,1,0], [1,0,0,1], [0,1,0,1]], float)
    r = np.array([.01, .02, .001, .003])
    l = np.array([2., 1., .4, .8])*1e-9
    f = 1e6
    field = loop_matrix.LoopMatrix(paths, f, (d*r) @ d.T, (d*l) @ d.T, 3)
    loads = np.array([1., phase])
    z = r + 2j*np.pi*f*l
    y = 1/(z[:2]+[.002, .003])
    v = loads.sum()/y.sum()
    case = [(.002, 0., None), (.003, 0., None)]
    result = loop_matrix.simultaneous(field, case, loads)
    np.testing.assert_allclose(result["branch_A"], y*v, atol=1e-13)
    np.testing.assert_allclose(result["sink_V"], v+z[2:]*loads, atol=1e-13)
    assert result["copper_W"] == pytest.approx(r @ abs(np.r_[y*v, loads])**2)
    from dataclasses import replace
    with pytest.raises(ValueError):
        loop_matrix.simultaneous(replace(field, patterns=paths[:2]+paths[2:][::-1]), case, loads)


def test_bad_reduction_refused():
    m, paths = example()
    with pytest.raises(ValueError, match="independent"):
        extract(m, paths, 1e6, drive_basis=lambda d: (d[:1], [[1], [1]]))
