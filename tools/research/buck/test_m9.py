# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase,skipUnless
import os
import csv
import json
import subprocess
from circuit9 import circuit,check
from real8c import Compensation
from synthesis9 import synthesize,brief
from mount5 import load
from spice8c import check as spice


class Synthesis(TestCase):
    def test_pins_and_sense(self):
        for code in ('472','562'):
            parts = circuit(code,Compensation())
            info = check(parts)
            self.assertLess(abs(info['sense_time_error']),.02)
            self.assertAlmostEqual(info['nominal_trip_A'],3,delta=.05)
            self.assertEqual(info['nominal_soft_start_s'],.002)
            self.assertEqual(parts['U1']['pins']['17'],'GND')
            self.assertEqual(parts['D1']['pins'],{'1':'BOOT','2':'VDD'})
            self.assertEqual(parts['Q1']['pins']['9'],'VIN')
            self.assertEqual(parts['Q2']['pins']['9'],'SW')
            parts['Q1']['pins']['4'] = 'LG'
            with self.assertRaises(ValueError):
                check(parts)

    def test_wrong_brief(self):
        study = brief()
        study['required']['power_out_W'] = 6
        with self.assertRaises(ValueError):
            synthesize(study,None)

    def test_handoff(self):
        with TemporaryDirectory() as wd:
            root = Path(wd)
            study = brief()
            study.pop('candidate')
            result = synthesize(study,root)
            scores = result['scores']
            self.assertEqual(len(scores),24)
            self.assertTrue(result['front'])
            eligible = {k:(r['worst_loss_W'],r['worst_ripple_V'],-r['phase_deg'],-r['min_crossover_Hz'])
                        for k,r in scores.items() if r['pass_limits']}
            self.assertEqual(set(result['front']),{k for k,v in eligible.items()
                if not any(w!=v and all(a<=b for a,b in zip(w,v)) for w in eligible.values())})
            for k in result['front']:
                self.assertEqual(len(scores[k]['cases']),9)
                folder = root/k
                payload = json.loads((folder/'circuit.json').read_text())
                self.assertFalse(payload['release'])
                with (folder/'bom.csv').open() as f:
                    bom = {r['ref']:r for r in csv.DictReader(f)}
                self.assertEqual(len(bom),32)
                self.assertEqual(bom['L1']['mpn'],'XGL4030-'+k.split('-')[0]+'MEC')
                self.assertEqual(bom['R4']['value'],k.split('-')[1]+'R')
                path = folder/'staging.kicad_pcb'
                board = load(path)
                self.assertEqual({p.ref for p in board.footprints},set(bom))
                pads = [(p.ref+'.'+a.number,a.net) for p in board.footprints for a in p.pads]
                self.assertEqual(len(pads),93)
                self.assertEqual(sorted(pads),sorted((p,net) for net,pins in payload['nets'].items()
                                                     for p in pins))
                cli = os.environ.get('HASLAM_KICAD_CLI')
                if cli:
                    report = folder/'drc.json'
                    subprocess.run([cli,'pcb','drc','--format','json','--output',str(report),str(path)],
                                   capture_output=True,check=True,timeout=60)
                    drc = json.loads(report.read_text(encoding='utf-8-sig'))
                    self.assertTrue(drc['unconnected_items'])
                    self.assertFalse([v for v in drc['violations'] if v['type']!='lib_footprint_issues'])

    @skipUnless(os.environ.get('NGSPICE'),'set NGSPICE for AC checks')
    def test_compensation(self):
        for r in (820,1000,1200):
            for fs in (400e3,500e3,600e3):
                score = spice(L=5.6e-6,fs=fs,network=Compensation(series_R=r,shunt_C=68e-12))
                self.assertLess(score['max_relative'],1e-8)
