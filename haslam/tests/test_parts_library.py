# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
import json
import re
import tempfile
import unittest
from copy import deepcopy
from math import pi
from pathlib import Path
from haslam.parts import library as partlib


def example():
    src = dict(id='ds',kind='datasheet',url='https://example.com/a.pdf',revision='Rev A',
               retrieved='2026-12-18',sha256=None)
    return dict(schema=partlib.SCHEMA,mpn='TEST-1/X',manufacturer='Example',class_='inductor',
                status='research record',sources=[src],
                package=dict(name='4x4',body_mm=[4,4,3.1],lands_mm=[[1,-1.2,0,1,3.4],[2,1.2,0,1,3.4]],
                             src='ds',loc='p. 2'),
                params=dict(inductance_uH=dict(typ=5.6,cond='100 kHz, 0.1 Vrms',src='ds',loc='table'),
                            dcr_mohm=dict(typ=31.5,max=34.7,cond='25 C',src='ds',loc='table')),
                curves=dict(inductance_vs_current=dict(x='current_A',y='inductance_uH',
                            points=[[0,5.6],[2,5.04],[4.2,3.92]],cond='25 C',src='ds',loc='Fig. 1',
                            method='digitized',uncertainty='2 % of full scale')),
                loss_model=dict(expr='P_W = k*f_Hz**a*dI_A**b',coefficients=dict(k=1e-9,a=1.3,b=2.1),
                                valid='0.2-2 MHz',method='fit',src='ds',loc='loss table'),
                gaps=[dict(key=k,reason='not published') for k in ('isat_A','irms_A','srf_MHz','temperature_max_C')])


def fix(r):
    r = deepcopy(r)
    r['class'] = r.pop('class_')
    return r


class PartLib(unittest.TestCase):
    def test_example_valid(self):
        r = fix(example())
        self.assertEqual(partlib.check(r),[])
        self.assertEqual(partlib.missing(r),[])
        self.assertAlmostEqual(partlib.interpolate(r,'inductance_vs_current',1),5.32)

    def test_file_name_and_folder(self):
        r = fix(example())
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/'inductor'/partlib.filename(r['mpn'])
            p.parent.mkdir()
            p.write_text(json.dumps(r))
            self.assertEqual(p.name,'TEST-1_X.json')
            self.assertEqual(partlib.check(partlib.load(p),p),[])
            self.assertEqual(partlib.main(['partlib',d]),0)
            bad = Path(d)/'capacitor'/p.name
            bad.parent.mkdir()
            bad.write_text(json.dumps(r))
            self.assertEqual(partlib.main(['partlib',d]),1)

    def test_a_model_outside_the_data_sheet_must_be_explained(self):
        r = fix(example())
        r['params']['model_dcr_mohm'] = dict(typ=33.,cond='R2 of the netlist',src='ds',loc='lib')
        self.assertEqual(partlib.check(partlib.annotate(deepcopy(r))),[])
        self.assertNotIn('ambiguities',partlib.annotate(deepcopy(r)))          # inside 31.5 to 34.7
        r['params']['model_dcr_mohm']['typ'] = 20.
        r['notes'] = ['Table and graph disagree on dcr_mohm.','A plain remark.']
        self.assertTrue(any('ambiguities' in b for b in partlib.check(r)))
        partlib.annotate(r)
        self.assertEqual(partlib.check(r),[])
        self.assertEqual([(a['kind'],a['keys']) for a in r['ambiguities']],[('model',['dcr_mohm','model_dcr_mohm']),('figure',['dcr_mohm'])])
        self.assertIn('typ 31.5/max 34.7',r['ambiguities'][0]['says'])
        self.assertEqual(r['notes'],['A plain remark.'])
        self.assertEqual(partlib.annotate(deepcopy(r)),r)                      # nothing changes the second time
        r['ambiguities'][0]['keys'] = ['nothing_V']
        self.assertTrue(partlib.check(r))

    def test_every_land_has_a_net(self):
        r = fix(example())
        r['package']['pins'] = {'1':'A','2':'B'}
        self.assertEqual(partlib.check(r),[])
        r['package']['lands_mm'].append(['EP',0,0,1,1])
        self.assertTrue(any('land EP' in b for b in partlib.check(r)))
        r['package']['lands_mm'][-1][0] = '1-2'
        self.assertTrue(partlib.check(r))                                      # one land, two nets
        r['package']['pins'] = {'1':'A','2':'A'}
        self.assertEqual(partlib.check(r),[])

    def test_what_sets_the_clock(self):
        by = lambda expr: partlib.clock_setter(dict(equations=dict(clock_setting=dict(expr=expr))))
        self.assertEqual([by(x) for x in ('Fixed internal oscillator; no setting pin','R_RT (kohm) = 48000/f_SW(kHz)','C_T = 4e-5*t_on','No clock: hysteretic','sent single pulses')],
                         ['fixed','resistor','capacitor','none',None])
        r = next(x for x in partlib.records().values() if x['class']=='controller' and x['equations'].get('clock_setting',{}).get('set_by')=='fixed')
        r = deepcopy(r)
        r['params'].pop('clock_range_kHz',None)
        self.assertEqual(partlib.check(r),[])
        r['equations']['clock_setting']['set_by'] = 'resistor'                 # then the clock of the test circuit is no clock of a board
        self.assertTrue(any('clock_range_kHz' in b for b in partlib.check(r)))
        del r['equations']['clock_setting']['set_by']
        self.assertTrue(any('set_by' in b for b in partlib.check(r)))

    def test_records_have_their_ambiguities_written_out(self):
        for path,rec in partlib.records().items():
            with self.subTest(path.name):
                self.assertEqual(partlib.annotate(deepcopy(rec)),rec)

    def test_rejections(self):
        base = fix(example())
        cases = [
            ('params','dcr_mohm','min',40.),           # min above typ
            ('params','dcr_mohm','src','nowhere'),     # unknown source
            ('curves','inductance_vs_current','points',[[1,2],[0,3]]),
            ('curves','inductance_vs_current','uncertainty',''),
            ('loss_model','coefficients',None,{'k':float('nan')}),
        ]
        for section,key,field,value in cases:
            r = deepcopy(base)
            if field is None:
                r[section][key] = value
            else:
                r[section][key][field] = value
            self.assertTrue(partlib.check(r),(section,key,field))
        r = deepcopy(base)
        r['params']['dcr'] = dict(typ=1.,cond='',src='ds',loc='t')
        self.assertTrue(partlib.check(r))
        r = deepcopy(base)
        r['gaps'] = []
        self.assertEqual(sorted(partlib.missing(r)),['irms_A','isat_A','srf_MHz','temperature_max_C'])

    def test_curves_state_their_gate_drive(self):
        r = fix(example())
        r['class'],r['polarity'] = 'mosfet','N'
        curve = dict(r['curves']['inductance_vs_current'],x='tj_C',y='rds_on_ratio')
        for cond,ok in (('VGS 4.5 V, ID 3 A; normalized to 25 C',True),('normalized; the figure states no VGS or ID',True),
                        ('drives as labelled, curve 1 of 2 from the top',False)):
            r['curves'] = {'rds_on_vs_temperature':dict(curve,cond=cond)}
            self.assertEqual(not any('must state VGS' in p for p in partlib.check(r)),ok,cond)

    def test_a_gap_names_the_related_fact(self):
        r = fix(example())
        r['params']['theta_jl_K_W'] = dict(typ=30,cond='',src='ds',loc='table')
        for reason,ok in (('Not published.',False),('Only theta_jl_K_W is published.',True)):
            r['gaps'] = [dict(key='theta_jc_K_W',reason=reason)]
            self.assertEqual(partlib.check(r)==[],ok)

    def test_conventions_of_passive_parts(self):
        r = fix(example())
        fact = dict(cond='',src='ds',loc='t')
        r['params']['isat_A'] = dict(fact,typ=4.)
        self.assertTrue(any('isat_drop_pct' in b for b in partlib.check(r)))      # the current without its criterion
        r['params']['isat_drop_pct'] = dict(fact,typ=30)
        self.assertEqual(partlib.check(r),[])
        r['params']['ac_resistance_1000kHz_mohm'] = dict(fact,typ=9.)
        self.assertTrue(any('_1MHz' in b for b in partlib.check(r)))
        r = fix(example())
        r['class'] = 'capacitor'
        curve = dict(fact,x='dc_bias_V',y='capacitance_change_pct',points=[[0,0],[5,-40]],method='vendor-data')
        r['curves'] = dict(capacitance_vs_dc_bias=curve)
        self.assertTrue(any('capacitance_uF' in b for b in partlib.check(r)))
        curve['y'] = 'capacitance_uF'
        self.assertFalse(any('capacitance_uF' in b for b in partlib.check(r)))

    def test_stock(self):
        base = fix(example())
        good = dict(distributor='JLCPCB',part='C97253',library='extended',count=39267,
                    url='https://jlcpcb.com/partdetail/C97253',retrieved='2026-12-18')
        r = deepcopy(base)
        r['stock'] = [good]
        self.assertEqual(partlib.check(r),[])
        for field,value in (('library','cheap'),('distributor','shop'),('url','http://x'),
                            ('retrieved','today'),('count',-1),('count',1.5),('colour','red')):
            r = deepcopy(base)
            r['stock'] = [dict(good,**{field:value})]
            self.assertTrue(partlib.check(r),field)

    def test_index(self):
        r = fix(example())
        r['params']['inductance_uH'] = dict(typ=10.,cond='',src='ds',loc='t')
        text = partlib.index([r])
        self.assertIn('### Inductors (1)',text)
        row = next(l for l in text.splitlines() if l.startswith('| `TEST-1/X`'))
        self.assertIn('| 10 |',row)
        self.assertIn('| –/31.5/34.7 |',row)
        recs = list(partlib.records().values())
        self.assertEqual(partlib.index(recs).count('\n| `'),len(recs))
        width = None
        for line in partlib.index(recs).splitlines():
            if line.startswith('| MPN'):
                width = line.count('|')
            elif line.startswith('|'):
                self.assertEqual(line.count('|'),width,line)

    def test_topology(self):
        for summary,kind in (
                ('4.5-28 V input, 3 A synchronous buck converter with integrated switches','sync buck'),
                ('2-24 V input, non-synchronous (asynchronous) boost regulator with an integrated switch','async boost'),
                ('18 V, 5 A monolithic four-switch buck-boost converter','sync buck-boost'),
                ('Asynchronous boost/SEPIC/inverting current-mode converter with internal switch','async boost/SEPIC/inverting'),
                ('3-20 V input synchronous buck controller, voltage mode','sync buck controller'),
                ('4-36 V input, 2.5 A non-synchronous step-down regulator with internal P-channel DMOS','async buck'),
                ('3-40 V input bipolar DC-DC converter control circuit, buck/boost/inverting','async buck/boost/inverting')):
            self.assertEqual(partlib.topology(summary),kind,summary)

    def test_duplicate_keys_and_nan_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/'x.json'
            p.write_text('{"a": 1, "a": 2}')
            self.assertRaises(ValueError,partlib.load,p)
            p.write_text('{"a": NaN}')
            self.assertRaises(ValueError,partlib.load,p)

    def test_esl_agrees_with_the_self_resonance(self):
        # Im Z/w just above resonance still holds -1/(w^2 C) and is far below the series inductance. Tantalum and polymer
        # parts are left out: their C falls with frequency and their |Z| minimum is not the zero of Im Z.
        def slope(name,rec,f):
            return partlib.interpolate(rec,name,f,logx=True,logy=True)
        checked = 0
        for path in sorted((partlib.ROOT/'capacitor').glob('*.json')):
            r = partlib.load(path)
            p = r['params']
            if 'esl_nH' not in p or re.search('tantalum|polymer|alumin',r['family']+r['summary'],re.I):
                continue
            srf = p.get('srf_model_MHz',p.get('srf_MHz'))['typ']*1e6
            f = max(.3*srf,r['curves']['impedance_vs_frequency']['points'][0][0])
            x = (slope('impedance_vs_frequency',r,f)**2-slope('esr_vs_frequency',r,f)**2)**.5*1e-3
            c = (1-(f/srf)**2)/(2*pi*f*x)
            with self.subTest(path.stem):
                self.assertLess(abs(1/(2*pi*(p['esl_nH']['typ']*1e-9*c)**.5)/srf-1),.15)
            checked += 1
        self.assertGreater(checked,100)

    def test_repository_records(self):
        for path,rec in partlib.records().items():
            with self.subTest(path=path.name):
                self.assertEqual(partlib.check(rec,path),[])
                self.assertEqual(partlib.missing(rec),[])


def test_a_marked_model_file_gives_no_values():
    """A model file with a proprietary notice is linked, never a source of values."""
    marked = sorted(partlib.marked_models())[0]
    fact = lambda src: {'typ':1.,'cond':'','src':src,'loc':'p. 1'}
    r = {'sources':[{'id':'ds','url':'https://a.example/d.pdf','sha256':'0'*64},{'id':'model','url':'https://a.example/m.lib','sha256':marked}],
         'params':{'vf_V':fact('ds'),'model_is_A':fact('model')},'curves':{'vf_vs_if_model':dict(src='model')},
         'models':[{'kind':'spice','url':'https://a.example/m.lib','note':'values in params model_*'}],
         'notes':['Cathode band at pin 1.','The model leaks 3 uA at 40 V.'],'summary':'X: a diode, maker SPICE model evaluated.'}
    assert any('proprietary' in w for w in partlib.check(r))
    partlib.annotate(r)
    assert list(r['params'])==['vf_V'] and not r['curves'] and [s['id'] for s in r['sources']]==['ds']
    assert r['models']==[{'kind':'spice','url':'https://a.example/m.lib','note':partlib.MARKED}]
    assert r['notes']==['Cathode band at pin 1.'] and r['summary']=='X: a diode.'
    assert not any('proprietary' in w for w in partlib.check(r))


if __name__=='__main__':
    unittest.main()
