# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The build's warnings that the circuit may be wrong, and the reasons given for accepting them (pipeline.py `fab`).

A build passes with such warnings, so work can go on; files that can be ordered are not written until each is gone or
has an entry in DESIGN_DIR/circuit_warnings.json, a list of

    {"check": "circuit.led_current", "message": "<the warning's text>", "reason": "<why it is right>", "circuit": "<hash>"}

`circuit` is the hash of out/netlist.json (parts, part numbers, pins, nets and their declared ranges) the reason was
given for. After any change to it the entry lapses: read the reason again, and set the new hash if it still holds.
A `d.waive(...)` in design.py quiets the build but states no circuit, so a warning waived there needs an entry too.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import design_inputs as DI

FILE = "circuit_warnings.json"
BEFORE_CIRCUIT_CHECKS = re.compile(r"lib\.unused_pads$")     # a haslamsynth without checks.CONSEQUENCE has only this one


def _pattern():
    """Which checks are about the circuit: haslamsynth's own list, of the haslamsynth beside this script."""
    src = str(Path(__file__).resolve().parents[1] / "src")
    if src not in sys.path:
        sys.path.insert(0, src)
    from haslamsynth import checks
    return getattr(checks, "CONSEQUENCE", BEFORE_CIRCUIT_CHECKS)


def circuit_hash(out):
    nl = DI.load(Path(out) / "netlist.json")
    return DI.digest(nl) if nl else None


def open_warnings(out, design_dir, pattern=None):
    """(problem or None, [{check, message, why, reason}]): the circuit warnings of the build in `out` with no reason that
    holds for its circuit. `problem`: the reports or the reasons cannot be read, so nothing can be said."""
    rep, now = DI.load(Path(out) / "findings.json"), circuit_hash(out)
    if not isinstance(rep, dict) or not isinstance(rep.get("findings"), list) or now is None:
        return "no readable findings.json and netlist.json from the build", []
    p = Path(design_dir) / FILE
    given = DI.load(p) if p.exists() else []
    if not isinstance(given, list) or not all(isinstance(g, dict) for g in given):
        return f"{FILE} is not a JSON list of entries", []
    pattern = pattern or _pattern()
    found = [f for f in rep["findings"] if pattern.match(f["check"]) and f["severity"] in ("warning", "error")]
    n = sum(1 for f in found if f["severity"] == "warning" and not f.get("waived_by"))
    said = (rep.get("status") or {}).get("unacknowledged") or 0
    if n < said:
        return f"the build counted {said} circuit warnings and {n} are recognised here: two versions of haslamsynth?", []
    out_ = []
    for f in found:
        mine = [g for g in given if g.get("check") == f["check"] and g.get("message") == f["message"]
                and str(g.get("reason") or "").strip()]
        if any(g.get("circuit") == now for g in mine):
            continue
        reason = str(mine[-1]["reason"]) if mine else ""
        why = ("its reason was given for another circuit" if mine else
               f"waived in design.py ({f['waived_by']}), which states no circuit" if f.get("waived_by") else "no reason given")
        out_.append(dict(check=f["check"], message=f["message"], why=why, reason=reason))
    return None, out_


def how_to(rows, out):
    """The text printed for a refused gate: each open warning, and the entries to complete."""
    lines = [f"  {r['check']}: {r['message']}\n      {r['why']}" + (f": {r['reason']}" if r["reason"] else "") for r in rows]
    entries = [dict(check=r["check"], message=r["message"], reason="", circuit=circuit_hash(out)) for r in rows]
    return "\n".join([*lines, f"  fix the circuit, or add to {FILE} with the reason each is right:",
                      json.dumps(entries, indent=1, ensure_ascii=False)])
