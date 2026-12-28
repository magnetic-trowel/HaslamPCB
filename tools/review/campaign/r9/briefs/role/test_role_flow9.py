# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Toy campaign replay for the audit path. No service, board or project files."""
from pathlib import Path
import tempfile
import unittest
import json

from role_score9 import truth,digest,dump
from role_collect9 import collect,summarize
from role_observe9 import annotate,publish
from role_queue9 import save
from role_logs9 import audit
from test_role9 import sample


class SyntheticReceipts(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.tmp=Path(td.name)
        self.frozen=self.tmp/"frozen"
        self.results=self.tmp/"results"
        self.results.mkdir()
        self.queue=self.frozen/"jobs"
        self.queue.mkdir(parents=True)
        parts,op,answer=sample()
        expected=truth(parts,answer["drive"],op,["X"])
        cases={}
        ids={}
        for i,c in enumerate(("matched","pilot")):
            keys={"unaided":"t"+str(i)+"a","assisted":"t"+str(i)+"b"}
            for code in keys.values():
                raw=("toy test "+code).encode()
                (self.queue/(code+".1.in")).write_bytes(raw)
                ids[code]=digest(raw)
                save(self.queue/(code+".1.json"),dict(text=dump(answer),duration=1,
                           usage=dict(input_tokens=30,output_tokens=12,cached_input_tokens=10)))
            cases["c"+str(i)]=dict(cohort=c,jobs=keys,common=dict(parts=parts),expected=expected,
                                  raw_hint=dict(exact_primary=True))
        save(self.frozen/"local-seconds.json",{"c0":.1,"c1":.2})
        save(self.frozen/"grading.json",cases)
        save(self.queue/"manifest.json",sorted(ids))
        save(self.queue/"digests.json",ids)
        save(self.frozen/"freeze.json",dict(samples=2,models=4,methods={},
              inputs={"jobs/"+p:digest((self.queue/p).read_bytes()) for p in ("manifest.json","digests.json")},
              private_key_sha256=digest((self.frozen/"grading.json").read_bytes())))
        self.sha=digest((self.frozen/"freeze.json").read_bytes())

    def test_round_trip(self):
        rows,blind=collect(self.frozen,self.sha,self.queue)
        self.assertEqual(len(blind),4)
        self.assertEqual({tuple(sorted(b)) for b in blind.values()},{("answer","parts")})
        save(self.results/"blind.private.json",blind)
        save(self.results/"summary.json",dict(observations=rows,summary=summarize(rows),freeze=self.sha))
        marks=self.tmp/"marks.json"
        save(marks,{k:"1111-0" for k in blind})
        data=publish(self.frozen,self.sha,self.results,marks,digest(marks.read_bytes()),self.tmp/"report")
        self.assertEqual(data["estimates"]["overall"]["paired"]["plausible_ordered"]["both"],2)
        self.assertFalse(any("job" in x or "answer" in x for x in (self.tmp/"report"/"paired.csv").read_text().splitlines()))
        self.assertNotIn("toy test",dump(data))
        with self.assertRaises(ValueError):
            annotate(self.results,{k:"1Z1001" for k in blind})

    def test_reject_changed_request_and_missing_result(self):
        path=self.queue/"t0a.1.in"
        path.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            collect(self.frozen,self.sha,self.queue)
        path.write_bytes(b"toy test t0a")
        (self.queue/"t0a.1.json").rename(self.queue/"missing.dat")
        with self.assertRaises(ValueError):
            collect(self.frozen,self.sha,self.queue)

    def test_independent_turn_and_exact_receipt(self):
        for file in self.queue.glob("*.1.json"):
            arm=file.name.split(".")[0]
            obj=json.loads(file.read_text())
            (self.queue/arm).mkdir()
            (self.queue/arm/"thread").write_text(arm)
            messages=[dict(type="thread.started",thread_id=arm),dict(type="turn.started"),
                      dict(type="item.completed",item=dict(type="agent_message",text=obj["text"])),
                      dict(type="turn.completed",usage=obj["usage"])]
            (self.queue/(arm+".1.log")).write_text("\n".join(dump(x) for x in messages))
        self.assertEqual(audit(self.frozen,self.sha,self.queue)["unique_threads"],4)
        edited=self.queue/"t1b.1.log"
        good=edited.read_text()
        for edit in (good.replace("agent_message","command_execution"),
                     good.replace("agent_message","unknown_event"),
                     good.replace("U8","U7"),good.replace("input_tokens", "input_count")):
            edited.write_text(edit)
            with self.assertRaises(ValueError):
                audit(self.frozen,self.sha,self.queue)


if __name__=="__main__":
    unittest.main()
