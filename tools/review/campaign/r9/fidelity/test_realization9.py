# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Request-to-saved audit regressions with synthetic S-expression boards."""
import tempfile
from pathlib import Path
import unittest

from realization9 import compare, bindings, aliases


LAND = '''(footprint "Test:Contact" (locked yes) (layer "F.Cu") (uuid "device")
 (at 1 1) (pad "1" smd rect (at 0 0) (size 1 1) (net "VCC")))'''
TRACK = '''(segment (start 1 1) (end 1 4) (width 0.25)
 (layer "F.Cu") (net "VCC") (uuid "abcdef12-0000-0000-0000-000000000000"))'''
VIA = '''(via (at 1 2) (size 0.6) (drill 0.3)
 (layers "F.Cu" "B.Cu") (net "GND") (uuid "via"))'''
ZONE = '''(zone (net "GND") (layer "B.Cu") (uuid "zone") (priority 1)
 (connect_pads yes (clearance 0.5)) (min_thickness 0.25) (fill yes)
 (polygon (pts (xy 2 0) (xy 0 0) (xy 0 3)))
 (filled_polygon (layer "B.Cu") (pts (xy 2 0) (xy 0 0) (xy 0 3))))'''
ADD = '''(segment (start 1 4) (end 1 1) (width 0.8)
 (layer "F.Cu") (net "GND") (uuid "added"))'''
PROP = dict(net="GND", layer="F.Cu", start=[1, 1], end=[1, 4], width=0.8)


def pcb(items):
    return '(kicad_pcb (version 20260101)\n' + items + ')\n'


class AuditTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.a = Path(folder.name)/"start.kicad_pcb"
        self.b = self.a.with_name("saved.kicad_pcb")

    def check(self, before, after, request, **kwargs):
        self.a.write_text(pcb(before))
        self.b.write_text(pcb(after))
        options = dict(editable=["GND","VCC"], preserve=[])
        options.update(kwargs)
        return compare(self.a,self.b,request,**options)

    def test_same_geometry_different_net_is_not_a_match(self):
        prop = {"tracks":[PROP], "vias":[dict(at=[1,2],net="GND",size=.6,drill=.3,layers=["F.Cu","B.Cu"])]}
        saved = (ADD+VIA).replace('"GND"', '"VCC"')
        result = self.check(TRACK, TRACK+saved, {"geometry":prop})
        self.assertFalse(result["matches"])
        self.assertEqual({i["kind"] for i in result["reassigned"]}, {"segment","via"})
        self.assertEqual(result["missing"], [])
        self.assertEqual(result["unexpected"], [])

    def test_multiplicity_and_reversed_endpoints(self):
        self.assertTrue(self.check("", ADD, {"geometry":{"tracks":[PROP]}})["matches"])
        result = self.check("", ADD, {"geometry":{"tracks":[PROP, PROP]}})
        self.assertEqual(len(result["missing"]), 1)

    def test_width_is_exact_on_the_native_grid(self):
        after = TRACK.replace("0.25","0.600001")
        self.assertFalse(self.check(TRACK, after, {"tracks":{"abcdef12":0.6}})["matches"])
        self.assertTrue(self.check(TRACK, after, {"tracks":{"abcdef12":0.600001}})["matches"])
        self.assertTrue(self.check(TRACK, after, {"width":{"VCC":0.600001}})["matches"])

    def test_zone_priority_layers_and_cyclic_winding(self):
        request = {"geometry":{"pours":[dict(net="GND",layer="B.Cu",ring=[[0,0],[2,0],[0,3]])]}}
        self.assertTrue(self.check("", ZONE, request, assisted=True)["matches"])
        for a,b in [("priority 1","priority 2"),("B.Cu","F.Cu"),("0 3","0 4"),("0.5","0.2")]:
            self.assertFalse(self.check("", ZONE.replace(a,b), request, assisted=True)["matches"])

    def test_mask_and_zone_overrides(self):
        request = {"geometry":{"tracks":[PROP]}}
        with self.assertRaises(ValueError):
            self.check("",ADD.replace("(layer", "(solder_mask yes) (layer"),request)
        request = {"geometry":{"pours":[dict(net="GND",layer="B.Cu",ring=[[0,0],[2,0],[0,3]])]}}
        project = '{"board":{"design_settings":{"defaults":{"zones":{"min_clearance":0.2}}}}}'
        for path in (self.a, self.b):
            path.with_suffix(".kicad_pro").write_text(project)
        self.assertFalse(self.check("",ZONE,request)["matches"])
        self.assertTrue(self.check("",ZONE.replace("0.5","0.2"),request)["matches"])

    def test_opaque_track_geometry(self):
        geom = {"tracks":[["T1","VCC","F.Cu",.25,[1,1],[1,4],None,False]]}
        self.a.write_text(pcb(TRACK))
        aliases(self.a, geom, {"T1":"abcdef12"})
        geom["tracks"][0][1] = "GND"
        with self.assertRaises(ValueError):
            aliases(self.a, geom, {"T1":"abcdef12"})

    def test_protected_plane_refill_and_ordinary_refill(self):
        changed = ZONE.replace("0 3))))","0 2))))")
        self.assertFalse(self.check(ZONE, changed, {}, preserve=["GND"])["matches"])
        result = self.check(ZONE, changed, {})
        self.assertTrue(result["matches"])
        self.assertEqual(result["changed_unprotected_fills"], ["GND"])

    def test_locked_device_and_contact_changes(self):
        for before, after in [('(locked yes)', ''), ('"VCC"', '"GND"'), ('(at 1 1)', '(at 1 2)')]:
            self.assertFalse(self.check(LAND, LAND.replace(before, after), {})["matches"])

    def test_exact_removals_only(self):
        request = {"remove":{"via":"via"}}
        self.assertTrue(self.check(VIA, "", request, assisted=True)["matches"])
        self.assertFalse(self.check(VIA, VIA, request, assisted=True)["matches"])
        with self.assertRaises(ValueError):
            self.check(VIA, "", request, assisted=True, preserve=["GND"])
        with self.assertRaises(ValueError):
            self.check(VIA, "", request)

    def test_locked_or_unknown_tracks_are_never_editable(self):
        changed = TRACK.replace("(width", "(locked yes) (width")
        with self.assertRaises(ValueError):
            self.check(changed, "", {"tracks":{"abcdef12":1.0}})
        with self.assertRaises(ValueError):
            self.check(TRACK, "", {"tracks":{"01234567":1.0}})

    def test_mismatched_rules_and_translated_alias(self):
        self.a.with_suffix(".kicad_dru").write_text("(version 1)")
        self.assertFalse(self.check("", "", {})["matches"])
        bindings({"tracks":{"abcd":1}}, {"tracks":{"T2":1}}, {"T2":"abcd"})
        with self.assertRaises(ValueError):
            bindings({"tracks":{"abcd":1}}, {"tracks":{"T2":2}}, {"T2":"abcd"})


if __name__ == "__main__":
    unittest.main()
