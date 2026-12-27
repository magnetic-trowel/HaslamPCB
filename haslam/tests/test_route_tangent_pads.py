# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Physical drill alternatives sharing a logical pin still need real copper."""
import pytest
from shapely.geometry import box

import critical_fixtures as fixtures
from haslam.board import pcbnew_io
from haslam.board.kicad_file import load
from haslam.route import constraints, lastmile, repair
from haslam.route.critical_space import Space


def test_pad_join_respects_tangency_and_real_overlap():
    first = box(0, 0, 1, 1)
    edge = box(.4, 1, 1.4, 2)
    assert constraints.pad_join(first, edge, curved=False)
    assert not constraints.pad_join(first, edge, curved=True)
    assert constraints.pad_join(first, box(.4, .999999, 1.4, 2), curved=True)
    assert not constraints.pad_join(first, box(.4, 1.000001, 1.4, 2), curved=False)


@ pytest.mark.kicad
@ pytest.mark.skipif(not pcbnew_io.available(), reason="no Python with pcbnew")
def test_alternate_holes_need_a_bridge_and_lastmile_provides_it(tmp_path):
    extra = []
    for i, (name, spacing) in enumerate((("Square", 1.6), ("Round", 1.6), ("Overlap", 1.59))):
        extra.append((f"X{i}", "dual pitch", name, 104.0 + 7*i, 125.0, 0.,
                      [("1", name, x, y, 1.6, 1.6, "thru_hole", .8, "", "passive")
                       for x, y in ((0, 0), (.67, spacing))], (2., 2.5)))
    p = fixtures.write_board(tmp_path, extra=extra)
    text = p.read_text()
    start = text.index('(property "Reference" "X1"')
    text = text[:start] + text[start:].replace('thru_hole rect', 'thru_hole roundrect').replace(
        '(size 1.6 1.6)', '(size 1.6 1.6) (roundrect_rratio 0.15625)')
    p.write_text(text)

    def counts(board):
        items = pcbnew_io.copper_items(board, clusters=True)["items"]
        return {net: len({item["cluster"] for item in items if item["net"] == net})
                for net in ("Square", "Round", "Overlap")}

    expected = counts(p)
    assert expected == {"Square": 1, "Round": 2, "Overlap": 1}
    info = pcbnew_io.export_dsn(p, tmp_path / "fixture.dsn")
    sp = Space(load(p), info)
    assert {n: len(lastmile.parts(sp, {}, n)) for n in expected} == expected
    assert {n: len(repair.net_clusters(n, info, {}, [], sp.plan.copper)) for n in expected} == expected
    out = tmp_path / "out.kicad_pcb"
    result = lastmile.close(p, info, sp.plan, [], out, nets=list(expected), rip=False)
    assert result["joined"] == 1 and not result["ripped"]
    assert counts(out) == dict.fromkeys(expected, 1)
