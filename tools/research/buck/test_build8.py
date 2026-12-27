# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

from io import BytesIO
from importlib.util import find_spec
from unittest import TestCase,skipUnless
from tempfile import TemporaryDirectory
from pathlib import Path
import os
import shutil
import numpy as np

available = find_spec('scipy')
if available:
    from build8 import ANCHORS,BUILDS,CASES,F,HR,predict,replace,wave


@skipUnless(available,'requires scipy')
class MaterialTests(TestCase):
    def test_export(self):
        for b in BUILDS.values():
            file = BytesIO()
            wave.write(file,step=.05,build=b)
            tree = wave.ET.fromstring(file.getvalue())
            props = tree.find('.//DebyeMaterial/Property').attrib
            eps = float(props['Epsilon'])
            for j in range(1,(len(props)+1)//2):
                tau = float(props[f'EpsilonRelaxTime_{j}'])
                d = float(props[f'EpsilonDelta_{j}'])
                self.assertGreater(min(tau,d),0)
                eps += d/(1+2j*np.pi*ANCHORS*tau)
            np.testing.assert_allclose(eps,b.epsilon(ANCHORS))
            np.testing.assert_allclose(eps.real,b.dk,rtol=.01)
            np.testing.assert_allclose(-eps.imag/eps.real,b.df,rtol=.1)
            plates = tree.findall('.//ConductingSheet')
            self.assertEqual(len(plates),2)
            for plate in plates:
                self.assertAlmostEqual(float(plate.get('Thickness'))*1e6,b.copper_um)
            z = np.fromstring(tree.find('.//ZLines').text,sep=',')
            self.assertIn(b.core_mm/2,z)

    def test_lossless_limit(self):
        s = 2j*np.pi*F
        for dist in (True,False):
            a = predict(s*2e-9,s*1e-13,s*.2e-9,dist)
            np.testing.assert_allclose(a,wave.predict(F,(1e-13,2e-9,.2e-9),dist))
        self.assertEqual(CASES['pec']['build'].metal()[0],'Metal')
        self.assertAlmostEqual(CASES['ideal_core']['build'].epsilon(1e9),HR.epsilon(1e9).real)

    def test_rejection(self):
        for opts in [dict(dk=(4.,)),dict(df=(-.1,)*6),dict(core_mm=np.nan),dict(copper_um=-1)]:
            with self.assertRaises(ValueError):
                replace(HR,**opts)
        with self.assertRaises(ValueError):
            predict(np.array([-1.+1j]),np.array([1j]),0,True)

    @skipUnless(find_spec('haslam') and shutil.which(os.environ.get('HASLAM_KICAD_CLI','kicad-cli')),
                'requires KiCad and Haslam')
    def test_boards(self):
        from stack8 import save
        with TemporaryDirectory() as tmp:
            save(Path(tmp)/'boards')
