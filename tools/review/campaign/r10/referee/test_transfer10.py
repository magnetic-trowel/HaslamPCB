# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Exact Edge.Cuts transfer and controlled loop, receiver and thermal checks."""
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

from run10 import independent
independent()
import shapely as sh

import contracts10
import fields10
import native10
import snapshot10
from haslam.em.mesh import Mesh, Layer


class TerminalChecks(unittest.TestCase):
    def test_matching_uses_unique_ordered_pin_pairs(self):
        nets = {"C.1":"P", "C.2":"N", "U.1":"P", "U.2":"N"}
        self.assertEqual(contracts10.legs(["C.*","U.1","U.2","C.*"], nets),
                         [("P","C.1","U.1"),("N","U.2","C.2")])
        for tokens in (["C.*","U.*"], ["C.1","U.2"], ["U.2"]):
            with self.assertRaises(ValueError):
                contracts10.legs(tokens, nets)

    def test_repeated_sources_and_signed_returns(self):
        nets = {"A":"P", "B":"P", "C":"P", "D":"N", "E":"N"}
        currents = contracts10.signed_currents([[.25,"A","B","D","E"],
                                               [.125,"A","C","D","E"]], nets)
        self.assertEqual(currents, {"P":{"A":.375,"B":-.25,"C":-.125},
                                    "N":{"D":.375,"E":-.375}})


class PrimitiveChecks(unittest.TestCase):
    def test_integer_controls_and_duplicate_drawings(self):
        # A small KiCad API stand-in makes a one-nm change explicit.
        class Shape:
            def __init__(self, x):
                self.x = x
            def GetLayer(self): return 9
            def GetShape(self): return 2
            def GetWidth(self): return 100000
            def GetFillMode(self): return 0
            def GetStart(self): return NS(x=1, y=2)
            def GetEnd(self): return NS(x=3, y=4)
            def GetCenter(self): return NS(x=2, y=3)
            def GetRadius(self): return 30
            def GetArcMid(self): return NS(x=self.x, y=10)
        def board(xs):
            return NS(GetFootprints=lambda:[], GetDrawings=lambda:[Shape(x) for x in xs])
        api = NS(LoadBoard=board, Edge_Cuts=9, SHAPE_T_SEGMENT=0, SHAPE_T_ARC=2,
                 SHAPE_T_RECT=1, SHAPE_T_CIRCLE=3, PCB_SHAPE=Shape)
        for entries,expected in (([70,11],True),([70,12],False),([70,11,11],False),([],False)):
            claim = snapshot10.compare_outlines(api,[11,70],entries)
            self.assertEqual(expected,claim["equal"])

    def test_never_waive_other_failures_or_a_changed_hole(self):
        def board(outline):
            return NS(footprints=[], keepouts=[], outline=[outline])
        g = sh.box(0,0,2,3)
        def compare(a,b):
            with patch.object(native10.cold8,"identity", return_value=["outline","parts"]):
                return native10.identity(a,b,{},"source","trial")
        signature = dict(count=4,controls_sha256="witness")
        same = dict(equal=True, source=signature, submitted=signature)
        with patch.object(native10,"_analytic_outline",return_value=same) as read:
            failed,proof = compare(board(g),board(g-sh.box(.2,.2,1,1)))
            self.assertEqual(failed,["outline","parts"])
            self.assertFalse(proof["accepted"])
            read.assert_not_called()
            failed,proof = compare(board(g),board(g))
            self.assertTrue(proof["accepted"])
            self.assertEqual(failed,["parts"])
        with patch.object(native10,"_analytic_outline",return_value=dict(equal=False)):
            failed,proof = compare(board(g),board(g))
            self.assertFalse(proof["accepted"])
            self.assertEqual(failed,["outline","parts"])


class ClosedLoopChecks(unittest.TestCase):
    @staticmethod
    def measure(*, reverse=False, closure=True, heat_contact="B"):
        mesh = Mesh.over(0,0,8,6,.25,[Layer("F.Cu",1.565,.035),Layer("B.Cu",0,.035)])
        bm = NS(m=mesh, b=NS(footprints=[], outline=[sh.box(0,0,8,6)], stackup=NS(gaps=[1.53])),
                pads={},fp_of={},li={"F.Cu":0})
        pins = {}
        for n,y in (("supply",1),("return",3),("sense",5)):
            mesh.rect(0,n,0,y-.5,8,y+.5)
            for end,x in (("A",.25),("B",7.25)):
                pin = end+"."+n
                pins[pin] = n
                contact = sh.box(x,y-.5,x+.5,y+.5)
                bm.pads[pin] = [("F.Cu",contact,NS(net=n))]
                bm.fp_of[pin] = NS(ref=end)
        bm.pad = lambda pin:mesh.terminal(pin,0,geom=bm.pads[pin][0][1],net=pins[pin])
        common = ["return","B.return","A.return"]
        drive = [["supply","A.supply","B.supply"],common]
        receive = [["sense","A.sense","B.sense"],common]
        if reverse:
            receive = [[n,b,a] for n,a,b in reversed(receive)]
        case = dict(pins=pins, loads={n:{a:1.,b:-1.} for n,a,b in drive},
                    loops={"test":{"drive":drive,"receiver":receive}}, drives={}, sense={},
                    closure={"test":{"complete":closure}},
                    thermal={"part_W":{heat_contact:.1},"ambient_C":25.,"h_W_m2K":10.})
        with fields10.em.Operator.temporary_kernels():
            return fields10.terminal_experiment(bm,case,2,(1,3,5))

    def test_reciprocity_and_thermal_floor(self):
        forward = self.measure()
        reverse = self.measure(reverse=True)
        a,b = (q["loops"]["test"]["coupling"] for q in (forward,reverse))
        self.assertGreater(a["shared_ohm"],0)
        self.assertGreater(abs(a["copper_mutual_H"]),0)
        self.assertAlmostEqual(a["shared_ohm"],-b["shared_ohm"],places=12)
        self.assertAlmostEqual(a["copper_mutual_H"],-b["copper_mutual_H"],places=16)
        self.assertAlmostEqual(a["reciprocal_H"],a["copper_mutual_H"],places=16)
        self.assertIn("moment",forward["loops"]["test"]["drive"])
        hot = forward["thermal"]
        self.assertAlmostEqual(hot["part_W"],.1)
        total = .1+forward["dc"]["loss_W"]
        self.assertAlmostEqual(hot["to_air_W"],total,places=8)
        self.assertGreaterEqual(hot["rise_K"],total/(2*10.*48e-6))

    def test_unknown_heat_and_closure_stay_unavailable(self):
        data = self.measure(closure=False,heat_contact="unresolved")
        self.assertNotIn("thermal",data)
        self.assertIn("thermal_error",data)
        self.assertNotIn("moment",data["loops"]["test"]["drive"])


if __name__ == "__main__":
    unittest.main()
