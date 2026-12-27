# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Only the coarse truncation probe inherits the board's grid phase."""
from types import SimpleNamespace

import pytest

from haslam.excite import hotloop as hl


@ pytest.mark.parametrize("board,window,pitch,expected", [
    ((-.5, 0., 29., 20.), (10.4, 2.195, 21.66, 15.33), .24, (10.3, 2.16, 21.82, 15.36)),
    ((91.275, 65.126, 118.175, 80.6), (95.9335, 65.126, 113.506, 77.156), .24,
     (95.835, 65.126, 113.595, 77.366)),
    ((-1.1, -.3, 5.07, 3.12), (-1.1, -.3, 5.07, 3.12), .2, (-1.1, -.3, 5.07, 3.12)),
])
def test_coarse_cover_is_idempotent_and_clipped(board, window, pitch, expected):
    aligned = hl._coarse_window(window, board, pitch)
    assert aligned == pytest.approx(expected)
    assert hl._coarse_window(aligned, board, pitch) == aligned


def test_truncation_uses_board_phase_without_moving_fine_solve(monkeypatch):
    b = SimpleNamespace(stackup=SimpleNamespace(gaps=[1.]))
    bm = SimpleNamespace(fills={})
    src = SimpleNamespace(kind="cell", name="source", meta={})
    obs = SimpleNamespace(kind="overshoot", meta={"source": src.name})
    board = (-.5, 0., 29., 20.)
    window = (10.4, 2.195, 21.66, 15.33)
    monkeypatch.setattr(hl, "window_pads", lambda *a, **kw: [])
    monkeypatch.setattr(hl, "_pad_box", lambda *a: window)
    monkeypatch.setattr(hl, "MARGIN_MM", 0.)
    monkeypatch.setattr(hl, "MARGIN_H", 0.)
    calls = []

    def solve(path, b, bd, s, o, win, pitch, nsub, fills, freqs, skin, log, edge, **kwargs):
        calls.append((win, pitch, skin))
        z = {f: .004 + 0j for f in freqs}
        info = dict(lcu={edge: (1.25 if skin else 1.31) * 1e-9}, rcu={f: .004 for f in freqs}, dropped=0.)
        return z, info, SimpleNamespace(nx=2, ny=2, layers=[0, 1])

    monkeypatch.setattr(hl, "_solve_window", solve)
    cps = {src.name: [{("x", "I_A"): .25, ("x", "t_i_s"): 1e-9}]}
    row, = hl.cell_rows(None, b, None, bm, [src], [obs], cps, {src.name: dict(fund=1e6, edge=1e7)},
                        board, 2, pitch=.12, global_pitch=.24, global_pairs={src.name: (1.3e-9, .004 + 0j)})
    assert calls[0] == (window, .12, True)
    assert calls[1][0] == pytest.approx((10.3, 2.16, 21.82, 15.36))
    assert calls[1][1:] == (.24, False)
    assert row["window"]["coarse_box"] == list(calls[1][0])
    assert row["window"]["L_raw_nH"] == 1.25 and row["window"]["trunc_L_nH"] == -.01
    assert row["L_loop_nH"] == 1.24
