# SPDX-License-Identifier: GPL-3.0-or-later
import unittest
from edge_plates14 import verified,ranges


def drawing(mm):
    return dict(job="k",artifact_sha256="abc",arms="raw|capacity",pitch_mm=mm,seed="123",
                drive_nH=3.14,loss_mW=2.,drop_mV=1.7,sense_abs_uV=5.,
                current_A=2.,di_dt_A_per_s=3e7,mutual_pH=-100.,
                inductive_mV=-3.,absolute_inductive_mV=3.,
                shared_mV=-.05,absolute_shared_mV=.05,
                area_rise_K=9.7-mm,equal_supported_rise_K=9.6+mm)


class MeshTests(unittest.TestCase):
    def test_same_pair_and_all_contacts(self):
        r={"k":dict(file_sha="abc",artifact_sha="wrapper",strict=True,seed=123)}
        a={"k":{"raw","capacity"}}
        x,rate,mm=verified(r,a,[drawing(.1),drawing(.2)])
        self.assertEqual(rate,(2.,3e7))
        self.assertEqual(mm,(.1,.2))
        v=ranges(x["k"],dict(loss_low_W=0.001,loss_high_W=.002))
        self.assertAlmostEqual(v["rise"][0],9.5)
        self.assertAlmostEqual(v["rise"][1],9.8)
        self.assertEqual(v["fv_loss"],(1.,2.))
        for key,value in [("pitch_mm",.1),("inductive_mV",3.),("mutual_pH",-1.),
                          ("absolute_shared_mV",.04),("seed","9"),("arms","raw"),("current_A",3)]:
            with self.assertRaises(ValueError):
                verified(r,a,[drawing(.1),dict(drawing(.2),**{key:value})])
