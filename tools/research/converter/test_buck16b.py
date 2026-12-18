# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Kelvin tree isolation, remote error, multistage and variable-load regressions."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch
import numpy as np
import shapely as sh
from study16b import problem
from buck16b import setup,restore,AXES,promote,bind_quotes
from kelvin16b import Feedback,check
from stage15 import SPECS,synthesize,request_spec,operating_cases


class Kelvin(TestCase):
    def test_reference_gain(self):
        op = SimpleNamespace(current_A=2.,output_V=4.,upper_ohm=3000.,lower_ohm=1000.)
        r = np.zeros((3,3))
        self.assertEqual(Feedback(r)(op,.25,1),4.)
        r[0,1] = -.01
        self.assertAlmostEqual(Feedback(r)(op,.25,1),3.92)
        r[1,2],r[2,2] = 2.,1.
        self.assertAlmostEqual(Feedback(r)(op,.25,1),.98*(1+3002/1001))
        r[0,0] = .04
        self.assertAlmostEqual(Feedback(r)(op,.25,1),1+3002/1001)

    def test_extra_contact(self):
        def part(ref,pads):
            return SimpleNamespace(ref=ref,x=0,y=0,side='F',rot=0,
                pads=[SimpleNamespace(number=n,net=net,shape=sh.box(x-.4,y-.4,x+.4,y+.4))
                      for n,net,x,y in pads])
        def line(net,start,end):
            return SimpleNamespace(net=net,width=.2,layer='F.Cu',start=start,end=end)
        b = SimpleNamespace(footprints=[part('J2',[('1','OUT',12,12),('2','GND',12,14)]),
                 part('R1',[('1','OUT',18,12)]),part('R3',[('2','GND',18,14)])],
                 tracks=[line('OUT',(12,12),(18,12)),line('GND',(12,14),(18,14))],vias=[])
        saved = {'J2.'+i:dict(tracks=[(10,y,70,y,0,1,.2)],vias=[]) for i,y in [('1',10),('2',30)]}
        with patch('kelvin16b.load',return_value=b),patch('kelvin16b.saved_fills',return_value=[]), \
             patch('kelvin16b.pad_shape',side_effect=lambda p,l:p.shape), \
             patch('kelvin16b.place_geom',side_effect=lambda g,*args:g):
            self.assertEqual(check(None,True,saved)['J2.1'],6.)
            b.tracks.append(line('OUT',(16,12),(16,10)))
            with self.assertRaisesRegex(ValueError,'shared sense'):
                check(None,True,saved)
            b.tracks.clear()
            with self.assertRaisesRegex(ValueError,'missing sense'):
                check(None,True,saved)

    def test_qualified_options(self):
        with TemporaryDirectory() as t:
            folder,out = Path(t)/'job',Path(t)/'out'
            problem(folder,'original')
            h,models = setup(folder,out)
            self.assertEqual(len(models),5)
            self.assertEqual(h['models'],restore(out)[0]['models'])
            self.assertEqual({m['choice'].clock for m in models.values()},{500,1200})
            for m in models.values():
                self.assertEqual(len({x.current_A for x in m['app']['cases']}),2)
                self.assertEqual(len(m['app']['cases']),5)

            template = bind_quotes(models)
            self.assertEqual(len(template),10)
            with self.assertRaisesRegex(ValueError,'incomplete assembly'):
                bind_quotes(models,template)
            complete = {key:dict.fromkeys(stacks,2.) for key,stacks in template.items()}
            self.assertEqual(bind_quotes(models,complete),template)
            complete[next(iter(template))]['heavy'] = float('nan')
            with self.assertRaisesRegex(ValueError,'incomplete assembly'):
                bind_quotes(models,complete)

    def test_screen(self):
        def row(i):
            return dict(layout=str(i),model='m',status='eligible',
                        metrics={k:(-i if k=='headroom_A' else i) for k in AXES})
        records = {str(i):row(i) for i in range(40)}
        records['x'] = dict(layout='x',status='unresolved')
        result = promote(records,AXES,1)
        self.assertTrue({'0','1','x'}<=set(result['direct']))
        self.assertTrue(result['deferred'])
        self.assertFalse(set(result['direct'])&set(result['deferred']))


class VariableLoads(TestCase):
    def test_supported_stages(self):
        from broad15b import simulate
        from joint16 import pilot
        from package15b import network
        from control15b import parameters
        for spec in SPECS.values():
            lo = spec['vin_V'][0]
            amps = spec['current_out_A']
            req = dict(requirements={k:dict(value=v) for k,v in spec.items()},
                       scenarios={'part':dict(vin_V=lo,power_W=.75*amps*12)})
            m = synthesize(request_spec(req))[0]
            cases = list(operating_cases(m))
            self.assertIn((lo,amps),cases)
            self.assertIn((lo,.75*amps),cases)
            with patch('broad15b.coupled',side_effect=lambda m,*args,**kwargs:dict(actual=m['io'])):
                rows = simulate(m,{},[1.,1.25])
                self.assertEqual(len(rows),2*len(cases))
                self.assertTrue(all(x['actual']==x['current_A'] for x in rows))
            pre = pilot(m)['rows']
            self.assertEqual(len(pre),2*len(cases))
            part = next(x for x in pre if x['current_A']!=amps)
            p = parameters(m,part)
            self.assertAlmostEqual(p[2]*m['vo'],.75*amps)
            self.assertEqual(p[9],network(m)['rc'])
            with self.assertRaises(ValueError):
                synthesize(dict(spec,load_cases=[[lo,0.]]))
