# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase,skipUnless
import numpy as np

available = find_spec('haslam') and find_spec('numba')
if available:
    from routes8 import CASES,ET,F,mesh_route,peec,reference,relative,route,xml
    from mesh2 import topology


@skipUnless(available,'requires research dependencies')
class RoutedTests(TestCase):
    def test_match(self):
        for k in CASES:
            r = route(k)
            tree = ET.fromstring(xml(r,.1))
            self.assertEqual(len(r.sheets),len(tree.findall('.//ConductingSheet')))
            self.assertEqual(len(r.vias),len(tree.findall('.//Cylinder')))
            self.assertEqual(len(r.ports),len(tree.findall('.//LumpedElement')))
            m,d = mesh_route(r,.65)
            topology(m)
            self.assertEqual(len(d),len(r.ports))
            self.assertEqual(len(m.electrodes),4*len(d))
            self.assertEqual(len([x for x in m.pads if x>=0]),0)
        self.assertEqual(len(route('transition').vias),3)
        self.assertLess(route('slot').sheets[-1][1].area,route('plane').sheets[-1][1].area)

    def test_geometry_binding(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            p = root/'route.xml'
            p.write_bytes(xml(route('slot'),.2))
            with self.assertRaises(ValueError):
                reference(root,route('plane'),.2)
            with self.assertRaises(ValueError):
                route('buck_c4',p)

    def test_differential(self):
        for key in ('plane','slot','transition','coupled','buck_c4'):
            r = route(key)
            z,_ = peec(r,.75)
            direct,_ = peec(r,.75,dense=True)
            self.assertLess(relative(z,direct),1e-6)
            self.assertTrue(np.all(z[0].real>0))
            if key=='coupled':
                self.assertGreater(z[1,0].imag,0)
                self.assertLess(z[1,0].imag,z[0,0].imag)

    def test_drive_reversal(self):
        r = route('coupled')
        x = ET.fromstring(xml(r,.1,drive=1))
        self.assertAlmostEqual(float(x.find('.//Properties/Excitation/Primitives/Box/P1').get('Y')),.2)
        self.assertEqual(len(F),5)
