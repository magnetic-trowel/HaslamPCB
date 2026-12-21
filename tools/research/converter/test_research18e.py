# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Independent checks for reachability, ranking and actual terminal orientation."""
from unittest import TestCase
from copy import deepcopy
from unittest.mock import patch
from pathlib import Path
from packet18e import split,trip,minimum_capacitance
from review18e import check,transformer
from magnet18d import EP7,parts,winding,drives
from cell18d import bom,DD,ADI
from fly18d import LT,TI
from select18e import select


def view(p):
    return {k:(v['value'],list(v['pins'].values()),[a[1:] for a in v['lands']]) for k,v in p.items()}


class Research(TestCase):
    def test_reset(self):
        self.assertIsNotNone(trip(2,1.81,.005,.46,2.2e-6,.2)['trip_s'])
        self.assertIsNone(trip(2,1.81,.005,.56,4.7e-6,.2)['trip_s'])
        self.assertGreater(trip(2,1.81,.005,.56,4.7e-6,.1)['headroom_A'],0)

    def test_capacitance(self):
        r = dict(v=2.,o=1.81,rh=.46,inductance_H=2.2e-6,amps=.005)
        limit = minimum_capacitance(dict(states=[r]),.613,.2)
        self.assertTrue(6<limit<8)
        for u in (limit,50,100):
            a = trip(2,1.81,.005+.613/180000,.46,2.2e-6,.2,C=u*1e-6)
            self.assertGreaterEqual(a['headroom_A'],-1e-12)
        self.assertIsNone(minimum_capacitance(dict(states=[dict(r,v=1.85)]),.613,.2))

    def test_packet(self):
        for rate in (25000,50000,100000):
            p = split(.001,rate,.001,50000,.8,.005)
            self.assertAlmostEqual(p['mixed_W'],rate*p['event_J']+p['wake_rate_Hz']*p['wake_J'])
            self.assertLessEqual(p['wake_rate_Hz'],rate)
            self.assertGreaterEqual(p['upper_W'],max(p['event_only_W'],p['wake_only_W']))
            if rate==50000:
                self.assertAlmostEqual(p['mixed_W'],.001)

    def test_ep(self):
        for name in EP7:
            for chip in (LT[0],TI[0]):
                w = winding(name,1,dict(B_limit_T=.26))
                d = dict(units=2,winding=w,clamp_V=32)
                p = parts(d,12,chip)
                p['D2']['value'] = '32V clamp'
                b = view(p)
                check(b,chip,d,12,final=True)
                self.assertEqual(b['T1'][1][1:3],['',''])
                nets = {k+'.'+pin:net for k,v in p.items() for pin,net in v['pins'].items()}
                for side in (0,1):
                    for group in drives(2,chip in TI,0,side):
                        for a,c in group:
                            self.assertTrue(nets[a] and nets[a]==nets[c])
                b['T1'][1][4:] = b['T1'][1][4:][::-1]
                with self.assertRaises(ValueError):
                    transformer(b['T1'],w)

    def test_divider_and_mode(self):
        for chip in (ADI,*DD):
            p,top = bom(chip,1.81,2.2)
            d = dict(top_ohm=top,uH=2.2)
            b = view(p)
            check(b,chip,d,1.81,final=True)
            for ref,pos in [('R1',0),('U1',3 if chip==ADI else 4)]:
                bad = deepcopy(b)
                bad[ref][1][pos] = 'VIN'
                with self.assertRaises(ValueError):
                    check(bad,chip,d,1.81,final=True)
            with self.assertRaises(ValueError):
                check(dict(b,R2=('10k',*b['R2'][1:])),chip,d,1.81,final=True)

    def test_equal_score_order(self):
        from audit18d import candidates
        from cell18d import AXES_C
        x = dict(part=ADI,uH=2.2,metrics=dict.fromkeys(AXES_C,1.))
        boards = {k:dict(alternatives={'x':x}) for k in ('Z','A')}
        self.assertEqual(candidates(None,boards,{})[1],['A|x','Z|x'])

    def test_selection(self):
        boards = {'b':dict(board='x',layout=dict(sha='x'))}
        items = {'b|'+str(i):dict(group=str(i),part='',design={},metrics=dict(loss_W=n,stress_loss_W=s,
            event_only_W=n,wake_only_W=n,trip_margin_A=m))
            for i,(n,s,m) in enumerate([(1,2,-1),(2,8,1),(3,4,1),(5,9,1)])}
        with patch('select18e.file_hash',return_value='x'),patch('select18e.snapshot'),patch('select18e.check'):
            result = select(Path('.'),boards,items,dict(isolated=False,vout_V=1.81),['loss_W'])
        self.assertEqual(result['front'],['b|2','b|1'])
        self.assertEqual(list(result['held']),['b|0'])
