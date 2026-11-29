# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Scan boards' briefs (no placement, no routing): per board, its commutation cells and the converters that yield
none (summary.converters_without_cell), as one JSON line each.

    python brief_scan.py OUT.jsonl BOARD_DIR [BOARD_DIR ...]      # each BOARD_DIR holds board.kicad_pcb

Run from haslam/ with PYTHONPATH=src. Boards that fail to load or to brief get an `error` line."""
import json
import sys
import time
from pathlib import Path


def scan(d):
    from haslam.board.kicad_file import load
    from haslam.circuit.brief import build
    p = Path(d) / "board.kicad_pcb"
    t0 = time.perf_counter()
    try:
        b = build(load(p), facts=False)
    except Exception as e:  # noqa: BLE001 - one bad board is a line, not a failed scan
        return dict(board=Path(d).name, error=f"{type(e).__name__}: {e}"[:300])
    cells = [s for s in b["structures"] if s.get("kind") == "commutation_cell"]
    sm = b.get("summary") or {}
    return dict(board=Path(d).name, footprints=b["board"]["footprints"],
                cells=[dict(id=c["id"], cls=c.get("class"), controller=(c.get("members_ref") or {}).get(c.get("controller")),
                            caps=[(c.get("members_ref") or {}).get(x, x) for x in c.get("caps") or []],
                            conf=c.get("confidence")) for c in cells],
                switch_nodes=sm.get("switch_nodes"), converters_without_cell=sm.get("converters_without_cell"),
                rails=sorted(n for n, d in (b.get("nets") or {}).items() if isinstance(d, dict) and d.get("role") == "rail"),
                kinds={k: sum(1 for s in b["structures"] if s.get("kind") == k) for k in
                       sorted({s.get("kind") for s in b["structures"]})},
                feedback=[s["id"] for s in b["structures"] if s.get("kind") == "victim" and s.get("class") == "feedback"],
                decap_ics=sorted({str(s.get("ic")) for s in b["structures"] if s.get("kind") == "decap"}),
                s=round(time.perf_counter() - t0, 2))


def main():
    out = Path(sys.argv[1])
    with open(out, "a") as fh:
        for d in sys.argv[2:]:
            fh.write(json.dumps(scan(d)) + "\n")
            fh.flush()


if __name__ == "__main__":
    main()
