# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The subcircuits of protection.py against the records they are built from, in ngspice."""
import copy
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import _haslam  # noqa: F401
from haslam.parts import library as partlib
from haslam.parts import protection

NGSPICE = os.environ.get('NGSPICE') or shutil.which('ngspice')
RECORDS = [partlib.load(p) for p in sorted((partlib.ROOT/'protection').glob('*.json'))]
CLAMPED = [r for r in RECORDS if 'vclamp_vs_ipp' in r['curves']]
get = lambda mpn:next(r for r in RECORDS if r['mpn']==mpn)


def spice(text):
    with tempfile.TemporaryDirectory() as d:
        path = Path(d)/'t.cir'
        path.write_text(text)
        return subprocess.run([NGSPICE,'-b',str(path)],capture_output=True,text=True,timeout=60).stdout


def bench(record,body,control):
    text,_ = protection.subckt(record)
    ports = re.search(r'\.subckt (\S+) (.*)',text)
    ref = record['topology']['reference']
    nodes = ['0' if p=='p'+ref else p for p in ports[2].split()]
    # board joins nothing: every other pin hangs on 1 Gohm
    hang = [f'Rh{n} {n} 0 1g' for n in nodes if n!='0']
    return spice('\n'.join(['t',text,'X1 '+' '.join(nodes)+' '+ports[1],*hang,*body,'.options temp=25 tnom=25 gmin=1e-15','.control',*control,'.endc','.end','']))


class Topology(unittest.TestCase):
    def test_every_line_reaches_the_reference(self):
        for r in RECORDS:
            top = r['topology']
            for line in top['lines']:
                self.assertTrue(any(line in e[1:] for e in top['elements']),r['mpn'])
            if any(e[0]=='steering' for e in top['elements']):
                self.assertIn(['avalanche',top['supply'],top['reference']],top['elements'],r['mpn'])

    def test_a_wrong_pin_is_refused(self):
        r = copy.deepcopy(RECORDS[0])
        r['topology']['elements'][0][1] = '99'
        self.assertTrue(partlib.check(r,Path(partlib.filename(r['mpn']))))

    def test_clamp_reads_the_curve_and_does_not_extrapolate(self):
        r = get('SMAJ24A-E3/61')
        self.assertAlmostEqual(protection.clamp_V(r,r['params']['ipp_A']['max']),r['params']['vclamp_V']['max'])
        with self.assertRaises(ValueError):
            protection.clamp_V(r,1000)

    def test_a_record_without_a_clamping_voltage_gives_no_subcircuit(self):
        with self.assertRaises(ValueError):
            protection.subckt(get('TPD3E001DRLR'))

    def test_assumptions_are_named(self):
        text,assumed = protection.subckt(get('ESD9B5.0ST5G'))
        self.assertTrue(assumed)
        for a in assumed:
            self.assertIn('* assumed: '+a,text)


@unittest.skipUnless(NGSPICE,'needs ngspice (set NGSPICE)')
class Ngspice(unittest.TestCase):
    def test_clamping_voltage(self):
        for r in CLAMPED:
            pts = r['curves']['vclamp_vs_ipp']['points']
            line = 'p'+r['topology']['lines'][-1]
            for i,v in (pts[0],pts[-1]):
                out = bench(r,[f'I1 0 {line} {i}'],['op',f'print v({line})'])
                got = float(re.search(r'v\(\w+\) = (\S+)',out)[1])
                self.assertLess(abs(got/v-1),.015,f"{r['mpn']} at {i} A: {got} V, record {v} V")

    def test_bidirectional_parts_clamp_both_ways(self):
        for r in CLAMPED:
            if r['topology']['elements'][0][0]!='bidirectional':
                continue
            i,v = r['curves'].get('vclamp_negative_vs_ipp',r['curves']['vclamp_vs_ipp'])['points'][-1]
            line = 'p'+r['topology']['lines'][0]
            got = float(re.search(r'v\(\w+\) = (\S+)',bench(r,[f'I1 {line} 0 {i}'],['op',f'print v({line})']))[1])
            self.assertLess(abs(-got/v-1),.015,r['mpn'])

    def test_a_line_pulled_below_the_reference(self):
        for r in CLAMPED:
            c = r['curves'].get('vclamp_negative_vs_ipp')
            if not c:
                continue
            line = 'p'+r['topology']['lines'][0]
            for i,v in (c['points'][0],c['points'][-1]):
                got = float(re.search(r'v\(\w+\) = (\S+)',bench(r,[f'I1 {line} 0 {i}'],['op',f'print v({line})']))[1])
                self.assertLess(abs(-got/v-1),.03,f"{r['mpn']} at -{i} A: {got} V, record -{v} V")

    def test_rated_forward_voltage(self):
        r = get('SMAJ24A-E3/61')
        got = float(re.search(r'v\(\w+\) = (\S+)',bench(r,['I1 p1 0 25'],['op','print v(p1)']))[1])
        self.assertLess(abs(-got/3.5-1),.05)

    def test_both_pins_of_a_line_are_joined(self):
        r = get('USBLC6-2SC6')
        got = float(re.search(r'v\(\w+\) = (\S+)',bench(r,['I1 0 p6 5'],['op','print v(p6)']))[1])
        self.assertLess(abs(got/17-1),.015)

    def test_line_capacitance(self):
        for r in CLAMPED:
            p = r['params'].get('cj_pF')
            if not p:
                continue
            at = p and r['params'].get('cj_at_V',{}).get('typ',0.)
            want = p.get('typ',p.get('max'))
            curve = r['curves'].get('cj_vs_vr')
            if curve and curve['points'][0][0]<=0 and 'steering' not in {e[0] for e in r['topology']['elements']}:
                at,want = next(q for q in curve['points'] if q[0]>=0)
            line = 'p'+r['topology']['lines'][0]
            f = 1e6
            out = bench(r,[f'V1 {line} 0 dc {at} ac 1'],[f'ac lin 1 {f} {f}','let q = -im(v1#branch)','print q'])
            c = float(re.search(r'q = (\S+)',out)[1])/(2*3.141592653589793*f)*1e12
            self.assertLess(abs(c/want-1),.03,f"{r['mpn']}: {c} pF, record {want} pF at {at} V")


if __name__=='__main__':
    unittest.main()
