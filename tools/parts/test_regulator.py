# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The linear regulator evaluator, and what every committed regulator record must allow it to do."""
import copy
import json
import math
import os
from pathlib import Path
from shutil import which
from subprocess import run
from tempfile import TemporaryDirectory
from unittest import TestCase,skipUnless

import corpus_coverage
import equalfigures
import partgen_leftovers
import partgen_regulator
import partgen_ti_switcher_more
import _haslam  # noqa: F401
from haslam.parts import library as partlib
from haslam.parts import refuse,regulator

NGSPICE = which(os.environ.get('NGSPICE','ngspice'))
RECORDS = [partlib.load(p) for p in sorted((partlib.ROOT/'regulator').glob('*.json'))]
FIXED = {'class':'regulator','mpn':'X','params':dict(vin_V=dict(min=2.5,max=6.),vout_V=dict(min=3.2,typ=3.3,max=3.4),iout_max_A=dict(max=.5),
    dropout_mV=dict(typ=200.,max=400.),dropout_at_A=dict(typ=.5),quiescent_uA=dict(typ=50.),current_limit_A=dict(min=.6),load_regulation_mV_A=dict(max=20.),
    theta_ja_K_W=dict(typ=100.),tj_max_C=dict(max=125.),psrr_dB=dict(typ=70.),psrr_at_Hz=dict(typ=1e3)),
    'curves':dict(dropout_vs_current=dict(points=[[0.,0.],[.5,200.]]),ground_current_vs_current=dict(points=[[0.,50.],[.4,450.]]))}


class Evaluator(TestCase):
    def test_in_regulation(self):
        o = regulator.operating_point(FIXED,5.,.2,ta=40.)
        self.assertEqual((o['vout_V'],o['flags'],o['ground_uA']),(3.3,[],250.))
        self.assertAlmostEqual(o['dissipation_W'],1.7*.2+5*250e-6)
        self.assertAlmostEqual(o['tj_C'],40+100*o['dissipation_W'])
        self.assertAlmostEqual(o['load_step_mV'],4.)

    def test_dropout(self):
        """Input 0.1 V above the output with 0.2 V of typical dropout: the output follows the input."""
        o = regulator.operating_point(FIXED,3.4,.5)
        self.assertAlmostEqual(o['vout_V'],3.2)
        self.assertAlmostEqual(o['vout_min_V'],3.0)
        self.assertIn('in dropout',o['flags'])
        self.assertIn('may be in dropout',regulator.operating_point(FIXED,3.6,.5)['flags'])

    def test_dropout_with_maxima_only(self):
        """Without a typical value the maximum at the same load bounds it, not the one at full load."""
        r = copy.deepcopy(FIXED)
        r['params']['dropout_mV'] = dict(max=655.)
        r['curves'] = dict(dropout_max_vs_current=dict(points=[[.3,150.],[.5,655.]]))
        self.assertEqual(regulator.dropout_mV(r,.3),(150.,'bound'))
        self.assertEqual(regulator.dropout_mV(r,.1),(150.,'bound'))

    def test_flags_and_limits(self):
        self.assertIn('above rated output current',regulator.operating_point(FIXED,5.,.55)['flags'])
        self.assertIn('may be in current limit',regulator.operating_point(FIXED,5.,.65)['flags'])
        self.assertIn('junction above its limit',regulator.operating_point(FIXED,6.,.5)['flags'])
        for vin in (2.4,6.1):
            with self.assertRaises(ValueError):
                regulator.operating_point(FIXED,vin,.1)
        with self.assertRaises(ValueError):
            regulator.operating_point(FIXED,5.,.1,vout=3.)

    def test_only_an_absolute_junction_limit(self):
        """Without an operating limit the absolute maximum is the limit, and the text says so."""
        r = copy.deepcopy(FIXED)
        r['params']['tj_abs_max_C'] = dict(max=150.)
        both = regulator.operating_point(r,6.,.5)
        self.assertEqual(both,regulator.operating_point(FIXED,6.,.5))    # the operating limit goes first
        del r['params']['tj_max_C']
        o = regulator.operating_point(r,6.,.5)
        self.assertGreater(o['tj_C'],150)
        self.assertIn('junction above its absolute maximum',o['flags'])
        self.assertIn('no operating junction limit in the record; checked against the absolute maximum of 150 C',o['notes'])
        self.assertNotIn('junction above its absolute maximum',regulator.operating_point(r,5.,.1)['flags'])
        self.assertEqual(refuse.hot(r,151.),' ABOVE THE LIMIT of 150 C (absolute maximum)')
        self.assertEqual(refuse.hot(FIXED,151.),' ABOVE THE LIMIT of 125 C')
        del r['params']['tj_abs_max_C']
        self.assertIn('no junction limit in the record',regulator.operating_point(r,6.,.5)['notes'])

    def test_only_an_absolute_input_limit(self):
        """Without an operating input range the absolute maximum still refuses an input, and the text says which limit it is."""
        r = copy.deepcopy(FIXED)
        r['params']['vin_abs_max_V'] = dict(max=15.)
        self.assertEqual(regulator.operating_point(r,5.,.2),regulator.operating_point(FIXED,5.,.2))      # the operating range goes first
        del r['params']['vin_V']
        self.assertIn('no operating input range in the record; checked against the absolute maximum of 15 V',regulator.operating_point(r,12.,.01)['notes'])
        with self.assertRaisesRegex(ValueError,'absolute maximum of 15 V'):
            regulator.operating_point(r,15.1,.01)

    def test_adjustable(self):
        r = copy.deepcopy(FIXED)
        r['params'].update(reference_V=dict(min=1.2,typ=1.25,max=1.3),vout_V=dict(min=1.25))
        with self.assertRaises(ValueError):
            regulator.operating_point(r,5.,.1)
        o = regulator.operating_point(r,5.,.1,vout=2.5)
        self.assertAlmostEqual(o['vout_max_V'],2.6)
        del r['params']['vin_V']
        r['params']['vin_minus_vout_V'] = dict(min=3.,max=40.)
        self.assertEqual(regulator.operating_point(r,24.,.01,vout=2.5)['vout_V'],2.5)
        with self.assertRaises(ValueError):
            regulator.operating_point(r,5.,.1,vout=2.5)

    def test_psrr_order(self):
        """The measured curve comes first, then the table, then the model, and the model stops at its range."""
        r = copy.deepcopy(FIXED)
        r['params'].update(model_psrr_ratio=dict(typ=1e-3),model_pole_Hz=dict(typ=1e3),model_zero_Hz=dict(typ=1e5))
        self.assertEqual(regulator.psrr_dB(r,1e3),(70.,'table'))
        self.assertEqual(regulator.psrr_dB(r,10.)[1],'model')
        r['curves']['psrr_vs_frequency_model'] = dict(points=[[10.,60.],[1e4,40.]])
        self.assertEqual(regulator.psrr_dB(r,1e5),(None,None))
        r['curves']['psrr_vs_frequency'] = dict(points=[[10.,80.],[1e5,40.]])
        self.assertAlmostEqual(regulator.psrr_dB(r,1e3)[0],60.)

    @skipUnless(NGSPICE,'needs ngspice')
    def test_model_psrr_against_ngspice(self):
        """The divider of TI's LDO model: RINP || C1 from the input, PSRR*RINP || C2 to the reference."""
        psrr,pole,zero,rinp = 1e-4,2e3,3e4,1e7
        with TemporaryDirectory() as d:
            (Path(d)/'t.cir').write_text(f"""psrr
V1 in 0 dc 0 ac 1
R1 in x {rinp}
C1 in x {1/(2*math.pi*rinp*pole)}
R2 x 0 {rinp*psrr}
C2 x 0 {1/(2*math.pi*rinp*psrr*zero)}
.ac dec 1 10 1e6
.control
run
wrdata out.txt vdb(x)
.endc
.end
""")
            run([NGSPICE,'-b','t.cir'],cwd=d,check=True,capture_output=True)
            rows = [[float(x) for x in line.split()[:2]] for line in (Path(d)/'out.txt').read_text().splitlines()]
        self.assertEqual(len(rows),6)
        for f,y in rows:
            self.assertAlmostEqual(regulator.model_psrr_dB(psrr,pole,zero,f),-y,places=3)


class Negative(TestCase):
    def test_mirror_of_the_positive_part(self):
        neg = dict(FIXED,polarity='N')
        a,b = regulator.operating_point(FIXED,5.,.25),regulator.operating_point(neg,-5.,.25)
        self.assertEqual((b['vin_V'],b['vout_V'],b['vout_min_V'],b['vout_max_V']),(-5.,-a['vout_V'],-a['vout_max_V'],-a['vout_min_V']))
        self.assertEqual((b['dissipation_W'],b['efficiency'],b['flags']),(a['dissipation_W'],a['efficiency'],a['flags']))
        with self.assertRaises(ValueError):
            regulator.operating_point(neg,5.,.25)


class Records(TestCase):
    def test_every_record_evaluates(self):
        """Half load, 2 V of headroom (5 V for the parts that need 3 V, more where the dropout is larger): regulated, or flagged for heat only."""
        self.assertTrue(RECORDS)
        for r in RECORDS:
            p = r['params']
            adjustable = 'reference_V' in p or 'set_current_uA' in p
            vo = 3.3 if adjustable else regulator.limits(p['vout_V'])[1]
            head = max(2,regulator.limits(p['dropout_mV'])[2]/1e3) if 'dropout_mV' in p else 2
            span = p.get('vin_V') or p.get('vin_abs_max_V')
            vin = vo+5 if 'vin_minus_vout_V' in p else max(min(vo+head,span['max']),span.get('min',0))
            with self.subTest(r['mpn']):
                s = -1 if r.get('polarity')=='N' else 1
                vo,vin = s*vo,s*vin
                o = regulator.operating_point(r,vin,regulator.limits(p['iout_max_A'])[2]/2,vout=vo if adjustable else None)
                self.assertAlmostEqual(o['vout_V'],vo,9)
                self.assertLessEqual(set(o['flags']),{'junction above its limit','junction above its absolute maximum'})

    def test_curves_are_physical(self):
        """Dropout rises with current, rejection is positive, typical stays below maximum."""
        for r in RECORDS:
            c = r.get('curves',{})
            with self.subTest(r['mpn']):
                for name in c:
                    y = [v for _,v in c[name]['points']]
                    if name.startswith('dropout'):
                        self.assertTrue(all(b>=a*.97-1 for a,b in zip(y,y[1:])),name)
                    self.assertGreaterEqual(min(y),0,name)
                top = c.get('dropout_max_vs_current')
                low = min((q[0] for n in ('dropout_vs_current','dropout_table_vs_current') for q in c.get(n,{}).get('points',[])),default=0)
                for x,y in top['points'] if top else ():
                    if x<low:      # below its first typical point the helper answers with that point, a higher current
                        continue
                    typ,_ = regulator.dropout_mV(r,x)
                    self.assertTrue(typ is None or typ<=y,x)

    def test_load_current_axis_in_amperes(self):
        rec = json.loads((partlib.ROOT/'regulator'/'MCP1703AT-5002E_MB.json').read_text())
        self.assertEqual(partlib.check(rec),[])
        for q in rec['curves']['dropout_vs_current']['points']:
            q[0] *= 1e3
        self.assertTrue(any('milliamperes' in p for p in partlib.check(rec)))

    def test_a_short_circuit_current_is_not_the_limit(self):
        """A foldback part delivers its rated current although the current into a short is far lower."""
        for r in RECORDS:
            p = r['params']
            if 'current_limit_A' in p:
                i = p['iout_max_A']; rated = i.get('max',i.get('min',i.get('typ')))
                self.assertGreaterEqual(regulator.limits(p['current_limit_A'])[2],rated*.99,r['mpn'])


    def test_one_name_for_the_current_into_a_short(self):
        """A value measured with the output at ground is current_short_A; the limit is measured with the output up."""
        for r in RECORDS:
            p = r['params']
            with self.subTest(r['mpn']):
                self.assertFalse([k for k in [*p,*(g['key'] for g in r['gaps'])] if 'short_circuit' in k])
                self.assertNotRegex(p.get('current_limit_A',{}).get('cond',''),r'shorted|at ground')
                if any('current_short_A' in g['reason'] for g in r['gaps']):
                    self.assertIn('current_short_A',p)

    def test_capacitor_limits(self):
        """The stable range of the output capacitor is a range in milliohms, and so is the region of the figure."""
        for r in RECORDS:
            p,c = r['params'],r.get('curves',{})
            esr = p.get('cout_esr_mohm',{})
            with self.subTest(r['mpn']):
                self.assertTrue('cout_esr_mohm' in p or any(g['key']=='cout_esr_mohm' for g in r['gaps']))
                self.assertLess(esr.get('min',0),esr.get('max',math.inf))
                self.assertGreaterEqual(esr.get('max',math.inf),15)            # an ohm taken for a milliohm
                self.assertLessEqual(esr.get('min',0),300)
                for axis in ('current','cout'):
                    lo,hi = (c.get(f'esr_{k}_vs_{axis}') for k in ('min','max'))
                    if lo and hi:
                        self.assertLess(max(y for _,y in lo['points']),min(y for _,y in hi['points']))

    def test_tabs(self):
        """SOT-89 and SOT-223 have a tab, and every land has a pin."""
        for r in RECORDS:
            k = r['package']
            with self.subTest(r['mpn']):
                if k['name'].startswith(('SOT-89','SOT-223','DPAK','TO-252','TO-263')):
                    self.assertIn('TAB',k['pins'])
                self.assertLessEqual({row[0] for row in k.get('lands_mm',[])},set(k['pins']))
                if set(k['pins'])=={'1','2','3','TAB'} and k['pins']['TAB']!='NOT NAMED' and k['pins']['2'] not in ('NC','EN','CTL','ON/OFF'):      # one piece of metal with the middle lead, unless that lead is a control or not connected
                    self.assertEqual(k['pins']['TAB'],k['pins']['2'])

    def test_pin_order_by_suffix(self):
        """Families whose suffix changes the pin order: read on the pin drawing of each sheet."""
        have = {r['mpn']:r['package']['pins'] for r in RECORDS}
        for mpn,want in (('AP2114H-3.3TRG1','GND OUT IN OUT'),('AP2114HA-3.3TRG1','IN GND OUT GND'),('AP2204R-3.3TRG1','IN GND OUT GND'),
                         ('AP2204RA-3.3TRG1','GND IN OUT IN'),('AP2204RB-3.3TRG1','OUT GND IN GND')):
            with self.subTest(mpn):
                self.assertEqual(' '.join(have[mpn].values()),want)


class Generator(TestCase):
    def test_records_follow_the_generator(self):
        """Pins and variants of every record are those of its generator entry: a record left over from an older run shows here."""
        other = {m for f in partgen_ti_switcher_more.F.values() for m in f['parts']}       # DDR termination regulators of that generator
        have = {r['mpn']:r for r in RECORDS if r['mpn'] not in other}
        own = list(partgen_regulator.F)
        partgen_leftovers.regulators()                                         # puts its families in the place of the others
        entries = {q['mpn']:(f,q) for f in own+partgen_regulator.F for q in f['parts']}
        partgen_regulator.F[:] = own
        self.assertEqual(set(have),set(entries))
        for mpn,(f,q) in entries.items():
            with self.subTest(mpn):
                pad = q.get('pad',f.get('pad'))
                want = {str(i+1):pad if pad and x=='EP' else x for i,x in enumerate(q.get('pins',f.get('pins')).split()) if x!='-'}
                pins = have[mpn]['package']['pins']
                self.assertEqual({k:v for k,v in pins.items() if k in want},want)
                self.assertLessEqual(set(pins)-set(want),{'TAB','7'})
                self.assertEqual([v['mpn'] for v in have[mpn]['variants']],[x['mpn'] for x in f['parts']])

    def test_one_figure_in_several_records(self):
        """same_as names a record that holds the same points from the same place and stands for itself."""
        r = {m:dict(mpn=m,sources=[dict(id='ds',sha256='f')],curves=dict(c=dict(x='a_V',y='b_V',points=p,src='ds',loc='p. 1'))) for m,p in
             dict(A=[[0,1],[1,2]],B=[[0.,1.],[1.,2.]],C=[[0,1],[1,3]]).items()}
        equalfigures.mark(r,{'A','C'})                  # B is not to be written, so it stands for the pair
        self.assertEqual({m:x['curves']['c'].get('same_as') for m,x in r.items()},dict(A='B',B=None,C=None))
        have,marked = {},0
        for kind in equalfigures.CLASSES:
            have.update((q['mpn'],q) for q in (partlib.load(p) for p in (partlib.ROOT/kind).glob('*.json')))
        for m,q in have.items():
            for k,c in q.get('curves',{}).items():
                if 'same_as' in c:
                    marked += 1
                    self.assertEqual(equalfigures.place(q,k),equalfigures.place(have[c['same_as']],k),(m,k))
                    self.assertNotIn('same_as',have[c['same_as']]['curves'][k])
        self.assertGreater(marked,0)

    def test_spice_numbers(self):
        self.assertEqual([partgen_regulator.spice(x) for x in ('1meg','2.5k','10m','3e-3','4u')],[1e6,2.5e3,1e-2,3e-3,4e-6])

    def test_border_of_the_stable_region(self):
        """The figure fills only the side for which the text gives no number, at its narrowest point."""
        curve = lambda *y:dict(points=[[0,y[0]],[1,y[1]]],cond='c',loc='p. 1 figure',uncertainty='u')
        c = dict(esr_min_vs_current=curve(.1,.02),esr_max_vs_current=curve(5.,3.))
        p = {}
        partgen_regulator.stable(p,c)
        self.assertEqual((p['cout_esr_mohm']['min'],p['cout_esr_mohm']['max'],p['cout_esr_mohm']['method']),(100.,3000.,'digitized'))
        p = dict(cout_esr_mohm=dict(min=5.,cond='text',src='ds',loc='p. 2'))
        partgen_regulator.stable(p,c)
        self.assertEqual((p['cout_esr_mohm']['min'],p['cout_esr_mohm']['max'],p['cout_esr_mohm']['loc']),(5.,3000.,'p. 2'))

    def test_corpus_names(self):
        """What boards write for a part against the stem of its record."""
        for mpn,name in (('AP2112K-3.3TRG1','AP2112K-3.3'),('LM1117MPX-3.3/NOPB','LM1117-3.3'),('XC6206P332MR-G','XC6206P332MR'),
                         ('TLV75533PDBVR','TLV75533'),('LP5907MFX-3.3/NOPB','LP5907-3.3'),('MIC5219-3.3YM5','MIC5219-3.3'),('LD1117S33TR','LD1117S33')):
            self.assertTrue(corpus_coverage.matches(corpus_coverage.plain(name),[(corpus_coverage.stem(mpn),mpn)]),mpn)
