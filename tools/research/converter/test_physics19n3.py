# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Run live host solves with independent call counters and removal controls."""
from contextlib import ExitStack
from copy import deepcopy
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from haslam.excite import evaluate, hotloop, capacitive, heat, ripple
from haslam.physics.coverage import verified, check_recipe
from haslam.optimization import CoverageError
from physics19n2 import select, copper, load, qualify_export
from verify19n2 import FIXTURES


def replay(kind):
    path = FIXTURES/(kind+'.kicad_pcb')
    with ExitStack() as stack:
        calls = {name:stack.enter_context(patch.object(mod,name,wraps=getattr(mod,name)))
                 for mod,name in [(hotloop,'cell_rows'),(capacitive,'couplings'),
                                  (heat,'evaluate'),(ripple,'loss')]}
        result = evaluate.evaluate(str(path),pitch=.36,cell_pitch=.22,nsub=2,n_corners=2,
                                   fills=copper(path),log=lambda *_:None)
    return result,{name:spy.call_count for name,spy in calls.items()}


class HostCoverage(unittest.TestCase):
    def test_different_families_and_removal_controls(self):
        for kind,legs in [('C0000',['buck']),('diode',['boost']),('sync',['boost']),('four',['buck','boost'])]:
            with self.subTest(kind=kind):
                ev,calls = replay(kind)
                self.assertTrue(ev['total']['complete'],ev['capabilities'])
                self.assertTrue(verified(ev))
                self.assertTrue(all(calls.values()),calls)
                self.assertEqual(calls['loss'],7*len(legs))
                self.assertEqual({r['source'] for r in ev['cells']},{'cell:cell:'+leg+':U1' for leg in legs})
                for leg in legs:
                    source = 'cell:cell:'+leg+':U1'
                    for axis in ['loss.loop','loss.loop_ac','loss.copper_ac','loss.swnode','overshoot.peak'] + (
                            ['pickup.peak'] if kind!='C0000' else []):
                        stripped = [o for o in ev['observations']
                                    if not (o['id']==axis and o['scope'].get('source')==source)]
                        self.assertFalse(verified(dict(ev,observations=stripped)),(kind,axis,source))
                for axis in ('temp.junction','loss.copper'):
                    self.assertFalse(verified(dict(ev,observations=[o for o in ev['observations'] if o['id']!=axis])))
                self.assertFalse(verified(dict(ev,cells=[])))
                self.assertFalse(verified(dict(ev,capacitive=None)))
                from haslam.intent import objective
                denied = objective.evaluate(dict(ev,capacitive=None))
                self.assertIsNone(denied["tiers"])
                self.assertIn("loss.swnode",denied["why_incomplete"])

    def test_unresolved_and_ambiguous_decks(self):
        for deck in [{},dict(request={},design={},bank_lines_V=[12.])]:
            with self.assertRaises(CoverageError):
                select(deck)
        from joint5 import PCB
        ev = evaluate.evaluate(str(PCB),pitch=.36,cell_pitch=.22,nsub=2,n_corners=2,
                               fills=copper(PCB),log=lambda *_:None)
        self.assertFalse(ev['total']['complete'])
        self.assertIn('unresolved_switch/U1@SW',ev['capabilities']['missing'])

    def test_wideband(self):
        from haslam.excite.wideband import evaluate as broadband
        path = FIXTURES/'C0000.kicad_pcb'
        ev = broadband(str(path),pitch=.45,nsub=2,n_corners=2,fills=copper(path),log=lambda *_:None)
        self.assertTrue(verified(ev),ev['capabilities'])
        self.assertFalse(verified(dict(ev,coupling_elements=0)))
        self.assertFalse(verified(dict(ev,harmonic_W={})))

    def test_export_binding(self):
        spec = json.loads((FIXTURES/'micro.json').read_text())
        path = FIXTURES/'C0000.kicad_pcb'
        rows = select(spec).solve(load(path),copper(path),{})
        metrics, = rows
        proof = qualify_export(path,spec['request'],spec['design'],metrics)
        recipe = dict(selection=dict(choices=[dict(metrics=metrics,physics=proof,design=spec['design'])]))
        check_recipe(recipe)
        for change in ('proof','metrics'):
            bad = deepcopy(recipe)
            winner = bad['selection']['choices'][0]
            if change=='proof':
                del winner['physics']['operators']['battery_buck']
            else:
                winner['metrics']['loop_H'] *= 2
            with self.assertRaises(CoverageError):
                check_recipe(bad)

    def test_timing_branch_must_be_local(self):
        from haslam.circuit.brief import build
        board = load(FIXTURES/'sync.kicad_pcb')
        for part in board.footprints:
            if part.ref=='R4':
                for pad in part.pads:
                    if pad.net=='RT':
                        pad.net='OUT'
        self.assertFalse(any(s['kind']=='commutation_cell' for s in build(board)['structures']))
