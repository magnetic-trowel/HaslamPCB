# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The IGBT records against their own tables, and igbt.py."""
import re
import unittest

import _haslam  # noqa: F401
from haslam.parts import igbt
from haslam.parts import library as partlib
from haslam.parts.charger import typ
from refusals import refused,run

RECORDS = [partlib.load(p) for p in sorted((partlib.ROOT/'igbt').glob('*.json'))]
get = lambda mpn:next(r for r in RECORDS if r['mpn']==mpn)
CURVES = {'vce_sat_vs_ic':('vce_sat','V','vce_sat_at_A'),'eon_vs_ic':('eon','mJ','switching_at_A'),'eoff_vs_ic':('eoff','mJ','switching_at_A'),'diode_vf_vs_if':('diode_vf','V','diode_vf_at_A')}


class Records(unittest.TestCase):
    def test_curves_agree_with_the_table(self):
        for r in RECORDS:
            for name,c in r.get('curves',{}).items():
                stem,hot = re.fullmatch(r'(\w+?_vs_i[cf])(_\d+C)?',name).groups()
                fact,unit,at = CURVES[stem]
                key = f'{fact}{hot or ""}_{unit}'
                x = typ(r,at)
                with self.subTest(r['mpn'],curve=name):
                    if c['points'][0][0]<=x<=c['points'][-1][0]:
                        self.assertLess(abs(partlib.interpolate(r,name,x)/typ(r,key)-1),.16)

    def test_every_part_runs(self):
        for r in RECORDS:
            p = r['params']
            with self.subTest(r['mpn']):
                i = min(typ(r,'vce_sat_at_A'),p['ic_max_A']['max'],p.get('diode_vf_at_A',{}).get('typ',1e9))
                x = igbt.loss(r,i,p['vces_max_V']['max']/2,0,.5)
                self.assertAlmostEqual(x['switch_W'],x['vce_V']*i/2,9)
                self.assertEqual('diode_W' in x,'diode_vf_V' in p)
                if 'eon_mJ' in p:                                               # twice the voltage, twice the energy
                    v = typ(r,'switching_at_V')
                    a,b = igbt.loss(r,i,v,16.),igbt.loss(r,i,v/2,16.)
                    self.assertAlmostEqual(a['eon_W'],2*b['eon_W'],9)
                self.assertRaises(ValueError,igbt.loss,r,1.01*p['ic_max_A']['max'],100,0)


class Use(unittest.TestCase):
    def test_hot_values_are_used(self):
        v,t,_ = igbt.drop(get('FGH60N60SMD'),60.)
        self.assertEqual(t,175)
        self.assertAlmostEqual(v,2.1,1)
        e,t,_ = igbt.energy(get('KGF60N65KDFA'),60.,'eoff_mJ')
        self.assertEqual(t,175)
        self.assertAlmostEqual(e,1.8,0)

    def test_command(self):
        out = run(igbt,'IKW25N120T2','--i',20,'--v',540,'--f',8)[1]
        self.assertIn('turn-on with diode recovery',out)
        self.assertIn('an estimate',out)
        self.assertIn('no diode inside',run(igbt,'ISL9V3040D3ST-F085C','--i',5,'--v',14,'--f',0)[1])

    def test_what_the_diode_lacks_is_said(self):
        x = igbt.loss(get('FGA60N65SMD'),60.,400.,10.)                          # twice the rating of the diode, and no curve of its drop
        self.assertNotIn('diode_W',x)
        self.assertAlmostEqual(x['diode_erec_W'],2*.127*10,9)
        self.assertIn('ABOVE ITS RATING of 30 A',x['warnings'][0])
        self.assertIn('conduction loss of the diode',x['missing'][0])
        self.assertIn('diode loss unknown',run(igbt,'FGA60N65SMD','--i',60,'--v',400,'--f',10)[1])
        x = igbt.loss(get('IKW25N120T2'),25.,600.,10.)
        self.assertEqual(x['warnings'],[])
        self.assertIn('recovery loss inside the diode',x['missing'][0])
        self.assertEqual(igbt.loss(get('KGF60N65KDFA'),30.,400.,10.)['missing'],[])
        for r in RECORDS:                                                       # every sheet either gives the energy or the record says that it does not
            self.assertTrue(igbt.hottest(r['params'],'diode_erec_mJ')[0] or 'diode_erec_mJ' in {g['key'] for g in r['gaps']},r['mpn'])

    def test_refusals(self):
        refused(self,igbt,'a supply of 700 V is refused','FGH60N60SMD','--i',10,'--v',700,'--f',8)
        refused(self,igbt,'vce_sat_V is given at 40 A','IKP40N65H5','--i',45,'--v',400,'--f',8)
        refused(self,igbt,'gives no eon_mJ: The sheet gives no switching energy','GT50JR22','--i',10,'--v',300,'--f',8)


if __name__=='__main__':
    unittest.main()
