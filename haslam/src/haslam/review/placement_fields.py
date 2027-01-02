# SPDX-License-Identifier: GPL-3.0-or-later
"""Port-oriented, batched partial inductance estimates before routing."""
import numpy as np


def _integral(offset, a, b, width, n):
    """Integrate one chord analytically, then symmetrize for reciprocity."""
    t = (np.arange(n)+.5)/n

    def along(delta, x, y):
        length = np.linalg.norm(y,axis=1)
        unit = y / np.where(length>0,length,1.)[:,None]
        r = delta[:,None,:]+x[:,None,:]*t[None,:,None]
        parallel = np.einsum("bni,bi->bn",r,unit)
        normal = r[:,:,0]*unit[:,None,1]-r[:,:,1]*unit[:,None,0]
        d = np.hypot(normal,width[:,None])
        result = np.arcsinh(parallel/d)+np.arcsinh((length[:,None]-parallel)/d)
        return result.mean(axis=1)/np.where(length>0,length,1.)

    return .05*(a*b).sum(axis=1)*(along(offset,a,b)+along(-offset,b,a))


class Receivers:
    """Compare signed and unsigned Neumann sums on ordered terminal chords.

    Coordinates in mm make mu0/(4 pi) = 0.1 nH/mm. Use the smaller
    half-land width as a finite contact scale, never an assumed stackup.
    Only declared copper legs enter. No imagined paths through packages.
    """
    def __init__(self, model, checks):
        terminals = {}
        for i, (net, pin) in enumerate(zip(model.net, model.pin)):
            if pin:
                terminals.setdefault((net, pin), []).append(i)
        self.ports = {}
        self.held = {}
        for name, loop in sorted(checks.get("loops", {}).items()):
            if not loop.get("receiver"):
                continue
            try:
                def leg(net, source, sink):
                    (a,), (b,) = terminals[net, source], terminals[net, sink]
                    if a == b:
                        raise ValueError("coincident pin")
                    return a, b
                groups = tuple([leg(*v) for v in loop[k]] for k in ("drive", "receiver"))
                if not all(groups):
                    raise ValueError("empty loop")
                self.ports[name] = groups
            except (KeyError, ValueError, TypeError):
                self.held[name] = "Unresolved or ambiguous receiver terminal"
        self.active = list(dict.fromkeys(i for groups in self.ports.values()
                                         for group in reversed(groups) for pair in group for i in pair))
        self.model = model

    def evaluate(self, boxes, *, explain=False):
        if not self.ports:
            return {}, {}
        centers = (boxes[:, :, :2]+boxes[:, :, 2:])*.5
        radii = (boxes[:, :, 2:]-boxes[:, :, :2]).min(axis=2)*.5
        details = {}
        peak, envelope = np.zeros((2,len(boxes)))
        for name, (drive, receiver) in self.ports.items():
            levels = []
            for n in (2, 4):
                signed, gross = np.zeros((2,len(boxes)))
                strongest = None
                for i,j in drive:
                    a = centers[:,j]-centers[:,i]
                    for u,v in receiver:
                        b = centers[:,v]-centers[:,u]
                        width = radii[:,[i,j,u,v]].min(axis=1)
                        if np.any(width<=0):
                            raise ValueError("pickup needs finite land area")
                        term = _integral(centers[:,i]-centers[:,u],a,b,width,n)
                        signed += term
                        gross += abs(term)
                        if explain and (strongest is None or abs(term[0])>abs(strongest[0])):
                            strongest = float(term[0]), (i,j), (u,v)
                peak = np.maximum(peak,abs(signed))
                envelope = np.maximum(envelope,gross)
                if explain:
                    levels.append(float(signed[0]))
            if explain:
                def describe(pair):
                    i,j = pair
                    return [self.model.net[i],self.model.pin[i],self.model.pin[j]]
                value, source, sink = strongest
                details[name] = dict(signed_nH=levels, strongest_nH=value,
                                     drive=describe(source), receiver=describe(sink),
                                     shared_nets=sorted({self.model.net[i] for i,_ in drive}
                                                        & {self.model.net[i] for i,_ in receiver}))
        return dict(chord_pickup_nH=peak, uncancelled_nH=envelope), details
