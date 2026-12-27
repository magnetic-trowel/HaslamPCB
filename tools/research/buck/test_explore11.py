# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
import unittest
from explore11 import Explorer
from pool11 import trajectory
from stress11 import parameters,device,active,samples,score
from catalog9b import Choice
from racestress11 import schedule,check_lines
from sample11 import PART


class TestExploration(unittest.TestCase):
    def test_active_box_and_frozen(self):
        x = Explorer(dict(x=(0.,1.),unused=(0.,1.),fixed=(1.,1.)),12)
        for a,b in [(.2,.4),(.8,.3)]:
            x.observe(dict(x=a,unused=b,fixed=1.),dict(loss=a))
        row,why = x.propose('loss',active={'x'})
        self.assertEqual(why['driver'],'x')
        self.assertEqual(row,dict(x=1.,unused=.3,fixed=1.))
        x.observe(row,dict(loss=1.))
        with self.assertRaises(ValueError):
            x.observe(row,dict(loss=1.))
        with self.assertRaises(ValueError):
            x.propose('loss',active={'fixed'})
        with self.assertRaises(ValueError):
            x.observe(dict(x=2.,unused=0.,fixed=1.),dict(loss=2.))
        with self.assertRaises(ValueError):
            x.observe(dict(x=.4,unused=0.,fixed=1.),dict(loss=float('nan')))

    def test_convergence_and_no_repeats(self):
        def run():
            x = Explorer(dict(v=(-1.,1.)),13)
            for v in (-1.,0.,1.):
                x.observe(dict(v=v),dict(response=-(v-.37)**2))
            for i in range(12):
                p,_ = x.propose('response',coverage=i%4==3)
                x.observe(p,dict(response=-(p['v']-.37)**2))
            return [v['response'] for v in x.y]
        y = run()
        self.assertEqual(y,run())
        self.assertGreater(max(y),max(y[:3]))
        self.assertGreater(max(y),-.005)

    def test_pool_budget(self):
        xs = [dict(x=k/99) for k in range(100)]
        visits = []
        def observe(i):
            self.assertNotIn(i,visits)
            visits.append(i)
            return dict(maximum=xs[i]['x'])
        path = trajectory(xs,dict(x=(0,1)),dict(maximum={'x'}),observe,list(range(100)),True,7)
        self.assertEqual(path,visits)
        self.assertEqual(path[:8],list(range(8)))
        self.assertEqual(len(path),64)
        self.assertIn(99,path)

    def test_board_membership(self):
        q = Choice('discrete',500,'562',2,2,1,820,68,'hot')
        t = Choice('integrated',500,'562',4,2,1,0,0,'internal')
        self.assertFalse({'switch','C17','R4','C10','C3'}&active(q,'ripple_V'))
        self.assertTrue({'R4','C10','C1','C7'}<=active(q,'phase_deg'))
        self.assertFalse({'qrr','qg','rds','iq','R4','C10'}&active(t,'loss_W'))
        for c in samples()[1]:
            self.assertEqual(set(parameters(c)),set(PART))
            self.assertEqual(device(parameters(c),c.label),c)
        with self.assertRaises(ValueError):
            check_lines([],c,q)

    def test_worst_sign(self):
        v = [dict(loss_W=x,max_C=x,ripple_V=x,headroom_A=x,loops={}) for x in (1,3)]
        self.assertEqual(score(v),dict(loss_W=3,max_C=3,ripple_V=3,headroom_A=-1))

    def test_prioritize_active_witness(self):
        stages = [dict(devices=[dict(label=k) for k in ('draw0','adapt0')])]*2
        row = dict(choice=dict(stage='discrete'),reasons=[],robust=dict(drivers=dict(loss_W=[4,'draw0',15])))
        order,cards = schedule(dict(stages=stages),dict(a=row),{'loss_W'},'discrete')
        self.assertEqual(order,[4,3])
        self.assertEqual(cards[4][0],'draw0')
