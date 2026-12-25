# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""How far a gap may fall short of its rule before KiCad's DRC reports it, by check and by the board's max_error.

Writes a small board with pairs of items a little closer than each rule (clearance of round and of turned rectangular
pads, hole clearance, hole to hole, copper to edge, courtyards overlapping by a little) and runs kicad-cli on it.
Measured on 10.0.7, the same for max_error 0.001, 0.005, 0.02 and 0.1 mm (courtyards: to 0.02): 0.0004 mm short passes and
0.0006 mm is reported, for every check; courtyards may overlap by 0.008 mm and not by 0.012 mm (each is deflated by a fixed
0.005 mm). haslam.place.exact.KICAD_DRC_EPS and haslam.board.transform.KICAD_COURTYARD_DEFLATE.

    python tools/research/place/kicad_drc_tolerance.py [max_error ...]     # HASLAM_KICAD_WRAP: a prefix for kicad-cli
"""
import collections
import json
import math
import os
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path

SHORT = (0.0002, 0.0004, 0.0006, 0.001, 0.002, 0.004, 0.006, 0.012, 0.03)
OVERLAP = (0.001, 0.004, 0.008, 0.012, 0.015, 0.03, 0.05)
RULES = dict(min_clearance=0.2, min_hole_clearance=0.3, min_hole_to_hole=0.5, min_copper_edge_clearance=0.4)
NPTH = '"" np_thru_hole circle (at 0 0) (size 1 1) (drill 1) (layers "*.Cu" "*.Mask")'


def smd(net, shape="rect", turn=0):
    return f'"1" smd {shape} (at 0 0 {turn}) (size 1 1) (layers "F.Cu") (net {net} "N{net}")'


def board(items):
    fps = []
    for n, (x, y, pad, crtyd) in enumerate(items, 1):
        cy = (f'(fp_rect (start -1 -1) (end 1 1) (stroke (width 0.05) (type solid)) (fill no) (layer "F.CrtYd") '
              f'(uuid "{n:08d}-2000-0000-0000-000000000000"))') if crtyd else ""
        fps.append(f'(footprint "t:R" (layer "F.Cu") (uuid "{n:08d}-0000-0000-0000-000000000000") (at {x:.6f} {y:.6f}) '
                   f'(property "Reference" "R{n}" (at 0 -3 0) (layer "F.Fab") (effects (font (size 1 1) (thickness 0.15)))) '
                   f'(attr smd) {cy} (pad {pad} (uuid "{n:08d}-1000-0000-0000-000000000000")))')
    return ('(kicad_pcb (version 20241229) (generator "pcbnew") (generator_version "9.0") (general (thickness 1.6)) (paper "A4") '
            '(layers (0 "F.Cu" signal) (2 "B.Cu" signal) (1 "F.Mask" user) (3 "B.Mask" user) (25 "Edge.Cuts" user) '
            '(31 "F.CrtYd" user) (35 "F.Fab" user)) (net 0 "") (net 1 "N1") (net 2 "N2") ' + " ".join(fps) +
            ' (gr_rect (start 90 90) (end 160 150) (stroke (width 0.05) (type default)) (fill no) (layer "Edge.Cuts") '
            '(uuid "90000001-0000-0000-0000-000000000000")))')


def drc(text, max_error, tmp):
    pcb = Path(tmp) / "t.kicad_pcb"
    pcb.write_text(text)
    rules = dict(RULES, max_error=max_error)
    pcb.with_suffix(".kicad_pro").write_text(json.dumps(dict(
        board=dict(design_settings=dict(rules=rules, rule_severities=dict(courtyards_overlap="error", hole_to_hole="error"))),
        net_settings=dict(classes=[dict(name="Default", clearance=0.2, track_width=0.2, via_diameter=0.6, via_drill=0.3)]),
        meta=dict(filename="t.kicad_pro", version=3))))
    out = Path(tmp) / "drc.json"
    subprocess.run([*shlex.split(os.environ.get("HASLAM_KICAD_WRAP", "")), "kicad-cli", "pcb", "drc", "--format", "json",
                    "--severity-all", "-o", str(out), str(pcb)], check=True, capture_output=True)
    return collections.Counter(v["type"] for v in json.loads(out.read_text())["violations"])


def cases():
    """{label: (DRC type, shortfalls, items)}: one pair (or a pad by the edge) per shortfall."""
    at = [(100 + 5 * k, s) for k, s in enumerate(SHORT)]
    c, q = math.cos(math.radians(30)), math.sin(math.radians(30))
    return {
        "round pads": ("clearance", SHORT, [it for x, s in at for it in
                                            ((x, 100, smd(1, "circle"), 0), (x + 1.2 - s, 100, smd(2, "circle"), 0))]),
        "turned pads": ("clearance", SHORT, [it for x, s in at for it in ((x, 100, smd(1, turn=-30), 0),
                                             (x + (1.2 - s) * c, 100 + (1.2 - s) * q, smd(2, turn=-30), 0))]),
        "hole to pad": ("hole_clearance", SHORT, [it for x, s in at for it in ((x, 100, NPTH, 0), (x + 1.3 - s, 100, smd(1), 0))]),
        "hole to hole": ("hole_to_hole", SHORT, [it for x, s in at for it in ((x, 100, NPTH, 0), (x + 1.5 - s, 100, NPTH, 0))]),
        "pad to edge": ("copper_edge_clearance", SHORT, [(x, 90.9 - s, smd(1), 0) for x, s in at]),
        "courtyards": ("courtyards_overlap", OVERLAP, [it for k, s in enumerate(OVERLAP) for it in
                                                       ((100 + 5 * k, 100, smd(0), 1), (102 + 5 * k - s, 100, smd(0), 1))])}


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        for me in [float(a) for a in sys.argv[1:]] or [0.001, 0.005, 0.02]:
            for label, (kind, steps, items) in cases().items():
                n = drc(board(items), me, tmp)[kind]            # the largest n shortfalls are the ones reported
                print(f"max_error {me:g}  {label:12s} smallest reported {steps[-n] if n else None}  largest passed "
                      f"{steps[-n - 1] if n < len(steps) else None}", flush=True)
