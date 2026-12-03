# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The declared reflow process: fab profile "assembly" entries and board spec fields -> project text variables."""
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
