# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

from unittest import TestCase
import numpy as np
from field2 import geometry,_volume_self
from kernel12d import magnetic
from mesh2 import Mesh
from refine18h import FastMesh
from project18h import diagonal,project
from audit18h import frontier,compare


class Projection(TestCase):
    def setUp(self):
        # Horizontal faces, a three-way folded seam, and a remote island.
        a,b,c,d,e,f,g,h = np.array([[0,0,0],[1,0,0],[.3,.2,0],[.6,-1,0],
                                    [.5,0,-1],[8,0,1],[8,1,1],[8.2,.9,1]])*.001
        xyz = np.array([[a,b,c],[b,a,d],[a,b,e],[f,g,h]])
        args = xyz,np.ones(4),np.array([35,35,20,70])*1e-6,(),(-1,)*4,('A',)*4
        self.mesh = Mesh(*args)
        self.fast = FastMesh(*args)

    def test_quadrature(self):
        m = self.mesh
        geo = geometry(m)
        np.testing.assert_allclose(diagonal(m.xyz,geo[1],m.thickness),_volume_self(m,geo),rtol=1e-12)
        rng = np.random.default_rng(1234)
        w = rng.normal(size=(4,3,5))
        w[2] = 0
        div = rng.normal(size=(4,5))
        div[2] = 0
        var = rng.random(4)
        G = magnetic(m)
        exact = sum(x.T@G@x for x in w.transpose(1,0,2))
        exact += div.T @ np.diag(G.diagonal()*var)@div
        for block in (1,2,3,256):
            np.testing.assert_allclose(project(m,w,div,var,block),exact*1e-7,rtol=2e-13,atol=1e-17)

    def test_conforming(self):
        for marked,projected in (([0],True),([0,1,2],False),([3],False)):
            a,b = [m.refine(marked,longest=True,project=projected) for m in (self.mesh,self.fast)]
            for k in ('xyz','pads','nets','sheet','thickness'):
                np.testing.assert_array_equal(getattr(a,k),getattr(b,k))
        rng = np.random.default_rng(730)
        a,b = self.mesh,self.fast
        for _ in range(7):
            marked = np.flatnonzero(rng.random(len(a.xyz))<.55)
            if len(marked):
                a,b = [m.refine(marked,longest=True) for m in (a,b)]
                np.testing.assert_array_equal(a.xyz,b.xyz)

    def test_oracle(self):
        x = np.array([[1.,2.],[2.,1.],[2.,2.],[1.,2.]])
        self.assertEqual(frontier('abcd',x),set('abd'))
        report = compare(x,-x)['loss_W']
        self.assertEqual(report['reversals'],4)
        self.assertEqual(report['ties'],2)

    def test_equal_initial_values(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from unittest.mock import patch
        from audit18f import export,file_hash
        def devices(a,d):
            return {k:dict(value=d[k],lands=[],pins={}) for k in ('C1','C2')}
        with TemporaryDirectory() as temp,patch('audit18f.inspect'):
            base = Path(temp)
            src = base/'source.kicad_pcb'
            text = '(footprint "P" (property "Reference" "C1") (property "Value" "10u"))'
            src.write_text(text+text.replace('C1','C2'))
            b = dict(board=src.name,layout=dict(sha=file_hash(src)),template=dict(C1='10u',C2='10u'))
            path = base/'out.kicad_pcb'
            export(base,path,b,dict(part='ST1PS01DJR',C1='10u',C2='22u'),devices)
            self.assertEqual(path.read_text(),text+text.replace('C1','C2').replace('10u','22u'))
