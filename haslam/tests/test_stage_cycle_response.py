# SPDX-License-Identifier: GPL-3.0-or-later
import numpy as np
import pytest

from haslam import materials as mat
from haslam.stage import cycle, cycle_response, operating_cases, thermal
from test_stage_thermal import fixture


def test_same_object_changes_invalidate_grid_and_maps():
    b, p = fixture()
    fills = {}
    mesh = operating_cases.Mesh(b, fills)
    mesh(b, fills, .35, 14500)
    fills["new"] = {}
    with pytest.raises(ValueError, match="refill"):
        mesh(b, fills, .35, 14500)
    fills.clear()
    b.tracks[0].width += .1
    with pytest.raises(ValueError, match="board"):
        mesh(b, fills, .35, 14500)


def paired():
    """Synthetic converter with measured linear maps replaced by one heated site."""
    b, plan = fixture()
    for data in plan["parts"].values():
        data["source"] = "model"
    mesh = operating_cases.Mesh(b, {})
    grid = mesh(b, mesh.fills, .35, 14500)
    model = cycle.Cycle.__new__(cycle.Cycle)
    model.mesh = mesh
    model.options = dict(grid_factory=mesh, pitch=.35, budget=14500, sheet_pitch=.25)
    model.cell = dict(controller="a", inductor="b", switches={"rectifier": None},
                      vin="v", vout="o", gnd="g", **{"class": "buck"})
    model.ports = [dict(net=n, port=dict(w_mm=1., layer="F.Cu")) for n in ("v", "o", "g")]
    model.a, model.b = {}, {}
    q = np.zeros_like(grid.lab, dtype=float)
    q[next(iter(grid.contacts["a"]))] = .1
    model.maps = [q, q, 4*q, q, 4*q]
    model._stamp = model._signature()
    dev = dict(ctrl="a", ind="b", rect=None, edge={}, ron=.03, dcr=.05, alpha=.003, vf=0.)
    op = dict(V_in=5., V_out=3., I=.6, f=1e6, L_ind=22e-6)
    return model, plan, op, dev


def test_changed_port_and_mode_do_not_emit_sensitivities():
    model, p, op, dev = paired()
    def reject(*args):
        pytest.fail("invalid point observed")
    assert model.solve(p, dict(op, I=.01), dev, observe=reject)["state"] == "possible DCM"
    model.ports[0]["port"]["w_mm"] = .8
    with pytest.raises(ValueError, match="terminals"):
        model.solve(p, op, dev, observe=reject)


@pytest.mark.parametrize("ambient,h", [(25., 12.), (50., 8.)])
def test_adjoint_feedback_vs_fresh_balances(ambient, h):
    model, p, op, dev = paired()
    p.update(ambient=ambient, h=h)
    saved = []
    r = model.solve(p, op, dev, tolerance_W=1e-11, observe=lambda *args: saved.append(args))
    (scene, network, derivative), = saved
    response = cycle_response.correction(scene, network, derivative, vin=op["V_in"], ref="a")
    assert response.target_C == pytest.approx(r["packages"]["a"]["junction_C"])
    grid = scene.grid
    cell = np.unravel_index(np.nanargmax(response.extra_sheet_K_mm2), grid.lab.shape)
    y, x = np.unravel_index(np.nanargmax(response.extra_barrel_K), grid.active.shape)
    for sheet in (True, False):
        def trial(eps):
            g = network.g.copy()
            links = []
            if sheet:
                g[cell] += eps*network.g_cu[cell[0]]
            else:
                conductance = mat.K_CU*mat.barrel_area_mm2(.3, mat.VIA_PLATING_MM)*1e-3/grid.board.stackup.gaps[0]
                links.append(((0, y, x), (1, y, x), conductance*eps))

            def adjusted(*args, **kw):
                return thermal.Thermal(*args, links=links, sheet=g, **kw)

            new = model.solve(p, op, dev, network_factory=adjusted, tolerance_W=1e-11)
            fixed = scene.solve_sources(adjusted(grid, grid.board.stackup.gaps, h=h, substrate=grid.active,
                                                 junctions=scene.junctions, sinks=scene.sinks))
            return new["packages"]["a"]["junction_C"] - fixed["packages"]["a"]["junction_C"]

        eps = 1e-6
        observed = (trial(-eps) - trial(eps))/(2*eps)
        expected = (response.extra_sheet_K_mm2[cell]*grid.pitch**2 if sheet
                    else response.extra_barrel_K[y, x])
        assert observed == pytest.approx(expected, rel=1e-3, abs=3e-6)


@pytest.mark.parametrize("ref", ["a", None])
def test_finite_patch_against_network_rebuild(ref):
    model, plan, op, dev = paired()
    saved = []
    result = model.solve(plan, op, dev, tolerance_W=1e-11, observe=lambda *args: saved.append(args))
    (scene, net, derivative), = saved
    response = cycle_response.Finite(scene, net, derivative, vin=op["V_in"])
    grid = scene.grid
    sites = [(1, 14, 8), (1, 14, 9)]
    g = net.g.copy()
    for site in sites:
        g[site] += net.g_cu[site[0]]
    def factory(*args, **kwargs):
        return thermal.Thermal(*args, sheet=g, **kwargs)

    fixed = scene.solve_sources(factory(grid, grid.board.stackup.gaps, h=plan["h"],
                                        substrate=grid.active, junctions=scene.junctions, sinks=scene.sinks))
    balanced = model.solve(plan, op, dev, network_factory=factory, tolerance_W=1e-11)
    def target(row):
        return row["peak_board_C"] if ref is None else row["packages"][ref]["junction_C"]

    est = response.copper(sites, ref=ref)
    assert est["fixed_K"] == pytest.approx(target(result)-target(fixed), abs=1e-7)
    assert est["balanced_K"] == pytest.approx(target(result)-target(balanced), abs=1e-5)
    assert not est["verified"]
    with pytest.raises(ValueError, match="substrate"):
        response.copper([(1, -1, 3)])
    scene.p[0] *= 1.1
    with pytest.raises(ValueError, match="operating point"):
        response.copper(sites)


def test_catch_diode_conduction_interval():
    from types import SimpleNamespace as NS
    from test_stage_cycle import converter
    b, cell = converter("buck")
    cell["switches"].update(low="d", rectifier="d")
    b.footprints.append(NS(uuid="d", ref="d", pads=[NS(number="1", net="sw"), NS(number="2", net="g")]))
    cell["loop"][0] = ("ic", ["1", "3"])
    cell["loop"].append(("d", ["1", "2"]))
    a, b, c = cycle.paths(b, cell)
    mean = cycle.combine(a, b, 2., .5)
    assert mean["d.1"] == 1.5 and mean["d.2"] == -1.5
    assert mean["ic.3"] == .5 and mean["ic.1"] == -.5
    assert sum(c.values()) == 0
