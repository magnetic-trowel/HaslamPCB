# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
from collections import Counter
from types import SimpleNamespace
from unittest import TestCase
import numpy as np

from adaptive16g import archive, rates, utility, crossovers
from branch16g import divider_paths, estimate
from corridor16g import router,reserve, place_clear, shove
from evolve16d import Track
from kit13 import digest


def resistor(a,b):
    return dict(package='0603',value='10000',pins={'1':a,'2':b},
                lands=[[1,-.8,0,.8,.9],[2,.8,0,.8,.9]])


class Clearance(TestCase):
    def test_private_route_context(self):
        import maze10
        original = maze10.mask
        policy = SimpleNamespace(attempt=0,reserve_loads={'power':4.},limit=2.,
                                 route_context=([(20,20,60,20,0,1,.2)],{'power':1,'other':2}))
        self.assertIs(router(SimpleNamespace()),maze10.route)
        run = router(policy)
        self.assertIs(maze10.mask,original)
        self.assertIsNot(run.__globals__['mask'],original)
        obs = np.empty((0,7))
        self.assertEqual(run.__globals__['mask'](obs,2,.2)[2,25,40],2)
        self.assertEqual(original(obs,2,.2)[2,25,40],0)

    def test_reserved_grid_is_one_way_and_reversible(self):
        grid = np.zeros((3,50,100),np.uint8)
        grid[0,20,40] = 2
        policy = SimpleNamespace(attempt=0,reserve_loads={'power':4.},limit=2.)
        def apply(key):
            reserve(grid,[(20,20,60,20,0,1,.2)],{'power':1,'other':2},key,policy)
        apply('power')
        self.assertEqual(grid.sum(),2)
        apply('other')
        self.assertEqual(grid[0,20,40],2)
        self.assertEqual(grid[0,25,40],1)
        self.assertEqual(grid[1,25,40],0)
        self.assertEqual(grid[2,25,40],2)
        grid.fill(0)
        policy.attempt = 1
        apply('other')
        self.assertEqual(grid[2].sum(),0)
        policy.attempt = 2
        grid.fill(0)
        apply('other')
        self.assertFalse(grid.any())

    def test_avoid_projected_link(self):
        p = dict(A=resistor('GND','P'),B=resistor('P','GND'),D=resistor('a','b'))
        pos = dict(A=(15.,20.),B=(30.,20.),D=(22.,20.))
        result = place_clear(p,pos,dict(links=[('A.2','B.1',5.)]),2.)
        self.assertEqual(result['A'],pos['A'])
        self.assertEqual(result['B'],pos['B'])
        self.assertNotEqual(result['D'][1],20.)

    def test_reopen_via_and_preserve_protection(self):
        t = Track((20.,20.),(30.,20.),0,'supply',.2)
        old = (25.,20.6)
        via = (*old,'aux')
        ts = [t,Track(old,(25.,25.),0,'aux',.2),Track(old,(26.,26.),1,'aux',.2)]
        ctx = dict(amps={t:2.},calls=Counter())
        def attempt(protected):
            return shove({},{},{},ts,[via],None,ctx,2.,protected)
        for net in ('supply','aux'):
            self.assertEqual(attempt([net])[2],[via])
        _,new,drills,_,_ = attempt([])
        self.assertGreater(drills[0][1],old[1])
        self.assertEqual(new[1].a,new[2].a)
        self.assertEqual(new[1].a,drills[0][:2])
        self.assertGreater(ctx['calls']['opened_mm'],1.)

    def test_passive_and_both_tails_move_together(self):
        t = Track((20.,20.),(30.,20.),0,'supply',.2)
        p = dict(D=resistor('a','b'))
        pos = dict(D=(25.,20.8))
        ts = [t,Track((24.2,20.8),(24.2,26.),0,'a',.2),
              Track((25.8,20.8),(25.8,26.),0,'b',.2)]
        ctx = dict(amps={t:2.},calls=Counter())
        placed,new,_,_,moved = shove(p,pos,{},ts,[],None,ctx,2.,[])
        self.assertEqual(moved,['D'])
        self.assertGreater(placed['D'][1],20.8)
        for u in new[1:]:
            self.assertEqual(u.a[1],placed['D'][1])
        self.assertEqual(ctx['calls']['pad_shoves'],1)


class Evidence(TestCase):
    def test_only_divider_bridges_carry_dc(self):
        p = dict(R1=resistor('VIN','EN'),R2=resistor('EN','GND'))
        pos = dict(R1=(20.,20.),R2=(30.,20.))
        ts = [Track((20.8,20.),(29.2,20.),0,'EN',.2),
              Track((24.,20.),(24.,24.),0,'EN',.2)]
        def dc():
            return divider_paths(p,pos,{},ts,[],dict(lines=[5.,10.]))
        self.assertEqual(dc(),{0:.0005})
        ts.append(ts[0])
        self.assertEqual(dc(),{})

    def test_partial_midpoint_gap_and_unknown_signal(self):
        # One square mesh spanning 0..1 mm on a 3 mm route. Only two
        # end-near cuts see the full width, with a known 2 A integral.
        obj = SimpleNamespace
        mesh = obj(xyz=np.array([[[0,0,1],[1,0,1],[0,1,1]],[[1,0,1],[1,1,1],[0,1,1]]])*.001,
                   sheet=np.full(2,.001),thickness=np.full(2,35e-6),nets=['P']*2)
        coef = np.zeros((2,6,5))
        coef[:,0,0] = 2000*np.sqrt(.001*.5e-6)
        f = dict(domain=obj(mesh=mesh,top=1.),sources=obj(factors=coef,volume=mesh.thickness*.5e-6))
        t = Track((0,.5),(3,.5),0,'P',1.)
        r = dict(intent=dict(loads={'P':4.}),pos={},model={})
        v = estimate([t,t._replace(net='BOOT')],f,[dict(port_moment=np.eye(5))],{},r,[])
        self.assertAlmostEqual(v['section_A'][0],2.)
        self.assertIsNone(v['section_A'][1])
        self.assertEqual(v['section_coverage']['midpoint'],0)
        self.assertEqual(v['section_coverage']['multiple'],1)

    def test_method_front_does_not_publish_dominated_points(self):
        m,n = dict(C=1),dict(C=2)
        def trial(layout,model,x):
            return dict(layout=layout,model=model,status='verified',trial_s=.1,
                        metrics=dict(loss_W=x,max_C=x,copper_W=x,emi_J=x))
        records = dict(a=trial('a',m,3),b=trial('b',m,2),c=trial('b',n,1))
        ledger = dict(a=dict(strategy='fresh',model=digest(m),seconds=1.),
                      b=dict(strategy='shove',mutation=dict(method='shove'),parent='a',model=digest(m),seconds=2.))
        axes = ('loss_W',)
        bank = archive(records,ledger,axes)
        self.assertEqual(bank['front'],['c'])
        self.assertEqual(bank['methods']['fresh'],['a'])
        self.assertEqual(bank['methods']['electrical'],['c'])
        counts,seconds,credit = rates(records,ledger,axes,bank)
        self.assertAlmostEqual(sum(seconds.values()),3.)
        self.assertEqual(credit['shove'],1.)
        self.assertGreater(utility('electrical',counts,seconds,credit),utility('fresh',counts,seconds,credit))
        other = dict(C=3)
        ordered,take = crossovers([m,other,n],records,ledger,bank,axes,3,Counter(),
                                  {digest(x):{} for x in [m,n,other]})
        self.assertEqual(ordered[1],n)
        self.assertGreater(take,1)
