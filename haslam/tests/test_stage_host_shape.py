# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""An alternative canvas is justified by geometry alone."""
from types import SimpleNamespace

import shapely as sh

from haslam.stage import integrate, switching


def test_rotated_fit_and_wide_hosts_keep_the_original_search(monkeypatch):
    seen = []

    def pose(board, module):
        seen.append(board)
        return SimpleNamespace(inside=board, cy_all=module["body"], why=None)

    monkeypatch.setattr(integrate, "StagePose", pose)
    body = sh.box(-1, -2, 19, 31)
    narrow = sh.box(128, 12, 174, 31)
    for key in ("host_poses", "current_path_poses"):
        assert switching.host_envelope(narrow, {key: [[0, 0, 90]]}) is None
    assert not seen
    assert switching.host_envelope(sh.box(50, 60, 100, 110), {"body": body}) is None
    assert switching.host_envelope(sh.box(50, 60, 83, 80), {"body": body}) is None
    assert switching.host_envelope(narrow, {"body": body}) == (19, 46)
    assert switching.host_envelope(narrow, {"body": sh.box(-2, -1, 31, 19)}) == (46, 19)


def test_initial_rigid_seed_uses_actual_grid_offsets_and_rotations(tmp_path):
    import json
    from haslam.stage import macro
    rect = (-1, 1, -1, 1)
    rot = SimpleNamespace(g_own=rect, g_board=rect, g_own_rects=(), g_opp=(), g_boards=(), g_thru=())
    turns = [[(i+q) % 4 for q in range(4)] for i in range(4)]
    parts = [SimpleNamespace(ref=k, movable=True, rots=[rot]*4, turn=turns, s=1) for k in ("U", "L")]
    problem = SimpleNamespace(g=.1, parts=parts, cover=[(0, 22, 0, 11)])

    def layout(x):
        return dict(anchor=dict(ref="U"), slots=[dict(ref="L", pose=dict(x=x, y=1.7, rot=0))])

    name = "first.module.json"
    (tmp_path/name).write_text(json.dumps(layout(1.2)))
    # 0.94 mm rounds down to 9 grid cells. After a quarter turn its
    # board box is exactly 11 cells high and fits the narrow host.
    alternatives = {name: [("second.module.json", layout(.94))]}
    choices, macros = [], []
    assert macro.add_module_layouts(problem, macros, tmp_path, rigid=True,
                                    alternatives=alternatives, selections=choices) == 1
    assert choices[0]["selected"] == "second.module.json"
    assert choices[0]["quarter_turns"] == [1, 3]
    assert choices[0]["rejected"][0]["module"] == name
    assert macros[0].layouts[0].offsets[1] == (9, 17, 0)
    assert len(alternatives[name]) == 1
    problem.cover = [(0, 22, 0, 22)]
    assert macro.choose_rigid(problem, [], [(name, layout(1.2)), *alternatives[name]])["selected"] == name
    problem.cover = [(0, 8, 0, 8)]
    assert macro.choose_rigid(problem, macros, [(name, layout(1.2))])["selected"] is None
    assert macros[0].layouts[0].offsets[1] == (9, 17, 0)
