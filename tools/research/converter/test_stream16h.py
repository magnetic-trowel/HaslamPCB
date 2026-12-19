# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
from collections import Counter
from unittest import TestCase
from unittest.mock import patch
from types import SimpleNamespace as Obj

import numpy as np
import maze10
from queue12e import PLANE,W,H,workspace
from weighted16h import prices,weighted
from corridor16g import router
from evolve16d import Track
from cluster16h import coordinated
from stream16h import relative,finalist
from joint16 import digest


class Gradient(TestCase):
    def test_gradient_is_graded_and_competitive(self):
        ts = np.array([[8.,10.,42.,10.,0,1,.2]])
        loads = np.array([0.,4.,0.,3.])
        cost = prices(ts,loads,2,2.4,1.)
        self.assertGreater(cost[2,16,20],cost[2,19,20])
        self.assertGreater(cost[2,19,20],cost[2,23,20])
        self.assertGreater(cost[0,16,20],0)
        self.assertFalse(cost[1].any())
        self.assertFalse(prices(ts,loads,1,2.4,1.).any())
        self.assertLess(prices(ts,loads,3,2.4,1.)[2,16,20],cost[2,16,20])

    def test_detour_and_legal_via(self):
        grid = np.zeros((3,H,W),np.uint8)
        extra = np.zeros_like(grid)
        tree = np.zeros(PLANE*2,np.bool_)
        start = 12*W+4
        tree[start+6+PLANE] = True
        extra[2,:,0:10] = 110
        def route():
            path = weighted(extra,grid,tree,start,180,20,(10,12,10,12),1,*workspace())
            return next(min(i,j) for i,j in zip(path,path[1:]) if abs(i-j)==PLANE)
        self.assertEqual(route(),start+6)
        grid[2,:,:] = 2
        grid[2,12,6] = 0
        self.assertEqual(route(),start+2)
        # No stale or shared congestion state between independent policies.
        policy = Obj(attempt=0,graded=True,reserve_loads={'a':2.},limit=1.,
                     route_context=([(1,2,3,2,0,1,.2)],{'a':1,'b':2}))
        self.assertIsNot(router(policy).__globals__['search'],maze10.search)
        policy.attempt = 3
        self.assertIs(router(policy).__globals__['search'],maze10.search)


class Coordinated(TestCase):
    def test_two_equal_limiters_move_together(self):
        t = Track((15.,20.),(35.,20.),0,'P',.2)
        holes = [(18.,20.6,'a'),(24.,20.6,'b')]
        tracks = [t]+[Track((x,y),(x,25.),l,n,.2) for x,y,n in holes for l in (0,1)]
        ctx = dict(amps={t:3.},calls=Counter())
        _,new,drills,_,_ = coordinated({},{},{},tracks,holes,None,ctx,2.,[])
        self.assertEqual(ctx['calls']['joint_objects'],2)
        for j,h in enumerate(drills):
            self.assertGreater(h[1],21.)
            self.assertEqual(new[1+2*j].a,h[:2])
            self.assertEqual(new[2+2*j].a,h[:2])
        self.assertEqual(coordinated({},{},{},tracks,holes,None,ctx,2.,['a'])[2],holes)

    def test_land_and_drill(self):
        from test_adaptive16g import resistor
        t = Track((15.,20.),(35.,20.),0,'P',.2)
        ts = [t,Track((18.,20.6),(18.,25.),0,'a',.2),
              Track((18.,20.6),(18.,25.),1,'a',.2),
              Track((24.2,20.75),(24.2,27.),0,'b',.2),
              Track((25.8,20.75),(25.8,27.),0,'c',.2)]
        ctx = dict(amps={t:3.},calls=Counter())
        pos,new,holes,_,keys = coordinated({'R':resistor('b','c')},{'R':(25.,20.75)},{},
                                           ts,[(18.,20.6,'a')],None,ctx,2.,[])
        self.assertEqual(keys,['R'])
        self.assertGreater(holes[0][1],21.)
        self.assertEqual(new[-1].a[1],pos['R'][1])
        self.assertEqual(ctx['calls']['joint_objects'],2)


class Learning(TestCase):
    def test_frequency_and_stack_cannot_explain_geometry_reward(self):
        def row(name,fs,loss):
            return dict(layout=name,status='verified',model=dict(fs=fs),
                        metrics=dict(loss_W=loss,max_C=loss,copper_W=loss,emi_J=loss))
        records = dict(a=row('A',600,4),b=row('B',400,2),c=row('C',600,3),d=row('D',600,2))
        ledger = {k:dict(parent='A' if k!='A' else None,stack='heavy' if k=='D' else 'thin') for k in 'ABCD'}
        credit,paired = relative(records,ledger,['loss_W'])
        self.assertEqual(paired,{'c':1.})
        self.assertEqual(credit,dict(a=-1.,b=0.,c=1.,d=0.))

    @patch('stream16h.signature',return_value='s')
    def test_finalist_crossover_limits(self,_):
        a = dict(fs=600,L=10,C=22)
        b,c = dict(a,fs=400),dict(a,C=47)
        rec = dict(x=dict(model=a,layout='board',metrics=dict(loss_W=1.)))
        def pick(limit=2,busy=(),attempted=()):
            return finalist(rec,dict(board=1),dict(front=['x'],methods={}),dict(s=[a,b,c]),
                            {digest(m):{} for m in (a,b,c)},['loss_W'],limit,busy,attempted)
        self.assertEqual(pick()[1],b)
        self.assertEqual(pick(attempted={('board',digest(b))})[1],c)
        self.assertIsNone(pick(busy={'board'}))
        self.assertIsNone(pick(limit=1))
        rec['y'] = dict(rec['x'],model=b)
        self.assertIsNone(pick())


class Stream(TestCase):
    def test_slow_first_worker_does_not_block_third_assignment(self):
        from concurrent.futures import ThreadPoolExecutor
        from pathlib import Path
        from random import Random
        from tempfile import TemporaryDirectory
        from threading import Event
        from time import perf_counter
        from stream16h import stream,read
        launched = Event()
        m = dict(fs=400,L=10,C=22)
        def generate(f,p,r,l,a,count,start,*args):
            for i in range(start,start+count):
                yield (str(i),m,{},i,None,'s',1.,False)
        def evaluate(out,task,*args):
            job,strategy,method,protected = task
            k = job[0]
            if k=='0':
                self.assertTrue(launched.wait(5))
            if k=='2':
                launched.set()
            row = dict(layout=k,model=m,intent={},status='verified',
                       metrics=dict(loss_W=1+int(k),max_C=40,copper_W=.5,emi_J=1.))
            return (dict(name=k,stack='s',copper=k,model=m,pour=False),
                    dict(parent=None,strategy=strategy,stack='s',model=digest(m),route_s=1.),{k:row})
        with TemporaryDirectory() as folder, patch('stream16h.ProcessPoolExecutor',ThreadPoolExecutor), \
                patch('stream16h.candidate',evaluate),patch('stream16h.schedule',generate), \
                patch('stream16h.signature',return_value='s'):
            out = Path(folder)
            stream(out,{}, {},{}, {},{}, {},Counter(),['loss_W'],3,2,1,42,[1.],'auto',
                   ['s'],[],{},Random(1),0.,perf_counter(),None)
            self.assertEqual(read(out/'round-0003.json')['front'],['0'])
            timeline = read(out/'timeline.json')
            self.assertEqual(timeline['submitted'],3)
            self.assertEqual(timeline['completed'][0]['name'],'1')
            self.assertFalse(timeline['late'])
