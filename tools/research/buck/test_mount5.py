# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""PCB port geometry, independent controls and reviewed bank integration."""
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase,skipUnless
import numpy as np

available = find_spec('numba') and find_spec('haslam')
if available:
    from mount5 import PCB,PORTS,Mounted,extract,geometry
    from qualify_mount5 import direct,terminals
    from test_banks5 import approved,mock_review
    from banks5 import example
    from diffusion import gaussian
    from fast_gauss5 import integrate


@skipUnless(available,'requires research dependencies')
class MountTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mounts = tuple(extract(PCB,*p) for p in PORTS)

    def test_field(self):
        for m in self.mounts:
            direct(m)
        a,b = self.mounts
        self.assertAlmostEqual(a.ports.R[0,0],a.ports.R[0,1],places=10)
        # J2 to C6 consists of two 0.6 mm exposed legs, each 0.5 mm wide.
        self.assertAlmostEqual(b.ports.R[0,0],2*.6/.5*1.72e-8/18e-6,places=10)
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/PCB.name
            path.write_bytes(PCB.read_bytes().replace(b'(width 0.35)',b'(width 0.25)'))
            other = extract(path,*PORTS[1])
            self.assertGreater(other.ports.R[1,1],b.ports.R[1,1])
            self.assertNotEqual(other.digest,b.digest)
            with self.assertRaises(ValueError):
                Mounted(terminals,(a,other))

    def test_guards(self):
        with self.assertRaises(ValueError):
            geometry(PCB,('J1.2','J1.1'),('C1',))
        with self.assertRaises(ValueError):
            Mounted(example,self.mounts)()
        with self.assertRaises(ValueError):
            Mounted(terminals,self.mounts[::-1])()

    def test_review(self):
        study,reply = mock_review()
        for p in reply['answers']['capacitor_paths']['rows']:
            p.update(mount_ohm=0.,mount_H=0.,coupled_ref_text='none',mutual_H=0.)
        reviewed = approved(study,reply)
        provider = Mounted(reviewed.sweeps,self.mounts)
        a,b = provider(13.,3.32,65.,65.)
        self.assertTrue(a.field.R[0,1]>0 and b.field.R[0,1]>0)

    def test_kernel(self):
        x = np.array([0.,1e-6,5e-6,25e-6])
        t = np.geomspace(1e-5,1e12,180)
        for y in (x,x+2e-6,x+.001):
            np.testing.assert_allclose(integrate(x,y,t),gaussian(x,y,t),atol=1e-9,rtol=1e-7)
