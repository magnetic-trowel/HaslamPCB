# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Audited dispatch and robust Pareto comparison. No board or technology assumptions."""
from dataclasses import dataclass, field
from math import isfinite
from time import perf_counter


class CoverageError(RuntimeError):
    """A requested capability disappeared, was bypassed or lacks evidence."""


@dataclass(frozen=True)
class Operator:
    name: str
    run: object
    requires: tuple = ()


@dataclass
class Registry:
    operators: dict = field(default_factory=dict)

    def register(self, *operators):
        for op in operators:
            if op.name in self.operators or not callable(op.run):
                raise CoverageError(f"Invalid or duplicate operator {op.name}")
            self.operators[op.name] = op
        return self

    def execute(self, context, *, required, unavailable=None, insist=(), trace=None):
        """Visit every registered operator. Missing inputs require an explicit reason.

        A required operator must exist. 'insist' additionally requires it to run.
        An external trace remains incomplete on exceptions, even during preflight.
        """
        if trace is None:
            trace = {}
        trace.clear()
        trace.update(complete=False, operators={})
        events = trace["operators"]
        unavailable = unavailable or {}
        missing = (set(required) | set(insist)) - self.operators.keys()
        unknown = unavailable.keys() - {k for op in self.operators.values() for k in op.requires}
        if missing or unknown:
            raise CoverageError(f"Absent operators {sorted(missing)}, unknown inputs {sorted(unknown)}")
        for op in self.operators.values():
            reasons = {k: unavailable[k] for k in op.requires if k in unavailable}
            event = events[op.name] = {}
            if reasons:
                event.update(status="unavailable", reasons=reasons)
                if op.name in insist or not all(str(r or "").strip() for r in reasons.values()):
                    raise CoverageError(f"Unavailable {op.name}: {reasons}")
                continue
            event["status"] = "running"
            start = perf_counter()
            try:
                evidence = op.run(context)
                if not isinstance(evidence, dict) or not evidence:
                    raise CoverageError(f"No evidence from {op.name}")
                event.update(status="ran", evidence=evidence)
            except Exception as exc:
                event.update(status="failed", error=type(exc).__name__)
                raise
            finally:
                event["seconds"] = perf_counter() - start
        trace["complete"] = True
        return trace


def intervals(samples):
    """Enclose all supplied mesh and scenario results. No implied confidence level."""
    rows = list(samples)
    if not rows or not rows[0] or any(r.keys() != rows[0].keys() for r in rows):
        raise ValueError("Missing or inconsistent objective axes")
    if any(not isfinite(x) for row in rows for x in row.values()):
        raise ValueError("Nonfinite objective")
    return {k: (min(row[k] for row in rows), max(row[k] for row in rows)) for k in rows[0]}


def frontier(boxes):
    """Minimization. Discard only with separated intervals on the same axes."""
    if not boxes:
        return []
    axes = next(iter(boxes.values())).keys()
    if not axes or any(b.keys() != axes or any(not (isfinite(x) and isfinite(y) and x <= y)
                       for x, y in b.values()) for b in boxes.values()):
        raise ValueError("Incomparable objectives")

    def dominates(a, b):
        return (all(a[k][1] <= b[k][0] for k in axes)
                and any(a[k][1] < b[k][0] for k in axes))

    return [i for i, b in boxes.items() if not any(dominates(a, b) for a in boxes.values())]


def evolve(starts, expand, *, generations, axes):
    """Exhaustive frontier expansion per round, with independent starts and migration.

    Each candidate is (stable identity, payload, measurement samples). The caller
    supplies all physical axes, including constraints expressed as costs. expand
    receives the entire current front to permit crossover. Never erase a parent
    on a failed edit. Previously explored parents stay available as donors.
    """
    if generations < 0 or not axes or len(set(axes)) != len(axes):
        raise ValueError("Invalid campaign")
    archive, boxes, origins = {}, {}, {}
    history = []
    seen = set()

    def add(rows, parent):
        for key, payload, samples in rows:
            box = intervals(samples)
            if box.keys() != set(axes):
                raise CoverageError(f"Objective drift on {key}")
            if key in boxes:
                if box != boxes[key]:
                    raise CoverageError(f"Changed measurement for {key}")
                continue
            archive[key], boxes[key], origins[key] = payload, box, parent

    add(starts, None)
    if not boxes:
        raise CoverageError("No eligible start")
    for generation in range(generations+1):
        ids = frontier(boxes)
        history.append(ids)
        if generation == generations:
            break
        donors = {k:archive[k] for k in ids}
        todo = ids if generation else list(archive)
        # Independent seeds get a turn even if dominated initially.
        for key in todo:
            if key in seen:
                continue
            seen.add(key)
            add(expand(key, archive[key], donors), key)
    return dict(front=history[-1], history=history, intervals=boxes, parents=origins)
