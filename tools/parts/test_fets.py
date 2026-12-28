# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Digitized curves of the transistor records: the points kept (figread.fewer) and the temperature order of body-diode curves."""
import math
import re
from unittest import TestCase,main

import figcurves
import figread
import figvec
import _haslam  # noqa: F401
import numpy as np
import spicefet
from haslam.parts import library as partlib

FIG = dict(x='linear',y='log',limits=(0.,400.,1.,1e5),frame=(0.,0.,200.,200.),residual=.001,traces=[dict(width=1.)])
DIODE = dict(x='linear',y='log',limits=(0.,1.2,1e-3,100.),frame=(0.,0.,200.,200.),residual=.001,traces=[dict(width=1.)])


class Points(TestCase):
    def test_both_readers_stay_on_a_steep_curve(self):
        coss = lambda v:60+5e4/(1+math.exp((v-22)/1.2))
        line = [(v/4,coss(v/4)) for v in range(0,1601)]
        kept,e = figread.fewer(line,FIG)
        self.assertLess(len(kept),len(line)/10)
        fy = figcurves.unit(FIG)[1]
        for v,c in line:
            linear = figcurves.value(kept,v)
            drawn = 10**figcurves.value([(x,math.log10(y)) for x,y in kept],v)
            for got in (linear,drawn):
                self.assertLess(abs(fy(got)-fy(c)),1.1*e,(v,got,c))

    def test_a_straight_line_of_a_log_axis_keeps_points_between_its_ends(self):
        kept,_ = figread.fewer([(0.,1e4),(400.,10.)],FIG)
        self.assertAlmostEqual(figcurves.value(kept,200)/math.sqrt(1e5),1,delta=.05)

    def test_every_vertex_is_on_the_line(self):
        line = [(x/10,1e-3*math.exp(x)) for x in range(12)]
        kept,_ = figread.fewer(line,DIODE)
        for v,i in kept:
            self.assertAlmostEqual(math.log(i/1e-3)/(10*v or 1),1 if v else 0,places=6)


class Heat(TestCase):
    hot,mild,cold = ([(v0+n*s,1e-3*10**(n/4)) for n in range(17)] for v0,s in ((.3,.05),(.5,.035),(.65,.026)))

    def test_order_is_read_at_the_foot(self):
        """The hot curve crosses the others at high current."""
        self.assertGreater(self.hot[-1][0],self.cold[-1][0])
        self.assertEqual(figread.by_heat([self.cold,self.hot,self.mild],DIODE),[self.hot,self.mild,self.cold])

    def test_a_swap_is_found(self):
        c = lambda p:dict(points=p)
        self.assertEqual(figread.misplaced(dict(body_diode_125C=c(self.hot),body_diode_25C=c(self.mild),body_diode_m55C=c(self.cold))),[])
        self.assertEqual(len(figread.misplaced(dict(body_diode_25C=c(self.cold),body_diode_m55C=c(self.mild)))),1)

    def test_records(self):
        bad = {r['mpn']:figread.misplaced(r['curves']) for r in partlib.records().values() if r['class']=='mosfet'}
        self.assertEqual({k:v for k,v in bad.items() if v},{})


class Outline(TestCase):
    def test_a_line_that_turns_back_at_its_end(self):
        """A diode curve drawn as a filled outline, 1 wide, that runs down and turns right below the axis: the centre line follows it to its end."""
        line = [(100-k,2.*k) for k in range(61)]+[(40+k,120+k/6) for k in range(1,61)]
        ring = [(x-.45,y-.45) for x,y in line]+[(x+.45,y+.45) for x,y in line[::-1]]
        got = figvec._ribbon([*ring,ring[0]])
        self.assertLess(max(min(math.dist(p,q) for q in line) for p in got),1.2)
        self.assertLess(min(math.dist(line[-1],got[0]),math.dist(line[-1],got[-1])),2)


class GateVoltage(TestCase):
    def test_axis_titles(self):
        for title,said in [('VGS, Gate-to-Source Voltage (V)','gate voltage'),('GATE TO SOURCE VOLTAGE V GS (V)','gate voltage'),('ID, Drain Current (A)','drain current'),
                           ('DRAIN CURRENT I D (A)','drain current'),('ID - Drain-to-Source Current (A)','drain current'),('V GS (Volts)','gate voltage'),('I D (A)','drain current'),
                           ('-VGS, GATE-SOURCE VOLTAGE (V)','gate voltage'),('DRAIN TO SOURCE VOLTAGE V DS (V)',None),('Figure 3',None),('',None),('TJ, Junction Temperature (C)',None)]:
            self.assertEqual(figvec.quantity(title),said,title)

    def test_on_resistance_falls_with_the_gate_voltage(self):
        """A figure against drain current read for it rises."""
        bad = [(r['mpn'],k) for r in partlib.records().values() for k,c in (r['curves'].items() if r['class']=='mosfet' else ())
               if k.startswith('rds_on_vs_vgs') and c['method']=='digitized' and c['points'][-1][1]>=c['points'][0][1]]
        self.assertEqual(bad,[])


class ModelCapacitance(TestCase):
    def test_failed_points_do_not_count(self):
        """Two states of a floating node, 10 of 25 points at the false one, and one point far off; then neither has the majority."""
        x = 3*np.linspace(.985,1.015,25)
        y = 73e-12*(x/3)**-.4
        for false in (1.14,.4):                        # a false state can be the higher or the lower one
            z = y.copy()
            z[1:21:2] *= false
            z[4] = 1e-15
            self.assertAlmostEqual(spicefet.shared(x,z,3.)/73e-12,1,3)
            z[2:12:2] *= false
            self.assertTrue(np.isnan(spicefet.shared(x,z,3.)) or abs(spicefet.shared(x,z,3.)/73e-12/false-1)<.001)
        z = y.copy()
        z[::2] *= 1.14
        z[1] = 1e-15
        z[0] = 1e-15
        self.assertTrue(np.isnan(spicefet.shared(x,z,3.)))

    def test_a_steep_smooth_curve_stays(self):
        x = 8*np.linspace(.985,1.015,25)
        y = 22e-12+20e-12/(1+np.exp((x-7.95)/.03))
        self.assertAlmostEqual(spicefet.shared(x,y,x[12])/y[12],1,6)

    def capacitances(self,vds,main,other=None,current=lambda v:1e-9):
        """The rules with a transistor of these (Ciss, Coss, Crss) instead of ngspice; `other` is what other options give."""
        fet = object.__new__(spicefet.Fet)
        fet._admittances = lambda v,options=None: (np.array((main if options is None or other is None else other)(v),float),current(v))
        return fet,fet.capacitances(np.array(vds,float))

    def test_what_is_refused(self):
        def true(v):
            return 1e-9,5e-10*(1+v)**-.5,1e-10*(1+v)**-.5
        x = [0.,1.,2.,5.,10.,20.]
        fet,c = self.capacitances(x,true)
        np.testing.assert_allclose(c,np.array([true(v) for v in x]).T)
        self.assertFalse(fet.above_zero or fet.conducting)
        c = self.capacitances(x,true,lambda v: (1e-9,5e-10*(1+v)**-.5,2e-10*(1+v)**-.5))[1]
        self.assertTrue(np.isnan(c).all())                                  # the value depends on gmin
        c = self.capacitances(x,lambda v: (1e-9,5e-10*(1+v)**-.5,-1e-10))[1]
        self.assertTrue(np.isnan(c).all())                                  # the wrong sign
        fet,c = self.capacitances(x,true,current=lambda v: 1. if v>9 else 1e-9)
        self.assertEqual((np.isnan(c[1]).tolist(),fet.conducting),([False]*4+[True]*2,[10.,20.]))
        self.assertIn('from 10 V on',spicefet.capacitance_notes(fet,x,c[2],'m.lib')[0])
        fet,c = self.capacitances(x,lambda v: (1e-9,5e-10*(1+v)**-.5,1e-10*(1+v)**-.5 if v else 1e-15))
        self.assertTrue(fet.above_zero and abs(c[2][0]/1e-10-1)<.01)
        self.assertIn('taken at 1 mV',spicefet.capacitance_notes(fet,x,c[2],'m.lib')[0])

    def test_the_dependence_on_gmin_is_said(self):
        def true(v):
            return 1e-9,5e-10*(1+v)**-.5,1e-10*(1+v)**-.5
        fet = object.__new__(spicefet.Fet)
        by = {None:1.,spicefet.OTHERS[0]:1.01,spicefet.OTHERS[1]:1.2}
        fet._admittances = lambda v,options=None: (np.array(true(v))*(1,1,by[options] if 1.5<v<6 else 1),1e-9)
        x = [0.,1.,2.,5.,10.,20.]
        c = fet.capacitances(np.array(x))
        np.testing.assert_allclose(c,np.array([true(v) for v in x]).T)      # one neighbour agrees: the value stays
        said = [spicefet.gmin_said(x,[fet.spread[v][:,n] for v in x]) for n in range(3)]
        self.assertEqual(said[:2],['',''])
        self.assertIn('by up to +1.0% with 1e-11 and +20.0% with 1e-13; more than 2 % between 2 and 5 V',said[2])

    def test_a_charge_needs_its_points(self):
        x,c = np.linspace(0,10,21),np.full(21,1e-9)
        self.assertAlmostEqual(spicefet.charge_of(x,c),1e-8,15)
        c[4] = np.nan
        self.assertAlmostEqual(spicefet.charge_of(x,c),1e-8,15)
        for k in 0,5,20:
            d = c.copy()
            d[k] = np.nan
            self.assertTrue(np.isnan(spicefet.charge_of(x,d)))


class ModelGateCharge(TestCase):
    def charge(self,**run):
        """The run chosen, with the charge at 10 V that each gmin gives (None: it ends early, negative: it jumps)."""
        fet,v = object.__new__(spicefet.Fet),np.linspace(0,10,101)
        fet.name = 'm'
        def one(vds,current,vmax,ig,charge,options):
            full = run[re.search(r'gmin=1e-(\d+)',options)[1].join(['g',''])]
            if full is None:
                raise RuntimeError('ended')
            return v*abs(full)/10,np.where(v>5,10.,v) if full<0 else v
        fet._gate_charge = one
        q = fet.gate_charge(15.,10.,10.)[0][-1]
        self.said = fet.charge_gmin
        return q

    def test_two_runs_have_to_agree(self):
        self.assertEqual(self.charge(g12=20.,g11=20.1,g13=25.,g10=20.),20.)
        self.assertEqual(self.charge(g12=-20.,g11=20.1,g13=None,g10=20.),20.1)
        with self.assertRaisesRegex(RuntimeError,'depends on'):
            self.charge(g12=20.,g11=21.,g13=25.,g10=30.)
        with self.assertRaisesRegex(RuntimeError,'jumps'):
            self.charge(g12=-20.,g11=None,g13=None,g10=20.)

    def test_a_run_with_another_gmin_says_so(self):
        """All model curves are run with one gmin; a curve that is not names its own, and what the others gave."""
        self.charge(g12=20.,g11=20.1,g13=25.,g10=20.)
        self.assertEqual(self.said,'')
        self.charge(g12=-20.,g11=20.,g13=None,g10=20.1)
        self.assertEqual(self.said,'run with a gmin of 1e-11: ngspice does not finish this run with 1e-12, which the other model curves use, or with 1e-13; '
                         'with 1e-10 the charge agrees within 2 %')
        self.charge(g12=None,g11=20.,g13=20.1,g10=20.)
        self.assertEqual(self.said,'run with a gmin of 1e-11: ngspice does not finish this run with 1e-12, which the other model curves use; with 1e-13 and 1e-10 the charge agrees within 2 %')
        self.charge(g12=25.,g11=20.,g13=20.1,g10=20.)
        self.assertEqual(self.said,'run with a gmin of 1e-11: with 1e-12, which the other model curves use, the charge differs by up to +25.0%; with 1e-13 the charge agrees within 2 %')


class ModelDrop(TestCase):
    def drop(self,ramp,swept,op,again=None):
        """`again` is what the current sweep gives with the other options."""
        fet = object.__new__(spicefet.Fet)
        fet.sign,fet.instance = 1,lambda **k: ''
        fet.run = lambda cards,control,*a,options=None,**k: np.array([[0.],[-10.*float(cards[-1].split()[-1])/.03 if cards[-1].startswith('Vd ') else op if control[0]=='op' else ramp if options==spicefet.OPTIONS or again is None else again]])
        fet._swept = lambda *a: swept
        return fet._drop(1,10.,10.,25.)

    def test_a_drop_counts_when_two_ways_agree(self):
        self.assertEqual(self.drop(.002,.03,.03),.03)      # the current sweep fails
        self.assertEqual(self.drop(.03,.03002,.5),.03)
        self.assertEqual(self.drop(.0298,.03,.03),.03)     # the first is 0.7 % off and does not count
        self.assertTrue(np.isnan(self.drop(.05,float('nan'),float('nan'),.05)))      # one way alone, with whatever options
        self.assertEqual(self.drop(float('nan'),float('nan'),.03),.03)               # unless that voltage carries the current (3 mohm here)
        self.assertTrue(np.isnan(self.drop(-300.,float('nan'),.002)))


class ModelResistance(TestCase):
    def test_simulated_on_resistance_has_no_false_points(self):
        """A simulation that settles at a false operating point leaves one value off its neighbours (spicefet.on_resistance)."""
        bad = []
        for r in partlib.records().values():
            for k,c in r['curves'].items() if r['class']=='mosfet' else ():
                if k.startswith('rds_on_vs_vgs') and c['method']=='model':
                    p = c['points']
                    for a,b,d in zip(p,p[1:],p[2:]):
                        line = a[1]+(d[1]-a[1])*(b[0]-a[0])/(d[0]-a[0])
                        if (b[1]-a[1])*(d[1]-b[1])<0 and abs(b[1]/line-1)>.03:
                            bad.append((r['mpn'],k,b))
        self.assertEqual(bad,[])


if __name__=='__main__':
    main()
