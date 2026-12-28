# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Benchmark lock controls must never release an original route or component."""
from pathlib import Path
import json
import tempfile
import unittest
from unittest.mock import patch

import neutral_locks9 as locks


TRACK = '''\t(segment
\t\t(start 3 3)
\t\t(end 7 3)
\t\t(width 0.2)
\t\t(locked yes)
\t\t(layer "F.Cu")
\t\t(net "VOUT")
\t\t(uuid "eef7077f-6288-491a-9920-75b1af764638")
\t)
'''
VIA = '''\t(via
\t\t(at 7 3)
\t\t(size 0.6)
\t\t(drill 0.3)
\t\t(layers "F.Cu" "B.Cu")
\t\t(locked yes)
\t\t(net "VOUT")
\t\t(uuid "23178e24-6393-4854-9244-36c8ba9787c0")
\t)
'''


ART = '''\t(footprint "Test:Drawing"
        (locked yes)
        (layer "B.Cu")
        (uuid "81589f07-4c81-4976-8196-d14b0af5b547")
        (at 2 8)
        (property "Reference" "GFX" (at 0 0) (layer "B.Fab"))
        (fp_line (start 0 0) (end 1 0) (stroke (width 0.2) (type solid))
            (layer "B.SilkS") (uuid "d998ea89-67e1-4eed-b323-b1bbc61922c1"))
    )
'''


def board(copper=""):
    return '''(kicad_pcb
\t(version 20260101)
\t(generator "pcbnew")
\t(layers (0 "F.Cu" signal) (2 "B.Cu" signal))
\t(footprint "Test:Anchor"
\t\t(locked yes)
\t\t(layer "F.Cu")
\t\t(uuid "664ea084-e87b-4bd7-afda-9401ea918bbc")
\t\t(at 3 3)
\t\t(property "Reference" "J1" (at 0 0) (layer "F.SilkS"))
\t\t(property "Value" "Anchor" (at 0 0) (layer "F.Fab"))
\t\t(pad "1" smd rect (at 0 0) (size 1 1) (layers "F.Cu") (net "VOUT"))
\t)
\t(gr_rect (start 0 0) (end 10 10) (stroke (width 0.05) (type solid)) (fill no) (layer "Edge.Cuts"))
''' + copper + ")\n"


class NeutralLocksTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data = Path(tmp.name)/"fresh"
        self.path = self.data/"9031"
        self.path.mkdir(parents=True)
        self.output = self.data/"derived"
        (self.data/"start.kicad_pcb").write_text(board())
        (self.data/"fixed.json").write_text('{"J1":"connector"}')
        (self.path/"placed.kicad_pcb").write_text(board())
        (self.path/"routed.kicad_pcb").write_text(board(TRACK+VIA))
        (self.path/"place.json").write_text('{"fixed":{"refs":["J1"]},"physics":false}')
        report = dict(seed=9031,status="routed",fixed_items=0,soft_items=0,opts=dict(passes=0),
                      repair=dict(rounds=[dict(kept=True,level="last_mile free",added=2,
                                               ripped=0,pruned=0,ripped_soft=0)]))
        (self.path/"route.json").write_text(json.dumps(report))
        (self.data/"reference.kicad_pro").write_text("{}")
        self.auth = locks.provenance(self.path)[0]["authorization_sha256"]

    def stage_art(self, art=ART, route=None):
        if route is None:
            route = (TRACK+VIA).replace("\t\t(locked yes)\n", "")
            report = json.loads((self.path/"route.json").read_text())
            report["repair"]["rounds"] = []
            (self.path/"route.json").write_text(json.dumps(report))
        (self.data/"start.kicad_pcb").write_text(board(art))
        (self.path/"placed.kicad_pcb").write_text(board(art))
        for phase in ("routed", "board"):
            (self.path/(phase+".kicad_pcb")).write_text(board(art+route))

    def test_fully_attested_artwork_requires_an_exact_copy(self):
        self.stage_art()
        src = self.path/"board.kicad_pcb"
        src.write_bytes(src.read_text().replace("\n", "\r\n").encode())
        evidence = locks.provenance(self.path)[0]
        self.assertEqual(evidence["unchanged_art"]["refs"], ["GFX"])
        self.assertEqual(evidence["unchanged_art"]["locked"]["GFX"]["drawing_layers"], ["B.SilkS"])
        self.assertEqual(evidence["generated_locks"], {})
        with patch.object(locks.writer, "edit", side_effect=AssertionError("copy must bypass editor")):
            result = locks.derive(self.path, self.output, evidence["authorization_sha256"])
        self.assertTrue(result["copied_unchanged"])
        self.assertEqual(src.read_bytes(), (self.output/"board.kicad_pcb").read_bytes())

    def test_artwork_never_permits_a_route_release(self):
        self.stage_art(route=TRACK+VIA)
        with self.assertRaisesRegex(ValueError, "cannot release"):
            locks.provenance(self.path)

    def test_no_changed_locked_items_at_any_stage(self):
        for phase in ("placed", "routed", "board"):
            for old, new in (("81589f07", "71589f07"), ("d998ea89", "e998ea89"),
                             ("664ea084", "a64ea084"), ("(at 2 8)", "(at 3 8)"),
                             ("(end 1 0)", "(end 1 1)"), ("B.SilkS", "F.SilkS")):
                with self.subTest(phase=phase, change=old):
                    self.stage_art()
                    path = self.path/(phase+".kicad_pcb")
                    path.write_text(path.read_text().replace(old,new))
                    with self.assertRaises(ValueError):
                        locks.provenance(self.path)

    def test_extra_lock_must_be_a_pure_drawing(self):
        for art in (ART.replace("B.SilkS","B.Cu"), ART.replace("B.Fab","B.Mask"),
                    ART.replace("(fp_line", '(pad "1" smd rect (at 0 0) (size 1 1) (layers "B.Cu")) (fp_line'),
                    ART.replace("(fp_line", '(model "hidden") (fp_line')):
            self.stage_art(art)
            with self.assertRaises(ValueError):
                locks.provenance(self.path)

    def test_declarations_and_placement_must_still_agree(self):
        self.stage_art()
        (self.data/"fixed.json").write_text('{"J1":"connector","J2":"user"}')
        with self.assertRaisesRegex(ValueError,"locked interfaces"):
            locks.provenance(self.path)
        (self.data/"fixed.json").write_text('{"J1":"connector"}')
        (self.path/"place.json").write_text('{"fixed":{"refs":["J1","GFX"]},"physics":false}')
        with self.assertRaisesRegex(ValueError, "anchor mismatch"):
            locks.provenance(self.path)

    def test_no_original_copper_with_artwork(self):
        self.stage_art()
        for shape in (TRACK.replace("\t\t(locked yes)\n",""),
                      '(gr_line (start 1 1) (end 2 2) (stroke (width 0.2) (type solid)) (layer "F.Cu"))'):
            (self.data/"start.kicad_pcb").write_text(board(ART+shape))
            with self.assertRaises(ValueError):
                locks.provenance(self.path)

    def test_preserve_anchor_and_projects(self):
        original = (self.path/"routed.kicad_pcb").read_bytes()
        result = locks.derive(self.path,self.output,self.auth)
        self.assertEqual(result["counts"], {"VOUT":2})
        self.assertEqual((self.output/"board.kicad_pro").read_text(), "{}")
        self.assertEqual((self.output/"board.kicad_pcb").read_text(),
                         board((TRACK+VIA).replace("\t\t(locked yes)\n", "")))
        self.assertEqual((self.path/"routed.kicad_pcb").read_bytes(), original)
        with self.assertRaises(ValueError):
            locks.derive(self.path,self.output,self.auth)

    def test_refuse_original_copper_even_if_unlocked(self):
        for path in [self.data/"start.kicad_pcb",self.path/"placed.kicad_pcb"]:
            for item in [VIA, TRACK, TRACK.replace("\t\t(locked yes)\n","")]:
                path.write_text(board(item))
                with self.assertRaisesRegex(ValueError,"inherited"):
                    locks.provenance(self.path)
            path.write_text(board())

    def test_refuse_incomplete_evidence(self):
        (self.path/"routed.kicad_pcb").write_text(board(TRACK))
        with self.assertRaisesRegex(ValueError,"unattributed"):
            locks.provenance(self.path)

    def test_refuse_changed_interfaces(self):
        for name in ("placed","routed","board"):
            path = self.path/(name+".kicad_pcb")
            original = path.read_text() if path.exists() else board(TRACK+VIA)
            for tampered in (original.replace("(at 3 3)", "(at 4 3)"), original.replace("(locked yes)","",1)):
                path.write_text(tampered)
                with self.assertRaisesRegex(ValueError, "anchors changed"):
                    locks.provenance(self.path)
            path.write_text(original)

    def test_refuse_protected_copper(self):
        path = self.path/"route.json"
        doc = json.loads(path.read_text())
        doc["soft_items"] = 1
        path.write_text(json.dumps(doc))
        with self.assertRaisesRegex(ValueError,"protected"):
            locks.provenance(self.path)

    def test_hash_and_geometry_required(self):
        with self.assertRaisesRegex(ValueError,"untrusted"):
            locks.derive(self.path,self.output,"0"*64)
        (self.path/"board.kicad_pcb").write_text(board(TRACK.replace("0.2","0.3")+VIA))
        with self.assertRaisesRegex(ValueError,"differ"):
            locks.provenance(self.path)
        self.assertFalse(self.output.exists())

    def test_writer_must_only_clear_flags(self):
        def bad_writer(src, dst, **kw):
            dst.write_text(board((TRACK+VIA).replace("\t\t(locked yes)\n","").replace("0.2","0.6")))
        with patch.object(locks.writer, "edit", bad_writer), self.assertRaisesRegex(ValueError,"non-lock"):
            locks.derive(self.path,self.output,self.auth)
        self.assertFalse(self.output.exists())

    def test_stale_rule_hash(self):
        (self.data/"reference.kicad_pro").write_text("{ }")
        with self.assertRaisesRegex(ValueError,"stale"):
            locks.derive(self.path,self.output,self.auth)


if __name__ == "__main__":
    unittest.main()
