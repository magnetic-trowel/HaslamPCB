# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""check.py RUN..: KiCad's design-rule check of RUN/out/board.kicad_pcb, twice: with the copper areas as saved, and refilled.

A file saved with stale areas can have an open pad that a refill hides (it happened once in 26 boards), and the reverse; both must be 0.
kicad-cli: HASLAM_KICAD_CLI, else `kicad-cli` on the path."""
import json, os, shlex, subprocess, sys, tempfile
from pathlib import Path

CLI = shlex.split(os.environ.get("HASLAM_KICAD_CLI", "kicad-cli"))


def check(board, refill):
    with tempfile.TemporaryDirectory(dir=board.parent) as t:
        out = Path(t) / "drc.json"
        cmd = [*CLI, "pcb", "drc", "--severity-error", "--format", "json", "-o", str(out), *(["--refill-zones"] if refill else []), str(board)]
        p = subprocess.run(cmd, capture_output=True, text=True)
        if not out.exists():
            raise SystemExit(f"{board}: kicad-cli gave no report\n{p.stderr[-800:]}")
        d = json.loads(out.read_text())
        return len(d["violations"]), len(d["unconnected_items"])


bad = 0
for run in map(Path, sys.argv[1:]):
    board = (run / "out/board.kicad_pcb").resolve()
    for refill in (False, True):
        e, o = check(board, refill)
        bad += e + o
        print(f"{run.name:20} {'refilled' if refill else 'as saved'}: {e} errors, {o} open")
sys.exit(bool(bad))
