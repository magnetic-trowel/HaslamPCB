# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
from heapq import heappush,heappop
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

import numpy as np
from queue12e import PLANE,W,workspace,search
from maze10 import mask,launch_site
from place10 import legal_sites
from fab11 import Fabricated,Process


def reference(grid,tree,start,via,bend,bounds):
    """Unbucketed tuple-heap control, with sparse labels."""
    xmin,ymin,xmax,ymax = bounds
    dist,prev = {start:0},{}
    queue = [(0,0,start)]
    while queue:
        _,cost,p = heappop(queue)
        if cost!=dist[p]:
            continue
        if tree[p]:
            result = [p]
            while p!=start:
                p = prev[p]
                result.append(p)
            return result
        z,pixel = divmod(p,PLANE)
        y,x = divmod(pixel,W)
        for dx,dy in ((1,0),(-1,0),(0,1),(0,-1),(0,0)):
            a,b = x+dx,y+dy
            if not (0<=a<W and 0<=b<481):
                continue
            if dx or dy:
                q = p+dx+dy*W
                if grid[z,b,a]==2:
                    continue
                step = 10+8*int(grid[z,b,a])+z
                if p in prev and p-prev[p]!=q-p:
                    step += bend
            else:
                if grid[2,y,x]:
                    continue
                q,step = p+(1-2*z)*PLANE,via
            g = cost+step
            if g<dist.get(q,2**30):
                dist[q],prev[q] = g,p
                h = max(0,xmin-a,a-xmax)+max(0,ymin-b,b-ymax)
                heappush(queue,(g+10*h,g,q))
    return []


class Geometry(TestCase):
    def test_queue(self):
        rng = np.random.default_rng(134)
        labels = workspace()
        grid = np.full((3,481,W),2,np.uint8)
        tree = np.zeros(2*PLANE,bool)
        for i in range(1,101):
            grid[:,:19,:22] = rng.choice([0,1,2],(3,19,22),p=(.61,.11,.28))
            tree[:] = False
            goal = W*18+21
            tree[goal] = True
            if i%2:
                tree[goal-W-1+PLANE] = True
            bounds = (21-i%2,18-i%2,21,18)
            args = grid,tree,0,180+i,20+i%27,bounds
            self.assertEqual(search(*args,i,*labels),reference(*args))

    def test_large_wave(self):
        grid = np.zeros((3,481,W),np.uint8)
        tree = np.zeros(2*PLANE,bool)
        tree[100*W+100] = True
        args = grid,tree,0,260,30,(100,100,100,100)
        self.assertEqual(search(*args,1,*workspace()),reference(*args))

    def test_local_launch(self):
        rng = np.random.default_rng(532)
        for i in range(80):
            x,y = rng.integers(0,30,2)
            rows = [(a,b,a+3,b+4,*rng.integers(0,3,3)) for a,b in rng.uniform(-5,40,(12,2))]
            obstacles = np.array(rows,float)
            direction = 1 if i%2 else -1
            grid = mask(obstacles,1,.2)
            def full():
                for dx,dy in [(direction,0),(0,1),(0,-1)]:
                    for k in range(1,18):
                        u,v = x+k*dx,y+k*dy
                        if min(u,v)<0 or grid[0,v,u]==2:
                            break
                        if not grid[2,v,u]:
                            return u,v
                return -1,-1
            self.assertEqual(launch_site(obstacles,1,x,y,direction),full())

    def test_sites(self):
        boxes = np.array([[13.,13.,1.,1.],[34.1,20.,2.4,3.5],[65.,46.,4.,5.]])
        candidates = [(x,y) for y in np.arange(12,59,.5) for x in np.arange(12,69,.5)
                      if 14<=x<=66 and 16<=y<=57 and
                      all(abs(x-u)>=a or abs(y-v)>=b for u,v,a,b in boxes)]
        np.testing.assert_array_equal(legal_sites(3.,2.,16.,boxes),candidates)

    def test_stale_snapshot(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'test.kicad_pcb'
            path.write_text('changed')
            with self.assertRaisesRegex(ValueError,'stale copper'):
                Fabricated(path,None,Process(),snapshot=dict(sha='wrong'))


    def test_saved_order(self):
        from fresh12 import synthesize,build,place,recover,render,scenarios
        from fab11 import shape_board,load
        parts = build(synthesize('integrated',5))
        pos = place(parts,1124500)
        lines = recover(parts,pos,1124500,.75,[])
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'test.kicad_pcb'
            path.write_text(render(parts,pos,'thin',*lines))
            board = load(path)
            board.footprints.reverse()
            board.tracks.reverse()
            board.vias.reverse()
            for process,_ in scenarios():
                a = shape_board(path,process)
                b = shape_board(path,process,board=board)
                self.assertEqual(list(a[1].items()),list(b[1].items()))
                self.assertEqual(list(a[2].items()),list(b[2].items()))
                self.assertEqual(a[3],b[3])
