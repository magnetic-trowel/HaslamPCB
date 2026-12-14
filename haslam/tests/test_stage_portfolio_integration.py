# SPDX-License-Identifier: GPL-3.0-or-later
import hashlib
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from haslam.elastic import __main__ as cli, stages
from haslam.stage import electrical_request as er, hosted


def request():
    return dict(cell="cell:buck:U1", frequency_Hz=500000, source=["J1.1", "J1.2"],
                load=["J2.1", "J2.2"], limits={"edge_ripple_V": .08}, assumptions=["ESL estimated"],
                evidence="Example", cases={"rated": dict(source_ohm=.01, source_H=1e-8, cap_scale={"C1": .6})})


def test_default_and_rollback(monkeypatch):
    monkeypatch.setenv("HASLAM_STAGE_LAUNCH", "old")
    monkeypatch.setattr(cli, "_run", lambda a: (a.stage_portfolio, os.getenv("HASLAM_STAGE_LAUNCH")))
    assert cli.main(["in", "out"]) == (True, "1")
    assert cli.main(["in", "out", "--legacy-stages"]) == (False, "old")
    assert os.getenv("HASLAM_STAGE_LAUNCH") == "old"


PLAN = dict(shares={}, split={}, harmonics=40, band=[5e5, 2e7], start_mm=.3, export_pitches=[.3, .15],
            export_cells=1000)


@pytest.mark.parametrize("invalid, field", [
    (dict(cell="boost"), "cell"), (dict(source=["a","a"]), "source"), (dict(evidence=""), "evidence"),
    (dict(assumptions=""), "assumptions"), (dict(cases={}), "cases"), (dict(limits={"ripple": .5}), "limits"),
    (dict(frequency_Hz=float("nan")), "frequency_Hz"), (dict(harmonics=128), "harmonics"),
    (dict(priority=["peak_ohm"]), "priority"), (dict(split={}), "split"), (dict(shares={}), "shares"),
    (dict(cases={"rated": dict(source_ohm=.01, source_H=1e-8, cap_scale={"C1": 0})}), "cases.rated.cap_scale.C1"),
    (dict(cases={"rated": dict(source_ohm=.01, source_H=1e-8, cap_scale={"C1": .6}, note="x")}), "note")])
def test_bad_request_names_the_field(invalid, field):
    with pytest.raises(ValueError, match=field.replace(".", r"\.")):
        er.validate(request() | invalid)


def test_case_citation_and_no_limits_are_accepted():
    r = request()
    del r["limits"]
    r["cases"]["rated"]["why"] = "X7R bias curve, datasheet fig. 3"
    er.validate(r)
    assert er.job(r, 1, PLAN)["limits"] == {}


def test_pick_is_least_loss_among_eligible_survivors():
    scores = {k: dict.fromkeys(er.METRICS, 1.) for k in "012"}
    scores["0"].update(export_conversion_loss_W=1.2, ac_parts_W=.01, edge_ripple_V=.01)
    scores["1"].update(export_conversion_loss_W=1.0, ac_parts_W=.05)
    scores["2"].update(export_conversion_loss_W=.5, ac_parts_W=.01)
    assert er.pick(dict(frontier=["0", "1"], scores=scores)) == "1"   # "2" is gated out of the frontier


def test_job_settings_come_from_the_engine_plan():
    config = er.job(request(), 3, PLAN)
    assert config["extraction"]["pitches"] == [.3, .15] and config["extraction"]["band"] == [5e5, 2e7]
    assert config["cases"]["rated"]["harmonics"] == 40 and len(config["cases"]["rated"]["grid_Hz"]) == 40
    assert config["objectives"] == list(er.METRICS) and config["export"]["budget"] == 1000


def test_contact_shares_follow_land_area(monkeypatch):
    from types import SimpleNamespace as NS
    from haslam.stage import cycle
    pad = lambda n, u, w: NS(number=n, uuid=u, w=w, net="SW")
    u1 = NS(uuid="u", ref="U1", pads=[pad("5", "a", 1.), pad("6", "b", 3.), pad("9", "c", 2.), pad("9", "d", 6.)])
    board = NS(footprints=[u1])
    monkeypatch.setattr(er, "_area", lambda p: p.w)
    monkeypatch.setattr(cycle, "paths", lambda b, c: ({"U1.9": 1.}, {}, {}))
    shares, split = er.contact_shares(board, dict(loop=[("u", ["5", "6"]), ("u", "9")]))
    assert shares == {"U1.5": .25, "U1.6": .75}
    assert split == {"U1.9": {"c": .25, "d": .75}}


def test_llm_contract(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2]/"tools/research/llm-design/synth/src"))
    from haslamsynth.haslam_intent import HaslamIntent
    handoff = HaslamIntent(None)
    data = request()
    handoff.stage_electrical(data)
    data["cases"].clear()
    (tmp_path/"a.haslam_intent.json").write_text(json.dumps({"knobs": handoff.knobs}))
    config = er.job(er.read(tmp_path/"a.kicad_pcb"), 7, PLAN)
    assert config["seeds"] == [7] and config["cases"]["rated"]["scales"] == {"C1": .6}
    assert config["cases"]["rated"]["resolve_edges"]


def test_complete_record_and_dedup(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2]/"tools/research/elastic"))
    from stage_portfolio import attach
    m = dict(name="X", cells=["x"], parts={"q":[]}, interface_complete=True, verification="isolated_refill",
             lanes=[], vias=[], zone_objects=[], copper=[], ports=[1], thermal={"state":"estimated"},
             path_screen={"state":"estimated"})
    primary = dict(m, alternatives=[dict(ports=[2])], stale=True)
    assert attach(primary, [(dict(m, ports=[k]),"path") for k in (1,2,3,3)]) == [2]
    assert stages.variant(primary, 1)["ports"] == [2]
    assert "stale" not in stages.variant(primary, 2)
    primary["alternatives"][-1]["parts"] = {}
    with pytest.raises(ValueError):
        stages.variant(primary, 2)


def test_decision_and_output_binding(monkeypatch, tmp_path):
    facts = dict(V_in_V=12, V_out_V=5, I_out_A=1, f_sw_Hz=500000)
    (tmp_path/"input.haslam_intent.json").write_text(json.dumps({"facts":{"cells":{"cell:buck:U1":facts}}}))
    args = SimpleNamespace(board=tmp_path/"input.kicad_pcb", out=tmp_path/"out", stage_pick=True, no_physics=False,
                           no_judge=False, optimization=None, ground="auto", finish="negotiate", seed=1)
    args.out.write_bytes(b"changed")
    sha = hashlib.sha256(b"original").hexdigest()
    r = request()
    m = dict(name="stage", anchor={}, parts={}, ports=[], lanes=[], vias=[], copper=[], zone_objects=[],
             interface_complete=True, cells=[r["cell"]], alternatives=[dict(copper=[1])])
    modules = [m]
    result = dict(frontier=[], diagnostic=["0"], failures={}, blocked={"0":["unknown"]})
    monkeypatch.setattr(hosted, "compare", lambda *a:result)
    monkeypatch.setattr(er, "resolve", lambda *a: dict(PLAN, notes=[]))
    picked, d = er.choose(args, modules, r)
    assert picked is modules and d["state"] == "blocked"
    result.update(frontier=["1"], scores={"1":dict.fromkeys(er.METRICS, 1.)},
                  candidates={"1":dict(replays=[dict(audit=dict(board_sha256=sha))])})
    picked, d = er.choose(args, modules, r)
    assert picked[0]["copper"] == [1] and d["state"] == "selected"
    er.confirm(d, {}, args.out, picked)
    assert d["state"] == "recheck_required" and not d["verified"]
