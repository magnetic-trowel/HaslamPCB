# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from design12 import DOMAIN,design


class Brief(TestCase):
    def request(self,brief,**extra):
        return dict(schema='haslam.design/1',brief=brief,required={**DOMAIN,**extra})

    def test_equivalent_units(self):
        for brief in ('Non-isolated synchronous buck. Vin 11–15 V, Vout 3320 mV, Pout 5000 mW.',
                      'Input voltage from 11000 mV to 15 V. Output voltage is 3.32 V at 5 W.',
                      '11 V to 15 V input, 3.32V out at 5W. Prefer low ripple.'):
            with self.subTest(brief=brief):
                self.assertEqual(design(self.request(brief))['status'],'research_candidate')

    def test_no_search(self):
        with TemporaryDirectory() as tmp:
            out = Path(tmp)/'study'
            for brief,field in [
                ('Vin 11-16V','vin_V'),('9–15 V in','vin_V'),('Vout 3.32 mV','vout_nominal_V'),
                ('Output voltage 5 W','vout_nominal_V'),('3.32V out at 6W','power_out_W'),
                ('Pout 5 A','power_out_W'),('RIPPLE must not exceed 8 mV','ripple_V'),
                ('Max loss 200 mW','loss_W'),('Must fit inside 20 mm','other'),
                ('Must use TPS62933DRLR','controller'),('Isolated synchronous buck','topology'),
                ('Vin 11–15V and Vin 10–15V','vin_V')]:
                with self.subTest(brief=brief):
                    r = design(self.request(brief),accelerated=out)
                    self.assertEqual(r['status'],'needs_intent')
                    self.assertEqual(r['review'],[field])
                    self.assertFalse(out.exists())

    def test_limits(self):
        brief = 'Maximum ripple 20 mV. Must use TPS62933DRLR.'
        req = self.request(brief,ripple_V=.02,controller='TPS62933DRLR')
        self.assertEqual(design(req)['status'],'no_sampled_match')
        req['required']['ripple_V'] = 20
        self.assertEqual(design(req)['review'],['ripple_V'])
