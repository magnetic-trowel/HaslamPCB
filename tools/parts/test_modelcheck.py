# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Curves of maker's models against the sheet, and figures of discrete parts against their own table."""
import copy
import json
import math
import re
import unittest

import numpy as np

import _haslam  # noqa: F401
from haslam.parts import library as partlib
from haslam.parts import switches

import modelcheck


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
    def test_every_record_states_its_contradictions(self):
        for cls in modelcheck.CLASSES:
            for path in sorted((partlib.ROOT/cls).glob('*.json')):
                record = partlib.load(path)
                stated = [a for a in record.get('ambiguities',[]) if a['used']==modelcheck.USED]
                self.assertCountEqual(stated,modelcheck.contradictions(record),path.name)

    def test_a_contradiction_is_found_and_written_once(self):
        r = dict(params=dict(coss_pF=dict(typ=100.,cond='VDS 15 V, VGS 0 V',loc='p. 2')),
                 curves=dict(coss_vs_vds_model=dict(points=[[0,400],[15,131],[30,60]],cond='25 C')))
        self.assertEqual(modelcheck.contradictions(r)[0]['keys'],['coss_vs_vds_model','coss_pF'])
        r['curves']['coss_vs_vds_model']['points'][1][1] = 129
        self.assertEqual(modelcheck.contradictions(r),[])
        r = load('mosfet','CSD17581Q3A')
        self.assertEqual(modelcheck.state(copy.deepcopy(r)),r)

    def test_a_maximum_is_contradicted_from_above_only(self):
        r = dict(params=dict(coss_pF=dict(max=100.,cond='VDS 15 V',loc='p. 2')),curves=dict(coss_vs_vds_model=dict(points=[[0,40],[30,40]],cond='25 C')))
        self.assertEqual(modelcheck.contradictions(r),[])
        r['curves']['coss_vs_vds_model']['points'] = [[0,140],[30,140]]
        self.assertEqual(len(modelcheck.contradictions(r)),1)

    def test_switches_read_the_sheet_only(self):
        """The same result with the model's curves taken out, for every transistor."""
        for path in sorted((partlib.ROOT/'mosfet').glob('*.json')):
            record = partlib.load(path)
            if not any('_model' in k for k in record['curves']):
                continue
            bare = dict(record,curves={k:c for k,c in record['curves'].items() if '_model' not in k},
                        params={k:p for k,p in record['params'].items() if '_model' not in k})
            for f,values in ((switches.on_resistance,(4.5,7.,10.)),(switches.gate_charge,(4.5,7.,10.)),(switches.output_charge,(5.,12.))):
                for v in values:
                    def run(r):
                        try:
                            return f(r,v)
                        except ValueError as e:
                            return str(e)
                    self.assertEqual(run(record),run(bare),(record['mpn'],f.__name__,v))

    def test_the_four_with_another_parts_model(self):
        for mpn,qoss,volts in (('CSD17581Q3A','qoss_nC',15.),('CSD17581Q5A','qoss_nC',15.),('CSD19502Q5B','qoss_nC',40.),('CSD19532Q5B','qoss_nC',50.)):
            r = load('mosfet',mpn)
            self.assertTrue(modelcheck.contradictions(r))
            for k,p in r['params'].items():
                if re.fullmatch(r'qg(_\w+V)?_nC',k):
                    self.assertAlmostEqual(switches.gate_charge(r,switches.condition(p,'VGS'))*1e9,p['typ'])
            self.assertEqual(switches.on_resistance(r,10.)[1],'table')
            self.assertAlmostEqual(switches.output_charge(r,volts)[0]*1e9,r['params'][qoss]['typ'],delta=.1*r['params'][qoss]['typ'])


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
