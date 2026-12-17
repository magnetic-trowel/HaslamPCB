# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Proposal stream helpers and the shared-bank loop patterns of power-stage synthesis."""
from dataclasses import asdict, is_dataclass


def interleave(streams):
    """A failed specialist must not suppress other independent proposals."""
    def attempt(stream):
        try:
            yield from stream()
        except (ValueError, ArithmeticError, RuntimeError, OSError, LookupError) as exc:
            yield ("planning", (), 1., {"failure": f"{type(exc).__name__}: {exc}"})

    active = [attempt(stream) for stream in streams]
    while active:
        for stream in active.copy():
            try:
                yield next(stream)
            except StopIteration:
                active.remove(stream)


def record_edits(edits):
    """Convert placements only after search so retries still use typed poses."""
    result = []
    for kind, nets, factor, request in edits:
        if request and is_dataclass(request.get("proposal")):
            request = dict(request, proposal=asdict(request["proposal"]))
        result.append((kind, nets, factor, request))
    return tuple(result)


def shared_paths(banks):
    import numpy as np
    if not banks or not banks[0].names:
        raise ValueError("empty shared bank")
    names = banks[0].names
    if len(set(names)) != len(names) or any(
            b.names != names or b.parts != banks[0].parts or len(b.drives) != len(names)
            for b in banks):
        raise ValueError("inconsistent shared components")
    drives = [row for bank in banks for row in bank.drives]
    keys = sorted(set().union(*drives))
    incidence = np.array([[row.get(k, 0.) for k in keys] for row in drives])
    table = incidence.reshape(len(banks), len(names), -1)
    if (not np.allclose(table-table[:, :1], table[:1]-table[:1, :1], rtol=0., atol=1e-12)
            or np.linalg.matrix_rank(incidence) != len(names)+len(banks)-1):
        raise ValueError("nonseparable sources or repeated sink")
    # Abstract graph keys, never physical terminal labels.
    patterns = tuple(((("bank", name), ("load", i)), (("return", i), ("cap", name)))
                     for i in range(len(banks)) for name in names)
    return drives, patterns
