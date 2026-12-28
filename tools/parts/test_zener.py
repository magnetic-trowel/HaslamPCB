# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The Zener records, and the subcircuits of zener.py against them in ngspice."""
import contextlib
import io
import math
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import _haslam  # noqa: F401
from haslam.parts import library as partlib
from haslam.parts import zener

import partgen_zener

NGSPICE = os.environ.get('NGSPICE') or shutil.which('ngspice')
EVERY = [partlib.load(p) for p in sorted((partlib.ROOT/'zener').glob('*.json'))]
ONE_LIMIT = [r for r in EVERY if 'zzk_ohm' not in r['params'] and not {'zz_vs_iz','vz_vs_iz'}&set(r.get('curves',{}))]     # one impedance limit only: no model
RECORDS = [r for r in EVERY if r not in ONE_LIMIT]
get = lambda mpn:next(r for r in RECORDS if r['mpn']==mpn)


def ngspice(text):
    with tempfile.TemporaryDirectory() as d:
        p = Path(d)/'z.cir'
        p.write_text('\n'.join(text)+'\n')
        return subprocess.run([NGSPICE,'-b',str(p)],capture_output=True,text=True).stdout


def forward(r):
    """Whether the sheet gives the forward drop, as a curve or as a limit; the subcircuit needs one."""
    return 'vf_vs_if' in r.get('curves',{}) or 'vf_V' in r['params']


def volts(records,ma,temp=27):
    """Cathode voltage of each record's subcircuit at ma(record) mA."""
    text = ['zener']
    for k,r in enumerate(records):
        s = zener.subckt(r)[0]
        name = re.search(r'.subckt (\S+)',s)[1]
        text += [s,f'X{k} k{k} 0 {name}',f'I{k} 0 k{k} {ma(r)}m']
    text += [f'.options temp={temp} tnom=27','.control','op',*(f'print v(k{k})' for k in range(len(records))),'.endc','.end']
    return [float(x) for x in re.findall(r'^v\(k\d+\) = (\S+)',ngspice(text),re.M)]


class Records(unittest.TestCase):
    def test_every_record_gives_its_nominal_voltage_and_says_what_else_it_lacks(self):
        curves = 0
        for r in RECORDS:
            p,c = r['params'],r.get('curves',{})
            it,nominal = p['vz_at_mA']['typ'],p['vz_V']['typ']
            with self.subTest(r['mpn']):
                self.assertAlmostEqual(zener.vz_V(r,it)/nominal,1,places=3)
                if 'vz_vs_iz' in c:
                    curves += 1
                    y = [q[1] for q in c['vz_vs_iz']['points']]
                    self.assertEqual(y,sorted(y))
                    low = max(it/20,c['vz_vs_iz']['points'][0][0])
                    self.assertLessEqual(zener.vz_V(r,low),nominal)
                else:
                    with self.assertRaisesRegex(ValueError,'no vz_vs_iz: .{20}'):
                        zener.vz_V(r,it/2)
                if zener.tempco_mV_K(r) is None:
                    with self.assertRaisesRegex(ValueError,'temperature coefficient; .{20}'):
                        zener.vz_V(r,it,85)
                elif zener.tempco_mV_K(r):              # limits such as +-0.03 %/K have zero as their middle
                    self.assertNotEqual(zener.vz_V(r,it,85),zener.vz_V(r,it))
        self.assertGreater(curves,280)

    def test_the_subcircuit_says_what_it_assumed(self):
        for r in RECORDS:
            with self.subTest(r['mpn']):
                if not forward(r):
                    with self.assertRaisesRegex(ValueError,'forward drop needs vf_vs_if or vf_V: .{20}'):
                        zener.subckt(r)
                    continue
                text,assumed = zener.subckt(r)
                self.assertTrue(any(re.match('impedance (typical|maximum)',a) for a in assumed))
                if 'zz_vs_iz' in r.get('curves',{}):
                    self.assertTrue(any('fitted to zz_vs_iz' in a for a in assumed))
                self.assertEqual(any('no capacitance' in a for a in assumed),'cj_pF' not in r['params'])
                self.assertEqual(text.count('* assumed: '),len(assumed))

    def test_the_impedance_is_above_zero_and_within_every_maximum_of_the_table(self):
        for r in RECORDS:
            with self.subTest(r['mpn']):
                v,rs,_ = zener.impedance(r)
                self.assertGreater(v,0)
                self.assertGreaterEqual(rs,0)
                limits = zener.maxima(r)
                self.assertIn('zz_ohm',[k for _,_,k in limits])
                self.assertEqual(len(limits),sum(bool(re.match('zz.*_ohm$',k)) and 'max' in x for k,x in r['params'].items()))
                for i,top,_ in limits:
                    self.assertLessEqual(v/i*1e3+rs,top*(1+1e-9))

    def test_what_the_impedance_is_based_on(self):
        for mpn,basis in (('BZX84-C3V3','typical, the slope'),('BZX84-C62','maximum, .*0.3 V, too coarse'),('BZT52C15-7-F','maximum, '),
                ('MMSZ5251B-7-F','typical at 1 mA, 14.7 ohm as printed'),('MMSZ5232B-7-F','typical, the slope of vz_vs_iz; .* another figure of the sheet has 9.94 ohm')):
            self.assertRegex(zener.impedance(get(mpn))[2],basis)

    def test_curves_read_from_a_figure_belong_to_their_type(self):
        """The raw reading, before zener.py scales it, lies within the voltage limits of the table."""
        some = [r for r in RECORDS if zener.scaled(r)]
        self.assertGreater(len(some),140)
        for r in some:
            within = lambda read:p['min']-error<=read<=p['max']+error
            with self.subTest(r['mpn']):
                p,error = r['params']['vz_V'],zener.reading_error(r['curves']['vz_vs_iz'])
                self.assertTrue(within(zener.scaled(r)[1]),zener.scaled(r))
                # the curves of the neighbours in the same figures would fail
                for q in some:
                    if q['mpn'][:6]==r['mpn'][:6] and abs(q['params']['vz_V']['typ']/p['typ']-1)>.15:
                        self.assertFalse(within(zener.scaled(q)[1]),q['mpn'])

    def test_the_command_says_that_a_curve_was_scaled(self):
        def said(mpn):
            with contextlib.redirect_stdout(io.StringIO()) as out:
                zener.main([mpn])
            return out.getvalue()
        self.assertRegex(said('BZT52C33-7-F'),r'scaled by \+5\.13%: the figure reads 31\.39 V at 2 mA')
        self.assertNotIn('scaled by',said('MMSZ5231BT1G'))

    def test_never_extrapolates(self):
        r = get('MMSZ5231BT1G')
        with self.assertRaises(ValueError):
            zener.vz_V(r,.1)
        self.assertGreater(zener.vz_V(r,5,125),zener.vz_V(r,5))

    def test_temperature_coefficient_at_a_current(self):
        r = get('BZX84-B5V1')
        self.assertLess(zener.tempco_mV_K(r,1),-1)
        self.assertGreater(zener.tempco_mV_K(r,14),0)

    def test_one_impedance_limit_is_no_model(self):
        self.assertEqual({r['mpn'][:4] for r in ONE_LIMIT},{'MM1W'})
        for r in ONE_LIMIT:
            with self.subTest(r['mpn']),self.assertRaisesRegex(ValueError,'zzk_ohm: the table has no impedance at a low current'):
                zener.subckt(r)

    def test_missing_impedance_is_named(self):
        r = get('BZX84B5V6LT1G')
        with self.assertRaisesRegex(ValueError,'zzk_ohm: the table of the tight'):
            zener.impedance({**r,'curves':{}})

    def test_without_forward_data_the_command_says_that_there_is_no_model(self):
        lacking = [r for r in RECORDS if not forward(r)]
        self.assertTrue(lacking)
        for r in lacking:
            out = io.StringIO()
            with self.subTest(r['mpn']),contextlib.redirect_stdout(out):
                self.assertEqual(zener.main([r['mpn']]),1)
                self.assertRegex(out.getvalue(),'no simulation model can be built from this record; the forward drop needs vf_vs_if or vf_V: ')
                self.assertRegex(zener.why(r,'vf_V'),'no simulation model can be built')


class Licence(unittest.TestCase):
    """onsemi's models are marked as licensed software: linked, never read."""
    def test_no_record_holds_a_value_of_a_model(self):
        for r in RECORDS:
            self.assertFalse([k for part in ('params','curves') for k,v in r.get(part,{}).items() if v.get('method')=='model' or 'model' in k],r['mpn'])
            self.assertFalse([s for s in r['sources'] if s['kind']=='model'],r['mpn'])

    def test_the_generator_runs_no_model(self):
        source = Path(partgen_zener.__file__).read_text(encoding='utf-8')
        self.assertNotIn("method='model'",source)
        self.assertNotIn('NGSPICE',source)
        self.assertNotIn("kind='model'",source)


@unittest.skipUnless(NGSPICE,'ngspice is not installed')
class Spice(unittest.TestCase):
    def test_nominal_voltage_at_the_test_current(self):
        some = [r for r in RECORDS if forward(r)]
        got = volts(some,lambda r:r['params']['vz_at_mA']['typ'])
        self.assertEqual(len(got),len(some))
        for r,v in zip(some,got):
            self.assertAlmostEqual(v/r['params']['vz_V']['typ'],1,delta=.002,msg=r['mpn'])

    def test_low_current(self):
        """At a tenth of the test current, against the record's curve. The two constants miss the sharp bend near 5 V by up to 3.8 %.

        An impedance at the maximum bends more: the voltage is at or below the curve."""
        some = [r for r in RECORDS if 'vz_vs_iz' in r.get('curves',{}) and forward(r)]
        at = lambda r:max(r['curves']['vz_vs_iz']['points'][0][0],r['params']['vz_at_mA']['typ']/10)
        for r,v in zip(some,volts(some,at)):
            with self.subTest(r['mpn']):
                want,basis = zener.vz_V(r,at(r)),zener.impedance(r)[2]
                if basis.startswith('maximum'):
                    self.assertLess(v,want+2*zener.reading_error(r['curves']['vz_vs_iz']))
                elif 'lowered' in basis:                    # a drawn curve softer than the table allows: the subcircuit keeps to the table
                    self.assertGreater(v,want*.96)
                else:
                    self.assertAlmostEqual(v/want,1,delta=.04)

    def test_capacitance(self):
        """The last point of the capacitance curve, from the AC current at 1 MHz."""
        some = [r for r in RECORDS if 'cj_vs_vr' in r.get('curves',{}) and forward(r)]
        self.assertGreater(len(some),190)
        text = ['zener']
        for k,r in enumerate(some):
            s = zener.subckt(r)[0]
            end = r['curves']['cj_vs_vr']['points'][-1][0]
            name = re.search(r'.subckt (\S+)',s)[1]
            text += [s,f'X{k} k{k} 0 {name}',f'V{k} k{k} 0 dc {end} ac 1']
        text += ['.options temp=27 tnom=27','.control','ac lin 1 1meg 1meg',*(f'print imag(i(v{k}))' for k in range(len(some))),'.endc','.end']
        out = ngspice(text)
        got = [abs(float(x))/(2e6*math.pi)*1e12 for x in re.findall(r'^imag\(i\(v\d+\)\) = (\S+)',out,re.M)]
        self.assertEqual(len(got),len(some))
        for r,c in zip(some,got):
            with self.subTest(r['mpn']):
                off = c/r['curves']['cj_vs_vr']['points'][-1][1]-1
                self.assertTrue(abs(off)<.03 or any('the end of its range' in a for a in zener.subckt(r)[1]),off)

    def test_temperature(self):
        r = get('MMSZ5242BT1G')
        a,b = (volts([r],lambda _:20,t)[0] for t in (27,127))
        self.assertAlmostEqual((b-a)*10,zener.tempco_mV_K(r),delta=.2)

    def test_forward(self):
        r = get('MMSZ5231BT1G')
        want = partlib.interpolate(r,'vf_vs_if',10)
        self.assertAlmostEqual(-volts([r],lambda _:-10)[0],want,delta=.02)


if __name__=='__main__':
    unittest.main()
