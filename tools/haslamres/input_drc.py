#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Write a task input's DRC record (haslambench score.input_drc_record: its DRC report, strict-profile report,
footprint refs and the errors no method can avoid) as gzipped JSON (haslamres stores it as tasks/<id>/input-drc.json.gz).

  input_drc.py --board TASK/<kind>/input/board.kicad_pcb --work DIR --out FILE.json.gz
  input_drc.py --rejudge input-drc.json.gz --out input-blocking.json    (after a change of how reports are judged)"""
import argparse
import gzip
import json
import os
import time
from pathlib import Path

from haslambench import score


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--board")
    ap.add_argument("--work")
    ap.add_argument("--rejudge", help="a stored input-drc.json.gz: its blocking errors under this scorer (no KiCad)")
    ap.add_argument("--out", required=True, help="the record; with --rejudge the input-blocking.json")
    a = ap.parse_args()
    if a.rejudge:
        with gzip.open(a.rejudge, "rt") as f:
            rec = json.load(f)
        Path(a.out).write_text(json.dumps(dict(blocking=score.blocking_errors(rec["report"], rec["refs"]),
                                               score_version=score.SCORE_VERSION, at=time.strftime("%FT%TZ", time.gmtime()))))
        return
    if not (a.board and a.work):
        ap.error("--board and --work, or --rejudge")
    Path(a.work).mkdir(parents=True, exist_ok=True)
    rec = score.input_drc_record(Path(a.board), Path(a.work))
    tmp = Path(f"{a.out}.{os.getpid()}")
    with gzip.open(tmp, "wt", compresslevel=6) as f:
        json.dump(rec, f)
    os.replace(tmp, a.out)


if __name__ == "__main__":
    main()
