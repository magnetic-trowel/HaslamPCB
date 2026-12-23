# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""External MOSFETs of both polarities: schema, orientation, gate drive, loss and SPICE."""
from copy import deepcopy
from shutil import which
from unittest import TestCase,skipUnless
import re
import os
import numpy as np
import _haslam  # noqa: F401
from haslam.parts import library as partlib
import spicefet    # tools/parts
from haslam.parts import switches
from stage15 import synthesize,SPECS
from switch15 import operating

NGSPICE = which(os.environ.get('NGSPICE','ngspice'))


def part(name):
    return partlib.load(partlib.ROOT/'mosfet'/(name+'.json'))


N,P = part('CSD17577Q3AT'),part('CSD25404Q3')


class Thermal:
    shape = (2,1)
    transfer = np.array([[1.],[0.]])
    def solve_j(self,cells,parts):
        return cells,np.asarray(parts)


def field():
    R = np.eye(5)*.01
    R[2,3] = R[3,2] = -.003
    return dict(R=R,L=np.eye(5)*1e-9,heat=R[None,:,:],thermal=Thermal(),contacts=['U1','L1','C1','C6'])


def stages():
    sync = dict(fets=dict(low=N,high=P),drive_V=5.,limit_A=9.)
    four = dict(fets=dict(in_high=P,in_low=N,out_low=N,out_high=P),drive_V=5.,limit_A=9.)
    return [synthesize(SPECS['boost'],switches=sync)[0],synthesize(SPECS['crossing'],switches=four)[0]]


class Schema(TestCase):
    def test_polarity_is_required_and_carries_the_sign(self):
        self.assertEqual(partlib.check(P),[])
        for edit in (lambda r:r.pop('polarity'),lambda r:r.update(polarity='PNP'),
                     lambda r:r['params']['rds_on_mohm'].update(typ=-5.5),
                     lambda r:r['params']['vgs_th_V'].update(min=-1.15,typ=-.9,max=-.65),
                     lambda r:r['curves']['rds_on_vs_vgs_25C'].update(points=[[-10,4.],[-2,24.]])):
            r = deepcopy(P)
            edit(r)
            self.assertTrue(partlib.check(r))
        self.assertTrue(partlib.check(dict(N,**{'class':'diode'})))
        self.assertEqual({r['polarity'] for r in partlib.records().values() if r['class']=='mosfet'},{'N','P'})


class Orientation(TestCase):
    def test_terminals_and_gate(self):
        n,p = switches.switch(N,'high',(12,12),5.),switches.switch(P,'high',(12,12),5.)
        self.assertEqual((n['drain'],n['source'],n['vgs_on_V'],n['boosted_gate']),('upper','lower',5.,True))
        self.assertEqual((p['drain'],p['source'],p['vgs_on_V'],p['boosted_gate']),('lower','upper',-5.,False))
        self.assertAlmostEqual(switches.switch(P,'high',(12,12),4.5)['ron_ohm'],.0055)
        # The driver cannot pull a P gate below ground: a 3 V rail gives 3 V of drive, an N gate keeps 5 V.
        self.assertEqual(switches.switch(P,'in_high',(3,12),5.)['vgs_on_V'],-3)
        self.assertEqual(switches.switch(N,'in_high',(3,12),5.)['vgs_on_V'],5)

    def test_refusals(self):
        for record,position,rail,drive in [(P,'low',(12,12),5.),(P,'out_low',(12,12),5.),(P,'high',(13,13),13.),
                                           (P,'high',(20,20),5.),(P,'in_high',(1,12),5.),(N,'high',(12,12),2.)]:
            with self.assertRaises(ValueError):
                switches.switch(record,position,rail,drive)

    def test_threshold_with_a_minimum_only(self):
        r = next(r for r in partlib.records().values() if r['mpn']=='BSH103,215')
        self.assertLess(switches.switch(r,'high',(5,5),2.5)['ron_ohm'],.51)
        with self.assertRaises(ValueError):
            switches.switch(r,'high',(5,5),2.)

    def test_every_record_is_usable_or_refused_with_a_reason(self):
        for r in partlib.records().values():
            if r['class']!='mosfet':
                continue
            s = switches.switch(r,'high',(5,5),4.5) if min(switches.table(r,['rds_on_mohm']))<=4.5 else None
            if s:
                # Signal MOSFETs are ohms, so the bound is the record's own rated values, not a power FET's.
                rated = [v*1e-3 for v in switches.table(r,[k for k in r['params'] if re.fullmatch(r'rds_on(_\w+V\w?)?_mohm',k)]).values()]
                self.assertGreater(s['ron_ohm'],1e-4,r['mpn'])
                self.assertTrue(.8*min(rated)<=s['ron_ohm']<=1.2*max(rated),r['mpn'])
                charge = switches.output_charge(r,5.)
                if charge is None:                 # allowed only where the record says there is no curve
                    self.assertIn('capacitance_vs_vds',{g['key'] for g in r['gaps']},r['mpn'])
                    continue
                q,e = charge
                self.assertTrue(0<e<q*5.,r['mpn'])


class Stage(TestCase):
    def test_solver_uses_the_switches(self):
        for m in stages():
            card = m['card']
            self.assertEqual(card['ron_typ_ohm'],[s['ron_ohm'] for s in card['switches']])
            for v in m['lines']:
                row = operating(m,field(),v,1.)
                self.assertAlmostEqual(row['output_V'],m['vo'],places=9)
                self.assertLess(abs(row['residual_W']),1e-8)
                self.assertGreater(row['device_W'],0)
                self.assertEqual(row['unpriced'],[])

    def test_device_loss_is_the_sum_of_its_charges(self):
        m = stages()[0]
        got,_ = switches.switching_loss(m['card'],'boost',5,12.,1e6)
        qn,en = switches.output_charge(N,12.)
        qp,ep = switches.output_charge(P,12.)
        want = 1e6*(en+qp*12-ep+P['params']['qrr_nC']['typ']*12e-9+5*(switches.gate_charge(N,5.)+switches.gate_charge(P,5.)))
        self.assertAlmostEqual(got,want,places=12)

    def test_missing_charge_is_reported(self):
        bare = deepcopy(P)
        del bare['params']['qrr_nC']
        bare['gaps'].append(dict(key='qrr_nC',reason='test'))
        s = dict(fets=dict(low=N,high=bare),drive_V=5.,limit_A=9.)
        row = operating(synthesize(SPECS['boost'],switches=s)[0],field(),5,1.)
        self.assertEqual(row['unpriced'],['CSD25404Q3 reverse recovery'])

    @skipUnless(NGSPICE,'needs ngspice')
    def test_spice_agrees_and_catches_a_reversed_part(self):
        from spice15 import check
        for m in stages():
            f = field()
            for v in (m['lines'][0],m['lines'][-1]):
                row = operating(m,f,v,1.)
                board = dict(model=m,R=f['R'],L=f['L'])
                got = check(board,row,400)
                self.assertAlmostEqual(got['output_V'],row['output_V'],delta=2e-3)
                self.assertAlmostEqual(got['peak_A'],row['peak_A'],delta=5e-3)
                self.assertAlmostEqual(got['conduction_W'],row['loss_W']-row['edge_W'],delta=5e-3)
        # The same P-channel part drawn like an N-channel one: its body diode shorts the output.
        bad = deepcopy(m)
        for s in bad['card']['switches']:
            if s['polarity']=='P':
                s.update(drain='upper',source='lower')
        try:
            wrong = check(dict(model=bad,R=f['R'],L=f['L']),row,400)
        except ValueError:
            return
        self.assertGreater(abs(wrong['conduction_W']-(row['loss_W']-row['edge_W'])),.1)
