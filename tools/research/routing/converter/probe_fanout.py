# SPDX-License-Identifier: GPL-3.0-or-later
"""Evaluate the early fanout checkpoint on a saved placement without relaxing it."""

import argparse
import json
from pathlib import Path
from haslam.board.kicad_file import load
from haslam.elastic import io, fanout


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("board", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    design = io.load(args.board)
    # io.load centers all unlocked bodies for seeding. Restore the actual poses.
    parts = {fp.uuid: fp for fp in load(str(args.board)).footprints}
    for body in design.bodies:
        (ref,) = body.refs
        fp = parts[design.uuids[ref]]
        body.x, body.y, body.theta, body.side = fp.x, fp.y, fp.rot, fp.side
    report, pushes = fanout.checkpoint(args.output, 1)(design, None, 180, print)
    report["proposed_pushes"] = len(pushes)
    args.output.write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
