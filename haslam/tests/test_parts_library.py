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

    def test_lands_of_two_nets_do_not_overlap(self):
        r = fix(example())
        r['package'].update(lands_mm=[[1,-1.,0,1.,1.],[2,1.,0,1.,1.],['EP',0,0,.9,1.6]],pins={'1':'A','2':'B','EP':'C'})
        self.assertEqual(partlib.check(r),[])
        r['package']['lands_mm'][2][3:] = [1.6,.9]                             # turned by 90 degrees
        self.assertTrue(any('overlap' in b for b in partlib.check(r)))
        r['package']['pins'] = {'1':'C','2':'C','EP':'C (exposed pad)'}
        self.assertEqual(partlib.check(r),[])

    def test_an_exposed_pad_outside_the_body_was_compared_with_its_drawing(self):
        # printed so by the maker: STBB1 figure 24; the drawings of TI's packages show 2.2 x 3.1 mm of metal under a body of 3 x 3 mm, partly under
        # solder mask; in the DFN3x3A the pad ends in tie bars, 3.21 mm long; JW5116F p. 16 draws the thermal land with its holes past the body;
        # SIL0010C (TPSM265R1 p. 29) draws a land of 0.4 x 4.1 mm, mask opening, under a body of 2.8 x 3.7 mm
        drawn = ('DFN3x3A_8L_EP1_P','(DGR0008A)','(DGQ0010A)','(DGQ0010D)','(DGQ0010E)','(SIL0010C)')
        out = {r['mpn']:r['package']['name'] for r in partlib.records().values() if 'lands_mm' in r.get('package',{}) and partlib.pads_outside(r['package'])}
        self.assertEqual({m for m,name in out.items() if not any(d in name for d in drawn)},{'STBB1-APUR','JW5116FESOP#TRPBF'})
        self.assertEqual(partlib.pads_outside(dict(body_mm=[3,2,1],lands_mm=[[i,0,1,1,1] for i in range(4)]+[['EP',0,0,2,3.1]])),['EP'])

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

    def test_a_condition_with_a_lost_unit_is_refused(self):
        why = partlib.condition_problem
        for key,cond in (('vgs_th_V','VGS = VDS, ID 30 A'),('bvdss_V','VGS 0 V, ID 10 A'),('qrr_nC','IF 8.5 A, di/dt 100 A/ s'),('trr_ns','di/dt 100 A/s'),
                         ('eas_J','IAS 4.8 A, RG 25 W, starting TJ 25 C'),('td_on_ns','VGS 4.5 V, RGEN 6'),('tr_ns','RG 2.5, ID 25 A'),('idm_A','TA 25 C, tp 10 s')):
            self.assertIsNotNone(why(key,cond),cond)
        for key,cond in (('vgs_th_V','VGS = VDS, ID 0.25 A'),('vgs_th_V','ID 250 uA'),('qrr_nC','di/dt 100 A/us'),('trr_ns','di/dt 100 A/s (as printed)'),('rds_on_mohm','VGS 10 V, ID 30 A'),
                         ('eas_J','RG 25 ohm'),('td_on_ns','RGEN 6 ohm, ID 1 A'),('id_A','TA 25 C, t <= 10 s'),('idm_A','tp 0.3 s'),('rg_model_ohm','RGG (data sheet RG 1.3 typ / 2.6 max ohm)')):
            self.assertIsNone(why(key,cond),cond)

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
        curve.update(y='capacitance_uF',points=[[0,10.],[5,6.]])
        self.assertFalse(any('capacitance_uF' in b for b in partlib.check(r)))

    def test_impossible_curve_values(self):
        """What a failed simulation leaves behind: resistance, capacitance or a temperature ratio of zero or below."""
        r = fix(example())
        def bad(x,y,points,key='any_curve'):
            r['curves'] = {key:dict(x=x,y=y,points=points,cond='',src='ds',loc='t',method='model')}
            return any('always above zero' in b for b in partlib.check(r))
        for x,y,points in [('vgs_V','rds_on_mohm',[[4,3.],[5,-.1]]),('frequency_Hz','esr_mohm',[[1e3,-5.],[1e4,2.]]),('vds_V','crss_pF',[[0,90.],[5,0]]),
                           ('tj_C','rds_on_ratio',[[-50,-36.2],[25,1.]]),('if_mA','ctr_ratio',[[1,0.],[5,1.]]),('load_A','esr_ohm',[[0,0.],[1,2.]])]:
            self.assertTrue(bad(x,y,points),(x,y))
            self.assertFalse(bad(x,y,[[q[0],1.] for q in points]),(x,y))
        for x,y,points in [('capacitance_uF','time_ms',[[0,1.],[5,2.]]),('frequency_Hz','reactance_ohm',[[1e3,-5.],[1e6,2.]]),
                           ('ta_C','resistance_change_ohm',[[-40,-1.],[85,1.]]),('ta_C','leakage_ratio',[[-40,0.],[85,1.]])]:
            self.assertFalse(bad(x,y,points),(x,y))
        self.assertFalse(bad('load_A','esr_ohm',[[0,0.],[1,2.]],'esr_min_vs_current'))
        self.assertTrue(bad('load_A','esr_ohm',[[0,-1.],[1,2.]],'esr_min_vs_current'))

    def test_undrawn(self):
        """The part of a curve the figure does not show: only on curves whose reader knows it, and no crash on malformed points."""
        r = fix(example())
        def problems(name,points,gap=[[1.,2.]]):
            r['curves'] = {name:dict(x='capacitance_uF',y='current_mA',points=points,cond='',src='ds',loc='t',method='model',undrawn=gap,note='above the frame')}
            return ' '.join(partlib.check(r))
        good,name = [[.5,3.],[1.,9.],[2.,9.],[3.,1.]],'stable_current_vs_load_vka_vref'
        self.assertNotIn('undrawn',problems(name,good))
        self.assertIn('whose reader knows it',problems('gate_charge',good))
        self.assertIn('neighbouring points',problems(name,good,[[.5,2.]]))
        for points in None,[[1,'a'],3],[[1.,None],[2.,3.]],[3],'ab',[]:
            self.assertIn('two finite',problems(name,points))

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

    def test_capacitor_technology_sets_the_required_facts(self):
        r = fix(example())
        r['class'] = 'capacitor'
        del r['loss_model']
        ceramic = partlib.missing(r)
        self.assertIn('capacitance_vs_dc_bias',ceramic)
        self.assertNotIn('leakage_current_uA',ceramic)
        r['technology'] = 'aluminium electrolytic'
        self.assertTrue(any('anode' in b for b in partlib.check(r)))           # a polar part says which pin is which
        r['package']['pins'] = {'1':'anode (+)','2':'cathode (-)'}
        self.assertEqual(partlib.check(r),[])
        self.assertNotIn('capacitance_vs_dc_bias',partlib.missing(r))
        fact = dict(max=1.,cond='',src='ds',loc='t')
        r['params'].update({k:dict(fact) for k in partlib.POLAR if k not in ('esr_100kHz_mohm','ripple_current_A')})
        self.assertEqual(partlib.missing(r),['esr_100kHz_mohm','ripple_current_A'])
        r['params'].update(impedance_100kHz_mohm=dict(fact),ripple_current_120Hz_85C_A=dict(fact),ripple_current_100kHz_105C_A=dict(fact,max=2.))
        self.assertEqual(partlib.missing(r),[])
        self.assertEqual(sorted(partlib.rated_ripple(r)),[(120,85,1.),(100000,105,2.)])
        r['technology'] = 'aluminium polymer'                                  # only a wet electrolytic may give |Z| for its ESR
        self.assertEqual(partlib.missing(r),['esr_100kHz_mohm'])
        for bad in ('ceramic','film'):
            self.assertTrue(partlib.check(dict(r,technology=bad)))
        self.assertTrue(partlib.check(dict(r,**{'class':'inductor'})))
        r['technology'] = 'niobium oxide'                                      # polar like tantalum
        self.assertEqual(partlib.missing(r),['esr_100kHz_mohm'])
        film = dict(r,technology='film polypropylene',package=dict(r['package'],pins={'1':'lead 1','2':'lead 2'}))
        self.assertEqual(partlib.check(film),[])                               # a film capacitor has no polarity
        self.assertEqual(partlib.missing(film),['dv_dt_V_us','esr_100kHz_mohm','esl_nH'])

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
        # Film parts have no such pair of curves: test_esl_of_film_parts_fits_their_length.
        def slope(name,rec,f):
            return partlib.interpolate(rec,name,f,logx=True,logy=True)
        checked = 0
        for path in sorted((partlib.ROOT/'capacitor').glob('*.json')):
            r = partlib.load(path)
            p = r['params']
            if 'esl_nH' not in p or re.search('tantalum|polymer|alumin',r['family']+r['summary'],re.I) or r.get('technology','').startswith('film '):
                continue
            srf = p.get('srf_model_MHz',p.get('srf_MHz'))['typ']*1e6
            f = max(.3*srf,r['curves']['impedance_vs_frequency']['points'][0][0])
            x = (slope('impedance_vs_frequency',r,f)**2-slope('esr_vs_frequency',r,f)**2)**.5*1e-3
            c = (1-(f/srf)**2)/(2*pi*f*x)
            with self.subTest(path.stem):
                self.assertLess(abs(1/(2*pi*(p['esl_nH']['typ']*1e-9*c)**.5)/srf-1),.15)
            checked += 1
        self.assertGreater(checked,100)

    def test_esl_of_film_parts_fits_their_length(self):
        # A wound film capacitor is a conductor as long as its body and leads. KEMET's R76 sheet (F3034, p. 5) states "Max 1 nH per 1 mm lead
        # and capacitor length", and Vishay's MKP1848C (p. 1) less than 1 nH per mm of pin spacing. The pin spacing alone does not bound the
        # printed values: tall boxes (33 nH at 27.5 mm) and cans exceed 1 nH/mm of it, so the length is the longest side plus 2 mm for each lead,
        # what R76 is measured with. Lowest printed in the ratings tables: 9 nH for a box of 57.5 mm with four leads (TDK B32678T, B32778T), 0.146 nH/mm.
        checked = 0
        for path in sorted((partlib.ROOT/'capacitor').glob('*.json')):
            r = partlib.load(path)
            p = r['params']
            if 'esl_nH' not in p or not r.get('technology','').startswith('film '):
                continue
            esl = p['esl_nH'].get('typ',p['esl_nH'].get('max'))
            length = max(r['package']['body_mm'])+2*2
            with self.subTest(path.stem):
                self.assertLessEqual(esl/length,1)
                self.assertGreaterEqual(esl/length,.14)
                if 'srf_MHz' in p:
                    self.assertAlmostEqual(2*pi*p['srf_MHz']['typ']*1e6*(esl*1e-9*p['capacitance_uF']['typ']*1e-6)**.5,1,delta=.05)
            checked += 1
        self.assertGreater(checked,50)

    def test_a_part_with_windings_cannot_be_read_as_an_inductor(self):
        r = partlib.load(partlib.ROOT/'coupled_inductor'/'MSD1583-103MED.json')
        self.assertEqual(partlib.check(r),[])
        rows = lambda x:x['windings']['rows']
        for change,says in ((lambda x:x.pop('windings'),'at least two rows'),
                            (lambda x:rows(x).pop(),'at least two rows'),
                            (lambda x:rows(x)[0].__setitem__(1,'9'),'pins of package.pins'),
                            (lambda x:rows(x)[1].__setitem__(slice(1,3),['3','1']),'between the same pins'),
                            (lambda x:x['windings'].update(dots='not printed'),'need a gap windings.dots'),
                            (lambda x:x['params']['isat_A'].pop('type'),'which windings carry the current'),
                            (lambda x:x['params']['inductance_uH'].update(cond='100 kHz'),'each winding'),
                            (lambda x:x['params']['isolation_kV'].update(cond='one minute'),'Vrms or Vdc'),
                            (lambda x:x['params']['coupling_ratio'].update(typ=98.),'at most 1'),
                            (lambda x:x['params']['leakage_inductance_uH'].update(typ=10.),'of which it is a part'),
                            (lambda x:x['params'].update(inductance_nH=dict(x['params']['inductance_uH'],typ=1e4)),'inductances are in uH'),
                            (lambda x:x['windings'].update(parallel=[['l1']]),'windings.parallel'),
                            (lambda x:x.update({'class':'transformer'}),'params.inductance_uH: not a key of a transformer'),
                            (lambda x:x.update({'class':'common_mode_choke'}),'params.inductance_uH: not a key of a common_mode_choke'),
                            (lambda x:x.update({'class':'inductor'}),'windings belongs to the classes'),
                            (lambda x:x.update({'class':'inductor'}),'params.leakage_inductance_uH: a part with several windings')):
            x = deepcopy(r)
            change(x)
            self.assertTrue(any(says in b for b in partlib.check(x)),says)

    def test_a_bridge_cannot_be_read_as_a_diode(self):
        r = partlib.load(partlib.ROOT/'bridge'/'MB6S.json')
        self.assertEqual(partlib.check(r),[])
        for change,says in ((lambda x:x['params'].update(if_avg_A=x['params']['io_avg_A']),'if_avg_A is the current of one diode'),
                            (lambda x:x['params']['vf_V'].update(cond='0.5 A, 25 C'),'per diode'),
                            (lambda x:x['package']['pins'].update({'1':'K'}),'AC1, AC2, PLUS and MINUS'),
                            (lambda x:x.update({'class':'diode'}),'io_avg_A is the output of a bridge')):
            x = deepcopy(r)
            change(x)
            self.assertTrue(any(says in b for b in partlib.check(x)),says)

    def foreign(self,record,says,keys):
        """Each of these names of another class is refused in the record."""
        for key in keys:
            x = deepcopy(record)
            x['params'][key] = dict(typ=1.,cond='25 C',src='ds',loc='p. 1',method='table')
            self.assertTrue(any(f'params.{key}: {says}' in b for b in partlib.check(x)),key)

    def test_an_igbt_cannot_be_read_as_a_mosfet(self):
        r = partlib.load(partlib.ROOT/'igbt'/'FGH60N60SMD.json')
        self.assertEqual(partlib.check(r),[])
        for change,says in ((lambda x:x['params'].update(vds_max_V=x['params']['vces_max_V']),'an IGBT states vces_max_V'),
                            (lambda x:x['params']['ic_max_A'].update(cond='TC 25 C'),'the one at 25 C is ic_25C_A'),
                            (lambda x:x['package']['pins'].update({'2':'D'}),'G, C and E')):
            x = deepcopy(r)
            change(x)
            self.assertTrue(any(says in b for b in partlib.check(x)),says)
        self.foreign(r,'an IGBT states',['id_A','rds_on_10V_mohm','rds_on_4V5_mohm','qgd_nC','vf_V','if_avg_A','hfe_ratio','vebo_max_V'])

    def test_a_jfet_cannot_be_read_as_a_mosfet(self):
        r = partlib.load(partlib.ROOT/'jfet'/'BF862.json')
        self.assertEqual(partlib.check(r),[])
        for change,says in ((lambda x:x['params'].update(vgs_th_V=x['params']['vgs_off_V']),'it conducts at VGS 0'),
                            (lambda x:x['params']['vgs_off_V'].update(min=-1.2),'magnitudes'),
                            (lambda x:x.pop('polarity'),'channel type'),
                            (lambda x:x['package']['pins'].update({'3':'B'}),'G, D and S')):
            x = deepcopy(r)
            change(x)
            self.assertTrue(any(says in b for b in partlib.check(x)),says)
        self.foreign(r,'a JFET states',['rds_on_4V5_mohm','vds_max_V','coss_pF','qg_nC','id_A','vceo_max_V'])

    def test_a_fuse_is_not_a_resettable_fuse(self):
        folder = partlib.ROOT
        r = partlib.load(folder/'fuse'/'0466002.NRHF.json')
        self.assertEqual(partlib.check(r),[])
        for key,word in (('ihold_A','rated_current_A'),('r1_mohm','resistance_mohm'),('resistance_ohm','resistance_mohm')):
            bad = json.loads(json.dumps(r))
            bad['params'][key] = dict(bad['params']['rated_current_A'])
            self.assertTrue(any(word in x for x in partlib.check(bad)),key)
        self.foreign(r,'a fuse states',['trip_s','trip_at_A','itrip_A','fault_max_A'])
        r = partlib.load(folder/'resettable_fuse'/'MF-MSMF050-2.json')
        self.assertEqual(partlib.check(r),[])
        self.foreign(r,'a resettable_fuse states',['open_at_pct','open_s','breaking_A','i2t_A2s','drop_mV'])
        for key,value,word in (('rated_current_A',dict(typ=.5),'ihold_A'),('itrip_A',dict(typ=.4),'above ihold_A'),('r1_mohm',dict(max=100),'not below')):
            bad = json.loads(json.dumps(r))
            bad['params'][key] = dict(value,cond='23 C',src='ds',loc='p. 1',method='table')
            self.assertTrue(any(word in x for x in partlib.check(bad)),key)

    def test_a_sensing_thermistor_is_not_an_inrush_limiter(self):
        for kind,mpn,changes in (
                ('ntc','NCP18XH103F03RB',((lambda x:x['params'].update(r_hot_ohm=x['params']['resistance_ohm']),'r_hot_ohm'),
                                          (lambda x:x['params'].update(energy_J=x['params']['resistance_ohm']),'params.energy_J: here an inrush limiter'),
                                          (lambda x:x['params'].update(b_K=x['params']['b25_50_K']),'b25_50_K or b25_85_K'),
                                          (lambda x:x['params']['b_tolerance_pct'].update(cond='B'),'names the B value'),
                                          (lambda x:x['params']['resistance_ohm'].update(typ=1e5),'at 25 C it is'),
                                          (lambda x:x['curves']['resistance_vs_temperature']['points'][3].__setitem__(1,1),'falls as it warms'))),
                ('inrush_limiter','B57236S0100M000',((lambda x:x['params'].update(rated_current_A=x['params']['imax_A']),'imax_A'),
                                                     (lambda x:x['params']['r_hot_ohm'].update(typ=20),'below the cold'),
                                                     (lambda x:x['params'].pop('cload_at_V'),'one without the other'),
                                                     (lambda x:x['params']['temperature_min_C'].update(min=55),'25 C lies')))):
            r = partlib.load(partlib.ROOT/kind/(mpn+'.json'))
            self.assertEqual(partlib.check(r),[])
            for change,says in changes:
                x = deepcopy(r)
                change(x)
                self.assertTrue(any(says in b for b in partlib.check(x)),says)

    def test_a_sense_resistor_says_where_its_rating_holds(self):
        r = partlib.load(partlib.ROOT/'sense_resistor'/'CRA2512-FZ-R020ELF.json')
        self.assertEqual(partlib.check(r),[])
        for change,says in ((lambda x:x['params']['power_at_C'].update(cond='70 C'),'ambient or terminal'),
                            (lambda x:x['params']['tempco_ppm_C'].pop('min'),'signed limits'),
                            (lambda x:x['params'].update(dcr_mohm=x['params']['resistance_mohm']),'states resistance_mohm'),
                            (lambda x:x['package']['pins'].update({'3':'3'}),'SENSE2')):
            x = deepcopy(r)
            change(x)
            self.assertTrue(any(says in b for b in partlib.check(x)),says)

    def test_a_supervisor_says_what_its_output_does(self):
        r = partlib.load(partlib.ROOT/'supervisor'/'TPS3808G33DBVR.json')
        self.assertEqual(partlib.check(r),[])
        for change,says in ((lambda x:x.pop('outputs'),'outputs: a list'),
                            (lambda x:x['outputs'][0].update(active='falling'),'active low or high'),
                            (lambda x:x['outputs'][0].update(pin='PG'),'a name of package.pins'),
                            (lambda x:x['params'].pop('threshold_V'),'params.threshold_V'),
                            (lambda x:x['params'].update(glitch_us=x['params']['reset_timeout_ms']),'needs its depth'),
                            (lambda x:x.update({'class':'ldo'}),'outputs belongs')):
            x = deepcopy(r)
            change(x)
            self.assertTrue(any(says in b for b in partlib.check(x)),says)

    def test_repository_records(self):
        for path,rec in partlib.records().items():
            with self.subTest(path=path.name):
                self.assertEqual(partlib.check(rec,path),[])
                self.assertEqual(partlib.missing(rec),[])

    def test_an_led_is_no_rectifier(self):
        r = partlib.load(partlib.ROOT/'led'/'APT1608SGC.json')
        self.assertEqual(partlib.check(r)+partlib.missing(r),[])
        for key,word in (('vrrm_V','vr_max_V'),('if_avg_A','if_max_mA'),('ifsm_A','ifp_max_mA'),('vz_V','no such fact'),('red_vf_V','several chips')):
            bad = json.loads(json.dumps(r))
            bad['params'][key] = dict(bad['params']['vf_V'])
            self.assertTrue(any(word in x for x in partlib.check(bad)),key)
        for change,word in ((lambda x:x.pop('chips'),'chips'),(lambda x:x['chips'].update(green=['1','2']),'start with A and K'),(lambda x:x['chips'].update(pink=['2','1']),'colour one of'),
                            (lambda x:x['params']['vf_tempco_mV_K'].update(typ=2.),'falls as it warms'),(lambda x:x['curves']['vf_vs_if'].update(x='if_mA'),'vf_V over if_A'),
                            (lambda x:x.update({'class':'diode'}),'chips belongs')):
            bad = json.loads(json.dumps(r))
            change(bad)
            self.assertTrue(any(word in x for x in partlib.check(bad)),word)
        bad = json.loads(json.dumps(r))
        for key in ('intensity_mcd','wavelength_nm','wavelength_peak_nm'):
            del bad['params'][key]
        self.assertEqual(partlib.missing(bad),['intensity_mcd','wavelength_nm'])

    def test_leds_of_several_chips(self):
        part = lambda chips,pins,**params:{'class':'led','chips':chips,'package':{'pins':pins},'params':{k:{'typ':2.} for k in params}}
        self.assertEqual(partlib.led_problems(part({'red':['1','2'],'green':['2','1']},{'1':'A_RED/K_GREEN','2':'A_GREEN/K_RED'},red_vf_V=1,green_vf_V=1)),[])
        two = {'red_1':['1','2'],'red_2':['3','4']},{'1':'A1','2':'K1','3':'A2','4':'K2'}
        self.assertEqual(partlib.led_problems(part(*two,red_1_vf_V=1,red_2_vf_V=1)),[])
        self.assertTrue(partlib.led_problems(part(*two,red_vf_V=1)))
        self.assertTrue(any('ifp_max_mA' in x for x in partlib.led_problems(part(*two,red_2_ifsm_A=1))))
        self.assertTrue(partlib.led_problems(part({'red':['1','2'],'green':['2','1']},{'1':'A_RED','2':'K'})))
        lit = {f'{c}_{k}' for c in ('red','white') for k in partlib.REQUIRED['led']}|{'intensity_mcd'}
        rgbw = part({'red':['1','2'],'white':['3','2']},{'1':'A','2':'K','3':'A'})
        self.assertEqual(partlib.led_missing(rgbw,lit|{'white_cct_K','red_wavelength_nm'}),[])
        self.assertEqual(partlib.led_missing(rgbw,lit|{'red_wavelength_nm'}),['wavelength_nm'])

    def test_a_tuning_fork_slows_away_from_its_turnover(self):
        r = partlib.load(partlib.ROOT/'crystal'/'ABS07-32.768KHZ-T.json')
        self.assertEqual(partlib.crystal_problems(r),[])
        for name in ('min','typ','max'):
            bad = json.loads(json.dumps(r))
            bad['params']['tempco_ppm_C2'][name] = .036
            self.assertTrue(any('negative' in x for x in partlib.crystal_problems(bad)),name)

    def test_a_photodiode_is_no_rectifier(self):
        r = partlib.load(partlib.ROOT/'photodiode'/'BPW34.json')
        self.assertEqual(partlib.check(r)+partlib.missing(r),[])
        for change,word in ((lambda x:x['params'].update(vrrm_V={'max':60.}),'vr_max_V'),(lambda x:x['params'].update(ir_uA={'max':1.}),'dark_current_nA'),
                            (lambda x:x['params'].pop('photocurrent_at_nm'),'missing beside'),(lambda x:x['params'].pop('photocurrent_visible_uA'),'missing beside'),
                            (lambda x:x['package']['pins'].update({'1':'COLLECTOR'}),'A, K')):
            bad = json.loads(json.dumps(r))
            change(bad)
            self.assertTrue(any(word in x for x in partlib.check(bad)),word)
        bad = json.loads(json.dumps(r))
        for key in [k for k in bad['params'] if k.startswith('photocurrent')]:
            del bad['params'][key]
        self.assertEqual(partlib.missing(bad),['photocurrent_uA'])

    def test_no_diode_record_is_an_led(self):
        """Nothing but the class tells a reader what a record is: no part number is in the class led and in one of the diode classes too."""
        plain = lambda kind:{p.stem for p in (partlib.ROOT/kind).glob('*.json')}
        leds = plain('led')
        self.assertTrue(leds)
        for kind in ('diode','zener','protection'):
            self.assertFalse(leds & plain(kind),kind)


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
