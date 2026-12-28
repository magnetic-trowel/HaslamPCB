# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic planar controls. No CAD application or native bindings."""
from types import SimpleNamespace
from unittest import TestCase,main
from unittest.mock import patch
import shapely as sh
from shapely.affinity import rotate
from haslam.review import spokes
from haslam.review.trace_paths import explicit,trace_paths,supplement


class TraceControls(TestCase):
    def setUp(self):
        self.pad=sh.box(-1,-1,1,1)
        self.gap=.5
        self.zone=sh.box(1.5,-1,3,1)
        self.track=sh.box(.65,-.1,1.8,.1)

    def measure(self,tracks,**kw):
        return trace_paths(self.pad,self.gap,self.pad,tracks,[self.zone],**kw)

    def test_connected(self):
        for angle in (0,12.75,22.5,70,115,211):
            a,t,z=(rotate(x,angle,origin=(0,0)) for x in (self.pad,self.track,self.zone))
            for n in (16,32,64):
                r=trace_paths(a,.5,a,[t],[z],steps=n)
                self.assertEqual(r["count"],1)
                self.assertTrue(r["touches_pour_beyond_gap"])
                self.assertAlmostEqual(r["widths_mm"][0],.2,places=5)

    def test_dead_end(self):
        self.assertIsNone(self.measure([sh.box(.8,-.2,1.45,.2)]))
        self.assertIsNone(self.measure([sh.box(1.1,-.2,2,.2)]))
        self.assertIsNone(self.measure([self.track],holes=[sh.box(1.1,-1,1.4,1)]))
        self.assertIsNone(self.measure([self.track],board=sh.box(-3,-3,1.4,3)))
        route=trace_paths(self.pad,.5,self.pad,[self.track],[])
        self.assertEqual(route["count"],1)
        self.assertFalse(route["touches_pour_beyond_gap"])

    def test_overlapping_without_addition(self):
        web=sh.box(.5,-.2,2,.2)
        r=trace_paths(self.pad,.5,self.pad,[self.track,self.track],[web])
        self.assertTrue(r["overlaps_pour_in_gap"])
        self.assertEqual(r["count"],1)
        # Two direct paths may be part of the very same pour bridge.
        self.assertEqual(spokes._crossings(self.pad,.5,[web])["count"],1)
        self.assertEqual(spokes._crossings(self.pad,.5,[web,self.track])["count"],1)

    def test_chain_and_distinct_paths(self):
        t,u=sh.box(.7,-.15,1.4,.15),sh.box(1.3,-.15,1.9,.15)
        y=sh.box(.8,.4,1.8,.65)
        self.assertEqual(self.measure([t,u])["count"],1)
        self.assertEqual(self.measure([t,u,y])["count"],2)

    def test_layer_and_net_and_terminal(self):
        metal=[(self.pad,0),(self.zone,1),(self.track,2)]
        snapshot=SimpleNamespace(_strokes={("A","top"):[(None,self.track)]},_electrodes={0:"X.1"},
                                 board=SimpleNamespace(outline=[sh.box(-3,-3,3,3)]),
                                 _holes=[],_plated={},saved=SimpleNamespace(layers=[
                                     SimpleNamespace(status="saved_unverified",polygons=[self.zone])]))
        peers=(metal,sh.STRtree([g for g,_ in metal]))
        for net,layer,pin in [("A","top","X.1"),("B","top","X.1"),("A","other","X.1"),("A","top","X.2")]:
            r=explicit(snapshot,(net,layer),pin,self.pad,self.gap,peers,{})
            self.assertEqual(bool(r),(net,layer,pin)==("A","top","X.1"))

    def test_never_reclassify(self):
        for n in (0,1):
            obs={"count":n,"widths_mm":[.4]*n,"state":"observed","overlay":False}
            args=(obs,None,None,None,None,None,None,{})
            with patch("haslam.review.trace_paths.explicit",return_value={"count":1}):
                out=supplement(*args)
                self.assertEqual(out,dict(obs,explicit_tracks={"count":1}))
                self.assertEqual(obs["count"],n)
            with patch("haslam.review.trace_paths.explicit",side_effect=ValueError):
                out=supplement(*args)
                self.assertEqual(out["count"],n)
                self.assertIn("unresolved",out["explicit_tracks"]["state"])


if __name__=="__main__":
    main()
