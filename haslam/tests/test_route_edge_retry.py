# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""An off-axis contact is allowed only if the connection itself is legal."""
import inspect

import numpy as np
from shapely.geometry import Point, box

from haslam.route import lastmile as L
from haslam.route.critical_grid import Anchor, Grid


class _Channel:
    max_need = .4
    pad_overlap = .05
    via_in_pad = False

    def track_violations(self, net, layer, width, start, end, **kw):
        # Only an exit near the top-right corner fits.
        return not (layer == "F.Cu" and min(start[0], end[0]) > .7 and min(start[1], end[1]) > .9)


def _launch(router, layer, cell, space):
    pad = Anchor(box(.01, .01, .99, .99), (layer,), (.5, .5))
    grid = Grid(0, 0, 1.5, 1.5, .05)
    cost = np.full((1, grid.ny, grid.nx), np.inf)
    cost[0, cell[1], cell[0]] = 1
    gr = router.__new__(router)
    gr.sp = space
    return gr._escapes(grid, "n", .15, pad, layer, 0, cost, grid.nx * grid.ny)


def test_orthogonal_escape_fails_but_offset_contact_has_copper_overlap():
    sp = _Channel()
    assert not _launch(L._SoftRouter, "F.Cu", (15, 21), sp)
    [(k, [start])] = _launch(L._EdgeRouter, "F.Cu", (15, 21), sp)
    assert k == 21*31 + 15
    assert box(.01, .01, .99, .99).contains(Point(start))
    assert not sp.via_in_pad
    assert inspect.signature(L.close).parameters["edge_retry"].default is False


def test_wrong_layer_blocked_and_remote_cells_stay_unavailable():
    sp = _Channel()
    assert not _launch(L._EdgeRouter, "B.Cu", (15, 21), sp)
    assert not _launch(L._EdgeRouter, "F.Cu", (11, 21), sp)
    assert not _launch(L._EdgeRouter, "F.Cu", (15, 29), sp)
    sp.pad_overlap = .2
    assert not _launch(L._EdgeRouter, "F.Cu", (15, 21), sp)
