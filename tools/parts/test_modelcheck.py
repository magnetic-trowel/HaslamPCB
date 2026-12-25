# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Curves of maker's models against the sheet, and figures of discrete parts against their own table."""
import copy
import inspect
import math
import re
import unittest

import numpy as np

import _haslam  # noqa: F401
from haslam.parts import board
from haslam.parts import library as partlib
from haslam.parts import switches

import modelcheck
import spicefet


def load(cls,mpn):
    return partlib.load(partlib.ROOT/cls/partlib.filename(mpn))


def at(record,name,x):
    return float(np.interp(x,*np.array(sorted(record['curves'][name]['points']),float).T))


def drop(record,name,amps):
    """The forward voltage at a current, whichever way round the curve is stored."""
    c = record['curves'][name]
    p = sorted((i,v) for i,v in (q if c['x'].endswith('_A') else q[::-1] for q in c['points']) if i>0)
    return float(np.interp(math.log(amps),*np.array([(math.log(i),v) for i,v in p]).T))


class Models(unittest.TestCase):
    def test_every_record_holds_the_outcome(self):
        """In its model's curves and in its ambiguities: running it again changes nothing."""
        for cls in modelcheck.CLASSES:
            for path in sorted((partlib.ROOT/cls).glob('*.json')):
                record = partlib.load(path)
                self.assertEqual(modelcheck.state(copy.deepcopy(record)),record,path.name)

    def test_a_contradiction_is_found(self):
        r = dict(params=dict(coss_pF=dict(typ=100.,cond='VDS 15 V, VGS 0 V',loc='p. 2')),
                 curves=dict(coss_vs_vds_model=dict(points=[[0,400],[15,126],[30,60]],cond='25 C'),crss_vs_vds_model=dict(points=[[0,40],[30,6]],cond='25 C')))
        self.assertEqual(modelcheck.contradictions(r)[0]['keys'],['coss_vs_vds_model','coss_pF'])
        r['curves']['coss_vs_vds_model']['points'][1][1] = 124
        self.assertEqual(modelcheck.contradictions(r),[])
        modelcheck.state(r)
        self.assertEqual(r['curves']['coss_vs_vds_model']['table_check'],dict(result='agrees',rows=['coss_pF']))
        self.assertNotIn('table_check',r['curves']['crss_vs_vds_model'])          # no row to compare it with

    def test_a_maximum_is_contradicted_from_above_only(self):
        r = dict(params=dict(coss_pF=dict(max=100.,cond='VDS 15 V',loc='p. 2')),curves=dict(coss_vs_vds_model=dict(points=[[0,40],[30,40]],cond='25 C')))
        self.assertEqual(modelcheck.contradictions(r),[])
        r['curves']['coss_vs_vds_model']['points'] = [[0,140],[30,140]]
        self.assertEqual(len(modelcheck.contradictions(r)),1)

    def test_one_limit_for_curves_and_parameters(self):
        self.assertEqual(inspect.signature(spicefet.disagreements).parameters['limit'].default,modelcheck.LIMIT)

    def test_switches_use_a_model_only_where_it_agrees_and_the_sheet_is_silent(self):
        """For every transistor: a curve that contradicts or was not compared has no effect; one that agrees never displaces the sheet and is named."""
        used = set()
        for path in sorted((partlib.ROOT/'mosfet').glob('*.json')):
            record = partlib.load(path)
            if not any(modelcheck._TAG.search(k) for k in record['curves']):
                continue
            keep = lambda ok:dict(record,curves={k:c for k,c in record['curves'].items() if ok(k,c)},params={k:p for k,p in record['params'].items() if '_model' not in k})
            bare = keep(lambda k,c:not modelcheck._TAG.search(k))
            good = keep(lambda k,c:not modelcheck._TAG.search(k) or c.get('table_check',{}).get('result')=='agrees')
            for f,values in ((switches.on_resistance,(2.5,4.5,6.,7.,8.,10.,12.)),(switches.gate_charge,(2.5,4.5,6.,7.,8.,10.,12.)),(switches.output_charge,(5.,12.,24.,40.,60.))):
                for v in values:
                    def run(r):
                        try:
                            return f(r,v)
                        except ValueError as e:
                            return str(e)
                    got,sheet = run(record),run(bare)
                    self.assertEqual(got,run(good),(record['mpn'],f.__name__,v))
                    if isinstance(got,tuple) and switches.MODEL in got[-1]:
                        self.assertTrue(sheet is None or 'upper bound' in sheet[-1],(record['mpn'],f.__name__,v,sheet))
                        used.add((record['mpn'],f.__name__))
                    else:
                        self.assertEqual(got,sheet,(record['mpn'],f.__name__,v))
        for pair in (('FQP27P06','output_charge'),('FQP30N06L','output_charge'),('CSD18533Q5A','output_charge'),('CSD25404Q3','gate_charge'),('FDN337N','gate_charge'),('2N7002','on_resistance')):
            self.assertIn(pair,used)
        for pair in (('FDN337N','output_charge'),('CSD17313Q2','gate_charge'),('FDS8449','on_resistance'),('CSD17581Q3A','gate_charge')):
            self.assertNotIn(pair,used)

    def test_the_loss_names_the_terms_that_rest_on_a_model(self):
        card = lambda mpn:dict(switches=[switches.switch(load('mosfet',mpn),p,(12.,12.),10.) for p in ('in_high','in_low')])
        for mpn,terms in (('FQP30N06L',4),('CSD19502Q5B',0)):
            loss,unpriced,modelled = switches.switching_loss(card(mpn),'buck',12.,5.,3e5)
            self.assertGreater(loss,0)
            self.assertEqual([len(modelled),[u for u in unpriced if 'recovery' not in u]],[terms,[]],(modelled,unpriced))

    def test_the_four_with_another_parts_model(self):
        for mpn,volts in (('CSD17581Q3A',15.),('CSD17581Q5A',15.),('CSD19502Q5B',40.),('CSD19532Q5B',50.)):
            r = load('mosfet',mpn)
            self.assertTrue(modelcheck.contradictions(r))
            for k,p in r['params'].items():
                if re.fullmatch(r'qg(_\w+V)?_nC',k):
                    q,basis = switches.gate_charge(r,switches.condition(p,'VGS'))
                    self.assertEqual([round(q*1e9,6),basis],[p['typ'],'table'])
            self.assertEqual(switches.on_resistance(r,10.)[1],'table')
            q,_,basis = switches.output_charge(r,volts)
            self.assertTrue(basis.startswith('capacitance_vs_vds'))
            self.assertAlmostEqual(q*1e9,r['params']['qoss_nC']['typ'],delta=.1*r['params']['qoss_nC']['typ'])

    def test_the_lookup_keeps_the_sheets_value_free_of_doubt(self):
        text = board.sources(load('mosfet','CSD18510Q5B'))['c_sw_F']
        self.assertIn("The data sheet's value holds; model curve left out: coss_vs_vds_model",text)
        self.assertNotIn('AMBIGUOUS',text)


class Figures(unittest.TestCase):
    def test_on_resistance_against_gate_voltage(self):
        r = load('mosfet','IRLML6346TRPBF')
        for name in ('rds_on_vs_vgs_25C','rds_on_vs_vgs_125C'):
            x = [p[0] for p in r['curves'][name]['points']]
            self.assertLessEqual(max(x),r['params']['vgs_max_V']['max']+.1)
        self.assertAlmostEqual(at(r,'rds_on_vs_vgs_25C',4.5),r['params']['rds_on_mohm']['typ'],delta=2)
        self.assertGreater(at(r,'rds_on_vs_vgs_125C',4.5),1.2*at(r,'rds_on_vs_vgs_25C',4.5))

    def test_a_hot_junction_drops_less(self):
        for cls,mpn,names in (('mosfet','FDN302P',('body_diode_m55C','body_diode_25C','body_diode_125C')),('mosfet','FDN308P',('body_diode_m55C','body_diode_25C','body_diode_125C')),
                              ('diode','RB521S30T1G',('vf_vs_if','vf_vs_if_75C','vf_vs_if_125C'))):
            r = load(cls,mpn)
            volts = [drop(r,n,.01) for n in names]
            self.assertTrue(all(a>b+.02 for a,b in zip(volts,volts[1:])),(mpn,volts))


if __name__=='__main__':
    unittest.main()
