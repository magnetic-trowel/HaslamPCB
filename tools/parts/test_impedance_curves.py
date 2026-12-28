# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Impedance curves of beads and inductors: the resonance is found where it is and survives the thinning."""
import json
import math
import re
import unittest

import _haslam  # noqa: F401
import figcurves
from haslam.parts import library as partlib
from partgen_murata_rf import first_peak


def resonance(f,f0=200.,q=40.,wl=100.):
    """|Z| of an inductor of `wl` ohm at f0 with its own capacitance."""
    x = f/f0
    return abs(1/(1/complex(wl*x/q,wl*x)+1j*x/wl))


def read(points,f,log=False):
    """The value between the points, on a straight line over f, or over log f with log y."""
    g,h = (math.log,math.exp) if log else (float,float)
    for (a,b),(c,d) in zip(points,points[1:]):
        if a<=f<=c:
            t = (g(f)-g(a))/(g(c)-g(a))
            return h(g(b)+t*(g(d)-g(b)))


class ImpedanceCurveTest(unittest.TestCase):
    def test_first_peak(self):
        f = [1.*1.02**i for i in range(400)]
        y = [resonance(v) for v in f]
        i = first_peak(list(zip(f,y)))
        self.assertAlmostEqual(f[i],200.,delta=3.)
        y[20] = 1.05*y[20]                                      # a ripple on the rising flank is no resonance
        self.assertEqual(first_peak(list(zip(f,y))),i)
        self.assertIsNone(first_peak(list(zip(f,y))[:i]))       # a curve that ends on the flank has no peak at its end

    def test_thinning_keeps_the_resonance(self):
        pts = [(v,resonance(v)) for v in range(1,1000)]
        few = figcurves.within(pts,.02)
        self.assertLess(len(few),80)
        self.assertAlmostEqual(max(p[1] for p in few)/max(p[1] for p in pts),1.,places=3)
        for f,z in pts:
            for log in (False,True):
                self.assertLess(abs(read(few,f,log)/z-1),.02,msg=f'{f} MHz')

    def test_every_record_reads_its_own_peak(self):
        seen = 0
        for kind in ('inductor','ferrite_bead'):
            for path in sorted((partlib.ROOT/kind).glob('*.json')):
                r = json.loads(path.read_text())
                p,c = r.get('params',{}).get('impedance_peak_ohm'),r.get('curves',{}).get('impedance_vs_frequency')
                if not p or not c or p['src']!=c['src'] or p.get('method')!=c.get('method'):
                    continue                                    # the peak of a table beside the curve of a figure: two statements
                seen += 1
                f = float(re.search(r'at ([\d.]+) MHz',p['cond'])[1])
                with self.subTest(part=r['mpn']):
                    points = c['points']
                    self.assertTrue(points[0][0]<f<points[-1][0])
                    for log in (False,True):
                        self.assertLess(abs(read(points,f,log)/p['typ']-1),.02)
        self.assertGreater(seen,100)

    def test_a_curve_has_more_than_two_points(self):
        for kind in ('inductor','ferrite_bead'):
            for path in sorted((partlib.ROOT/kind).glob('*.json')):
                c = json.loads(path.read_text()).get('curves',{}).get('impedance_vs_frequency')
                if c:
                    with self.subTest(part=path.stem):
                        self.assertGreater(len(c['points']),4)


if __name__=='__main__':
    unittest.main()
