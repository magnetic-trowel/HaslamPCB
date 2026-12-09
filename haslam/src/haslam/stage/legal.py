# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Legality contract of a synthesized stage (PST13, docs/topics/architecture/power-stage-human-parity.md).

A candidate is legal when KiCad itself, on the board as written (kicad-cli DRC with --refill-zones: KiCad's own
fill, not the synthesizer's raster), finds

- no net with more unconnected items than on the reference board (the human board the stage replaces): every
  stage net and every satellite net is one connected component wherever the reference has it so, and
- no DRC error type more often than on the reference.

`check` only reads; repairs are made by haslam.stage.copper.synthesize(repair=True), which calls `check` after each
attempt and records what it changed. The DRC report's item positions are returned (`unconnected`, `errors`) so a
repair can act where KiCad found the fault.
"""
from __future__ import annotations

import tempfile
from pathlib import Path


def _net_of(desc):
    if "[" in desc and "]" in desc:
        return desc[desc.index("[") + 1:desc.index("]")]
    return None


def summarize(rep):
    """(error count per type, unconnected count per net, unconnected items, error items) of a DRC report."""
    by_type, by_net, unc, errs = {}, {}, [], []
    for v in rep.get("violations") or []:
        if v.get("severity") != "error":
            continue
        by_type[v.get("type")] = by_type.get(v.get("type"), 0) + 1
        errs.append(dict(type=v.get("type"), items=[dict(net=_net_of(it.get("description") or ""),
                                                         pos=((it.get("pos") or {}).get("x"), (it.get("pos") or {}).get("y")),
                                                         uuid=it.get("uuid"), description=it.get("description"))
                                                    for it in v.get("items") or []]))
    for u in rep.get("unconnected_items") or []:
        items = u.get("items") or []
        nets = {_net_of(it.get("description") or "") for it in items} - {None}
        net = sorted(nets)[0] if nets else None
        by_net[net] = by_net.get(net, 0) + 1
        unc.append(dict(net=net, items=[dict(pos=((it.get("pos") or {}).get("x"), (it.get("pos") or {}).get("y")),
                                             uuid=it.get("uuid"), description=it.get("description"))
                                        for it in items]))
    return by_type, by_net, unc, errs


def compare(rep, reference):
    """Legality of DRC report `rep` against `reference` (a report of the reference board)."""
    t1, n1, unc, errs = summarize(rep)
    t0, n0, _u0, _e0 = summarize(reference or {})
    new_errors = {t: c - t0.get(t, 0) for t, c in t1.items() if c > t0.get(t, 0)}
    unconnected_nets = sorted(n for n, c in n1.items() if c > n0.get(n, 0) and n is not None)
    if any(c > n0.get(None, 0) for n, c in n1.items() if n is None):
        unconnected_nets.append("")
    new_types = set(new_errors)
    return dict(ok=not new_errors and not unconnected_nets, unconnected_nets=unconnected_nets, new_errors=new_errors,
                unconnected=[u for u in unc if u["net"] in unconnected_nets],
                errors=[e for e in errs if e["type"] in new_types])


def check(board_path, cell, reference_drc, out_json=None, repairs=None):
    """KiCad's verdict on `board_path` against `reference_drc` (a DRC report dict of the reference board, or the path
    of its JSON). Returns dict(ok, unconnected_nets, new_errors, repairs, unconnected, errors, stage_nets_open):

    - unconnected_nets: nets with more unconnected items than on the reference (KiCad's fill and connectivity);
    - new_errors: {type: excess count} of error-level violations beyond the reference;
    - unconnected / errors: the offending DRC items with net and position (for repairs);
    - stage_nets_open: which of the cell's stage nets (input rail, switch node, ground, output) are among them;
    - repairs: passed through (the list the caller's repair loop keeps), [] when none."""
    import json
    from haslam.route import drc
    if isinstance(reference_drc, (str, Path)):
        reference_drc = json.loads(Path(reference_drc).read_text())
    tmpdir = None
    if out_json is None:
        tmpdir = tempfile.TemporaryDirectory(prefix="haslam-legal-")
        out_json = Path(tmpdir.name) / "drc.json"
    try:
        rep = drc.run(str(board_path), str(out_json))
    finally:
        if tmpdir is not None:
            tmpdir.cleanup()
    res = compare(rep, reference_drc)
    stage = {n for n in (cell.get("vin") or cell.get("rail"), cell.get("sw"), cell.get("gnd"), cell.get("vout")) if n}
    res["stage_nets_open"] = [n for n in res["unconnected_nets"] if n in stage]
    res["repairs"] = list(repairs or [])
    return res
