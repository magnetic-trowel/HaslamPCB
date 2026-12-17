# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from audit12 import frontiers
from design12 import design,CONTROLLERS
from fresh12 import synthesize,scenarios,options
from run12 import prepare,read,write,digest


class Fresh(unittest.TestCase):
    def setUp(self):
        self.request = read(Path(__file__).with_name('intent12.json'))

    def test_validation_before_routing(self):
        with TemporaryDirectory() as directory:
            out = Path(directory)/'run'
            self.request['required']['other'] = 'needs four layers'
            self.assertEqual(design(self.request,fresh=out)['status'],'unsupported')
            self.assertFalse(out.exists())
            with self.assertRaises(ValueError):
                design(self.request,fresh=out,run=out)

    def test_domain(self):
        choices = [synthesize('discrete',i) for i in range(40)]
        self.assertEqual({(q.inputs,q.outputs) for q in choices},
                         {(i,o) for i in (2,4) for o in (2,3,4)})
        self.assertTrue(all(len(options(q))==6 for q in choices))
        self.assertEqual(len(options(synthesize('integrated',0))),1)
        self.assertEqual(sum(len(c) for _,c in scenarios()),10)

    def test_no_overwrite(self):
        with TemporaryDirectory() as directory:
            with self.assertRaises(FileExistsError):
                design(self.request,fresh=directory)

    def test_stale_run(self):
        with TemporaryDirectory() as directory:
            out = Path(directory)
            write(out/'manifest.json',dict(schema='haslam.fresh-buck/1',solver='old'))
            with self.assertRaisesRegex(ValueError,'stale'):
                prepare(out,None,False)

    def test_audit_detects_reversal(self):
        def entry(x):
            return dict(metrics=dict(loss_W=x,ripple_V=.01,max_C=60,headroom_A=.5),reasons=[])
        a = frontiers({'x':entry(1),'y':entry(2)},{'x':entry(3),'y':entry(2)})
        self.assertEqual(a['thermal']['missed'],['y'])
        self.assertEqual(a['thermal']['extra'],['x'])
        self.assertEqual(a['loop']['reference'],[])

    @unittest.skipUnless(os.environ.get('HASLAM_M12_RUN'),'requires generated M12 run')
    def test_real_handoff(self):
        out = Path(os.environ['HASLAM_M12_RUN'])
        a = read(out/'audit.json')
        self.request['alternatives'] = 'all'
        r = design(self.request,run=out,detail=True)
        self.assertFalse(r['release'])
        self.assertEqual(r['candidate'],a['picks']['direct']['balanced'])
        self.assertEqual(r['front_size'],len(a['views']['thermal']['reference']))
        self.assertEqual(len(r['layouts']['alternatives']),r['layouts']['eligible']-1)
        for stage,controller in CONTROLLERS.items():
            self.request['required']['controller'] = controller
            r = design(self.request,run=out)
            folder = out/r['package']['folder']
            self.assertEqual(digest(folder/'board.kicad_pcb'),r['package']['board_sha256'])
            circuit = read(folder/'circuit.json')
            self.assertEqual(circuit['parts']['U1']['mpn'],controller)
            if stage=='discrete':
                series,shunt = r['candidate'].split('-')[-3:-1]
                self.assertEqual(circuit['parts']['R4']['ohm'],int(series))
                self.assertAlmostEqual(circuit['parts']['C10']['F']*1e12,int(shunt))
