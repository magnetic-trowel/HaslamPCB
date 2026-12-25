# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.board_hazards: the recheck with forced severities, and static project hazards."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from haslam import board_hazards as B
from haslam import hazards as H
from haslam.board.model import Footprint, NetClass, Pad, Rules

TWO_PADS = Path(__file__).parents[2] / "bench" / "tests" / "fixtures" / "two_pads.kicad_pcb"


def _project(tmp_path, sev, name="board"):
    p = tmp_path / f"{name}.kicad_pro"
    p.write_text(json.dumps(dict(board=dict(design_settings=dict(rule_severities=sev)))))
    return tmp_path / f"{name}.kicad_pcb"


def test_downgraded_and_forced_project():
    sev = dict(shorting_items="ignore", courtyards_overlap="warning", hole_to_hole="warning",
               silk_over_copper="ignore", clearance="error")
    d = B.downgraded(sev)
    assert d["shorting_items"] == ("ignore", "error")
    assert "courtyards_overlap" in d                     # warn class, KiCad default error
    assert "hole_to_hole" not in d                       # KiCad ships it as warning
    assert d["silk_over_copper"] == ("ignore", "warning")
    pro = B.forced_project(dict(board=dict(design_settings=dict(rule_severities=sev)), meta=dict(version=3)))
    s = pro["board"]["design_settings"]["rule_severities"]
    assert s["shorting_items"] == "error" and s["silk_over_copper"] == "warning" and s["hole_to_hole"] == "warning"
    assert pro["meta"] == dict(version=3)
    assert sev["shorting_items"] == "ignore"             # the input is not modified


def test_drc_hazards_groups_by_type():
    rep = dict(violations=[
        dict(type="shorting_items", severity="error", description="Items shorting two nets",
             items=[dict(description="Pad 2 [N2] of R2 on F.Cu", pos=dict(x=120.8, y=105)),
                    dict(description="Track [N1] on F.Cu, length 2 mm", pos=dict(x=120, y=106))]),
        dict(type="shorting_items", severity="error", description="Items shorting two nets",
             items=[dict(description="Via [GND] on F.Cu - B.Cu")]),
        dict(type="courtyards_overlap", severity="warning", description="Courtyards overlap",
             items=[dict(description="Footprint U1"), dict(description="Footprint C3")]),
        dict(type="lib_footprint_issues", severity="warning", description="lib", items=[]),
        dict(type="clearance", severity="error", excluded=True, description="excluded", items=[])],
        unconnected_items=[dict(items=[dict(description="Pad 1 [N1] of R1")])], unconnected_count=5)
    hz = {h["code"]: h for h in B.drc_hazards(rep, dict(shorting_items="ignore"))}
    assert set(hz) == {"drc_shorting_items", "drc_courtyards_overlap", "drc_unconnected_items"}
    s = hz["drc_shorting_items"]
    assert s["severity"] == "block" and s["evidence"]["count"] == 2 and s["evidence"]["hidden_by_project"]
    assert s["objects"] == ["R2", "N2", "N1", "GND"]
    assert hz["drc_courtyards_overlap"]["severity"] == "warn" and hz["drc_courtyards_overlap"]["objects"] == ["U1", "C3"]
    assert hz["drc_unconnected_items"]["evidence"]["count"] == 5


def test_ipc2221b_table():
    assert B.ipc2221b_spacing(12) == 0.1
    assert B.ipc2221b_spacing(48) == 0.6
    assert B.ipc2221b_spacing(400) == 2.5 and B.ipc2221b_spacing(400, external=False) == 0.25
    assert B.ipc2221b_spacing(1000) == pytest.approx(5.0)
    # above 500 V: the 301-500 V value plus the rate times (V - 500) (IPC-2221B 6.3: B1 at 600 V = 0.50 mm)
    assert B.ipc2221b_spacing(600, external=False) == pytest.approx(0.5)
    assert B.ipc2221b_spacing(600) == pytest.approx(3.0)


def test_voltage_and_fab_floor_hazards():
    rules = Rules(clearance=0.05, track_min=0.2, netclasses=dict(Default=NetClass("Default", clearance=0.2),
                                                                  HV=NetClass("HV", clearance=3.0)))
    board = type("Bd", (), dict(rules=rules, nets=dict(VIN=type("N", (), dict(netclass="Default")),
                                                       MAINS=type("N", (), dict(netclass="HV")))))()
    brief = dict(nets=dict(VIN=dict(volts=48.0), MAINS=dict(volts=340.0), V3=dict(volts=3.3), X=dict(volts=None)))
    hz = B._voltage_hazards(rules, brief, board)
    assert [h["code"] for h in hz] == ["hv_clearance_below_ipc"] and hz[0]["objects"][0] == "VIN"
    assert hz[0]["evidence"]["ipc2221b_b2_mm"] == 0.6
    rules.custom = [dict(name="hv", condition="A.NetName == 'VIN'", constraints=[dict(type="clearance", min=0.8)])]
    assert B._voltage_hazards(rules, brief, board) == []
    ff = B._fab_floor_hazards(rules)
    assert [h["objects"] for h in ff] == [["clearance"]]


def test_fab_floor_is_the_board_fabs_own():
    """A value one fab builds is not said to be built by the others, and the board's fab decides."""
    rules = Rules(clearance=0.13, track_min=0.13, annular_min=0.075, edge_clearance=0.25, hole_to_hole=0.15)
    jlc = {h["objects"][0]: h for h in B._fab_floor_hazards(rules, 4, "jlcpcb")}
    assert set(jlc) == {"hole_to_hole"}                                     # vias need 0.2 mm there; a 0.075 mm via ring is built
    e = jlc["hole_to_hole"]
    assert e["evidence"]["cannot_build"] == ["JLCPCB"] and e["evidence"]["can_build"] == ["OSH Park"]
    assert "0.2 mm JLCPCB builds" in e["message"] and "OSH Park does" in e["message"]
    osh = {h["objects"][0] for h in B._fab_floor_hazards(rules, 4, "oshpark")}
    assert osh == {"annular_min", "edge_clearance"}
    assert {h["objects"][0] for h in B._fab_floor_hazards(rules, 2, "oshpark")} == {"clearance", "track_min", "annular_min", "edge_clearance"}


def _holes(*pads, rot=0.0, side="F"):
    ps = [Pad(number=str(i + 1), net="N", kind="thru_hole", shape="circle", size=sz, lx=x, ly=y, lrot=0, x=x, y=y, drill=d, slot=slot,
              layers=["F.Cu", "B.Cu"]) for i, (x, y, sz, d, slot) in enumerate(pads)]
    fp = Footprint(ref="J1", value="", lib_id="", uuid="", x=0, y=0, rot=rot, side=side, locked=False, fields={}, pads=ps, attrs=[])
    return lambda n: SimpleNamespace(footprints=[fp], stackup=SimpleNamespace(copper=[f"L{i}" for i in range(n)]))


def test_component_holes_against_the_fab():
    """A component hole's ring and spacing have limits of their own, not a via's."""
    board = _holes((0, 0, (1.33, 1.33), 1.0, None), (1.4, 0, (1.4, 1.4), 1.0, None), (10, 0, (1.7, 1.7), 1.0, None))
    two = {h["evidence"]["limit"]: h for h in B.component_hole_hazards(board(2), "jlcpcb")}
    assert two["pad_annular"]["objects"] == ["J1.1"] and two["pad_annular"]["evidence"]["value_mm"] == pytest.approx(0.165, abs=1e-3)      # 0.18 on 2 layers
    assert two["pad_hole_to_hole"]["objects"] == ["J1.1 - J1.2"] and two["pad_hole_to_hole"]["evidence"]["value_mm"] == 0.4   # 0.45
    assert {h["evidence"]["limit"] for h in B.component_hole_hazards(board(4), "jlcpcb")} == {"pad_hole_to_hole"}  # 0.15 on 4
    assert B.component_hole_hazards(board(2), "oshpark") == []
    # slots: the wall runs between their sides, whichever way the footprint is turned
    slots = lambda rot: _holes((0, 0, (3, 1.6), 1.0, (2.4, 1.0)), (0, 1.8, (3, 1.6), 1.0, (2.4, 1.0)), rot=rot)(4)  # noqa: E731
    assert B.component_hole_hazards(slots(0), "jlcpcb") == []                                # 0.8 mm between the long sides
    assert B.component_hole_hazards(slots(90), "jlcpcb")[0]["evidence"]["value_mm"] < 0      # end to end they meet


def test_static_hazards_from_project(tmp_path):
    pcb = _project(tmp_path, dict(shorting_items="ignore", clearance="warning"))
    (tmp_path / "board.kicad_dru").write_text('(version 1)\n(rule "w"\n (severity ignore)\n'
                                               ' (constraint clearance (min 0.1mm))\n (condition "A.NetName == \'X\'"))\n')
    pcb.write_text(TWO_PADS.read_text())
    codes = sorted((h["code"], tuple(h["objects"])) for h in B.static_hazards(pcb))
    assert ("drc_check_downgraded", ("shorting_items",)) in codes
    assert ("drc_check_downgraded", ("clearance",)) in codes
    assert ("dru_rule_downgraded", ("w",)) in codes


def test_recheck_without_kicad(monkeypatch, tmp_path):
    from haslam.route import drc

    def none():
        raise drc.DrcError("kicad-cli not found")
    monkeypatch.setattr(drc, "kicad_cli", none)
    hz, meta = B.recheck(tmp_path / "x.kicad_pcb")
    assert [h["code"] for h in hz] == ["recheck_unavailable"] and not meta["ran"]


def _has_kicad():
    from haslam.route import drc
    try:
        drc.kicad_cli()
        return True
    except drc.DrcError:
        return False


@pytest.mark.kicad
@pytest.mark.skipif(not _has_kicad(), reason="no kicad-cli")
def test_ignored_short_is_a_block_hazard(tmp_path):
    """A track of N1 runs onto R2's N2 pad; the project ignores shorting_items. KiCad's own DRC
    then reports no short (it reports none of an ignored check's violations, even with
    --severity-all); the recheck reports it as a block hazard."""
    from haslam.route import drc
    text = TWO_PADS.read_text().rstrip()
    assert text.endswith(")")
    text = text[:-1] + ('\t(segment (start 119.2 107) (end 120.8 105.2) (width 0.25) (layer "F.Cu") (net 1) '
                        '(uuid "55555555-5555-5555-5555-555555555551"))\n)\n')
    pcb = _project(tmp_path, dict(shorting_items="ignore", clearance="ignore"))
    pcb.write_text(text)
    own = drc.run(pcb, tmp_path / "own.json", timeout=300)
    assert not [v for v in own["violations"] if v["type"] in ("shorting_items", "clearance")]
    assert "shorting_items" in {c["key"] for c in own.get("ignored_checks") or []}
    hz, meta = B.board_hazards(pcb)
    assert meta["ran"] and "shorting_items" in meta["forced"]
    rep = H.finalize(dict(hazards=hz))
    short = next(h for h in rep["hazards"] if h["code"] == "drc_shorting_items")
    assert short["severity"] == "block" and short["evidence"]["hidden_by_project"]
    assert {"N1", "N2"} <= set(short["objects"])
    assert rep["hazard_summary"]["blocked"]
    assert json.loads(pcb.with_suffix(".kicad_pro").read_text())["board"]["design_settings"]["rule_severities"][
        "shorting_items"] == "ignore"                 # the project itself is untouched


def test_summary_hazards_and_finish_off(tmp_path):
    rep = dict(status="repaired", repair=dict(final=dict(errors=3, unconnected=2,
                                                          by_type=dict(clearance=3, starved_thermal=1, foo=2))))
    hz = {h["code"]: h for h in B.summary_hazards(rep)}
    assert set(hz) == {"drc_clearance", "drc_starved_thermal", "drc_unconnected_items"}
    assert hz["drc_unconnected_items"]["evidence"]["count"] == 2
    assert [h["code"] for h in B.summary_hazards(rep, skip=("unconnected_items",))] == ["drc_clearance",
                                                                                         "drc_starved_thermal"]
    pcb = _project(tmp_path, dict(shorting_items="ignore"))
    pcb.write_text(TWO_PADS.read_text())
    B.finish(rep, str(pcb), str(pcb), mode="off")
    assert rep["recheck"] == dict(ran=False, skipped="off")
    codes = [h["code"] for h in rep["hazards"]]
    assert codes[:2] == ["drc_clearance", "drc_unconnected_items"] and "drc_check_downgraded" in codes
    assert rep["hazard_summary"]["blocked"]


def test_finish_skips_without_time(tmp_path):
    """Skipped only when the run's wall room (its hard deadline) cannot hold the recheck's own need."""
    from haslam import budget
    pcb = _project(tmp_path, dict(clearance="warning"))
    pcb.write_text(TWO_PADS.read_text())
    budget.set_mode("time")
    try:
        budget.set_ceiling(0.1)                   # a hard deadline 0.5 s out: less than one recheck's need
        rep = B.finish(dict(), str(pcb), str(pcb), mode="auto", deadline=budget.now() + 1)
    finally:
        budget.set_mode("time")
    sk = next(h for h in rep["hazards"] if h["code"] == "recheck_skipped")
    assert sk["severity"] == "warn" and sk["objects"] == ["clearance"]


@pytest.mark.parametrize("mode", ["time", "work"])
def test_finish_reads_the_deadline_on_the_budget_clock(monkeypatch, tmp_path, mode):
    """The deadline is a haslam.budget.now() value in both modes. In work mode now() is the charged
    seconds, so reading it against time.monotonic() left about minus the host's uptime, and the
    recheck was always skipped. The subprocess timeout is wall time (budget.wall_timeout)."""
    from haslam import budget
    seen = {}

    def fake_recheck(output, project_board, timeout=None, log=None):
        seen["timeout"] = timeout
        return [], dict(ran=True)
    monkeypatch.setattr(B, "recheck", fake_recheck)
    pcb = _project(tmp_path, dict(clearance="warning"))
    pcb.write_text(TWO_PADS.read_text())
    budget.set_mode(mode)
    try:
        budget.set_ceiling(600.0)
        rep = B.finish(dict(), str(pcb), str(pcb), mode="auto", deadline=budget.now() + 300)
        assert rep["recheck"] == dict(ran=True) and B.recheck_need(str(pcb)) <= seen["timeout"] <= budget.wall_left() + 1
        # the run's own deadline passed: the recheck still gets its own need (one DRC) while the room holds it
        need = B.recheck_need(str(pcb))
        rep = B.finish(dict(), str(pcb), str(pcb), mode="auto", deadline=budget.now() - 100)
        assert rep["recheck"] == dict(ran=True) and need - 0.1 <= seen["timeout"] <= budget.wall_left() + 1
        budget.set_mode(mode)
        budget.set_ceiling(0.1)                   # no room for it: skipped, and said so
        rep = B.finish(dict(), str(pcb), str(pcb), mode="auto", deadline=budget.now() + 1)
        assert rep["recheck"]["skipped"].startswith("time")
    finally:
        budget.set_mode("time")


def test_fail_on_turns_a_blocking_hazard_into_exit_4():
    """--fail-on: a command that would exit 0 exits 4 when its own report's hazards hold one at the
    level asked for; other exit codes and the default (none) are left as they are."""
    import argparse
    from haslam.board_hazards import HAZARD_EXIT, add_arguments, exit_status
    ap = argparse.ArgumentParser()
    add_arguments(ap)
    rep = {"hazard_summary": {"block": 1, "warn": 2, "info": 0, "blocked": True}}
    warn_only = {"hazard_summary": {"block": 0, "warn": 2, "info": 0, "blocked": False}}
    assert exit_status(rep, ap.parse_args([]), 0) == 0                      # default: report only
    assert exit_status(rep, ap.parse_args(["--fail-on", "block"]), 0) == HAZARD_EXIT
    assert exit_status(rep, ap.parse_args(["--fail-on", "block"]), 3) == 3  # a worse code stands
    assert exit_status(warn_only, ap.parse_args(["--fail-on", "block"]), 0) == 0
    assert exit_status(warn_only, ap.parse_args(["--fail-on", "warn"]), 0) == HAZARD_EXIT
    assert exit_status({}, argparse.Namespace(), 0) == 0                    # callers without the flag


def test_the_return_path_check_has_its_own_need(monkeypatch):
    """Not a fixed 20 s cutoff: the check runs whenever the run's room holds its fitted need (RP_NEED), even past the
    run's deadline, and is skipped (and says so) only when the room cannot hold it."""
    from types import SimpleNamespace as NS
    from haslam import budget
    from haslam.physics import return_path as RP
    small = NS(zones=[NS(net="GND")], footprints=[NS(pads=[1] * 2)] * 50)
    big = NS(zones=[NS(net="GND")], footprints=[NS(pads=[1] * 4)] * 1000)
    assert 0 < B.return_path_need(small) < B.return_path_need(big)
    monkeypatch.setattr(RP, "analyze", lambda board, brief=None: dict(summary=dict(warn=0), findings=[]))
    monkeypatch.setattr(RP, "hazards", lambda res: [])
    brief = dict(nets={"S": dict(edge=1e-9)})
    budget.set_mode("time")
    try:
        hz, rp = B.return_path_hazards(small, brief, budget.now() - 100)        # the run's deadline passed
        assert rp == dict(warn=0, findings=[])
        budget.set_ceiling(1.0)                                                  # a hard deadline 5 s out
        need = B.return_path_need(big)
        assert need > 5
        hz, rp = B.return_path_hazards(big, brief, budget.now() + 1)
        assert rp == dict(skipped="time") and hz[0]["code"] == "return_path_skipped"
    finally:
        budget.set_mode("time")


def test_a_pad_drawn_in_pieces_is_one_pad():
    """Two holes of one number that overlap are one slot, and another pad of the number can carry a hole's copper."""
    board = _holes((0, 0, (1.4, 1.4), 1.0, None), (0.5, 0, (1.4, 1.4), 1.0, None))(4)
    for p in board.footprints[0].pads:
        p.number = "1"
    assert B.component_hole_hazards(board, "jlcpcb") == []
    small = _holes((0, 0, (0.7, 0.7), 1.0, None))(4)
    assert B.component_hole_hazards(small, "jlcpcb")[0]["evidence"]["value_mm"] == 0.0
    small.footprints[0].pads.append(Pad(number="1", net="N", kind="thru_hole", shape="rect", size=(2, 2), lx=0, ly=0, lrot=0, x=0, y=0,
                                        layers=["F.Cu", "B.Cu"]))
    assert B.component_hole_hazards(small, "jlcpcb") == []
    # an exposed pad's thermal vias are vias, whatever the footprint draws them as
    ep = _holes(*[(x, 0, (0.4, 0.4), 0.2, None) for x in (0, 0.6)])(4)
    for p in ep.footprints[0].pads:
        p.number = "9"
    assert {h["evidence"]["limit"] for h in B.component_hole_hazards(ep, "jlcpcb")} == {"pad_annular", "pad_hole_to_hole"}
    ep.footprints[0].pads.append(Pad(number="9", net="N", kind="smd", shape="rect", size=(3, 3), lx=0, ly=0, lrot=0, x=0, y=0, layers=["F.Cu"]))
    assert B.component_hole_hazards(ep, "jlcpcb") == []
