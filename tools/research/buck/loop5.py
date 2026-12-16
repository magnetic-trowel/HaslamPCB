# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Bounded one-predecessor reuse for the M5 routed design loop."""
import hashlib
from pathlib import Path
from time import perf_counter
import numpy as np


def accelerate(step,start,tol=.002,limit=14,*,history=None):
    """Anderson mixing with at most three residual differences.

    Accept only a measured fixed point. If extrapolation crosses a model
    boundary or stalls, let the caller restart its ordinary cold iteration.
    """
    state = np.asarray(start,float)
    values,residuals = [],[]
    for i in range(limit):
        if not np.all((state>=-40)&(state<=150)):
            raise ArithmeticError("temperature outside model")
        value,result = step(state)
        residual = value-state
        error = np.max(abs(residual))
        if error<tol and np.all((value>=-40)&(value<=150)):
            if history is not None and residuals:
                history['D'] = np.diff(residuals+[residual],axis=0).T
                history['F'] = np.diff(values+[value],axis=0)
            return dict(result,iterations=i+1,residual_K=float(error),state=value)
        if residuals and error>np.max(abs(residuals[-1])):
            values.clear()
            residuals.clear()
        values = values[-3:]+[value]
        residuals = residuals[-3:]+[residual]
        state = value
        if i==0 and history:
            # Secants from the previous line are predictors only.
            correction = np.linalg.lstsq(history['D'],residual,rcond=1e-7)[0] @ history['F']
            if np.max(abs(correction))<=2*error:
                state = value-correction
        if len(values)>1:
            D = np.diff(residuals,axis=0).T
            weights = np.linalg.lstsq(D,residual,rcond=1e-7)[0]
            correction = weights @ np.diff(values,axis=0)
            if np.max(abs(correction))<=2*error:
                state = value-correction
    raise ArithmeticError("thermal acceleration stalled")


class DesignLoop:
    """Reuse exact integrals across edits. Hold solver options fixed."""
    def __init__(self,**options):
        from copy import deepcopy
        self._options = deepcopy(options)
        self._cache = {}
        self._job = None
        self._seeds = {}

    def update(self,path):
        from joint5 import Joint
        begin = perf_counter()
        digest = hashlib.sha256(Path(path).read_bytes()).hexdigest()
        hit = self._job is not None and self._job.digest==digest
        if not hit:
            # Replace cache entries only after successful extraction.
            cache = self._cache.copy()
            job = Joint(path,cache=cache,**self._options)
            if job.digest!=digest:
                raise ValueError("PCB changed during update")
            self._cache,self._job = cache,job
        self.setup = perf_counter()-begin
        self.retained = self._cache['faces' if hit else 'retained']
        self.faces = self._cache['faces']
        return self

    def run(self,vin=13.,level='screen',ambient=25.,*,capture=False):
        job = self._job
        if job is None:
            raise ValueError("load a routed design before screening")
        if level=='full':
            raise ValueError("use a fresh Joint for direct controls")
        key = vin,ambient
        state = None
        if key in self._seeds:
            pins,grid = self._seeds[key]
            if grid.shape==job.board.shape:
                state = np.r_[pins,job.transfer.T @ grid.ravel()]
        row = job.run(vin,level,ambient,capture=capture,initial=state)
        if key not in self._seeds and len(self._seeds)>=3:
            self._seeds.pop(next(iter(self._seeds)))
        self._seeds[key] = row['state'][:7].copy(),row['surface'].copy()
        return dict(row,digest=job.digest)
