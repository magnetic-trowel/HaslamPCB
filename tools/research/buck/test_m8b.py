# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

from importlib.util import find_spec
import os
import shutil
from unittest import TestCase,skipUnless
import numpy as np

available = find_spec('scipy') and find_spec('numba')
if available:
    from volume8 import modes,capacitance
    from qualify8 import loaded,sweep,bars,buck,GRANT,BAND,error


@skipUnless(available,'requires field dependencies')
class FieldChecks(TestCase):
    def test_layered_axis(self):
        # Independent 1D series resistances for a point source at each node.
        x = np.array([0.,.1,.2,.23,.7,1.])
        eps = np.array([4.2,4.2,1.,1.,1.])
        r = np.r_[0.,np.cumsum(np.diff(x)/eps)]
        for odd in (False,True):
            vals,b = modes(x,odd,eps)
            expected = r[-1]-np.maximum.outer(r,r)
            if odd:
                expected *= np.minimum.outer(r,r)/r[-1]
            np.testing.assert_allclose((b/vals) @ b.T,expected,atol=1e-12)

    def test_symmetry(self):
        a,b,c = [capacitance(k,5) for k in ('lateral','broadside','slab')]
        for m in (a,b,c):
            np.testing.assert_allclose(m,m[::-1,::-1])
            self.assertGreater(m[0,0],-m[0,1])
            self.assertLess(m[0,1],0)
        self.assertLess(c[0,1],b[0,1])
        self.assertLess(b[0,1],a[0,1])

    def test_signed_pickup(self):
        z = np.array([[[2.,-.5],[-.5,1.]]])
        np.testing.assert_allclose(loaded(z,1.),[[1.875,-.25]])
        with self.assertRaises(ValueError):
            error(z,z*0)

    @skipUnless(shutil.which(os.environ.get('NGSPICE','ngspice')),'requires ngspice')
    def test_ac(self):
        model = bars(*buck(),10,5,band=BAND,grant=GRANT).ports.compact(10)
        z = model.impedance(np.geomspace(1e4,1e9,101))
        np.testing.assert_allclose(sweep(model,5.),loaded(z,5.),rtol=1e-7)
