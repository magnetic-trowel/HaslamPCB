# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic checks always run. Set CHIME_DATA to also check the exported study."""

import os
import unittest
from pathlib import Path
from unittest.mock import patch

import chime_assess as chime


def charge(forward=0.4e-15, reverse=0.4e-15, eligible=True):
    row = dict(status='evaluated', mutual_F=forward, reverse_F=reverse,
               induced_C_per_V=-forward, reverse_C_per_V=-reverse,
               reciprocity_F=abs(forward - reverse), physical_pair=str(eligible))
    for side in ('source', 'receiver'):
        for key, value in [('F', 2e-15), ('relative_residual', 1e-7),
                           ('positive_offdiag_F', 0), ('world_F', 1e-15), ('column_ok', 'True')]:
            row[side + '_' + key] = value
    return row


def fields():
    return dict(board='chime', primary_credit='False', current_A=0.3, di_dt_A_per_s=3e7,
                mutual_x_pH=20, mutual_y_pH=35, mutual_via_pH=-60, mutual_pH=-5,
                shared_mohm=-2, shared_mV=-0.6, inductive_mV=-0.15,
                absolute_shared_mV=0.6, absolute_inductive_mV=0.15, sense_uV=-8, sense_abs_uV=8,
                area_peak_C=34, area_rise_K=9, equal_supported_peak_C=35, equal_supported_rise_K=10,
                ambient_C=25, off_area_W=0, off_center_W=1e-13, center_deposition_rejected='True')


class UnitTests(unittest.TestCase):
    def test_order_and_missing(self):
        for a, b, expected in [([3], [1, 2], 'higher'), ([1], [2, 3], 'lower'),
                               ([1, 2], [2, 3], 'overlap'), ([], [1], 'held')]:
            self.assertEqual(chime.comparison(a, b)['direction'], expected)
        with self.assertRaises(ValueError):
            chime.comparison([float('nan')], [2])

    def test_unrelated_receiver_failure_kept_separate(self):
        row = charge()
        row.update(receiver_positive_offdiag_F=1e-17, receiver_column_ok='False')
        self.assertTrue(chime.check_charge(row))
        with self.assertRaisesRegex(ValueError, 'column sign'):
            chime.check_charge(dict(row, receiver_column_ok='True'))

    def test_wrong_reverse_sign_is_held(self):
        row = charge(reverse=-1e-17, eligible=False)
        row.update(receiver_positive_offdiag_F=1e-17, receiver_column_ok='False')
        self.assertFalse(chime.check_charge(row))
        with self.assertRaisesRegex(ValueError, 'pair gate'):
            chime.check_charge(dict(row, physical_pair='True'))

    def test_oversized_pair_and_sign_flip(self):
        self.assertFalse(chime.check_charge(charge(3e-15, 3e-15, False)))
        with self.assertRaisesRegex(ValueError, 'reverse sign'):
            chime.check_charge(dict(charge(), reverse_C_per_V=0.4e-15))

    def test_signed_cancellation(self):
        chime.check_fields(fields())
        with self.assertRaisesRegex(ValueError, 'magnetic sum'):
            chime.check_fields(dict(fields(), mutual_via_pH=60))
        with self.assertRaisesRegex(ValueError, 'signed pickup'):
            chime.check_fields(dict(fields(), inductive_mV=0.15))

    def test_positive_fringe_always_held(self):
        with self.assertRaisesRegex(ValueError, 'center hold'):
            chime.check_fields(dict(fields(), center_deposition_rejected='False'))

    def test_schedule_and_no_duplicate_observations(self):
        order = chime.schedule()
        self.assertEqual(len(set(order)), 46)
        self.assertEqual(order[:4], [0.25746875, 0.2575, 0.2565, 0.2585])
        self.assertEqual(order[-1], 0.271)
        self.assertTrue(set(order).isdisjoint(chime.PITCHES))
        with self.assertRaisesRegex(ValueError, 'duplicate'):
            chime.index([dict(j='A'), dict(j='A')], 'j')

    def test_digest_checked_before_parsing(self):
        with patch.object(Path, 'read_bytes', return_value=b'changed'):
            with self.assertRaisesRegex(ValueError, 'digest mismatch'):
                chime.read(Path('.'), 'fields')


@ unittest.skipUnless(os.getenv('CHIME_DATA'), 'CHIME_DATA not supplied')
class ExportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path(os.environ['CHIME_DATA'])
        cls.report = chime.assess(cls.root)

    def test_coverage(self):
        data = self.report
        self.assertFalse(data['primary_credit'])
        self.assertEqual((data['unique_drawings'], data['field_meshes'], data['center_holds']), (5, 10, 10))
        self.assertEqual(data['charge_observations'], 20)
        self.assertEqual(data['charge_holds'], {'physical_pair': 0, 'source_column_ok': 0, 'receiver_column_ok': 10})
        extra = data['extra_geometry']
        self.assertEqual(extra['pitch_mm'], 0.25746875)
        self.assertEqual(extra['attempts'], 45)
        self.assertEqual(extra['states'], {'topology_hold': 57, 'skipped_after_target_hold': 136,
                                           'screen_only': 29, 'selected': 3})

    def test_decisions(self):
        for pair in self.report['comparisons']:
            for table in (pair['two_field_grids'], *pair['cut_face'].values()):
                for key in ('loss_mW', 'drop_mV'):
                    self.assertEqual(table[key]['direction'], 'higher')
            self.assertEqual(pair['two_field_grids']['joint_heat_K']['direction'], 'overlap')
            for model in chime.PANELS:
                self.assertEqual(pair['mutual_fF'][model]['direction'], 'lower')
            self.assertEqual(pair['mutual_fF']['pooled']['direction'], 'overlap')
        first, second = self.report['comparisons']
        a = first['paired_signed_probes']
        self.assertEqual([q['extra'] for q in a], [False, True, False])
        self.assertGreater(a[0]['absolute_pickup_delta_mV'], 0)
        self.assertAlmostEqual(a[1]['absolute_pickup_delta_mV'] * 1e3, 4.325418, places=5)
        self.assertLess(a[-1]['absolute_pickup_delta_mV'], 0)
        for metric in ('sense_abs_uV', 'drive_nH'):
            self.assertEqual(first['two_field_grids'][metric]['direction'], 'higher')
            self.assertEqual(first['sensitivity_with_extra_mesh'][metric]['direction'], 'overlap')
        for metric in ('loss_mW', 'drop_mV', 'absolute_shared_mV'):
            self.assertEqual(first['sensitivity_with_extra_mesh'][metric]['direction'], 'higher')
        self.assertLess(a[1]['left']['drive_nH'], a[1]['right']['drive_nH'])
        self.assertIsNone(second['sensitivity_with_extra_mesh'])
        self.assertEqual(len(second['paired_signed_probes']), 2)

    def test_sensitivity_requires_parent_and_support(self):
        tables = {k: chime.read(self.root, k) for k in chime.FILES}
        data, labels, _ = chime.validate_base(tables)
        tables['fields-sensitivity'][0]['mesh_sha256'] = '0' * 64
        with self.assertRaisesRegex(ValueError, 'uncertified mesh'):
            chime.sensitivity(tables, data, labels)


if __name__ == '__main__':
    unittest.main()
