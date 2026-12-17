# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Via-in-pad policy of the power-stage synthesis (haslam.stage.options, assembly, copper.synthesize): only the vias
a stage adds are judged; "warn" (the default) reports them, "forbid" rejects them, "allow" and a per-pad approval
(knobs.stage.exposed_pads) admit them. KiCad-free: the synthetic critical fixture board, zone fills given as {}."""
import json
import math
import shutil
from types import SimpleNamespace

import pytest
from shapely.geometry import Point, box

from critical_fixtures import write_board

from haslam.board import transform
from haslam.board.kicad_file import load
from haslam.circuit.brief import build
from haslam.route.critical_write import append_items, new_uuid
from haslam.stage import assembly
from haslam.stage import copper as C
from haslam.stage import escape as E


def _cell(b):
    return [s for s in build(b, facts=False)["structures"] if s["kind"] == "commutation_cell"][0]


def _pad_xy(b, ref, number):
    fp = next(f for f in b.footprints if f.ref == ref)
    return transform.pad_xy(fp, next(p for p in fp.pads if p.number == number))


def _with_via(src, dst, net, xy, size, drill):
    append_items(src, dst, vias=[(net, xy[0], xy[1], size, drill, new_uuid(), False)])


def _board(tmp_path, human_via=False):
    p = write_board(tmp_path / "b")
    if human_via:
        # the designer's own GND via in U2's GND pad (a part outside the buck stage): not the stage's to judge
        b = load(p)
        _w, size, drill = E._spec(b, "GND")
        q = p.with_name("v.kicad_pcb")
        _with_via(p, q, "GND", _pad_xy(b, "U2", "4"), size, drill)
        q.replace(p)
    return p


def _intent(p, stage):
    p.with_name(p.name.split(".kicad_pcb")[0] + ".haslam_intent.json").write_text(json.dumps({"knobs": {"stage": stage}}))


def test_pre_existing_via_in_a_pad_never_fails_a_stage(tmp_path, monkeypatch):
    monkeypatch.delenv("HASLAM_STAGE_VIA_IN_PAD", raising=False)
    p = _board(tmp_path, human_via=True)
    b = load(p)
    xy = _pad_xy(b, "U2", "4")
    assert assembly.check_board(b, False, complete=False) == [("U2", "4", "unauthorized")]
    assert assembly.check_board(b, False, p, complete=False) == []          # the same via, judged against the source
    cell = _cell(b)
    for mode in (None, "forbid"):
        out = tmp_path / f"s-{mode}.kicad_pcb"
        rec = C.synthesize(p, out, cell, board=b, fills={}, margin=1.5, via_in_pad=mode)
        o = load(out)
        assert any(v.net == "GND" and math.dist((v.x, v.y), xy) < 1e-3 for v in o.vias)   # the design's via stays
        if mode == "forbid":
            assert rec["via_in_pad_mode"] == "forbid" and rec["via_in_pad"] == []
            assert assembly.check_board(o, False, p, complete=False) == []
        else:
            assert rec["via_in_pad_mode"] == "warn"


def _fake_stage(net, ref, number, size=None, drill=None):
    """synthesize_stage stand-in: the stage writes `src` plus one new via in pad ref.number."""
    def fake(src, dst, cell, *a, **kw):
        b = load(src)
        _w, s, d = E._spec(b, net)
        _with_via(src, dst, net, _pad_xy(b, ref, number), size or s, drill or d)
        return {}
    return fake


def _approval(**kw):
    row = dict(ref="U1", value="AP63203WU", lib_id="Package_TO_SOT_SMD:TSOT-23-6", pad="4", net="GND",
               decision="allow", role="return", pdf="AP63203 datasheet", revision="1", pages=[14],
               mask_paste="per datasheet", vendor_vias="permitted", treatment="plugged", fab_source="fab capability",
               assembly_source="assembler capability", drill_mm=0.3, diameter_mm=0.6, min_new=0, max_new=2)
    row.update(kw)
    return row


def test_new_via_in_a_pad_warned_rejected_allowed_and_approved_per_pad(tmp_path, monkeypatch):
    monkeypatch.delenv("HASLAM_STAGE_VIA_IN_PAD", raising=False)
    p = _board(tmp_path, human_via=True)
    cell = _cell(load(p))
    monkeypatch.setattr(C, "synthesize_stage", _fake_stage("GND", "C1", "2"))
    rec = C.synthesize(p, tmp_path / "warn.kicad_pcb", cell)                            # default: warn
    assert rec["via_in_pad_mode"] == "warn" and [v[0] for v in rec["via_in_pad"]] == ["C1.2"]
    assert len(rec["warnings"]) == 1 and "C1.2" in rec["warnings"][0]
    with pytest.raises(ValueError, match="via-in-pad"):
        C.synthesize(p, tmp_path / "forbid.kicad_pcb", cell, via_in_pad="forbid")
    rec = C.synthesize(p, tmp_path / "allow.kicad_pcb", cell, via_in_pad="allow")
    assert rec["via_in_pad_mode"] == "allow" and not rec.get("warnings")

    # per-pad approval of U1.4 (the buck's return pin): forbid elsewhere, a via of the approved size in U1.4 accepted
    _intent(p, {"exposed_pads": [_approval()]})
    assert assembly.permissions(load(p), p).keys() == {("U1", "4", "GND")}
    with pytest.raises(ValueError, match="via-in-pad"):                                 # C1.2 is not approved
        C.synthesize(p, tmp_path / "pad-c1.kicad_pcb", cell)
    monkeypatch.setattr(C, "synthesize_stage", _fake_stage("GND", "U1", "4"))
    rec = C.synthesize(p, tmp_path / "pad-u1.kicad_pcb", cell)
    assert rec["via_in_pad_mode"] == "forbid" and [v[0] for v in rec["via_in_pad"]] == ["U1.4"]
    monkeypatch.setattr(C, "synthesize_stage", _fake_stage("GND", "U1", "4", size=0.5, drill=0.25))
    with pytest.raises(ValueError, match="via-in-pad"):                                 # not the approved via
        C.synthesize(p, tmp_path / "pad-size.kicad_pcb", cell)


def test_real_stage_under_forbid_adds_no_via_in_a_pad(tmp_path, monkeypatch):
    monkeypatch.delenv("HASLAM_STAGE_VIA_IN_PAD", raising=False)
    p = _board(tmp_path)
    b = load(p)
    cell = _cell(b)
    warn = C.synthesize(p, tmp_path / "w.kicad_pcb", cell, board=b, fills={}, margin=1.5)
    assert warn["via_in_pad"]                       # the default places ground vias in the pads, as main does
    _intent(p, {"via_in_pad": "forbid"})
    rec = C.synthesize(p, tmp_path / "f.kicad_pcb", cell, board=b, fills={}, margin=1.5)
    assert rec["via_in_pad_mode"] == "forbid" and rec["via_in_pad"] == []


def test_escape_keeps_vias_off_own_pads_only_where_the_policy_says():
    from haslam.board.model import Board, Footprint, Pad, Rules, Stackup
    b = Board("", 0, rules=Rules(), stackup=Stackup(["F.Cu", "B.Cu"], [0.035, 0.035], [1.53], [4.2]))
    f = Footprint("U1", "PKG", "lib:QFN", "abc", 0, 0, 0, "F", False)
    f.pads = [Pad("9", "G", "smd", "rect", (2, 2), 0, 0, 0, 0, 0, ["F.Cu"])]
    b.footprints.append(f)
    window = box(-5, -5, 5, 5)

    def keepouts(policy, spec=(0.6, 0.3)):
        return [p.number for k, p, _c, _g in E.obstacles(b, {}, "G", window, allow_vip=policy, via_spec=spec)["F.Cu"]
                if k == "via_keepout"]

    assert keepouts(True) == [] and E.obstacles(b, {}, "G", window)["F.Cu"] == []     # default: as main
    assert keepouts(False) == ["9"]
    rule = {("U1", "9", "G"): dict(diameter_mm=0.6, drill_mm=0.3)}
    assert keepouts(rule) == [] and keepouts(rule, (0.5, 0.25)) == ["9"]


def test_thermal_vias_in_an_approved_pad_up_to_its_count():
    pad = box(140.0, 100.0, 143.0, 103.0)
    tp = [(SimpleNamespace(ref="UX"), SimpleNamespace(net="GND", number="9"), pad)]
    fills = {"GND": {"B.Cu": [box(135.0, 95.0, 150.0, 110.0)]}}
    pour = {"GND": box(137.0, 97.0, 146.0, 106.0)}
    board = SimpleNamespace(rules=SimpleNamespace(hole_to_hole=0.25, clearance=0.2, hole_clearance=0.25))
    info = dict(layer="F.Cu")
    approved = {("UX", "9", "GND"): dict(diameter_mm=0.6, drill_mm=0.3, max_new=2)}
    v = C.thermal_vias(board, info, fills, tp, 6, 0.6, 0.3, 0.2, pour, mode="forbid", approved=approved)
    inside = [q for q in v if pad.contains(Point(q[1], q[2]))]
    assert len(inside) == 2 and len(v) == 2       # the pad's approval caps it; the ring is not mixed in
    ring = C.thermal_vias(board, info, fills, tp, 4, 0.5, 0.25, 0.2, pour, mode="forbid", approved=approved)
    assert len(ring) == 4 and not any(pad.contains(Point(x, y)) for _n, x, y, _r in ring)   # another via size


def test_baseline_matches_net_position_and_drill(tmp_path):
    p = _board(tmp_path, human_via=True)
    b = load(p)
    (v,) = b.vias
    q = tmp_path / "moved.kicad_pcb"
    shutil.copy(p, q)
    moved = load(q)
    moved.vias[0].x += 0.0005
    assert assembly.added_vias(moved, b) == []
    moved.vias[0].x += 0.01
    assert len(assembly.added_vias(moved, b)) == 1
    moved.vias[0].x, moved.vias[0].drill = v.x, v.drill + 0.05
    assert len(assembly.added_vias(moved, b)) == 1
