# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
import numpy as np
from audit84 import reconstruct,direction,protect
from layout84 import family,placement,signature
from geometry7 import inspect


class FreePlacement(TestCase):
    def test_round_trip(self):
        seen = set()
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'control.kicad_pcb'
            for seed in (0,2,8,19):
                (a,b),cuts,i = family(seed)
                self.assertEqual(np.flatnonzero(np.subtract(a.widths,b.widths)).tolist(),[i])
                self.assertGreaterEqual(abs(a.widths[i]-b.widths[i]),.2)
                self.assertEqual(a.sites,b.sites)
                self.assertEqual(a.traces,b.traces)
                self.assertNotEqual(a.area(),b.area())
                self.assertIn(('C6.1','C7.1','J2.1'),cuts)
                for board in (a,b):
                    path.write_text(board.render())
                    self.assertEqual(inspect(path),len(board.vias))
                    key,anon = reconstruct(path)
                    self.assertEqual(key,signature(cuts))
                    seen.add(anon)
        self.assertEqual(len(seen),4)

    def test_symmetry(self):
        sites = family(0)[0][0].sites
        rotated = {k:(y+2,-x,v,-u) for k,(x,y,u,v) in sites.items()}
        self.assertEqual(placement(sites),placement(rotated))
        self.assertNotEqual(placement(sites),placement(family(1)[0][0].sites))

    def test_holdout_failure_visible(self):
        x = np.repeat(np.arange(1.,9.)[:,None],4,axis=1)
        y = x.copy()
        y[3] = .5
        report,active = protect(x,y)
        self.assertNotIn(3,active)
        self.assertEqual(report['lost'],[3])
        self.assertEqual(report['false'],[0])
        self.assertEqual(direction(x,y)['material'],[(3,4)]*4)
        self.assertEqual(direction(x,x,True)['signal'],[(6,6)]*4)
