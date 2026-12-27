# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Offline integration suite. Requires haslam[fast], buck on PYTHONPATH and ngspice."""
import json
import unittest

from haslam.optimization import CoverageError
from physics19n2 import load, copper, checked, packaged
from verify19n2 import FIXTURES, verify, verify_micro


class Replay(unittest.TestCase):
    def test_wrong_circuit_and_stale_geometry(self):
        path = FIXTURES/'four.kicad_pcb'
        board = load(path)
        fills = copper(path)
        with self.assertRaisesRegex(CoverageError,'refill'):
            checked(board,{})
        wrong = packaged(json.loads((FIXTURES/'diode.json').read_text()))
        with self.assertRaisesRegex(CoverageError,'mismatch'):
            list(wrong.evaluate(board,fills))
        board.tracks.pop()
        with self.assertRaisesRegex(CoverageError,'geometry'):
            checked(board,fills)

    def test_battery_ranking_and_direct_ports(self):
        result = verify_micro()
        self.assertEqual(set(result['checks']),{'C0000','C0042'})

    def test_switching_and_field_references(self):
        for family,count in [('buck',3),('diode',2),('sync',2),('four',2)]:
            with self.subTest(family=family):
                result = verify(family)
                self.assertEqual(len(result['checks']),count)
                self.assertTrue(result['trace']['physics'][family]['complete'])

    def test_legacy_imports_are_shared_implementations(self):
        import banks5, diffusion, field12d, joint_cycle5, mesh2, thermal86
        from haslam.physics import capacitor_bank, circulation, joint_switching
        from haslam.physics import diffusion as depth, surface_mesh, thermal_fem
        self.assertIs(mesh2.build,surface_mesh.build)
        self.assertIs(diffusion.Spectrum,depth.Spectrum)
        self.assertIs(field12d.magnetic,circulation.magnetic)
        self.assertIs(thermal86.Native,thermal_fem.Native)
        self.assertIs(joint_cycle5.solve,joint_switching.solve)
        self.assertIs(banks5.compile_banks,capacitor_bank.compile_banks)
