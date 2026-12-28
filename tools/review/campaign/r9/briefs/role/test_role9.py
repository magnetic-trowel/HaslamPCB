# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
import copy
from pathlib import Path
import tempfile
import unittest

from role_score9 import grade, truth, reverse, hint_only, digest, dump
from role_queue9 import public_netlist, prompts, save
from role_collect9 import parse, accounting, verify


def sample():
    # Use intentionally unlike pin numbers and invert the second capacitor.
    common=[
        ["U8","Boost",[["6","IN","VIN"],["3","P","VOUT"],["1","P","FB"],
                       ["A","X","LX"],["B","R","PGND"]]],
        ["L2","10uH",[["1","IN",""],["2","X",""]]],
        ["C5","22uF",[["1","P",""],["2","R",""]]],
        ["C8","1uF",[["1","R",""],["2","P",""]]],
        ["C1","1uF",[["1","IN",""],["2","R",""]]],
    ]
    path=[["P","U8.3","C5.1"],["R","C5.2","U8.B"]]
    spec=dict(controller="U8",topology="boost",vin="IN",vout="P")
    good=dict(**spec,inductor="L2",drive=path,switch="X",rectifier=None,bank="output",
              capacitor="C5",other_capacitors=["C8"],contact_groups=[["U8.3","U8.1"]],
              status="hypothesis",evidence="Output bypass.",unknowns=["Current division."])
    return common,spec,good


class Recognition(unittest.TestCase):
    def setUp(self):
        self.parts,self.op,self.answer=sample()
        self.gold=truth(self.parts,self.answer["drive"],self.op,["X"])

    def evaluate(self,**updates):
        return grade(dict(self.answer,**updates),self.gold,self.parts)

    def test_claims_and_alternatives(self):
        self.assertTrue(self.evaluate()["complete_response"])
        self.assertEqual(sorted(self.gold["paths"]),["C5","C8"])
        swap=self.evaluate(capacitor="C8",other_capacitors=["C5"],
                           drive=[["P","U8.3","C8.2"],["R","C8.1","U8.B"]])
        self.assertTrue(swap["complete_response"])
        self.assertFalse(swap["exact_primary"])
        self.assertFalse(self.evaluate(capacitor="C8")["named_capacitor_matches"])

    def test_sense_pad_not_equivalent(self):
        x=self.evaluate(drive=[["P","U8.1","C5.1"],["R","C5.2","U8.B"]])
        self.assertTrue(x["ordered_closure"])
        self.assertFalse(x["plausible_ordered"])
        for contacts in ([],None,[["U8.3","U8.1"],["U8.3","U8.1"]]):
            self.assertFalse(self.evaluate(contact_groups=contacts)["contact_groups"])

    def test_external_and_cyclic_order(self):
        self.parts.append(["D2","Rectifier",[["A","X","A"],["K","P","K"]]])
        right=[["X","U8.A","D2.A"],["P","D2.K","C5.1"],["R","C5.2","U8.B"]]
        self.gold=truth(self.parts,right,self.op,["X"])
        self.assertTrue(self.evaluate(drive=right,rectifier="D2",contact_groups=[])["complete_response"])
        x=self.evaluate(drive=right[1:]+right[:1])
        self.assertFalse(x["plausible_ordered"])
        self.assertTrue(x["equivalent_after_rotation"])
        x=self.evaluate(drive=reverse(right))
        self.assertTrue(x["global_reversal"])
        self.assertFalse(x["plausible_ordered"])
        one_wrong=right[:2]+reverse(right[2:])
        self.assertFalse(self.evaluate(drive=one_wrong)["ordered_closure"])

    def test_missing_and_invalid_output(self):
        for ans in ([],{},None,dict(drive=[["P",[],[]],["X",1,2]],capacitor={})):
            self.assertFalse(grade(ans,self.gold,self.parts)["complete_response"])
        for text in ('{"a":1,"a":0}','[]','{"x":NaN}','broken'):
            with self.assertRaises(ValueError):
                parse(text)

    def test_mixed_capacitors(self):
        x=self.evaluate(drive=[["P","U8.3","C5.1"],["R","C8.1","U8.B"]])
        self.assertTrue(x["network_valid"])
        self.assertFalse(x["ordered_closure"])
        self.assertFalse(x["plausible_ordered"])

    def test_duplicates_and_unknowns(self):
        self.assertFalse(self.evaluate(other_capacitors=["C8","C8"])["parallel_membership"])
        self.assertFalse(self.evaluate(unknowns=[])["complete_response"])
        self.assertTrue(self.evaluate(unknowns=[])["all_technical_fields"])

    def test_ambiguous_tool_hypothesis(self):
        self.assertEqual(hint_only(dict(candidates=[{},{}])),{})
        self.assertEqual(hint_only({}),{})

    def test_blinding(self):
        obj=dict(schema="haslam.review.netlist/1",columns=["reference","value",["number","net","function"]],
                 parts=self.parts,board_sha256="never-display",locked=["secret"],commutation={})
        common,hint=public_netlist(obj)
        a,b=dict(prompts(common,hint,"Observation text")).values()
        self.assertIn(dump(common),a)
        self.assertIn(dump(common),b)
        self.assertNotIn("Observation text",a)
        self.assertNotIn("never-display",b)
        bad=copy.deepcopy(obj)
        bad["parts"][0][1]="https://invalid.example"
        with self.assertRaises(ValueError):
            dict(prompts(*public_netlist(bad),"note"))
        with self.assertRaises(ValueError):
            public_netlist(dict(obj,commutation={"unexpected":"data"}))

    def test_accounting_keeps_subsets_separate(self):
        receipt=accounting(dict(duration=1,usage=dict(input_tokens=106,cached_input_tokens=60,
                        output_tokens=40,reasoning_output_tokens=30)))
        self.assertEqual(receipt["input_tokens"]+receipt["output_tokens"],146)

    def test_receipt_tampering(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            save(root/"freeze.json",{})
            with self.assertRaises(ValueError):
                verify(root,digest(b"different"))


if __name__=="__main__":
    unittest.main()
