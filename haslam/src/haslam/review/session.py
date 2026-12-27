# SPDX-License-Identifier: GPL-3.0-or-later
"""Bounded process-local reuse for an ordered batch of editor snapshots."""
from collections import OrderedDict
from hashlib import sha256
from pathlib import Path

from .dc import Snapshot


def _key(path):
    return (path, sha256(path.read_bytes()).digest(), *(
        sha256(p.read_bytes()).digest() if p.is_file() else None
        for p in (path.with_suffix(".kicad_pro"), path.with_suffix(".kicad_dru"))))


class Session:
    def __init__(self):
        self.cache = OrderedDict()
        self.hits = 0

    def snapshot(self, path, previous=None):
        path = Path(path).absolute()
        inputs = _key(path)
        # A baseline changes fill validity even when the candidate bytes match.
        key = (inputs, previous.board_sha256 if previous else None,
               tuple(sorted(previous.inputs.items())) if previous else ())
        if key in self.cache:
            self.hits += 1
            self.cache.move_to_end(key)
            return self.cache[key]
        board = Snapshot(path, previous=previous)
        if inputs != _key(path) or board.saved.board_sha256 != inputs[1].hex():
            raise ValueError("board or rules changed during review")
        self.cache[key] = board
        if len(self.cache) > 3:
            self.cache.popitem(last=False)
        return board


def batch(jobs):
    from haslam.physics.incremental import quadratures
    from .__main__ import main
    if not isinstance(jobs, list) or not jobs or any(
            not isinstance(job, list) or not job or not all(isinstance(a, str) for a in job)
            for job in jobs):
        raise ValueError("batch expects a nonempty array of argument arrays")
    session = Session()
    status = 0
    with quadratures():
        for job in jobs:
            status |= main(job, session=session)
    return status
