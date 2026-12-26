# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
import json

import pytest

import critical_fixtures as F
from haslam.board.kicad_file import load
from haslam.board.model import Via
from haslam.route import lastmile
from haslam.route.critical_space import Space
from haslam.stage import options, via_policy


def test_project_warn_beats_forbid_environment_and_intent_beats_project(tmp_path, monkeypatch):
    p = tmp_path / "b.kicad_pcb"
    monkeypatch.setenv("HASLAM_STAGE_VIA_IN_PAD", "forbid")
    assert options.via_in_pad(p) == "forbid"
    p.with_suffix(".kicad_pro").write_text(json.dumps({"text_variables": {"HASLAM_STAGE_VIA_IN_PAD": "warn"}}))
    assert options.via_in_pad(p) == "warn"
    p.with_suffix(".haslam_intent.json").write_text(json.dumps({"knobs": {"stage": {"via_in_pad": "allow"}}}))
    assert options.via_in_pad(p) == "allow"


def test_final_inspection_on_attempted_stage_is_layer_and_pin_specific(tmp_path):
    b = load(F.write_board(tmp_path))
    cells = [dict(roles={"controller": ["U1"]}, nets={"vin": "VIN", "gnd": "GND", "vout": "+3V3"},
                  reason="host selected ordinary layout", used=False, offers=[{}])]
    pads = {(f.ref, p.number): p for f in b.footprints for p in f.pads}
    stage, ordinary = pads["U1", "4"], pads["U2", "4"]
    for i, (pad, offset) in enumerate([(stage, 0), (stage, .63), (stage, .73), (stage, .83), (ordinary, 0)]):
        b.vias.append(Via(str(i), pad.net, pad.x + offset, pad.y, .6, .3, ["F.Cu", "B.Cu"]))
    b.vias.append(Via("back", stage.net, stage.x, stage.y, .6, .3, ["In1.Cu", "B.Cu"], "blind"))

    def inspect(mode):
        return via_policy.audit(b, cells, intent={"knobs": {"stage": {"via_in_pad": mode}}})

    report = inspect("warn")
    assert report["complete"] and len(report["warnings"]) == 3
    assert all("U1.4" in msg for msg in report["warnings"])
    assert [c["kind"] for c in report["contacts"]] == ["center", "drill_only", "annulus_only"]
    assert inspect("allow") == dict(mode="allow", complete=True, contacts=[], warnings=[])
    assert not inspect("forbid")["complete"]
    assert not via_policy.audit(b, [])["contacts"]
    # A private control pulled to VIN. The other pad on the shared rail stays ordinary.
    pads["U1", "2"].net = pads["D1", "2"].net = "control"
    protected = via_policy.pins(b, cells)
    assert ("D1", "2") in protected and ("D1", "1") not in protected


def test_forbid_preserves_an_ordinary_escape_on_the_same_ground(tmp_path, monkeypatch):
    p = F.write_board(tmp_path)
    b = load(p)
    sp = Space(b, F.synth_info(b))
    monkeypatch.setenv("HASLAM_STAGE_VIA_IN_PAD", "forbid")
    protected = via_policy.repair_pins(b, p)
    assert ("U1", "4") in protected and ("U2", "4") not in protected
    pads = {it.owner: it for it in sp.pads}

    def blocked(ref):
        pad = pads[ref, "4"]
        return any(v[0] is pad for v in sp.via_violations("GND", *pad.pos))

    assert blocked("U1") and blocked("U2")
    with pytest.raises(RuntimeError):
        with lastmile._pad_retry(sp, "GND", protected) as retry:
            assert retry and blocked("U1") and not blocked("U2")
            raise RuntimeError
    assert blocked("U1") and blocked("U2")
    with lastmile._pad_retry(sp, "Net-(U1-SW)", protected) as retry:
        assert not retry


@ pytest.mark.parametrize("mode,relax", [("warn", True), ("allow", True), ("forbid", False)])
def test_lastmile_retry_respects_project_mode(tmp_path, monkeypatch, mode, relax):
    p = F.write_board(tmp_path)
    p.with_suffix(".haslam_intent.json").write_text(json.dumps({"knobs": {"stage": {"via_in_pad": mode}}}))
    b = load(p)
    info = F.synth_info(b)
    attempts = []

    def no_route(gr, sp, net, *args):
        attempts.append(sp.via_in_pad)

    monkeypatch.setattr(lastmile, "_join", no_route)
    lastmile.close(p, info, Space(b, info).plan, [], tmp_path / "out.kicad_pcb",
                   nets=["Net-(U1-SW)"], log=lambda *a: None)
    assert attempts and not attempts[0] and any(attempts) == relax
