# SPDX-License-Identifier: GPL-3.0-or-later
"""Run python -m unittest discover -s tools/review/campaign."""
import unittest
from audit import pareto
from bundle import portable
from results import action, compare, fingerprint, observations, scope


class Checks(unittest.TestCase):
    def test_zero_is_a_valid_option(self):
        self.assertEqual(action({"text":'{"option":0}'}),"option")
        self.assertEqual(action({"text":'{"addition":0}'}),"addition")
        self.assertEqual(action({"text":'{"place":{}}'}),"keep")

    def test_portable(self):
        legacy=b"/"+"home".encode()+b"/placeholder/model.step"
        data=b'(model "'+legacy+b'"\n\t(outputdirectory "'+legacy+b'")\n(model "local.step"'
        self.assertEqual(portable(data),b'(model "unavailable.step"\n\t(outputdirectory "./")\n(model "local.step"')

    def test_dc_identity_excludes_measured_values(self):
        def dc(n,v):
            value=dict(kind="dc_loss",nets=[n],by_net={n:v},dc_other_W=v,ac_W=v)
            return scope({"observations":[dict(id="loss.copper",scope=value,unit="W",values=[v])]},"loss.copper")
        self.assertEqual(dc("V",1),dc("V",2))
        self.assertNotEqual(dc("V",1),dc("GND",1))

    def test_scope(self):
        def case(observer, values):
            return {"observations":[{"id":"pickup.peak","unit":"V",
                                    "scope":{"observer":observer},"values":values}]}
        x=case("FB",[1,-3])
        self.assertEqual(observations(x,"pickup.peak"),3)
        for y in (case("SENSE",[1,-3]),case("FB",[1])):
            self.assertNotEqual(scope(x,"pickup.peak"),scope(y,"pickup.peak"))
        self.assertIsNone(observations(case("FB",[1,None]),"pickup.peak"))
        self.assertIsNone(observations(x,"missing"))

    def test_excitation(self):
        def facts(x):
            return {"ledger":[{"subject":"cell","name":"I_A","typ":1,"hi":x}]}
        self.assertNotEqual(fingerprint(facts(2)),fingerprint(facts(3)))
        a=dict(eligible=True,qualified_excitation=True,loss_uW=1,coarse_loss_uW=2)
        b=dict(a,loss_uW=4,coarse_loss_uW=3)
        self.assertEqual(compare(a,b,"loss_uW"),"unavailable")
        for r in (a,b):
            r.update(loss_uW_matched=True,coarse_loss_uW_matched=True)
        self.assertEqual(compare(a,b,"loss_uW"),"lower")
        b["coarse_loss_uW"]=2
        self.assertEqual(compare(a,b,"loss_uW"),"overlap")
        b["eligible"]=False
        self.assertEqual(compare(a,b,"loss_uW"),"unavailable")

    def test_frontier(self):
        values=dict(feed=[[1,1],[4,4]],ground=[[2,3],[2,2]],ambiguous=[[1,3],[3,5]],
                    dominated=[[5,6],[3,4]])
        self.assertEqual(set(pareto(values,values)),{"feed","ground","ambiguous"})
