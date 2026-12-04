# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""A placement or routing limit given to haslam.joint (--set KEY=VALUE, KEY a haslam.route.constraints.DEFAULTS key)
reaches every stage through the project of the stages' working input, whatever options dict a stage is handed
(pdist-pd2: width_drop given only to the placer never reached the routing plan)."""
import json

from haslam.joint.stages import HaslamStages
from haslam.route import constraints as CN

BOARD = '(kicad_pcb (version 20240108) (generator "test"))\n'


def _board(tmp_path, project=None):
    b = tmp_path / "in" / "board.kicad_pcb"
    b.parent.mkdir()
    b.write_text(BOARD)
    if project is not None:
        b.with_suffix(".kicad_pro").write_text(json.dumps(project))
    return b


def test_write_settings_round_trips_through_setting(tmp_path):
    b = _board(tmp_path)
    tv = CN.write_settings(b, {"width_current_margin": 3, "power_pull": "bulk", "current_margin_not_a_limit": 3})
    assert tv == {"HASLAM_WIDTH_CURRENT_MARGIN": "3", "HASLAM_POWER_PULL": "bulk"}
    assert CN.setting("width_current_margin", b, {}) == 3.0
    assert CN.setting("power_pull", b, {}) == "bulk"


def test_explicit_setting_overrides_the_projects_own(tmp_path):
    b = _board(tmp_path, {"text_variables": {"HASLAM_WIDTH_CURRENT_MARGIN": "0", "OTHER": "x"}, "board": {"k": 1}})
    CN.write_settings(b, {"width_current_margin": 3})
    pro = json.loads(b.with_suffix(".kicad_pro").read_text())
    assert pro["text_variables"] == {"HASLAM_WIDTH_CURRENT_MARGIN": "3", "OTHER": "x"} and pro["board"] == {"k": 1}


def test_stages_carry_limits_to_every_consumer(tmp_path):
    b = _board(tmp_path, {"text_variables": {"KEEP": "1"}})
    st = HaslamStages(b, tmp_path / "wd", opts={"width_current_margin": 3, "bridge.neckdown": True, "keep": True})
    # every stage starts from st.input: a consumer handed no options at all still reads the limit
    assert st.input != b.resolve() and st.input.parent == (tmp_path / "wd").resolve()
    assert CN.setting("width_current_margin", st.input, {}) == 3.0
    assert json.loads(st.input.with_suffix(".kicad_pro").read_text())["text_variables"]["KEEP"] == "1"
    assert st.source == b.resolve()
    # the caller's own project is never written
    assert "HASLAM_WIDTH_CURRENT_MARGIN" not in json.loads(b.with_suffix(".kicad_pro").read_text())["text_variables"]


def test_no_limits_no_copy(tmp_path):
    b = _board(tmp_path)
    st = HaslamStages(b, tmp_path / "wd", opts={"keep": True, "bridge.neckdown": True})
    assert st.input == b.resolve() and st.settings == {}
