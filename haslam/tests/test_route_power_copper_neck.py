# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Selective necks (power_copper neck="selective"): a small two-terminal part's lands keep their necks only when the
copper power copper would give them without necks fails the tombstone judge, the rule tombstone_check applies to the
finished board (haslam.route.tombstone, one implementation for both)."""
import importlib.util
from pathlib import Path

import pytest

import critical_fixtures as F
from haslam.route import power_copper as pc
from haslam.route import tombstone as TS

REPO = Path(__file__).resolve().parents[2]
SEG = '\t(segment\n\t\t(start {} {})\n\t\t(end {} {})\n\t\t(width 0.25)\n\t\t(layer "F.Cu")\n\t\t(net "{}")\n\t\t(uuid "{}")\n\t)\n'


def test_neck_mode():
    assert pc.neck_mode(True) == pc.neck_mode(None) == pc.neck_mode("all") == "all"
    assert pc.neck_mode(False) == pc.neck_mode("none") == pc.neck_mode("off") == "none"
    assert pc.neck_mode("Selective") == "selective"
    with pytest.raises(ValueError):
        pc.neck_mode("some")


def test_tombstone_check_uses_the_shared_judge():
    path = REPO / "tools/research/llm-design/synth/scripts/tombstone_check.py"
    spec = importlib.util.spec_from_file_location("tombstone_check", path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    assert Path(m.judge.__code__.co_filename).resolve() == Path(TS.__file__).resolve()


def test_pair_necks_follows_the_judge():
    solid, track = TS.attachment("solid", "GND"), TS.attachment(tracks=1, track_w_mm=0.25)
    assert not pc.pair_necks(solid, TS.attachment("solid", "VCC"), 0.8)       # both poured: no neck
    assert pc.pair_necks(solid, track, 0.8)                                   # one poured: neck
    assert not pc.pair_necks(track, TS.attachment(tracks=1, track_w_mm=0.3), 0.8)
    assert not pc.pair_necks(TS.attachment("thermal", spokes_w_mm=0.6), track, 0.8)   # hand soldering: reliefs


def _board(tmp_path):
    """The critical fixture with tracks into C2 (0805, +3V3 / GND: both nets grow copper) and the pull-up R9 (0402,
    VIN / a signal: only the VIN side grows)."""
    from haslam.board.kicad_file import load
    p = F.write_board(tmp_path, extra=(F.PULLUP,))
    b = load(p)
    pads = {(f.ref, q.number): (q.x, q.y) for f in b.footprints for q in f.pads}
    s = p.read_text()
    i = s.rindex("\t(embedded_fonts no)")
    add, k = "", 0
    for ref, num, net, dx, dy in (("C2", "1", "+3V3", 0.0, 3.0), ("C2", "2", "GND", 0.0, -3.0),
                                  ("R9", "1", "VIN", -2.5, 0.0), ("R9", "2", "Net-(R9-Pad2)", 2.5, 0.0)):
        x, y = pads[(ref, num)]
        k += 1
        add += SEG.format(x, y, x + dx, y + dy, net, f"0000000a-0000-0000-0000-{k:012d}")
    p.write_text(s[:i] + add + s[i:])
    return p, load(p)


def _pc(p, b, neck):
    return pc.PowerCopper(p, dict(vias=False, stitch=False, mode="vector", vector_out="zones", neck=neck),
                          info=F.synth_info(b), fills={}, log=lambda *a: None)


def _lands(obj, ref):
    return [q for ps in obj.sp.pads_by_fp.values() for q in ps if q.kind == "pad" and q.owner[0] == ref]


def test_selective_necks_only_the_asymmetric_part(tmp_path):
    p, b = _board(tmp_path)
    full = _pc(p, b, "all")
    c2, r9 = _lands(full, "C2"), _lands(full, "R9")
    assert all(id(q) in full.necks for q in c2 + r9), "the control: neck all necks both parts"
    sel = _pc(p, b, "selective")
    assert sel.neck_mode == "selective"
    sel.select_necks()
    c2, r9 = _lands(sel, "C2"), _lands(sel, "R9")
    assert not any(id(q) in sel.necks for q in c2), "C2: both lands poured, symmetric: no neck"
    assert all(id(q) in sel.necks for q in r9), "R9: VIN poured, the signal a track: necked"
    st = sel.stats["neck_selective"]
    assert st["necked"] >= 1 and st["open"] >= 1 and "R9" in st["why"]
    # what the rule predicted for C2 holds in the copper it grows: both lands under a piece of their own net
    sel.grow_vector()
    pieces = {}
    for net, layer, poly, _u in sel.zones:
        pieces.setdefault((net, layer), []).append(poly)
    a, c = (sel.predict_attachment(q, pieces) for q in c2)
    assert a["zone"] == c["zone"] == "solid"
    assert TS.judge(a, c, 1.0) is None
    a, c = (sel.predict_attachment(q, pieces) for q in r9)
    assert a["zone"] is None and c["zone"] is None          # the necked VIN land: grown copper keeps away


def test_none_and_widen_mode(tmp_path):
    p, b = _board(tmp_path)
    assert _pc(p, b, "none").necks == {}
    w = pc.PowerCopper(p, dict(vias=False, stitch=False, mode="widen", neck="selective"),
                       info=F.synth_info(b), fills={}, log=lambda *a: None)
    n0 = dict(w.necks)
    w.select_necks()                                        # widen mode: not predicted, every land keeps its neck
    assert w.necks == n0 and "skipped" in w.stats["neck_selective"]
