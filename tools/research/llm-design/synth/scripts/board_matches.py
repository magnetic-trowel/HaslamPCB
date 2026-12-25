# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Is this board the design's? Every part, footprint, value, DNP mark and pad net of a board file against the build's
netlist.json, and every field that decides which part is ordered (LCSC, MPN, Assembly, ...), DNP and not-in-BOM mark
against the schematic beside it (KiCad's Python; pipeline.py's fab stage).

    python3 board_matches.py BOARD.kicad_pcb OUT/netlist.json      # exit 1 and one line per difference
Independent of the hashes in design_inputs.py: it reads the board the fabrication files were plotted from.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path


def order_differences(board, schematic):
    """[text] of the ordering data that differ, both ways, between {ref: sch_to_board.order_data's value} of each."""
    out = []
    for ref in sorted(set(board) & set(schematic)):
        b, s = board[ref], schematic[ref]
        for k in sorted(set(b["fields"]) | set(s["fields"])):
            x, y = b["fields"].get(k), s["fields"].get(k)
            if x != y:
                out.append(f"{ref}: {k} {x!r} on the board, {y!r} in the schematic")
        for k, name in (("dnp", "DNP"), ("no_bom", "not in BOM")):
            if b[k] != s[k]:
                out.append(f"{ref}: {name} is {b[k]} on the board, {s[k]} in the schematic")
    return out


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
    """(what `differences` compares, what `order_differences` compares) of a board file."""
    import pcbnew
    from sch_to_board import board_order_data
    order = {}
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
        order[fp.GetReference()] = board_order_data(fp)
    return out, order


if __name__ == "__main__":
    from sch_to_board import order_data
    parts, order = read_board(sys.argv[1])
    diff = differences(parts, json.loads(Path(sys.argv[2]).read_text()))
    diff += order_differences(order, order_data(Path(sys.argv[2]).resolve().parent))
    print(f"board matches the design's netlist and part numbers: {'yes' if not diff else f'NO, {len(diff)} differences'}")
    for line in diff[:40]:
        print(f"  {line}")
    sys.exit(1 if diff else 0)
