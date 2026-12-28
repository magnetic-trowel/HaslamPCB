# SPDX-License-Identifier: GPL-3.0-or-later
"""Separate benchmark receipts from deliverable examples."""
from copy import deepcopy
from io import BytesIO
import unittest
from zipfile import ZipFile

from bundle8 import Bundle, safe_board, validate_name
from runtime8 import reissues


class Export(unittest.TestCase):
    def test_local_paths_in_plot_and_model_settings_only(self):
        board=(b'(board\n (model "C:/fixture/mechanical.step")\n'
               b' (outputdirectory "/opt/example/shared")\n (model "parts/pad.step")\n'
               b' (net 1 "SW")\n)')
        safe=safe_board(board)
        self.assertEqual(safe,board.replace(b"C:/fixture/mechanical.step",b"unavailable.step")
                         .replace(b"/opt/example/shared",b"./"))
        with ZipFile(BytesIO(),"w") as z:
            b=Bundle(z)
            b.add("test/board.kicad_pcb",board)
            self.assertEqual(z.read("test/board.kicad_pcb"),safe)
            for raw in (b'(net 2 "/opt/private/test")',b'{"session_id":"test"}',
                        b"(property "+b"contact"+b"@"+b"example.invalid)"):
                with self.assertRaises(ValueError):
                    b.add("other.kicad_pcb",raw)

    def test_unsafe_destinations_and_ambiguous_content(self):
        for name in ("", "/other", "../x", "out/../x","sub\\branch", "x:/temp", "notes//raw"):
            with self.assertRaises(ValueError):
                validate_name(name)
        with ZipFile(BytesIO(),"w") as z:
            b=Bundle(z)
            b.add("index.csv",b"a")
            b.add("index.csv",b"a")
            self.assertEqual(z.namelist(),["index.csv"])
            with self.assertRaises(ValueError):
                b.add("index.csv",b"b")


class Release(unittest.TestCase):
    def test_only_explicit_version_and_id_may_change(self):
        old={"solver_version":"a","checks_sha256":"one","preserved_sha256":"old",
             "assist":{"variants":[{"id":"a1","edit":{"width":.5}},{"id":"a2","edit":{"width":1.}}]}}
        new=deepcopy(old)
        new["solver_version"]="b"
        for i,item in enumerate(new["assist"]["variants"],1):
            item["id"]="b"+str(i)
        self.assertEqual(reissues(old,new),{"b1":"a1","b2":"a2"})
        for k in ("preserved_sha256","checks_sha256"):
            with self.assertRaises(ValueError):
                reissues(old,dict(new,**{k:"changed"}))
        with self.assertRaises(ValueError):
            reissues(old,old)
        for field,value in (("edit",{"width":.51}),("id","b2"),("id","a2")):
            other=deepcopy(new)
            other["assist"]["variants"][0][field]=value
            with self.assertRaises(ValueError):
                reissues(old,other)


if __name__=="__main__":
    unittest.main()
