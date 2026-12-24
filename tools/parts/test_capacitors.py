# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The inductance of every capacitor record is the one its own impedance curve gives (capesl.py)."""
import re
from unittest import TestCase
import _haslam  # noqa: F401
import capesl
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
