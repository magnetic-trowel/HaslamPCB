# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
import json

from haslam.stage import options


def test_via_in_pad_default_forbid(tmp_path, monkeypatch):
    monkeypatch.delenv("HASLAM_STAGE_VIA_IN_PAD", raising=False)
    assert options.via_in_pad(tmp_path / "b.kicad_pcb") == "forbid"


def test_via_in_pad_from_intent_file(tmp_path):
    (tmp_path / "b.haslam_intent.json").write_text(json.dumps({"knobs": {"stage": {"via_in_pad": "forbid"}}}))
    assert options.via_in_pad(tmp_path / "b.kicad_pcb") == "forbid"


def test_via_in_pad_intent_dict_and_env(monkeypatch):
    assert options.via_in_pad(intent={"knobs": {"stage": {"via_in_pad": "allow"}}}) == "allow"
    monkeypatch.setenv("HASLAM_STAGE_VIA_IN_PAD", "forbid")
    assert options.via_in_pad() == "forbid"
    monkeypatch.setenv("HASLAM_STAGE_VIA_IN_PAD", "nonsense")
    assert options.via_in_pad() == "forbid"


def test_legacy_overrides_cannot_authorize(tmp_path, monkeypatch):
    monkeypatch.setenv("HASLAM_STAGE_VIA_IN_PAD", "allow")
    for value in ("warn", "yes", True, None):
        assert options.via_in_pad(intent={"knobs": {"stage": {"via_in_pad": value}}}) == "forbid"
    (tmp_path / "b.haslam_intent.json").write_text("{")
    assert options.via_in_pad(tmp_path / "b.kicad_pcb") == "forbid"
