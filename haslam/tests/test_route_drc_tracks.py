# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Every independent clearance conflict survives changes in track UUIDs."""
import uuid

import pytest

from haslam.route import drc


def coupon(order):
    lines = ['(kicad_pcb (version 20240108) (generator "haslam")',
             '(layers (0 "F.Cu" signal) (31 "B.Cu" signal) (44 "Edge.Cuts" user))',
             '(net 0 "") (net 1 "rail") (net 2 "other")']
    labels = {}
    for i in order:
        tag = str(uuid.UUID(int=10 * order[0] + len(labels) + 1))
        labels[tag] = i
        x, y, end = (3*i, 1.32, 3*i+1) if i else (1, 1, 12)
        lines.append(f'(segment (start {x} {y}) (end {end} {y}) (width 0.25) '
                     f'(layer "F.Cu") (net {2 if i else 1}) (uuid "{tag}"))')
    return "\n".join(lines + [")"]), labels


@ pytest.mark.kicad
def test_track_conflict_pairs_are_order_independent(tmp_path):
    try:
        drc.kicad_cli()
    except drc.DrcError:
        pytest.skip("KiCad CLI unavailable")
    board = tmp_path / "board.kicad_pcb"
    board.with_suffix(".kicad_dru").write_text('(version 1)\n(rule "gap" (constraint clearance (min 0.2mm)))\n')
    for order in ((0, 1, 2, 3), (3, 2, 1, 0), (1, 0, 3, 2)):
        text, labels = coupon(order)
        board.write_text(text)
        report = drc.run(board, tmp_path / "drc.json", cache=False)
        conflicts = [tuple(sorted(labels[item["uuid"]] for item in row["items"]))
                     for row in report["violations"] if row["type"] == "clearance"]
        assert sorted(conflicts) == [(0, 1), (0, 2), (0, 3)]
