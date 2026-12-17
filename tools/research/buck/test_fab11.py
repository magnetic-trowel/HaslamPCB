# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from dataclasses import replace
import numpy as np
from catalog9b import Choice
from coupled11 import CARDS,Hot
from diffusion import Spectrum
from fab11 import Process
from optimize11 import points,envelope,rank,POWER,THERMAL
from searchfab11 import search,digest
from real8c import terminal,Corner,REFS


D = Choice('integrated',500,'562',4,2,1,0,0,'internal')


def point(loss,ripple,temp,vin,card='nominal'):
    return dict(loss_W=loss,ripple_V=ripple,max_C=temp,cu_C=temp-1,copper_W=.01,
                headroom_A=.1,peak_A=2.,vin=vin,hotspot='L1',card=card,loops={},
                residual_K=0.,balance_W=0.,reasons=[])


class Manufacturing(unittest.TestCase):
    def test_invalid_cards(self):
        for field in ('core','foil','conductivity','plating','er'):
            with self.assertRaises(ValueError):
                Process(**{field:0})
        with self.assertRaises(ValueError):
            Process(dx=np.nan)
        with self.assertRaises(ValueError):
            replace(CARDS[0],esr=0)
        with self.assertRaises(ValueError):
            replace(CARDS[1],mismatch=1).parts(D)

    def test_component_cards(self):
        c,s,fs = CARDS[4].parts(D)
        self.assertEqual(fs,525000)
        self.assertEqual(s,dict(C1=1.1,C2=.9,C3=1.1,C4=.9,C6=1.2,C7=.8))
        self.assertEqual(c.nominal_uH,5.6)
        self.assertAlmostEqual(c.dcr,.0347)
        r = dict(vin=15,temperature_C=dict.fromkeys(REFS,25))
        np.testing.assert_allclose(terminal(r,CARDS[1].corner)/terminal(r,Corner()),[.9]*4+[.8]*2)
        d = Choice('discrete',500,'562',2,2,1,1000,68,'hot')
        self.assertEqual(CARDS[1].network(d).series_R,1010)
        self.assertAlmostEqual(CARDS[1].network(d).shunt_C*1e12,64.6)

    def test_copper_scaling(self):
        model = Spectrum(np.array([[.1]]),np.array([[1e-8]]),np.array([2e-7]),np.array([[.3]]),1e8)
        f = np.array([0.,1e6,40e6])
        a = 1.21
        z = Hot(type('Source',(),dict(model=model)),a).impedance(f)
        # Series R and L with one parallel RL relaxation branch.
        s = 2j*np.pi*f
        expected = .1*a+s*1e-8+(.09*a*s*.09*2e-7)/(.09*a+s*.09*2e-7)
        np.testing.assert_allclose(z[:,0,0],expected)

    def test_witnesses(self):
        a = point(.4,.015,65,11)
        b = point(.5,.012,60,13,'fast')
        c = point(.3,.011,68,15)
        r = envelope([(0,a),(1,b),(2,c)],D)
        self.assertEqual(r['drivers']['loss_W'],[1,'fast',13])
        self.assertEqual(r['drivers']['ripple_V'],[0,'nominal',11])
        self.assertEqual(r['drivers']['max_C'],[2,'nominal',15,'L1'])
        with self.assertRaises(ValueError):
            list(points(dict(fast=dict(points=[a,a,c])),D,'fast',CARDS[:1]))

    def test_uncertain_front(self):
        rows = {k:envelope([(0,point(x,.02,50,11))],D) for k,x in zip('ab',[1,1.01])}
        result = rank(rows,POWER,errors=dict(loss_W=.01,ripple_V=0))
        self.assertEqual(result['front'],['a'])
        self.assertEqual(result['shortlist'],['a','b'])
        self.assertEqual(rank(rows,dict(phase_deg='max'))['front'],[])

    def test_lazy_replay(self):
        with TemporaryDirectory() as tmp:
            jobs = []
            for k in 'abc':
                p = Path(tmp)/(k+'.pcb')
                p.write_text(k)
                jobs.append((p,digest(p),'thin',D))
            def provider(j,i):
                name = j[0].stem
                loss,temp = dict(a=(.5,70),b=(.6,75),c=(.6,55))[name]
                rows = [point(loss,.02,temp,v) for v in (11,13,15)]
                return dict(index=i,sha=j[1],board=name,setup=0.,common=0.,fast=dict(points=rows,seconds=0.))
            v = search(jobs,dict(power=POWER,thermal=THERMAL),cards=CARDS[:1],provider=provider)
            self.assertEqual(v['visited'],dict(a=[0,1,2],b=[0],c=[0,1,2]))
            self.assertEqual(len(v['fronts']['thermal']),2)
            with self.assertRaises(ValueError):
                search(jobs,dict(power=POWER),order=[0,2,2],cards=CARDS[:1],provider=provider)
