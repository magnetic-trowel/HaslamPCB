# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.excite.hotloop.window_pads: which far parts leave a cell's window (FAR_MM), on a stub circuit."""
from types import SimpleNamespace
import math

import numpy as np

from haslam.excite import hotloop as HL


def test_field_window_contains_a_major_arc_without_an_outline():
    from haslam.excite.evaluate import board_window

    def on_circle(deg):
        a = math.radians(deg)
        return 10 * math.cos(a), 10 * math.sin(a)

    for angles in [(0, 140, 280), (280, 140, 0)]:
        s, m, e = map(on_circle, angles)
        arc = SimpleNamespace(start=s, mid=m, end=e, width=.2)
        x0, y0, x1, y1 = board_window(SimpleNamespace(footprints=[], tracks=[arc]))
        assert x0 <= -10.6 and y0 <= -10.6 and x1 >= 10.6 and y1 >= 10.6


def test_unconverged_harmonic_does_not_return_resistance(monkeypatch):
    from haslam.em import solve
    from haslam.excite.evaluate import _board_R_rows

    source = SimpleNamespace(name="cell")
    circuit = _Circuit({"A": 1.}, {})
    bm = SimpleNamespace(m=SimpleNamespace(terminals={"A"}))
    net = SimpleNamespace(R=np.array([.001]), off={"l": 1})
    original = net.R
    monkeypatch.setattr(HL, "_skin_R", lambda *_: 2 * original)

    def harmonic(mesh, injections, frequency, **kwargs):
        return [({"A": 0.}, dict(unbalanced=0, converged=frequency < 3e6, I=np.array([10.])))]

    monkeypatch.setattr(solve, "potentials_many", harmonic)
    rows, why = _board_R_rows(SimpleNamespace(circuit=circuit), bm, net, None, source, 1e6, "J", 1)
    assert rows is None and "did not converge" in why
    assert net.R is original


class _Circuit:
    """solve() -> the cell's pad currents: J on every pad, Ja on the pads outside the copper model."""

    def __init__(self, J, Ja):
        self.J, self.Ja = J, Ja

    def solve(self, f, sources):
        return {sources[0].name: dict(J=dict(self.J), Ja=dict(self.Ja))}


def _bd(J, Ja, xy):
    return SimpleNamespace(circuit=_Circuit(J, Ja), pad_xy=xy, cell_refs={"buck:U1": {"U1", "C1"}})


def _run(monkeypatch, J, Ja, xy):
    monkeypatch.setattr(HL.O, "pattern", lambda bd, o, f, active=False: {})
    s = SimpleNamespace(name="cell:buck:U1", meta={"cell": "buck:U1"})
    return {p.rsplit(".", 1)[0] for p in HL.window_pads(_bd(J, Ja, xy), s, None, [1e6], own=True)}


# U1 and C1 (its own loop) at x 0-2 mm; C9 (a lumped decoupler) and J1 (a connector: current enters there) 30 mm away
XY = {"U1.1": (0, 0), "U1.2": (2, 0), "C1.1": (0, 1), "C1.2": (2, 1), "C9.1": (30, 0), "C9.2": (31, 0),
      "J1.1": (30, 5), "J1.2": (31, 5)}


def test_far_lumped_part_leaves_the_window(monkeypatch):
    J = {"U1.1": -1.0, "U1.2": 1.0, "C1.1": 0.8, "C1.2": -0.8, "C9.1": 0.2, "C9.2": -0.2}
    Ja = {"U1.1": -1.0, "U1.2": 1.0}
    assert _run(monkeypatch, J, Ja, XY) == {"U1", "C1"}


def test_far_injection_part_stays(monkeypatch):
    # the loop closes through the connector 30 mm away: left out, the window solve would lose that current outright
    J = {"U1.1": -1.0, "U1.2": 1.0, "C1.1": 0.4, "C1.2": -0.4, "J1.1": 0.6, "J1.2": -0.6}
    Ja = {"U1.1": -1.0, "U1.2": 1.0, "J1.1": 0.6, "J1.2": -0.6}
    assert _run(monkeypatch, J, Ja, XY) == {"U1", "C1", "J1"}


def test_without_cell_refs_every_share_part_stays(monkeypatch):
    J = {"U1.1": -1.0, "U1.2": 1.0, "C9.1": 0.2, "C9.2": -0.2}
    monkeypatch.setattr(HL.O, "pattern", lambda bd, o, f, active=False: {})
    bd = _bd(J, {}, XY)
    bd.cell_refs = {}
    s = SimpleNamespace(name="cell:buck:U1", meta={"cell": "buck:U1"})
    assert {p.rsplit(".", 1)[0] for p in HL.window_pads(bd, s, None, [1e6], own=True)} == {"U1", "C9"}
