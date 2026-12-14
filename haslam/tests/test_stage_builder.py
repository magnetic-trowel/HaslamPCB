# SPDX-License-Identifier: GPL-3.0-or-later
from dataclasses import dataclass
import json
from types import SimpleNamespace

import numpy as np
import pytest
from haslam.stage import builder as b


def test_proposals():
    def broken():
        yield 1
        raise ValueError("unknown contacts")
    a, c, issue, d = b.interleave([broken, lambda: [2, 3]])
    assert (a, c, d) == (1, 2, 3)
    assert issue[0] == "planning" and "contacts" in issue[-1]["failure"]


def test_record_without_mutating_retries():
    @dataclass
    class Pose:
        x: float
    edits = (("pose", ("rail",), 1., dict(proposal=Pose(1.25))),)
    assert json.loads(json.dumps(b.record_edits(edits)))[0][-1]["proposal"]["x"] == 1.25
    assert isinstance(edits[0][-1]["proposal"], Pose)


def test_coincident_modes_do_not_clip_peak():
    # Independent polynomial stationary points in x = (omega / 1e6)^2.
    from numpy.polynomial import Polynomial as P
    x = P([0, 1])
    a, h, r, l, c = .02, .020, .00374141, .00103865, 5.
    num = (a*a+x*h*h)*(x*r*r+(x*l-1/c)**2)
    den = x*(a+r)**2+(x*(l+h)-1/c)**2
    roots = (num.deriv()*den-num*den.deriv()).roots()
    grid = np.geomspace(5e4, 5e6, 17)
    points = [(2*np.pi*f/1e6)**2 for f in grid]
    points.extend(t.real for t in roots if t.imag == 0 and points[0] < t.real < points[16])
    expected = max(np.sqrt(num(t)/den(t)) for t in points)
    z = np.zeros((2, 2))
    peak, freq = b.band_peak(z, z, [(a, h*1e-6, None), (r, l*1e-6, c*1e-6)], grid)
    assert peak == pytest.approx(expected, rel=1e-10)
    assert grid[0] < freq < grid[-1]


def test_coupled_ripple_and_peak():
    args = dict(series=[(.02, 5e-9, None), (.004, 1e-9, 1e-6), (.005, 1e-9, 2e-6)],
                grid=np.geomspace(1e4, 5e6, 33), buck=True, edge_s=5e-9,
                winding_A=1., port_A=.5, ripple_pp_A=.2, frequency_Hz=5e5)
    r = .001*np.eye(2)
    a, c = [b.operating_case(r, 1e-9*np.array([[1., k], [k, 1.]]), **args) for k in (0., .65)]
    assert a["vpp_V"] > a["vpp_lower_V"] > 0
    for metric in ("vpp_V", "peak_ohm"):
        assert not np.isclose(a[metric], c[metric])


def sample(x=0.):
    return {p: {"case": dict.fromkeys(b.METRICS, 1.) | dict(vpp_lower_V=1., vpp_V=1.+x)}
            for p in (.2, .1)}


def test_resolution_and_bounds():
    allowances = dict.fromkeys(b.METRICS, 0.)
    assert b.comparison(sample(), sample(), allowances)["rejection"] is None
    assert b.comparison(sample(), sample(.01), allowances)["rejection"]
    assert b.comparison(sample(.01), sample(), allowances)["rejection"]
    with pytest.raises(ValueError):
        b.comparison(sample(), sample(), {})


def test_guard_identity_and_cache(tmp_path, monkeypatch):
    calls = []
    def run(path):
        calls.append(path)
        return path.read_text(), sample()
    monkeypatch.setattr(b, "evaluate_bank", run)
    check = b.electrical_guard({"x": {}}, dict.fromkeys(b.METRICS, 0.))
    a, c = tmp_path/"a", tmp_path/"c"
    for path in (a, c):
        path.write_text("first")
    assert check(a, c, {}) is None
    c.write_text("changed")
    assert check(a, c, {}) == "changed loop identity"
    assert len(calls) == 3


@pytest.mark.parametrize("host,rise,chosen", [(False, 5., False), (True, 11., False), (True, 5., True)])
def test_roll_back(tmp_path, monkeypatch, host, rise, chosen):
    from pathlib import Path
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2]/"tools"/"research"/"elastic"))
    import stage_builder as sb
    monkeypatch.setattr(sb, "pad_currents", lambda *_: {})
    check = dict(coupled={"x": {}}, fine_after=dict(peak_rise_K=rise))
    row = dict(step=1, incumbent=1, rejection=None, checks=[check], host=dict(retained=True))
    trial = dict(feedback=dict(steps=[row]), thermal=dict(peak_rise_K=5.))
    monkeypatch.setattr(sb, "refine", lambda *a, **k: (trial, "trial"))
    pair = dict(cells=["x"]), "parent"
    selected, report = sb.build_stage(pair, None, None, [dict(id="x")], None, tmp_path/"out", 2,
        config=SimpleNamespace(exact_terminals=True), scenarios={"x": dict(cell="x")},
        allowances=dict.fromkeys(b.METRICS, 0.), max_rise_K=10., host_check=object() if host else None)
    assert report["selected"] == chosen == (selected[1] == "trial")
    assert not report["verified"]


def test_shared_bank_reconstructs_physical_loops(monkeypatch):
    from haslam.stage import copper_shield, loop_pose
    def field(mesh, drives, frequency_Hz):
        assert len(drives) == 3
        a = np.array([[d.get(k, 0.) for k in "abcd"] for d in drives])
        return a @ a.T * .001, a @ a.T * 1e-9
    monkeypatch.setattr(copper_shield, "port_rl", field)
    def bank(sink):
        return loop_pose.Bank(("a", "b"), tuple({x: 1., sink: -1.} for x in "ab"),
                              ((1e-6, .01, 1e-9),)*2, ())
    f = b.shared_field(None, [bank("c"), bank("d")], 1e6)
    series = [(.01, 1e-9, 1e-6)]*2
    report = b.phase_envelope(f, series, [1., 1.])
    np.testing.assert_allclose(report["worst_A"], [1., 1.])
    np.testing.assert_allclose(report["independent_A"], np.sqrt(.5))
    with pytest.raises(ValueError):
        b.shared_field(None, [bank("c"), bank("c")], 1e6)
    with pytest.raises(ValueError):
        b.phase_envelope(f, series, [-1., 1.])


def test_missing_thermal_preserves_original(tmp_path, monkeypatch):
    from pathlib import Path
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2]/"tools"/"research"/"elastic"))
    import stage_builder as sb
    def unavailable(*a, **k):
        raise ValueError("missing thermal evidence")
    monkeypatch.setattr(sb, "refine", unavailable)
    monkeypatch.setattr(sb, "pad_currents", lambda *_: {})
    parent = dict(cells=["a"]), "original"
    out, report = sb.build_stage(parent, None, None, [dict(id="a")], None, tmp_path/"new", 3,
        config=SimpleNamespace(exact_terminals=True), scenarios={"x": dict(cell="a")},
        allowances=dict.fromkeys(b.METRICS, 0.), max_rise_K=10.)
    assert out is parent and "missing thermal" in report["reasons"][0]


def test_host_replay_requires_exact_retention_and_all_loads():
    module = dict(name="test", cells=["a"], parts=["x"], ports=[])
    final = dict(status="connected_after_refill", unauthorized_vias=[],
                 stages=[dict(stage="test", unknown_current=[])])
    report = dict(final=dict(failed=False), placement_violations=[],
                  judge=dict(unconnected=0, invalid=0, counts={}),
                  stages=dict(placed=[module.copy()], final=final))
    row = dict(hazards=0, loop_W=.1, screens=[dict(state="nominal", over_limit=False, loss_W=.01)],
               heat=[dict(state="estimated", excess_K=0., outside_class_limits=False, peak_rise_K=5.)])
    cases = {"light": row}
    run = b.host_replay(lambda _: (report, cases), ["light", "full"])
    log = {}
    assert run((module, None), log) and not log["retained"]
    cases["full"] = row
    assert run((module, None), log) is None and log["retained"]
    row["heat"][0]["excess_K"] = .1
    assert run((module, None), log) and not log["retained"]
    report["stages"]["placed"][0]["variant"] = 1
    with pytest.raises(ValueError):
        run((module, None), log)
