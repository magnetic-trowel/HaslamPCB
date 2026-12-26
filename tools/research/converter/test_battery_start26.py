# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
import json
import os
from pathlib import Path
import shutil
import unittest

import numpy as np
from battery_start26 import analyze, assess, check_source, input_check, input_ramp, prepare, ramp_demand, spice_text


def case():
    deck = dict(request=json.loads(Path(__file__).with_name("cell18g.json").read_text()),
                design=dict(part="TPS628437DRLR",coil="LPS3015-102MRC",uH=1.,
                            C1="CL10A475KO8NNNC",C2="CL21A106KAYNNNE"),
                host=dict(members={"U1":dict(pins={"1":"g","2":"b","3":"g","4":"b"})}))
    return prepare(deck,2.,50e-6,1.7e-3,1e-6,1.9e-3,120e-9)


class Startup(unittest.TestCase):
    def test_source_and_load(self):
        self.assertTrue(check_source(2,10.,1.8,.09,12e-6,.001)["steady_impossible"])
        self.assertFalse(check_source(2,0.,1.8,.09,12e-6,.001)["steady_impossible"])
        c = case()
        self.assertTrue(c["linear_ramp"][0]["dc_headroom"])
        self.assertFalse(ramp_demand(dict(c,source_ohm=100.),.0007)["dc_headroom"])
        self.assertIn("Xd vin 0 sw vin out 0 TPS628437_TRANS params: SS_1=0",spice_text(c))

    def test_ramp_charge(self):
        c = case()
        tau = (c["source_ohm"]+c["esr_in_ohm"])*c["cin_F"]
        v,i = input_ramp(c,c["ramp_s"])
        v2,i2 = input_ramp(c,c["ramp_s"]+tau)
        self.assertAlmostEqual(i2,i/np.e)
        self.assertGreater(v2,v)
        self.assertAlmostEqual(v+i*c["source_ohm"],c["ocv_V"])

    def test_incomplete_and_precharged_runs_do_not_pass(self):
        c = case()
        rows = np.array([[0.,0.,0.,0.],[50e-6,.0,1.9,0.],
                         [.001,1.8,2.,.025],[c["end_s"],1.78,1.97,.05]])
        result = analyze(c,rows)
        self.assertEqual(result["status"],"95% observed")
        self.assertIn("conditional",assess([dict(case=c,result=result)]))
        with self.assertRaisesRegex(ValueError,"incomplete"):
            analyze(c,rows[:-1])
        rows[0,1] = 1.8
        self.assertEqual(analyze(c,rows)["status"],"startup unresolved")
        warm = dict(c,warm=True)
        self.assertIn("SS_1=1",spice_text(warm))
        result = analyze(warm,rows)
        self.assertEqual(result["status"],"precharged transient")
        self.assertEqual(assess([dict(case=warm,result=result)]),"startup unresolved")

    @unittest.skipUnless(shutil.which(os.environ.get("NGSPICE","ngspice")), "ngspice not installed")
    def test_independent_input_charge(self):
        c = case()
        coarse = input_check(c,15)
        fine = input_check(dict(c,max_step_s=30e-9),15)
        self.assertLess(fine["error_V"],coarse["error_V"])
        self.assertLess(fine["error_V"],1e-5)
