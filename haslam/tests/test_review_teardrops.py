# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Enabled generators and saved generated copper are separate observations."""
import json
from pathlib import Path

import pytest

from haslam.review.dc import Snapshot
from haslam.review.fills import read_saved_copper
from test_review_dc import pad, pcb, track
from test_review_r8assist import command, fixture

parametrize = pytest.mark.parametrize


def test_enabled_item_never_invents_copper(tmp_path, capsys):
    args = fixture(tmp_path)
    source = Path(args[0])
    plain = command(capsys, args)
    assert "teardrops" not in plain
    source.write_text(source.read_text().replace('(net "V")', '(net "V")(teardrops(enabled yes))', 1))
    report = command(capsys, args + ["--assist", "--refine"])
    evidence = report["teardrops"]
    assert evidence["enabled_items"] == 1 and evidence["enabled_by_kind"] == {"pad": 1}
    assert evidence["enabled_nets"] == ["V"]
    assert evidence["generated_zones"] == evidence["generated_with_fill"] == 0
    assert report["results"]["V"]["loss_W"] == plain["results"]["V"]["loss_W"]
    path = tmp_path/"report.json"
    path.write_text(json.dumps(report))
    for mode in ("--next", "--actions", "--summary"):
        view = command(capsys, ["--report", str(path), mode])
        assert "KiCad" in view["teardrops"]["action"] and view["teardrops"]["enabled_items"] == 1
    staged = command(capsys, [str(source), "--report", str(path), "--variant",
                              report["assist"]["variants"][0]["id"], "--stage", str(tmp_path/"copy")])
    assert staged["parent_teardrops"] == evidence
    assert staged["pending"][0] == evidence["action"]
    assert read_saved_copper(tmp_path/"copy/board.kicad_pcb").teardrops == evidence


def test_legacy_net_codes_and_disabled_defaults(tmp_path):
    board = tmp_path/"legacy.kicad_pcb"
    board.write_text("""(kicad_pcb (version 20240108)
      (layers (0 "F.Cu" signal)(31 "B.Cu" signal)) (net 1 "P")
      (general (legacy_teardrops yes))
      (setup (teardrops (enabled yes)))
      (via (net 1)(teardrops(enabled no)))
      (zone (net 1)(layer "F.Cu")(name "teardrop"))
      (zone (net 1)(layer "F.Cu")(keepout)(attr(teardrop(type padvia)))))""")
    assert read_saved_copper(board).teardrops is None
    board.write_text(board.read_text().replace("(enabled no)", "(enabled yes)"))
    evidence = read_saved_copper(board).teardrops
    assert evidence["enabled_by_kind"] == {"via": 1} and evidence["enabled_nets"] == ["P"]
    assert evidence["generated_zones"] == 0


@parametrize("fill", [False, True])
def test_generated_alone_counts_only_readable_fill(tmp_path, fill):
    pts = "(pts(xy 0 -.4)(xy 0 .4)(xy 2 .1)(xy 2 -.1))"
    zone = f'(zone (net "V")(layer "F.Cu")(attr(teardrop(type padvia)))(polygon {pts})'
    if fill:
        zone += f"(filled_polygon {pts})"
    objects = pad("A", 0)+pad("B", 11)+track(0, 11, .2)
    board = Snapshot(pcb(tmp_path, objects+zone+")"))
    evidence = board.saved.teardrops
    assert evidence["enabled_items"] == 0 and evidence["generated_zones"] == 1
    assert evidence["generated_nets"] == ["V"] and evidence["generated_with_fill"] == int(fill)
    assert bool(board.saved.layers[0].polygons) is fill
    assert board.saved.layers[0].status == ("saved_unverified" if fill else "absent")
