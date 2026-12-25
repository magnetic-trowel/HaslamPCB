# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Is this board the design's? Every part, footprint, value, DNP mark and pad net of a board file against the build's
netlist.json (KiCad's Python; pipeline.py's fab stage).

    python3 board_matches.py BOARD.kicad_pcb OUT/netlist.json      # exit 1 and one line per difference
Independent of the hashes in design_inputs.py: it reads the board the fabrication files were plotted from.
"""
from __future__ import annotations

import json
import sys


def differences(board, netlist):
    """[text] of the differences between {ref: {footprint, value, dnp, pins {number: net or None}}} of a board
    (its board-only parts left out) and netlist.json."""
    want = {p["ref"]: p for p in netlist["parts"] if p.get("ref") and p.get("footprint")}
    out = [f"{r} is on the board but not in the design" for r in sorted(set(board) - set(want))]
    for ref, p in sorted(want.items()):
        b = board.get(ref)
        if b is None:
            out.append(f"{ref} is in the design but not on the board")
            continue
        for key in ("footprint", "value", "dnp"):
            if (b[key] or "") != (p.get(key) or ""):
                out.append(f"{ref}: {key} {b[key]!r} on the board, {p.get(key)!r} in the design")
        for num, pin in sorted(p["pins"].items()):
            got = b["pins"].get(num)
            if got is None:
                out.append(f"{ref}.{num}: no such pad on the board")
            elif got != {pin.get("net") or ""}:
                out.append(f"{ref}.{num}: net {'/'.join(sorted(got)) or 'none'} on the board, "
                           f"{pin.get('net') or 'none'} in the design")
        for num in sorted(set(b["pins"]) - set(p["pins"])):
            if b["pins"][num] != {""}:
                out.append(f"{ref}.{num}: net {'/'.join(sorted(b['pins'][num]))} on the board, no such pin in the design")
    return out


def read_board(path):
    import pcbnew
    out = {}
    for fp in pcbnew.LoadBoard(str(path)).GetFootprints():
        if fp.IsBoardOnly():
            continue
        pins = {}
        for p in fp.Pads():
            if p.GetNumber():
                n = p.GetNetname()
                pins.setdefault(p.GetNumber(), set()).add("" if n.startswith("unconnected-") else n)
        out[fp.GetReference()] = dict(footprint=fp.GetFPIDAsString(), value=fp.GetValue(), dnp=bool(fp.IsDNP()), pins=pins)
    return out


if __name__ == "__main__":
    with open(sys.argv[2]) as f:
        diff = differences(read_board(sys.argv[1]), json.load(f))
    print(f"board matches the design's netlist: {'yes' if not diff else f'NO, {len(diff)} differences'}")
    for line in diff[:40]:
        print(f"  {line}")
    sys.exit(1 if diff else 0)
