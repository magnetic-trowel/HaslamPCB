# SPDX-License-Identifier: GPL-3.0-or-later
"""Checks for the optional installed review kit, including real PCB parsing."""
from contextlib import redirect_stdout
import importlib.util
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

spec=importlib.util.spec_from_file_location("review_source",Path(__file__).with_name("review_source.py"))
app=importlib.util.module_from_spec(spec)
try:
    spec.loader.exec_module(app)
except ModuleNotFoundError as e:
    if e.name!="haslam_review":
        raise
    raise unittest.SkipTest("install the review wheel to exercise the source checker") from e

XML=b"""<export><components><comp ref="J1"><value>Header</value>
<footprint>Kit:Pair</footprint></comp></components>
<nets><net name="A"><node ref="J1" pin="1"/><node ref="J1" pin="2"/></net>
<net name="B"><node ref="J1" pin="3"/></net></nets></export>"""
NET=b"""(export (components (comp (ref "J1")(value "Header")(footprint "Kit:Pair")))
(nets (net (name "A")(node (ref "J1")(pin "1"))(node (ref "J1")(pin "2")))
(net (name "B")(node (ref "J1")(pin "3")))))"""
PINS=["J1","Header",[["1","A",""],["2","A",""],["3","B",""]]]


def output(*rows):
    return json.dumps(dict(schema="haslam.review.netlist/1",parts=[PINS,*rows])).encode()


def pcb(directory, pads=("A","A","B"), extra=""):
    path=Path(directory)/"test.kicad_pcb"
    lands="".join(f'(pad "{pin}" smd rect (at {x} 0)(size 1 1)(layers "F.Cu")(net "{net}"))'
                  for x,(pin,net) in enumerate(zip(["1","2","3","3","MP","MP"],pads),start=1))
    path.write_text(f'''(kicad_pcb (version 20260101)
        (layers (0 "F.Cu" signal) (2 "B.Cu" signal))
        (footprint "Kit:Pair" (layer "F.Cu")(at 0 0)
            (property "Reference" "J1")(property "Value" "Header"){lands})
        {extra})''')
    return path


class CheckSource(unittest.TestCase):
    def compare(self,source=XML,*args,**kw):
        with TemporaryDirectory() as folder:
            return app.compare(source,app.Snapshot(pcb(folder,*args,**kw)).board)

    def test_three_sources(self):
        self.assertEqual(app.read_source(XML),app.read_source(NET))
        for src in (XML,NET,output()):
            result=self.compare(src)
            self.assertTrue(result["assignments_match"])
            self.assertEqual(result["counts"],{})
            self.assertEqual(result["common_pins"],3)

    def test_labels_and_connectivity_are_different(self):
        renamed=self.compare(XML,["N","N","B"])
        self.assertTrue(renamed["groups_match"])
        self.assertFalse(renamed["assignments_match"])
        self.assertEqual(renamed["counts"],{"renamed_groups":1})
        crossed=self.compare(XML,["A","B","B"])
        self.assertFalse(crossed["groups_match"])
        self.assertEqual(crossed["counts"],{"split_assignments":1,"merged_assignments":1})

    def test_footprint_and_value(self):
        other=XML.replace(b"Header",b"Socket").replace(b"Kit:Pair",b"Kit:Pin")
        result=self.compare(other)
        self.assertTrue(result["groups_match"])
        self.assertEqual(result["counts"],{"part_differences":1})
        self.assertEqual(result["inspect"]["part_differences"][0]["value"]["board"],"Header")

    def test_missing_pin_and_mounting_lands_are_separate(self):
        parts=["A","A","B","B","",""]
        result=self.compare(XML.replace(b'pin="2"',b'pin="4"'),parts)
        self.assertFalse(result["groups_match"])
        self.assertEqual(result["inspect"]["missing_assignments"][0]["pin"],"4")
        self.assertEqual(result["inspect"]["extra_assignments"][0]["pin"],"2")
        self.assertEqual(result["inspect"]["unassigned_lands"][0]["land_count"],2)
        parts[3]="C"
        self.assertEqual(self.compare(XML,parts)["counts"]["inconsistent_lands"],1)

    def test_duplicate_holes_are_advisory_only(self):
        holes='(footprint "Hole" (layer "F.Cu")(at 0 9)(property "Reference" "H"))'*2
        row=["H","Hole",[]]
        check=self.compare(XML,extra=holes)
        self.assertTrue(check["groups_match"])
        self.assertEqual(check["inspect"]["board_only_parts"],[dict(ref="H",count=2)])
        for extra,n in [(holes,2),("",0)]:
            check=self.compare(output(row,row),extra=extra)
            self.assertTrue(check["groups_match"])
            self.assertEqual(check["source_parts"],3)
            report,=check["inspect"]["repeated_pinless_refs"]
            self.assertEqual((len(report["source"]),len(report["board"])),(2,n))
        self.assertFalse(self.compare(extra=holes.replace('"H"','"J1"'))["groups_match"])
        with self.assertRaises(ValueError):
            app.read_source(output(["J1","Hole",[]]))

    def test_reject_invalid_or_ambiguous_input(self):
        for data in (XML.replace(b'pin="1"',b'pin="2"'),NET+NET,b"(kicad_sch)",
                     XML.replace(b'</value>',b'</value><value>Another</value>'),
                     XML.replace(b'</comp>',b'<footprint>Wrong</footprint></comp>'),
                     NET.replace(b'(pin "1")',b'(pin "1")(pin "2")'),
                     NET.replace(b'(name "A")',b'(name "A")(name "B")'),
                     NET.replace(b'(ref "J1")',b'(ref "J1" "J2")'),
                     b'<!DOCTYPE export [<!ENTITY e "alias">]>'+XML,
                     b'{"parts": [],"parts":[]}',output(PINS),b'<export/>'):
            with self.subTest(data=data),self.assertRaises(ValueError):
                app.read_source(data)

    def test_cli_exit_and_scope(self):
        with TemporaryDirectory() as directory:
            source=Path(directory)/"input.xml"
            source.write_bytes(XML)
            for pins,exitcode in [(["A","A","B"],0),(["B","B","A"],1)]:
                board=pcb(directory,pins)
                for limit,size in [(1,1),(0,2)]:
                    stream=StringIO()
                    with redirect_stdout(stream):
                        self.assertEqual(app.main([str(board),str(source),"--limit",str(limit)]),exitcode)
                    result=json.loads(stream.getvalue())
                    self.assertEqual(len(result["source_sha256"]),64)
                    if exitcode:
                        self.assertEqual(result["counts"]["renamed_groups"],2)
                        self.assertEqual(len(result["inspect"]["renamed_groups"]),size)

    def test_self_export_does_not_prove_intent(self):
        with TemporaryDirectory() as folder:
            board=pcb(folder)
            source=Path(folder)/"copy.json"
            data=json.loads(output())
            data.update(board_sha256=app.Snapshot(board).saved.board_sha256,warnings=["unknown role"])
            source.write_text(json.dumps(data))
            stream=StringIO()
            with redirect_stdout(stream):
                self.assertEqual(app.main([str(board),str(source)]),1)
            self.assertEqual(json.loads(stream.getvalue())["counts"],
                             {"same_board_source":1,"source_warnings":1})


if __name__=="__main__":
    unittest.main()
