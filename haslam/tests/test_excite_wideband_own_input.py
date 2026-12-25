# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.excite.wideband leaves a cell's own input pin to the cell's overshoot, as haslam.excite.evaluate does."""


def test_wideband_leaves_a_cells_input_pin_to_its_overshoot(tmp_path, monkeypatch):
    from hotloop_fixtures import plane_fills, write_hotloop_board
    from haslam.excite import wideband as W
    from haslam.route import critical_recheck
    monkeypatch.setattr(critical_recheck, "fills_of", lambda path: plane_fills())
    r = W.evaluate(str(write_hotloop_board(tmp_path)), pitch=0.5, nsub=1, n_corners=4, capacitive=False,
                   log=lambda *a: None)
    rows = {(h["observer"], h["source"]) for h in r["harms"]}
    cell = next(s for o, s in rows if o.startswith("overshoot:"))
    assert not [o for o, s in rows if o.startswith("supply:U1:VIN") and s == cell]
