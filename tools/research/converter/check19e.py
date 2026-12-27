# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Run from the prepared Linux benchmark workspace."""
from pathlib import Path
import json
import tempfile
from types import SimpleNamespace
import shapely as sh
from haslam.stage.spread import proposals
import unittest
from copy import deepcopy
from haslam.stage.clusters import discover,cluster,fixed_boxes
from haslam.stage.portfolio import Portfolio
from field19d import load
from hosts19e import sample
from regress19e import summarize,regress
from report19e import replay


class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.board=load(Path('designs/east/out/east.kicad_pcb'))

    def test_renumbered(self):
        b=deepcopy(self.board)
        for i,f in enumerate(b.footprints):
            f.ref=f.ref[0]+str(500+i)
        self.assertEqual(len(discover(b)),3)
        b.footprints.reverse()
        self.assertEqual(len(discover(b)),3)

    def test_ambiguous_pair(self):
        b=deepcopy(self.board)
        diode=deepcopy(next(f for f in b.footprints if f.ref=='D1'))
        diode.ref='D99'
        b.footprints.append(diode)
        self.assertEqual({c.connector for c in discover(b)},{'J3','J4'})

    def test_locked(self):
        b=deepcopy(self.board)
        fp={f.ref:f for f in b.footprints}
        ch=discover(b)[0]
        poses,rects,cost=cluster(fp,ch,(40,20),(0,0,88,56),fixed_boxes(b))
        self.assertEqual(len(poses),4)
        self.assertGreater(cost,0)
        for j,(a,bottom,c,d) in enumerate(rects):
            for l,t,r,u in rects[:j]:
                self.assertTrue(a>=r or c<=l or bottom>=u or d<=t)
        fp[ch.switch].locked=True
        self.assertIsNone(cluster(fp,ch,(40,20),(0,0,88,56),rects))

    def test_corpus(self):
        hosts=[sample('east',713,i) for i in range(5,209)]
        self.assertEqual(len({json.dumps(h['poses']) for h in hosts}),204)
        for h in hosts:
            self.assertLess(sum(h['amps'][1:]),3)
            for x,y,r in h['poses'].values():
                self.assertTrue(1.77<x<h['width']-1.77 and 1.77<y<h['height']-4.32)

    def test_asymmetric(self):
        board=deepcopy(self.board)
        board.footprints=[]
        def stroke(net,y):
            return SimpleNamespace(start=(10,y),end=(24,y),layer='F.Cu',width=.3,mid=None,net=net)
        board.tracks=[stroke('OUT1',10),stroke('VIN',10.65)]
        board.tracks[1].start=(5,10.65)
        board.tracks[1].end=(30,10.65)
        board.vias=[SimpleNamespace(x=30,y=20,size=.6,drill=.3,net='OUT1')]
        sheets={'OUT1':{l:[sh.box(25,15,35,25)] for l in board.stackup.copper}}
        result=proposals(board,sheets,['OUT1'],{'OUT1':1.5})
        self.assertEqual(len(result['vias']),1)
        self.assertEqual(len(result['zones']),1)
        p=sh.Polygon(result['zones'][0]['outline'],result['zones'][0]['holes'])
        self.assertLess(p.bounds[1],9)
        cross=p.intersection(sh.LineString([(17,8),(17,12)]))
        self.assertLessEqual(cross.bounds[3],10.3)
        self.assertGreaterEqual(p.distance(sh.LineString([(10,10.65),(24,10.65)])),.35)
        self.assertFalse(proposals(board,{},['OUT1'],{'OUT1':1.5})['vias'])

    def test_budget(self):
        trial=dict(errors=[],open=0,parity=0,solves=[dict(total_W=.3,peak_C=50,ground_V=.1,flyback_W=.03)])
        p=Portfolio(250)
        p.admit('joint',trial,190)
        self.assertEqual(p.hybrid_action(dict(spread=40)),'spread')
        self.assertFalse(p.admit('spread',trial,65))
        self.assertEqual(p.summary()['lowest_loss'],'joint')
        p=Portfolio(540)
        p.admit('joint',dict(trial,open=1),190)
        self.assertEqual(p.hybrid_action(dict(spread=40,rigid=180)),'rigid')
        trial.update(cost=dict(work=190),fine=deepcopy(trial))
        rows={'e':trial,'ep':dict(trial,cost=dict(work=120))}
        self.assertEqual(len(replay(rows,'e',300)['fine']),1)

    def test_regressions(self):
        with tempfile.TemporaryDirectory() as t:
            p,q=Path(t)/'a',Path(t)/'b'
            d=dict(index=1,seed=2,fixture={},policies={k:dict(cpu_s=.1,access_W=.01) for k in 'cde'})
            p.write_text(json.dumps(d))
            self.assertEqual(regress(p,p),[])
            self.assertEqual(summarize(p,.05)['arms']['e']['feasible'],0)
            del d['policies']['e']['access_W']
            q.write_text(json.dumps(d))
            self.assertEqual(len(regress(p,q)),1)
            q.write_text(json.dumps(d)+'\n'+json.dumps(d))
            with self.assertRaises(ValueError):
                summarize(q,.05)


if __name__=='__main__':
    unittest.main()
