# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""No KiCad required. Exercise deterministic labels, geometry and snapshot guards."""
import itertools
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image
import shapely as sh

import render9 as r


def board(width=10):
    panel = sh.box(0, 0, width, 10)
    part = sh.box(1, 1, 2, 2)
    holes = [sh.Point(0, 5).buffer(1)]
    inks = [([panel], r.BACK, 200), ([], r.PART, 35),
            ([part], r.PART, 255), ([], r.PART, 235)]
    return r.Scene(panel, "f"*64, ["F.Cu", "B.Cu"], inks, [("J1", 0, 5)],
                   holes, {"J1.1": [part]}, 0, 0)


class RendererTests(unittest.TestCase):
    def test_dense_labels_are_disjoint_and_avoid_drills(self):
        refs = [(f"R{i}", 120+i, 99+i) for i in range(12)]
        holes = [(90, 80, 140, 125), (0, 0, 70, 15)]
        placed = r.labels(refs, holes, 310, 230, 18)
        self.assertEqual(placed, r.labels(list(reversed(refs)), holes, 310, 230, 18))
        self.assertCountEqual([p[0] for p in placed], [p[0] for p in refs])
        boxes = [sh.box(*p[-1]) for p in placed]
        self.assertTrue(all(a.disjoint(b) for a,b in itertools.combinations(boxes, 2)))
        self.assertTrue(all(a.disjoint(sh.box(*h)) for a in boxes for h in holes))

    def test_half_hole_cutout_and_reference(self):
        img, refs = r.viewport(board(), 280, 240, 20, (5, 5))
        self.assertEqual(refs, ["J1"])
        self.assertEqual(img.getpixel((45, 120)), (255, 255, 255))
        self.assertEqual(img.getpixel((23, 120)), (255, 255, 255))
        self.assertNotEqual(img.getpixel((100, 120)), (255, 255, 255))

    def test_saved_hash_and_geometry_audit(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            spec = path / "panels.json"
            out = path / "plate.png"
            row = {"path": "private.kicad_pcb", "status": "Rejected", "arm": "Test"}
            doc = {"title": "Exhibit", "panels": [row], "focus": ["J1.1"]}
            spec.write_text(json.dumps(doc))
            with patch.object(r, "scene", return_value=board(50)) as parse:
                r.render(spec, out)
                parse.assert_called_once_with(path / row["path"])
            with Image.open(out) as im:
                self.assertEqual(im.width, r.WIDTH)
                im.verify()
            audit = (path / "plate-audit.json").read_text()
            self.assertNotIn("private", audit)
            parsed = json.loads(audit)
            self.assertGreater(parsed["zoom_px_per_mm"], parsed["px_per_mm"])
            self.assertEqual(parsed["panels"][0]["sha256"], "f"*64)
            self.assertEqual(parsed["panels"][0]["status"], "Rejected")
            self.assertEqual(parsed["panels"][0]["refs"], ["J1"])
            for key, val in [("sha256", "a"*64), ("focus", ["U2.5"])]:
                with self.subTest(key=key):
                    spec.write_text(json.dumps({**doc, "panels":[{**row, key:val}]}))
                    with patch.object(r, "scene", return_value=board(50)), self.assertRaises(ValueError):
                        r.render(spec, out)


if __name__ == "__main__":
    unittest.main()
