# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""lastmile.widths_of: the class width, then HASLAM_LM_WIDTH_STEPS fractions of it, then the minimum."""
from haslam.route import lastmile


class _Space:
    cu = ["F.Cu", "B.Cu"]

    def __init__(self, mn, opt):
        self.lim = (mn, opt, None)

    def width_limits(self, net, layer):
        return self.lim


def test_without_steps_a_join_tries_the_class_width_then_the_minimum(monkeypatch):
    monkeypatch.delenv("HASLAM_LM_WIDTH_STEPS", raising=False)
    assert lastmile.widths_of(_Space(0.127, 1.4), "VBAT") == [1.4, 0.127]


def test_steps_put_fractions_of_the_class_width_between_it_and_the_minimum(monkeypatch):
    monkeypatch.setenv("HASLAM_LM_WIDTH_STEPS", "0.5,0.75,junk,1.5")
    assert lastmile.widths_of(_Space(0.127, 1.4), "VBAT") == [1.4, 1.05, 0.7, 0.127]


def test_a_step_at_or_below_the_minimum_is_left_out(monkeypatch):
    monkeypatch.setenv("HASLAM_LM_WIDTH_STEPS", "0.75,0.5")
    assert lastmile.widths_of(_Space(0.127, 0.2), "SIG") == [0.2, 0.15, 0.127]
