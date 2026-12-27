# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Refill enumeration and net names cannot decide ownership of a tied cell."""
from itertools import permutations
from types import SimpleNamespace

import numpy as np
from shapely.geometry import box

from haslam.board.model import Stackup
from haslam.em.kicad import BoardMesh


def test_refill_permutations_and_renames_give_identical_raster():
    board = SimpleNamespace(tracks=[], vias=[], footprints=[], zones=[],
                            stackup=Stackup(["F.Cu", "B.Cu"], [.035, .035], [1.], [4.]))
    # The two top nets each occupy 40% of the middle cell while clearance
    # remains positive. Include disconnected islands and a second layer.
    shapes = [[box(0., 0., 1.4, 1.), box(.2, 2., .8, 3.)],
              [box(1.6, 0., 3., 1.), box(2.2, 2., 2.8, 3.)],
              [box(0., 0., 3., 3.)]]
    reference = None
    for names in (["A", "B", "G"], ["Z", "A", "B"]):
        for order in permutations(range(3)):
            for rev in (False, True):
                fills = {names[i]: {"B.Cu" if i == 2 else "F.Cu":
                                    [g.reverse() for g in reversed(shapes[i])] if rev else shapes[i]}
                         for i in order}
                m = BoardMesh(None, (0., 0., 3., 3.), 1., b=board, fills=fills).m
                assert list(fills) == [names[i] for i in order]
                assert m.lab[0, 0, 1] >= 0 and set(m.nets) == set(names)
                signature = ([names.index(n) for n in m.nets], m.lab, m.cov)
                if reference is None:
                    reference = signature
                assert all(np.array_equal(a, b) for a, b in zip(reference, signature))
