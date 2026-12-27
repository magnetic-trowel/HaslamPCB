# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""New round caps at mixed-width junctions must clear pads and preserve limits."""
from types import SimpleNamespace as NS

import pytest

from haslam.board.model import Track
from haslam.route import junctions as j


def issue(uid, kind="shorting_items"):
    return dict(type=kind, severity="error", items=[dict(uuid=uid), dict(uuid="pad")])


def test_only_removing_real_errors_passes():
    a, b, c = issue("a"), issue("b"), issue("c")
    opens = [issue("a", "unconnected_items")]
    old = dict(violations=[a, b], unconnected_items=opens)
    assert j.improved(old, dict(violations=[a], unconnected_items=opens), {"V"})
    assert not j.improved(old, old, {"V"})
    assert not j.improved(old, dict(violations=[c]), {"V"})
    assert not j.improved(old, dict(violations=[], unconnected_items=[issue("b", "unconnected_items")]), {"V"})
    assert not j.improved(old, dict(violations=[], unconnected_count=3), {"V"})


def test_unchanged_net_ambiguity():
    def pair(net, anchor):
        return [dict(items=[dict(description=f"Track [{net}] on F.Cu", uuid=anchor),
                            dict(description=f"Pad 2 [{net}] of U1 on F.Cu", uuid="p")])]
    old = dict(violations=[issue("a")], unconnected_items=pair("A", "b"))
    new = dict(violations=[], unconnected_items=pair("A", "c"))
    assert j.improved(old, new, {"V"})
    assert not j.improved(old, new, {"A"})
    assert not j.improved(old, dict(unconnected_items=pair("Z", "c")), {"V"})


def setup_case(monkeypatch, tmp_path, *, need=.3332, minimum=.127, locked=False,
               join=True, pad=True, adjacent_net="V", member=True):
    staged = tmp_path / "board.kicad_pcb"
    original = tmp_path / "input.kicad_pcb"
    dest = tmp_path / "candidate.kicad_pcb"
    block = '(segment (start 0 0) (end 0 0.5881) (width 2.05) (layer "F.Cu") (uuid "wide"))'
    staged.write_bytes(f"(kicad_pcb\r\n\t{block}\r\n)".encode())
    original.write_text("(kicad_pcb\n)")
    tracks = [Track("wide", "V", "F.Cu", 2.05, (0, 0), (0, .5881), locked=locked)]
    if join:
        tracks.append(Track("thin", adjacent_net, "F.Cu", .3332, (0, 0), (3, 0)))
    plan = NS(classes={"p": NS(limits={"F.Cu": (.127, None)})},
              net_class={"V": "p"}, current_nets={"V": need} if member else {}, min_width=.127)
    monkeypatch.setattr(j, "load", lambda path: NS(tracks=tracks))
    monkeypatch.setattr(j, "BoardVias", NS(of=lambda *a: NS(track=lambda *a: (2.05, minimum, None))))
    conflicts = [(NS(kind="pad" if pad else "track"), -.06864627396, .15),
                 (NS(kind="corridor"), -1, .15)]
    monkeypatch.setattr(j, "Space", lambda *a, **kw: NS(track_violations=lambda *a: conflicts))
    return original, staged, staged, dest, dict(violations=[issue("wide")]), {}, plan, set()


def test_largest_passing_width_changes_only_numeric_token(monkeypatch, tmp_path):
    args = setup_case(monkeypatch, tmp_path)
    changes = j.propose(*args)
    assert changes["wide"]["width"] == 1.608707
    assert args[3].read_bytes() == args[1].read_bytes().replace(b"2.05", b"1.608707")


@ pytest.mark.parametrize("kwargs", [dict(need=1.7), dict(minimum=1.7), dict(locked=True),
                                    dict(join=False), dict(pad=False), dict(adjacent_net="G"),
                                    dict(member=False)])
def test_cannot_touch(monkeypatch, tmp_path, kwargs):
    args = setup_case(monkeypatch, tmp_path, **kwargs)
    assert not j.propose(*args)
    assert not args[3].exists()


def test_source_and_explicit_fixed_are_immutable(monkeypatch, tmp_path):
    args = setup_case(monkeypatch, tmp_path)
    args[-1].add("wide")
    assert not j.propose(*args)
    args[-1].clear()
    args[0].write_bytes(args[1].read_bytes())
    assert not j.propose(*args)
    assert not args[3].exists()
