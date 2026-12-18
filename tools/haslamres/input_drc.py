#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Write a task input's DRC record (haslambench score.input_drc_record: its DRC report, strict-profile report,
footprint refs and the errors no method can avoid) as gzipped JSON (haslamres stores it as tasks/<id>/input-drc.json.gz).

  input_drc.py --board TASK/<kind>/input/board.kicad_pcb --work DIR --out FILE.json.gz"""
import argparse
import gzip
import json
import os
from pathlib import Path

from haslambench import score


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--board", required=True)
    ap.add_argument("--work", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    Path(a.work).mkdir(parents=True, exist_ok=True)
    rec = score.input_drc_record(Path(a.board), Path(a.work))
    tmp = Path(f"{a.out}.{os.getpid()}")
    with gzip.open(tmp, "wt", compresslevel=6) as f:
        json.dump(rec, f)
    os.replace(tmp, a.out)


if __name__ == "__main__":
    main()
