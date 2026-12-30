# SPDX-License-Identifier: GPL-3.0-or-later
"""No CAD dependencies. Check post-route accounting without live artifacts."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

from close13_results import collect, sha


class TestCounts(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        d = Path(folder.name)
        self.a = SimpleNamespace(enrolled=d/"public.json", runs=d/"runs", trials=d/"trials",
                                 arms=["raw","fit"], mode="edge")
        self.a.enrolled.write_text(json.dumps([dict(name="board", seeds=[1, 2])]))
        run = self.a.runs/"board-1"/"fit"
        run.mkdir(parents=True)
        board = run/"board.kicad_pcb"
        board.write_bytes(b"parent")
        (run/"result.json").write_text(json.dumps(dict(name="board", seed=1, opens=3, errors={},
                                                      pre_errors={}, source_intact=True, sha256=sha(board))))
        self.dest = self.a.trials/"board-1-fit"
        (self.dest/"edge").mkdir(parents=True)
        self.cand = self.dest/"edge"/"board.kicad_pcb"
        self.cand.write_bytes(b"trial")
        self.edit = dict(saved=dict(opens=0, errors=0, warnings=5),
                         refilled=dict(opens=0, errors=0, warnings=5), sha256=sha(self.cand))
        self.record = dict(parent=sha(board), initial=dict(opens=3, warnings=3),
                           edits=dict(edge=self.edit), wall_s=3.0)

    def rows(self):
        (self.dest/"report.json").write_text(json.dumps(self.record))
        return list(collect(self.a))

    def test_unavailable_slots_and_reopen(self):
        rows = self.rows()
        self.assertEqual([r["status"] for r in rows], ["missing", "native closed", "missing", "missing"])
        self.assertEqual(rows[1]["warnings_delta"], 2)
        self.edit["refilled"]["opens"] = 2
        self.assertEqual(self.rows()[1]["status"], "fewer opens")
        self.edit["refilled"]["opens"] = 4
        self.assertEqual(self.rows()[1]["status"], "more opens")
        self.edit["saved"]["errors"] = 1
        self.assertEqual(self.rows()[1]["status"], "issue")

    def test_changed_copy(self):
        self.cand.write_bytes(b"different trial")
        with self.assertRaisesRegex(ValueError, "trial changed"):
            self.rows()

    def test_baseline_mutation(self):
        self.record["initial"]["opens"] = 2
        with self.assertRaisesRegex(ValueError, "different baseline"):
            self.rows()


if __name__ == "__main__":
    unittest.main()
