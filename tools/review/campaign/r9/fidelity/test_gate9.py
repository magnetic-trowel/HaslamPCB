# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Prospective saved-copper admission. No local applications or campaign data needed."""
from pathlib import Path
import json
import tempfile
import unittest

from gate9 import current, feedback, gate
from realization9 import sha
from test_realization9 import ADD, LAND, PROP, TRACK, VIA, ZONE, pcb


class GateTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.a, self.b = [Path(tmp.name)/(name+".kicad_pcb") for name in ("base","out")]
        self.write(TRACK,TRACK+ADD)
        self.edit = dict(geometry={"tracks":[PROP]})

    def write(self, source, saved):
        self.a.write_text(pcb(source))
        self.b.write_text(pcb(saved))
        self.kw = dict(editable=["GND","VCC"], source_sha256=sha(self.a), saved_sha256=sha(self.b))

    def run_gate(self, **kw):
        r = gate(self.a,self.b,self.edit,**(self.kw|kw))
        json.dumps(r,allow_nan=False)
        self.assertNotIn(str(self.a.parent),str(r))
        return r

    def current(self, r, **kw):
        return current(r,self.a,self.b,self.edit,**(self.kw|kw))

    def test_receipt_tracks_rights_request_and_rules(self):
        r = self.run_gate()
        self.assertTrue(r["eligible"])
        self.assertTrue(self.current(json.loads(json.dumps(r))))
        for options in (dict(assisted=True),dict(preserve=["GND"]),dict(editable=["VCC"])):
            self.assertFalse(self.current(r,**options))
        self.assertFalse(self.current(dict(r,elapsed_s=0.)))
        self.edit["why"]="other"
        self.assertFalse(self.current(r))
        self.edit.pop("why")
        for p in (self.a,self.b):
            p.with_suffix(".kicad_pro").write_text("{}")
        self.assertFalse(self.current(r))
        self.assertTrue(self.run_gate()["eligible"])

    def test_net_reassignment_with_positions(self):
        self.edit["geometry"]["vias"]=[dict(at=[1,2],net="GND",layers=["F.Cu","B.Cu"],size=.6,drill=.3)]
        self.write(TRACK, TRACK+(ADD+VIA).replace("GND","VCC"))
        r = self.run_gate(limit=1)
        self.assertFalse(r["eligible"])
        self.assertFalse(self.current(r))
        self.assertEqual(r["issue_count"],2)
        self.assertEqual(len(r["issues"]),1)
        details=feedback(self.run_gate(limit=0))["issues"]
        for item in details:
            self.assertEqual((item["requested_net"],item["saved_net"],item["index"]),("GND","VCC",0))
        self.assertEqual(next(x["at_mm"] for x in details if x["geometry"]=="vias"),[1,2])

    def test_origin_tampering(self):
        r=self.run_gate()
        self.a.write_text(pcb(LAND))
        self.assertFalse(self.current(r))
        self.assertEqual(self.run_gate()["status"],"stale")
        self.a.unlink()
        self.assertEqual(self.run_gate()["status"],"unverified")
        self.assertFalse(self.current(r))

    def test_added_settings_footprint_or_cross_net_change(self):
        self.edit={}
        for extra in ('(setup (pad_to_mask_clearance 0.1))', LAND):
            self.write(TRACK,TRACK+extra)
            self.assertFalse(self.run_gate()["eligible"])
        self.write(TRACK,TRACK.replace("VCC","GND"))
        r=self.run_gate()
        f=feedback(r,{"T1":"abcdef12"})
        self.assertNotIn("abcdef12",str(f))
        d=f["issues"][0]
        self.assertEqual((d["track"],d["requested_net"],d["saved_net"]),("T1","VCC","GND"))

    def test_unapproved_edit_rejected(self):
        self.assertEqual(self.run_gate(preserve=["GND"])["status"],"unverified")
        self.edit["geometry"]["tracks"]=[dict(PROP,extra="secret")]
        report=self.run_gate()
        self.assertFalse(report["eligible"])
        self.assertNotIn("secret",str(report))
        self.edit={"tracks":{"abcdef12":float("nan")}}
        self.assertFalse(self.run_gate()["eligible"])

    def test_old_receipt_never_rescues_other_target(self):
        r=self.run_gate()
        self.b.write_text(pcb(TRACK))
        self.assertFalse(self.current(r))
        self.assertEqual(self.run_gate()["status"],"stale")
        self.assertEqual(self.run_gate(saved_sha256=sha(self.b))["issues"][0]["kind"],
                         "missing addition")

    def test_width_changed(self):
        self.edit={"tracks":{"abcdef12":.4}}
        self.write(TRACK,TRACK.replace("0.25","0.45"))
        r=self.run_gate()
        d=r["issues"][0]
        self.assertEqual((d["saved_width_mm"],d["requested_width_mm"]),(.45,.4))
        self.write(TRACK,TRACK.replace("0.25","0.4"))
        self.assertTrue(self.run_gate()["eligible"])

    def test_zone_location_and_protection(self):
        self.edit={"geometry":{"pours":[dict(net="GND",layer="B.Cu",ring=[[0,0],[2,0],[0,3]])]}}
        self.write("",ZONE.replace("GND","VCC"))
        d=self.run_gate(assisted=True)["issues"][0]
        self.assertEqual(d["ring_anchor_mm"],[0,0])
        self.edit={}
        self.write(ZONE,ZONE.replace("0 3))))","0 2))))"))
        self.assertFalse(self.run_gate(preserve=["GND"])["eligible"])
        self.assertEqual(self.run_gate()["changed_unprotected_fills"],["GND"])

    def test_sidecar_changed(self):
        self.a.with_suffix(".kicad_dru").write_text("(version 1)")
        self.assertEqual(self.run_gate()["issues"],[dict(kind="rules changed",file_type=".kicad_dru")])

    def test_multiple_board_roots_or_custom_zone_mode(self):
        self.b.write_text(pcb(TRACK+ADD)+pcb(""))
        self.assertFalse(self.run_gate(saved_sha256=sha(self.b))["eligible"])
        self.edit={"geometry":{"pours":[dict(net="GND",layer="B.Cu",ring=[[0,0],[2,0],[0,3]])]}}
        self.write("",ZONE.replace("(fill yes)","(fill yes (island_removal_mode 1))"))
        self.assertEqual(self.run_gate()["issues"][0]["kind"],"unsupported pour settings")


if __name__ == "__main__":
    unittest.main()
