# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Run a deck in ngspice (batch mode) and read its `.meas` results.

ngspice is found on PATH, else inside the KiCad container (HASLAM_KICAD_WRAP, which ships ngspice).
Batch mode exits 0 when a `.meas` fails or a line is ignored, so the exit code is not trusted: a
measurement that does not print a value is reported as failed, and warning and error lines are kept.
"""
from __future__ import annotations

import math
import os
import re
import shlex
import shutil
import subprocess
import time
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

_VAL = re.compile(r"^\s*([a-z_][a-z0-9_]*)\s*=\s*([-+]?(?:\d+\.?\d*|\.\d+)(?:e[-+]?\d+)?)", re.I)


@dataclass
class Result:
    meas: dict = field(default_factory=dict)      # name (lower case) -> value
    failed: list = field(default_factory=list)
    problems: list = field(default_factory=list)  # warning and error lines
    seconds: float = 0.0
    ok: bool = True


def command():
    if path := shutil.which("ngspice"):
        return [path]
    wrap = os.environ.get("HASLAM_KICAD_WRAP")
    if wrap:
        return shlex.split(wrap) + ["ngspice"]
    raise RuntimeError("ngspice not found: put it on PATH or set HASLAM_KICAD_WRAP (the KiCad container ships it)")


# Only our generated cells opt in. An existing or custom testbench controls its own solver.
CELL_TRANSIENT = "* HaslamPCB generated single-transient cell"


@lru_cache(maxsize=8)
def _klu(cmd):
    """Probe the actual command, including wrappers. An unsupported option can exit zero."""
    try:
        p = subprocess.run([*cmd, "-b"], input="KLU probe\n.option klu\nV1 a 0 1\nR1 a 0 1k\n.op\n.end\n",
                           capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return not p.returncode and "Using KLU" in p.stdout + p.stderr and "No. of Data Rows" in p.stdout


def run(deck, workdir, names, timeout=900):
    """Run `deck` (text) in `workdir`; `names`: the .meas names to read.

    Generated cells prefer KLU when verified. HASLAM_SIM_KLU=0 leaves solver selection to ngspice.
    """
    wd = Path(workdir)
    wd.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    cmd = command()
    cell = CELL_TRANSIENT in deck.splitlines()
    if cell and os.environ.get("HASLAM_SIM_KLU") != "0" and _klu(tuple(cmd)):
        deck = deck.replace(CELL_TRANSIENT, CELL_TRANSIENT + "\n.option klu", 1)
    (wd / "deck.cir").write_text(deck)
    try:
        p = subprocess.run(cmd + ["-b", "deck.cir"], cwd=wd, capture_output=True, text=True, timeout=timeout)
        out = p.stdout + "\n" + p.stderr
    except subprocess.TimeoutExpired as e:
        out = (e.stdout or "") if isinstance(e.stdout, str) else ""
        r = Result(ok=False, problems=[f"timeout after {timeout} s"], seconds=time.time() - t0)
        r.failed = [n.lower() for n in names]
        return r
    (wd / "ngspice.log").write_text(out)
    r = Result(seconds=time.time() - t0)
    want = {n.lower() for n in names}
    for line in out.splitlines():
        m = _VAL.match(line)
        if m and m.group(1).lower() in want and m.group(1).lower() not in r.meas:
            value = float(m.group(2))
            if math.isfinite(value):
                r.meas[m.group(1).lower()] = value
        low = line.lower()
        if ("error" in low or "warning" in low) and "no compatibility mode" not in low:
            r.problems.append(line.strip()[:300])
    if re.search(r"timestep too small|\baborted\b", out, re.I):
        # an aborted run: anything measured after it (a .control block) saw a partial waveform
        r.problems.append("analysis aborted: " + (re.findall(r".*timestep too small.*", out, re.I) or ["?"])[0].strip()[:200])
        r.meas = {}
    # A control block can print a plausible peak even after an aborted run. Clear the
    # entire corner on failure since evaluate and the loop sweep consume individual values.
    incomplete = cell and ("haslam_cell_complete" not in out.splitlines() or
                           not want.issubset(r.meas) or any("error" in x.lower() for x in r.problems))
    if p.returncode or incomplete:
        r.problems.append(f"error: incomplete simulation (exit {p.returncode})")
        r.meas.clear()
    r.failed = sorted(want - set(r.meas))
    r.ok = not r.failed and not any("error" in x.lower() for x in r.problems)
    return r
