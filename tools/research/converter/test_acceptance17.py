# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

from unittest import TestCase
from report17 import ranking
from freeze17 import briefs
from study17 import spec
from stage15 import synthesize
from switch15 import operating
from spice17 import check
import numpy as np
import os
from unittest import skipUnless


class Controls(TestCase):
    def test_pairing(self):
        a = dict(a=[0,1],b=[1,0],c=[2,2])
        b = dict(a=[0,1],b=[1,2],c=[2,2])
        r = ranking(a,b)
        self.assertEqual((r['pairs'],r['recalled'],r['extras']),(3,1,1))
        self.assertEqual(r['matches']['1'],1)
        with self.assertRaises(ValueError):
            ranking(a,{'a':[0,1]})

    def test_spec_transcription(self):
        cases = list(briefs())
        self.assertEqual(len(cases),10)
        for i in (0,2,4):
            self.assertEqual(spec(cases[i]),spec(cases[i+1]))
            self.assertEqual(cases[i]['scenario']['idle_W'],.1)
            self.assertEqual(cases[i]['scenario']['idle_fraction'],.95)

    @skipUnless(os.environ.get('NGSPICE'),'set NGSPICE to the console executable')
    def test_switched_control(self):
        f = dict(R=np.eye(5)*.01,L=np.eye(5)*1e-9,heat=np.eye(5)[None]*.01,
                 contacts=['U1','L1','C1','C6','D1'])
        for b in (list(briefs())[2],list(briefs())[4]):
            models = synthesize(spec(b))
            for kind in {m['kind'] for m in models}:
                m = next(m for m in models if m['kind']==kind)
                model = dict(m,io=.1/m['vo'],forced_pwm_profile=kind!='diode',diode_profile=kind=='diode')
                r = operating(model,f,min(m['lines']),1.,True,circuit_only=True)
                duty = r['events'][0]['fraction']
                r.update(q=[duty] if r['mode']=='dcm' else 1-duty,current_A=model['io'],
                         output_V=m['vo'],factors=dict(winding=1,copper=1,switch=1),ac_increment_W=0.)
                a = check(m,f,r,256)
                self.assertTrue(all(np.isfinite(v) for v in a['error'].values()))
                self.assertGreater(a['measured']['conduction_W'],0)
                self.assertGreater(a['measured']['peak_A'],model['io'])
