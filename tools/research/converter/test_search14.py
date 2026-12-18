# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""M14b control retention, interval pruning and adversarial front tests."""
from itertools import combinations
from random import Random
from unittest import TestCase
from kit13 import library,control
from catalog13 import selection
from audit14b import brute,ordering
from search14 import (AXES,fronts,witness,initial_front,vector,population,survivor_pool,
                      batch,compile_jobs)


def score(values,reason=None):
    return {'network':dict(metrics=dict(zip(AXES,values)),reasons=[reason] if reason else [])}


def entry(name,values,card='a'):
    return dict(name=name,card=card,edit='seed',copper=name,stack='thin',
                fast=dict(results=score(values)))


class Evolution(TestCase):
    def test_extrema_never_eliminate_a_winner(self):
        rng = Random(1420)
        samples,results = {},{}
        for i in range(250):
            point = [rng.random() for j in AXES]
            samples[i] = score(point)
            results[i] = score([x+rng.random()*.3*(-1 if j==3 else 1) for j,x in enumerate(point)])
        direct = {n:r for n,r in results.items() if n<30}
        saved = {}
        for n,r in samples.items():
            if n not in direct and witness(r,direct) is None:
                saved[n] = results[n]
        predicted = fronts(direct | saved)
        values = {n:vector(r['network']) for n,r in results.items()}
        for i,view in enumerate(('power','thermal','protection'),2):
            self.assertEqual(predicted[view],brute(values,i))
        self.assertLess(len(saved),220)

    def test_ties_and_wrong_direction(self):
        good = score([1,.01,80,2])
        self.assertIsNone(witness(good,{'same':good}))
        self.assertIsNone(witness(score([2,.02,90,3]),{'a':good}))
        self.assertIsNone(witness(score([1,.02,90,1]),{'a':good}))
        self.assertEqual(witness(score([2,.02,90,1]),{'a':good}),'a')
        bad = score([.1,.01,60,3],'current trip')
        self.assertIsNone(witness(good,{'bad':bad}))
        self.assertEqual(fronts({'bad':bad,'good':good})['thermal'],['good'])

    def test_archive_and_survivors(self):
        entries = [entry(str(i),[i,i,i,-i]) for i in range(5)]
        entries[4]['edit']='control'
        entries[3]['card']='b'
        self.assertEqual(initial_front({x['name']:x for x in entries}),{'0','3','4'})
        self.assertEqual(len(population(entries+entries)),5)
        self.assertEqual([x['name'] for x in survivor_pool(entries,2)],['0','1'])
        self.assertEqual(len(population([entries[0],dict(entries[0],card='b')])),2)

    def test_packet_binding(self):
        request = control('test',library())['request']
        models = compile_jobs(request,list(selection()['parts']))
        for card,model in models.items():
            self.assertEqual(model['app']['parts']['U1']['mpn'],selection()['parts'][card]['mpn'])
            self.assertEqual(len(model['app']['cases']),3)
        self.assertEqual(models['discrete']['choice'].stage,'discrete')

    def test_seed_and_edit_schedule(self):
        class Recorder:
            def map(self,fn,jobs):
                return jobs
        models = dict(a={},b={})
        seeds = batch(Recorder(),models,None,0,12,7)
        self.assertEqual([r[-1] for r in seeds[:2]],[None,None])
        edits = batch(Recorder(),models,None,12,20,7,1,[dict(name='b00001',card='b')])
        self.assertTrue(any(t[-2] is None for t in edits))
        self.assertTrue(all(t[2]=='b' for t in edits if t[-2]))
        self.assertEqual(len(set(t[-1] for t in edits)),20)

    def test_order_counts_strict_and_reversed(self):
        direct = dict(a=(1,1,5,6),b=(2,1,4,1))
        other = dict(a=(1,1,5,6),b=(2,1,8,1))
        counts = ordering(other,direct,combinations(direct,2))
        self.assertEqual(counts['loss_W']['same'],1)
        self.assertEqual(counts['ripple_V']['ties'],1)
        self.assertEqual(counts['max_C']['changed'],1)

    def test_recenter_moves_all_solver_inputs_rigidly(self):
        from types import SimpleNamespace as Item
        from unittest.mock import patch
        from shapely import box
        from layout14 import local_snapshot
        pad = Item(x=11,y=22)
        via = Item(x=12,y=21)
        fp = Item(x=11,y=21,pads=[pad])
        line = Item(start=(11,22),end=(12,21),mid=None)
        board = Item(outline=[box(10,20,16,24)],footprints=[fp],vias=[via],tracks=[line])
        fills = [('GND','F.Cu',box(11,20,12,21))]
        with patch('mount5.load',return_value=board),patch('mount5.saved_fills',return_value=fills):
            snapshot = local_snapshot('board','hash')
        self.assertEqual(snapshot['sha'],'hash')
        self.assertEqual(board.outline[0].bounds,(-3,-2,3,2))
        self.assertEqual(snapshot['fills'][0][2].bounds,(-2,-2,-1,-1))
        self.assertEqual(line.start,(pad.x,pad.y))
        self.assertEqual(line.end,(via.x,via.y))
        self.assertEqual((pad.x-fp.x,pad.y-fp.y),(0,1))
        self.assertEqual(line.start,(-2,0))

    def test_unrelated_errors_propagate(self):
        from unittest.mock import patch
        from layout14 import process_stage
        for error in (ArithmeticError('stale solver'),MemoryError('allocation failure')):
            with patch('layout14.stage',side_effect=error),self.assertRaises(type(error)):
                process_stage(None,0,None,None)
