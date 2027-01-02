# SPDX-License-Identifier: GPL-3.0-or-later
import json
from unittest import TestCase
from assess15 import leader, joint
from selection15 import AXES, grade, minimum, parse, visible


def drawing(label,x):
    def m(t,n):
        return dict(count=n,low=t,median=t,high=t)
    models={k:m(x,2 if k=="peec" else 4)
            for k in ("peec","land","wall","overlay_land","overlay_wall")}
    return {"artifact_sha":label,"arm":label,"fv_mm":[.1,.2],
            "measurements":{"paired":{"probe_mm":[.3,.2],
                "axes":{"dc_W":models,"loop_H":{"peec":m(10-x,2)}}}}}


class References(TestCase):
    def test_missing_opportunity_must_be_attested(self):
        import csv
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        import assess15
        with TemporaryDirectory() as temp:
            root=Path(temp)
            cases=[dict(board="board",seed=s,arm="human",case="case") for s in assess15.SEEDS]
            with (root/"primary-gates.csv").open("w") as f:
                writer=csv.writer(f)
                writer.writerow("board seed arm submission sha256 strict".split())
                for s in assess15.SEEDS:
                    for group in assess15.METHODS.values():
                        for a in group:
                            writer.writerow(["board",s,a,"not submitted","",""])
            with patch("assess15.validated",return_value={"records":cases}):
                rows=assess15.submissions(root/"study")
                self.assertEqual(len(rows),14)
                self.assertFalse(any(r.get("strict") for r in rows))
                cases.append(dict(board="board",seed=assess15.SEEDS[0],arm="raw",
                                  case="case",file_sha="unregistered",strict=True))
                with self.assertRaises(ValueError):
                    assess15.submissions(root/"study")

    def test_labels_are_not_drawings(self):
        a=drawing("original",2)
        b=dict(a,arm="copy")
        c=drawing("other",4)
        self.assertEqual(leader([a,b],"axes","dc_W")[0],"unopposed")
        status,reps=leader([a,b,c],"axes","dc_W")
        self.assertEqual(status,"separated")
        self.assertEqual(len(reps),2)
        c["fv_mm"]=[.125,.25]
        self.assertEqual(leader([a,b,c],"axes","dc_W")[0],"missing")

    def test_partial_result_cannot_win(self):
        a,b=drawing("one",2),drawing("two",4)
        del a["measurements"]["paired"]["axes"]["dc_W"]["overlay_land"]
        self.assertEqual(leader([a,b],"axes","dc_W")[0],"missing")

    def test_cannot_win_with_two_different_witnesses(self):
        first,second,rival=[drawing(str(i),i) for i in (2,6,4)]
        axes=[("axes","dc_W"),("axes","loop_H")]
        self.assertEqual(joint([first,second],[rival],axes),"no joint win")
        self.assertEqual(joint([first],[rival],axes[:1]),"lower")
        self.assertEqual(joint([first],[],axes),"no pair")


class Choice(TestCase):
    def test_labels_bind_to_correct_tables(self):
        q={"order":["B","A"],"measurements":{"dc_uW":[[3,4],[2,3]]},
           "charge":{"order":["A","B"],"sources":{"A":{"axes":{"victim_pF/V":[[2,3],[1,1.9]]}}}}}
        self.assertEqual(minimum(q,"loss"),"?")
        self.assertEqual(minimum(q,"receiver"),"B")
        self.assertEqual(minimum(q,"temperature"),"?")
        q["measurements"]["dc_uW"][0]=[4,5]
        self.assertEqual(minimum(q,"loss"),"A")

    def test_local_abstention_and_contact_support(self):
        from ablate15 import thermal
        x={"inspect":{"A":{"low":{"dc_uW":[1.,2.]}}},"unresolved":["dc_uW"]}
        self.assertEqual(visible(x,"loss"),"?")
        x["unresolved"]=[]
        self.assertEqual(visible(x,"loss"),"A")
        self.assertEqual(visible(x,"temperature"),"?")
        a=[dict(aux=(.3,.2,1.,2.))]
        b=[dict(aux=(.3,.2,3.,4.))]
        self.assertEqual(thermal(a,b),"lower")
        self.assertEqual(thermal(a,b+[{}]),"missing")
        self.assertEqual(thermal(a,[dict(aux=(.3,.12,3.,4.))]),"missing")
        self.assertEqual(thermal(a,[]),"no pair")

    def test_held_decisions(self):
        self.assertIsNone(parse("{}"))
        valid={k:"?" for k in AXES}
        self.assertEqual(parse(json.dumps(valid)),valid)
        self.assertIsNone(parse(json.dumps(dict(valid,loss="both"))))
        self.assertEqual(grade("A","?"),"unconfirmed")
        self.assertEqual(grade("?","B"),"missed")
        self.assertEqual(grade("B","A"),"opposite")
