# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Preference, placement and spreading regressions."""
from unittest import TestCase

from shapely.geometry import Polygon,box

from board15 import Return,thermal_zone
from buck16b import ordered_front
from geometry16 import local_links
from joint16 import vector


class JointPolicy(TestCase):
    def test_rank(self):
        axes = ('loss_W','regulation_V','headroom_A','max_C')
        values = {k:vector(dict(zip(axes,row)),axes) for k,row in {
            'cool':(.2,.1,.5,50), 'balanced':(.3,.04,.9,50),
            'accurate':(.5,0,1.2,50), 'dominated':(1.,2.,.1,500)}.items()}
        front = ordered_front(values,True)
        self.assertEqual(front[0],'balanced')
        self.assertEqual(set(front),{'cool','balanced','accurate'})
        self.assertEqual(ordered_front(values,False)[0],'cool')
        scaled = {k:(x,y*1000,z,t) for k,(x,y,z,t) in values.items()}
        self.assertEqual(ordered_front(scaled,True),front)
        self.assertEqual(ordered_front({'b':(2,),'a':(2,)},True),['a','b'])
        self.assertEqual(ordered_front({},True),[])

    def test_only_external_links_removed(self):
        edges = [('x.2','a.3',12),('a.1','x.1',11),('a.1','b.1',3),('b.2','a.3',4)]
        self.assertEqual(local_links(edges,['x']),edges[2:])
        self.assertEqual(len(edges),4)

    def test_spread(self):
        bus = Return('GND','B.Cu',((12,18),(64,18),(64,20),(12,20)),{'pad':(16,19)},'pad')
        wing = thermal_zone(bus,(16,18),9)
        self.assertTrue(box(11,11,69,59).covers(Polygon(wing.outline)))
        self.assertTrue(Polygon(wing.outline).contains(Polygon(bus.outline)))
        self.assertGreater(Polygon(wing.outline).area,Polygon(bus.outline).area)
        self.assertEqual(wing.sites,bus.sites)
        self.assertIsNone(thermal_zone(bus,(40,45),6))
        self.assertIsNone(thermal_zone(bus,(16,18),0))
        self.assertIsNone(thermal_zone(None,(16,18),5))
