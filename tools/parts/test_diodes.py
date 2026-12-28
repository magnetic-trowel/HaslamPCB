# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The evaluators behind the diode and IHLP inductor records, and the page reading they rely on."""
from math import log
from pathlib import Path
from shutil import which
from subprocess import run
from tempfile import TemporaryDirectory
import math
from unittest import TestCase,skipUnless
import os
import figcurves
import figvec
import _haslam  # noqa: F401
from haslam.parts import spicediode

NGSPICE = which(os.environ.get('NGSPICE','ngspice'))
PLAIN = '''* a comment
.MODEL plain D IS=1.96E-08 RS=0.03 N=1.17
+ CJO=367.3p M=0.41 vj=0.335 eg=0.79 xti=4.668 t_measured=27'''


class Diode(TestCase):
    def test_card(self):
        c = spicediode.read(PLAIN)['plain']
        self.assertAlmostEqual(c['cjo'],367.3e-12)
        self.assertEqual(c['tnom'],27)
        self.assertEqual(spicediode.read('.model x d(is=1n cj0=2p t_abs={t})')['x'],dict([('is',1e-9),('cjo',2e-12)]))

    def test_closed_form(self):
        """Without high injection the voltage is N*Vt*ln(I/IS+1) + I*RS."""
        cards = {'a':{'is':1e-8,'n':1.2,'rs':.05}}
        want = 1.2*300.15/spicediode.Q_K*log(2/1e-8+1)+.1
        self.assertAlmostEqual(spicediode.forward(cards,2,27),want,6)
        both = {**cards,'b':dict(cards['a'])}
        self.assertAlmostEqual(spicediode.forward(both,4,27),want,6)

    def test_high_injection(self):
        """Far above IKF the current grows as the square root: twice the slope per decade."""
        c = {'a':{'is':1e-8,'n':1,'ikf':1e-3}}
        step = spicediode.forward(c,10,27)-spicediode.forward(c,1,27)
        self.assertAlmostEqual(step,2*300.15/spicediode.Q_K*log(10),3)

    @skipUnless(NGSPICE,'needs ngspice')
    def test_against_ngspice(self):
        cards = spicediode.read(PLAIN)
        body = PLAIN.replace('t_measured','tnom')
        with TemporaryDirectory() as d:
            for t in (-40,25,125):
                deck = Path(d)/'d.cir'
                deck.write_text(f'* t\n{body}\nI1 0 1 3\nD1 1 0 plain\n.temp {t}\n.control\nop\nprint v(1)\n.endc\n.end\n')
                out = run([NGSPICE,'-b',str(deck)],capture_output=True,text=True).stdout
                got = float(next(l for l in out.splitlines() if l.startswith('v(1)')).split('=')[1])
                self.assertAlmostEqual(spicediode.forward(cards,3,t),got,3)


class Figures(TestCase):
    def test_clip(self):
        self.assertEqual(figvec._clip([(0,0),(5,5),(15,5)],0,0,10,10),[(0,0),(5,5),(10,5)])
        self.assertEqual(figvec._clip([(-5,5),(5,5)],0,0,10,10),[(0,5),(5,5)])

    def test_grid_without_shared_transform(self):
        """Two grids drawn line by line stay two figures; a curve goes to the one it lies in."""
        grid = lambda x0:[('k',1,[(x0,y),(x0+100,y)]) for y in (0,50,100)]+[('k',1,[(x,0),(x,100)]) for x in (x0,x0+50,x0+100)]
        curve = ('r',1,[(210,20),(250,60),(305,90)])
        a,b = figvec._by_crossing(grid(0)+[curve]+grid(200)).values()
        self.assertEqual(sorted((len(a),len(b))),[6,7])
        self.assertIn(curve,b if len(b)==7 else a)
        self.assertEqual(min(p[0] for _,_,l in (b if len(b)==7 else a) for p in l),200)


    def test_declared_axis(self):
        """Ends read off the figure pass only when the grid and the printed labels agree with them."""
        grid = [100*math.log10(m*10**e)/2 for e in (0,1) for m in range(1,10)]+[100]
        labels = [(0,1.),(51,10.),(99,100.)]
        to,kind,off = figvec._declared(('log',1,100),labels,grid,0,100)
        self.assertEqual(kind,'log')
        self.assertAlmostEqual(to(50),10)
        self.assertLess(off,1e-6)
        self.assertIsNone(figvec._declared(('log',1,1000),labels,grid,0,100))       # wrong end
        self.assertIsNone(figvec._declared(('log',10,1000),labels,grid,0,100))      # right grid, wrong decade
        self.assertIsNotNone(figvec._declared(('log!',10,1000),[],grid,0,100))      # labels waived

    def test_dashes_follow_their_direction(self):
        """Two crossing dashed lines come back as two lines, not as a V and its mirror."""
        dash = lambda f:[dict(points=[(x/20,f(x/20)),((x+.7)/20,f((x+.7)/20))]) for x in range(20)]
        fig = dict(title='',x='linear',y='linear',limits=(0,1,0,1),traces=dash(lambda x:x)+dash(lambda x:.93-x*.9))
        got = sorted(figcurves.chains(fig),key=lambda c:c[0][1])
        self.assertEqual(len(got),2)
        self.assertAlmostEqual(got[0][-1][1],got[0][-1][0])
        self.assertAlmostEqual(got[1][-1][1],.93-.9*got[1][-1][0])

    def test_straight_lines_follow_the_drawn_curve(self):
        """A straight line on a logarithmic axis bends in the values: `chords` keeps the points the drawing left out, `thin` did not."""
        fig = dict(x='linear',y='log',limits=(0,100,1,1e4),frame=(0,0,200,200),traces=[dict(width=1.2,points=[])])
        drawn = [(0,1.),(100,1e4)]
        line,tol = figcurves.dense(drawn,fig),figcurves.slack(fig,1,lambda y:.05*y)
        kept = figcurves.chords(line,tol)
        for x in range(101):
            self.assertLess(abs(figcurves.value(kept,x)/10**(x/25)-1),.051)
        self.assertLess(len(kept),40)
        self.assertGreater(figcurves.value(figcurves.thin(drawn,fig)[0],50)/100,10)
        self.assertAlmostEqual(tol(1e4),1e4*(1e4**.003-1))         # half of 1.2 points on 200, over four decades
        self.assertAlmostEqual(tol(1.),1e4**.003-1)

    def test_accuracy_without_a_line_width(self):
        self.assertEqual(figcurves.accuracy(dict(limits=(0,1,0,1))),(figvec.FIT_TOL,)*2)


class Either(TestCase):
    def test_both_readings_of_a_resonance(self):
        line = [(1.1**k,1/(abs(1-(1.1**k/20)**2)+.02)) for k in range(60)]
        out = figcurves.either(line,lambda y:.004*y)
        self.assertIn(max(line,key=lambda q:q[1]),out)
        self.assertLess(len(out),len(line))
        for u in (float,log):
            for x,y in line:
                self.assertLessEqual(abs(figcurves.value([(u(a),b) for a,b in out],u(x))/y-1),.004+1e-9)


class Steps(TestCase):
    def test_both_ends_of_a_step_stay(self):
        from partgen_onsemi_diode import steps
        self.assertEqual(steps([[.1802,.6302],[.1996,.6403],[.1996,.6627],[.2086,.6755]]),[[.1802,.6302],[.1996,.6403],[.1997,.6627],[.2086,.6755]])
        self.assertEqual(steps([[0.,1.],[0.,2.],[9.999,3.],[9.999,4.],[9.998,5.]]),[[0.,1.],[9.999,3.],[10.,4.]])


class Order(TestCase):
    def test_crossing_curves(self):
        """Told apart where they first part at low current, whatever they do at the top."""
        import partgen_onsemi_diode as g
        from diode_order import misplaced,parted
        cold,hot = [(0.,0.),(.1,1.),(8,1.3)],[(0.,0.),(.1,.7),(8,1.5)]
        self.assertEqual([parted(cold,hot,.01),parted(hot,cold,.01),parted(hot,hot,.01)],[1,-1,0])
        self.assertEqual(g.ordered([cold,hot],[175,-55],'',.01),{175:hot,-55:cold})
        c = lambda a,b:{'vf_vs_if_125C':dict(points=a),'vf_vs_if_m55C':dict(points=b)}
        self.assertEqual(misplaced(c(hot,cold)),[])
        self.assertEqual(len(misplaced(c(cold,hot))),1)

    def test_capacitance_curves_that_start_at_different_voltages(self):
        """The upper of two parallel lines is the upper one, though it starts further right and so with a smaller value."""
        import partgen_onsemi_diode as g
        line = lambda c,start:[(v,c/(1+v)**.5) for v in (.1,.3,1,3,10,30,100) if v>=start]
        low,high = line(20,.1),line(25,1)
        self.assertLess(high[0][1],low[0][1])
        self.assertEqual(g.stacked([high,low],''),[low,high])
        self.assertEqual(g.stacked([low,high],''),[low,high])
        with self.assertRaisesRegex(ValueError,'cross'):
            g.stacked([line(20,.1),[(.1,10),(100,10)]],'')
        with self.assertRaisesRegex(ValueError,'share no range'):
            g.stacked([line(20,30),[(.1,10),(1,5)]],'')

    def test_every_record(self):
        """At low current the forward voltage falls as the temperature rises, in every diode record."""
        from diode_order import misplaced
        from haslam.parts import library
        for path in sorted((library.ROOT/'diode').glob('*.json')):
            with self.subTest(path.stem):
                self.assertEqual(misplaced(library.load(path).get('curves',{})),[])


class Curves(TestCase):
    def record(self,**curves):
        return dict(curves={k:dict(points=p,method='digitized') for k,p in curves.items()})

    def test_a_step_onto_the_neighbour(self):
        from curvecheck import faults
        i = [.001,.003,.01,.03,.1,.2,.22,.3,.5]
        v = [.5+.05*math.log(a/.001)+.4*a for a in i]
        self.assertEqual(faults(self.record(vf_vs_if=[*zip(i,v)])),[])
        (name,kind,where,size), = faults(self.record(vf_vs_if=[(a,b+.04*(a>.21)) for a,b in zip(i,v)]))
        self.assertEqual((name,kind,where),('vf_vs_if','jump','0.2 to 0.22'))
        self.assertAlmostEqual(size,.04,delta=.01)

    def test_exchanged_ends(self):
        from curvecheck import faults
        i = [.001*10**(k/8) for k in range(25)]
        hot,cold = [.3+.2*math.log10(a/.001) for a in i],[.6+.05*math.log10(a/.001) for a in i]
        self.assertEqual(faults(self.record(vf_vs_if_125C=[*zip(i,hot)],vf_vs_if=[*zip(i,cold)])),[])
        low,high = [min(q) for q in zip(hot,cold)],[max(q) for q in zip(hot,cold)]
        self.assertEqual([f[1] for f in faults(self.record(vf_vs_if_125C=[*zip(i,low)],vf_vs_if=[*zip(i,high)]))],['exchanged'])


    def test_a_find_that_the_record_explains(self):
        from curvecheck import DRAWN,explained
        r = self.record(vf_vs_if=[],vf_vs_if_125C=[])
        r['curves']['vf_vs_if']['note'] = 'Ends at 2 A. '+DRAWN+'the line has a corner.'
        self.assertTrue(explained(r,'vf_vs_if'))
        self.assertFalse(explained(r,'vf_vs_if_125C / vf_vs_if'))

    def test_every_find_in_the_library_is_explained(self):
        from curvecheck import explained,faults
        from haslam.parts import library
        for r in library.records().values():
            if r['class'] in ('diode','zener','protection'):
                self.assertEqual([q for q in faults(r) if not explained(r,q[0])],[],r['mpn'])


class EqualCurves(TestCase):
    def part(self,mpn,maker,sheet,volts,scale=1.,ir=1.):
        v = [1,2,4,8,16,30,60]
        c = lambda y,q:dict(x='vr_V',y=y,points=[[a,b] for a,b in zip(v,q)],method='digitized')
        return dict(mpn=mpn,manufacturer=maker,sources=[dict(id='ds',url=sheet)],**{'class':'diode'},
            params=dict(vrrm_V=dict(max=volts),vf_V=dict(max=1.),ir_uA=dict(max=ir)),
            curves=dict(cj_vs_vr=c('cj_pF',[scale*20/(1+a)**.5 for a in v]),ir_vs_vr=c('ir_uA',[.01*a**.5 for a in v])))

    def test_one_curve_is_enough_only_for_one_maker(self):
        import equaldiodes
        r = {p['mpn']:p for p in (self.part('A','M','1',50.),self.part('B','M','1',100.),self.part('C','M','2',60.,2.),self.part('D','N','3',40.,2.5),self.part('E','N','4',30.))}
        for _ in range(2):                                  # a second run changes nothing
            equaldiodes.mark(r)
            self.assertEqual({m:(p['curves']['cj_vs_vr'].get('same_as'),p['curves']['ir_vs_vr'].get('same_as')) for m,p in r.items()},
                             dict(A=('B','B'),B=(None,None),C=(None,'B'),D=(None,'B'),E=('B','B')))

    def test_an_equal_table_is_one_table(self):
        import equaldiodes
        def part(mpn,maker,zz=20.):
            p = dict(vz_V=11.4,vz_at_mA=5.,zz_ohm=zz,zzk_ohm=150.,zzk_at_mA=1.,ir_uA=.1,ir_at_V=9.)
            return dict(mpn=mpn,manufacturer=maker,sources=[dict(id='ds',url=maker)],params={k:dict(max=v) for k,v in p.items()},**{'class':'zener'})
        r = {p['mpn']:p for p in (part('A','M'),part('B','N'),part('C','O',25.))}
        equaldiodes.mark(r)
        self.assertEqual({m:{x.get('same_as') for x in p['params'].values()} for m,p in r.items()},dict(A={None},B={'A'},C={None}))

    def test_names_of_the_library_are_records(self):
        from haslam.parts import library
        recs = {r['mpn']:r for r in library.records().values() if r['class'] in ('diode','zener')}
        for m,r in recs.items():
            for part in ('params','curves'):
                for k,x in r.get(part,{}).items():
                    if 'same_as' in x:
                        with self.subTest(m,key=k):
                            self.assertNotIn('same_as',recs[x['same_as']][part][k])       # the name stands for itself


class Inductors(TestCase):
    def test_ihlp_losses(self):
        """The generator's loss formula gives the values worked out by hand in the 2.2 uH record's note."""
        import partgen_ihlp as g
        c = dict(k0=5.62,k1=.0012,et100=1.)
        core,ac = g.losses(c,2.2,.018,5e5,.5,1)
        self.assertAlmostEqual(core*1e3,27.8,1)
        self.assertAlmostEqual(ac*1e3,17.6,1)
        e = dict(l=2.2e-6,Rser=.018,Rpar=4530,Cpar=7.9e-12)
        self.assertAlmostEqual(g.model_loss(e,5e5,.5,1)*1e3,1.14,2)

    def test_part_numbers(self):
        import partgen_ihlp as g
        self.assertEqual([g.mpn('2525CZ',l) for l in (.22,1.,6.8)],['IHLP2525CZERR22M01','IHLP2525CZER1R0M01','IHLP2525CZER6R8M01'])
