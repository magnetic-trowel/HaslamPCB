# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The table notation of partgen_bjt_makers.py, on a made-up page, and the naming of its records."""
from unittest import TestCase,mock

import _haslam  # noqa: F401
from haslam.parts import library as partlib
import bjt_sheets
import corpus_coverage
import equalbjts
import partgen_bjt
import partgen_bjt_makers as makers

PAGE = '''Collector-Emitter Voltage   VCEO   -45   V
Collector Current - Continuous   IC   500   mA
DC Current Gain   hFE   IC=10mA, VCE=1V   100   250   -
                        IC=500mA, VCE=1V   40   -   -
Collector-Emitter Saturation Voltage   VCE(sat)   IC=500mA, IB=50mA   -   700   mV
Current Gain Bandwidth Product   fT   IC=10mA, VCE=5V, f=100MHz   100   -   MHz
Storage Time   ts   200   ns
Fall Time   tf   60   ns
'''


class Notation(TestCase):
    def rows(self,table):
        with mock.patch.object(makers,'text',lambda pdf,page:PAGE):
            return makers.rows(None,table)

    def test_rows(self):
        r = self.rows('L 1 ceo 45 ic 500\nH 1 V1 10*:100//250 500p:40//\nS 1 500,50://.7\nF 1 10,5,100:100//\nW 1 typ - - 200 60 | on | off')
        self.assertEqual({k:[v.get(n) for n in ('min','typ','max')] for k,v in r.items()},dict(vceo_max_V=[None,None,45],ic_max_A=[None,None,.5],hfe_ratio=[100,None,250],hfe_500mA_ratio=[40,None,None],
            vce_sat_V=[None,None,.7],ft_MHz=[100,None,None],storage_time_ns=[None,200,None],fall_time_ns=[None,60,None]))
        self.assertEqual(r['hfe_500mA_ratio']['cond'],'IC 500 mA, VCE 1 V, pulsed')
        self.assertEqual(r['fall_time_ns']['cond'],'off')

    def test_refuses_what_is_not_printed(self):
        for line in ('L 1 ceo 65','H 1 V3 10:100//','S 1 500,25://.7','F 1 10,5,30:100//','L 1 ebo 40'):
            self.assertRaisesRegex(ValueError,'not printed',self.rows,line)

    def test_refuses_a_number_without_its_column(self):
        for line in ('H 1 V1 10:100','S 1 500,50:.7','F 1 10,5,100:100','storage_time_ns|1|200|1|off','C 1 ob 5:4','I 1 cbo 5:4','T 1 pd .3','H 1 V1 10:100/250'):
            self.assertRaisesRegex(ValueError,'column',self.rows,line)

    def test_amount(self):
        self.assertEqual([makers.amount(x)[1] for x in ('.01','.1','2.5','150','1000','1500')],['10uA','0A1m','2mA5','150mA','1A','1A5'])

    def test_maker_in_brackets(self):
        self.assertEqual(corpus_coverage.stem('MMBT3904 (Panjit)'),corpus_coverage.stem('MMBT3904'))


class Meaning(TestCase):
    """One meaning per key: the printed junction limit is a rating unless the sheet calls the range an operating one."""

    def record(self):
        return dict(package=dict(name='SOT-23'),params=dict(tj_max_C=dict(max=150.,cond='junction',loc='p. 2 Maximum ratings')),gaps=[])

    def test_rating_only(self):
        rec = makers.one_meaning(self.record(),lambda page:'Junction temperature  150 C')
        self.assertIn('tj_abs_max_C',rec['params'])
        self.assertNotIn('tj_max_C',rec['params'])
        self.assertEqual([g['key'] for g in rec['gaps']],['tj_max_C'])

    def test_operating_range(self):
        rec = makers.one_meaning(self.record(),lambda page:'Operating and Storage Junction Temperature Range  -55 to +150 C')
        self.assertIn('tj_max_C',rec['params'])
        self.assertEqual(rec['gaps'],[])

    def test_power_by_the_face_it_is_rated_at(self):
        for cond,key in (('TC 25 C','pd_case_W'),('TS 74 C, at the soldering point','pd_solder_W'),('TA 25 C, FR-4 board','pd_W')):
            rec = self.record()
            rec['params']['pd_W'] = dict(max=2.,cond=cond)
            rec = makers.one_meaning(rec,lambda page:'Operating junction temperature 150 C')
            self.assertIn(key,rec['params'])
            self.assertEqual('pd_W' in {g['key'] for g in rec['gaps']},key!='pd_W')

    def test_second_resistor_from_the_ratio(self):
        rec = self.record()
        rec['params'].update(r1_kohm=dict(typ=2.2,loc='p. 2'),r1_r2_ratio=dict(typ=.047,loc='p. 3'))
        r2 = makers.one_meaning(rec,lambda page:'Operating junction temperature 150 C')['params']['r2_kohm']
        self.assertEqual((r2['typ'],r2['method']),(46.8,'computed'))
        self.assertIn('2.2 / 0.047',r2['cond'])


class Columns(TestCase):
    def test_contradiction_fails_unless_explained(self):
        hit = 'ft_MHz',dict(max=100.),dict(max={'min'}),2,'fT 100 - MHz'
        with mock.patch.object(makers.check_columns,'check',lambda rec,sheets:([hit],1)):
            self.assertEqual(len(makers.columns({},None,{})),1)
            self.assertEqual(makers.columns({},None,dict(ft_MHz='why')),[])


class Range(TestCase):
    """A curve that covers less than those of the same figure is noted, not passed over."""

    def test_short(self):
        c = lambda a,b:dict(points=[[a,1],[b,1]])
        self.assertEqual(makers.short(dict(hfe_vs_ic=c(.001,1),hfe_vs_ic_150C=c(.001,.9),cob_vs_vcb=c(1,30),cib_vs_veb=c(.5,5))),[])
        self.assertEqual([n.split(':')[0] for n in makers.short(dict(hfe_vs_ic=c(.001,1),hfe_vs_ic_150C=c(.001,.4),hfe_vs_ic_m55C=c(.01,1)))],['hfe_vs_ic_150C','hfe_vs_ic_m55C'])

    def test_records(self):
        ours = {m for s in bjt_sheets.SHEETS for m in s['parts']}
        for r in (q for q in partlib.records().values() if q['class']=='bjt'):
            if r['mpn'] in ours:
                self.assertLessEqual(set(makers.short(r['curves'])),set(r.get('notes',[])),r['mpn'])


class Guided(TestCase):
    def test_pieces_go_to_the_curve_they_follow(self):
        fig = dict(limits=(0.,1.,0.,1.),x='linear',y='linear',traces=[dict(points=p) for p in ([(0,.2),(.5,.5)],[(.5,.5),(1,.8)],[(0,.8),(1,.2)],[(.3,.05),(.35,.6)])])
        got = partgen_bjt.guided(fig,dict(a=[(0,.2),(1,.8)],b=[(0,.8),(1,.2)]))
        self.assertEqual({n:(round(p[0][1],3),round(p[-1][1],3)) for n,p in got.items()},dict(a=(.2,.8),b=(.8,.2)))
        self.assertEqual(len(got['a']),251)


class EqualCurves(TestCase):
    def record(self,mpn,volts,scale=1.,maker='A'):
        points = [[x,scale*y] for x,y in ((.001,100),(.01,150),(.1,140),(.5,90),(1,50))]
        return dict(mpn=mpn,manufacturer=maker,params=dict(vceo_max_V=dict(max=volts)),curves=dict(hfe_vs_ic=dict(x='ic_A',y='hfe_ratio',cond='VCE 5 V',points=points)))

    def names(self,*records):
        found = {r['mpn']:r for r in records}
        equalbjts.mark(found)
        return {m:r['curves']['hfe_vs_ic'].get('same_as') for m,r in found.items()}

    def test_highest_voltage_stands_for_the_group(self):
        self.assertEqual(self.names(self.record('a',45),self.record('b',80),self.record('c',60,1.1)),dict(a='b',b=None,c=None))

    def test_one_curve_between_makers_is_no_proof(self):
        self.assertEqual(self.names(self.record('a',45),self.record('b',80,maker='B')),dict(a=None,b=None))
