# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Which fab profile a board gets, and the declared reflow process: fab profile "assembly" entries and board spec fields -> project text variables."""
from types import SimpleNamespace

from haslamsynth import fab as FAB


def test_no_declared_process():
    assert FAB.process_variables(FAB.load(FAB.DEFAULT)) == {}
    assert FAB.process_variables(None, SimpleNamespace(reflow_ramp_k_s=None, reflow_pasty_k=None)) == {}


def test_profile_then_board_spec_wins():
    prof = {"assembly": {"reflow_ramp_k_s": [1.5, "assembler's profile"], "reflow_pasty_k": [3.0, "SAC0307"]}}
    assert FAB.process_variables(prof) == {"HASLAM_REFLOW_RAMP": "1.5", "HASLAM_REFLOW_PASTY_K": "3"}
    bs = SimpleNamespace(reflow_ramp_k_s=1.0, reflow_pasty_k=None)
    assert FAB.process_variables(prof, bs) == {"HASLAM_REFLOW_RAMP": "1", "HASLAM_REFLOW_PASTY_K": "3"}


def spec(layers, oz, name=""):
    return SimpleNamespace(name="main", layers=layers, copper_oz=oz, fab=name)


def test_the_profile_follows_layers_and_copper():
    """A 2 oz board used to get the 1 oz, 2-layer limits: 0.127 mm tracks where JLC needs 0.16 mm."""
    got = {(n, oz): FAB.for_board(spec(n, oz))[0]["name"] for n in (2, 4, 6) for oz in (1.0, 2)}
    assert got == {(2, 1.0): "jlc-2layer-1oz", (4, 1.0): "jlc-4layer-1oz", (6, 1.0): "jlc-4layer-1oz",
                   (2, 2): "jlc-2layer-2oz", (4, 2): "jlc-4layer-2oz", (6, 2): "jlc-4layer-2oz"}
    fab_min = {"jlc-2layer-1oz": 0.10, "jlc-4layer-1oz": 0.09, "jlc-2layer-2oz": 0.16, "jlc-4layer-2oz": 0.15}
    assert set(FAB.names()) == set(fab_min)
    for n, mm in fab_min.items():
        r = FAB.board_rules(FAB.load(n))
        assert r["min_track_width"] >= mm and r["min_clearance"] >= mm
    prof, problem = FAB.for_board(spec(2, 3.5))
    assert prof is None and "no fab profile covers board main (2 layers, 3.5 oz)" in problem


def test_a_named_profile_for_another_build_is_reported():
    prof, problem = FAB.for_board(spec(4, 2.0, "jlc-2layer-1oz"))
    assert prof["name"] == "jlc-2layer-1oz" and "is for 1-2 layers at 1 oz" in problem
    assert FAB.for_board(spec(2, 1.0, "jlc-2layer-1oz"))[1] is None and FAB.for_board(None) == (None, None)
