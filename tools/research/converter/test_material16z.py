# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

from unittest import TestCase
from types import SimpleNamespace
from evolve16d import Track,obstacle,guard
from material16z import canonical,indexed,candidates,remove
from search16z import Adaptive,gaps


def t(x,y,n='A',layer=0,w=.25):
    return Track((x,x),(y,y),layer,n,w)


class Material(TestCase):
    def test_intervals(self):
        locked = [t(1,4,'RF'),t(1,3,'RF')]
        lines = [t(0,4),t(2,6),t(1,2,w=.15),t(6.000001,8),t(8,9,w=.1),
                 t(2,6,layer=1)]+locked
        expected = [t(0,6)]+lines[3:]
        self.assertCountEqual(canonical(lines,{'RF'}),expected)
        self.assertCountEqual(canonical(expected,{'RF'}),expected)

    def test_junction(self):
        a = t(0,1)
        tee = a._replace(b=(0,1))
        self.assertCountEqual(canonical([a,a,tee],set()),[a,a,tee])
        self.assertEqual(canonical([a,a,a],set()),[a,a,a])
        self.assertCountEqual(canonical([a,a,tee,t(1,2)],set()),[a,tee,t(1,2)])

    def test_dynamic_index(self):
        items = [obstacle(t(1,3,'B')),obstacle(t(1,3,'C',1))]
        query = indexed([],items,2)
        for w in (.2,1.7,.8):
            items[0] = obstacle(t(1,3,'B',w=w))
            items.append(obstacle(t(4,5,'D')))
            for x in (1,3,5,7):
                line = t(x,x+1)
                self.assertAlmostEqual(min(2,query(line)),min(2,guard(items)(line)))

    def test_cycles(self):
        a = t(0,1)
        b = t(1,2)
        lines = [a,b,t(2,0),t(2,3)]
        kwargs = dict(loss={i:i+1 for i in range(4)},barrels={},protected=set(),
                      bus=None,foil=[.035,.035],gap=1.5,receiver={'probes':[[.01,0.,0.]]})
        rows = candidates(lines,[],**kwargs)
        self.assertEqual({x['key'][1] for x in rows},{0,1,2})
        kept,_,chosen = remove(lines,[],rows,'prune')
        self.assertEqual(len(kept),3)
        self.assertTrue(all(x['loss_mW']>0 for x in chosen))
        kwargs.update(protected={'A'})
        self.assertFalse(candidates(lines,[],**kwargs))

    def test_via_pin(self):
        lines = [t(0,1),t(0,1,layer=1)]
        vs = [(0,0,'A'),(1,1,'A')]
        rows = candidates(lines,vs,{0:1.,1:1.},{0:1.,1:1.},set(),
                          SimpleNamespace(sites={'J1':[0,0]}),[.035,.035],1.5,
                          {'probes':[[.01,0.,0.]]})
        self.assertNotIn(('via',0),[r['key'] for r in rows])
        _,left,_ = remove(lines,vs,rows,'unpair')
        self.assertEqual(left,vs[:1])

    def test_gaps_and_stall(self):
        def point(x,y):
            return [x,1,1,1,y]+[1]*7
        scores = dict(a=point(1,8),b=point(3,5),c=point(4,4),d=point(4,8))
        self.assertEqual(gaps(scores)[0],(6.,'a','b'))
        league = Adaptive(scores,True)
        for _ in range(30):
            move = league.propose(60)
            if not move:
                break
            league.observe(move[2],1.)
        self.assertEqual(league.reason,'stalled')
