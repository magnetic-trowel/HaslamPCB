# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Receipt controls for the peer replay. No KiCad or reviewer is required."""
from collections import Counter

import pytest

import peer_check8 as peer


def test_native_rejection_cannot_be_relabelled_or_reused(tmp_path):
    board = tmp_path/peer.d.BOARD
    board.write_bytes(b"candidate")
    drc = dict(source=board.name, kicad_version="10.0.9", ignored_checks=[],
               included_severities=["error","warning"], unconnected_items=[],
               violations=[dict(type="clearance",severity="error")])
    peer.save(tmp_path/"drc.json", drc)
    native = peer.d.native_record(tmp_path/"drc.json", None)
    row = dict(status="rejected", native=dict(native, eligible=False, refilled=True,
                                              board_sha256=peer.sha(board)))
    assert peer.native(tmp_path, row) == native
    with pytest.raises(ValueError, match="status"):
        peer.native(tmp_path, dict(row, status="checked"))
    drc["unconnected_items"].append({})
    peer.save(tmp_path/"drc.json", drc)
    with pytest.raises(ValueError, match="native evidence"):
        peer.native(tmp_path, row)
    board.write_bytes(b"replacement")
    with pytest.raises(ValueError, match="board"):
        peer.native(tmp_path, row)


def test_failure_before_copy_needs_reason_but_no_native_claim(tmp_path):
    assert peer.native(tmp_path, dict(status="failed", reason="protected geometry")) is None
    for row in (dict(status="failed"), dict(status="failed", reason="blocked", native={})):
        with pytest.raises(ValueError, match="failed trial"):
            peer.native(tmp_path, row)


def test_missing_editor_output_cannot_be_counted_as_an_attempt(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    folder = tmp_path/"checks"/peer.EDITOR_FAILURE/"ordinary"
    folder.mkdir(parents=True)
    peer.save(folder/"failed.json", {"reason":"editor failure"})
    assert peer.ordinary(peer.EDITOR_FAILURE, {}, None) is None
    with pytest.raises(ValueError, match="editor failure"):
        peer.ordinary(peer.EDITOR_FAILURE, {}, {".kicad_pcb":"unexpected"})


def test_lock_covers_other_segments_of_the_same_net(monkeypatch):
    fixed = Counter({("PCB_TRACK","VCC","fixed"):1})
    def geometry(path, locked):
        tracks = fixed + Counter({("PCB_TRACK","VCC",path):2, ("PCB_TRACK","GND",path):3})
        return tracks, Counter(), (Counter(), fixed)
    monkeypatch.setattr(peer.d, "geometry", geometry)
    assert peer.locked_net_changes("before", "after") == dict(
        same_locked_objects=True, removed={"VCC":2}, added={"VCC":2})


def test_blocked_card_with_planned_candidate_never_reaches_the_host(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    key = peer.BLOCKED
    original = tmp_path/"live"/key/"ordinary"/peer.d.BOARD
    original.parent.mkdir(parents=True)
    original.write_bytes(b"saved raw model output")
    previous, current = tmp_path/"previous", tmp_path/"peer"
    info = dict(board="power0", group="confirmation", board_sha256="start")
    frozen = dict(receipt_sha256="unchanged", status="blocked")
    monkeypatch.setattr(peer.d, "summarize", lambda *args: frozen)
    monkeypatch.setattr(peer.d, "inputs", lambda *args: (None, {}))
    request = dict(board_sha256="start", solver_version="version", design_sha256="d",
                   loads_sha256="l", checks_sha256="c", fill_inputs_sha256="f",
                   assist=dict(policy={}), zone_layers=[dict(status="absent")])
    for root in (previous, current):
        (root/key).mkdir(parents=True)
        peer.save(root/key/"request.json", request)
    folder = current/key
    peer.save(folder/"next.json", dict(board_sha256="start",step="Refill missing zones."))
    peer.save(folder/"receipt.json", dict(info, key=key, files=peer.d.evidence_files(folder),
                                         status="blocked", selected=None, candidate=None))
    args = key, info, current, previous, frozen, peer.d.files(original)
    assert peer.audit(*args)["rows"] == {}
    (folder/"trials").mkdir()
    with pytest.raises(ValueError, match="blocked card"):
        peer.audit(*args)


def test_reference_binds_original_files_and_parent(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    board = tmp_path/"live"/"a"/"ordinary"/peer.d.BOARD
    board.parent.mkdir(parents=True)
    board.write_bytes(b"ordinary")
    checked = tmp_path/"checks"/"a"/"ordinary"
    checked.mkdir(parents=True)
    (checked/peer.d.BOARD).write_bytes(b"refilled")
    peer.save(checked/"drc.json", dict(source=board.name, kicad_version="10.0.9", ignored_checks=[],
                                     included_severities=["error"], unconnected_items=[], violations=[]))
    source = peer.d.files(board)
    parent = {".kicad_pcb":"parent"}
    peer.save(checked/"stats.json", dict(status="done", input_files=source, input_sha256=peer.sha(board),
              parent_files=parent, project_sha256={}, refilled_sha256=peer.sha(checked/board.name),
              drc_sha256=peer.sha(checked/"drc.json"), errors={}, opens=0))
    assert peer.ordinary("a", parent, source)[2] == source
    with pytest.raises(ValueError, match="reference changed"):
        peer.ordinary("a", {}, source)
    board.with_suffix(".kicad_dru").write_bytes(b"new rule")
    with pytest.raises(ValueError, match="reference changed"):
        peer.ordinary("a", parent, source)


def test_membership_excludes_rejected_and_unresolved_choices(tmp_path):
    rows = {"input":dict(status="checked", native={"board_sha256":"s"}),
            "trial-01":dict(status="checked", native={"board_sha256":"a"}),
            "candidate":dict(status="rejected")}
    boards = {k:k+"/"+peer.d.BOARD for k in ("input","trial-01")}
    chosen = dict(recommended="trial-01")
    result = dict(rows=rows, boards=boards, decision=chosen, next={}, selected="trial-01")
    brief = dict(selected="trial-01")
    portfolio = dict(boards=boards, baseline="input", prefer="probe_W", loads={"n":1}, checks={})
    peer.save(tmp_path/"portfolio.json", portfolio)
    request = {k+"_sha256":peer.d._digest(portfolio[k]) for k in ("loads","checks")}
    records = {k:rows[k]["native"] for k in boards}
    comparison = dict(chosen, baseline="input", prefer="probe_W", records=records, unresolved={})
    path = tmp_path/"comparison.json"
    peer.save(path, comparison)
    assert peer.public_choice(tmp_path, result, brief, request)["selected"] == "trial-01"
    peer.save(path, dict(comparison, unresolved={"trial-01":["missing"]}))
    with pytest.raises(ValueError, match="selection"):
        peer.public_choice(tmp_path, result, brief, request)
    for replacement in (dict(records, candidate={"board_sha256":"b"}),
                        dict(records, input={"board_sha256":"different"})):
        peer.save(path, dict(comparison, records=replacement))
        with pytest.raises(ValueError, match="ineligible"):
            peer.public_choice(tmp_path, result, brief, request)


def test_exact_identity_precedes_polygon_subtraction_and_rules_are_separate(tmp_path, monkeypatch):
    first, second = [tmp_path/name/peer.d.BOARD for name in ("a","b")]
    for board in (first,second):
        board.parent.mkdir()
        board.write_bytes(b"(kicad_pcb\n\t(general)\n\t(layers)\n\t(setup)\n\t(footprint A)\n)")
        board.with_suffix(".kicad_pro").write_text('{"schematic":{},"rule":1}')
    locks = Counter(), Counter()
    monkeypatch.setattr(peer.d, "geometry", lambda path,locked: (Counter(),Counter(),locks))
    monkeypatch.setattr(peer, "coverage", lambda paths: pytest.fail("exact text and objects"))
    original = peer.d.files(second)
    row = peer.physical(first, second, original, locks)
    assert row["same_copper"] and row["same_rules"] and row["surfaces"] is None
    first.with_suffix(".kicad_pro").write_text('{"schematic":{"top_level_sheets":[]},"rule":1}')
    assert peer.physical(first, second, original, locks)["same_rules"]
    first.with_suffix(".kicad_pro").write_text('{"schematic":{},"rule":2}')
    row = peer.physical(first, second, original, locks)
    assert row["same_copper"] and not row["same_rules"]
    second.write_bytes(second.read_bytes().replace(b"\t(footprint", b"\t(segment X)\n\t(footprint"))
    projections = [dict(tolerance_nm=n, changed_mm2=0.) for n in (1000,100)]
    monkeypatch.setattr(peer, "coverage", lambda paths: projections)
    assert peer.physical(first, second, original, locks)["same_copper"]
    projections[1]["changed_mm2"] = 1e-12
    assert not peer.physical(first, second, original, locks)["same_copper"]
    projections[1]["changed_mm2"] = 0.
    def geometry(path, locked):
        vias = Counter({("PCB_VIA","V"):1}) if path == second else Counter()
        return vias, Counter(), locks
    monkeypatch.setattr(peer.d, "geometry", geometry)
    row = peer.physical(first, second, original, locks)
    assert not row["same_contacts"] and not row["same_copper"]
    projections.pop()
    with pytest.raises(ValueError, match="incomplete copper"):
        peer.physical(first, second, original, locks)
