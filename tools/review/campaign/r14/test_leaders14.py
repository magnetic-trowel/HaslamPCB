# SPDX-License-Identifier: GPL-3.0-or-later
import unittest
from leaders14 import rank, required_models


def entry(arm,pcb,a,b,same=True,axis="dc_W"):
    series={m:dict(low=a,median=(a+b)/2,high=b,count=2) for m in required_models("axes",axis)}
    data=dict(probe_mm=[.3,.2],complete=same,axes={axis:series})
    return dict(arm=arm,artifact_sha=pcb,measurements={"paired":data},fv_mm=[.12,.19])


class LeaderTest(unittest.TestCase):
    def test_lower_all_methods_or_abstain(self):
        first=entry("fit","x",3.,4.)
        second=entry("capacity","y",1.,2.)
        choices=[first,second]
        def call():
            return rank(choices,"axes","dc_W")
        self.assertEqual(call()["unique_method"],"R14")
        choices.append(entry("raw","y",1.,2.))
        self.assertEqual(call()["unique_method"],"shared")
        self.assertEqual(call()["physical_options"],2)
        choices.append(entry("human","w",2.,3.))
        self.assertEqual(call()["status"],"unresolved")
        choices.append(entry("retry","z",5.,6.))
        choices[-1]["measurements"]["paired"]["axes"]["dc_W"].pop("wall")
        self.assertEqual(call()["status"],"held")

    def test_incomplete_axis_and_front_are_separate(self):
        first=entry("fit","x",3.,4.,False)
        second=entry("capacity","y",1.,2.)
        result=rank([first,second],"axes","dc_W")
        self.assertEqual(result["status"],"separated")
        self.assertFalse(result["complete"])
        second["measurements"]["paired"]["axes"]["dc_W"]["wall"].update(low=5,median=6,high=7)
        self.assertEqual(rank([first,second],"axes","dc_W")["status"],"unresolved")
        self.assertEqual(rank([first],"axes","dc_W")["status"],"unopposed")
        second.update(artifact_sha="x")
        with self.assertRaises(ValueError):
            rank([first,second],"axes","dc_W")
