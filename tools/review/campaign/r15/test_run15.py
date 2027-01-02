# SPDX-License-Identifier: GPL-3.0-or-later
"""Receipt-only regressions. No CAD, network or model calls."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest

from runalternate15 import advice


def pair(temp, first="a", other="b", same=False, collision=False):
    path=Path(temp)
    original=dict(id="a",place={"U":[1,2,90]})
    proposed=dict(id="b",place={"U":[1 if same else 3,2,90]})
    # The named alternative can differ from the second ID in a ranked menu.
    menu=[original,dict(id="c",place={"U":[4,2,90]}),proposed]
    if collision:
        menu.append(proposed)
    plan=dict(alternatives=menu,exit_plan=dict(route_order=["a","c","b"],
              advice=dict(relative_to=first,alternative=other)))
    (path/"plan.json").write_text(json.dumps(plan))
    (path/"decision.json").write_text(json.dumps(original))
    return advice(path)


class OriginalAdvice(unittest.TestCase):
    def test_use_frozen_id(self):
        with TemporaryDirectory() as temp:
            _,choice=pair(temp)
            self.assertEqual(choice["id"],"b")

    def test_unusable_offer(self):
        for options in (dict(first="c"),dict(other="a"),dict(other="d"),
                        dict(same=True),dict(collision=True)):
            with self.subTest(**options), TemporaryDirectory() as temp:
                with self.assertRaises(ValueError):
                    pair(temp,**options)


if __name__=="__main__":
    unittest.main()
