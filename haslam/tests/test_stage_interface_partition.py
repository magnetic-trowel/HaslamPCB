# SPDX-License-Identifier: GPL-3.0-or-later
"""Optional Stage 08 cross-check. Isolated fixed losses, no TCR or background load."""

import numpy as np
import pytest
from haslam.stage import thermal
from shapely.geometry import box
from test_stage_thermal import fixture


@pytest.mark.parametrize("pitch", [0.25, 0.125, 0.0625])
def test_interface_partition(pitch):
    contact = pytest.importorskip("haslam.stage.contact_sheet")
    board, plan = fixture()
    board.tracks[0].width = 1.0
    plan["injection"] = {}
    scene = thermal.Scene(board, {}, plan, pitch=pitch, budget=100000)
    grid = scene.grid
    network = scene._network()
    sheet = contact.ContactSheet(
        box(2.5, 4.5, 9.5, 5.5),
        [box(x - 0.5, 4.5, x + 0.5, 5.5) for x in (3, 9)],
        pitch_mm=pitch,
        thickness_mm=0.035,
    )
    chunks = []
    r = sheet.solve(
        [[3.0, -3.0]],
        2e-4,
        lead_ohm=0.001,
        deposit=lambda xy, w: chunks.append((xy, w[:, 0])),
    )
    # Check this revision's callback convention before using its spatial packets.
    np.testing.assert_allclose(
        [w.sum() for _, w in chunks], [r.copper_W[0], *r.interface_W[0]], atol=1e-12
    )
    assert scene.refs == ["a", "b"]
    fields = []
    for fraction in (0.0, 0.5, 1.0):
        q = np.zeros_like(scene.q)
        for i, (xy, w) in enumerate(chunks):
            j, k = np.array([grid.cell(x, y) for x, y in xy]).T
            assert grid.active[j, k].all()
            np.add.at(q[0], (j, k), w * (fraction if i else 1.0))
        p = r.lead_W[0] + (1 - fraction) * r.interface_W[0]
        assert q.sum() + p.sum() == pytest.approx(r.total_W[0])
        t, junction = network.solve_j(q, p, scene.temps)
        cooling = plan["h"] * (grid.pitch * 1e-3) ** 2 * (t[0] + t[-1]).sum()
        assert cooling == pytest.approx(r.total_W[0], abs=1e-9)
        fields.append(np.r_[t.ravel(), junction])
        print(grid.pitch, fraction, q.sum(), p.sum(), t.max(), junction.max())
    np.testing.assert_allclose(fields[1], (fields[0] + fields[2]) / 2, atol=1e-9)
    assert fields[0][-1] > fields[2][-1]
