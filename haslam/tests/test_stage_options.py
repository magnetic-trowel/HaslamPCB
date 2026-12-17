# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
import json

from haslam.stage import options


def test_via_in_pad_default_warn(tmp_path, monkeypatch):
    monkeypatch.delenv("HASLAM_STAGE_VIA_IN_PAD", raising=False)
    assert options.via_in_pad(tmp_path / "b.kicad_pcb") == "warn"


def test_via_in_pad_from_intent_file(tmp_path):
    (tmp_path / "b.haslam_intent.json").write_text(json.dumps({"knobs": {"stage": {"via_in_pad": "forbid"}}}))
    assert options.via_in_pad(tmp_path / "b.kicad_pcb") == "forbid"


def test_via_in_pad_intent_dict_and_env(monkeypatch):
    assert options.via_in_pad(intent={"knobs": {"stage": {"via_in_pad": "allow"}}}) == "allow"
    monkeypatch.setenv("HASLAM_STAGE_VIA_IN_PAD", "forbid")
    assert options.via_in_pad() == "forbid"
    monkeypatch.setenv("HASLAM_STAGE_VIA_IN_PAD", "nonsense")
    assert options.via_in_pad() == "warn"


def test_intent_knob_wins_over_setting_and_env(tmp_path, monkeypatch):
    monkeypatch.setenv("HASLAM_STAGE_VIA_IN_PAD", "allow")
    assert options.via_in_pad() == "allow"
    assert options.via_in_pad(intent={"knobs": {"stage": {"via_in_pad": "forbid"}}}) == "forbid"
    (tmp_path / "b.kicad_pro").write_text(json.dumps({"text_variables": {"HASLAM_STAGE_VIA_IN_PAD": "forbid"}}))
    assert options.via_in_pad(tmp_path / "b.kicad_pcb") == "forbid"     # the project beats the environment


def test_exposed_pad_approvals_forbid_every_other_pad(monkeypatch):
    monkeypatch.setenv("HASLAM_STAGE_VIA_IN_PAD", "allow")
    intent = {"knobs": {"stage": {"via_in_pad": "allow", "exposed_pads": []}}}
    assert options.via_in_pad(intent=intent) == "forbid"
