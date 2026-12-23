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
