# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Archive, scheduling, displacement and guarded retry regressions."""
from unittest import TestCase
from types import SimpleNamespace
from collections import Counter

import numpy as np
import shapely as sh
from board15 import Copper,Contact,align_contacts
from displace16e import legalize,escapes,ANGLES
from package15b import lands
from portfolio16e import choose
from recover16e import split_tips


class Portfolio(TestCase):
    def test_gain_per_second(self):
        methods = ('slow','quick')
        calls = Counter(slow=8,quick=8)
        costs = Counter(slow=80,quick=10)
        self.assertEqual(choose(methods,calls,costs,Counter(slow=1,quick=1)),'quick')
        self.assertEqual(choose((*methods,'new'),calls,costs,Counter(quick=80)),'new')
        self.assertEqual(choose(methods,calls,costs,Counter(slow=10,quick=1)),'slow')

    def test_pin_order(self):
        for kind in ('four','diode','sync'):
            pads,exits = lands(kind)
            p = dict(lands=pads,exits=exits)
            for a in ANGLES:
                result = escapes(p,(40.,35.),a,0)
                self.assertEqual(set(map(str,result)),set(exits))
                self.assertEqual(len({chain[-1] for chain in result.values()}),len(result))
                for i,chain in result.items():
                    _,x,y,w,h = next(row for row in pads if row[0]==i)
                    theta = np.deg2rad(a)
                    c,s = np.cos(theta),np.sin(theta)
                    u,v = np.array(chain[0])-[40,35]
                    self.assertLessEqual(abs(u*c-v*s-x),w/2)
                    self.assertLessEqual(abs(u*s+v*c-y),h/2)
                    for z in chain[-1]:
                        self.assertEqual(z,round(z,1))

    def test_displace_and_fix_interfaces(self):
        p = dict(J=dict(package='wire'),IC=dict(package='RHL0020A'),X=dict(package='0603'))
        pos = dict(J=(15.,30.),IC=(35.,30.),X=(36.,30.))
        after = legalize(p,pos,{'IC':22.5},['IC'])
        self.assertEqual(after['IC'],pos['IC'])
        self.assertEqual(after['J'],pos['J'])
        self.assertNotEqual(after['X'],pos['X'])
        with self.assertRaises(ValueError):
            legalize(p,pos,{'IC':22.5},['IC','X'])

    def test_point_contact(self):
        g = sh.union_all([sh.box(0,0,1,1),sh.box(1,1,2,2)])
        d = SimpleNamespace(foils=[g],patches=[2],holes=sh.Polygon(),
                            outline=sh.box(-1,-1,3,3),pads=[])
        fixed = split_tips(d,.001)
        x,y = sh.get_parts(fixed.foils[0])
        self.assertGreater(x.distance(y),0.)
        self.assertLess(g.area-fixed.foils[0].area,1e-4)
        d.foils = [g]
        d.holes = sh.Point(1,1).buffer(.1)
        with self.assertRaises(ValueError):
            split_tips(d,.001)

    def test_real_overhang_fails(self):
        foil = Copper('ground',0,sh.box(0,0,.01,.01))
        pad = Contact('P','ground',0,sh.box(.009,.009,.010000001,.01))
        with self.assertRaises(ValueError):
            align_contacts([foil],[pad])
