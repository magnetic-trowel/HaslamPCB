# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

import unittest
import numpy as np
import shapely as sh
from scipy import sparse
from tempfile import TemporaryDirectory
from pathlib import Path
from local16m import correction,Local,retain
from surface16k import EPS,surface,partition
from field16l import core


class Edit(unittest.TestCase):
    def test_terminal_and_interior(self):
        # Three series capacitors. Increase both an interior edge and a
        # terminal edge. Compare the Schur response with the exact series law.
        A = sparse.csc_matrix([[2.,-1.],[-1.,2.]])
        V = np.linalg.solve(A.toarray(),np.eye(2))
        edges = np.array([0,1]),np.array([1,-2]),np.array([2.,.5])
        delta,count = correction(A,V,edges,0)
        self.assertEqual(count,2)
        np.testing.assert_allclose(delta/EPS,np.array([[1,-1],[-1,1]])*(1/2-1/3),atol=1.e-13)

    def test_agrees_with_refactor(self):
        with TemporaryDirectory() as d:
            path = Path(d)/'sample.kicad_pcb'
            base = sh.box(1,1,1.3,3)
            extension = sh.box(1.3,1.7,1.8,2.6)
            def solve(g,capture):
                grid = partition({('SW','F.Cu'):g,('FB','B.Cu'):sh.box(1,1,3,3)},.5,(0,0,4,4))
                return surface(grid,.5,.8,4.,adaptive=core(grid,.5,.8,4.,4,True),capture=capture)
            C = solve(base,retain(path,(0,0,4,4),.5))
            full = solve(base|extension,None)
            field = Local(path)
            errors = []
            for h in (0,1,2,6,18):
                delta,_ = field.delta([(('SW',0),extension,1)],h)
                errors.append(np.trace(C+delta-full))
                self.assertLess(np.max(abs(delta.sum(axis=0))),1e-25)
            self.assertTrue(np.all(np.diff(errors)<1e-26))
            np.testing.assert_allclose(C+delta,full,atol=1.e-26)
            with self.assertRaises(ValueError):
                field.delta([(('SW',0),sh.box(-1,1,2,2),1)])
