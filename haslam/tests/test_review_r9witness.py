# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Geometric witnesses localize exposure without granting edit permission."""
from collections import defaultdict
import json
from types import SimpleNamespace as Obj
import unittest

import shapely as sh

from haslam.review.witness import witness


class WitnessTests(unittest.TestCase):
    def setUp(self):
        self.s = Obj(board=Obj(tracks=[], vias=[], zones=[]), z={"F.Cu":.02, "B.Cu":1.56},
                     thickness={"F.Cu":.04, "B.Cu":.04}, _electrodes={}, _shapes=defaultdict(list),
                     _strokes=defaultdict(list), _holes=[])
        self.nodes = 0

    def put(self, net, shape, *, layer="F.Cu", contact=None, stroke=None):
        self.nodes += 1
        self.s._shapes[layer].append((net, shape, self.nodes))
        if contact:
            self.s._electrodes[self.nodes] = contact
        if stroke:
            t = Obj(uuid=stroke, start=(2., .5), end=(4., .5), width=.2, mid=None,
                    locked=False, layer=layer, net=net)
            self.s._strokes[net, layer].append((t, shape))
            self.s.board.tracks.append(t)

    def test_fixed_gap_and_exposed_escape_are_distinct(self):
        self.put("sense", sh.box(0,0,1,1), contact="U1.1")
        self.put("BST", sh.box(1.5,0,2.5,1), contact="U1.2")
        self.put("BST", sh.box(2,.4,4,.6), stroke="b")
        self.put("SW", sh.box(5,1,6,2))
        first = witness(self.s, ["SW", "BST"], "sense", preserve=["sense"])
        self.assertEqual(first, witness(self.s, ["BST", "SW"], "sense"))
        pair = first["lateral"]
        self.assertEqual(pair["aggressor"], "BST")
        self.assertEqual(pair["gap_mm"], .5)
        self.assertEqual(pair["target"]["contact"], "U1.1")
        self.assertEqual(pair["escape"]["uuid"], "b")
        self.assertEqual(pair["escape"]["gap_mm"], 1.5)
        self.assertEqual(pair["escape"]["ends_mm"], [(2.,.5),(4.,.5)])
        self.assertFalse(self.s.board.tracks[0].locked)
        json.dumps(first, allow_nan=False)

    def test_whole_source_net_guards(self):
        self.put("sense", sh.box(0,0,1,1), contact="via(0.5,0.5)")
        self.put("SW", sh.box(2,.4,4,.6), stroke="s")
        for kind in ("tracks", "vias", "zones", "preserve"):
            with self.subTest(kind=kind):
                if kind != "preserve":
                    getattr(self.s.board,kind).append(Obj(net="SW", locked=True))
                result = witness(self.s, "SW", "sense", preserve=["SW"] if kind=="preserve" else [])
                self.assertTrue(result["lateral"]["preserve_source"])
                self.assertNotIn("offset", result["try"])
                if kind != "preserve":
                    getattr(self.s.board,kind).pop()

    def test_largest_projected_patch_drilled_once(self):
        self.put("sense", sh.box(0,0,6,2))
        for _ in range(2):
            self.put("SW", sh.box(0,0,2,2), layer="B.Cu")
        self.put("SW", sh.box(4,0,5,1), layer="B.Cu")
        self.s._holes.append(sh.box(.5,.5,1.5,1.5))
        pair = witness(self.s, "SW", "sense")["broadside"]
        self.assertEqual(pair["projected_mm2"], 3.)
        self.assertAlmostEqual(pair["face_gap_mm"], 1.5)
        self.assertEqual(pair["source"]["layer"], "B.Cu")
        self.assertFalse(self.s._holes[0].contains(sh.Point(pair["source"]["xy_mm"])))

    def test_offset_and_missing_copper(self):
        self.put("sense", sh.box(0,0,1,1))
        self.put("SW", sh.box(2,0,3,1), layer="B.Cu")
        r = witness(self.s, "SW", "sense")
        self.assertEqual(r["offset"]["gap_mm"], 1.)
        self.assertNotIn("broadside", r)
        self.assertIn("unavailable", witness(self.s, ["SW","missing"], "sense"))
        self.assertIn("unavailable", witness(self.s, "sense", "sense"))
