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


@pytest.mark.parametrize("invalid", [dict(cell="boost"), dict(harmonics=True), dict(source=["a","a"]),
                                     dict(evidence=""), dict(assumptions=""), dict(cases={}),
                                     dict(limits={"ripple": .5}), dict(frequency_Hz=float("nan")),
                                     dict(priority=["peak_ohm"]*2), dict(alternatives={"bad": "file"})])
def test_bad_request(invalid):
    with pytest.raises(ValueError):
        er.validate(request() | invalid)


def test_llm_contract(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2]/"tools/research/llm-design/synth/src"))
    from haslamsynth.haslam_intent import HaslamIntent
    handoff = HaslamIntent(None)
    data = request()
    handoff.stage_electrical(data)
    data["cases"].clear()
    (tmp_path/"a.haslam_intent.json").write_text(json.dumps({"knobs": handoff.knobs}))
    config = er.job(er.read(tmp_path/"a.kicad_pcb"), 7)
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
    picked, d = er.choose(args, modules, r)
    assert picked is modules and d["state"] == "blocked"
    result.update(frontier=["1"], scores={"1":dict.fromkeys(er.METRICS, 1.)},
                  candidates={"1":dict(replays=[dict(audit=dict(board_sha256=sha))])})
    picked, d = er.choose(args, modules, r)
    assert picked[0]["copper"] == [1] and d["state"] == "selected"
    er.confirm(d, {}, args.out, picked)
    assert d["state"] == "recheck_required" and not d["verified"]
