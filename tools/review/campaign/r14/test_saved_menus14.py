# SPDX-License-Identifier: GPL-3.0-or-later
import copy
import unittest

from saved_menus14 import check_pair,check_summary,digest
from saved_verdict14 import decision,fields,quantities


def fixture():
    full=dict(board_sha256={"B":"b","X":"x"},baseline="B",status="screen_only",solver_version="1",
              not_shown=1,holds={},order=["B","X"],retained=["X","B"],case_sha256="case",signed={},
              measurements={"net_loss_uW/GND":[4,2],"dc_uW":[5,6]},
              only_separated_minimum={"net_loss_uW/GND":"X","dc_uW":"B"},
              charge={"order":["X","B"],"sources":{"/hot:sw":{"axes":{"source_pF":[2,1]}}},
                      "only_separated_minimum":[dict(id="B",source="/hot:sw",axis="source_pF")]})
    common={k:full[k] for k in ("case_sha256","status","solver_version","not_shown","retained","baseline")}
    common.update(native="unchecked",recommended=None,report_digest=digest(full))
    summary=dict(common,inspect={"X":{"low":{"net_loss_uW/GND":2},"higher":["dc_uW"],
                   "higher_charge":{"/hot:sw":["source_pF"]}},
                   "B":{"low":{"dc_uW":5},"low_charge":{"/hot:sw":{"source_pF":1}}}})
    focused=dict(common,order=["B","X"],board_sha256=full["board_sha256"],signed={},
                 measurements=full["measurements"],charge={"/hot:sw":{"source_pF":[1,2]}})
    return full,summary,focused


class MenuAuditTest(unittest.TestCase):
    def test_nonleading_option_has_a_measured_cost(self):
        d,s,_=fixture()
        del d["only_separated_minimum"]["net_loss_uW/GND"]
        d["measurements"]["net_loss_uW/GND"]=[[1,4],[2,3]]
        s["report_digest"]=digest(d)
        s["unresolved"]=["net_loss_uW/GND"]
        choice=s["inspect"].pop("X")
        del choice["low"]
        s["also_retained"]={"X":choice}
        self.assertEqual(len(check_summary(d,s)),2)
        for key in ("higher","higher_charge"):
            bad=copy.deepcopy(s)
            del bad["also_retained"]["X"][key]
            with self.assertRaises(ValueError):
                check_summary(d,bad)
        s["also_retained"].clear()
        with self.assertRaises(ValueError):
            check_summary(d,s)

    def test_bind_columns(self):
        d,s,f=fixture()
        self.assertEqual(len(check_summary(d,s)),3)
        check_pair(d,f,"X")
        f["charge"]["/hot:sw"]["source_pF"].reverse()
        with self.assertRaises(ValueError):
            check_pair(d,f,"X")
        for action in (lambda x:x["inspect"]["X"].pop("higher"),
                       lambda x:x["inspect"]["X"].pop("higher_charge"),
                       lambda x:x.update(recommended="X"),
                       lambda x:x["inspect"]["B"]["low"].update(dc_uW=3)):
            edited=copy.deepcopy(s)
            action(edited)
            with self.assertRaises(ValueError):
                check_summary(d,edited)

    def test_bind_roles_and_names_with_embedded_separator(self):
        d,_,_=fixture()
        labels=dict(quantities({"sources":[dict(net="/hot:sw",victims=["/sense"])]},d))
        self.assertEqual(labels["/hot:sw","victim_pF//sense"],("electric","victim_F//hot:sw//sense"))
        self.assertEqual(labels[None,"net_loss_uW/GND"],("extra","net_W/GND"))

    def test_need_all_electrodes_before_claiming_a_winner(self):
        key="net_W/GND"
        models={"peec":dict(low=1,median=1.5,high=2,count=2)}
        rec={"measurements":{"paired":{"extra":{key:models}}}}
        self.assertFalse(fields(rec,"extra",key))
        for tag in ("land","wall","overlay_wall","overlay_land"):
            models[tag]=dict(models["peec"],count=4)
        self.assertTrue(fields(rec,"extra",key))
        self.assertEqual(decision(["higher","missing"]),"missing")
        self.assertEqual(decision(["higher","lower"]),"contradicted")
        self.assertEqual(decision(["mixed","lower"]),"unresolved")
        self.assertEqual(decision(["lower","lower"]),"confirmed")
