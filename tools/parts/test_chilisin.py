# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The labels of the Chilisin temperature-rise charts are given to the right curves, or to none."""
from unittest import TestCase
import _haslam  # noqa: F401
from partgen_chilisin import rises


def curve(amps,end,top):
    """Points of 40 K*(I/amps)^2 up to `end` ampere."""
    return [(end*k/20,40*(end*k/20/amps)**2) for k in range(21)]


def chart(lines,labels):
    """200 x 200 page points for 20 A x 200 K; labels {code: (A, K)}."""
    return dict(lines=[(c,l) for c,l in lines],words=[(a*10,200-k,t) for t,(a,k) in labels.items()],at=lambda x,y:(x/10,200-y),xtop=20.,ytop=200.,xres=0.,yres=0.,step=1.)


ROWS = {'X-R47M-R8':dict(code='R47M',irms=8.),'X-1R0M-R8':dict(code='1R0M',irms=5.)}


class Labels(TestCase):
    a,b = curve(8.,14.,0),curve(5.,9.,0)

    def test_clear_labels(self):
        got = rises(chart([('red',self.a),('blue',self.b)],{'R47':(14.3,125.),'1R0':(9.3,132.)}),ROWS,{},3)
        self.assertEqual(got['X-R47M-R8']['T'],self.a)
        self.assertEqual(got['X-1R0M-R8']['T'],self.b)

    def test_between_two_curves(self):
        c = curve(8.,9.,0)
        labels = {'R47':(9.5,90.),'1R0':(9.5,90.)}                  # both in the same place: the rated currents decide, or nothing does
        got = rises(chart([('red',c),('blue',self.b)],labels),ROWS,{},3)
        self.assertEqual(got['X-R47M-R8']['T'],c)
        same = {m:dict(r,irms=6.) for m,r in ROWS.items()}
        self.assertTrue(all(isinstance(v,str) for v in rises(chart([('red',c),('blue',self.b)],labels),same,{},3).values()))

    def test_colour_against_label(self):
        got = rises(chart([('red',self.a),('blue',self.b)],{'R47':(14.3,125.),'1R0':(9.3,132.)}),ROWS,{'X-R47M-R8':dict(T=self.b)},3)
        self.assertIsInstance(got['X-R47M-R8'],str)

    def test_no_label(self):
        self.assertNotIn('X-1R0M-R8',rises(chart([('red',self.a)],{'R47':(14.3,125.)}),ROWS,{},3))
