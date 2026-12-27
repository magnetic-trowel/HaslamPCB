# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Replay physical checks on a private copy of one finished layout."""
import hashlib
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile


def retained(board, source, receipt):
    from haslam.stage import dispatch

    if receipt["output_sha256"] != hashlib.sha256(board.read_bytes()).hexdigest():
        raise ValueError("dispatch receipt belongs to a different board")
    chosen = {cell["cell"]: dict(module=cell["selected"]) for cell in receipt["cells"] if cell["used"]}
    replay = dispatch.audit(receipt, source, board, dict(summary=dict(chosen=chosen)))
    if not replay["complete"]:
        raise ValueError("mechanics, pad, via or module retention check failed")
    return [dict(cell=c["cell"], used=c["used"],
                 retained_counts=c["geometry"]["retained_counts"] if c["used"] else None)
            for c in replay["cells"]]


def width_replay(board, netlist):
    """Run the current electrical width gate with the same input precedence as layout.sh."""
    from haslam.physics.width_check import check

    intent = netlist.with_name(board.stem + ".haslam_intent.json")
    injections = next((p for p in (netlist.with_name("width_injections.json"),
                                    netlist.parent.parent / "width_injections.json") if p.is_file()), None)
    result = check(str(board), str(netlist), intent=str(intent) if intent.is_file() else None,
                   injections=json.loads(injections.read_text()) if injections else None)
    return {k: result[k] for k in ("fail", "warn", "unresolved_inputs", "plan_error", "heat_law")}


def audit(board, netlist, kpy):
    cli = ([os.environ["HASLAM_KICAD_CLI"]] if os.environ.get("HASLAM_KICAD_CLI")
           else shlex.split(os.environ.get("HASLAM_KICAD_WRAP", "")) + ["kicad-cli"])
    with tempfile.TemporaryDirectory() as td:
        copy = Path(td) / board.name
        for suffix in (".kicad_pcb", ".kicad_pro", ".kicad_dru"):
            shutil.copyfile(board.with_suffix(suffix), copy.with_suffix(suffix))
        table = board.parent / "fp-lib-table"
        if table.exists():
            shutil.copyfile(table, copy.parent / table.name)
        report = copy.with_suffix(".json")
        subprocess.run(cli + ["pcb", "drc", "--all-track-errors", "--format", "json", "--severity-all",
                              "--refill-zones", "-o", str(report), str(copy)], check=True,
                       stdout=subprocess.PIPE)
        d = json.loads(report.read_text())
        errors = sum(v["severity"] == "error" for v in d["violations"])
        opens = len(d["unconnected_items"])
        check = subprocess.run(kpy + [str(Path(__file__).with_name("board_matches.py")), str(copy),
                                      str(netlist)], stdout=subprocess.PIPE, text=True)
        if check.returncode:
            raise ValueError(check.stdout.strip() or "board matching failed")
        width = width_replay(copy, netlist)
        if copy.read_bytes() != board.read_bytes():
            raise ValueError("board changed during audit")
        receipt = json.loads((board.parent / "eval/modules.json").read_text())
        return dict(ok=not errors and not opens and not width["fail"], width=width,
                    errors=errors, opens=opens, netlist_and_parts=True,
                    modules=retained(copy, netlist.with_name(board.name), receipt))


if __name__ == "__main__":
    try:
        result = audit(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3:])
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))
    print(json.dumps(result))
