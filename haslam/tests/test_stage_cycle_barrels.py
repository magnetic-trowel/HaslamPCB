# SPDX-License-Identifier: GPL-3.0-or-later
from types import SimpleNamespace as NS

import numpy as np
import pytest
from shapely.geometry import box

from haslam.physics import copper_sheet
from haslam.stage import cycle_barrels as cb


def sheet(hz=0, *, model=False, reverse=False, thickness=.035):
    layers = ["F.Cu", "B.Cu"]
    vias = [NS(net="p", x=x, y=1., size=.65, drill=d, type="through", layers=layers)
            for x, d in ((1., .3), (3.5, .4))]
    pads = [("source", box(.1, .1, .6, 1.9), [layers[0]]),
            ("sink", box(5., .1, 5.9, 1.9), [layers[1]])]
    sign = -1 if reverse else 1
    return copper_sheet.evaluate(
        "p", [], vias, pads, {l: [box(0, 0, 6, 2)] for l in layers},
        dict(source=sign, sink=-sign), dict(zip(layers, [.035, thickness])), 1.6,
        dict.fromkeys(layers, .00001), hz=hz, pitch=.18, z=dict(zip(layers, [0., 1.56])),
        electrical_only=model, section_model=model)


@pytest.mark.parametrize("hz", [0., 400., 180000., 1.1e6, 18e6, 100e6])
def test_reduction_against_full_fem(hz):
    model = sheet(model=True)["section_model"]
    amps = np.array([row[-1] for row in sheet()["dc_sections"]])
    assert amps.sum() == pytest.approx(1.)
    np.testing.assert_allclose(amps, [-row[-1] for row in sheet(reverse=True)["dc_sections"]])
    current, skin = cb.response(model, amps, hz)
    assert skin >= 1 and current.sum() == pytest.approx(1.)
    ref = sheet(hz)
    np.testing.assert_allclose(abs(current), [row[-1] for row in ref["barrel_currents"]], atol=1e-7)
    if hz > 1e6:
        assert not np.allclose(amps, abs(current), atol=1e-7, rtol=1e-7)


def test_mixed_foil_fails_closed():
    with pytest.raises(copper_sheet.Unsupported):
        sheet(model=True, thickness=.07)


@pytest.mark.parametrize("buck", [False, True])
@pytest.mark.parametrize("k", [.01, .4, .95])
def test_ramp_fourier_and_rms(buck, k):
    il, pp = 2., 1.1
    a, b, c = .35, -.7, .8
    u, v = cb.coefficients(il, k, pp, buck, 512)
    t = (np.arange(100000)+.5)/100000
    state = t < k
    i = il + (1 if buck else -1)*pp*np.where(state, t/k-.5, .5-(t-k)/(1-k))
    f = a*i+b*k*il+c*(state*i-k*il)
    for j in (1, 2, 5, 19):
        direct = np.sqrt(2)*np.mean(f*np.exp(-2j*np.pi*j*t))
        assert a*u[j-1]+c*v[j-1] == pytest.approx(direct, abs=1e-8)
    mean, rms, low, high = cb.moments(a,b,c,il,k,pp)
    assert mean == pytest.approx(f.mean())
    assert rms == pytest.approx(np.sqrt(np.mean(f**2)))
    assert low <= f.min() and high >= f.max()
    assert rms**2 - mean**2 >= np.sum(abs(a*u+c*v)**2) - 1e-10


def record(*values):
    return cb.collect([dict(net="p", state="nominal",
                            sections=[(i, 0., "F.Cu", "B.Cu", .3, v) for i,v in enumerate(values)])])


def test_opposite_barrels_and_hidden_overload():
    # Equal and opposite vertical currents, no average current.
    zero = record(0., 0.)
    pulse = record(1., -1.)
    report = cb.evaluate([zero, zero, zero, pulse, pulse], 2., .5, 0.)
    assert report["state"] == "over_limit"
    for row in report["sections"]:
        assert row["mean_A"] == 0.
        assert row["rms_A"] == 1.
        assert row["max_A"] == -row["min_A"] == 1.


def test_discontinuous_coverage_and_absent_transitions():
    zero = record(0., 0.)
    assert cb.evaluate([zero]*4+[record(0.)], 1., .5, .2)["state"] == "unresolved"
    assert cb.evaluate([zero]*4+[record(1., 1.)], 1., .5, .2)["state"] == "unresolved"
    assert cb.evaluate([record()]*5, 1., .5, .2)["state"] == "no_barrels"
    assert cb.evaluate([cb.collect([])]*5, 1., .5, .2)["state"] == "unresolved"


def test_phase_endpoints_recover_moments():
    report = cb.evaluate([record(x) for x in (.3, .5, .8, -.6, -.3)], 2., .4, .6)
    row = report["sections"][0]
    mean = square = 0.
    k = report["port_fraction"]
    for w, (a, b) in zip([1-k, k], [row["port_off_A"], row["port_on_A"]]):
        mean += w*(a+b)/2
        square += w*(a*a+a*b+b*b)/3
    assert row["mean_A"] == pytest.approx(mean)
    assert row["rms_A"]**2 == pytest.approx(square)


def test_parallel_branch_requires_connected_pour_and_free_arm():
    from haslam.stage.cycle_relief import branches
    pad = NS(net="g", layers=["F"], kind="smd", number="1", x=0., y=0.)
    via = NS(net="g", x=2., y=0., drill=.4, size=.8, locked=False)
    arm = NS(net="g", layer="F", start=(2., 0.), end=(0., 0.), locked=False, mid=None, width=.25)
    board = NS(stackup=NS(copper=["F", "B"]), tracks=[arm], vias=[via],
               footprints=[NS(ref="P", pads=[pad])])
    row = dict(net="g", x_mm=2., y_mm=0., drill_mm=.4, utilization=1.1)

    def offers(*polys):
        return list(branches(board, {"g": {"B": polys}}, row, terminal="P.1",
                             layer="F", width_mm=.5, angles=[90], scale=.75))

    assert not offers(box(1, -1, 3, 1), box(-1, 1, 1, 2))
    proposal, = offers(box(-1, -1, 3, 2))
    assert proposal["vias"][0][:3] == ("g", 0., 1.5)
    assert not proposal["verified"] and arm.width == .25
    via.locked = True
    with pytest.raises(ValueError):
        offers(box(-1, -1, 3, 2))


def test_section_power_is_part_of_rail(monkeypatch):
    from haslam.route import critical_recheck
    monkeypatch.setattr(critical_recheck, "RoutedBoard",
                        lambda *a, **kw: NS(z={"F.Cu": 0., "B.Cu": 1.6}))
    board = NS(vias=[NS(uuid="bar", x=0., y=0., net="p")])
    report = cb.evaluate([record(x) for x in (0., 0., 0., 1., 1.)], 2., .5, 0.)
    cb.tag(board, {}, report, {"p": 1.})
    row = report["sections"][0]
    assert row["via_uuid"] == "bar" and row["reference_W"] == row["resistance_ohm"] > 0
    with pytest.raises(ArithmeticError):
        cb.tag(board, {}, report, {"p": 0.})
