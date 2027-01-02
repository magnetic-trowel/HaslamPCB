# SPDX-License-Identifier: GPL-3.0-or-later
"""Verifier timing for the separate, fixed-anchor Camera registration only."""
import csv
from pathlib import Path
import sys

import grade21

PLAN = "a12dbb0231d64c2bdb2ba14927784003896d4f3fcd730ae2deae3576b301d298"
HEADER = "b6b445a3f1ed2e37d8a3c564aa84ff03f6215c3d4f0818d379b6e1a61435a6d5"


if __name__ == "__main__":
    work = Path.cwd()
    exports = Path(sys.argv[1])
    c = grade21.copper
    if c.lock.sha(work/"plan/fieldplan.json") != PLAN or c.lock.digest(c.g.pin(work/"plan")) != HEADER:
        raise ValueError("not the projected Camera plan")
    c.PLAN, c.HEADER, c.BOARDS = PLAN, HEADER, ("camera",)
    grade21.primary.PLAN, grade21.primary.HEADER = PLAN, HEADER
    import grade_coverage
    data = grade_coverage.summary(work/"independent-matched-camera", exports, Path(grade21.__file__).with_name("grade_novel.py"))
    with (exports/"data/mount-coverage.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(data))
        w.writeheader()
        w.writerow(data)
    print(data["records"], data["reported_kcl_count"], data["max_abs_kcl"], data["max_abs_energy_residual"])

