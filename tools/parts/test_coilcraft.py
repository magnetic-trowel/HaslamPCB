# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The curves of the Coilcraft records that come from the vendor's impedance model, against that model."""
import json
import re
from unittest import TestCase

import numpy as np

import _haslam  # noqa: F401
import partgen_coilcraft as coilcraft
import partgen_coilcraft_series
from haslam.parts import library

LIMIT = .021         # 2 % at the 1500 frequencies the generator looks at, a little more between them


def elements(loc):
    """The model's elements as the record's loc quotes them."""
    found = {k:float(v) for k,v in re.findall(r'\b(R1|R2|C|k[1-5]) (-?[\d.]+(?:E[-+]?\d+)?)',loc.split(': ',1)[1],re.I)}
    lo,hi = re.search(r'model range ([\d.]+)-([\d.]+) MHz',loc).groups()
    return dict(found,lo=float(lo),hi=float(hi))


def worst(points,y):
    """Largest relative distance of straight lines between the points, in x and in log x, from y."""
    x,v = (np.array(c,float) for c in zip(*points))
    fine = np.geomspace(x[0],x[-1],6001)
    true = y(fine)
    return max(float(max(abs(np.interp(g(fine),g(x),v)/true-1))) for g in (lambda u:u,np.log))


class Model(TestCase):
    def test_curves_follow_the_model(self):
        """No point spacing may cut the resonance peak off or lose more than 2 % between points."""
        seen = 0
        for path in sorted((library.ROOT/'inductor').glob('*.json')):
            r = json.loads(path.read_text())
            if r['manufacturer']!='Coilcraft' or 'impedance_vs_frequency' not in r.get('curves',{}):
                continue
            seen += 1
            with self.subTest(r['mpn']):
                e = elements(r['curves']['impedance_vs_frequency']['loc'])
                z = lambda x:coilcraft.impedance(e,x*1e6)[0]
                for key,y in (('impedance_vs_frequency',lambda x:abs(z(x))),('inductance_vs_frequency_model',lambda x:z(x).imag/(2*np.pi*x)),
                              ('ac_resistance_vs_frequency',lambda x:z(x/1e3).real*1e3)):
                    if len(r['curves'].get(key,{}).get('points',()))>1:
                        self.assertLess(worst(r['curves'][key]['points'],y),LIMIT,key)
                peak = r['params'].get('impedance_peak_ohm')
                if peak:
                    top = max(p[1] for p in r['curves']['impedance_vs_frequency']['points'])
                    self.assertLess(abs(top/peak['typ']-1),.005)
        self.assertGreater(seen,600)


class Lands(TestCase):
    def test_y_down(self):
        """The SER drawings: pad 1 above pad 2 in one column, or pads 1 and 2 below the body and pad 3 above it. lands_mm counts y down."""
        side = {p:y for p,_,y,_,_ in partgen_coilcraft_series._side(10.9,10.2,5.2,2.30,3.00,3.00,5.47,3.40,3.18)['lands']}
        self.assertLess(side[1],0)
        self.assertGreater(side[2],0)
        front = {p:(x,y) for p,x,y,_,_ in coilcraft.lands(coilcraft.SERIES['SER2000']['package']['SER2009'])}
        self.assertLess(front[1][0],front[2][0])
        self.assertGreater(front[1][1],0)
        self.assertLess(front[3][1],0)
