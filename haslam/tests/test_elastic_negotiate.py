# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""negotiate: the finish (negotiated rip-up and reroute, pin straps) on hand-made drawings; relax.legal and cut-outs."""
from __future__ import annotations

from shapely.geometry import Polygon, box

from haslam.elastic import negotiate, relax
from haslam.elastic.model import Body, Design, Drawn, NetSpec, PadShape, Plan
from haslam.elastic.realise import check

from test_elastic_realise import SMD, band, part


def design(bodies, nets, W=20.0, H=10.0, outline=None):
    specs = {n: NetSpec(n, w, 0.2, 0.2) for n, w in nets.items()}
    for bi, b in enumerate(bodies):
        for pi, p in enumerate(b.pads):
            if p.net in specs:
                specs[p.net].pins.append((bi, pi))
    return Design(bodies=bodies, nets=specs, outline=outline or box(0, 0, W, H), layers=["F.Cu"],
                  edge_clearance=0.3, min_clearance=0.2, min_width=0.15)


def walls(gaps, x0=9.5, x1=10.5, H=10.0):
    """A fixed body of no-net copper across the board at x0..x1 with the given (y0, y1) gaps."""
    ys = [0.0] + [v for g in gaps for v in g] + [H]
    pads = [PadShape("W", str(k), "", box(x0, ys[2 * k], x1, ys[2 * k + 1]), SMD) for k in range(len(ys) // 2)]
    return Body("W", ("W",), pads, box(x0, 0, x1, H), fixed=True, part_poses={"W": (0, 0, 0, "F")})


def track(net, band_i, pts, w=0.2):
    return [{"net": net, "layer": "F.Cu", "a": list(a), "b": list(b), "width": w, "band": band_i}
            for a, b in zip(pts[:-1], pts[1:])]


def connected(dr, d, net):
    from haslam.elastic.negotiate import _Store, _pieces
    st = _Store(d, Plan([], []), dr)
    pr, _ = _pieces(st, net)
    return len({pr[p] for p in d.nets[net].pins}) == 1


def test_negotiates_a_shared_gap():
    # two gaps of room for one track each; B was drawn through the one A needs as well: A is open. The finish moves
    # one of them to the other gap and closes A without a clearance error.
    bodies = [part("A1", 2.0, 5.0, [(0, 0, 0.6, 0.6, "A", SMD)]), part("A2", 18.0, 5.0, [(0, 0, 0.6, 0.6, "A", SMD)]),
              part("B1", 6.0, 7.0, [(0, 0, 0.6, 0.6, "B", SMD)]), part("B2", 14.0, 7.0, [(0, 0, 0.6, 0.6, "B", SMD)]),
              walls([(4.6, 5.4), (8.0, 8.8)])]
    d = design(bodies, {"A": 0.2, "B": 0.2})
    pa = band(d, "A", (0, 0), (1, 0), [("F.Cu", [])])
    pb = band(d, "B", (2, 0), (3, 0), [("F.Cu", [(9.0, 5.0), (11.0, 5.0)])])
    p = Plan([], [pa, pb])
    dr = Drawn(tracks=track("B", 1, [(6.0, 7.0), (9.0, 5.0), (11.0, 5.0), (14.0, 7.0)]), failed=[0])
    assert check(d, dr) == []
    out = negotiate.finish(d, p, dr, 60, log=lambda *a: None)
    assert out.failed == []
    assert check(d, out) == []
    assert connected(out, d, "A") and connected(out, d, "B")
    assert out.finish["open_before"] == 1 and out.finish["open_after"] == 0


def test_nothing_open_returns_the_drawing():
    bodies = [part("A1", 2.0, 5.0, [(0, 0, 0.6, 0.6, "A", SMD)]), part("A2", 18.0, 5.0, [(0, 0, 0.6, 0.6, "A", SMD)])]
    d = design(bodies, {"A": 0.2})
    p = Plan([], [band(d, "A", (0, 0), (1, 0), [("F.Cu", [])])])
    dr = Drawn(tracks=track("A", 0, [(2.0, 5.0), (18.0, 5.0)]))
    out = negotiate.finish(d, p, dr, 10, log=lambda *a: None)
    assert out is dr and out.finish["open_before"] == 0


def test_strap_joins_adjacent_pins():
    # two neighbouring pins of one part on net V, not joined by the drawing: a straight strap, no clearance error
    ic = part("U1", 10.0, 5.0, [(-0.65, 0, 0.35, 1.0, "V", SMD), (0.0, 0, 0.35, 1.0, "S", SMD),
                                (0.65, 0, 0.35, 1.0, "V", SMD), (1.3, 0, 0.35, 1.0, "V", SMD)])
    d = design([ic], {"V": 1.0, "S": 0.2})
    # pins 1 and 3 are separated by pin 2 (no strap across it); 3 and 4 are neighbours
    p = Plan([], [band(d, "V", (0, 2), (0, 3), [("F.Cu", [])])])
    dr = Drawn(failed=[0])
    out = negotiate.finish(d, p, dr, 30, log=lambda *a: None)
    straps = [t for t in out.tracks if t.get("strap")]
    assert len(straps) == 1 and 0.15 <= straps[0]["width"] <= 0.35
    assert out.failed == [] and check(d, out) == []


def test_legal_sees_cut_out_edge_clearance():
    # relax.legal measures pads against the outline shrunk by the edge clearance, cut-outs included
    hole = [(8, 4), (12, 4), (12, 6), (8, 6)]
    outline = Polygon([(0, 0), (20, 0), (20, 10), (0, 10)], [hole])
    near = part("R1", 10.0, 6.0 + 0.3 + 0.25 - 0.01, [(0, 0, 0.5, 0.5, "A", SMD)])   # 0.01 mm inside the clearance
    far = part("R2", 10.0, 8.0, [(0, 0, 0.5, 0.5, "A", SMD)])
    d = design([near, far], {"A": 0.2}, outline=outline)
    bad = {(k, a) for k, a, _b, _dp in relax.legal(d)}
    assert ("outside", 0) in bad and ("outside", 1) not in bad


def test_lock_all_marks_tracks_and_vias(tmp_path):
    p = tmp_path / "b.kicad_pcb"
    p.write_text('(kicad_pcb\n\t(segment\n\t\t(start 0 0)\n\t\t(end 1 0)\n\t\t(width 0.2)\n\t\t(layer "F.Cu")\n'
                 '\t\t(net "A")\n\t\t(uuid "u1")\n\t)\n\t(via\n\t\t(at 1 0)\n\t\t(size 0.6)\n\t\t(drill 0.3)\n'
                 '\t\t(layers "F.Cu" "B.Cu")\n\t\t(net "A")\n\t\t(uuid "u2")\n\t)\n'
                 '\t(zone\n\t\t(polygon\n\t\t\t(pts\n\t\t\t\t(xy 0 0) (arc (start 0 0) (mid 1 1) (end 2 0))\n'
                 '\t\t\t)\n\t\t)\n\t)\n)\n')
    assert negotiate._lock_all(p) == 2
    txt = p.read_text()
    assert txt.count("(locked yes)") == 2 and "(arc (start 0 0)" in txt
    assert negotiate._lock_all(p) == 0      # idempotent


def test_rank_key_orders_opens_errors_then_physics():
    j0 = dict(summary=dict(signal_unconnected=0, plane_unconnected=0), counts={})
    j1 = dict(summary=dict(signal_unconnected=1, plane_unconnected=0), counts={})
    je = dict(summary=dict(signal_unconnected=0, plane_unconnected=0), counts={"clearance": 1})
    assert negotiate.rank_key(j0, {"hot_loop_nH_max": 30.0}) < negotiate.rank_key(j1, {"hot_loop_nH_max": 1.0})
    assert negotiate.rank_key(j0) < negotiate.rank_key(je)
    a = negotiate.rank_key(j0, {"hot_loop_nH_max": 5.0, "track_mm": 900})
    b = negotiate.rank_key(j0, {"hot_loop_nH_max": 6.0, "track_mm": 100})
    assert a < b


def test_rank_key_with_plane_audit_counts_spend_and_loops():
    j0 = dict(summary=dict(signal_unconnected=0, plane_unconnected=0), counts={})
    m = {"hot_loop_nH": {"a": 2.0, "b": 3.0}, "track_mm": 100}
    cheap = negotiate.rank_key(j0, m, dict(spend_mm=10.0, mm_per_nH=2.0))      # 10 + 2 x 5
    dear = negotiate.rank_key(j0, m, dict(spend_mm=500.0, mm_per_nH=2.0))
    assert cheap[3] == 20.0 and cheap < dear


def test_rank_key_puts_integrity_first_and_counts_every_error_type():
    """An output the benchmark rejects ranks below any valid one; starved_thermal is an error like any other."""
    ok = dict(summary=dict(signal_unconnected=3, plane_unconnected=0), counts={"clearance": 5})
    bad = dict(summary=dict(signal_unconnected=0, plane_unconnected=0), counts={},
               invalid=[dict(code="zone_changed", item="z", message="")])
    assert negotiate.rank_key(ok) < negotiate.rank_key(bad)
    starved = dict(summary=dict(signal_unconnected=0, plane_unconnected=0), counts={"starved_thermal": 2})
    clean = dict(summary=dict(signal_unconnected=0, plane_unconnected=0), counts={})
    assert negotiate.rank_key(starved)[2] == 2 and negotiate.rank_key(clean) < negotiate.rank_key(starved)



def test_bridge_router_stops_at_the_run_deadline(tmp_path, monkeypatch):
    """A router that never returns (a setup step that never reaches a deadline check) is stopped at the
    run's hard deadline, with its whole process group, and the bridge returns rc 124 instead of
    holding the run until the job's own limit kills both."""
    import subprocess
    import sys
    import time
    from types import SimpleNamespace
    from haslam.elastic import io as elastic_io
    src = tmp_path / "b.kicad_pcb"
    src.write_text("(kicad_pcb)\n")
    hang = tmp_path / "hang.sh"
    pidf = tmp_path / "child.pid"
    hang.write_text(f"#!/bin/sh\nsleep 600 &\necho $! > {pidf}\nwait\n")
    hang.chmod(0o755)
    monkeypatch.setattr(elastic_io, "write", lambda design, drawn, path: open(path, "w").write("(kicad_pcb)\n"))
    monkeypatch.setattr(negotiate, "_lock_all", lambda path: 0)
    monkeypatch.setattr(negotiate.budget, "wall_left", lambda: 2.0)   # the run's hard deadline, 2 s away
    monkeypatch.setattr(sys, "executable", str(hang))
    t0 = time.time()
    rep = negotiate.bridge(SimpleNamespace(source=str(src)), None, Drawn(), tmp_path / "out.kicad_pcb", tag="close",
                           keep_all=True, log=lambda *a: None)
    assert rep["rc"] == 124 and rep["board"] is None
    assert time.time() - t0 < 60
    # the router's own child went with it (the process group was stopped)
    pid = int(pidf.read_text())
    out = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()
    assert out == "" or out.startswith("Z")
