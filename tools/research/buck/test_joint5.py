# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Guard coupled hot current recovery and offline component evidence."""
from importlib.util import find_spec
from unittest import TestCase,skipUnless
import numpy as np

available = find_spec('numba') and find_spec('haslam')
if available:
    from joint5 import CONTACTS,Joint,PCB,reheat,device,example
    from review5 import prepare,run
    from test_banks5 import mock_review


@skipUnless(available,'requires research dependencies')
class JointTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = Joint()

    def test_coupling(self):
        m = self.engine.base.model
        self.assertEqual(m.R.shape,(8,8))
        self.assertGreater(m.R[0,2],.005)
        self.assertLess(m.R[0,7],-.003)
        self.assertGreater(abs(m.L[1,7]),1e-10)
        self.assertGreater(abs(m.L[2,6]),1e-12)
        with self.assertRaises(ValueError):
            device(m,13.,dict.fromkeys(CONTACTS,65.),lambda *args:example())

    def test_temperature_scaling(self):
        base = self.engine.base
        hot = reheat(base,95.)
        k = 1+.00393*75
        for f in (0.,5e5,1e8):
            np.testing.assert_allclose(hot.model.impedance(f),k*base.model.impedance(f/k),
                                       rtol=1e-8,atol=1e-11)
        with self.assertRaises(ValueError):
            reheat(base,151.)

    def test_contact_and_kcl(self):
        row = self.engine.run(capture=True)
        self.assertLess(abs(row['thermal_balance_W']),1e-8)
        self.assertLess(abs(row['electrical_balance_W']),1e-4)
        self.assertAlmostEqual(row['cell_W'].sum(),row['copper_W'],places=10)
        self.assertEqual(set(row['parts_W']),set(CONTACTS))
        self.assertGreater(row['devices_C']['C2']-row['devices_C']['C1'],10.)
        x = row['x']
        self.assertAlmostEqual(x[7]-x[5]-x[6],5/3.32,places=9)
        self.assertGreater(row['m'].R[7,7],self.engine.base.model.R[7,7])

    def test_reviewed(self):
        study,reply = mock_review()
        answers = reply['answers']
        for row in answers['capacitor_paths']['rows']:
            row.update(mount_ohm=0.,mount_H=0.,mutual_H=0.,coupled_ref_text='none')
        answers['joint_contacts'] = dict(kind='measured',source='synthetic test',
            revision='1',conditions='coupon',uncertainty='unknown',
            rows=[dict(ref_text=k,thermal_K_per_W=v) for k,v in CONTACTS.items()])
        review = prepare(study,reply)
        for item in review['items'].values():
            item['apply'] = True
        report = run(study,reply,review,'screen',joint_board=PCB)
        self.assertEqual(report['board_sha256'],self.engine.digest)
        self.assertEqual(len(report['cases']),3)
        self.assertFalse(report['unapplied'])
