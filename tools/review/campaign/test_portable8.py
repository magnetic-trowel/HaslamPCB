# SPDX-License-Identifier: GPL-3.0-or-later
"""The portable check must catch lost trade-offs even when the primary is right."""
import unittest

from verify_kit8 import audit_case, independent_front


def example():
    values = {}
    index = {}
    records = {}
    for label,loss,drop,risk in (("input",4,3,6),("winner",1,2,3),("rival",2,2,1),("human",5,4,4)):
        values[label] = {"probe_W":[loss]*2,"drop_V":[drop]*2,"loss_W/V":[loss]*2,
                         "drop_V/V":[drop]*2,"risk":[risk]*2}
        index[label] = dict(portable_sha256=label,selected=str(label=="winner"),
                            loss_coarse_W=loss,loss_fine_W=loss,drop_coarse_V=drop,drop_fine_V=drop)
        if label!="human":
            records[label] = dict(board_sha256=label)
    result = dict(recommended="winner",baseline="input",frontier=["winner"],
                  unresolved={},records=records)
    front = dict(members=["winner","rival"],hidden=["rival"],outside_archive=["rival"])
    evidence = dict(axes=dict(rails=["loss_W/V","drop_V/V"],extended=["loss_W/V","drop_V/V","risk"]),
                    eligible=list(records),fronts=dict(extended=dict(fine=front,sampled=front)))
    card = dict(recommended="winner",check_next=dict(choice="rival"))
    return index,values,{"V"},evidence,result,card


class Audit(unittest.TestCase):
    def test_reserve_unresolved_and_missing_are_different(self):
        args = example()
        index, values, nets, evidence, result, card = args
        gain,counts,notes = audit_case(*args)
        self.assertEqual((gain,counts["input_wins"],counts["human_wins"]),(75,1,1))
        self.assertEqual(counts["sampled_visible"],1)
        self.assertIn(("sampled","rival","check_next"),notes)
        del card["check_next"]
        self.assertIn(("sampled","rival","outside_shortlist"),audit_case(*args)[2])
        result["unresolved"] = {"rival":["fill absent"]}
        evidence["fronts"]["extended"]["fine"]["outside_archive"] = []
        self.assertIn(("sampled","rival","unresolved"),audit_case(*args)[2])

    def test_disagreeing_board_axes_and_samples_are_rejected(self):
        for update in (lambda a:a[0]["winner"].update(selected="False"),
                       lambda a:a[1]["rival"]["loss_W/V"].pop(),
                       lambda a:a[1]["rival"]["probe_W"].__setitem__(0, 5),
                       lambda a:a[2].add("bogus"),
                       lambda a:a[3]["axes"]["extended"].remove("loss_W/V"),
                       lambda a:a[3]["fronts"]["extended"]["fine"]["members"].remove("rival"),
                       lambda a:a[4]["records"]["winner"].update(board_sha256="other")):
            with self.subTest(update=update), self.assertRaises(ValueError):
                args = example()
                update(args)
                audit_case(*args)

    def test_uncertainty_and_exact_ties(self):
        samples = {"x":{"a":[1,2]},"y":{"a":[1.5,3]},"z":{"a":[1,2]}}
        self.assertEqual(independent_front(samples,["a"],True),{"x","z"})
        self.assertEqual(independent_front(samples,["a"],False),{"x","y","z"})
        with self.assertRaises(ValueError):
            independent_front(samples,["missing"],True)
        samples["x"]["a"][1] = float("nan")
        with self.assertRaises(ValueError):
            independent_front(samples,["a"],False)
