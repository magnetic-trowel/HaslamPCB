# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""tools/research/physics/evaluator_noise.py: the text transformations leave the board's copper as it is."""
import math
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools/research/physics"))
import evaluator_noise as N  # noqa: E402
import evaluator_noise_read as R  # noqa: E402

U = "0000000{}-1111-2222-3333-444444444444"
SEG = '\t(segment\n\t\t(start {} {})\n\t\t(end {} {})\n\t\t(width 0.25)\n\t\t(layer "F.Cu")\n\t\t(net "{}")\n\t\t(uuid "{}")\n\t)'
BOARD = "\n".join(['(kicad_pcb', '\t(version 20260206)', '\t(generator "pcbnew")', '\t(layers\n\t\t(0 "F.Cu" signal)\n\t)',
                   SEG.format(0, 0, 10, 0, "GND", U.format(1)), SEG.format(1, 1, 4, 5, "Net-(U1-SW)", U.format(2)),
                   SEG.format(7, 7, 7.1, 7, "GND", U.format(3)), "\t(embedded_fonts no)", ")", ""])


def segments(text):
    from haslam.board import sexpr
    t = sexpr.parse(text)
    return [(tuple(map(float, sexpr.first(s, "start")[1:])), tuple(map(float, sexpr.first(s, "end")[1:])), sexpr.value(s, "net"),
             sexpr.value(s, "uuid")) for s in sexpr.kids(t, "segment")]


def test_split_keeps_each_net_length_and_line():
    a, b = segments(BOARD), segments(N.split_tracks(BOARD))
    assert len(b) > len(a) and len({s[3] for s in b}) == len(b)
    for net in ("GND", "Net-(U1-SW)"):
        la, lb = (sum(math.dist(p, q) for p, q, n, _ in s if n == net) for s in (a, b))
        assert lb == pytest.approx(la, abs=1e-5)
    assert all(abs((q[1] - p[1]) * 3 - (q[0] - p[0]) * 4) < 1e-4 for p, q, n, _ in b if n == "Net-(U1-SW)")


def test_relabel_renames_auto_nets_and_uuids_only():
    a, b = segments(BOARD), segments(N.relabel(BOARD))
    assert sorted(s[:2] for s in a) == sorted(s[:2] for s in b)
    want = {(p, q, N.new_net(n) if n.startswith("Net-(") else n, N.new_uuid(u)) for p, q, n, u in a}
    assert set(b) == want
    assert R.relabelled(f"decap:Net-(U1-SW):{U.format(1)}") == f"decap:{N.new_net('Net-(U1-SW)')}:{N.new_uuid(U.format(1))}"


def test_common_bias_cancels_in_a_pair(tmp_path):
    """Two layouts that a variant scales alike: the single noise is the bias, the pair's is zero."""
    import json
    rec = lambda x, y: dict(boards={"a": dict(variants=dict(same=dict(loss=dict(loss_mW=x)), turn45=dict(loss=dict(loss_mW=1.1 * x)))),  # noqa: E731
                                    "b": dict(variants=dict(same=dict(loss=dict(loss_mW=y)), turn45=dict(loss=dict(loss_mW=1.1 * y))))})
    f = tmp_path / "b.json"
    f.write_text(json.dumps(rec(2.0, 3.0)))
    single, pair, _, _ = R.collect([str(f)])
    assert [round(z[0], 6) for z in single["rail loss mW", "turn45"]] == [round(math.log(1.1), 6)] * 2
    assert pair["rail loss mW", "turn45"][0][0] == pytest.approx(0, abs=1e-12)
