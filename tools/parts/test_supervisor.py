# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Supervisor records: every order code read a second time, the numbers of a record against each other, and supervisor.py."""
import re
import unittest

import _haslam  # noqa: F401
from haslam.parts import board,supervisor
from haslam.parts import library as partlib
from refusals import refused,run

RECORDS = {r['mpn']:r for p in sorted((partlib.ROOT/'supervisor').glob('*.json')) for r in [partlib.load(p)]}
OPEN,PULL,PUSH,HIGH = ('open drain','low'),('open drain with pull-up','low'),('push-pull','low'),('push-pull','high')
TENTHS = {'22':2.25,'23':2.25,'24':2.4,'25':2.25,'26':2.63,'29':2.93,'30':2.63,'31':3.08,'33':2.93,'40':4.0,'43':4.38,'44':4.38,'45':4.55,'46':4.63,'50':4.55}
LETTERS = dict(L=4.63,M=4.38,J=4.0,T=3.08,S=2.93,R=2.63,Z=2.32,Y=2.19,W=1.67,V=1.58,H=4.55,X=1.63)
ms = lambda a,b:(a,b)
# expression over the order code: (typical threshold in V of its first group, (shortest, longest) time-out in ms of its last group, output). A second reading of
# the order and marking lists of the sheets, apart from the tables of partgen_supervisor.py
CODES = [
    (r'(?:MAX|NC[PV])8(03|09|10)([LMJTSRH])TRG',lambda n,c:(LETTERS[c],ms(140,460),dict(zip(('03','09','10'),(OPEN,PUSH,HIGH)))[n])),
    (r'(?:MAX|NC[PV])8(03|09|10)S[NQ](\d{3})(D\d)?T1G',lambda n,c,d:(int(c)/100,{None:ms(140,460),'D1':ms(1,3.3),'D2':ms(20,66),'D3':ms(100,330)}[d],dict(zip(('03','09','10'),(OPEN,PUSH,HIGH)))[n])),
    (r'APX803S(0[05])?-(\d\d)S[AR]-7',lambda d,c:(TENTHS[c],{None:ms(140,280),'05':ms(20,70),'00':ms(1,3.3)}[d],OPEN)),
    (r'APX803(D?)-(\d\d)SAG-7',lambda d,c:(TENTHS[c],ms(1,3.3) if d else ms(140,280),OPEN)),
    (r'APX81([12])-(\d\d)UG-7',lambda n,c:(TENTHS[c],ms(140,280),PUSH if n=='1' else HIGH)),
    (r'STM8(?:09|11)([LMTSR])W[X1]6F',lambda c:(LETTERS[c],ms(140,280),PUSH)),
    (r'TPS3808G(\d+)DBVR',lambda c:({'01':.405,'09':.84,'12':1.12,'125':1.16,'15':1.4,'18':1.67,'19':1.77,'25':2.33,'30':2.79,'33':3.07,'50':4.65}[c],ms(12,28),OPEN)),
    (r'TPS383[19]([A-Z]\d\d)D(?:BZ|QN)R',lambda c:(dict(A09=.9,G12=1.1,E16=1.52,G18=1.67,G25=2.325,L30=2.63,K33=2.93,G33=3.08,K50=4.38)[c],ms(120,350),PUSH)),
    (r'TPS3840(PL|PH|DL)(\d\d)DBVR',lambda o,c:(int(c)/10,ms(None,.05),dict(PL=PUSH,PH=HIGH,DL=OPEN)[o])),
    (r'TLV8(03|09|10)E([ABCDF])(\d\d)[RV]?DBZR',lambda n,d,c:({**TENTHS,'17':1.7,'26':2.64,'30':3.08,'42':4.2}[c],dict(A=ms(130,270),B=ms(None,.08),C=ms(6.5,13.5),D=ms(33,67),F=ms(260,540))[d],
                                                                 {'03':OPEN,'09':PUSH,'10':HIGH}[n])),
    (r'TLV8[056]3([ZRSM])DBZR',lambda c:(dict(Z=2.25,R=2.64,S=2.93,M=4.38)[c],ms(120,280),OPEN)),
    (r'TLV809([JLKI]\d\d)DB[ZV]R',lambda c:(dict(J25=2.25,L30=2.64,K33=2.93,I50=4.55)[c],ms(120,280),PUSH)),
    (r'TPS38(2[03458])A?-(\d\d)DBVR',lambda n,c:(TENTHS[c],ms(15,37) if n=='20' else ms(120,300),OPEN if n=='28' else PUSH)),
    (r'TLV840[NCM]A([DP])L(\d\d)DBVR',lambda o,c:(int(c)/10,ms(None,.08),OPEN if o=='D' else PUSH)),
    (r'LM8(09|10)M3X-([\d.]+)/NOPB',lambda n,c:(float(c),ms(140,560),PUSH if n=='09' else HIGH)),
    (r'MCP1([23])0T-(\d{3})I/TT',lambda n,c:({'270':2.625,'300':2.925,'315':3.075,'450':4.375,'460':4.475,'475':4.625,'485':4.725}[c],ms(150,700),PULL if n=='3' else OPEN)),
    (r'MCP1(02|03|11|12|21|31)T-(\d{3})[IE]/(?:TT|LB)',lambda n,c:({'195':1.9,'240':2.32,'270':2.63,'290':2.9,'300':2.93,'315':3.08,'450':4.38,'475':4.63}[c],ms(None,None) if n in ('11','12') else ms(80,180),
                                                                    {'11':OPEN,'21':OPEN,'31':PULL}.get(n,PUSH))),
    (r'MIC803-(\d\d)(D\d)V[MC]3-TR',lambda c,d:({**TENTHS,'30':3.0,'41':4.1}[c],dict(D2=ms(20,44),D3=ms(140,360),D4=ms(1120,2400))[d],OPEN)),
    (r'SGM8(03|09|10)-([LMJTSRZX])XN3/TR',lambda n,c:(LETTERS[c],ms(150,560),{'03':OPEN,'09':PUSH,'10':HIGH}[n])),
    (r'TPV8(03|09|11)([VWYZRSTML])-(?:3S|5)TR',lambda n,c:(LETTERS[c],ms(140,280),OPEN if n=='03' else PUSH)),
    (r'CAT811([LTS])TBI-GT3',lambda c:(LETTERS[c],ms(140,400),PUSH)),
    (r'NC[PV]30([01])LSN(\d\d)T1G',lambda n,c:(int(c)/10,ms(None,.3),PUSH if n=='0' else OPEN)),
    (r'NC[PV]30([23])LSN(\d\d)T1G',lambda n,c:(int(c)/10,None,PUSH if n=='2' else OPEN)),
    (r'TPS3809([JLKI]\d\d)DBVR',lambda c:(dict(J25=2.25,L30=2.64,K33=2.93,I50=4.55)[c],ms(120,280),PUSH)),
    (r'TPS383([678])([EJHLK]\d\d)DBVR',lambda n,c:(dict(E18=1.71,J25=2.25,H30=2.79,L30=2.64,K33=2.93)[c],ms(100,300),{'6':PUSH,'7':HIGH,'8':OPEN}[n])),
    (r'TL77(05|09|12)A[CI]DR',lambda c:({'05':4.55,'09':7.6,'12':10.8}[c],ms(.65,2.6),OPEN)),
    (r'CN8(03|09|10)([LMJTSR])',lambda n,c:(LETTERS[c],ms(140,400),{'03':OPEN,'09':PUSH,'10':HIGH}[n]))]


def typical(p):
    return p['threshold_V']['typ'] if 'typ' in p.get('threshold_V',{}) else p['threshold_25C_V']['typ']


class Records(unittest.TestCase):
    def test_every_order_code(self):
        for mpn,r in RECORDS.items():
            with self.subTest(mpn):
                hits = [(f,m.groups()) for e,f in CODES if (m := re.fullmatch(e,mpn))]
                self.assertEqual(len(hits),1)
                volts,time,out = hits[0][0](*hits[0][1])
                self.assertAlmostEqual(typical(r['params']),volts,places=4)
                self.assertEqual((t := r['params'].get('reset_timeout_ms')) and tuple(t.get(k) for k in ('min','max')),time)
                self.assertEqual((r['outputs'][0]['stage'],r['outputs'][0]['active']),out)

    def test_the_numbers_belong_together(self):
        for mpn,r in RECORDS.items():
            p = r['params']
            t,v = typical(p),p.get('threshold_V') or p['threshold_25C_V']
            with self.subTest(mpn):
                self.assertTrue(v['min']<t<v['max'])
                self.assertLess(v['max']-v['min'],.12*t)
                self.assertLess(supervisor._span(p['valid_output_V'])[1],1 if mpn.startswith('TPS3808') else t)
                self.assertLess(p['vin_V']['max'],p['vin_abs_max_V']['max'])
                self.assertTrue(1e-7<p['supply_A'].get('typ',p['supply_A'].get('max'))<=p['supply_max_A']['max']<=(3e-3 if mpn.startswith('TL77') else 1e-4))
                self.assertAlmostEqual(p['threshold_tolerance_pct']['max'],100*max(t-v['min'],v['max']-t)/t,delta=.2)
                h = p['hysteresis_mV'].get('typ',p['hysteresis_mV'].get('max'))/1e3/t if 'hysteresis_mV' in p else p.get('hysteresis_pct',{'typ':1})['typ']/100
                self.assertTrue(.001<h<.07,h)

    def test_pins(self):
        for mpn,r in RECORDS.items():
            names = list(r['package']['pins'].values())
            with self.subTest(mpn):
                self.assertEqual(len([n for n in names if n in ('VCC','VDD','VIN')]),1)
                self.assertTrue({'GND','VSS'} & set(names))
                self.assertTrue(set(n for n in names if n not in ('NC','thermal pad','GND'))<={'VCC','VDD','VSS','RESET','RESET_HIGH','RST','VOUT','MR','WDI','CT','SENSE','VIN','REF','RESIN'})

    def test_the_board_physics_reads_the_supply_current(self):
        for mpn,r in RECORDS.items():
            low,typ,high = board.facts(r)['I_supply_A']
            with self.subTest(mpn):
                self.assertTrue(0<low<=typ<=high<=(3e-3 if mpn.startswith('TL77') else 1e-4))
        self.assertEqual(board.full('MAX809STRG')[0][0].parent.name,'supervisor')
        self.assertEqual(board.lookup('MAX809STRG',None)['I_supply_A'][0],[.5e-6/3,.5e-6,2.5e-6])
        for name in 'MAX809','MAX803','MAX810':                                # sold by many makers under this name, and the library holds one of them
            self.assertEqual(board.lookup(name,None),{})
        self.assertIn('AMBIGUOUS',board.lookup('LM809',None)['I_supply_A'][1])

    def test_adjustable_parts(self):
        self.assertEqual([m for m,r in RECORDS.items() if 'threshold_setting' in r.get('equations',{})],['TPS3808G01DBVR'])


class Use(unittest.TestCase):
    def test_steady(self):
        r = RECORDS['MAX809STRG']                                              # 2.85 to 3.00 V up to 85 C, 2.78 to 3.08 V up to 105 C
        self.assertEqual(supervisor.threshold(r,25),(2.89,2.96))
        self.assertEqual(supervisor.threshold(r,60),(2.85,3.0))
        self.assertEqual(supervisor.threshold(r,100),(2.78,3.08))
        self.assertEqual(supervisor.threshold(r),(2.78,3.08))
        self.assertEqual([supervisor.trips(r,v,None,60)[0] for v in (3.0,2.99,2.86,2.84)],['stays','depends','depends','resets'])

    def test_a_dip_against_the_curve(self):
        r = RECORDS['MAX809STRG']
        short,long = supervisor.needed_us(r,(140,210))
        self.assertTrue(30<short<40<long<50)
        self.assertEqual([supervisor.trips(r,2.75,us,25)[0] for us in (short*.9,(short+long)/2,long*1.1)],['stays','depends','resets'])
        answer,why = supervisor.trips(r,2.0,50,25)
        self.assertEqual(answer,'undecided')
        self.assertIn('outside the printed curve',why)

    def test_curves_are_drawn_without_holes(self):
        """Values read off Figure 2-6 of MIC803 and Figure 12 of STM809 by eye."""
        for mpn,top,seen in (('MIC803-29D3VM3-TR',1000,((100,15.5),(150,10.5),(200,8.7),(300,8),(500,8.7))),('STM809LWX6F',1000,((10,58),(20,45),(50,32))),
                             ('STM809SWX6F',1000,((1,600),(10,113),(100,26)))):
            points = RECORDS[mpn]['curves']['glitch_vs_overdrive']['points']
            self.assertAlmostEqual(points[-1][0],top,delta=2)
            for x,y in seen:
                with self.subTest(mpn=mpn,x=x):
                    self.assertAlmostEqual(partlib.interpolate(RECORDS[mpn],'glitch_vs_overdrive',x),y,delta=.05*y+.5)

    def test_one_figure_is_one_piece_of_evidence(self):
        groups = {}
        for mpn,r in RECORDS.items():
            c = r.get('curves',{}).get('glitch_vs_overdrive')
            if c:
                groups.setdefault((r['sources'][0]['sha256'],str(c['points'])),{})[mpn] = c.get('same_as')
        for g in groups.values():
            self.assertEqual(g,{m:None if m==min(g) else min(g) for m in g})

    def test_a_dip_against_one_point(self):
        """A dip that gives no reset proves nothing about a longer or deeper one; a dip that resets nothing about a shorter or shallower one."""
        r = RECORDS['TPS3840PL30DBVR']                                         # 10 us at 5 % below the threshold give no reset
        self.assertEqual([supervisor.trips(r,v,us)[0] for v,us in ((2.93,5),(2.93,20),(2.8,12),(2.0,5),(2.0,1e6))],['stays']+['undecided']*4)
        self.assertEqual(supervisor.trips(RECORDS['CAT811TTBI-GT3'],2.85,4.1)[0],'undecided')
        r = RECORDS['TLV809K33DBZR']                                           # 10 us at 200 mV reset
        self.assertEqual([supervisor.trips(r,v,us)[0] for v,us in ((2.6,12),(2.6,9),(2.8,12))],['resets','undecided','undecided'])

    def test_no_record_calls_a_longer_dip_than_glitch_us_a_reset(self):
        for mpn,r in RECORDS.items():
            if 'glitch_us' in r['params'] and 'reset_pulse_us' not in r['params'] and not r.get('curves'):
                with self.subTest(mpn):
                    self.assertEqual(supervisor.trips(r,.5,1e6,25)[0],'undecided')

    def test_a_curve_that_rises_again(self):
        """TPS3839: 20 % below the threshold takes longer than 5 %, so the ends of a range of depths are not its extremes."""
        r = RECORDS['TPS3839K33DBZR']
        self.assertLess(supervisor.needed_us(r,(1,10))[0],min(supervisor.needed_us(r,(1,1))[0],supervisor.needed_us(r,(10,10))[0]))

    def test_release(self):
        self.assertEqual(supervisor.release(RECORDS['TLV803SDBZR'])[:2],(2.87+.04,2.99+.04))
        self.assertIn('typical',supervisor.release(RECORDS['TLV803SDBZR'])[2])
        self.assertIn('without the hysteresis',supervisor.release(RECORDS['MAX809STRG'])[2])

    def test_command(self):
        out = run(supervisor,'TPS3808G01DBVR','--rail',12,'--tol',5,'--r1',100000,'--r2',4120)[1]
        lo,hi = (.405*x*(1+100/4.12) for x in (.98,1.02))
        self.assertIn(f'threshold {lo-.0025:.4g} to {hi+.0025:.4g} V',out)
        out = run(supervisor,'TPS3839K50DBZR','--rail',4.5,'--tol',2)[1]
        self.assertIn('DEPENDS ON THE PART',out)
        self.assertIn('MAY NOT RELEASE IT',out)
        self.assertIn('RESETS',run(supervisor,'TLV803SDBZR','--rail',3.3,'--tol',2,'--dip',.8,'--us',12)[1])
        self.assertIn('100/840 ms (min/max; 85 to 105',run(supervisor,'LM809M3X-2.93/NOPB','--rail',3.3,'--tol',3)[1])
        self.assertIn('140/240/560 ms (min/typ/max; -40 to 85',run(supervisor,'LM809M3X-2.93/NOPB','--rail',3.3,'--tol',3,'--ta',85)[1])
        self.assertIn('CT open)',run(supervisor,'TPS3808G33DBVR','--rail',3.3,'--tol',3)[1])
        self.assertIn('typical value at the lower end',run(supervisor,'TPS3808G33DBVR','--rail',3.3,'--tol',3)[1])
        self.assertIn('at power-up after 100/220/350 us',run(supervisor,'TPS3840PL30DBVR','--rail',3.3,'--tol',3)[1])
        self.assertIn('NOT DECIDED',run(supervisor,'TPS3840PL30DBVR','--rail',3.3,'--tol',3,'--dip',.6,'--us',12)[1])
        for args in (('TPS3808G33DBVR','--rail',12),('TPS3808G01DBVR','--rail',48,'--r1',100,'--r2',100),('TL7705ACDR','--rail',12,'--ta',25)):
            refused(self,supervisor,'sense_V',*args,'--tol',3)
        refused(self,supervisor,'25 C only','APX803S-29SA-7','--rail',3.3,'--tol',3)
        refused(self,supervisor,'vin_V','MAX809STRG','--rail',6,'--tol',3)
        refused(self,supervisor,'adjustable','TPS3808G01DBVR','--rail',3.3,'--tol',3)
        refused(self,supervisor,'fixed threshold','TPS3808G33DBVR','--rail',12,'--tol',3,'--r1',1e5,'--r2',1e4)
        refused(self,supervisor,'105','MAX809STRG','--rail',3.3,'--tol',3,'--ta',120)
        refused(self,supervisor,'--dip with --us','MAX809STRG','--rail',3.3,'--tol',3,'--dip',.5)


if __name__=='__main__':
    unittest.main()
