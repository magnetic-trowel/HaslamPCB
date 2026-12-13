# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Secondary audit using design-provided terminal splits, outside the main timing."""

from driver import Run, W, sys


def audit(case, v):
    r = Run(v, case + "-paths")
    b = r.obd()
    d = W / "runs" / case / v / "eval"
    r.step(
        "paths",
        [
            sys.executable,
            r.s / "scripts/width_check.py",
            d / b.name,
            b.parent / "netlist.json",
            "--injections",
            b.parents[2] / "width_injections.json",
            "--json",
            "paths.json",
        ],
        (0, 1),
    )


if __name__ == "__main__":
    for mode in ["normal", "elastic"]:
        for rev in ["base", "new"]:
            audit("obd-" + mode, rev)
