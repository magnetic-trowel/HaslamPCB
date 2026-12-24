# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The Zener records, and the subcircuits of zener.py against them in ngspice."""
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

NGSPICE = os.environ.get('NGSPICE') or shutil.which('ngspice')
RECORDS = [partlib.load(p) for p in sorted((partlib.ROOT/'zener').glob('*.json'))]
get = lambda mpn:next(r for r in RECORDS if r['mpn']==mpn)


def volts(records,ma,temp=27):
    """Cathode voltage of each record's subcircuit at ma(record) mA."""
    text = ['zener']
    for k,r in enumerate(records):
        s = zener.subckt(r)[0]
        text += [s,f"X{k} k{k} 0 {re.search(r'.subckt (\S+)',s)[1]}",f'I{k} 0 k{k} {ma(r)}m']
    text += [f'.options temp={temp} tnom=27','.control','op',*(f'print v(k{k})' for k in range(len(records))),'.endc','.end']
    with tempfile.TemporaryDirectory() as d:
        p = Path(d)/'z.cir'
        p.write_text('\n'.join(text)+'\n')
        out = subprocess.run([NGSPICE,'-b',str(p)],capture_output=True,text=True).stdout
    return [float(x) for x in re.findall(r'^v\(k\d+\) = (\S+)',out,re.M)]


class Records(unittest.TestCase):
    def test_typical_voltage_passes_the_nominal_and_rises(self):
        n = 0
        for r in RECORDS:
            c = r.get('curves',{}).get('vz_vs_iz')
            if c:
                n += 1
                y = [q[1] for q in c['points']]
                self.assertEqual(y,sorted(y),r['mpn'])
                self.assertAlmostEqual(zener.vz_V(r,r['params']['vz_at_mA']['typ'])/r['params']['vz_V']['typ'],1,places=3,msg=r['mpn'])
        self.assertGreater(n,80)

    def test_never_extrapolates(self):
        r = get('MMSZ5231BT1G')
        with self.assertRaises(ValueError):
            zener.vz_V(r,.1)
        self.assertGreater(zener.vz_V(r,5,125),zener.vz_V(r,5))


@unittest.skipUnless(NGSPICE,'ngspice is not installed')
class Spice(unittest.TestCase):
    def test_nominal_voltage_at_the_test_current(self):
        got = volts(RECORDS,lambda r:r['params']['vz_at_mA']['typ'])
        self.assertEqual(len(got),len(RECORDS))
        for r,v in zip(RECORDS,got):
            self.assertAlmostEqual(v/r['params']['vz_V']['typ'],1,delta=.002,msg=r['mpn'])

    def test_low_current_end_of_the_curve(self):
        some = [r for r in RECORDS if 'vz_vs_iz' in r.get('curves',{})]
        for r,v in zip(some,volts(some,lambda r:r['curves']['vz_vs_iz']['points'][0][0])):
            self.assertAlmostEqual(v/r['curves']['vz_vs_iz']['points'][0][1],1,delta=.03,msg=r['mpn'])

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
