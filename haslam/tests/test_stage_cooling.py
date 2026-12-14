# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
import json

import numpy as np
import pytest

from haslam.stage.cooling import diagnose


def plan(**overrides):
    return dict(parts={"a": dict(W=.1, slope=.01, R=20., sink_G=0.)},
                area=1000., h=10.) | overrides


def test_package_floor_and_threshold():
    d = diagnose(plan())
    assert d["state"] == "not_ruled_out" and not d["verified"]
    assert d["package_floor_W"] == pytest.approx(.125)
    assert d["stability_threshold_W_K"] == pytest.approx(.0125)
    assert d["minimum_h_W_m2K"] == pytest.approx(6.25)
    assert diagnose(plan(h=6.))["state"] == "unstable_even_with_ideal_spreading"
    assert diagnose(plan(), goal=5.)["state"] == "insufficient_surface_cooling"


@pytest.mark.parametrize("h", [1., 5., 10., 20., 50.])
def test_bound_against_independent_network(h):
    # Two board nodes joined by a copper strap. Each has its own package.
    p = plan(h=h)
    p["parts"]["b"] = dict(W=.05, slope=.008, R=10.)
    d = diagnose(p)
    for strap in (.0001, .1, 100.):
        g = h*.001
        k = np.array([[g+strap+.05, -strap, -.05, 0],
                      [-strap, g+strap+.1, 0, -.1],
                      [-.05, 0, .05-.01, 0], [0, -.1, 0, .1-.008]])
        if d["state"] == "unstable_even_with_ideal_spreading":
            assert np.linalg.eigvalsh(k)[0] < 0
        elif np.linalg.eigvalsh(k)[0] > 0:
            t = np.linalg.solve(k, [0., 0., .1, .05])
            assert g * sum(t[:2]) >= d["package_floor_W"]


def test_cooling_exclusions_and_unknowns():
    assert diagnose(plan(parts={}))["state"] == "unknown_sources"
    assert diagnose(plan(sinks=[{}]))["state"] == "requires_sink_model"
    assert diagnose(plan(area=0))["state"] == "invalid_boundary"
    p = plan(unknown=["load"])
    assert diagnose(p)["unknown"] == ["load"]
    for slope, expected in [(-1., "unsupported_package"), (.05, "junction_feedback_limit")]:
        p["parts"]["a"]["slope"] = slope
        d = diagnose(p)
        assert d["state"] == expected
        json.dumps(d, allow_nan=False)
