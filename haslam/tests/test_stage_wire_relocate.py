# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""wire.movable_ports: a relocation whose board fails KiCad's DRC is reported as that (RelocationDRC, not walled
ports) and leaves the board as it was. KiCad-free: DRC and the lane search are stood in for."""
import json
from types import SimpleNamespace

import pytest

from critical_fixtures import write_board

from haslam.board.kicad_file import load
from haslam.circuit.brief import build
from haslam.stage import escape, interface, wire


def test_failed_relocation_drc_is_reported_and_rolled_back(tmp_path, monkeypatch):
    p = write_board(tmp_path / "b")
    full = load(p)
    cell = [s for s in build(full, facts=False)["structures"] if s["kind"] == "commutation_cell"][0]
    report = p.with_suffix(".interface-drc.json")
    report.write_text('{"before": true}')
    before = p.read_bytes()
    port = dict(x=140.0, y=105.0, layer="F.Cu", w_mm=0.25)
    lane = dict(net="+3V3", port=port, walled=[], w_mm=0.25, length_mm=3.0, vias=0)
    monkeypatch.setattr(interface, "_verify_ports", lambda *a, **k: (_ for _ in ()).throw(interface.WalledPorts(["+3V3"])))
    monkeypatch.setattr(escape, "channels", lambda *a, **k: dict(
        tracks=[("+3V3", "F.Cu", 0.25, (137.0, 105.0), (140.0, 105.0))], vias=[], nets=[lane]))

    def run(board, out, **kw):
        out.write_text(json.dumps({"violations": [{"type": "clearance"}]}))
        return {}
    monkeypatch.setattr(wire.drc, "run", run)
    monkeypatch.setattr(wire.drc, "summary", lambda r: dict(errors=1, unconnected=0, by_type={"clearance": 1}))
    checks = SimpleNamespace(fills=lambda d: {},
                             contract=lambda full, cells: SimpleNamespace(allow_vip=True, check=lambda b: None))
    exits = [dict(net="+3V3", port=dict(port, x=135.0))]
    with pytest.raises(wire.RelocationDRC) as err:
        wire.movable_ports(p, [cell], full, checks, exits)
    assert not isinstance(err.value, interface.WalledPorts) and err.value.nets == {"+3V3"}
    assert err.value.verdict["errors"] == 1
    assert p.read_bytes() == before and report.read_text() == '{"before": true}'
    assert "clearance" in p.with_suffix(".relocate-drc.json").read_text()
    assert exits[0]["port"]["x"] == 135.0
