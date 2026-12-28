# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Wide-bandgap transistor records: how the tables are read, and what every such record must say."""
import re
from unittest import TestCase,main

import _haslam  # noqa: F401
import partgen_wbg as wbg
from haslam.parts import library as partlib

NAMES = {part.get('mpn',m) for f in wbg.FAMILIES.values() for m,part in f['parts'].items()}


class Rows(TestCase):
    def test_a_number_belongs_to_the_column_it_stands_in(self):
        page = '\n'.join(('  Parameter               Conditions        Min.    Typ.    Max.   Unit',
                          '  Gate resistance         f = 1 MHz          -      4.5      -      ohm',
                          '  Leakage                 VDS = 650 V                         10     uA'))
        self.assertEqual(wbg.table(page),[('Gate resistance f = 1 MHz',['','4.5','']),('Leakage VDS = 650 V',['','','10'])])

    def test_the_number_of_a_note_is_no_thermal_resistance(self):
        row = next(l for l in wbg.ELITE_ROWS.splitlines() if l.startswith('theta_ja_K_W')).split('|',1)[1].rsplit('|',2)[0].removeprefix('~')
        m = re.search(row,'Junction-to-Ambient - Steady State (Note 1) RJA 40')
        self.assertEqual(m['max'],'40')


class Records(TestCase):
    records = [r for r in partlib.records().values() if r['class']=='mosfet' and r['mpn'] in NAMES]

    def test_every_part_has_its_record(self):
        self.assertEqual({r['mpn'] for r in self.records},NAMES)

    def test_power_and_thermal_resistance_agree(self):
        """PD at 25 C is what heats the junction to its limit; three GaN sheets print the resistance to one digit."""
        for r in self.records:
            p = r['params']
            theta = p.get('theta_jc_K_W',{})
            theta = theta.get('max',theta.get('typ'))
            if theta and 'pd_W' in p:
                ratio = theta*p['pd_W']['max']/((p.get('tj_max_C') or p['tj_abs_max_C'])['max']-25)
                self.assertTrue(.75<ratio<1.1,(r['mpn'],ratio))

    def test_the_gate_limit_has_both_signs(self):
        for r in self.records:
            self.assertLess(r['params']['vgs_max_V']['min'],0,r['mpn'])

    def test_a_resistance_is_stated_at_a_gate_voltage_that_turns_the_switch_on(self):
        for r in self.records:
            p = r['params']
            limit = p['vgs_th_V'].get('max',p['vgs_th_V'].get('typ'))
            rows = [v for k,v in p.items() if re.fullmatch(r'rds_on.*_mohm',k)]
            self.assertTrue(rows,r['mpn'])
            for text in [v['cond'] for v in rows]+[c.get('cond','') for k,c in r['curves'].items() if k.startswith('rds_on')]+[r['summary']]:
                for v in re.findall(r'VGS (-?[\d.]+) V',text):
                    self.assertGreater(float(v),limit,(r['mpn'],text))

    def test_the_gate_charge_curve_agrees_with_the_table(self):
        """From the origin, never falling, and through Qg at its gate voltage; else the record says so."""
        seen = 0
        for r in self.records:
            c = r['curves'].get('gate_charge')
            if not c:
                continue
            q,v = zip(*c['points'])
            self.assertTrue(v[0]<.01*v[-1] and (q[0]<.01*q[-1] or 'negative' in c.get('note','') or 'starts at -' in c.get('note','')),(r['mpn'],c['points'][0]))
            self.assertTrue(all(b>=a for a,b in zip(q,q[1:])) and all(b>=a-.02*v[-1] for a,b in zip(v,v[1:])),r['mpn'])
            for k,p in r['params'].items():
                at = re.search(r'VGS (?:-?\d+ to |0 V to )?([\d.]+) V',p.get('cond','')) if re.fullmatch(r'qg(_\w+V\w?)?_nC',k) else None
                rated = p.get('typ')
                if at and rated and float(at[1])<=v[-1]*1.001:
                    i = next(i for i,x in enumerate(v) if x>=min(float(at[1]),v[-1]))
                    read = q[i-1]+(q[i]-q[i-1])*(min(float(at[1]),v[-1])-v[i-1])/((v[i]-v[i-1]) or 1)
                    seen += 1
                    self.assertTrue(abs(read/rated-1)<.105 or any('gate_charge' in str(a) for a in r.get('ambiguities',[])),(r['mpn'],k,rated,read))
        self.assertGreater(seen,60)

    def test_a_charge_that_includes_another_says_so_as_data(self):
        marked = 0
        for r in self.records:
            says = bool(re.search(r'includes (?:the capacitive charge|Qoss)',r['params'].get('qrr_nC',{}).get('cond','')))
            self.assertEqual(says,'qrr_includes_qoss_ratio' in r['params'],r['mpn'])
            marked += says
        self.assertEqual(marked,23)

    def test_a_second_recovery_charge_is_named_after_what_differs(self):
        """Another slope or junction temperature: one of the two, at the same current and voltage."""
        by = {r['mpn']:r['params'] for r in self.records}
        self.assertEqual([by['IMBG65R040M2H'][k]['typ'] for k in ('qrr_nC','qrr_4000A_us_nC')],[56,82])
        self.assertEqual([by['IMT65R033M2H'][k]['typ'] for k in ('qrr_nC','qrr_4000A_us_nC')],[67,103])
        self.assertEqual(by['IMBG120R030M1H']['qrr_175C_nC']['typ'],375)
        self.assertEqual(by['C3M0040120K']['qrr_2325A_us_nC']['typ'],691)
        seen = 0
        for m,p in by.items():
            for k in p:
                name = re.fullmatch(r'qrr_(\d+)(C|A_us)_nC',k)
                if name:
                    seen += 1
                    a,b = p['qrr_nC']['cond'],p[k]['cond']
                    rx = r'(\d+) C\b' if name[2]=='C' else r'(\d+) A/us'
                    self.assertEqual(re.search(rx,b)[1],name[1],(m,k))
                    self.assertNotEqual(re.search(rx,a)[1],name[1],(m,k))
                    self.assertEqual(re.sub(rx,'',a,count=1),re.sub(rx,'',b,count=1),(m,k))
        self.assertEqual(seen,57)

    def test_the_longer_side_of_a_body_stands_first(self):
        import partgen_driver_makers as makers
        mine = {m for f in makers.F.values() for m in f['parts']}|NAMES
        diodes = [r for r in partlib.records().values() if r['class']=='diode' and 'silicon carbide' in r['summary']+r.get('family','')]
        found = [r for r in partlib.records().values() if r['mpn'] in mine]
        self.assertEqual(len(found),len(mine))
        self.assertGreater(len(diodes),58)
        found += diodes
        for r in found:
            b = r['package'].get('body_mm')
            self.assertTrue(b is None or b[0]>=b[1]>b[2],(r['mpn'],b))


if __name__=='__main__':
    main()
