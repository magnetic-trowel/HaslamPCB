# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Board physics providers with mandatory measurements and per-candidate receipts."""
from dataclasses import dataclass
from typing import Callable

from haslam.optimization import Registry, Operator, CoverageError, intervals


@dataclass(frozen=True)
class Observation:
    """One joint operating/process corner. All objective values are minimized."""
    costs: dict
    evidence: dict


@dataclass(frozen=True)
class Model:
    """A provider owns its internally correlated corners and mesh refinements."""
    name: str
    evaluate: Callable
    axes: tuple
    witnesses: tuple


@dataclass(frozen=True)
class Physics:
    """Evaluate each model once per candidate, independently of the sheet sweep.

    Products across providers are conservative. Correlated quantities that share
    a process or load must be evaluated by one provider, never added across rows.
    """
    models: tuple
    required: tuple

    def solve(self, board, fills, trace):
        trace.clear()
        trace.update(complete=False)
        rows = [{}]
        registry = Registry()
        def bind(model):
            if not model.axes or not model.witnesses:
                raise CoverageError(f"{model.name}: undeclared objectives or evidence")
            def run(context):
                nonlocal rows
                samples, proof = [], []
                for result in model.evaluate(*context):
                    if set(model.axes)!=result.costs.keys():
                        raise CoverageError(f"{model.name}: objective schema changed")
                    missing = set(model.witnesses)-result.evidence.keys()
                    if missing or not result.evidence or any(result.evidence[k] is None for k in model.witnesses):
                        raise CoverageError(f"{model.name}: missing evidence {sorted(missing)}")
                    if rows[0].keys() & result.costs.keys():
                        raise CoverageError(f"{model.name}: duplicate physical axes")
                    samples.append(result.costs)
                    proof.append(result.evidence)
                if not samples:
                    raise CoverageError(f"{model.name}: no solved corners")
                bounds = intervals(samples)
                rows = [dict(a,**b) for a in rows for b in samples]
                return dict(intervals=bounds,observations=proof)
            return Operator(model.name,run)
        if not self.models or not self.required:
            raise CoverageError("Empty physics contract")
        registry.register(*(bind(model) for model in self.models))
        registry.execute((board,fills),required=self.required,insist=self.required,trace=trace)
        return rows

    def augment(self, board, fills, base, trace):
        additions = self.solve(board,fills,trace)
        if additions[0].keys() & base[0].keys():
            trace['complete'] = False
            raise CoverageError("Physical model overwrote a sheet objective")
        return [dict(a,**b) for a in base for b in additions]
