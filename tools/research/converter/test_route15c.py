# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Unit checks independent of KiCad, including cache invalidation and copper growth."""
from unittest import TestCase
from pathlib import Path
from tempfile import TemporaryDirectory
from copy import deepcopy
import numpy as np
from kit13 import read
from package15b import BODIES,parts
from stage15 import SPECS,synthesize
from board15 import place,mutate
from place10 import BODY
from route15c import connect,expand,fits,box,drill,path_mohm
from pipeline15b import setup


class Routing(TestCase):
    def test_foreign_clearance_and_preservation(self):
        for line in [(0,0,23,0,0,1,.2),(23,0,0,0,0,1,.2),(0,0,23,0,0,1,.35)]:
            obstacles = np.array([box(line),(10,4,13,7,0,2,1),(0,-3,23,0,1,2,1)],float)
            grown = expand(np.array([line],float),obstacles,1.6)
            self.assertGreater(max(t[-1] for t in grown),.4)
            self.assertTrue(fits(np.array([box(t) for t in grown],float),obstacles))
            self.assertEqual(grown[0][:2],line[:2])
            self.assertEqual(grown[-1][2:4],line[2:4])
            self.assertTrue(all(t[-1]>=line[-1] for t in grown))
            for a,b in zip(grown,grown[1:]):
                self.assertEqual(a[2:4],b[:2])

    def test_obstacles(self):
        track = np.array([box((1,2,10,2,0,5,.2))],float)
        via = np.array([drill((3,2,5))],float)
        for net in (5,6):
            pad = np.array([(2,2,6,4,0,net,1)],float)
            self.assertEqual(fits(track,pad),net==5)
            self.assertFalse(fits(via,pad))
        self.assertTrue(fits(track,via))

    def test_partial_edit(self):
        BODY.update(BODIES)
        p = parts(synthesize(SPECS['crossing'])[0])
        seed = 151507
        pos = place(p,seed)
        _,info = connect(p,pos,seed,1.2)
        parent = dict(pos=pos,**info)
        initial = deepcopy(parent)
        for i in range(1,15):
            changed = mutate(p,pos,seed+i)
            dirty = {net for ref in changed if changed[ref]!=pos[ref] for net in p[ref]['pins'].values()}
            try:
                _,x = connect(p,changed,seed+i,1.2,parent)
            except ValueError:
                continue
            if x['reused']:
                self.assertFalse(dirty.intersection(x['reused']))
                break
        else:
            self.fail('no trees retained')
        self.assertEqual(parent,initial)
        parent['skeleton']['signature'] = 'changed'
        _,x = connect(p,pos,seed,1.2,parent)
        self.assertFalse(x['reused'])

    def test_reference_currents(self):
        # With unit resistors and a 2:1 step-up, the five mean square
        # branch currents are 4,1,4,2,4. Add a coupled load/input term.
        R = np.eye(5)
        R[0,1] = R[1,0] = .125
        self.assertEqual(path_mohm(dict(vo=12,lines=[6]),R),15500)
        self.assertEqual(path_mohm(dict(vo=6,lines=[12]),R),3875)

    def test_retriangulation_rejects_split_regions(self):
        import mesh2
        from unittest.mock import patch
        import shapely as sh
        normal = mesh2._fill
        def fail_on_invalid(poly,span,limit):
            if not poly.is_valid:
                raise sh.errors.GEOSException('invalid seam')
            return normal(poly,span,limit)
        spur = sh.Polygon([(0,0),(2,0),(2,2),(1,2),(1,1),(1,2),(0,2)])
        crossing = sh.Polygon([(0,0),(2,2),(2,0),(0,2)])
        with patch.object(mesh2,'_fill',side_effect=fail_on_invalid):
            tri = mesh2._seam_fill(spur,5.,100)
            self.assertAlmostEqual(sum(sh.Polygon(t).area for t in tri),4.)
            with self.assertRaises(sh.errors.GEOSException):
                mesh2._seam_fill(crossing,5.,100)

    def test_legacy_flag(self):
        with TemporaryDirectory() as name:
            root = Path(name)
            for i,mode in enumerate((False,True,'portfolio')):
                out = root/str(i)
                setup(out,SPECS['boost'],10,123,incremental=mode)
                self.assertEqual(read(out/'input.json')['routing']['incremental'],mode)
