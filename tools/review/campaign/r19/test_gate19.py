# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with the campaign referee on PYTHONPATH."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import grade_queue as queue


class EmptySlate(TestCase):
    def test_absent_candidate_has_no_automatic_vote(self):
        with TemporaryDirectory() as tmp, patch.object(queue.lock,"seal") as seal:
            root=Path(tmp)
            (root/"plan").mkdir()
            controls=[dict(board=b,seed=s,arm="human") for b in ("a","b") for s in (3,5)]
            queue.lock.write(root/"plan/humans.json",controls)
            dst=root/"nominations.json"
            src=root/"automatic.json"
            queue.lock.write(src,[])
            with self.assertRaisesRegex(ValueError,"empty"):
                queue.bind(root,src,dst)
            with self.assertRaisesRegex(ValueError,"unmatched"):
                queue.bind(root,src,dst,"other")
            queue.bind(root,src,dst,"a")
            seal.assert_called_once_with(controls[:2])
            self.assertEqual(queue.lock.read(dst),controls[:2])
            with self.assertRaisesRegex(ValueError,"changed"):
                queue.bind(root,src,dst,"b")
