# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Circuit identity, commutation, geometry, budget and selection contracts."""
from unittest import TestCase
from pathlib import Path
from tempfile import TemporaryDirectory
from joint16 import (DEFAULT,alternatives,dominates,prepare,schedule,signature,
                     pilot,search,SPECS,vector,digest)
from stage15 import synthesize
from package15b import BODIES,parts,terminals
from pour10 import terminal_layout
from place10 import BODY


class Joint(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.models = [dict(m,package_model=True) for m in synthesize(dict(SPECS['boost'],topology='auto'))]
        cls.pilots = {}
        cls.families = prepare(cls.models,cls.pilots)

    def test_physical_identity(self):
        self.assertEqual(len(self.families),3)
        for group in self.families.values():
            self.assertGreater(len(group),1)
            self.assertEqual(len({signature(m) for m in group}),1)
            self.assertGreater(len({digest(m) for m in group}),1)
        self.assertEqual(sum(x['status']=='incompatible' for x in self.pilots.values()),4)

    def test_drives(self):
        for group in self.families.values():
            m = group[0]
            d = self.pilots[digest(m)]['intent']
            self.assertEqual(d['jump_A'][:3],[0.,0.,0.])
            self.assertGreater(d['jump_A'][3],0.)
            self.assertGreater(d['loads']['GND'],d['loads']['OUT'])
        crossing = pilot(synthesize(SPECS['crossing'])[0])['intent']
        self.assertTrue(all(x>0 for x in crossing['jump_A'][2:4]))

    def test_opaque_refs(self):
        BODY.update(BODIES)
        m = self.models[0]
        p = parts(m)
        names = {k:'X'+str(i) for i,k in enumerate(p)}
        def rename(pin):
            k,j = pin.split('.')
            return names[k]+'.'+j
        links = [(rename(a),rename(b),w) for a,b,w in pilot(m)['intent']['links']]
        pos = terminal_layout({names[k]:v for k,v in p.items()},12,links,
                              [[rename(x) for x in g] for g in terminals(m['kind'])],
                              names['U1'],[names['J1'],names['J2']])
        self.assertEqual(set(pos),set(names.values()))
        self.assertLess(pos[names['J1']][0],pos[names['J2']][0])

    def test_auto_and_explicit_ground_policy(self):
        four = {k:v for k,v in self.families.items() if v[0]['kind']=='four'}
        self.assertEqual(len(four),1)
        def pours(mode):
            jobs = schedule(four,self.pilots,{},{},DEFAULT,6,0,8,[1.],mode,['heavy'])
            return [j[-1] for j in jobs]
        self.assertEqual(sum(pours('auto')),4)
        self.assertTrue(all(pours('on')))
        self.assertFalse(any(pours('off')))

    def test_recombination(self):
        def jobs(records,layouts):
            return list(schedule(self.families,self.pilots,records,layouts,DEFAULT,6,6,8,[1.],'auto',['heavy']))
        first = jobs({}, {})
        self.assertEqual(len({j[1]['kind'] for j in first}),3)
        name,m,demand = first[0][:3]
        record = dict(layout=name,model=m,intent=demand,status='verified',metrics=dict.fromkeys(DEFAULT,1.))
        base = dict(name=name,model=m,stack='heavy',pour=True)
        second = jobs({'circuit-a':record,'circuit-b':record},{name:base})
        self.assertEqual(second[0][4],base)
        self.assertEqual(signature(second[0][1]),signature(m))

    def test_exact_bound_direction_and_ties(self):
        axes = ('efficiency','max_C','headroom_A')
        v = dict(efficiency=.94,max_C=75.,headroom_A=.2)
        known = {'a':vector(v,axes)}
        self.assertIsNone(dominates(known,v,axes))
        self.assertIsNone(dominates(known,dict(v,max_C=80.,headroom_A=.3),axes))
        self.assertEqual(dominates(known,dict(v,efficiency=.93),axes),'a')
        with self.assertRaises(ValueError):
            vector(dict(v,max_C=float('nan')),axes)

    def test_output(self):
        result = dict(front=['a','b'],ranked=['a','b','c'],axes=['loss_W'],
                      records={k:dict(metrics=dict(loss_W=i)) for i,k in enumerate('abc')})
        self.assertEqual(len(alternatives(result)),1)
        self.assertEqual(len(alternatives(result,'front')),2)
        self.assertEqual(alternatives(result,'all')[-1]['delta']['loss_W'],2)
        with self.assertRaises(ValueError):
            alternatives(result,0)

    def test_missing_evidence(self):
        with TemporaryDirectory() as d:
            with self.assertRaisesRegex(ValueError,'quote'):
                search(SPECS['boost'],Path(d)/'out',axes=('cost',))
            with self.assertRaisesRegex(ValueError,'objective'):
                search(SPECS['boost'],Path(d)/'out',axes=('unmodeled',))
