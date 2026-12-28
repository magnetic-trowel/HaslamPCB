# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The reader of KEMET plots on a picture drawn here and, with KEMET_CACHE set (the folder of partgen_kemet.py), on three sheets whose
parts have a record with the numbers of K-SIM."""
import os
import unittest
from pathlib import Path

import numpy as np

import _haslam  # noqa: F401
import ksimind
import ksimplot
from haslam.parts import library as partlib

CACHE = os.environ.get('KEMET_CACHE')


def stamp(im,text,x,y):
    """Write text into a picture with the patterns of the sheets, left edge x, top y."""
    for c in text:
        h,w,bits = next(k for k,v in ksimplot.GLYPHS.items() if v==c and k[:2]!=(1,1))
        g = np.array([int(b) for b in f'{bits:0{h*w}b}']).reshape(h,w)>0
        top = y+10-h
        im[top:top+h,x:x+w][g] = 0
        x += w+2


def picture():
    """y = -2 x: x axis 0 to 25 at columns 100 to 500, y axis 0 to -50 at rows 50 to 410."""
    im = np.full((480,640,3),255,np.uint8)
    for k in range(6):
        im[433:436,100+80*k] = 0
        stamp(im,str(5*k),96+80*k,440)
        im[50+72*k,75:79] = 0
        stamp(im,f'-{10*k}' if k else '0',30,45+72*k)
    for x in range(100,501):
        y = round(50+.9*(x-100))
        im[y-1:y+2,x] = ksimplot.DARK
    return im


def crossing(gap):
    """An impedance plot, 100 Hz to 100 MHz and 10 ohm to 1 mohm, 60 pixels to the decade across and 90 down: |Z| falls to a floor, the ESR
    lies `gap` pixels below it on the floor and comes out from under it to the left."""
    im = np.full((480,640,3),255,np.uint8)
    for k in range(7):
        im[433:436,100+60*k] = 0
        for i in range(2,10):
            im[433:436,round(100+60*(k+np.log10(i)))] = 0
        text = ('100','1k','10k','100k','1M','10M','100M')[k]
        width = sum(next(g[1] for g,c in ksimplot.GLYPHS.items() if c==t and g[:2]!=(1,1))+2 for t in text)-2
        stamp(im,text,round(100+60*k-width/2),440)
    for k in range(5):
        im[50+90*k,75:79] = im[50+90*k,562:566] = 0
        stamp(im,('10','1','100m','10m','1m')[k],30,45+90*k)
    z = lambda x:np.interp(x,[100,300,460],[80,250,250])
    for off,slope,color in ((gap,1,ksimplot.LIGHT),(0,0,ksimplot.DARK)):
        for x in range(100,461):
            y = round(z(x)+off+slope*max(0,(300-x))*.3)
            im[y-2:y+3,x] = color
    return im,lambda x:10**(1-(z(x)-50)/90)


class Plot(unittest.TestCase):
    def test_a_drawn_line_comes_back(self):
        got,err = ksimplot.read(picture(),'change')
        x,y = got['dark']
        self.assertLess(np.abs(y+2*x).max(),1.5*err)
        self.assertAlmostEqual(x[0],0,delta=.1)
        self.assertAlmostEqual(x[-1],25,delta=.1)

    def test_an_unknown_character_is_an_error(self):
        im = picture()
        im[445,98:101] = 0
        with self.assertRaisesRegex(ValueError,'unknown character'):
            ksimplot.read(im,'change')

    def test_minor_ticks_give_the_decade(self):
        d,label = 180.,300.                      # one label at row 300, ticks at 1 to 9 of each decade upwards, none below it
        ticks = np.array(sorted(y for n in range(3) for m in ksimind.STEPS if (y := label-d*(n+m))>ksimplot.TOP+2))
        self.assertAlmostEqual(ksimind.decade(ticks,label),d,delta=1)
        with self.assertRaisesRegex(ValueError,'too few'):
            ksimind.decade(ticks[-1:],label)

    def test_inductance_of_a_known_series_circuit(self):
        f = np.logspace(5.71,8.5,120)            # 1.5 nH and 68 uF: Im Z crosses zero at 0.498 MHz
        l = 1.5e-9-1/((2*np.pi*f)**2*68e-6)
        got,why = ksimind.inductance(f,l)
        self.assertIsNone(why)
        self.assertAlmostEqual(got,1.5,delta=.03)
        self.assertAlmostEqual(ksimind.at_100MHz(f,l,68e-6),1.5,delta=.01)
        got,why = ksimind.inductance(f,2e-9*(f/f[0])**-.15)
        self.assertIsNone(got)
        self.assertIn('falls',why)

    def test_labels_rounded_to_one_decimal_stand_for_finer_steps(self):
        at = [100+40*k for k in range(10)]
        a,b = ksimplot.fit(at,[(v,p) for v,p in zip((0,-.1,-.1,-.2,-.2,-.2,-.3,-.3,-.4,-.5),at)],False,'y axis')
        self.assertAlmostEqual(a+b*at[-1],-.45)
        with self.assertRaisesRegex(ValueError,'not on a linear axis'):
            ksimplot.fit(at,[(v,p) for v,p in zip((0,-.1,-.1,-.2,-.2,-.2,-.3,-.3,-.4,-.9),at)],False,'y axis')

    def test_one_power_of_ten_is_scaled_by_the_marks_around_it(self):
        at = [300+100*np.log10(k) for k in (2,3,4,5)]
        a,b = ksimplot.fit([300,*at],[(1e6,300)],True,'x axis')
        self.assertAlmostEqual(a+b*400,7)
        with self.assertRaisesRegex(ValueError,'one label and 1 marks'):
            ksimplot.fit([300,*at[:1]],[(1e6,300)],True,'x axis')

    def test_the_esr_line_under_the_impedance_line_has_no_points(self):
        for gap,seen in ((0,0),(2,0),(4,1),(9,1)):
            with self.subTest(gap):
                im,z = crossing(gap)
                got,err = ksimplot.read(im,'impedance')
                (fz,mag),(f,esr) = got['dark'],got['light']
                over = np.interp(np.log(f),np.log(fz),np.log(mag))
                self.assertLess((np.log(esr)-over).max(),np.log1p(err)/2)                    # never above |Z|, also where it comes out
                floor = f>1.1*10**(2+200/60)
                self.assertEqual(floor.any(),bool(seen))
                if seen:
                    self.assertEqual(got['hidden'],[])
                    self.assertLess(np.abs(np.log(esr[floor])-np.log(z(400))+gap*np.log(10)/90).max(),np.log1p(err)/2)
                else:
                    a,b,factor = got['hidden'][-1]
                    self.assertLess(a,1.3*10**(2+200/60))
                    self.assertAlmostEqual(b/1e8,1,delta=.05)
                    self.assertGreater(factor,10**(gap/90))                                    # the true ESR lies within the limits stated

    @unittest.skipUnless(CACHE,'KEMET_CACHE not set')
    def test_sheets_against_the_numbers_of_k_sim(self):
        import partgen_kemet
        for part in ('T491X476K035AT','C1206C106K3RACAUTO','T520B107M010ATE070'):
            got,err = ksimplot.read(partgen_kemet.plots(Path(CACHE)/f'{part}.pdf')['impedance'],'impedance')
            curves = partlib.load(partlib.ROOT/'capacitor'/f'{part}.json')['curves']
            for key,line in (('impedance_vs_frequency','dark'),('esr_vs_frequency','light')):
                with self.subTest(part,curve=key):
                    f,v = np.array(curves[key]['points']).T
                    x,y = got[line]
                    use = (f>x[0])&(f<x[-1])
                    for a,b,_ in got['hidden'] if line=='light' else ():
                        use &= (f<a)|(f>b)
                    self.assertGreater(use.sum(),20)
                    off = np.interp(np.log(f[use]),np.log(x),np.log(1e3*y))-np.log(v[use])
                    self.assertLess(np.abs(off).max(),.06)
                    self.assertLess(np.sqrt(np.mean(off**2)),.025)
            (fz,z),(f,esr) = got['dark'],got['light']
            with self.subTest(part,curve='ESR against |Z|'):
                self.assertLess((np.log(esr)-np.interp(np.log(f),np.log(fz),np.log(z))).max(),np.log1p(err))
                v = np.array(curves['impedance_vs_frequency']['points']).T,np.array(curves['esr_vs_frequency']['points']).T
                for a,b,factor in got['hidden']:
                    for x in np.geomspace(a,b,9)[1:-1]:
                        true = [float(np.exp(np.interp(np.log(x),np.log(q[0]),np.log(q[1])))) for q in v]
                        self.assertLess(true[1],true[0]*(1+err))
                        self.assertGreater(true[1],true[0]/factor/(1+err))


if __name__=='__main__':
    unittest.main()
