# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Thermal relief measurements from synthetic copper, without a native editor."""
from types import SimpleNamespace
from pathlib import Path
from tempfile import TemporaryDirectory
from hashlib import sha256
import unittest

import shapely as sh
from shapely.affinity import rotate

from haslam.board.sexpr import parse
from haslam.review.spokes import _crossings, _island, _metadata, _relief, _rules, capture, changes


class ThermalTest(unittest.TestCase):
    def setUp(self):
        self.land = sh.box(-1,-1,1,1)
        self.x = sh.box(-3,-.25,3,.25)
        self.y = sh.box(-.15,-3,.15,3)

    def test_four_bridge_widths(self):
        for angle in (0,45,90):
            land,x,y = [rotate(g,angle) for g in (self.land,self.x,self.y)]
            r=_crossings(land,.5,[x,y])
            self.assertEqual(r["count"],4)
            for got,ref in zip(r["widths_mm"],(.3,.3,.5,.5)):
                self.assertAlmostEqual(got,ref,places=5)

    def test_spoke_meets_other_fill_before_reaching_pad(self):
        spoke=sh.box(1.25,-.25,3,.25)
        self.assertEqual(_crossings(self.land,.5,[spoke])["count"],0)
        r=_crossings(self.land,.5,[spoke],[sh.box(-2,-2,1.25,2)])
        self.assertEqual(r["count"],1)
        self.assertTrue(r["overlay"])
        self.assertEqual(r["widths_mm"],[.5])
        # A nearby pad-free island that never reaches this land is no substitute.
        other=[sh.box(1.1,-2,1.25,2)]
        self.assertEqual(_crossings(self.land,.5,[spoke],other)["count"],0)

    def test_complete_overlap_has_no_count(self):
        r=_crossings(self.land,.5,[],[sh.box(-2,-2,2,2)])
        self.assertIsNone(r["count"])
        self.assertEqual(r["state"],"covered by another pour")

    def test_stubs_and_point_touches(self):
        a=sh.box(1,-.2,1.3,.2)
        b=sh.Polygon([(1,0),(2,-.2),(2,.2)])
        self.assertEqual(_crossings(self.land,.5,[a])["count"],0)
        self.assertEqual(_crossings(self.land,.5,[b])["count"],0)

    def test_connection_inheritance(self):
        zone=parse("(zone (connect_pads (clearance 0.4)))")
        fp=parse("(footprint A)")
        smd=parse("(pad 1 smd oval)")
        th=parse("(pad 2 thru_hole oval)")
        self.assertTrue(_relief(smd,fp,zone))
        self.assertFalse(_relief(smd,fp,parse("(zone (connect_pads yes))")))
        self.assertTrue(_relief(th,fp,parse("(zone (connect_pads thru_hole_only))")))
        self.assertFalse(_relief(smd,fp,parse("(zone (connect_pads thru_hole_only))")))
        self.assertIsNone(_relief(th,fp,parse("(zone)")))
        solid=parse("(footprint A (zone_connect 2))")
        self.assertFalse(_relief(th,solid,zone))
        self.assertTrue(_relief(parse("(pad 3 smd rect (zone_connect 1))"),solid,zone))

    def test_only_resolved_project_rules(self):
        self.assertEqual(_rules(SimpleNamespace(custom=[])),(None,"not specified"))
        rule=dict(constraints=[dict(type="min_resolved_spokes",args=["3"])])
        self.assertEqual(_rules(SimpleNamespace(custom=[rule]))[0],3)
        self.assertIsNone(_rules(SimpleNamespace(custom=[dict(rule,layer="F.Cu")]))[0])
        self.assertIsNone(_rules(SimpleNamespace(custom=[dict(rule,condition="A.Type=='Pad'")]))[0])

    def test_metadata_retains_no_fill_or_footprint_artwork(self):
        tree=parse('''(kicad_pcb (zone (uuid "pour") (connect_pads (clearance 0.4))
                 (fill yes (thermal_gap .4)) (filled_polygon (pts (xy 0 1))))
                 (footprint X (uuid "device") (zone_connect 2)
                   (pad "1" thru_hole rect (at 3 4) (uuid "p") (zone_connect 1))))''')
        pads,zones,peers=capture(tree,{})
        f,p=pads["device","p"]
        self.assertNotIn("filled_polygon",str(zones))
        self.assertNotIn("at",str(p))
        self.assertTrue(_relief(p,f,zones["pour"]))

    def test_refuse_stale_snapshot(self):
        with TemporaryDirectory() as d:
            p=Path(d)/"board.kicad_pcb"
            p.write_text("(kicad_pcb)")
            info=SimpleNamespace(board_sha256=sha256(p.read_bytes()).hexdigest(),reliefs=({}, {}, {}))
            s=SimpleNamespace(saved=info)
            with self.assertRaises(ValueError):
                p.write_text("(kicad_pcb (version 1))")
                _metadata(p,s)

    def test_island_excludes_only_contacts_at_same_land(self):
        copper=sh.box(.5,-.25,3,.25)
        pad=self.land
        far=sh.box(2,-.2,4,.2)
        def probe(*rows):
            index=rows,sh.STRtree([r[0] for r in rows])
            return _island(copper,pad,"J.1",index,{1:"J.1",2:"J.1"})
        self.assertTrue(probe((copper,0),(pad,1)))
        self.assertFalse(probe((copper,0),(pad,1),(far,2)))
        self.assertFalse(probe((copper,0),(pad,1),(far,3)))

    def test_single_path_is_an_observation_not_a_rule(self):
        def saved(count,minimum=None,pad="p"):
            return dict(rows=[dict(pad=pad,pin="R1.1",zone="z",net="GND",layer="F.Cu",
                                   gap_mm=.5,xy_mm=[1,2],widths_mm=[.5]*count,count=count,
                                   state="observed",overlay=False)],minimum_spokes=minimum,
                        rule_source="example" if minimum is not None else "not specified",skipped={})
        self.assertEqual(changes(saved(1))["advisory_count"],0)
        self.assertEqual(changes(saved(1),saved(3))["advisories"][0]["kind"],"single remaining path")
        self.assertEqual(changes(saved(1),saved(2,pad="different"))["advisory_count"],0)
        self.assertEqual(changes(saved(2),saved(4))["other_reductions"],1)
        self.assertEqual(changes(saved(2,3))["advisories"][0]["kind"],"check project minimum")
        from haslam.review.spokes import notice
        baseline = saved(1)
        baseline["rows"].extend(saved(0,pad="q")["rows"]+saved(4,pad="r")["rows"])
        finding = changes(baseline,limit=0)
        self.assertEqual(finding["observed_counts"],{"1":1,"0":1,"4":1})
        self.assertEqual(finding["unverified_count"],2)
        self.assertEqual(finding["advisory_count"],0)
        for limit,size in ((0,2),(1,1)):
            out = {}
            notice({"thermal_relief":finding},out,limit=limit)
            result = out["thermal_relief"]
            self.assertEqual(result["unverified_count"],2)
            self.assertIsNone(result["minimum_spokes"])
            self.assertEqual(len(result["unverified"]),size)
        self.assertEqual(changes(saved(1,1))["unverified_count"],0)
        self.assertEqual(changes(saved(1),saved(3))["unverified_count"],0)


if __name__ == "__main__":
    unittest.main()
