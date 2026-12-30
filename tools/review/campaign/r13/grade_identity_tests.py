# SPDX-License-Identifier: GPL-3.0-or-later
"""Exact line-order proofs must not authorize any physical deviation."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as NS

from grade_identity import equivalent_orders, reordered_contract


def render(reverse=False):
    segments = [(0,0,2,0),(2,0,2,1),(2,1,0,1),(0,1,0,0)]
    lines = [f'(fp_line (start {x} {y}) (end {u} {v}) (stroke (width 0.05)) '
             f'(layer "F.CrtYd") (uuid "line{i}"))'
             for i,(x,y,u,v) in enumerate(segments)]
    if reverse:
        lines.reverse()
    return '(kicad_pcb (footprint "pkg" (layer "F.Cu") (property "Reference" "U1") ' + ' '.join(lines) + '))'


class ReorderTest(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.a = Path(scratch.name)/"before"
        self.b = Path(scratch.name)/"after"
        self.a.write_text(render())
        self.b.write_text(render(True))

    def test_exact(self):
        self.assertEqual(set(equivalent_orders(self.a,self.b)), {"U1"})
        self.assertFalse(equivalent_orders(self.a,self.a))

    def test_changes(self):
        for old,new in [("2 1","2 1.000001"),("0.05","0.051"),("line2","line4"),
                        ("F.CrtYd","B.CrtYd"),("fp_line","fp_arc"),("F.Cu","B.Cu")]:
            with self.subTest(change=new):
                self.b.write_text(render(True).replace(old,new,1))
                self.assertFalse(equivalent_orders(self.a,self.b))

    def test_contract_only(self):
        def board(shape):
            return NS(footprints=[NS(ref="U1",side="F",courtyard=[shape],pads=[1,2])])
        def contract(b):
            return {"parts":[(f.pads,f.courtyard) for f in b.footprints]}
        original,submitted = board(1),board(2)
        self.assertTrue(reordered_contract(original,submitted,self.a,self.b,contract))
        self.assertEqual(submitted.footprints[0].courtyard,[2])
        submitted.footprints[0].pads.pop()
        self.assertFalse(reordered_contract(original,submitted,self.a,self.b,contract))


if __name__=="__main__":
    unittest.main()
