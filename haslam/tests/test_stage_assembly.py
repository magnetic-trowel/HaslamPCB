# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
from types import SimpleNamespace as NS
import pytest
from shapely.geometry import box
from haslam.stage import assembly, escape, exposed
from haslam.board.model import Footprint, Pad, Board, Rules, Stackup


def example():
    b = Board("", 0, rules=Rules(), stackup=Stackup(["F.Cu", "B.Cu"], [0.035, 0.035], [1.53], [4.2]))
    f = Footprint("U1", "PKG", "lib:QFN", "abc", 0, 0, 0, "F", False)
    f.pads = [
        Pad(k, n, "smd", "rect", (2, 2), x, 0, 0, x, 0, ["F.Cu"], pinfunction=s)
        for k, n, x, s in [("9", "G", 0, "E_GND"), ("10", "SW", 3, "E_SW"), ("2", "G", 6, "PGND")]
    ]
    b.footprints.append(f)
    cells = [dict(controller="abc", kind="commutation_cell", gnd="G", sw="SW")]
    row = dict(
        ref="U1",
        value="PKG",
        lib_id="lib:QFN",
        pad="9",
        net="G",
        decision="allow",
        role="return",
        pdf="vendor datasheet",
        revision="A",
        pages=[3, 11],
        mask_paste="split windows",
        vendor_vias="required",
        treatment="open",
        fab_source="fab job 1",
        assembly_source="assembly job 1",
        drill_mm=0.2,
        diameter_mm=0.4,
        min_new=1,
        max_new=2,
    )
    return b, cells, row


def policy(b, c, rows, **kw):
    return assembly.permissions(b, intent={"knobs": {"stage": dict(exposed_pads=rows, **kw)}}, cells=c)


def test_approval_is_per_pad_and_checked_again_after_placement():
    b, c, e = example()
    a = policy(b, c, [e])
    assert list(a) == [("U1", "9", "G")]
    assert assembly.check_board(b, a) and not assembly.check_board(b, a, complete=False)
    v = NS(x=0, y=0, net="G", size=0.4, drill=0.2, type="through")
    b.vias = [v]
    assert not assembly.check_board(b, a)
    d = list(exposed.stage_evidence(b, c, {"G": {"B.Cu": [box(-3, -3, 3, 3)]}}))
    assert d[0]["holes"][0]["fill_mm2"] == {"B.Cu": 36.0}
    assert d[0]["plane_candidate"] and not d[0]["authorizes_new_holes"] and not d[1]["plane_candidate"]
    v.x = 6
    assert assembly.check_board(b, a)
    v.x = 0
    v.drill = 0.25
    assert assembly.check_board(b, a)
    v.drill = 0.2
    b.vias = [v] * 3
    assert assembly.check_board(b, a)
    obstacles = escape.obstacles(b, {}, "G", box(-9, -9, 9, 9), allow_vip=a, via_spec=(0.4, 0.2))
    assert [p.number for k, p, _, _ in obstacles["F.Cu"] if k == "via_keepout"] == ["2"]


def test_max_new_counts_only_the_vias_the_stage_adds():
    b, c, e = example()
    a = policy(b, c, [e])
    via = lambda x: NS(x=x, y=0, net="G", size=0.4, drill=0.2, type="through")
    before = NS(vias=[via(-0.5), via(0.5)])
    b.vias = [via(-0.5), via(0.5), via(0)]
    assert assembly.check_board(b, a, complete=False)                      # three in a pad approved for two
    assert not assembly.check_board(b, a, before, complete=False)         # two were the design's
    assert not assembly.check_board(b, a, before)                          # and one new meets min_new = 1
    b.vias = [via(-0.5), via(0.5), via(0), via(0.25), via(-0.25)]
    assert assembly.check_board(b, a, before, complete=False)              # three new: over max_new
    b.vias = [via(-0.5), via(0.5)]
    assert assembly.check_board(b, a, before) == [("U1", "9", "insufficient")]   # the design's do not count
    assert not assembly.check_board(b, False, before, complete=False)     # forbid: nothing new, nothing judged
    assert assembly.check_board(b, False, complete=False)


@pytest.mark.parametrize(
    "edit",
    [
        dict(pages=[]),
        dict(assembly_source="unknown"),
        dict(fab_source=None),
        dict(value="wrong"),
        dict(lib_id="other"),
        dict(drill_mm=-0.1),
        dict(pad="10", net="SW"),
        dict(vendor_vias="forbidden"),
        dict(decision=True),
    ],
)
def test_incomplete_or_wrong_scope_never_grants_access(edit):
    b, c, e = example()
    assert not policy(b, c, [dict(e, **edit)])
    assert not policy(b, c, [e, e])
    assert not policy(b, c, [e], via_in_pad="forbid")


def test_board_spec_compiler_does_not_promote_suggestions_to_grants(monkeypatch):
    from pathlib import Path

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "tools/research/physics"))
    from intent_from_spec import compile_spec
    from haslam.intent.objective import load

    b, c, e = example()
    packet = assembly.questions(b, dict(structures=c))
    assert "PDF" in packet["prompt"]
    summary = dict(parts=packet["parts"], assembly_review=packet)
    for rows, approved in [
        ([], False),
        ([dict(e, assembly_source="")], False),
        ([dict(e, pad="10", net="SW")], False),
        ([e], True),
    ]:
        it, _ = compile_spec(dict(assembly=dict(exposed_pads=rows)), summary)
        load(dict(it))
        assert bool(assembly.permissions(b, intent=it, cells=c)) == approved
        assert it["provenance"]["pending_package_reviews"] == ["U1"]  # second pad still unanswered
