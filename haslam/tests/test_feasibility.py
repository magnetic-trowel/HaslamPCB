# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.feasibility: each check on small boards written here (no KiCad), the stop of the run commands, and the
recorded rule changes."""
import json
import re
import math

import pytest

from haslam.feasibility import check, gate
from haslam.feasibility import grids as G
from haslam.feasibility.overrides import apply

LAYERS = {2: ["F.Cu", "B.Cu"], 4: ["F.Cu", "In1.Cu", "In2.Cu", "B.Cu"]}


def _pro(clearance=0.2, track=0.2, via=(0.6, 0.3), min_via=0.5, min_drill=0.3, severities=None):
    return {"board": {"design_settings": {"rules": {
        "min_clearance": 0.0, "min_track_width": 0.0, "min_via_diameter": min_via, "min_through_hole_diameter": min_drill,
        "min_via_annular_width": 0.1, "min_microvia_diameter": 0.2, "min_microvia_drill": 0.1,
        "min_hole_clearance": 0.25, "min_hole_to_hole": 0.25, "min_copper_edge_clearance": 0.5},
        "rule_severities": dict(severities or {})}},
        "net_settings": {"classes": [{"name": "Default", "clearance": clearance, "track_width": track,
                                      "via_diameter": via[0], "via_drill": via[1], "microvia_diameter": 0.3,
                                      "microvia_drill": 0.1, "diff_pair_width": 0.2, "diff_pair_gap": 0.25}]},
        "meta": {"version": 3}}


def write_board(path, parts, nlayers=2, pro=None, size=(60, 60), tracks=()):
    """parts: [(ref, x, y, locked, [(number, dx, dy, w, h, net, shape)])] -> path of the .kicad_pcb."""
    cu = LAYERS[nlayers]
    ids = {"F.Cu": 0, "B.Cu": 31, "In1.Cu": 1, "In2.Cu": 2}
    nets = sorted({p[5] for *_, pads in parts for p in pads if p[5]} | {t[0] for t in tracks})
    nid = {n: k + 1 for k, n in enumerate(nets)}
    out = ['(kicad_pcb (version 20240108) (generator "pcbnew") (generator_version "8.0")',
           "\t(general (thickness 1.6))",
           "\t(layers " + " ".join(f'({ids[l]} "{l}" signal)' for l in cu) +
           ' (44 "Edge.Cuts" user) (47 "F.CrtYd" user) (49 "F.Fab" user))',
           '\t(net 0 "")'] + [f'\t(net {nid[n]} "{n}")' for n in nets]
    for k, (ref, x, y, locked, pads) in enumerate(parts):
        out.append(f'\t(footprint "t:{ref}" {"(locked yes) " if locked else ""}(layer "F.Cu") '
                   f'(uuid "00000000-0000-0000-0000-{k:012d}") (at {x} {y})')
        out.append(f'\t\t(property "Reference" "{ref}" (at 0 0) (layer "F.Fab"))')
        for num, dx, dy, w, h, net, shape in pads:
            ns = f' (net {nid[net]} "{net}")' if net else ""
            pid = sum(len(p[4]) for p in parts[:k]) + [p[0] for p in pads].index(num) + len(out)
            out.append(f'\t\t(pad "{num}" smd {shape} (at {dx} {dy}) (size {w} {h}) (layers "F.Cu"){ns} '
                       f'(uuid "10000000-0000-0000-0000-{pid:012d}"))')
        out.append("\t)")
    for net, (x0, y0), (x1, y1), w in tracks:
        out.append(f'\t(segment (start {x0} {y0}) (end {x1} {y1}) (width {w}) (layer "F.Cu") (net {nid[net]}))')
    W, H = size
    out.append(f'\t(gr_rect (start 0 0) (end {W} {H}) (stroke (width 0.05) (type solid)) (fill none) (layer "Edge.Cuts"))')
    out.append(")")
    path.write_text("\n".join(out) + "\n")
    path.with_suffix(".kicad_pro").write_text(json.dumps(pro or _pro()))
    return path


def _no_uuids(b):
    """The board without its items' uuids (an import that gives none): KiCad makes new ones at each load, so no scorer
    can match a violation of theirs between the input and an output."""
    b.write_text(re.sub(r' \(uuid "1[0-9-]*"\)', "", b.read_text()))
    return b


def _codes(rep, severity=None):
    return [f["code"] for f in rep["findings"] if severity is None or f["severity"] == severity]


# ----------------------------------------------------------------------------- check 1 and 4: spacing, integrity
def test_fixed_pads_closer_than_the_clearance_are_inherited_and_block_only_without_uuids(tmp_path):
    # two locked parts whose pads are 0.15 mm apart under a 0.2 mm clearance: no router can separate them, so the
    # input's own DRC has the violation and a scorer takes it off every output's: a warning with the relaxation
    b = write_board(tmp_path / "board.kicad_pcb", [
        ("R1", 10, 10, True, [("1", 0, 0, 1, 1, "A", "rect")]),
        ("R2", 11.15, 10, True, [("1", 0, 0, 1, 1, "B", "rect")])])
    rep = check(b, movable="none")
    assert not rep["blocked"] and _codes(rep, "warn") == ["pad_spacing_below_clearance"]
    assert any(h["code"] == "feasibility_pad_spacing_below_clearance" and h["severity"] == "warn"
               for h in rep["hazards"])
    # pads without uuids: no scorer can match the input's violation to an output's, so no layout can be clean
    rep = check(_no_uuids(b), movable="none")
    assert rep["blocked"] and _codes(rep, "block") == ["pad_spacing_below_clearance"]
    f = rep["findings"][0]
    assert f["proof"] and f["needs_decision"]
    assert f["evidence"]["pairs"] == 1 and abs(f["evidence"]["min_gap"] - 0.15) < 1e-3
    r = f["relaxations"][0]
    assert r["rule"] == "clearance" and r["value"] == 0.15 and r["fab_class"] == "standard"
    assert any(h["code"] == "feasibility_pad_spacing_below_clearance" and h["severity"] == "block"
               for h in rep["hazards"])
    # parts the task moves: the placer separates them; nothing is proved
    rep = check(b, movable=["R1", "R2"])
    assert not rep["blocked"]


def test_pads_inside_one_footprint_are_fixed_even_when_it_moves(tmp_path):
    b = write_board(tmp_path / "board.kicad_pcb", [
        ("U1", 10, 10, False, [("1", 0, 0, 0.3, 1, "A", "rect"), ("2", 0.4, 0, 0.3, 1, "B", "rect")])])
    rep = check(b, movable="unlocked")
    f = next(f for f in rep["findings"] if f["code"] == "pad_spacing_below_clearance")
    assert f["severity"] == "warn" and f["evidence"]["inside_one_footprint"] == 1
    r = next(r for r in f["relaxations"] if r.get("scope") == "inside footprint U1")
    # the proposed custom rule, applied, admits the footprint's own pads (KiCad's syntax, as haslam resolves it)
    res = apply(b, {"changes": [{"rule": "dru", "text": r["kicad"]}]}, tmp_path / "relaxed")
    assert check(res["board"], movable="unlocked")["findings"] == []


def test_clearance_the_project_does_not_count_is_not_a_stop(tmp_path):
    b = write_board(tmp_path / "board.kicad_pcb", [
        ("U1", 10, 10, True, [("1", 0, 0, 0.3, 1, "A", "rect"), ("2", 0.4, 0, 0.3, 1, "B", "rect")])],
        pro=_pro(severities={"clearance": "ignore"}))
    rep = check(b, movable="none")
    assert not rep["blocked"] and _codes(rep) == ["pad_spacing_below_clearance"]
    assert rep["findings"][0]["severity"] == "info"


def test_overlapping_pads_of_one_footprint_are_an_import_defect(tmp_path):
    # PCIe fingers A/B drawn on the same layer at the same place (an Allegro import)
    b = write_board(tmp_path / "board.kicad_pcb", [
        ("P1", 10, 10, True, [("A1", 0, 0, 0.6, 2, "X", "rect"), ("B1", 0, 0.5, 0.6, 2, "Y", "rect")])])
    rep = check(b, movable="none")
    assert "footprint_pads_overlap" in _codes(rep, "warn") and not rep["blocked"]
    f = next(f for f in rep["findings"] if f["code"] == "footprint_pads_overlap")
    assert f["category"] == "data" and f["evidence"]["footprints"] == ["P1"]
    assert "footprint_pads_overlap" in _codes(check(_no_uuids(b), movable="none"), "block")


def test_fixed_copper_that_touches_is_a_short_in_the_input(tmp_path):
    b = write_board(tmp_path / "board.kicad_pcb", [
        ("R1", 10, 10, True, [("1", 0, 0, 1, 1, "A", "rect")]),
        ("R2", 10.9, 10, True, [("1", 0, 0, 1, 1, "B", "rect")])])
    rep = check(b, movable="none")
    assert "input_short" in _codes(rep, "warn") and not rep["blocked"]
    assert "input_short" not in _codes(check(b, movable=["R1", "R2"]))
    assert "input_short" in _codes(check(_no_uuids(b), movable="none"), "block")


def test_same_net_pads_are_not_findings_and_pads_of_no_net_are(tmp_path):
    """KiCad's DRC: copper of one net is not checked against itself; copper of no net (a pad without a net, an NPTH
    pad's ring) differs from every other item. Between two items of no net no net class applies (the board minimum
    does: haslam.route.rules), here 0."""
    b = write_board(tmp_path / "board.kicad_pcb", [
        ("U1", 10, 10, True, [("1", 0, 0, 0.3, 1, "A", "rect"), ("2", 0.4, 0, 0.3, 1, "A", "rect")])])
    assert check(b, movable="none")["findings"] == []
    for nets, want in ((("A", ""), 1), (("", ""), 0)):
        b = write_board(tmp_path / "board.kicad_pcb", [
            ("U1", 10, 10, True, [("1", 0, 0, 0.3, 1, nets[0], "rect"), ("3", 0.4, 0, 0.3, 1, nets[1], "rect")])])
        f = [x for x in check(b, movable="none")["findings"] if x["code"] == "pad_spacing_below_clearance"]
        assert (f[0]["evidence"]["pairs"] if f else 0) == want, nets


def test_a_pair_of_no_net_items_does_not_set_the_clearance_of_pairs_of_nets(tmp_path):
    """Two items of no net get the board minimum (no net class applies), two items of nets their class clearance:
    the clearance memo keeps them apart, whichever pair is checked first."""
    b = write_board(tmp_path / "board.kicad_pcb", [
        ("U1", 10, 10, True, [("1", 0, 0, 0.3, 1, "", "rect"), ("2", 0.4, 0, 0.3, 1, "", "rect")]),
        ("U2", 20, 10, True, [("1", 0, 0, 0.3, 1, "A", "rect"), ("2", 0.4, 0, 0.3, 1, "B", "rect")])])
    f = [x for x in check(b, movable="none")["findings"] if x["code"] == "pad_spacing_below_clearance"]
    assert f and f[0]["evidence"]["pairs"] == 1 and f[0]["evidence"]["where"][0]["a"].startswith("U2")


def test_pads_kicad_does_not_check_against_each_other_are_not_findings(tmp_path):
    """KiCad's copper clearance test leaves out pads of one footprint with the same number (PAD::SameLogicalPadAs:
    a mounting hole's ring and its via pads, unconnected-(...)_1/_2 copies of one exposed pad) and pads of one
    net-tie group (net_tie_pad_groups)."""
    b = write_board(tmp_path / "board.kicad_pcb", [
        ("H1", 10, 10, True, [("1", 0, 0, 1, 1, "", "rect"), ("1", 0.5, 0, 1, 1, "", "rect")]),
        ("U1", 20, 10, True, [("9", 0, 0, 1, 1, "unconnected-(U1-EPAD-Pad9)", "rect"),
                              ("9", 1.05, 0, 1, 1, "unconnected-(U1-EPAD-Pad9)_1", "rect")]),
        ("JP1", 30, 10, True, [("1", 0, 0, 1, 1, "A", "rect"), ("2", 0.9, 0, 1, 1, "B", "rect")])])
    assert [f["code"] for f in check(b, movable="none")["findings"]] == ["footprint_pads_overlap"]   # JP1 1-2
    txt = b.read_text().replace('(property "Reference" "JP1" (at 0 0) (layer "F.Fab"))',
                                '(property "Reference" "JP1" (at 0 0) (layer "F.Fab")) (net_tie_pad_groups "1, 2")')
    b.write_text(txt)
    assert check(b, movable="none")["findings"] == []


def test_fixed_copper_is_judged_from_the_board_alone_not_from_a_report_beside_it(tmp_path):
    """Fixed copper is in the input by construction: the severity comes from the board (every item has a uuid a
    scorer can match), the same with a DRC report beside it or none (a user's board, or a stage's intermediate board,
    has none). An item without a uuid, a pad or a locked track, makes the pairs it is in a stop."""
    b = write_board(tmp_path / "board.kicad_pcb", [
        ("U1", 10, 10, True, [("1", 0, 0, 0.3, 1, "A", "rect"), ("2", 0.4, 0, 0.3, 1, "B", "rect")])],
        tracks=[("C", (12, 8), (12, 12), 0.2)])
    b.write_text(b.read_text().replace("(segment (start 12 8)", '(segment (locked yes) (uuid "20000000-0000-0000-0000-000000000001") (start 12 8)'))
    sev = lambda: sorted((f["code"], f["severity"]) for f in check(b, movable="none")["findings"])
    assert sev() == [("pad_spacing_below_clearance", "warn")]
    (tmp_path / "drc.json").write_text(json.dumps(dict(violations=[])))       # a report that lists nothing
    assert sev() == [("pad_spacing_below_clearance", "warn")]
    # the locked track 0.2 mm from U1.2 without a uuid: its pair blocks, U1's own pair stays as it was
    b.write_text(b.read_text().replace("(segment (locked yes) (uuid \"20000000-0000-0000-0000-000000000001\") (start 12 8)",
                                       "(segment (locked yes) (start 10.75 8)").replace("(end 12 12)", "(end 10.75 12)"))
    f = next(f for f in check(b, movable="none")["findings"] if f["code"] == "pad_spacing_below_clearance")
    assert f["severity"] == "block" and f["evidence"]["pairs"] == 2


def test_only_locked_tracks_are_fixed_copper_of_a_routing_task(tmp_path):
    """A routing task keeps the input's locked tracks and vias (haslam.route.bridge exports them as fixed wiring);
    unlocked ones are wiring the router may rip up and lay again, so a gap of theirs is no proof."""
    b = write_board(tmp_path / "board.kicad_pcb", [("R1", 10, 10, True, [("1", 0, 0, 1, 1, "A", "rect")])],
                    tracks=[("B", (10.65, 12), (10.65, 8), 0.2)])
    codes = lambda: [f["code"] for f in check(b, movable="none")["findings"]]
    assert codes() == []
    b.write_text(b.read_text().replace("(segment (start", "(segment (locked yes) (start"))
    assert codes() == ["pad_spacing_below_clearance"]


def test_a_locked_arc_is_measured_as_an_arc_not_as_its_chords(tmp_path):
    """An arc is copper along its circle: as its three points joined by two chords it would come 0.29 mm closer
    to a pad on its concave side than it does. Here the arc keeps 0.7 mm from the pad and its chords would not
    keep the 0.2 mm clearance."""
    h = 1.2 / math.sqrt(2) * 2          # the pad's corner 1.2 mm from the arc's centre along 45 degrees
    b = write_board(tmp_path / "board.kicad_pcb", [("U1", 20, 20, True, [("1", 0, 0, h, h, "A", "rect")])],
                    tracks=[("B", (40, 40), (41, 40), 0.2)])
    arc = '\t(arc (locked yes) (start 22 20) (mid 20 22) (end 18 20) (width 0.2) (layer "F.Cu") (net 2))'
    b.write_text(b.read_text().replace("\t(gr_rect", arc + "\n\t(gr_rect"))
    from haslam.board import kicad_file as K
    assert [t.mid is not None and t.locked for t in K.load(b).tracks] == [False, True]
    assert check(b, movable="none")["findings"] == []
    near = b.read_text().replace("(start 22 20) (mid 20 22) (end 18 20)", "(start 21.2 20) (mid 20 21.2) (end 18.8 20)")
    b.write_text(near)                  # the arc itself 1.2 - 0.1 - 1.2 mm away: touching, a short
    assert "input_short" in [f["code"] for f in check(b, movable="none")["findings"]]


def test_an_npth_pad_with_a_ring_is_copper_of_no_net_and_one_without_is_not(tmp_path):
    """KiCad's PAD::IsOnCopperLayer: an NPTH pad larger than its hole has a copper ring (of no net); one no larger
    than its hole has none."""
    for size, want in ((0.85, 1), (0.7, 0)):
        b = write_board(tmp_path / "board.kicad_pcb", [("J1", 10, 10, True, [("1", 0, 0, 0.4, 1.3, "A", "rect")])])
        txt = re.sub(r'(\(net 1 "A"\) \(uuid "[^"]*"\)\))', lambda m: m.group(1) + '\n'
                     f'\t\t(pad "" np_thru_hole circle (at 0.65 0) (size {size} {size}) (drill 0.7) '
                     '(layers "*.Cu" "*.Mask"))', b.read_text(), count=1)
        b.write_text(txt)
        f = [x for x in check(b, movable="none")["findings"] if x["code"] == "pad_spacing_below_clearance"]
        assert (f[0]["evidence"]["pairs"] if f else 0) == want, size


def test_a_staged_parts_own_pads_are_checked_wherever_it_is(tmp_path):
    """A placement task stages the parts it moves off the board; their own pads keep their spacing wherever they are
    placed, so pairs inside such a footprint are fixed copper (pairs between staged parts are not)."""
    b = write_board(tmp_path / "board.kicad_pcb", [
        ("U1", 100, 10, False, [("1", 0, 0, 0.3, 1, "A", "rect"), ("2", 0.4, 0, 0.3, 1, "B", "rect")]),
        ("U2", 100.8, 10, False, [("1", 0, 0, 0.3, 1, "C", "rect")])], size=(60, 60))
    rep = check(b, movable="unlocked")
    f = [x for x in rep["findings"] if x["code"] == "pad_spacing_below_clearance"]
    assert f and f[0]["evidence"]["pairs"] == 1 and f[0]["evidence"]["inside_one_footprint"] == 1


# ----------------------------------------------------------------------------- check 5: pins no copper can reach
def _qfn_row(clearance, nets=("A", "B", "C", "D", "E"), far=True):
    # a row of 0.25 mm pads at 0.4 mm pitch (0.15 mm gaps), each net also on a pad of a far part: every pin must be
    # reached; between two neighbours a track's end can only touch a pad's tip, 0.275 mm from the neighbours' edges
    pads = [(str(k + 1), round(k * 0.4, 3), 0, 0.25, 0.8, n, "rect") for k, n in enumerate(nets)]
    parts = [("U1", 20, 20, True, pads)]
    if far:
        parts.append(("J1", 40, 40, True, [(str(k + 1), k * 2.0, 0, 1, 1, n, "rect") for k, n in enumerate(nets) if n]))
    return parts, _pro(clearance=clearance)


def test_pins_no_legal_track_can_reach_block_with_the_relaxation_that_clears_them(tmp_path):
    parts, pro = _qfn_row(0.3)
    b = write_board(tmp_path / "board.kicad_pcb", parts, pro=pro)
    # the pads 0.15 mm apart under 0.3 mm: that violation is the input's, so the pins it keeps out are reported
    f = next(f for f in check(b, movable="none")["findings"] if f["code"] == "pins_cannot_escape")
    assert f["severity"] == "warn" and f["evidence"]["from_input_violation"]
    # the footprint's own pads legal by a rule of their own (a track is no pad of U1): the 0.3 mm stays between a
    # track and the pads, and the pins it keeps out are the rules' doing
    b.with_suffix(".kicad_dru").write_text('(version 1)\n(rule "U1 pads" (condition "A.Reference == \'U1\' && '
                                           'B.Reference == \'U1\'") (constraint clearance (min 0.15mm)))\n')
    rep = check(b, movable="none")
    f = next(f for f in rep["findings"] if f["code"] == "pins_cannot_escape")
    # the middle three pins have neighbours on both sides; the end pins leave by their free side
    assert rep["blocked"] and f["severity"] == "block" and f["evidence"]["names"] == ["U1.2", "U1.3", "U1.4"]
    # the track's end touching the pad's tip: sqrt(0.275^2 + r^2) - r from the neighbours, r half the finest track
    r = f["evidence"]["width"] / 2
    want = math.sqrt(0.275 ** 2 + r ** 2) - r
    c = next(x for x in f["relaxations"] if x["rule"] == "clearance")
    assert c["clears"] and want - 0.001 <= c["value"] <= want + 0.001      # to the micrometre, within TOL
    assert not f["evidence"]["from_input_violation"]
    res = apply(b, {"changes": [{"rule": "dru", "text": c["kicad"]}]}, tmp_path / "relaxed")
    assert "pins_cannot_escape" not in _codes(check(res["board"], movable="none"))
    # the same part movable: its own pads stay fixed to each other, so the finding stands
    assert "pins_cannot_escape" in _codes(check(b, movable="unlocked"), "block")


def test_pins_that_need_no_copper_or_a_pour_may_reach_are_not_findings(tmp_path):
    parts, pro = _qfn_row(0.3, far=False)              # no net has copper anywhere else
    assert "pins_cannot_escape" not in _codes(check(write_board(tmp_path / "board.kicad_pcb", parts, pro=pro),
                                                    movable="none"))
    parts, pro = _qfn_row(0.3, nets=("A", "B", "GND", "D", "E"))
    b = write_board(tmp_path / "zone.kicad_pcb", parts, pro=pro)
    zone = ('\t(zone (net 3) (net_name "GND") (layer "F.Cu") (uuid "30000000-0000-0000-0000-000000000001") '
            '(polygon (pts (xy 0 0) (xy 60 0) (xy 60 60) (xy 0 60))))')
    b.write_text(b.read_text().replace("\t(gr_rect", zone + "\n\t(gr_rect"))
    f = next(f for f in check(b, movable="none")["findings"] if f["code"] == "pins_cannot_escape")
    assert f["evidence"]["names"] == ["U1.2", "U1.4"]   # U1.3 is GND, which the pour may reach
    parts, pro = _qfn_row(0.2)                          # 0.2 mm: a 0.1 mm track's end fits at each tip
    assert "pins_cannot_escape" not in _codes(check(write_board(tmp_path / "ok.kicad_pcb", parts, pro=pro),
                                                    movable="none"))


# ----------------------------------------------------------------------------- check 2: ball grids
def _bga(n, pitch, ball, x0=20, y0=20, net=lambda i, j: f"S{i}_{j}"):
    pads = [(f"{chr(65 + j)}{i + 1}", round(i * pitch, 4), round(j * pitch, 4), ball, ball, net(i, j), "circle")
            for i in range(n) for j in range(n)]
    far = [(f"{k}", 0, round(k * 1.0, 3), 0.5, 0.5, net(*divmod(k, n)), "rect") for k in range(n * n)]
    return [("U1", x0, y0, True, pads), ("J1", x0 + 25, 2, True, far)]


def test_fine_pitch_bga_without_room_for_any_via_blocks_and_names_the_via_technology(tmp_path):
    # librem5 U101's numbers: 0.65 mm pitch, 0.33 mm balls, clearance and track 0.2 mm, vias 0.6/0.3 (min 0.5)
    b = write_board(tmp_path / "board.kicad_pcb", _bga(8, 0.65, 0.33), nlayers=4, size=(80, 80))
    rep = check(b, movable="none")
    f = next(f for f in rep["findings"] if f["code"] == "ball_grid_cannot_escape")
    assert f["severity"] == "block" and f["proof"]
    ev = f["evidence"]
    assert ev["tracks_between_balls"] == 0 and ev["case"] == "in-pad through vias of neighbouring balls clash"
    assert ev["short"] > 0 and ev["rules"]["via"] == [0.5, 0.3]
    rules = [r["rule"] for r in f["relaxations"]]
    assert any(r.startswith("microvia 0.3/0.1 mm in the pad from F.Cu to In1.Cu") for r in rules)
    micro = next(r for r in f["relaxations"] if r["rule"].startswith("microvia"))
    assert micro["tool_supported"] is False and micro["fab_class"] == "hdi"
    # the cheapest fab class whose limits remove what is proved here
    assert any(r.get("fab_class") == "standard" and r["rule"].startswith("all of JLCPCB") for r in f["relaxations"])


def test_coarse_bga_with_tracks_between_balls_is_not_a_finding(tmp_path):
    b = write_board(tmp_path / "board.kicad_pcb", _bga(8, 1.27, 0.6), nlayers=4, size=(80, 80))
    rep = check(b, movable="none")
    assert "ball_grid_cannot_escape" not in _codes(rep)
    g = next(x for x in rep["grids"] if x["ref"] == "U1")
    assert g["tracks_between_balls"] >= 1


def test_grid_proofs_no_via_clash_and_wall():
    """grids.evaluate on a 6x6 lattice: (1) no via fits anywhere; (2) in-pad vias of neighbours clash; (3) in-pad
    vias leave no track between them and wall the inner balls in on every layer; a dog-bone that fits proves
    nothing."""
    n, p = 6, 1.0
    idx = [(i, j) for i in range(n) for j in range(n)]
    pkg = dict(idx=idx, nx=n, ny=n, pads=[None] * len(idx))
    need = {ij: f"N{ij}" for ij in idx}
    r = dict(w=0.2, c_pt=0.2, c_tt=0.2, c_pv=0.2, c_vv=0.2, c_tv=0.2, hole_clr=0.2, h2h=0.25)
    tight = dict(p=p, d=0.7, r_site=math.sqrt(2) / 2 - 0.35, g_n=p - 0.35)
    # (1) a 0.6 mm via fits neither at the site (0.357 < 0.5) nor in the pad (0.65 < 0.5? fits): use a 1.0 mm via
    ev = G.evaluate(pkg, tight, need, r, [("through", 1.0, 0.5, True)])
    assert ev["blocked"] and ev["case"] == "no via fits" and ev["short"] == 16
    # (2) a 0.9 mm via fits in the pad (0.65 >= 0.45 + 0.2) but two of them keep 0.1 < 0.2 mm
    ev = G.evaluate(pkg, tight, need, r, [("through", 0.9, 0.4, True)])
    assert ev["blocked"] and ev["case"] == "in-pad through vias of neighbouring balls clash"
    # (3) a 0.45 mm via: 0.55 mm between two keeps no 0.2 mm track at 0.2 mm (needs 0.6); only the inner ring
    # (depth 1) touches a free cell, the 4 balls of depth 2 are walled in
    ev = G.evaluate(pkg, tight, need, r, [("through", 0.45, 0.2, True)])
    assert ev["blocked"] and ev["case"] == "in-pad through vias wall balls in" and ev["short"] == 4
    # a dog-bone fits: nothing proved here
    roomy = dict(tight, r_site=0.6)
    assert not G.evaluate(pkg, roomy, need, r, [("through", 0.45, 0.2, True)])["blocked"]
    # same-net neighbours join on the surface: a cluster of one net reaching the edge needs no via
    one = {ij: "GND" for ij in idx}
    assert not G.evaluate(pkg, tight, one, r, [("through", 1.0, 0.5, True)])["blocked"]


# ----------------------------------------------------------------------------- check 3: the human reference
def test_reference_closer_than_the_task_clearance_is_a_marked_warning(tmp_path):
    parts = [("R1", 10, 10, False, [("1", 0, 0, 1, 1, "A", "rect")]),
             ("R2", 14, 10, False, [("1", 0, 0, 1, 1, "B", "rect")])]
    b = write_board(tmp_path / "board.kicad_pcb", parts)
    (tmp_path / "ref").mkdir()
    ref = write_board(tmp_path / "ref" / "board.kicad_pcb", parts, tracks=[("A", (10, 10), (13.35, 10.6), 0.2)])
    rep = check(b, reference=ref)
    f = next(f for f in rep["findings"] if f["code"] == "reference_below_clearance")
    assert f["severity"] == "warn" and not f["proof"] and f["assumed"]
    assert f["evidence"]["violations"] == 1 and f["evidence"]["min_gap"] < 0.2
    assert not rep["blocked"]


# ----------------------------------------------------------------------------- the stop and the override loop
def _blocked_board(tmp_path):
    # fixed pads 0.15 mm apart under a 0.2 mm clearance, without uuids: no scorer can inherit the violation
    (tmp_path / "in").mkdir()
    return _no_uuids(write_board(tmp_path / "in" / "board.kicad_pcb", [
        ("R1", 10, 10, True, [("1", 0, 0, 1, 1, "A", "rect")]),
        ("R2", 11.15, 10, True, [("1", 0, 0, 1, 1, "B", "rect")])]))


def test_gate_stops_with_the_findings_beside_the_output(tmp_path):
    b = _blocked_board(tmp_path)
    out = tmp_path / "out" / "board.kicad_pcb"
    stop, rep = gate(b, out, movable="none")
    assert stop["status"] == "infeasible" and stop["feasibility"]["blocked"]
    assert json.loads((out.parent / "feasibility.json").read_text())["blocked"]
    assert not out.exists()


def test_joint_cli_stops_an_infeasible_board_before_placing(tmp_path, capsys):
    from haslam.joint.cli import main
    b = _blocked_board(tmp_path)
    out = tmp_path / "out" / "board.kicad_pcb"
    rc = main(["run", str(b), str(out), "--time", "60", "--report", str(tmp_path / "r.json")])
    rep = json.loads((tmp_path / "r.json").read_text())
    assert rc == 2 and rep["status"] == "infeasible" and not out.exists()
    assert rep["hazard_summary"]["blocked"] and rep["feasibility"]["findings"][0]["relaxations"]


def test_route_cli_stops_an_infeasible_board(tmp_path):
    from haslam.route.cli import main
    b = _blocked_board(tmp_path)
    out = tmp_path / "out" / "board.kicad_pcb"
    rc = main(["route", str(b), str(out), "--time", "60", "--report", str(tmp_path / "r.json"), "--recheck", "off"])
    rep = json.loads((tmp_path / "r.json").read_text())
    assert rc == 2 and rep["status"] == "infeasible"


def test_recorded_rule_change_clears_the_finding_and_is_reported(tmp_path):
    b = _blocked_board(tmp_path)
    before = b.with_suffix(".kicad_pro").read_text()
    res = apply(b, {"changes": [{"rule": "clearance", "value": 0.15, "reason": "the source's rules", "fab": "JLCPCB",
                                 "fab_class": "standard", "finding": "pad_spacing_below_clearance"},
                                {"rule": "stackup", "text": "1+2+1 HDI", "reason": "recorded only"}]},
                tmp_path / "relaxed")
    assert b.with_suffix(".kicad_pro").read_text() == before          # the original is never written
    rec = res["record"]
    assert rec["changes"][0]["applied"] and rec["changes"][0]["edits"] == [["Default.clearance", 0.2, 0.15]]
    assert rec["changes"][1]["applied"] is False
    assert rec["sources"][0]["files"]["board.kicad_pcb"]
    rep = check(res["board"], movable="none")
    assert not rep["blocked"]
    assert [c["rule"] for c in rep["constraints_changed"]] == ["clearance", "stackup"]


def test_unknown_rule_change_is_refused(tmp_path):
    b = _blocked_board(tmp_path)
    with pytest.raises(ValueError):
        apply(b, {"changes": [{"rule": "magic", "value": 1}]}, tmp_path / "x")


def test_rule_change_on_a_board_without_a_project_writes_one(tmp_path):
    # a corpus board imported from another tool ships no .kicad_pro (haslambench's prepare writes KiCad's defaults)
    b = _blocked_board(tmp_path)
    b.with_suffix(".kicad_pro").unlink()
    assert check(b, movable="none")["blocked"]          # KiCad's default 0.2 mm clearance
    res = apply(b, {"changes": [{"rule": "clearance", "value": 0.15}]}, tmp_path / "relaxed")
    pro = json.loads((tmp_path / "relaxed" / "board.kicad_pro").read_text())
    assert pro["net_settings"]["classes"][0]["clearance"] == 0.15
    assert any("no .kicad_pro" in n for n in res["record"]["notes"])
    assert not check(res["board"], movable="none")["blocked"]


def _two_nets(tmp_path, pro, name="v"):
    (tmp_path / name).mkdir()
    b = write_board(tmp_path / name / "board.kicad_pcb", [
        ("R1", 10, 10, True, [("1", 0, 0, 1, 1, "A", "rect"), ("2", 3, 0, 1, 1, "B", "rect")]),
        ("R2", 30, 30, True, [("1", 0, 0, 1, 1, "A", "rect"), ("2", 3, 0, 1, 1, "B", "rect")])], pro=pro)
    return b


def test_a_net_class_via_the_board_rules_refuse_is_reported_with_the_smallest_legal_via(tmp_path):
    # the class lays 0.25 / 0.15 mm vias; the board asks a 0.3 mm hole and a 0.1 mm ring: every via is an error
    b = _two_nets(tmp_path, _pro(via=(0.25, 0.15), min_via=0.25, min_drill=0.3))
    rep = check(b, movable="none")
    f = next(f for f in rep["findings"] if f["code"] == "netclass_via_illegal")
    # a legal via exists: a warning that needs a decision, not a stop (routers sizing vias by the minimums pass)
    assert not rep["blocked"] and f["severity"] == "warn" and f["needs_decision"]
    assert set(f["evidence"]["violates"]) == {"hole_size", "annular_width"}
    assert f["evidence"]["smallest_legal_via"] == [0.5, 0.3]     # 0.3 hole + 2 x 0.1 ring, from the rules
    r = {x["rule"]: x for x in f["relaxations"]}
    assert r["netclass_via"]["value"] == [0.5, 0.3] and r["netclass_via"]["scope"] == "netclass:Default"
    assert r["via"]["value"] == [0.25, 0.15]                      # or admit the class via, at its fab class
    res = apply(b, {"changes": [{"rule": "netclass_via", "value": [0.5, 0.3], "scope": "netclass:Default"}]},
                tmp_path / "fixed")
    assert res["record"]["changes"][0]["edits"] == [["Default.via_diameter", 0.25, 0.5], ["Default.via_drill", 0.15, 0.3]]
    assert not any(f["code"] == "netclass_via_illegal" for f in check(res["board"], movable="none")["findings"])


def test_a_legal_class_via_or_an_uncounted_check_does_not_block(tmp_path):
    assert not check(_two_nets(tmp_path, _pro(via=(0.6, 0.3))), movable="none")["findings"]
    rep = check(_two_nets(tmp_path, _pro(via=(0.25, 0.15), min_via=0.25, min_drill=0.3,
                                          severities=dict(drill_out_of_range="warning", annular_width="ignore")),
                          name="w"), movable="none")
    f = next(f for f in rep["findings"] if f["code"] == "netclass_via_illegal")
    assert f["severity"] == "info" and not rep["blocked"]


def test_a_drill_not_inside_its_pad_is_an_illegal_class_via(tmp_path):
    rep = check(_two_nets(tmp_path, _pro(via=(0.3, 0.3), min_via=0.2, min_drill=0.2)), movable="none")
    f = next(f for f in rep["findings"] if f["code"] == "netclass_via_illegal")
    assert "annular_width" in f["evidence"]["violates"] and f["evidence"]["smallest_legal_via"] == [0.4, 0.2]
    assert [x["rule"] for x in f["relaxations"]] == ["netclass_via"]


def test_an_illegal_predefined_via_is_only_reported(tmp_path):
    pro = _pro()
    pro["board"]["design_settings"]["via_dimensions"] = [{"diameter": 0.4, "drill": 0.2}]
    rep = check(_two_nets(tmp_path, pro), movable="none")
    f = next(f for f in rep["findings"] if f["code"] == "predefined_via_illegal")
    assert f["severity"] == "info" and not rep["blocked"] and f["evidence"]["via"] == [0.4, 0.2]


def test_a_stated_rail_voltage_goes_into_the_boards_intent_file(tmp_path):
    from haslam.intent.facts import facts_of, for_board
    b = _two_nets(tmp_path, _pro())
    fact = {"nets": {"A": {"V_V": 3.3, "source": "U1", "why": "LDO output (part number)"}}}
    res = apply(b, {"changes": [{"rule": "facts", "facts": fact}]}, tmp_path / "f")
    assert res["record"]["changes"][0]["edits"] == [["facts.nets.A.V_V", None, 3.3], ["facts.nets.A.source", None, "U1"],
                                                     ["facts.nets.A.why", None, "LDO output (part number)"]]
    doc, _ = for_board(res["board"])
    assert facts_of(doc)["nets"]["A"]["V_V"] == 3.3
    res2 = apply(res["board"], {"changes": [{"rule": "clearance", "value": 0.15}]}, tmp_path / "g")
    assert (tmp_path / "g" / "board.haslam_intent.json").exists()      # a later copy carries it


def test_a_rule_added_to_a_rules_file_kicad_rejects_gives_a_valid_file(tmp_path):
    b = _two_nets(tmp_path, _pro())
    b.with_suffix(".kicad_dru").write_text("#(version 1)\n# all commented out\n")      # rejected: no version
    res = apply(b, {"changes": [{"rule": "dru", "text": "(rule \"x\" (constraint clearance (min 0.1mm)))"}]},
                tmp_path / "out")
    text = (tmp_path / "out" / "board.kicad_dru").read_text()
    assert text.startswith("(version 1)\n# #(version 1)") and text.rstrip().endswith("(min 0.1mm)))")
    assert any(c["rule"] == "note" for c in res["record"]["changes"])
