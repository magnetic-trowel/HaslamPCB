# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase,skipUnless
import os
import shutil
import numpy as np
from wave8 import CASES,F,Z0,ET,write,predict,delta,through,extract,run


class WaveTests(TestCase):
    def test_grid(self):
        for case in CASES.values():
            output = BytesIO()
            write(output,**case)
            tree = ET.fromstring(output.getvalue())
            for axis,edge in zip('XYZ',(2.,.3,.2)):
                grid = np.fromstring(tree.find('.//'+axis+'Lines').text,sep=',')
                self.assertTrue(np.all(np.diff(grid)>0))
                np.testing.assert_allclose(grid,-grid[::-1])
                self.assertIn(edge,grid)
            self.assertEqual(len(tree.findall('.//ProbeBox')),4)

    def test_matched_line(self):
        c = 1e-13
        s = predict(F,(c,Z0**2*c,0.),True)
        np.testing.assert_allclose(s[:,0],0.,atol=1e-14)
        np.testing.assert_allclose(s[:,1],np.exp(-2j*np.pi*F*Z0*c))

    def test_conservative_range(self):
        self.assertEqual(through(F!=F[4]),2.)
        self.assertEqual(through(F<0),0.)
        a = np.full((1,2),np.exp(1j*np.deg2rad(179)))
        self.assertAlmostEqual(delta(a,a.conj())[1][0],2.)

    @skipUnless(shutil.which(os.environ.get('OPENEMS_BIN','openEMS')),'requires openEMS CLI')
    def test_cli(self):
        with TemporaryDirectory() as path:
            root = Path(path)/'case'
            run(root)
            s,r = extract(root)
            self.assertTrue(105<r['effective_fF']<120)
            self.assertTrue(1.7<r['effective_nH']<2.)
            self.assertLess(abs(s[0,1]-1),.08)
