# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Schematic evidence and independent pickup geometry regressions."""
from pathlib import Path
from types import SimpleNamespace as Obj
import tempfile
import unittest

from contracts import CASES, observations, save
from pilot_parity9 import pickup


def part(ref, category, nets, names=(), dnp=False):
    pins={str(i+1):dict(net=net,name=names[i] if names else str(i+1))
          for i,net in enumerate(nets)}
    return dict(ref=ref,category=category,pins=pins,dnp=dnp)


def schematic(fixed=False):
    nodes=["SW","GND","BST","VOUT" if fixed else "TAP"]
    parts=[part("U1","ic",nodes,("SW","GND","BST","FB")),
           part("Ca","capacitor_ceramic",("SW","BST")),
           part("Hi","resistor",("VOUT","TAP")),
           part("Lo","resistor",("GND","TAP"))]
    case = Obj(part="TestRegulator",vendor_sheet="test")
    parts[0]["mpn"]=case.part
    return dict(parts=parts),case


class ObservationTest(unittest.TestCase):
    def test_distinct_requests_and_chips(self):
        for field in ("part","prompt_blob","slug"):
            self.assertEqual(len(CASES),len({getattr(c,field) for c in CASES.values()}))
        self.assertEqual(1,sum(c.split=="pilot" for c in CASES.values()))
        self.assertGreaterEqual(sum(c.split=="holdout" for c in CASES.values()),3)
        self.assertTrue(any(c.split=="replication" for c in CASES.values()))

    def test_feedback_and_bootstrap(self):
        doc=observations(*schematic())
        self.assertEqual(doc["victims"],["TAP"])
        self.assertEqual(doc["followers"],["BST"])
        self.assertEqual(observations(*schematic(True))["victims"],[])

    def test_reject_unverified_declarations(self):
        for i in (1,2,3):
            data,case=schematic()
            data["parts"][i]["dnp"]=True
            with self.assertRaises(ValueError):
                observations(data,case)
        data,case=schematic()
        data["parts"][1]["pins"]["1"]["net"]="VOUT"
        with self.assertRaises(ValueError):
            observations(data,case)


class PickupTest(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.data=Path(t.name)
        save(self.data/"operating.json",dict(controller="U1",pins={"FB":"U1.4"},vout="VOUT"))
        save(self.data/"roles.json",dict(compact=["SW"]))
        pin = Obj(number="4",net="FB",pinfunction="FB",layers=[])
        self.board=Obj(stackup=Obj(copper=["F.Cu","B.Cu"]),zones=[],tracks=[],vias=[],
                       footprints=[Obj(ref="U1",x=0,y=0,rot=0,side="F",pads=[pin])])

    def add(self,net,y=0,layer="F.Cu"):
        self.board.tracks.append(Obj(net=net,start=(0,y),end=(10,y),width=0.2,layer=layer,mid=None))

    def test_parallel_clearance_and_overlay(self):
        self.add("SW")
        self.add("FB",1)
        row=pickup(self.board,self.data,None,None,None)["all"]
        self.assertAlmostEqual(row["trace_gap_mm"],0.8)
        self.assertAlmostEqual(row["proximity"],10/0.8)
        self.assertEqual(row["broadside_overlap_mm2"],0.)
        self.add("SW",1,"B.Cu")
        row=pickup(self.board,self.data,None,None,None)["all"]
        self.assertAlmostEqual(row["proximity"],10/0.8)
        self.assertAlmostEqual(row["broadside_overlap_mm2"],2.031416,places=4)

    def test_bootstrap_counts_as_adjacent_aggressor(self):
        self.add("SW")
        self.add("FB",3)
        self.add("BOOSTED",2)
        self.board.footprints[0].pads.append(Obj(number="6",net="BOOSTED",pinfunction="BOOT",layers=[]))
        row=pickup(self.board,self.data,None,None,None)
        self.assertAlmostEqual(row["sw"]["trace_gap_mm"],2.8)
        self.assertAlmostEqual(row["all"]["trace_gap_mm"],.8)
        self.assertGreater(row["all"]["proximity"],row["sw"]["proximity"])
        stroke=row["all"]["most_exposed_stroke"]
        self.assertEqual(stroke["aggressor"],"BOOSTED")
        self.assertEqual(stroke["layer"],"F.Cu")
        self.assertAlmostEqual(stroke["aggressor_edge_mm"][1],2.1)
        self.assertAlmostEqual(stroke["closest_centerline_mm"][1],3.)
        self.assertAlmostEqual(stroke["share_of_proximity"],1.)

    def test_named_artwork_and_via_holes(self):
        from shapely import box
        self.board.copper={"SW":{"F.Cu":[box(0,0,1,1)]}}
        self.board.vias=[Obj(net="SW",x=.5,y=.5,size=.8,drill=.4,
                             layers=self.board.stackup.copper)]
        row=pickup(self.board,self.data,None,None,None)["all"]
        # A square on the front and an annulus on the back, drilled through both.
        self.assertAlmostEqual(row["area_mm2"],1+3.14159*(.4**2-2*.2**2),delta=.0002)

    def test_unverified_bootstrap_declaration_is_not_silently_accepted(self):
        self.board.footprints[0].pads.append(Obj(number="6",net="BOOSTED",pinfunction="",layers=[]))
        save(self.data/"observations.json",dict(victims=["FB"],followers=["BOOSTED"]))
        self.assertIn("unsupported",pickup(self.board,self.data,None,None,None))
        cap=[Obj(net=n,layers=[]) for n in ("SW","BOOSTED")]
        self.board.footprints.append(Obj(ref="C1",x=0,y=0,rot=0,side="F",pads=cap))
        row=pickup(self.board,self.data,None,None,None)
        self.assertEqual(row["all"]["nets"],["BOOSTED","SW"])

    def test_driven_output_is_not_a_separate_divider(self):
        self.board.footprints[0].pads[0].net="VOUT"
        self.assertIn("unsupported",pickup(self.board,self.data,None,None,None))

    def test_exposure_uses_real_arc_not_a_chord(self):
        self.add("SW",0)
        self.add("FB",2)
        self.board.tracks[-1].mid=(5,1)
        row=pickup(self.board,self.data,None,None,None)
        self.assertGreater(row["trace_mm"],10)
        self.assertAlmostEqual(row["sw"]["trace_gap_mm"],.8,delta=.00025)


if __name__ == "__main__":
    unittest.main()
