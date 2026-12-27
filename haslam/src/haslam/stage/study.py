# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""General routed-board refinement. Board adapters provide geometry and verification."""
from dataclasses import dataclass, field
import numpy as np
from haslam.optimization import CoverageError, evolve
from haslam.physics.pipeline import Physics
from .opportunities import Routing, compare
from .operating import operating


@dataclass(frozen=True)
class Study:
    """Terminal tokens are ref.pin. All scenarios use the same dwell weights."""
    drive: dict
    weights: tuple
    returns: tuple
    switches: tuple
    protected: tuple
    sense: dict = field(default_factory=dict)
    voids: tuple = ()
    via: tuple = ()
    capped: bool = False
    pitches: tuple = (.6,.3)
    temperatures: tuple = (0.,)
    # (frequency in Hz, real RMS quadrature, imaginary RMS quadrature)
    harmonics: tuple = ()
    physics: Physics | None = None
    sheet_only: bool = False
    lead_cases: tuple = ()

    def assess(self, board, fills, physical=None, *, receipt=None):
        """Mesh and supplied temperature envelopes. Thermal and circuit plugins
        consume the same board, actual fills and per-layer heat samples.
        """
        if self.switches and self.physics is None and not self.sheet_only:
            raise CoverageError("Switching study needs a circuit model or explicit sheet_only diagnostic")
        if not self.pitches or not self.temperatures:
            raise ValueError("No operating envelope")
        if not board.outline:
            raise ValueError("Outline required")
        nets = {p.net for f in board.footprints for p in f.pads}
        nets.update(t.net for t in board.tracks)
        nets.update(fills)
        missing = set(self.returns+self.switches+self.protected)-nets
        if missing:
            raise ValueError(f"Unknown classified nets {sorted(missing)}")
        if self.lead_cases and self.lead_cases[0]:
            if not self.sheet_only or self.physics is not None:
                raise CoverageError("Circuit models require an explicit populated footprint")
            # Keep each mesh and contact scenario in the promotion envelope.
            # Only the hottest fine sheet drives proposal generation.
            rows=[]
            worst=None
            for indices in self.lead_cases:
                state,samples=self._samples(board,fills,physical,indices)
                rows.extend(samples)
                if worst is None or state["watts"]>worst["watts"]:
                    worst=state
            nominal,samples=worst,rows
        else:
            nominal,samples=self._samples(board,fills,physical,None)
        if self.physics is not None:
            samples = self.physics.augment(board,fills,samples,receipt if receipt is not None else {})
        return Routing(board,fills,self.drive,nominal,self.returns,self.switches,self.protected,
                       self.voids,self.capped,self.via),samples

    def _samples(self,board,fills,physical,indices):
        samples = []
        for pitch in sorted(self.pitches,reverse=True):
            ac = 0.
            for hz,real,imag in self.harmonics:
                if not hz>0 or real.keys()!=imag.keys():
                    raise ValueError("Missing harmonic quadrature")
                for quadrature in (real,imag):
                    ac += operating(board,fills,quadrature,self.weights,pitch=pitch,hz=hz,lead_indices=indices)['watts']
            nominal = operating(board,fills,self.drive,self.weights,pitch=pitch,sense=self.sense,lead_indices=indices)
            for delta in self.temperatures:
                state = nominal if delta==0 else operating(board,fills,self.drive,self.weights,
                        pitch=pitch,sense=self.sense,temperature_delta=delta,lead_indices=indices)
                costs = dict(dc_w=state['watts'],worst_net_w=max(state['loss'].values()))
                if self.harmonics:
                    costs['ac_reference_w'] = ac
                if self.sense:
                    costs['sense_v'] = max(float(np.max(abs(v))) for v in state['offset'].values())
                if physical:
                    extra = physical(board,fills,state,pitch,delta)
                    if not extra or extra.keys() & costs.keys():
                        raise CoverageError('Missing or duplicate physical axes')
                    costs.update(extra)
                samples.append(costs)
        return nominal,samples

    def run(self, seeds, realize, *, generations, trace, physical=None, require_axes=(), require_models=(), require_evaluated=(), extra=None,
            samples_out=None):
        """seeds: stable id -> (board, fills). realize(parent_id, op, spec) returns
        a refilled, DRC-checked (board, fills) pair or a reason for rejection.
        Save candidates under parent_id + '/' + op. Seed geometry is never mutated.
        """
        trace.clear()
        if samples_out is not None:
            samples_out.clear()
        trace.update(complete=False, rounds={}, models=dict(
            pitches=self.pitches,temperatures=self.temperatures,weights=self.weights,
            sheet_only=self.sheet_only,providers=self.physics.required if self.physics else (),
            harmonics_hz=[h[0] for h in self.harmonics],external_physics=physical is not None))
        if not seeds or any('/' in k or not k for k in seeds):
            raise ValueError("Independent seed identifiers required")
        trace['physics'] = {}
        if self.lead_cases:
            trace["models"]["sheet_lead_cases"]=self.lead_cases
        missing = set(require_models) - set(self.physics.required if self.physics else ())
        if missing:
            raise CoverageError(f"Missing required models {sorted(missing)}")
        def assess(key,pair):
            receipt = trace['physics'].setdefault(key,{}) if self.physics is not None else None
            c, samples = self.assess(*pair,physical=physical,receipt=receipt)
            if samples_out is not None:
                samples_out[key] = samples
            if set(require_axes)-samples[0].keys():
                raise CoverageError('Missing required physical model')
            return c,samples
        starts = [(name,*assess(name,pair)) for name,pair in seeds.items()]
        def expand(key,ctx,donors):
            candidates = {}
            def check(name,spec):
                result = realize(key,name,spec)
                if isinstance(result,str):
                    return result
                c,samples = assess(key+'/'+name,result)
                candidates[name] = (c,samples)
                return c,samples
            receipt = trace['rounds'][key] = {}
            parent,rows = ctx
            compare(parent,rows,check,trace=receipt,extra=extra)
            for name,(child,samples) in candidates.items():
                if 'objectives' in receipt['operators'][name]['evidence']['result']:
                    yield key+'/'+name,(child,samples),samples
        result = evolve([(k,(c,s),s) for k,c,s in starts],expand,
                        generations=generations,axes=list(starts[0][2][0]))
        evaluated = {}
        for key,receipt in trace['rounds'].items():
            for name,event in receipt['operators'].items():
                if event.get('evidence',{}).get('evaluated'):
                    evaluated.setdefault(name,[]).append(key)
        trace['evaluated'] = evaluated
        missing = set(require_evaluated)-evaluated.keys()
        if missing:
            raise CoverageError(f"No evaluated alternatives for {sorted(missing)}")
        trace.update(complete=True,front=result['front'])
        return result
