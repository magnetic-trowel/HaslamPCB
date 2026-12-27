# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Current density units, placement feedback and deterministic export selection."""
from random import Random
from types import SimpleNamespace
from unittest import TestCase
import numpy as np
from density15d import distribution,plan,weights
from board15 import place
from place10 import BODY
from stage15 import synthesize,SPECS
from package15b import parts,BODIES
from winners15d import extrema


class Density(TestCase):
    def test_volume_loss(self):
        # A 1 mm^2 triangle carrying 50 A/mm^2 on two different foils.
        foil = np.array([18.,70.])*1.e-6
        xyz = np.array([[[0,0,0],[.002,0,0],[0,.001,0]]]*2)
        mesh = SimpleNamespace(xyz=xyz,thickness=foil,nets=['A','B'],sheet=1.72e-8/foil)
        power = (50.e6)**2*1.72e-8*1.25*foil*1e-6
        info = distribution(dict(hot=(100.,power,1.25,8.,1.25),domain=SimpleNamespace(mesh=mesh)))
        for value in info['nets'].values():
            self.assertAlmostEqual(value['j50'],50.)
            np.testing.assert_allclose(value['center_mm'],[2/3,1/3,0.])
        self.assertAlmostEqual(sum(r['watts'] for r in info['nets'].values()),sum(power))

    def test_feedback_changes_placement(self):
        BODY.update(BODIES)
        m = synthesize(SPECS['crossing'])[0]
        p = parts(m)
        original = weights(m,p,None)
        parent = dict(stack='standard',density=dict(nets=dict(SW=dict(j50=80,watts=.5))))
        updated = weights(m,p,parent)
        self.assertGreater(updated['SW'],original['SW'])
        self.assertEqual(updated['VIN'],original['VIN'])
        self.assertAlmostEqual(sum(updated.values()),2*sum(original.values()))
        moved = 0
        for seed in range(12):
            fixed,sites,hub = plan(m,p,Random(seed),None,original)
            other,_,_ = plan(m,p,Random(seed),None,updated)
            moved += fixed['L1']!=other['L1']
            self.assertIn(hub,sites)
            self.assertEqual(len({y for x,y in sites.values()}),1)
            result = place(p,seed,anchors_mm=fixed)
            for ref in fixed:
                if ref!='U1':
                    np.testing.assert_allclose(fixed[ref],result[ref])
        self.assertGreater(moved,0)

    def test_extrema(self):
        a,b = dict(efficiency=.9,max_C=80.),dict(efficiency=.91,max_C=90.)
        self.assertEqual(extrema(dict(a=a,b=b)),dict(efficiency='b',thermal='a'))
        self.assertEqual(extrema(dict(b=a,a=a)),dict(efficiency='a',thermal='a'))
        with self.assertRaises(ValueError):
            extrema({})

    def test_transition_is_diagnostic_only(self):
        from unittest.mock import patch
        from broad15b import coupled
        from pipeline15b import diagnostics
        def oscillate(model,field,vin,stress,direct,*,crossing_only):
            boost = not crossing_only and model['switch_factor']>1.1
            temp = 30. if boost else 90.
            return dict(mode='boost' if boost else 'crossing',foil_C=temp,
                        temperature_C=dict(L1=temp,U1=temp),vin=vin,stress=stress)
        m = synthesize(SPECS['crossing'])[0]
        f = dict(R=np.eye(5),heat=np.ones(1))
        with patch('broad15b.operating',side_effect=oscillate):
            with self.assertRaises(ArithmeticError):
                coupled(m,f,12.,1.)
            row = coupled(m,f,12.,1.,retry_transition=True)
        self.assertEqual(row['mode'],'crossing')
        self.assertTrue(row['transition_unresolved'])
        with patch('control15b.loop',return_value=dict(positive_margin=True,crossovers_Hz=[1.],phase_deg=[60.])), \
             patch('control15b.startup',return_value=dict(rise90_s=.01,peak_A=1.,peak_V=12.,final_V=12.)):
            self.assertIn('unresolved switching mode at thermal equilibrium',diagnostics(m,[row])['flags'])
