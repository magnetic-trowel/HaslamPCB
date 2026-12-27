# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Decision invariants for adaptive refinement, independent of control data."""
from importlib.util import find_spec
from unittest import TestCase,skipUnless
from unittest.mock import patch
import numpy as np

available = find_spec('haslam') and find_spec('numba')
if available:
    from adaptive65 import advance,decide,envelope,run,Limits
    from verify65b import independent_sets


def sample(x=.36,amps=.6,cost=4):
    return dict(status='feasible',objectives=[x,90.,1.,cost],
                checks={'C4_rms_A':[amps,amps-.005,amps+.005,.8,11.]})


def final(x=.36,amps=.6):
    return dict(sample(x,amps),screen=sample(x,amps))


@skipUnless(available,'requires research dependencies')
class RefinementTests(TestCase):
    def test_crossing_guards(self):
        guarded = envelope([sample(amps=.79),sample(amps=.794),final(amps=.797)],.05)
        self.assertEqual(guarded['status'],'unresolved')
        self.assertEqual(guarded['crossing'],['C4_rms_A'])
        self.assertEqual(envelope([sample(),sample(),final()],.05)['status'],'feasible')
        self.assertEqual(envelope([sample(amps=.9)],.05)['status'],'infeasible')
        self.assertEqual(envelope([sample(amps=.755)],.05)['status'],'feasible')

    def test_reentry(self):
        a,b = sample(),sample(.4)
        b['objectives'] = [.4,92.,1.2,5]
        h = dict(a=[a],b=[b])
        self.assertEqual(advance(h,Limits())['pending'],['a'])
        h['a'].append(sample(amps=.8))
        r = advance(h,Limits())
        self.assertEqual(r['pending'],['a','b'])
        self.assertEqual(r['interior'],[])

    def test_tie_reversal(self):
        a,b = final(),final(.359)
        a['objectives'][2] = 1.348944
        b['objectives'][2] = 1.348843
        a['screen']['objectives'][2] = 1.348596
        b['screen']['objectives'][2] = 1.348722
        boxes = {k:envelope([sample(),v['screen'],v],.05) for k,v in [('a',a),('b',b)]}
        self.assertEqual(decide(boxes)['review'],['a','b'])
        # b has strictly lower loss throughout, a is possible only.
        self.assertEqual(decide(boxes)['interior'],['b'])
        twin = dict(status='feasible',lo=[1,2,3,4],hi=[1,2,3,4])
        self.assertEqual(decide(dict(a=twin,b=twin))['interior'],['a','b'])

    def test_fine_screen_reopens_parked_layout(self):
        from adaptive65 import challenge_box
        loser = sample(.45,cost=6)
        loser['objectives'] = [.45,95.,1.5,6]
        h = dict(a=[sample(),sample(),final()],b=[loser])
        self.assertEqual(advance(h,Limits())['pending'],[])
        check = sample(.35,cost=6)
        r = advance(h,Limits(),dict(b=check))
        self.assertEqual(r['pending'],['b'])
        self.assertAlmostEqual(r['boxes']['b']['hi'][0],.35/.99)
        self.assertEqual(challenge_box(sample(amps=.79))['status'],'unresolved')

    def test_checks_before_release(self):
        def fake(task):
            route,pops,level,_ = task
            rows = {}
            for p in pops:
                winner = route=='thin' and p=='000A'
                value = final() if level==2 else sample()
                if not winner:
                    value['objectives'] = [.45,95.,1.5,6]
                rows[route+'-'+p] = value
            return rows
        with patch('adaptive65.chunk',side_effect=fake):
            report = run()
        self.assertEqual(len(report['checks']),159)
        self.assertEqual(report['nominal'],['thin-000A'])
        self.assertEqual(report['pending'],[])

    def test_random_boxes(self):
        rng = np.random.default_rng(65)
        for n in range(1,45):
            boxes = {}
            for i in range(n):
                lo = rng.integers(0,5,size=4)
                hi = lo+rng.integers(0,2,size=4)
                boxes[str(i)] = dict(lo=lo,hi=hi,status=rng.choice(
                    ['feasible','infeasible','unresolved']))
            answer = decide(boxes)
            self.assertEqual((answer['review'],answer['interior']),independent_sets(boxes))

    def test_budget_never_publishes_partial_front(self):
        def fake(task):
            route,pops,level,_ = task
            return {route+'-'+p:final() if level==2 else sample() for p in pops}
        with patch('adaptive65.chunk',side_effect=fake):
            answer = run(budget=1)
        self.assertEqual(answer['nominal'],[])
        self.assertEqual(answer['status'],'budget')
        self.assertEqual(len(answer['pending']),159)

    def test_stale_history(self):
        with self.assertRaises(ValueError):
            envelope([sample(),sample(cost=2)],.05)
        with self.assertRaises(ValueError):
            envelope([sample(np.nan)],.05)
        with self.assertRaises(ValueError):
            envelope([sample(),sample(amps=np.nan)],.05)

    def test_mixed_mesh_archive(self):
        from optimize6 import read,IDS,artwork
        import hashlib,json
        boards = {r:artwork(r) for r in ("thin","wide")}
        rows = []
        for key in IDS:
            route,pop = key.split('-')
            rows.append(json.dumps(dict(id=key,digest=hashlib.sha256(boards[route].encode()).hexdigest(),
                status='invalid' if pop=='0000' else 'solved',points=dict.fromkeys(('11','13','15')),
                span_mm=.65 if pop=='AAAA' else .8)))
        with patch('pathlib.Path.read_text',return_value='\n'.join(rows)):
            with patch('optimize6.artwork',side_effect=lambda r:boards[r]):
                with self.assertRaisesRegex(ValueError,'mixed'):
                    read('mixed.jsonl')
