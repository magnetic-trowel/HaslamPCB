# SPDX-License-Identifier: GPL-3.0-or-later
import numpy as np
import pytest
from shapely.geometry import box

from haslam.stage.port_moves import (SiteBank, buck_spectrum, impedances, solve,
                                     resistance, rank_poses)


def example():
    ac, _ = buck_spectrum(1.2, 3., .6, 64)
    z = impedances(180000*np.arange(1, 65), [(.001, 67e-9, None), (.002, 2e-9, 10e-6)])
    return [1.2, 0., 3.], ac[:, 0], z, ac[:, 1:]


def test_parseval_and_fourier_phase():
    ac, tail = buck_spectrum(1.2, 3., .6, 256)
    np.testing.assert_allclose((abs(ac)**2).sum(0)+tail, [3.612-1.44, .03])
    assert tail[0] < .004
    t = (np.arange(100000)+.5)/100000
    wave = .6*(np.where(t < .4, t/.4, (1-t)/.6)-.5)
    direct = np.fft.fft(np.column_stack([(3+wave)*(t < .4), wave]), axis=0)
    # The midpoint samples are offset by half a step from FFT index zero.
    direct[1:17] *= np.exp(-1j*np.pi*np.arange(1, 17)[:, None]/len(t))
    np.testing.assert_allclose(ac[:16], np.sqrt(2)*direct[1:17]/len(t), atol=1e-8)
    with pytest.raises(ValueError):
        buck_spectrum(3., 3., .6, 4)


def test_resonance_not_bounded_by_remote_endpoint():
    dc, pulse, z, _ = example()
    r = np.diag([.001, .001])
    out = solve(r, dc[:2], pulse, z, np.empty((len(pulse), 0)))
    expected = pulse*(z[:, 1]+.001)/(z.sum(1)+.002)
    np.testing.assert_allclose(out.amps[1:, 0], expected)
    assert out.rms(np.eye(2))[0] > np.sqrt(3.612)
    assert out.loss_W == pytest.approx(.001*(abs(out.amps)**2).sum())


def test_derivative_against_direct_kkt():
    r = np.array([[12., 1., -1.], [1., 5., .3], [-1., .3, 4.]])*.001
    d = np.array([[.3, .2, -.2], [.2, .1, .15], [-.2, .15, 0.]])*.001
    args = example()
    result = solve(r, *args)
    dc, pulse, z, fixed = args
    c = np.array([[1., 1., 0.], [0., 0., 1.]])
    for j, v in enumerate(z):
        matrix = np.block([[r + np.diag([*v, 0]), c.T], [c, np.zeros((2, 2))]])
        x = np.linalg.solve(matrix, np.r_[np.zeros(3), pulse[j], fixed[j]])
        np.testing.assert_allclose(x[:3], result.amps[j+1], atol=1e-12)
    eps = 1e-4
    delta = (solve(r+eps*d, *args).loss_W-solve(r-eps*d, *args).loss_W)/(2*eps)
    p = result.predict(r+d, gained_mm2=0., lost_mm2=0., matched=True)
    assert p.delta["loss"] == pytest.approx(delta, abs=1e-10)
    assert abs((result.frozen*d).sum()-delta) > 1e-6
    assert not result.predict(r, gained_mm2=0., lost_mm2=0., matched=False).valid


def test_bad_evidence_and_one_branch():
    with pytest.raises(ValueError):
        impedances([1.], [(-1., 0., None)])
    for r in [np.diag([1., -1., 1.]), np.ones((2, 2)), np.full((3, 3), np.nan)]:
        with pytest.raises(ValueError):
            solve(r, *example())
    a = solve([[.1]], [1.], [1j], [[1.]], np.empty((1, 0)))
    assert a.loss_W == pytest.approx(.2)
    with pytest.raises(ValueError):
        a.rms([[1j]])


def test_overlapping_alternatives_and_live_ranking():
    contact = pytest.importorskip("haslam.stage.contact_sheet")
    pads = [box(.25, .5, 1, 1.5), box(5, .5, 5.75, 1.5)]
    sites = [box(x, .6, x+.8, 1.4) for x in [1.5, 1.7, 3., 4.]]
    d = np.array([[1, -1, 0], [0, -1, 1], [0, 0, 0]])

    def make(p):
        return contact.ContactSheet(box(0, 0, 6, 2), pads+[p], pitch_mm=.2, thickness_mm=.035)

    bank = SiteBank(make(sites[0]), 2, d, specific=5e-5)
    with pytest.raises(ValueError):
        bank.add_mask("bad", box(.5, .5, 1.5, 1.5))
    with pytest.raises(ValueError):
        bank.add_mask("outside", box(2, 1, 3, 3))
    poses, direct = {}, []
    for j, p in enumerate(sites):
        tag = j or (None, 2)
        if j:
            bank.add_mask(j, p)
        poses[j] = [tag]
        ref, _ = resistance(make(p), d, groups=[0, 1, 2], specific=5e-5, leads=0.)
        full = bank.project(tag, exact=True)
        np.testing.assert_allclose(full, ref, atol=1e-11)
        seq = [bank.project(tag, steps=k) for k in range(3)] + [full]
        for x, y in zip(seq, seq[1:]):
            assert np.linalg.eigvalsh(x-y).min() >= -1e-11
        direct.append(solve(ref, *example()).loss_W)
    ranks = rank_poses([bank], poses, 0, [example()], refine=3)
    assert next(iter(ranks)) == int(np.argmin(direct))
    assert not any(x["verified"] for x in ranks.values())
    with pytest.raises(ValueError):
        rank_poses([bank, bank], poses, 0, [example()])


def test_pose_gate_preserves_fill_and_courtyard():
    from types import SimpleNamespace as NS
    from haslam.board.model import Footprint, Pad, Via
    from haslam.stage.port_pose import translations
    pads = [Pad(k, k, "smd", "rect", (.5, .5), x, 0, 0, x+3, 3, ["F.Cu"])
            for k, x in (("1", -.5), ("2", .5))]
    part = Footprint("C", "", "", "c", 3, 3, 0, "F", False, pads=pads,
                     courtyard=[box(-1, -.5, 1, .5)])
    other = Footprint("U", "", "", "u", 3, 5, 0, "F", False,
                      courtyard=[box(-1, -.6, 1, .6)])
    b = NS(footprints=[part, other], outline=[box(0, 0, 8, 8)],
           vias=[Via("v", "1", 2.5, 2, .6, .3, ["F.Cu", "B.Cu"])])
    fills = {"1": {"F.Cu": [box(2, 1, 3, 6)]}, "2": {"F.Cu": [box(3, 1, 4, 6)]}}
    out = translations(b, fills, part, [(0, .5), (0, -1), (0, 1), (1, 0)], permissions={})
    assert not out[0, .5]
    assert "courtyard" in out[0, 1]
    assert "assembly" in out[0, -1]
    assert "not on intact pour" in out[1, 0]
    part.locked = True
    with pytest.raises(ValueError):
        translations(b, fills, part, [(0, 1)], permissions={})


def test_extracted_reciprocity_repeated_grid_and_veto():
    from dataclasses import replace
    from haslam.board.model import Board, Stackup, Pad, Footprint, Track
    from haslam.stage.refill_ports import extract, review
    parts = []
    for name, x in zip("abc", (1., 3., 5.)):
        pad = Pad("1", "n", "smd", "rect", (.5, .5), 0., 0., 0., x, 2., ["F.Cu"], uuid=name)
        parts.append(Footprint(name, "", "", "F"+name, x, 2., 0., "F", False, pads=[pad]))
    b = Board("", 0, footprints=parts, outline=[box(0, 0, 6, 4)],
              stackup=Stackup(["F.Cu", "B.Cu"], [.035, .035], [1.53], [4.2]),
              tracks=[Track("t", "n", "F.Cu", 1., (1., 2.), (5., 2.))])
    pairs = [("a", "c"), ("b", "c")]
    p = extract(b, {}, "n", pairs, pitch=.25)
    rev = extract(b, {}, "n", [("a", "c"), ("c", "b")], pitch=.25)
    assert rev.matrix[0, 1] == pytest.approx(-p.matrix[0, 1])
    assert p.matrix[0, 1] > 0
    with pytest.raises(ValueError):
        extract(b, {}, "n", [("a", "missing")], pitch=.25)
    dc, pulse, z, _ = example()
    cases = {"run": (dc[:2], pulse, z, np.empty((len(pulse), 0)))}
    before = {.25: [p], .125: [replace(p, pitch=.125)]}
    r = review(before, before, cases)
    assert set(r["reasons"]) == {"repeated mesh size", "no consistent gain"}
    assert not r["verified"]
    with pytest.raises(ValueError):
        review(before, {**before, .25: [rev]}, cases)
    after = {k: [replace(v[0], signed=np.ones((2, 1)), limits=np.array([.1]))]
             for k, v in before.items()}
    assert "barrel overload" in review(before, after, cases)["reasons"]


@pytest.mark.parametrize("buck", [True, False])
def test_native_cycle_gradient_and_contact_pixels(buck):
    cs = pytest.importorskip("haslam.stage.cycle_supply")
    contact = pytest.importorskip("haslam.stage.contact_sheet")
    from haslam.stage.port_moves import cycle_response, contact_map
    tags = ["source", "cap", "load"]
    model = contact.ContactSheet(box(0, 0, 8, 2),
                                 [box(x, .5, x+1, 1.5) for x in (.5, 3, 6.5)],
                                 pitch_mm=.25, thickness_mm=.035,
                                 layer="F.Cu", contact_ids=tags)
    d = np.array([[0, 0, 0], [1, 0, -1], [0, 1, -1]])
    settings = dict(groups=[0, 1, 2], leads=0.)
    rho = np.array([1e-4, 5e-5, 1e-4])
    args = dict(winding_A=3., port_A=1.2, ripple_pp_A=.6, frequency_Hz=180000.,
                resistance_ohm=np.diag([0., .001, .002]),
                inductance_H=np.diag([1., 67., 2.])*1e-9, capacitance_F=[10e-6], count=64)

    def point(specific):
        rail, _ = resistance(model, d, specific=specific, **settings)
        table = dict(patterns=[{}]*3, buck=buck, rail="v", ground="g", sections=[],
                     sheets=dict(v=rail, g=np.eye(3)*.001))
        solution = cs._solve(table, **args)
        return rail, cycle_response(solution, 3.)

    rail, out = point(rho)
    maps = contact_map(out, model, d, specific=rho, conductor=rail, **settings)
    if buck:
        dc, pulse, z, fixed = example()
        own = solve(out.matrix[np.ix_([1, 2, 0], [1, 2, 0])], dc, pulse, z, fixed)
        np.testing.assert_allclose(own.amps, out.amps[:, [1, 2, 0]], atol=1e-10)
        np.testing.assert_allclose(own.gradient, out.gradient[np.ix_([1, 2, 0], [1, 2, 0])],
                                   atol=1e-9)
    for j, row in enumerate(maps):
        eps = np.eye(3)[j]*1e-4
        plus = point(rho*np.exp(-eps))[1].loss_W
        minus = point(rho*np.exp(eps))[1].loss_W
        assert row["key"] == tags[j]
        assert row["dW_dlogG"].sum() == pytest.approx((plus-minus)/2e-4, abs=1e-8)


def test_harmonic_heat_and_stage04_headroom():
    contact = pytest.importorskip("haslam.stage.contact_sheet")
    headroom = pytest.importorskip("haslam.stage.heat_headroom").headroom
    from haslam.stage.contact_heat import Land, harmonic_partition
    from haslam.stage.thermal import Scene
    from test_stage_thermal import fixture
    board, plan = fixture()
    plan["injection"] = {}
    board.tracks[0].width = 1.
    scene = Scene(board, {}, plan, pitch=.125, budget=100000)
    labels = ["a", "b"]
    model = contact.ContactSheet(box(2.5, 4.5, 9.5, 5.5),
                                 [box(x-.5, 4.5, x+.5, 5.5) for x in (3, 9)],
                                 pitch_mm=.125, thickness_mm=.035, layer="F.Cu", contact_ids=labels)
    lands = [Land(x, x, x, x, "synthetic") for x in labels]
    d = np.array([[1, -1], [0, 0], [-1, 1]])
    drives = [dict(zip(labels, row)) for row in d]
    settings = dict(specific=5e-5, leads=.001)
    r, _ = resistance(model, d, groups=[0, 1], **settings)
    response = solve(r + np.eye(3)*.01, *example())
    for fraction in (0., .5, 1.):
        q, p = harmonic_partition(scene, response, model, "F.Cu", lands, drives, r,
                                  fraction=fraction, **settings)
        expected = np.linalg.norm(response.amps @ d[:, 0])**2*r[0, 0]
        assert q.sum()+p.sum() == pytest.approx(expected)
        assert headroom(scene, q, p)
    with pytest.raises(ValueError):
        harmonic_partition(scene, response, model, "F.Cu", lands, drives, r*.5,
                           fraction=0., **settings)


def test_refill_review_checks_both_rails_and_remote_nets():
    from haslam.stage.port_pose import refill_review
    a = {"v": {"F.Cu": [box(0, 0, 2, 2)]}, "g": {"B.Cu": [box(3, 0, 4, 1)]}}
    b = {"v": {"F.Cu": [box(0, 0, 1, 2)]}, "g": a["g"], "other": {"F.Cu": [box(1, 0, 2, 2)]}}
    assert not refill_review(a, a)["rebuild"]
    r = refill_review(a, b)
    assert r["rebuild"] and r["removed"][0]["net"] == "v"
    assert r["added"][0]["net"] == "other"
    with pytest.raises(ValueError):
        refill_review({}, b)


def test_supply_adapter_keeps_signs_and_omissions():
    from dataclasses import replace
    from haslam.stage.refill_ports import Ports, supply_table
    p = Ports("v", (("a", "b"), ("c", "b")), ("a", "b", "c"), np.eye(2),
              (("via", "F.Cu", "B.Cu"),), np.array([[1.], [-1.]]), np.array([2.]), 100, .25)
    g = replace(p, net="g", signed=-p.signed)
    t = supply_table(p, g, buck=True, omitted_cell_caps=["missing"], pulse_only=True)
    assert t["sections"][1]["response"] == [0., -1., 1.]
    assert t["omitted_cell_caps"] == ["missing"] and not t["verified"]
    with pytest.raises(ValueError):
        supply_table(p, g, buck=True, omitted_cell_caps=[])
