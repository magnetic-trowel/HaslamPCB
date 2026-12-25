# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Anchor check 4: haslam.em.thermal on the 15 measured regulator boards of TI SLVAE85A.

The predicted junction-to-ambient resistance is below TI's on 11 of the 15, by 28 to 39 % on four of the five TO-252
boards (docs/research/physics/anchors-2611.md, check 4). That is no statement about the copper's temperature: part of the
gap must lie in the package path or in the measurement, and against another TI tab part (TL1963A) an earlier
version of the solver read 27 to 56 % above. Only the copper temperature measured beside the tab would separate the causes. No test here bounds the
error: they hold the data, the board drawings and the order, and pin the model's own values, so a change of the thermal
model shows up here and is judged against the measurement again (run the script at 0.25 mm, update the page)."""
import importlib.util
from pathlib import Path

import numpy as np
import pytest

spec = importlib.util.spec_from_file_location(
    "board_theta_ja", Path(__file__).resolve().parents[2] / "tools" / "research" / "physics" / "anchors" / "board_theta_ja.py")
B = importlib.util.module_from_spec(spec)
spec.loader.exec_module(B)

# the model at 0.5 mm cells (coarse: 20 s a package, not the values to quote), K/W, layouts in B.LAYOUTS' order
MODEL_HALF_MM = {
    "WSON": (170.7, 70.4, 64.0, 53.7, 50.7),
    "TO-252": (86.6, 26.9, 20.1, 19.3, 16.3),
    "SOT-23": (198.0, 121.0, 117.7, 97.9, 93.4),
}


@pytest.mark.parametrize("pk", B.MEASURED)
def test_stated_resistances_are_the_slopes_of_the_stated_points(pk):
    for theta, pts in zip(B.MEASURED[pk], B.TABLE_B1[pk]):
        p, t = np.array(pts, float).T
        assert -np.polyfit(p, t, 1)[0] == pytest.approx(theta, rel=.03)


@pytest.mark.parametrize("pk", B.MEASURED)
def test_drawn_copper_has_the_stated_areas(pk):
    """In2 of report Table 1-1: copper joined to the ground pad, and the rest of the inner and bottom layers."""
    def areas(layout):
        per, _t, _v = B.copper(pk, layout)
        gnd = sum(l["GND"].area for l in per[1:] if "GND" in l)
        return gnd / 645.16, sum(g.area for l in per[1:] for n, g in l.items() if n != "GND") / 645.16
    joined, apart = areas("disconnected")
    assert apart == pytest.approx(16.8, rel=.02) and joined < .2
    joined, apart = areas("high-K")
    assert (joined, apart) == (pytest.approx(10.2, rel=.03), pytest.approx(8.53, rel=.03))


@pytest.mark.parametrize("pk", B.MEASURED)
def test_pads_and_lands_are_on_the_net_of_their_track(pk):
    """Copper conducts between cells of one net only: a pad on a net of its own is cut off from the track that feeds it
    (it read WSON-6 1S0P 230 K/W instead of 177)."""
    per, tracks, _v = B.copper(pk, "1S0P")
    for net, layer, pts, w in tracks:
        track = B.LineString(pts).buffer(w / 2)
        if layer == 0:
            assert [n for n, g in per[0].items() if n != net and g.intersects(track)] == [], net


@pytest.mark.parametrize("pk", B.MEASURED)
def test_model_ranks_the_boards_as_measured_and_keeps_its_values(pk):
    got = [B.theta_ja(pk, l, 0.5) for l in B.LAYOUTS]
    assert B.misordered(B.MEASURED[pk], got) == []
    assert got == pytest.approx(MODEL_HALF_MM[pk], rel=.02)
