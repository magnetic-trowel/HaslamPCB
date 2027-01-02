# SPDX-License-Identifier: GPL-3.0-or-later
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from saved_menus14 import roster, portfolio_set, verify_roster


class RosterCoverage(TestCase):
    def test_reconcile_unopposed_and_both_versions_on_each_draft(self):
        from charge_front14 import client_coverage
        ledger={("blank","a-1"):False,("blank","a-2"):True,
                ("edit","ok"):True,("edit","empty"):False}
        rows=[dict(kind="blank",board="a",seed=1,status="unopposed",version="0.12.4")]
        for model in ("primary","union"):
            rows.append(dict(kind="blank",board="a",seed=2,version="0.12.4",thermal=model))
            for v in ("0.11.0","0.12.4"):
                rows.append(dict(kind="edit",study="edit-ok",version=v,thermal=model))
        client_coverage(ledger,rows)
        with self.assertRaisesRegex(ValueError,"duplicate"):
            client_coverage(ledger,rows[:-1]+[rows[1]])
        with self.assertRaisesRegex(ValueError,"unmatched"):
            client_coverage(ledger,rows[1:])
        with self.assertRaisesRegex(ValueError,"unmatched"):
            client_coverage(ledger,rows[:-1]+[dict(rows[-1],study="edit-empty")])

    def test_exact_evidence_not_a_fixed_number_of_rankings(self):
        with TemporaryDirectory() as w:
            root = Path(w)
            (root/"controls.json").write_text(json.dumps([{"study": str(i)} for i in range(27)]))
            index = list(roster(root))
            results = []
            for i, (kind, path) in enumerate(index):
                path.mkdir(parents=True)
                file, record = "screen.json", {"order": ["a","b"]}
                if i < 2:
                    file, record = "solo.json", {"offers":["a"]}
                if i == 24:
                    file, record = "no-pair.json", {"eligible":[],"reason":"no routed alternatives"}
                (path/file).write_text(json.dumps(record))
                results.append(dict(kind=kind, case=path.name,
                                    status="held" if file=="screen.json" else "unopposed"))
            self.assertEqual(sum(portfolio_set(root).values()), 48)
            verify_roster(root, results)
            with self.assertRaisesRegex(ValueError,"unmatched"):
                verify_roster(root, results[1:]+[results[-1]])
            with self.assertRaisesRegex(ValueError,"unmatched"):
                verify_roster(root, [dict(results[0],status="held"),*results[1:]])
            (index[0][1]/"screen.json").write_text('{"order":["a","b"]}')
            with self.assertRaisesRegex(ValueError,"contradictory"):
                portfolio_set(root)
