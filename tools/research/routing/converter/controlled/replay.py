# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Run only the corrected layout and finishing diagnostics after the primary pair."""
from driver import Run, W, elastic


def finish():
    r = Run("fixed", "obd-rated")
    b = r.obd()
    before = W / "runs/obd-normal/new"
    final = r.d / b.name
    r.module(
        "finish", "route.cli", "finish",
        before / "placed" / b.name, before / "joined" / b.name, final,
        "--time", "500", "--parts", "tails,taut,power,trim,balance,return_vias",
        "--workdir", "finish-work",
    )
    r.verify(final)


if __name__ == "__main__":
    elastic("fixed")
    finish()
