# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The equivalent circuit of the ferrite bead records (haslam.parts.bead) against the record, and about forty of them against ngspice.

By default the first part (by name) of every maker and series; with ALL_BEADS=1 every record, which takes some minutes."""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

import numpy as np

import _haslam  # noqa: F401
from haslam.parts import bead
from haslam.parts import library as partlib

RECORDS = [partlib.load(p) for p in sorted((partlib.ROOT/'ferrite_bead').glob('*.json'))]
FIRST = {(r['manufacturer'],r.get('family')):r for r in reversed(RECORDS)}
SAMPLE = RECORDS if os.environ.get('ALL_BEADS') else sorted(FIRST.values(),key=lambda r:r['mpn'])
NGSPICE = os.environ.get('NGSPICE')


class Bead(unittest.TestCase):
    def test_the_network_follows_the_records(self):
        self.assertTrue(SAMPLE)
        for r in SAMPLE:
            if 'impedance_vs_frequency' not in r['curves']:
                self.assertRaises(KeyError,bead.circuit,r)
                continue
            currents = sorted(bead.biased(r))
            for amps in {currents[0],currents[len(currents)//2],currents[-1]}:
                with self.subTest(r['mpn'],amps=amps):
                    c = bead.circuit(r,amps)
                    off = np.abs(np.abs(c.z(c.f))/c.z_record-1)
                    drawn = r['curves']['impedance_vs_frequency'].get('method')=='digitized'
                    self.assertLess(np.median(off),.1 if drawn else .08)
                    if not amps:
                        self.assertLess(off.max(),.5 if drawn else .25)       # low ends of drawn curves are coarse
                    self.assertTrue((c.elements>0).all())
                    self.assertTrue((c.z(np.geomspace(1e3,1e10,200)).real>0).all())       # passive
                    self.assertAlmostEqual(abs(c.z([1.])[0])/c.rdc,1,places=3)            # a resistor at DC

    def test_bias_beyond_the_data_is_refused(self):
        r = next(r for r in RECORDS if len(bead.biased(r))>2)
        top = max(bead.biased(r))
        self.assertRaises(ValueError,bead.circuit,r,top*1.01)
        low = sorted(bead.biased(r))[:2]
        between = bead.z_at(r,sum(low)/2)[1]
        self.assertTrue(np.isfinite(between).all())

    @unittest.skipUnless(NGSPICE,'NGSPICE names the simulator')
    def test_ngspice_gives_the_same_impedance(self):
        for r in RECORDS[::max(1,len(RECORDS)//40)]:
            text = bead.subckt(r)[0]
            name = text.split('.subckt ')[1].split()[0]
            with self.subTest(r['mpn']),tempfile.TemporaryDirectory() as d:
                deck = Path(d)/'z.cir'
                deck.write_text(f'* z\n{text}X1 a 0 {name}\nI1 0 a DC 0 AC 1\n.ac dec 10 1meg 1g\n.control\nrun\nset wr_singlescale\nwrdata out.txt vm(a)\n.endc\n.end\n')
                subprocess.run([NGSPICE,'-b',str(deck)],cwd=d,check=True,capture_output=True)
                f,z = np.loadtxt(f'{d}/out.txt').T
                self.assertLess(np.abs(np.abs(bead.circuit(r).z(f))/z-1).max(),1e-4)


if __name__=='__main__':
    unittest.main()
