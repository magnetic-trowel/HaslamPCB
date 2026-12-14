# SPDX-License-Identifier: GPL-3.0-or-later
from copy import deepcopy

import pytest

from haslam.stage import operating_cases as oc


def generated():
    assumed = {"cells.reg.I_out_A": dict(subject="reg", what="I_out_A", value=2., interval=[1., 4.], rail="out",
                                         source="prior", basis="example", fact="cells.reg.I_out_A"),
               "parts.load.I_A_by_rail.out": dict(subject="load", what="I_A_by_rail", rail="out", share_of="out",
                                                  value=2., source="derived", basis="share"),
               "parts.load.I_sustained_A_by_rail.out": dict(subject="load", what="I_sustained_A_by_rail", rail="out",
                                                            share_of="out", value=2., source="derived", basis="share")}
    return dict(cells=dict(reg=dict(I_out_A=2., why="assumed: example"), fixed=dict(I_out_A=7.)),
                parts=dict(load=dict(I_A_by_rail=dict(out=2.), I_sustained_A_by_rail=dict(out=2.)),
                           real=dict(I_A_by_rail=dict(other=7.))),
                provenance=dict(assumed=assumed))


def test_generated_shares_and_explicit_demands():
    facts = generated()
    shadow = deepcopy(facts)
    q = oc.probe(facts, load=1.)
    assert facts == shadow
    assert q["cells"]["reg"]["I_out_A"] == 4.
    assert oc.probe(facts, load=0.)["cells"]["reg"]["I_out_A"] == 1.
    assert oc.probe(facts, load=.5)["cells"]["reg"]["I_out_A"] == pytest.approx(2.)
    assert q["cells"]["fixed"] == facts["cells"]["fixed"]
    assert q["parts"]["real"] == facts["parts"]["real"]
    for k in ("I_A_by_rail", "I_sustained_A_by_rail"):
        assert q["parts"]["load"][k]["out"] == 4.
    facts["nets"] = dict(out=dict(I_A=2.))
    with pytest.raises(ValueError):
        oc.probe(facts, load=.4)


def test_no_generated_evidence_and_stated_thermal():
    facts = dict(cells={}, requirements=dict(thermal=dict(T_amb_C=65., airflow_h_W_m2K=14.)))
    assert oc.probe(facts, hot=True) == facts
    with pytest.raises(ValueError):
        oc.probe(facts, load=.9)
    with pytest.raises(ValueError):
        oc.probe(generated(), load=1.5)


def test_hot_case_takes_the_stated_hot_end_else_the_labelled_prior():
    from haslam.stage.thermal import environment_priors
    prior = environment_priors({})
    q = oc.probe(dict(requirements=dict(thermal=dict(T_amb_C=[-20, 60]))), hot=True)
    spec = q["requirements"]["thermal"]
    assert spec["T_amb_C"] == 60 and spec["airflow_h_W_m2K"] == prior["airflow_h_W_m2K"].lo
    row = q["provenance"]["assumed"]["requirements.thermal.airflow_h_W_m2K"]
    assert row["source"] == "prior" and row["interval"] == [prior["airflow_h_W_m2K"].lo, prior["airflow_h_W_m2K"].hi]
    assert "requirements.thermal.T_amb_C" not in q["provenance"]["assumed"]
    q = oc.probe({}, hot=True)
    assert q["requirements"]["thermal"]["T_amb_C"] == prior["T_amb_C"].hi


def test_external_only():
    facts = generated()
    facts["nets"] = dict(src=dict(V_V=5., range_V=[4.5, 5.5]), out=dict(V_V=3., range_V=[2.9, 3.1]))
    records = dict(reg=dict(in_net="src", out_net="out"), fixed=dict(in_net="out"))
    cases = {n: p for n, _, p in oc.envelope(facts, records)}
    assert cases["src-low"]["nets"]["src"]["V_V"] == 4.5
    assert "out-low" not in cases
    assert cases["nominal"]["nets"]["src"]["V_V"] == 5.


@pytest.mark.parametrize("kind,vi,vo", [("buck", 3, 5), ("boost", 5, 3), ("boost", 5, 5),
                                       ("buck", float("nan"), 3)])
def test_impossible(kind, vi, vo):
    with pytest.raises(ValueError):
        oc.check_point(kind, dict(V_in=vi, V_out=vo, I=1, f=1e6))


def test_cache_lifetime(monkeypatch):
    monkeypatch.setattr(oc.thermal, "Grid", lambda *args: object())
    board, fills = object(), {}
    mesh = oc.Mesh(board, fills)
    grid = mesh(board, fills, .2, 200)
    assert grid is mesh(board, fills, .2, 200)
    assert grid is not mesh(board, fills, .1, 200)
    assert grid is not mesh(board, fills, .2, 400)
    for args in [(object(), fills), (board, {})]:
        with pytest.raises(ValueError):
            mesh(*args, .2, 200)


def test_false_nominal_optimum():
    def candidate(w, margin):
        return dict(nominal=dict(state="estimated", copper_W=w, margin_K=2.),
                    hot=dict(state="estimated", copper_W=w*1.2, margin_K=margin))
    group = dict(a=candidate(.1, -4.), b=candidate(.101, 1.), dominated=candidate(.2, -5.),
                 missing=candidate(.001, 4.), failed=candidate(.001, 5.))
    del group["missing"]["hot"]
    group["failed"]["hot"]["state"] = "nonconverged"
    assert oc.rank(group, ["nominal", "hot"], .02) == dict(nominal="a", robust="b", pareto=["a", "b"])
    assert oc.rank(group, ["nominal", "hot"])["robust"] == "a"


def test_no_thermal_solution():
    assert oc.assess(dict(thermal=dict(state="runaway"))) == dict(state="runaway", margin_K=None)


def test_unsupported_geometry():
    from types import SimpleNamespace
    with pytest.raises(ValueError):
        oc.check_widths(SimpleNamespace(tracks=[]), [dict(port=dict(w_mm=0.))])


def test_conditional_winding():
    op = dict(V_in=10, V_out=5, V=10, D=.5, I=1, f=1e6, L_ind=5e-6)
    result = oc.winding("buck", op, dict(saturation_A=1.1))
    assert result["peak_A"] == pytest.approx(1.25)
    assert result["margins_A"]["saturation_A"] < 0
    assert "rms_A" in result["missing"]
    assert "peak_A" not in oc.winding("buck", dict(op, I=.1))
    assert "peak_A" not in oc.winding("half_bridge", op)


def test_dense_miss():
    ok = dict(state="estimated", copper_W=1., margin_K=2.)
    rows = dict(a=dict(nominal=ok, hot=ok, surprise=dict(ok, margin_K=-.1)))
    result = oc.compare(rows, ["nominal", "hot"], ["surprise"])
    assert result["table"]["a"]["missed_failure"]
    assert result["table"]["a"]["challenge"]["name"] == "surprise"
    assert oc.compare(rows, ["nominal"], ["absent"])["table"]["a"]["missed_failure"] is None


def test_refill_inputs(tmp_path):
    from haslam.stage.interface import InterfaceChecks
    board = tmp_path / "test.kicad_pcb"
    board.write_bytes(b"geometry")
    key = InterfaceChecks._key(board)
    for ext in (".kicad_pro", ".kicad_dru", ".kicad_pcb"):
        board.with_suffix(ext).write_bytes(b"change")
        new = InterfaceChecks._key(board)
        assert key != new
        key = new


def test_terminal_bounds(monkeypatch):
    from haslam.stage import escape
    monkeypatch.setattr(escape, "_current_width", lambda b, a, l: a * .2)
    path = dict(net="rail", state="nominal", rise_K=2.5, load_A=2., max_via_util=.8)
    ports = [dict(net="rail", port=dict(w_mm=.6, layer="F.Cu"))]
    assert oc.terminal_capacity(None, ports, path)["conditional_A"] == pytest.approx(2.5)
    assert oc.terminal_capacity(None, ports, dict(path, state="unresolved")) is None


def test_matched_experiment():
    record = dict(board_sha256="digest", fine=True, cases=[["nominal", "required", {}]], records={},
                  candidates=[dict(cells=["a"], rejected="open", rows={})])
    assert oc.compare_envelopes({"x": record})[0]["screen"]["robust"] is None
    with pytest.raises(ValueError):
        oc.compare_envelopes({"x": record, "y": dict(record, fine=False)})
