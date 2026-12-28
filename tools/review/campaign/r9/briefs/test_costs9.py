# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Accounting invariants independent of the router and the model service."""
import json
from pathlib import Path
import tempfile
import unittest

from costs9 import Ledger, read, report


KEY = "private-case-1729"
SECRET = "private-identity-or-prompt"
TOKENS = dict(input_tokens=100, cached_input_tokens=40, output_tokens=20, reasoning_output_tokens=5)


def write(path, item):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(item))


def timer(path, job, sec=1, code=0):
    record = dict(task=job, wall_s=sec, cpu_s=sec*.5, max_rss_KiB=1000+sec, exit=code)
    write(path/(job+"-timing.json"), record)
    return record


def edit(path, status="checked"):
    resp = dict(status=status, wall_s=10, usage=TOKENS, error=SECRET)
    if status != "retained":
        for job in ("apply", "refill", "drc"):
            timer(path,job)
        resp["native"] = dict(clear=status=="checked")
    write(path/"outcome.json",resp)


class Costs(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        info = dict(board=SECRET, files={".kicad_pcb":"pin"}, native={"clear":True})
        write(self.root/"inputs.json", {KEY:info})
        for job in ("refill","drc"):
            timer(self.root/"starts"/KEY,job)
        edit(self.root/"ordinary"/KEY)
        self.choices = []
        self.mapping = {}
        self.choice("ordinary",None)
        for arm in ("r8","r9"):
            tag = arm+"-build"
            folder = self.root/tag/KEY
            operations = [timer(folder,"review"),timer(folder,"next"),timer(folder,"host",6)]
            write(folder/"receipt.json", dict(mode=arm,parent=info["files"],chosen="trial-01",
                  operations=operations,state="decided",count=3))
            row = dict(status="checked",native={"eligible":True},stage_s=.1,native_s=2)
            # Nested worker seconds deliberately exceed host wall time.
            rows = {k:row for k in ("input","candidate","trial-01","trial-02","trial-03")}
            write(folder/"trials/result.json",dict(rows=rows,selected="trial-01",parent_sha256="pin",compare_s=.1))
            self.choice(arm,tag)

    def choice(self, arm, tag):
        self.choices.append(dict(key=KEY, arm=arm, job=arm, automatic="input", choice="input",
                                 why=SECRET, prompt=SECRET, status="decided", usage=TOKENS, wall_s=2))
        self.mapping[arm] = dict(arm=arm,key=KEY,tag=tag,options={"input":SECRET},automatic="input")
        write(self.root/"select/private.json",self.mapping)
        write(self.root/"select/choices.json",self.choices)

    def costs(self, **kw):
        return report(self.root,"r8-build","r9-build",**kw)

    def test_overlap_subsets_and_privacy(self):
        body = self.costs()
        actual = body["actual"]["observed"]
        self.assertFalse(body["retry_present"])
        self.assertEqual(actual["service_s"],37)
        self.assertEqual(actual["local_cpu_s"],10.5)
        self.assertEqual(actual["host_native_worker_s"],20)
        self.assertEqual(actual["model_calls"],4)
        self.assertEqual(actual["total_tokens"],480)
        self.assertEqual(actual["cached_input_tokens"],160)
        self.assertEqual(actual["reasoning_output_tokens"],20)
        self.assertEqual(actual["peak_rss_KiB"],1006)
        self.assertEqual(actual["forced_choices"],3)
        self.assertEqual(actual["discretionary_decisions"],0)
        self.assertEqual(actual["edit_trials"],7)
        self.assertEqual(actual["host_rechecks"],4)
        self.assertEqual(body["standalone"]["ordinary"]["observed"]["service_s"],17)
        self.assertEqual(body["standalone"]["r9"]["observed"]["service_s"],25)
        self.assertAlmostEqual(body["actual"]["throughput"]["decisions_per_serial_hour"],3*3600/37)
        self.assertEqual(body["paired"]["r9_minus_ordinary"]["median_delta"]["service_s"],8)
        self.assertNotIn(SECRET,json.dumps(body))
        self.assertNotIn(KEY,json.dumps(body))

    def test_retry_evaluation_and_missing_round(self):
        self.choice("retry","retry")
        for i in ["2","3"]:
            edit(self.root/"retry"/KEY/i)
        partial = self.costs()["standalone"]["retry"]
        self.assertEqual(partial["missing"],{"retry4.outcome":1})
        self.assertIsNone(partial["throughput"]["decisions_per_serial_hour"])
        edit(self.root/"retry"/KEY/"4",status="failed")
        total = self.costs()
        retry = total["standalone"]["retry"]
        self.assertEqual(retry["failures"],{"retry4.native_rejection":1})
        self.assertEqual(retry["observed"]["eligible_edits"],3)
        self.assertEqual(retry["observed"]["model_calls"],5)
        self.assertEqual(retry["observed"]["service_s"],56)
        self.assertEqual(total["actual"]["observed"]["service_s"],78)
        self.assertEqual(total["actual"]["observed"]["total_tokens"],960)

    def test_unmatched_or_duplicate_decision(self):
        with self.assertRaisesRegex(ValueError,"build"):
            report(self.root,"r8-build","unmatched")
        write(self.root/"select/choices.json", self.choices+[self.choices[0]])
        with self.assertRaisesRegex(ValueError,"duplicate choice"):
            self.costs()

    def test_changed_timer(self):
        folder = self.root/"r9-build"/KEY
        timer(folder,"host",sec=40)
        with self.assertRaisesRegex(ValueError,"inconsistent"):
            self.costs()

    def test_mirrors_are_validated_without_double_billing(self):
        q = self.root/"first/queue"/(KEY+".1.json")
        write(q,dict(usage=TOKENS,duration=10,text=SECRET))
        self.assertEqual(self.costs()["actual"]["observed"]["model_calls"],4)
        write(q,dict(usage=TOKENS,duration=11,text=SECRET))
        with self.assertRaisesRegex(ValueError,"usage differs"):
            self.costs()
        (self.root/"ordinary"/KEY/"outcome.json").unlink()
        missing = self.costs()["actual"]
        self.assertEqual(missing["observed"]["model_calls"],4)
        self.assertIn("first.outcome",missing["missing"])
        self.assertNotIn(SECRET,json.dumps(missing))

    def test_discretionary_selection_and_early_review_failure(self):
        self.mapping["r9"]["options"]["trial-01"] = SECRET
        self.choices[-1]["choice"] = "trial-01"
        write(self.root/"select/choices.json",self.choices)
        write(self.root/"select/private.json",self.mapping)
        s = self.costs()["standalone"]["r9"]
        self.assertEqual(s["observed"]["automatic_overrides"],1)
        self.assertEqual(s["observed"]["discretionary_decisions"],1)
        folder = self.root/"r8-build"/KEY
        f = folder/"receipt.json"
        r = read(f)
        r.update(state="review failure", operations=r["operations"][:1], chosen="input")
        write(f,r)
        for item in ("trials/result.json","next-timing.json","host-timing.json"):
            (folder/item).unlink()
        stopped = self.costs()["standalone"]["r8"]
        self.assertEqual(stopped["failures"],{"r8.review":1})
        self.assertEqual(stopped["observed"]["eligible_edits"],1)
        self.assertEqual(stopped["observed"]["host_wall_s"],0)

    def test_noop_and_invalid_choices(self):
        ordinary = self.root/"ordinary"/KEY/"outcome.json"
        old = read(ordinary)
        old["status"] = "invalid"
        write(ordinary,old)
        self.choices[0]["status"] = "invalid"
        write(self.root/"select/choices.json",self.choices)
        body = self.costs()["standalone"]["ordinary"]
        self.assertEqual(body["failures"],{"first.invalid_edit":1,"ordinary.invalid_choice":1})
        self.assertEqual(body["throughput"]["decisions_per_serial_hour"],0)
        self.choice("retry","retry")
        for i in ("2","3","4"):
            edit(self.root/"retry"/KEY/i,status="retained")
        self.assertEqual(self.costs()["standalone"]["retry"]["observed"]["no_op_turns"],3)

    def test_missing_usage_and_invalid_subsets(self):
        cost = Ledger()
        cost.model("edit",dict(wall_s=1,usage=None))
        self.assertEqual(cost.missing["edit.usage"],1)
        with self.assertRaisesRegex(ValueError,"subsets"):
            cost.model("edit",dict(wall_s=1,usage=dict(TOKENS,reasoning_output_tokens=21)))


if __name__ == "__main__":
    unittest.main()
