# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

import unittest
import numpy as np
import shapely as sh
from field16l import core,trim
from surface16k import EPS,partition,restrict,surface
from guide16l import exposure,straight,predictor,launch_targets
from evolve16d import Track


class Field(unittest.TestCase):
    def test_adaptive_plate(self):
        # Run both extremes and an odd-size coarse partition.
        for name in ['A','FB']:
            grid = partition({(name,'F.Cu'):sh.box(0,0,7,5),('B','B.Cu'):sh.box(0,0,7,5)},
                             .5,(0,0,7,5))
            for g,h in ((grid,.5),(restrict(grid),1.)):
                for depth in (4,6):
                    data = core(g,h,.8,4.,depth)
                    c = surface(g,h,.8,4.,'reverse',adaptive=data)
                    np.testing.assert_allclose(c/(EPS*35*4/.8),[[1,-1],[-1,1]],rtol=1.e-10)

    def test_hanging_flux(self):
        grid = partition({('FB','F.Cu'):sh.box(1,2,2,4),('B','B.Cu'):sh.box(0,0,9,6)},
                         .25,(0,0,9,6))
        a,b = [core(grid,.25,.8,4.,4,flag) for flag in (False,True)]
        self.assertLess(a[2],b[2])
        ca,cb = (surface(grid,.25,.8,4.,adaptive=x) for x in (a,b))
        self.assertGreater(ca[0,0],0)
        np.testing.assert_allclose(ca,cb,rtol=.02)

    def test_budget(self):
        x = np.zeros(120)
        cache = {1:np.zeros(30),2:(x,x[:10])}
        trim(cache,x.nbytes)
        self.assertEqual(list(cache),[2])


class Guide(unittest.TestCase):
    def test_signed(self):
        source = Track((20.,23.),(25.,23.),0,'SW',1.)
        far = Track((20.,27.),(25.,27.),0,'FB',.2)
        near = far._replace(a=(20.,24.),b=(25.,24.))
        self.assertGreater(exposure([near,source],{})['FB/SW'],exposure([far,source],{})['FB/SW'])
        for sign in (-1,1):
            f = predictor({}, {}, {},[far,source],dict(sensitivity={'FB/SW':sign},loads={'SW':2}))
            x = f([near,source],{}, {})
            self.assertGreater(sign*x['noise_V'],0)
            self.assertEqual(x['weighted_squares'],0)

    def test_straight(self):
        obs = [(sh.Point(22.,20.),0,'SW',.3)]
        self.assertIsNone(straight('FB',(20.,20.),[(25.,20.)],obs,.2))
        links,_ = straight('FB',(20.,20.),[(25.,20.),(20.,26.)],obs,.2)
        self.assertEqual(links[0].b,(20.,26.))

    def test_keep_return_branch(self):
        from types import SimpleNamespace
        bus = SimpleNamespace(net='GND')
        t = Track((20.,30.),(25.,30.),0,'GND',.2)
        vias = [(25.,30.,'GND'),(26.,30.,'GND')]
        self.assertEqual(launch_targets(bus,(),[t],[],{}, {},vias),[(25.,30.)])
        self.assertEqual(launch_targets(bus,(),[t],[t],{}, {},vias),[])
        self.assertEqual(launch_targets(bus,('GND',),[t],[],{}, {},vias),[])

    def test_isolated_contacts(self):
        from recover16e import split_tips
        from unittest.mock import patch
        from types import SimpleNamespace
        a = sh.box(0,0,2,2)
        b = sh.Polygon([(0,2),(1,3),(2,2),(2,4),(0,4)])
        d = SimpleNamespace(foils=[sh.MultiPolygon([a,b])],holes=sh.Point(20,20),patches=[2])
        with patch('recover16e.thermal_geometry',side_effect=lambda x:x):
            split_tips(d,.001)
        x,y = sh.get_parts(d.foils[0])
        self.assertFalse(x.intersects(y))
        d.foils = [sh.MultiPolygon([a,sh.box(0,2,2,3)])]
        with self.assertRaises(ValueError):
            split_tips(d,.001)
