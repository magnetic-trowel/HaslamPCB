# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""board_spec.py (edge-anchored board.json) and size_search.py's outline arithmetic; no KiCad needed."""
import importlib.util
from pathlib import Path

SCRIPTS = Path(__file__).parents[1] / "scripts"


def _load(name):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_anchors_follow_the_outline():
    bs = _load("board_spec")
    spec = {"outline": [80, 55], "holes": {"inset": 3.5},
            "fixed": {"J1": {"edge": "west", "along": 0.5, "inset": 5, "rot": 90},
                      "J2": {"edge": "east", "along": 0.5, "inset": 4},
                      "J3": {"edge": "south", "along_mm": 10, "inset": 3},
                      "J4": {"x": 20, "y": 20}},
            "seed_area": {"margin": 10}, "keepouts": [{"edge": "north", "depth": 5, "from": 0.25, "to": 0.75}]}
    a = bs.resolve(spec)
    assert a["holes"] == [[3.5, 3.5], [76.5, 3.5], [3.5, 51.5], [76.5, 51.5]]
    assert (a["fixed"]["J1"]["x"], a["fixed"]["J1"]["y"]) == (5, 27.5)
    assert (a["fixed"]["J2"]["x"], a["fixed"]["J2"]["y"]) == (76, 27.5)
    assert (a["fixed"]["J3"]["x"], a["fixed"]["J3"]["y"]) == (10, 52)
    assert (a["fixed"]["J4"]["x"], a["fixed"]["J4"]["y"]) == (20, 20)            # absolute entries untouched
    assert a["seed_area"] == [10, 10, 70, 45] and a["keepouts"][0]["rect"] == [20, 0, 60, 5]
    b = bs.resolve(spec, (100, 70))
    assert (b["fixed"]["J2"]["x"], b["fixed"]["J2"]["y"]) == (96, 35) and b["holes"][3] == [96.5, 66.5]
    assert spec["holes"] == {"inset": 3.5}                                        # the input is not modified


def test_size_search_outline_keeps_aspect_and_density():
    ss = _load("size_search")
    w, h = ss.outline_for(1000.0, 80 / 55, 0.25)
    assert abs(w / h - 80 / 55) < 0.05 and 1000 / (w * h) <= 0.25 and 1000 / ((w - 1) * (h - 1)) > 0.24


def test_a_part_fixed_on_an_edge_gets_that_edge():
    """edge_anchor: a USB receptacle at the east edge of 60 x 30 mm stays at it at 71 x 36 mm."""
    bs = _load("board_spec")
    a = bs.edge_anchor(55.5, 15, (50, 10, 59.6, 20), 60, 30, faces="east", connector=True)
    assert a == {"edge": "east", "inset": 4.5, "along": 0.5}
    s = bs.resolve({"outline": [60, 30], "fixed": {"J2": {"x": 55.5, "y": 15, "rot": 90, **a}}}, (71, 36))
    assert (s["fixed"]["J2"]["x"], s["fixed"]["J2"]["y"]) == (66.5, 18)
    # in a corner: its distance from both edges is kept
    a = bs.edge_anchor(50, 5, (45, 0.5, 59.5, 9), 60, 30, faces="east", connector=True)
    s = bs.resolve({"outline": [60, 30], "fixed": {"J2": {"x": 50, "y": 5, **a}}}, (71, 36))
    assert (s["fixed"]["J2"]["x"], s["fixed"]["J2"]["y"]) == (61, 5)
    a = bs.edge_anchor(50, 25, (45, 21, 59.5, 29.5), 60, 30, faces="east", connector=True)
    s = bs.resolve({"outline": [60, 30], "fixed": {"J2": {"x": 50, "y": 25, **a}}}, (71, 36))
    assert (s["fixed"]["J2"]["x"], s["fixed"]["J2"]["y"]) == (61, 31)
    # a sensor near an edge, a connector in the middle: coordinates mean what they say
    assert bs.edge_anchor(3, 15, (0.5, 13, 5, 17), 60, 30) == {}
    assert bs.edge_anchor(30, 15, (25, 12, 35, 18), 60, 30, faces="east", connector=True) == {}


def test_edge_mark_reads_the_drawn_board_edge():
    bs = _load("board_spec")
    pads = [(-3, -2), (3, -2)]
    assert bs.edge_mark(["PCB Edge"], [(-6, 4, 6, 4)], pads) == ("south", 4)
    assert bs.edge_mark(["PCB Edge"], [(-6, 4, 6, 4), (-6, 5, 6, 5)], pads) is None      # which one is it
    assert bs.edge_mark(["REF**"], [(-6, 4, 6, 4)], pads) is None
