# SPDX-License-Identifier: GPL-3.0-or-later
"""Prepare a separate benchmark input for de novo Elastic placement.

Elastic assumes an unplaced input and preserves source routes on write.
Use only for a rerouting experiment where all traces and vias are free.
Fixed pours, project rules, footprint geometry and intent stay in force.
An existing zone tied to the old placement still needs separate review.
"""
from argparse import ArgumentParser
from pathlib import Path

from haslam.board.kicad_file import load
from haslam.route import critical_write


def prepare(source, directory):
    source, directory = Path(source), Path(directory)
    board = load(str(source))
    routes = [*board.tracks, *board.vias]
    if any(t.locked or not t.uuid for t in routes):
        raise ValueError("requires fully replaceable routing with stable IDs")
    directory.mkdir(parents=True, exist_ok=False)
    copy = critical_write.stage(source, directory)
    critical_write.edit(source, copy, remove={t.uuid for t in routes})
    fresh = load(str(copy))
    if fresh.tracks or fresh.vias or len(fresh.zones) != len(board.zones):
        raise ValueError("incomplete route reset or changed zone inventory")
    return copy


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("new_directory", type=Path)
    args = parser.parse_args()
    print(prepare(args.source, args.new_directory))
