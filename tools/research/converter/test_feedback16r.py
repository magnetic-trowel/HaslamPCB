# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Geometry, scheduler, interface and thermal transfer regressions."""
import unittest
import numpy as np
import scipy.sparse as sp
from scipy.sparse.linalg import splu
from types import SimpleNamespace
import shapely as sh
from kit13 import digest
from study16r import manifest
from attach16r import prepare,verify_pose,recommend
from clearance16r import Fitter,shifts,obstruct,target
from boundary16q import fit
from feedback16r import Contact,Network


class Host(unittest.TestCase):
    def setUp(self):
        self.sites,self.hosts = prepare(dict(hosts=[dict(anchors={'J1':[15,30],'J2':[65,30]},
             free_mm=[[11,12],[69,12],[69,48],[11,48]],sensitive_mm=[[20,30],[60,30]],
             tolerance_mm=4.,clearance_mm=.15)]))
        self.site,self.host = self.sites[0],self.hosts[0]

    def test_translation(self):
        pads = {k+'.'+str(i):sh.Point(x+dx,y) for k,(x,y) in self.site['anchors'].items()
                for i,dx in enumerate((-1.7,1.7),1)}
        env = dict(ports=pads,occupied=sh.box(12,29,68,31),switch=sh.Point(40,30))
        self.assertIsNone(fit(env,self.site,self.host))
        choice = Fitter(env).fit(self.site,self.host)
        self.assertIsNotNone(choice)
        verify_pose(env,self.site,self.host,choice[2])
        self.assertIsNone(Fitter(env).fit(self.site,dict(self.host,tolerance_mm=.1)))
        with self.assertRaises(ValueError):
            verify_pose(env,self.site,self.host,dict(angle_deg=0,offset_mm=[0,0]))

    def test_masks(self):
        obstacles = []
        obstruct(target(self.site,self.host))(None,None,None,None,obstacles)
        self.assertTrue(any(x<290<u and y<=190<=v and l==2 and k<0
                            for x,y,u,v,l,k,n in obstacles))

    def test_request(self):
        self.assertEqual(self.host['foil_um'],35)
        self.assertEqual(recommend(dict(A=[1,3],B=[2,2],C=[3,1])),'B')
        with self.assertRaises(ValueError):
            prepare(dict(hosts=[dict(foo=4)]))

    def test_workloads(self):
        jobs = manifest()
        seen = set()
        for name,j in jobs.items():
            if j['arm']=='regrow':
                baseline = jobs[name.replace('regrow','modules')]
                for k in ('sites','hosts','options','spec'):
                    self.assertEqual(j[k],baseline[k])
                seen.update(map(digest,j['hosts']))
        self.assertEqual(len(seen),240)

    def test_feedback(self):
        xy = np.array([[13.3,30],[16.7,30],[63.3,30],[66.7,30]])
        K = sp.diags(np.linspace(.01,.04,10),format='csc')
        obj = SimpleNamespace(K=K,factor=splu(K),shape=(2,4),tri=SimpleNamespace(points=xy))
        contact = Contact(obj,xy)
        a,b = [Network(contact,self.host,xy,direct) for direct in (False,True)]
        np.testing.assert_allclose(a.R,b.R,atol=1e-13)
        self.assertGreater(abs(a.R[0,1]),0)
        for m in (np.eye(2),np.array([[4.,1.],[1.,1.]])):
            x,y = [z.solve(np.arange(8)*.04,[.12,.23],m) for z in (a,b)]
            for u,v in zip(x,y):
                np.testing.assert_allclose(u,v,atol=1e-10)
            self.assertGreater(x[-1],0)


    def test_optional_probe(self):
        sites,hosts = prepare(dict(hosts=[dict(anchors={'J1':[15,30],'J2':[65,30]},
                    free_mm=[[11,12],[69,12],[69,48],[11,48]])]))
        self.assertIsNone(hosts[0]['sensitive_mm'])
        self.assertFalse(target(sites[0],hosts[0])['keepouts_mm'])

    def test_regeneration_and_offset_are_distinct(self):
        from regrow16r import Regrow
        from unittest.mock import patch
        from module16q import Modules
        with patch.object(Modules,'select',return_value=(None,dict(site=0,action='start'))):
            policy = Regrow.__new__(Regrow)
            policy.sites,policy.next_cell = self.sites,(0,'heavy',True)
            _,info = policy.select({}, {},{},[],[],set(),set(),False,False)
            self.assertEqual(info['target'],0)
            self.assertEqual(info['reason'],'regenerate')
        from shift16j import open_side
        from evolve16d import Track
        from collections import Counter
        t = Track((20.,25.),(29.,25.),0,'VIN',.2)
        obs = [(sh.box(19.,23.,30.,24.6),0,'FB',0.)]
        work = Counter()
        moved = open_side([t],obs,2.4,{'VIN':1.},(),work,{t:1.})
        self.assertEqual(work['offsets'],1)
        self.assertGreater(moved[1].width,t.width)
        self.assertNotEqual(moved[1].a[1],t.a[1])
        self.assertEqual(open_side([t],obs,2.4,{'VIN':1.},['VIN'],Counter(),{}),[t])
