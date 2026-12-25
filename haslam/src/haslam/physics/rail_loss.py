# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""DC copper loss of a finished board's rails and returns (mW), and the comparison of two layouts by it.

The loss is the one the power pass's own optimizer ends at (haslam.route.copper_opt: a sheet solve per net under its DC
plan). The optimizer cannot solve every net: a net whose copper is open, or that the sheet solve refuses (one pad number
used twice, overlapping contacts), has no loss. That is not 0 mW: summed as 0, a layout looked better for every rail it
left open or that the solver refused. So `rail_losses` names such nets with the reason, and `compare` adds up only the
nets both layouts have a loss for and lists the others.

    python -m haslam.physics.rail_loss A.kicad_pcb [B.kicad_pcb]      # JSON: the losses of A, or A against B
"""
from __future__ import annotations

import json
import sys


def of_reports(reports):
    """{net: {"loss_mw": x} or {"why": reason, "open": bool}} from the optimizer's per-net reports
    (PowerCopper.stats["optimization"])."""
    out = {}
    for net, rep in (reports or {}).items():
        rep = rep or {}
        sel = rep.get("selected") or {}
        if sel.get("loss_mw") is not None:
            out[str(net)] = dict(loss_mw=float(sel["loss_mw"]) + float(sel.get("side_mw") or 0.0))
            continue
        orig = rep.get("original") or {}
        why = "; ".join(map(str, sel.get("fail") or orig.get("fail") or [])) or rep.get("status") or "not solved"
        out[str(net)] = dict(why=why, open=bool(sel.get("open") or orig.get("open")))
    return out


def rail_losses(path, fills=None):
    """of_reports of the board file `path`; fills: {net: {layer: [Polygon]}} (default: KiCad's refill)."""
    from haslam.route.power_copper import PowerCopper
    if fills is None:
        from haslam.route.critical_recheck import fills_of
        fills = fills_of(path)
    pc = PowerCopper(path, {}, log=lambda *a, **k: None, fills=fills)
    pc.vector_or_widen()
    return of_reports(pc.stats.get("optimization"))


def compare(a, b):
    """Two layouts of one board by rail_losses a and b: nets (solved in both), a_mw and b_mw over those nets (None when
    there is none), and left_out {net: (why in a, why in b)}, None for the side that has a loss; a net one side does not
    report at all is "not reported"."""
    both, left = [], {}
    for n in sorted(set(a) | set(b)):
        x, y = (s.get(n, dict(why="not reported")) for s in (a, b))
        if "loss_mw" in x and "loss_mw" in y:
            both.append(n)
        else:
            left[n] = (x.get("why"), y.get("why"))
    tot = lambda s: sum(s[n]["loss_mw"] for n in both) if both else None
    return dict(nets=both, a_mw=tot(a), b_mw=tot(b), left_out=left)


def main(argv=None):
    paths = sys.argv[1:] if argv is None else argv
    if len(paths) not in (1, 2):
        print(__doc__, file=sys.stderr)
        return 2
    r = [rail_losses(p) for p in paths]
    print(json.dumps(r[0] if len(r) == 1 else compare(*r), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
