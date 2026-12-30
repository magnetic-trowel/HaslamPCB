# SPDX-License-Identifier: GPL-3.0-or-later
"""One lost electrode and strict signs for the supplementary editor diagnostics."""
import unittest

import shapely as sh
import contact12 as c
import edit_sensitivity12 as e


class ContactTests(unittest.TestCase):
    def test_empty_center(self):
        fv=c.d.fv8
        contacts=(fv.Contact("via:test",sh.Point(.5,.5).buffer(.15)),
                  fv.Contact("J1.1",sh.box(1.3,.4,1.7,.8)))
        sheets=[fv.Sheet(.035,sh.box(0,0,2,1),contacts)]
        drive={"via:test":1., "J1.1":-1.}
        coarse=.25
        p=c.extra([.25,.16])
        self.assertAlmostEqual(p,.2)
        misses=c.gaps(sheets,coarse,(.5,.5))
        self.assertEqual(len(misses),1)
        self.assertEqual(misses[0]["kind"],"via")
        self.assertGreater(misses[0]["closest_to_center_mm"],.15)
        with self.assertRaisesRegex(ValueError,"unresolved contact"):
            fv.solve(sheets,drive,coarse,phase=(.5,.5))
        for h in (p,.16):
            self.assertFalse(c.gaps(sheets,h,(.5,.5)))
            r=fv.solve(sheets,drive,h,phase=(.5,.5))
            self.assertGreater(r["loss_W"],0)
            self.assertLess(r["energy_relative"],1e-8)

    def test_repeated_mesh(self):
        with self.assertRaises(ValueError):
            c.extra([.1,.1])

    def test_case_is_not_a_chosen_artifact(self):
        r=dict(arm="a",id="turn4",case="fixture",seed=1,job="x")
        choices={e.alias(q)for q in (r,dict(r,seed=2),dict(r,seed=2,job="y"))}
        self.assertEqual(len(choices),3)

    def test_signs(self):
        a={"wall":dict(low=0,high=1),"land":dict(low=1,high=2)}
        self.assertEqual(e.direction(a,a,True),"same")
        self.assertEqual(e.direction(a,a,False),"overlap")
        self.assertEqual(e.direction(a,{},True),"missing")
        self.assertEqual(e.direction(a,{"wall":a["wall"]},False),"missing")
        x={"wall":dict(low=2,high=3),"land":dict(low=-1,high=0)}
        self.assertEqual(e.direction(a,x,False),"reversal")
        x["land"]=x["wall"]
        self.assertEqual(e.direction(a,x,False),"overlap")
        x["land"]=dict(low=3,high=4)
        self.assertEqual(e.direction(a,x,False),"lower")
        self.assertEqual(e.direction(x,a,False),"higher")

    def test_unchanged_does_not_imply_observed(self):
        row=dict(board="b",seed=1,arm="c",baseline="input",same=True,status={"area":"missing"})
        tallies=e.summarize([row])[0]
        self.assertEqual(tallies["unchanged"],1)
        self.assertEqual(tallies["directions"]["area"]["missing"],1)
        self.assertEqual(tallies["directions"]["area"]["same"],0)
        with self.assertRaises(ValueError):
            e.summarize([row,row])
