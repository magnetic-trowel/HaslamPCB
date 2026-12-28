# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Thinned curves read the same with every usual interpolation."""
import unittest

import numpy as np

import figcurves


class Thin(unittest.TestCase):
    def test_every_reader_stays_within_the_reading_accuracy(self):
        f = np.geomspace(1,3000,400)
        for y in (900/np.hypot(1,3*(f/120-120/f)),20+400*np.log10(f)/3.5,600/(1+(f/100)**-6)):
            tol = .005*y.max()
            few = np.array(figcurves.thin_for_readers(list(zip(f.tolist(),y.tolist(),strict=True)),tol))
            self.assertLess(len(few),200)
            for read in (np.interp(f,few[:,0],few[:,1]),np.interp(np.log(f),np.log(few[:,0]),few[:,1]),
                         np.exp(np.interp(np.log(f),np.log(few[:,0]),np.log(few[:,1])))):
                # a frequency rounded to 4 digits moves a steep line, too
                room = np.abs(np.gradient(y,f))*f*5e-4+np.abs(y)*5e-3
                self.assertLess((np.abs(read-y)-room).max(),1.05*tol)

    def test_a_long_straight_line_gets_points(self):
        few = figcurves.thin_for_readers([(1.,10.),(1000.,100.)],1.)      # straight over log f: a reader linear in f needs many
        self.assertGreater(len(few),8)


if __name__=='__main__':
    unittest.main()
