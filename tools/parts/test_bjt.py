# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The bipolar transistor evaluator (spicebjt.py) and the bipolar records."""
from math import log
from pathlib import Path
from shutil import which
from subprocess import run
from unittest import TestCase,skipUnless
import os
import re
import copy
import corpus_coverage
import _haslam  # noqa: F401
from haslam.parts import library as partlib
import spicebjt

NGSPICE = which(os.environ.get('NGSPICE','ngspice'))
CARD = '''* a made-up card
.MODEL q{0} {0}
+IS=3e-14 BF=250 NF=1.03 VAF=40 IKF=0.08 ISE=2e-13 NE=1.6 BR=4 NR=1.02 VAR=12 IKR=0.3 ISC=3e-13 NC=1.8
+RB=12 IRB=0.001 RBM=2 RE=0.05 RC=0.7 XTB=0.6 XTI=2.5 EG=1.12 CJE=8p VJE=0.7 MJE=0.35 CJC=5p VJC=0.5 MJC=0.3
'''
RECORDS = [r for r in partlib.records().values() if r['class']=='bjt']


def simulate(card,sign,lines,prints,celsius):
    deck = f'* test\n{card}\n{lines}\n.temp {celsius}\n.control\nop\nprint {prints}\n.endc\n.end\n'.replace('SIGN',str(sign))
    out = run([NGSPICE,'-b','/dev/stdin'],input=deck,capture_output=True,text=True).stdout
    return [abs(float(x)) for x in re.findall(r'= (-?\d\.\d+e[-+]\d+)',out)]


class Evaluator(TestCase):
    def test_read(self):
        c = spicebjt.read(CARD.format('pnp'))['qpnp']
        self.assertEqual((c['type'],c['cje'],c['irb']),('P',8e-12,1e-3))

    def test_ideal(self):
        """A bare exponential: IB = IC/BF and VBE = Vt ln(IC/IS + 1)."""
        c = {'type':'N','is':1e-14,'bf':100}
        ib,vbe = spicebjt.active(c,1e-3,5,27)
        self.assertAlmostEqual(ib/1e-5,1,6)
        self.assertAlmostEqual(vbe,300.15/spicebjt.Q_K*log(1e11+1),6)

    def test_junction(self):
        self.assertAlmostEqual(spicebjt.junction({'cjc':4e-12,'vjc':.5,'mjc':.5},'c',1.5)*1e12,2)

    def test_out_of_reach(self):
        with self.assertRaises(ValueError):
            spicebjt.active({'type':'N','is':1e-14,'bf':100,'rc':100},1,5)

    @skipUnless(NGSPICE,'ngspice')
    def test_against_ngspice(self):
        for kind,sign in (('npn',1),('pnp',-1)):
            text = CARD.format(kind)
            (name,c), = spicebjt.read(text).items()
            for amps in (1e-4,1e-2,.15):
                for celsius in (-40,25,125):
                    ib,vbe = spicebjt.active(c,amps,3,celsius)
                    vce,vbs = spicebjt.saturated(c,amps,10,celsius)
                    got = simulate(text,sign,f'I1 0 b DC {{SIGN*{ib!r}}}\nV1 c 0 {{SIGN*3}}\nQ1 c b 0 {name}\nI2 0 d DC {{SIGN*{amps/10}}}\nI3 0 e DC {{SIGN*{amps}}}\nQ2 e d 0 {name}',
                        'i(v1) v(b) v(e) v(d)',celsius)
                    self.assertAlmostEqual(got[0]/amps,1,3,(kind,amps,celsius))
                    for g,w in zip(got[1:],(vbe,vce,vbs)):
                        self.assertAlmostEqual(g,w,4,(kind,amps,celsius))

    @skipUnless(NGSPICE,'ngspice')
    def test_darlington(self):
        text = CARD.format('npn')
        (name,c), = spicebjt.read(text).items()
        pair = spicebjt.Darlington(c,c,3,1e4,500)
        net = f'Q1 c b m {name}\nQ2 c m 0 {name} 3\nR1 b m 10k\nR2 m 0 500'
        for amps in (.003,.05,.2):
            for celsius in (25,125):
                ib,vbe = pair.active(amps,4,celsius)
                got = simulate(text,1,f'I1 0 b DC {ib!r}\nV1 c 0 4\n'+net,'i(v1) v(b)',celsius)
                self.assertAlmostEqual(got[0]/amps,1,3,(amps,celsius))
                self.assertAlmostEqual(got[1],vbe,4,(amps,celsius))
                if amps<.01:            # the resistors take most of the 30 uA
                    self.assertRaises(ValueError,pair.saturated,amps,100,celsius)
                    continue
                vce,vbe = pair.saturated(amps,100,celsius)
                got = simulate(text,1,f'I1 0 b DC {amps/100!r}\nI2 0 c DC {amps}\n'+net,'v(c) v(b)',celsius)
                self.assertAlmostEqual(got[0],vce,delta=2e-4,msg=(amps,celsius))
                self.assertAlmostEqual(got[1],vbe,delta=2e-4,msg=(amps,celsius))


class Records(TestCase):
    def test_polarity(self):
        r = copy.deepcopy(RECORDS[0])
        del r['polarity']
        self.assertTrue(partlib.check(r))
        r = copy.deepcopy(RECORDS[0])
        r['params']['vceo_max_V']['max'] = -40
        self.assertTrue(partlib.check(r))
        self.assertEqual(len({r['polarity'] for r in RECORDS}),2)

    def test_pins(self):
        """Each transistor has one base, one collector (and perhaps a tab) and one emitter."""
        for r in RECORDS:
            pins = [v[0] for v in r['package']['pins'].values()]
            twice = 2 if len(pins)==6 and pins.count('C')<4 else 1
            self.assertEqual((pins.count('B'),pins.count('E')),(twice,2 if 'SOT-343' in r['package']['name'] else twice),r['mpn'])

    def test_curves(self):
        """The order in temperature that tells the curves of a figure apart, checked at the lowest current they share.
        With a resistor from base to emitter the gain at low current is that of the resistor and the lines merge: read at the current of the table."""
        for r in RECORDS:
            c = r['curves']
            for base,rises in (('hfe_vs_ic',True),('vbe_on_vs_ic',False),('vbe_sat_vs_ic',False)):
                have = [k for k in (base+t for t in ('_m55C','_m50C','','_100C','_125C','_150C')) if k in c]
                if len(have)<2:
                    continue
                x = max(c[k]['points'][0][0] for k in have)
                if 'r1_kohm' in r['params'] and base=='hfe_vs_ic':
                    x = r['params']['hfe_at_A']['typ']
                v = [partlib.interpolate(r,k,x) for k in have]
                self.assertEqual(v,sorted(v,reverse=not rises),(r['mpn'],base))
            if 'vbe_on_vs_ic' in c:
                self.assertTrue(.5<partlib.interpolate(r,'vbe_on_vs_ic',max(c['vbe_on_vs_ic']['points'][0][0],r['params']['ic_max_A']['max']/50))<1.6,r['mpn'])
            if 'cib_vs_veb' in c and 'cob_vs_vcb' in c:
                self.assertLessEqual(c['cib_vs_veb']['points'][-1][0],c['cob_vs_vcb']['points'][-1][0],r['mpn'])

    def test_limits_agree(self):
        for r in RECORDS:
            p = r['params']
            ceo = p['vceo_max_V' if 'vceo_max_V' in p else 'vces_max_V']['max']      # a few sheets rate it with the base shorted only, some digital transistors only a supply voltage
            self.assertLessEqual(ceo,next(p[k]['max'] for k in ('vcbo_max_V','vces_max_V','vcev_max_V','vceo_max_V') if k in p),r['mpn'])
            self.assertLessEqual(p['hfe_at_A']['typ'],p['ic_max_A']['max'],r['mpn'])
            least = 1 if 'r1_kohm' in p else 2 if ceo>=300 else 3 if p['ic_max_A']['max']>=7 else 5 if (p.get('ft_MHz',{}).get('min') or 0)>=500 else 8      # built-in 1 kohm resistors: the maker drives IC 10 mA with IB 5 mA; switching-supply (down to 2) and large power parts are driven hard, radio transistors at a gain of 5
            if 'vce_sat_beta_ratio' in p:
                self.assertTrue(least<=p['vce_sat_beta_ratio']['typ']<=max(250,max(v.get('min') or 0 for k,v in p.items() if k.startswith('hfe_') and k.endswith('_ratio') and 'match' not in k)/2),r['mpn'])       # driven at least twice as hard as the gain asks
            else:                            # sheets of radio-frequency transistors print no saturation voltage
                self.assertTrue({'vce_sat_V','vce_sat_beta_ratio'}<={g['key'] for g in r['gaps']},r['mpn'])
            if 'theta_ja_K_W' not in p:      # a declared gap: nothing to hold the power rating against
                self.assertIn('theta_ja_K_W',{g['key'] for g in r['gaps']},r['mpn'])
                continue
            room = p.get('tj_max_C',p.get('tj_abs_max_C',dict(max=150.)))['max']-25
            pairs = ('pd_W','theta_jc_K_W' if 'TC 25' in p.get('pd_W',{}).get('cond','') else 'theta_ja_K_W'),('pd_case_W','theta_jc_K_W'),('pd_package_W','theta_ja_K_W')      # BC857BV: its resistance goes with the rating of the package, not of one transistor
            rises = [p[k]['max']*p[t].get('max',p[t].get('typ')) for k,t in pairs if k in p and t in p]
            if rises and not any(n.startswith('pd_W and theta') for n in r.get('notes',[])):      # a sheet whose two figures do not agree: the record says so
                self.assertLess(min(abs(q/room-1) for q in rises),.25,r['mpn'])

    def test_corpus_names(self):
        corpus_coverage.BIPOLAR.update(r['mpn'] for r in RECORDS)
        records = [(corpus_coverage.stem(r['mpn']),r['mpn']) for r in RECORDS if r['manufacturer']=='onsemi' or r['mpn']=='BC847BS']      # the same types of other makers are in brackets or sheet names of their own
        found = lambda name:{m for m,_ in corpus_coverage.matches(corpus_coverage.plain(name),records)}
        self.assertEqual(found('MMBT3904'),{'MMBT3904LT1G'})
        self.assertEqual(found('BC817'),{'BC817-16LT1G','BC817-25LT1G','BC817-40LT1G'})
        self.assertEqual(found('BC847BS'),{'BC847BS'})
        self.assertEqual(found('BC857BS'),set())          # a dual in another package
        self.assertEqual(found('BC847BDW1T1G'),{'BC847BDW1T1G'})
        self.assertEqual(found('BC81'),set())
