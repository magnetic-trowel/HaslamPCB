# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""pipeline.py's stage helpers on inputs shaped like the dcdc-50v-buck and doorman-bus-gw runs (2026-12-05);
no KiCad, no haslam evaluation."""
import argparse
import importlib.util
import json
import os
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).parents[1] / "scripts"


def _load(name):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


P = _load("pipeline")


def test_converter_fixture_preserves_passive_and_single_channel_roles(tmp_path, monkeypatch):
    source = SCRIPTS.parents[2] / "converter" / "fixture19b.py"
    spec = importlib.util.spec_from_file_location("fixture19b", source)
    fixture = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fixture)
    roles = {"U1": ["GND", "VIN", "SW", "OUT"], "C1": ["VIN", "GND"],
             "C2": ["OUT", "GND"], "L1": ["SW", "OUT"]}
    parts = {k: dict(ref=k[0] + "30" + k[1], value="bench-" + k,
                     pads=[dict(number=str(i), net=n) for i, n in enumerate(nets, 1)])
             for k, nets in roles.items()}
    path = tmp_path / "recipe.json"
    path.write_text(json.dumps(dict(schema="haslam.converter/1", source="fixture",
                                    parts=parts, clock_MHz=1.5,
                                    profile=dict(vin_V=[2, 4.3], vout_V=1.8,
                                                 loads=[dict(mA=50, fraction=1)]))))
    monkeypatch.setenv("HASLAM_POWER_RECIPE", str(path))
    design = fixture.build()
    assert design.board_spec.fab == "jlc-2layer-1oz"
    assert any(z["net"] == "GND" and z["layer"] == "B.Cu" for z in design.board_spec.zones)
    by_ref = {p.ref: p for p in design.all_parts()}
    assert by_ref["C301"].defn.category == "capacitor_ceramic"
    assert by_ref["L301"].defn.category == "inductor"
    assert [p.name for p in by_ref["U301"].pins][-2:] == ["SW", "SENSE"]
    assert set(design.haslam.cells) == {"cell:buck:U301"}
    assert set(design.haslam.document()[0]["facts"]["cells"]) == {"cell:buck:U301"}
    pin = fixture.PinDef
    for name in ("SW1", "SWB"):
        monkeypatch.setattr(fixture, "PinDef", lambda num, label: pin(num, name if label == "SW" else label))
        channel = fixture.build()
        assert set(channel.haslam.cells) == {"cell:buck:U301"}
        assert set(channel.haslam.document()[0]["facts"]["cells"]) == {"cell:buck:U301:" + name[-1]}


def test_only_width_blocked_ground_can_retry_and_stale_child_cannot_pass(tmp_path,monkeypatch):
    c=argparse.Namespace(slug="demo",out=tmp_path/"out")
    run=tmp_path/"layout/s9"
    child=tmp_path/"recovery/s9"
    (run/"eval").mkdir(parents=True)
    (child/"eval").mkdir(parents=True)
    pcb=child/"demo.kicad_pcb"
    pcb.write_text("refilled")
    (run/"eval/modules.json").write_text(json.dumps(dict(cells=[dict(used=True,nets=dict(gnd="REF"))])))
    width=run/"eval/width.json"
    width.write_text(json.dumps(dict(fail=["REF"])))
    monkeypatch.setattr(P,"_gates",lambda p:dict(width=(p==child,"checked"),drc=(True,"ok")))
    def search(*args,**kwargs):
        assert kwargs["recover"]
        (tmp_path/"recovery.json").write_text(json.dumps(dict(accepted=str(child),output=P.digest(pcb))))
        return tmp_path,None,0,""
    monkeypatch.setattr(P,"_run_population",search)
    assert P._return_candidate(c,run,True)==child
    assert P._return_candidate(c,run,False)==child
    (child/"demo.kicad_dru").write_text("changed clearance")
    assert P._return_candidate(c,run,False)==run
    width.write_text(json.dumps(dict(fail=["BAT+"])))
    assert P._return_candidate(c,run,True)==run


# ---------------------------------------------------------------------------------------------------------- size
def test_size_options_pass_through_and_required_outline(tmp_path):
    bj = tmp_path / "board.json"
    bj.write_text(json.dumps({"outline": [50.0, 35.0], "outline_required": "REQ-4: the enclosure"}))
    req = P.required_outline(bj)
    assert req == [50.0, 35.0]
    a = argparse.Namespace(attempts=1, time=900, start_density=0.35, max_density=0.55, shrink=None,
                           local_retries=None, no_local=False)
    args = P.size_args(a, req)
    assert args == ["--max-attempts", "1", "--time", "900", "--start-density", "0.35", "--max-density", "0.55",
                    "--outline", "50", "35"]
    bj.write_text(json.dumps({"outline": [50, 35]}))
    assert P.required_outline(bj) is None
    bj.write_text(json.dumps({"outline": [50, 35], "outline_required": False}))
    assert P.required_outline(bj) is None
    a.no_local, a.start_density, a.max_density = True, None, None
    assert P.size_args(a) == ["--max-attempts", "1", "--time", "900", "--no-local"]


def test_size_detail_names_local_errors_and_unfinished_search():
    st = dict(attempts=[{}, {}, {}], best=[70, 72], best_class="local", best_pass=[83, 86], finished=True,
              best_local=["starved_thermal: Pad 2 [GND] of U3 on F.Cu"])
    ok, d = P.size_detail(st)
    assert ok and "best [70, 72] (failed only locally there: starved_thermal" in d and "3 attempt(s)" in d
    ok, d = P.size_detail(dict(st, best_class="pass", best=[76, 79], finished=False))
    assert ok and "smallest outline that passed every gate: [83, 86]" in d and "run `size` again" in d
    ok, d = P.size_detail(dict(attempts=[{}], best=None, finished=True, stop="the required outline failed"),
                          [50, 35])
    assert not ok and d.startswith("required outline 50 x 35 mm") and "stopped: the required outline failed" in d


def test_shrink_hint_from_the_doorman_extent():
    ext = {"edge": [-0.05, -0.05, 83.05, 86.05], "parts": [-0.195, -0.045, 66.925, 85.945]}   # its seed s2
    h = P.shrink_hint(ext)
    assert "could shrink to about 70 x 86 mm" in h and "-17% area" in h
    tight = {"edge": [-0.05, -0.05, 50.05, 35.05], "parts": [-0.29, -0.3, 50.29, 35.3]}       # dcdc: no slack
    assert P.shrink_hint(tight) is None and P.shrink_hint(None) is None


# ------------------------------------------------------------------------------------------------------- physics
def _status(value, margin, hard=0.0096):
    return dict(complete=True, tiers=dict(hard=hard, limit=0.0, cost=61.25), currency="mW_eq", terms=[
        dict(id="T-TJ-U1", tier="hard", obs="temp.junction", where={"part": "U1"}, matched=1, value=value,
             limit="max 150 C", met=False, margin=margin, dominant="junction temperature of U1", hard=hard),
        dict(id="T-OS-U1", tier="hard", obs="overshoot.peak", matched=1, value="3.773 V", limit="max 34.5 V",
             met=True, margin="30.73 V", hard=0.0)])


def test_physics_names_each_failing_term():
    ok, why, _ = P.physics_verdict(_status("151.4 C", "-1.434 C"))
    assert not ok
    assert why == ["hard violation 0.0096: T-TJ-U1 151.4 C (max 150 C, margin -1.434 C; worst: junction "
                   "temperature of U1)"]


def test_same_hard_failure_on_every_seed_is_a_design_issue():
    seeds = {f"s{i}": dict(ok=False, terms=P.failing_terms(_status(v, "x"))) for i, v in
             enumerate(("151.5 C", "151.4 C", "152.6 C"), 1)}          # the dcdc-50v-buck test, 2026-12-05
    line = P.same_hard_failure(seeds)
    assert line.startswith("design issue: all 3 seeds") and "T-TJ-U1 151.4-152.6 C against 150 C" in line
    spread = dict(seeds, s3=dict(ok=False, terms=P.failing_terms(_status("195 C", "x"))))
    assert P.same_hard_failure(spread) is None                          # 44 K apart: the layout matters
    assert P.same_hard_failure(dict(seeds, s3=dict(ok=True, terms=[]))) is None
    assert P.same_hard_failure({"s1": seeds["s1"]}) is None


def test_quantity_parses_status_strings():
    assert P.quantity("151.4 C") == (151.4, "C")
    assert P.quantity("max 150 C") == (150.0, "C")
    v, u = P.quantity("1.256 mV")
    assert u == "V" and abs(v - 1.256e-3) < 1e-12
    v, u = P.quantity("889 µV")
    assert u == "V" and abs(v - 889e-6) < 1e-12
    assert P.quantity("none") is None


REPORT = """# x

## Calculations

| Name | Value | Limit | Expression | Note |
|---|---|---|---|---|
| fb_vout | 5 V | <= 5.1 | `VREF (1 + RFBT/RFBB)` |  |
| p_u1 | 0.6385 W |  | `D I^2 RHS` |  |
| tj_d1_max | 135.1 C | <= 150 | `85 C + P x RthJA 60 K/W` |  |
| tj_u1_max | 107.3 C | <= 150 | `85 C + P x 35 K/W` |  |
| tj_q9 | 60 C |  | `x` |  |

## Findings

| Severity | Check | Message |
|---|---|---|
| tj_u2 | 99 C | not a calc |
"""


def test_tj_calcs_against_haslam_junction_temperatures(tmp_path):
    (tmp_path / "report.md").write_text(REPORT)
    calcs = P.calcs_of(tmp_path / "report.md")
    assert calcs["tj_u1_max"] == (107.3, "C") and "tj_u2" not in calcs and calcs["p_u1"][1] == "W"
    ex = tmp_path / "excite.json"
    ex.write_text(json.dumps(dict(observations=[
        dict(id="temp.junction", values=[71.9, 26.9, 151.43], scope=dict(part="U1")),
        dict(id="temp.junction", values=[44.5, 117.38], scope=dict(part="D1")),
        dict(id="temp.rise", values=[66.4], scope=dict(part="U1"))])))
    tj = P.junction_temps(ex)
    assert tj == {"U1": 151.43, "D1": 117.38}
    w = P.tj_disagreements(calcs, tj)
    assert len(w) == 3
    assert any(s.startswith("calc tj_u1_max 107.3 C but haslam's worst junction temperature of U1 is 151.4 C (+44 K")
               and "optimistic" in s for s in w)
    assert any(s.startswith("calc tj_d1_max") and "conservative" in s for s in w)
    assert any(s.startswith("calc tj_q9 60 C: haslam reports no junction temperature for Q9") for s in w)
    assert P.tj_disagreements(calcs, {"U1": 110.0, "D1": 130.0, "Q9": 61.0}) == []
    # without excite.json: the status's term and unclaimed rows
    st = dict(terms=_status("151.4 C", "-1.4 C")["terms"],
              unclaimed=[dict(obs="temp.junction", label="junction temperature of D1", worst="117.4 C")])
    assert P.junction_temps(tmp_path / "none.json", st) == {"U1": 151.4, "D1": 117.4}


def test_population_gate_preserves_parent_and_requires_certified_copper(tmp_path, monkeypatch):
    parent = tmp_path / "s2"
    board = parent / "x.kicad_pcb"
    (parent / "eval").mkdir(parents=True)
    (parent / "eval/modules.json").write_text(json.dumps(dict(complete=True, cells=[dict(used=True)])))
    board.write_text("parent")
    c = argparse.Namespace(out=tmp_path, work=tmp_path, slug="x", power=tmp_path/"power.json")
    monkeypatch.setattr(P, "_gates", lambda run: {"drc":(True,"clean"),"width":(True,"clean")})
    args = argparse.Namespace(evolution_rounds=1,evolution_seconds=0)
    def fake_sh(cmd, log, env):
        assert cmd[1].endswith("population_stage.py") and cmd[3]==str(parent)
        root=Path(cmd[4])
        challenger=root/"delivered/s2-p0"
        challenger.mkdir(parents=True)
        other=challenger/"x.kicad_pcb"
        other.write_text("child")
        receipt=dict(assurance={"complete":True},representative="final-p0",front=["final-p0"],
                     runs={"incumbent":str(parent),"final-p0":str(challenger)},rejected={},
                     certified={"incumbent":P.digest(board),"final-p0":P.digest(other)})
        if args.evolution_rounds==3:
            receipt["front"].append("incumbent")
            receipt["preference"]=dict(tag="incumbent",reason="unresolved numerical sensitivity")
            receipt["assurance"]["members"]={"final-p0": dict(unstable=True, holdout_escapes=["drop.rail"],
                missing_evidence={"heat:U1":{"R_on_ohm":["ohm","prior"]}},
                battery=[{"cell":"U1","profile_energy":{"mean_loss_W":0.002}}])}
        if args.evolution_rounds==2:
            receipt["interface_failures"]={"incumbent":["0.14"]}
            receipt["assurance"]["members"]={"incumbent":{"interface_failures":["0.14"]}}
        (root/"delivery.json").write_text(json.dumps(receipt))
        if args.evolution_seconds:
            other.write_text("changed after certification")
        return 0,""
    monkeypatch.setattr(P,"sh",fake_sh)
    runs,reports,preferred=P._evolve(c,[str(parent)],args)
    assert runs[0]==str(parent) and len(runs)==2 and preferred=={"s2-p0"}
    assert reports["s2"]["representative"]=="final-p0"
    args.evolution_rounds=3
    runs,reports,preferred=P._evolve(c,[str(parent)],args)
    assert len(runs)==2 and preferred=={"s2"}
    summaries=P.specialist_evidence(reports)
    assert summaries["s2"]["preferred"]
    child=summaries["s2-p0"]
    assert child["unstable"] and child["frontier"] and not child["preferred"]
    assert child["holdout_escapes"]==["drop.rail"]
    assert child["assumptions"]=={"heat:U1":["R_on_ohm"]}
    assert child["profiles"][0]["profile_energy"]["mean_loss_W"]==0.002
    Path(reports["s2"]["receipt"]).write_text("{}")
    with pytest.raises(ValueError, match="changed specialist receipt"):
        P.specialist_evidence(reports)
    args.evolution_rounds=2
    runs,reports,preferred=P._evolve(c,[str(parent)],args)
    assert [Path(path).name for path in runs]==["s2-p0"]
    assert reports["s2"]["interface_failures"]=={"incumbent":["0.14"]}
    args.evolution_seconds=100
    with pytest.raises(ValueError,match="changed certified output"):
        P._evolve(c,[str(parent)],args)


def test_physics_choice_and_changed_delivery_evidence(tmp_path, monkeypatch):
    monkeypatch.setattr(P,"REPO",tmp_path)
    ctx=P.Ctx(tmp_path/"design")
    ctx.out.mkdir(parents=True)
    parent,child=tmp_path/"s1",tmp_path/"s1-p0"
    for run in (parent,child):
        run.mkdir()
        (run/"design.kicad_pcb").write_text(run.name)
    for stage in ctx.stages[:ctx.stages.index("layout")]:
        ctx.record(stage, True, "fixture")
    ctx.record("layout", True, "fixture", passing=[str(parent)])
    receipt=tmp_path/"delivery.json"
    original=json.dumps(dict(runs={"incumbent":str(parent),"p0":str(child)},assurance={"members":{}}))
    receipt.write_text(original)
    report=dict(front=["p0"],receipt=str(receipt),receipt_sha256=P.digest(receipt),
                interface_failures={},preference={"tag":"p0"})
    monkeypatch.setattr(P,"_evolve",lambda *args:([str(parent),str(child)],{"s1":report},{child.name}))
    monkeypatch.setattr(P,"_return_path",lambda *args,**kw:None)
    scores={parent:1,child:1}
    def evaluate(c,run,refresh):
        return dict(complete=True,tiers=dict(hard=0,limit=0,cost=scores[run])),None
    monkeypatch.setattr(P,"_evaluate",evaluate)
    args=argparse.Namespace(fresh=False)
    assert P.st_physics(ctx,args)==0 and ctx.status["physics"]["best"]==str(child)
    receipt.write_text("{}")
    assert not ctx.gate_ok("physics")
    receipt.write_text(original)
    assert ctx.gate_ok("physics")
    ctx.record("warnings",True,"ok",inputs=P.physics_inputs(ctx,child))
    assert ctx.gate_ok("warnings")
    scores[parent]=0
    assert P.st_physics(ctx,args)==0 and ctx.status["physics"]["best"]==str(parent)
    assert not ctx.gate_ok("warnings")
    (parent/"eval").mkdir()
    (parent/"eval/status.json").write_text("{}")
    assert not ctx.gate_ok("physics")
    (parent/"eval/status.json").unlink()
    assert ctx.gate_ok("physics")
    (ctx.out/"design.components.json").write_text("{}")
    assert not ctx.gate_ok("physics")


def test_passive_model_edits_invalidate_physics_inputs(tmp_path, monkeypatch):
    from haslam.parts import board
    record = tmp_path / "coil.json"
    record.write_text("old")
    monkeypatch.setattr(board, "passive_path", lambda text: record if text == "coil" else None)
    (tmp_path / "netlist.json").write_text(json.dumps(dict(parts=[dict(mpn="coil", value="1uH")])))
    before = P.passive_records(tmp_path)
    record.write_text("new")
    assert before and P.passive_records(tmp_path) != before
    record.unlink()
    assert P.passive_records(tmp_path) == {"coil.json": None}


def test_evaluate_reuses_saved_seed_and_ignores_half_written(tmp_path, monkeypatch):
    """A seed whose eval/ files were made from its board and intent is not evaluated again (a rerun after a killed
    stage, the doorman-bus-gw test, 2026-12-05); a half-written excite.json is."""
    run = tmp_path / "layout" / "s1"
    (run / "eval").mkdir(parents=True)
    for f in ("x.kicad_pcb", "x.haslam_intent.json"):
        (run / f).write_text("{}")
    calls = []

    def fake_sh(cmd, log=None, env=None, cwd=None):
        calls.append(cmd[cmd.index("-m") + 1])
        out = Path(cmd[cmd.index("-o") + 1])
        result = _status("140 C", "10 C", hard=0) if "status" in cmd else {"observations":[]}
        result["capabilities"] = dict(schema=P.PHYSICS_SCHEMA,complete=True,plan={},observed={"loss.copper":1})
        out.write_text(json.dumps(result))
        return 0, ""
    monkeypatch.setattr(P, "sh", fake_sh)
    c = argparse.Namespace(slug="x", work=tmp_path)
    st, err = P._evaluate(c, run)
    assert err is None and st["complete"] and calls == ["haslam.excite.evaluate", "haslam.intent"]
    assert not list((run / "eval").glob("*.part.json"))
    calls.clear()
    st, _ = P._evaluate(c, run)
    assert calls == [] and st["complete"]
    ex = run / "eval" / "excite.json"
    altered = json.loads(ex.read_text())
    altered["observations"] = [{"id":"loss.loop"}]
    ex.write_text(json.dumps(altered))
    os.utime(ex,(0,(run / "eval" / "status.json").stat().st_mtime))
    P._evaluate(c,run)
    assert calls == ["haslam.intent"]
    calls.clear()
    (run / "eval" / "excite.json").write_text('{"observations":[]}')
    P._evaluate(c, run)
    assert calls == ["haslam.excite.evaluate","haslam.intent"]
    calls.clear()
    (run / "eval" / "excite.json").write_text('{"observations": [')           # killed mid-write (old layout)
    later = (run / "eval" / "status.json").stat().st_mtime + 5
    os.utime(run / "eval" / "excite.json", (later, later))
    P._evaluate(c, run)
    assert calls == ["haslam.excite.evaluate"]                               # the same result: its status still holds
    calls.clear()
    (run / "x.kicad_pcb").write_text("{ }")                                    # another board with an older file time
    os.utime(run / "x.kicad_pcb", (1e9, 1e9))
    P._evaluate(c, run)
    assert calls == ["haslam.excite.evaluate", "haslam.intent"]  # board hash is part of the receipt
    calls.clear()
    (run / "x.haslam_intent.json").write_text("{ }")
    P._evaluate(c, run)
    assert calls == ["haslam.excite.evaluate", "haslam.intent"]
    for name in ("x.kicad_pcb", "x.haslam_intent.json", "x.kicad_pro", "x.kicad_dru", "x.components.json"):
        calls.clear()
        (run/name).write_text("changed")
        os.utime(run/name, (0, 0))
        assert P._evaluate(c,run)[0]["complete"]
        assert calls == ["haslam.excite.evaluate", "haslam.intent"]
    calls.clear()
    monkeypatch.setenv("HASLAM_CELL_PITCH", "0.081")
    assert P._evaluate(c,run)[0]["complete"]
    assert calls == ["haslam.excite.evaluate", "haslam.intent"]
    assert json.loads(ex.read_text())["input_key"]["cell_pitch"] == "0.081"
    sp = run/"eval/status.json"
    sp.rename(run/"eval/status.part.json")
    monkeypatch.setattr(P,"sh",lambda *a,**kw:(1,"failed"))
    assert P._evaluate(c,run)[0] is None
    assert not sp.exists()


def test_return_path_disallows_old_or_partial_evidence(tmp_path, monkeypatch):
    run=tmp_path/"s2"
    out=run/"eval/return_path.json"
    out.parent.mkdir(parents=True)
    board=run/"x.kicad_pcb"
    board.write_text("copper")
    ctx=argparse.Namespace(slug="x",work=tmp_path)
    def check(cmd, log, **kw):
        Path(cmd[-1]).write_text('{"findings":[]}')
        return 0,""
    monkeypatch.setattr(P,"sh",check)
    assert P._return_path(ctx,run)["input_key"][board.name] == P.digest(board)
    monkeypatch.setattr(P,"sh",lambda *a,**kw:(1,"failure"))
    assert P._return_path(ctx,run)["findings"]==[]
    board.write_text("modified")
    os.utime(board,(0,0))
    assert P._return_path(ctx,run) is None
    assert not out.exists()


# -------------------------------------------------------------------------------------------------------- review
def test_review_gate_needs_an_independent_header(tmp_path):
    for f in ("design.py", "parts.py"):
        (tmp_path / f).write_text("x")
    rv = tmp_path / "REVIEW.md"
    src = [tmp_path / "design.py", tmp_path / "parts.py"]
    ok, d = P.review_verdict(rv, src)
    assert not ok and "Independent: yes" in d
    rv.write_text("# r\n\n**Not independent.** The designer wrote this review.\n\n## Findings\n")
    ok, d = P.review_verdict(rv, src)
    assert not ok and "no `Reviewer: <who>`" in d
    rv.write_text("# r\nReviewer: the designer's session\nIndependent: no\n\n## Findings\n")
    ok, d = P.review_verdict(rv, src)
    assert not ok and "self-review" in d and "fresh session" in d
    rv.write_text("# r\n**Reviewer:** fresh sub-agent (checklist only)\n**Independent:** Yes\n\n## Findings\n"
                  "Independent: no\n")
    ok, d = P.review_verdict(rv, src)
    assert ok and "Reviewer: fresh sub-agent" in d
    old = rv.stat().st_mtime - 100
    os.utime(rv, (old, old))
    ok, d = P.review_verdict(rv, src)
    assert not ok and "older than" in d


# ----------------------------------------------------------------------------------------------------------- fab
def test_tail_text_starts_at_a_boundary():
    log = "silk: 40 references placed\nDRC: 0 errors {}, 0 unconnected: gate pass\n" + (
        "wrote doorman-bus-gw-gerbers.zip, doorman-bus-gw-cpl.csv, doorman-bus-gw-bom.csv: 43 BOM lines, " * 4)
    t = P.tail_text(log)
    assert t.startswith("... ") and len(t) <= 304
    assert t[4:].split(" ")[0] in log.split()              # a whole word
    t = P.tail_text("line one\n" + "x" * 200 + "\nlast line " * 10)
    assert t.startswith("... ") and not t.startswith("... x")
    assert P.tail_text("short") == "short"


def test_cpl_extra_rotation_rows_come_first_and_cite_a_source():
    fo = _load("fab_outputs")
    extra = fo.load_rotations(fo.ROT_EXTRA)
    assert extra and all(r[1].startswith("^") for r in extra)
    raw = [ln for ln in fo.ROT_EXTRA.read_text().splitlines() if ln.strip() and not ln.startswith("#")][1:]
    assert all(ln.count(",") >= 4 and ln.rsplit(",", 1)[1].strip('"') for ln in raw)     # every row a source
    table = extra + fo.load_rotations()
    hro = dict(ref="J2", fpid="Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12", x=10.0, y=20.0, rot=270.0,
               bottom=False, smd=True)
    *_, rot, rec, hit = fo.cpl_row(hro, table)
    assert hit and rot == "90" and rec["correction"] == 180.0
    sma = dict(hro, ref="D1", fpid="Diode_SMD:D_SMA", rot=90.0)     # no cited correction: stays flagged
    assert not fo.cpl_row(sma, table)[-1] and fo.polarised("D1", sma["fpid"], 2)


# ------------------------------------------------------------------------------------------------- finish_board
def test_finish_board_deletes_locked_track_segments_not_vias(monkeypatch):
    """the doorman-bus-gw test, 2026-12-05: a locked 0.41 mm GND stub was skipped. Locked track segments are candidates
    now (the connectivity trial still keeps one whose removal opens a connection); locked vias are not."""
    import sys
    import types
    monkeypatch.setitem(sys.modules, "pcbnew", types.SimpleNamespace(FromMM=lambda v: int(v * 1e6)))
    fb = _load("finish_board")

    class T:
        def __init__(self, cls, locked):
            self.cls, self.locked = cls, locked

        def IsLocked(self):
            return self.locked

        def GetClass(self):
            return self.cls
    assert fb.deletable(T("PCB_TRACK", True)) and fb.deletable(T("PCB_ARC", True))
    assert not fb.deletable(T("PCB_VIA", True)) and fb.deletable(T("PCB_VIA", False))
    assert not fb.deletable(T("PCB_TRACK", True), keep_locked=True)


# ----------------------------------------------------------------------------------------------------- preflight
INTENT = dict(relations=[
    dict(id="near-R4-U1.5", kind="near", source="design"),
    dict(id="near-C4-U1.3", kind="near", source="auto"),
    dict(id="far-L1-U3", kind="keep_away", source="design", requested=True)])


def test_preflight_relations_warn_on_unmet_requested_or_design():
    F = _load("preflight")
    st, msg = F.relations_verdict("2 of 3 met; unmet ['near-C4-U1.3']; conflicts ['near-C4-U1.3']", INTENT)
    assert st == "PASS" and "unmet auto ['near-C4-U1.3']" in msg and "proved cannot all hold" in msg
    st, msg = F.relations_verdict("1 of 3 met; unmet ['far-L1-U3', 'near-R4-U1.5']; conflicts []", INTENT)
    assert st == "WARN" and "unmet requested ['far-L1-U3']" in msg and "unmet design ['near-R4-U1.5']" in msg
    assert "conflicts" not in msg
    rep = dict(hazards=[dict(code="relation_conflict", message="relation near-C4-U1.3 (near) conflicts: three "
                             "parts tight to U1.3 cannot all fit")])
    _, msg = F.relations_verdict("2 of 3 met; unmet ['near-C4-U1.3']; conflicts ['near-C4-U1.3']", INTENT, rep)
    assert "near-C4-U1.3: three parts tight to U1.3 cannot all fit" in msg
    assert F.relations_verdict(None, INTENT) == ("PASS", "")


def test_preflight_probe_line_names_blocked_connections():
    F = _load("preflight")
    lines = ["blocked: U1.2 /BUCK/EN: clearance to pad U1.3 (VIN) at (27.21, 6.33) F.Cu: needs 0.600 mm",
             "blocked: C4.1 VIN: congestion, a path exists without our other copper (not a rule)",
             "blocked: 1 connections the rules block, 1 congestion, 0 not diagnosed (0.9 s)"]
    names = F.blocked_names(lines)
    assert names == ["U1.2 /BUCK/EN (rule)", "C4.1 VIN (congestion)"]
    line = F.probe_line(46, 2, 79, "1 connections the rules block, 1 congestion, 0 not diagnosed (0.9 s)", names)
    assert line == ("routed 44/46 connections in 79 s; blocked: 1 connections the rules block, 1 congestion, 0 not "
                    "diagnosed (0.9 s): U1.2 /BUCK/EN (rule), C4.1 VIN (congestion)")
    assert F.probe_line(5, 0, 10, None).endswith("blocked: nothing (no connection left open, or no diagnosis line)")


def test_preflight_cells_flag_part_number_guesses():
    """the dcdc-50v-buck test, 2026-12-05: haslam guessed f_sw = 1 MHz from the LMR part-number rule and preflight said
    "all with V, I and f_sw", because only "class default" lines counted as guesses."""
    F = _load("preflight")
    basis = ["I = 0.6 x the 2.6 A rating in L1's value", "f_sw = 1 MHz for LMR\\d{5}",
             "t_sw = 2 ns, class default for an integrated converter at ? V",
             "V unknown: the rail has no voltage in its name or part numbers",
             "V = 24 [7.4, 50] from the intent file x.haslam_intent.json",
             "I = 0.8 [0.05, 1.5] from the intent file x.haslam_intent.json"]
    assert F._guessed_cell_facts(basis) == ["f_sw = 1 MHz for LMR\\d{5}"]
    assert F._guessed_cell_facts(basis + ["f_sw_Hz = 388000 [388000, 388000] from the intent file x"]) == []


@ pytest.mark.parametrize("synthesis", [False, True])
def test_run_resumes_after_gate_and_reuses_finished_seeds(tmp_path, monkeypatch, synthesis):
    monkeypatch.setattr(P, "REPO", tmp_path)
    monkeypatch.setattr(P, "SEEDS", 2)
    design = tmp_path / "test"
    design.mkdir()
    if synthesis:
        (design / "modules.json").write_text(json.dumps({"schema": "haslam.modules/1", "synthesis": {}}))
    calls = []

    def stage(c, a):
        calls.append(a.stage)
        if a.stage == "power":
            recipe = c.work / "recipe.json"
            recipe.write_text("{}")
            return c.record("power", True, "ok", recipe=str(recipe), digest=P.digest(recipe),
                            request=P.digest(c.power), physics_schema=P.PHYSICS_SCHEMA)
        if a.stage == "layout":
            run = c.work / "layout" / f"s{a.seed}"
            (run / "eval").mkdir(parents=True)
            (run / "RESULT").write_text("OK")
            (run / P.DI.SEED_FILE).write_text(json.dumps(c.seed_inputs()))
            return c.record("layout", a.seed == 2, "seed", passing=[str(run)])
        if a.stage == "physics":
            return c.record("physics", True, "ok", best=c.status["layout"]["passing"][0],
                            physics_schema=P.PHYSICS_SCHEMA)
        return c.record(a.stage, a.stage != "preflight" or calls.count("preflight") > 1, "check")

    for name in P.RUN:
        monkeypatch.setitem(P.RUN, name, stage)
    args = [str(design), "run"]
    assert P.main(args) == 1
    assert calls == (["power"] if synthesis else []) + ["build", "board", "preflight"]
    assert P.main(args) == 0
    assert calls[-5:] == ["preflight", "size", "layout", "layout", "physics"]
    count = len(calls)
    assert P.main(args) == 0 and len(calls) == count
    assert P.main(args + ["--fresh"]) == 0 and calls[count:] == ["physics"]


def test_run_rebuilds_board_on_the_selected_outline(tmp_path, monkeypatch):
    monkeypatch.setattr(P, "REPO", tmp_path)
    design = tmp_path / "example"
    design.mkdir()
    (design / "board.json").write_text(json.dumps(dict(outline=[30, 20])))
    calls = []

    def stage(c, a):
        calls.append((a.stage, P.outline(c)))
        return c.record(a.stage, True, "ok", **({"best": [23, 15]} if a.stage == "size" else {}))

    for name in P.RUN:
        monkeypatch.setitem(P.RUN, name, stage)
    args = [str(design), "run", "--through", "size"]
    assert P.main(args) == 0
    assert calls == [(s, [30, 20]) for s in ("build", "board", "preflight", "size")] + [
        ("board", [23, 15]), ("preflight", [23, 15])]
    assert P.main(args) == 0 and len(calls) == 6


def test_optional_power_stage(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(P, "REPO", tmp_path)
    dd = tmp_path / "example"
    dd.mkdir()
    assert P.main([str(dd), "status"]) == 0
    assert "next: build" in capsys.readouterr().out
    spec = dd / "power.json"
    spec.write_text("{}")
    assert P.main([str(dd), "status"]) == 0
    assert "next: power" in capsys.readouterr().out
    assert P.main([str(dd), "build", "--provisional"]) == 2
    ctx = P.Ctx(dd)
    recipe = ctx.work / "recipe.json"
    recipe.write_text("{}")
    ctx.record("power", True, "test", recipe=str(recipe), request=P.digest(spec), digest=P.digest(recipe))
    assert not ctx.gate_ok("power")
    ctx.record("power", True, "test", recipe=str(recipe), request=P.digest(spec),
               digest=P.digest(recipe), physics_schema=P.PHYSICS_SCHEMA)
    (dd / "design.py").write_text("# create design after selecting parts")
    assert ctx.gate_ok("power")
    ctx.record("build", True, "test")
    assert ctx.gate_ok("build")
    recipe.write_text("changed")
    assert not ctx.gate_ok("build")
    spec.write_text('{"seed": 5}')
    assert P.Ctx(dd).work != ctx.work
    assert not P.Ctx(dd).gate_ok("power")
