# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent limits, conservation and geometry tests for copper diffusion."""
import unittest
import numpy as np
from scipy import linalg
from coupons2 import over_plane, transition, tee
from diffusion import Bar, bars, buck, reduce
from field2 import Dense, MU0, Unsupported
from layout3 import paired_mesh
from mesh2 import build
from prism import extrude

GRANT = 256 << 20


class DepthTests(unittest.TestCase):
    def test_one_sided_diffusion(self):
        # Unit square, return immediately below. Magnetic energy is the
        # integral of the squared cumulative sheet current up to each depth.
        # Independent boundary-value solution Z/Rdc = gamma*t*coth(gamma*t).
        n,t,rho = 96,18e-6,1.72e-8
        step = t/n
        idx = np.arange(n)
        L = MU0*step*(np.minimum.outer(idx,idx)+.5-np.eye(n)/6)
        field = reduce(np.full(n,rho/step),L,np.ones((1,n)),np.ones((1,1)),1e9,GRANT)
        for f in (5e5,87.5e6,500e6,1e9):
            g = np.sqrt(2j*np.pi*f*MU0/rho)*t
            expected = rho/t*g/np.tanh(g)
            observed = field.ports.impedance(f)[0,0]
            self.assertLess(abs(observed/expected-1),.002)
            currents = field.currents(f,np.ones(1))
            ratio = np.sinh(g/2)/np.sinh(g)
            # The second half is farther from the return (larger flux linkage).
            self.assertLess(abs(currents[n//2:].sum()-ratio),.0001)

    def test_asymmetric_multiple_ports(self):
        copper = [Bar(y,z,w,t) for y,z,w,t in [
            (0.,0.,.0003,18e-6),(.0001,.00023,.0005,35e-6),(.001,0.,.0002,12e-6)]]
        P = np.array([[1,0],[-1,-1],[0,1.]])
        field = bars(copper,.003,P,8,6,band=500e6,grant=GRANT)
        a = np.array([.7+.1j,-.3j])
        for f in (0,7e6,4e8):
            z = field.ports.impedance(f)
            self.assertGreater(linalg.eigvalsh(z.real)[0],0)
            np.testing.assert_allclose(z,z.T,atol=1e-12)
            i = field.currents(f,a)
            np.testing.assert_allclose(i.reshape(3,-1).sum(1),P @ a,atol=1e-12)
            self.assertAlmostEqual((np.vdot(a,z @ a)).real,np.dot(field.resistance,abs(i)**2))
            np.testing.assert_allclose(field.ports.compact(10).impedance(f),z,rtol=.001,atol=1e-12)

    def test_slot_and_via(self):
        results = []
        for shapes,drive,h in [(over_plane(),[('T0','T1'),('P1','P0')],.0012),
                               (over_plane(31),[('T0','T1'),('P1','P0')],.0012),
                               (transition(8),[('A0','A1')],.0007)]:
            m = build(*shapes,span=h)
            field = extrude(m,[drive],3,band=100e6,grant=GRANT)
            a,b = drive[0][0],drive[-1][1]
            loads = [('T1','P1',.001)] if len(drive)==2 else []
            ref = Dense(m,5e5,loads=loads,grant=GRANT).solve(a,b)
            expected = ref.voltage[a]-ref.voltage[b]-(.001 if loads else 0.)
            self.assertLess(abs(field.ports.impedance(5e5)[0,0]/expected-1),.001)
            i = field.currents(87.5e6,np.ones(1))
            z = field.ports.impedance(87.5e6)[0,0]
            self.assertAlmostEqual(np.vdot(i,field.resistance @ i).real,z.real)
            results.append(z)
        self.assertGreater(results[1].imag,results[0].imag)

    def test_open_and_junction(self):
        m = build(*over_plane(31,open_slot=True),span=.001)
        with self.assertRaisesRegex(ValueError,"open"):
            extrude(m,[[('P0','P1')]],2,grant=GRANT,band=1e8)
        mesh = build(*tee(False),span=.001)
        z = extrude(mesh,[[('T0','T1')],[('T0','T2')]],3,band=1e8,grant=GRANT)
        self.assertGreater(abs(z.ports.impedance(1e8)[0,1]),1e-6)

    def test_geometry_and_limits(self):
        parts,length,P = buck()
        m = paired_mesh(.0004,.00035)
        area = np.linalg.norm(np.cross(m.xyz[:,1]-m.xyz[:,0],m.xyz[:,2]-m.xyz[:,0]),axis=1)/2
        for part,name in zip(parts,'ABCD'):
            self.assertAlmostEqual(area[np.array(m.nets)==name].sum(),part.width*length)
        with self.assertRaises(MemoryError):
            bars(*buck(),100,100,band=1e9,grant=GRANT)
        with self.assertRaises(Unsupported):
            bars(*buck(),4,2,band=4e9,grant=GRANT)
        with self.assertRaises(ValueError):
            bars([parts[0],parts[0]],length,[[1],[-1]],4,2,band=1e9,grant=GRANT)
        field = bars(*buck(),4,4,band=1e8,grant=GRANT)
        with self.assertRaises(Unsupported):
            field.ports.impedance(101e6)
