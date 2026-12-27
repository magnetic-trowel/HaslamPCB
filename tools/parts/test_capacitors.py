# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The inductance of every capacitor record is the one its own impedance curve gives (capesl.py); the impedance curves of partgen_murata.py keep the dip."""
import re
from unittest import TestCase

import numpy as np
import _haslam  # noqa: F401
import capesl
import partgen_murata
from haslam.parts import library as partlib


class Inductance(TestCase):
    def test_every_record(self):
        for path in sorted((partlib.ROOT/'capacitor').glob('*.json')):
            r = partlib.load(path)
            if 'esl_nH' not in r['params']:
                continue
            p = dict(r['params'])
            capesl.put(p,r['curves'],'',bool(re.search('tantalum|polymer|alumin',r['family']+r['summary'],re.I)))
            for k in ('esl_nH','esl_100MHz_nH'):
                with self.subTest(path.stem,key=k):
                    self.assertEqual(k in p,k in r['params'])
                    if k in p:
                        self.assertAlmostEqual(r['params'][k]['typ'],p[k]['typ'],delta=.02*p[k]['typ'])


class Dip(TestCase):
    def test_a_resonance_between_two_grid_points(self):
        def z(f):
            return .003+1j*(2*np.pi*f*.4e-9-1/(2*np.pi*f*1e-6))
        grid,fine = np.logspace(3,9,97),np.logspace(4,9,5001)
        points = partgen_murata.with_dip(grid,z(grid),fine,z(fine))
        f,m = np.array(points).T
        own = abs(z(fine))*1e3
        for name,read in dict(linear=np.interp(fine,f,m),semilog=np.interp(np.log(fine),np.log(f),m),
                              loglog=np.exp(np.interp(np.log(fine),np.log(f),np.log(m)))).items():
            with self.subTest(name):
                self.assertLess(abs(read/own-1).max(),.02)
        self.assertLessEqual({partgen_murata.sig(q) for q in grid},set(f))
        self.assertLess(len(points),200)
