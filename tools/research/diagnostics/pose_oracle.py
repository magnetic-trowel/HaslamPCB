#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Pose files for the pose-transplant diagnostic (haslam.place.pose_tiers): every part's pose on a board as the human
placed it. Written outside the method's sandbox; a diagnostic, never an input of a real run.

usage: pose_oracle.py OUTDIR HUMAN.kicad_pcb[.gz] ...      (needs haslam importable)
"""
import gzip
import json
import sys
import tempfile
from pathlib import Path

from haslam.board.kicad_file import load
from haslam.place.pose_tiers import SCHEMA, board_key


def read(path):
    path = Path(path)
    if path.suffix != ".gz":
        return load(str(path))
    with tempfile.TemporaryDirectory() as td:
        f = Path(td) / path.stem
        f.write_bytes(gzip.decompress(path.read_bytes()))
        return load(str(f))


def write_oracle(outdir, path):
    b = read(path)
    off = [f.ref for f in b.footprints if not f.on_board and f.pads]
    f = Path(outdir) / f"{board_key(b)}.json"
    f.write_text(json.dumps(dict(schema=SCHEMA, poses={p.uuid: [p.x, p.y, p.rot, p.side] for p in b.footprints})) + "\n")
    return f, len(b.footprints), off


def main(argv):
    Path(argv[0]).mkdir(parents=True, exist_ok=True)
    for p in argv[1:]:
        f, n, off = write_oracle(argv[0], p)
        print(f.name, n, "parts", f"off the board: {off[:8]}" if off else "", p, flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
