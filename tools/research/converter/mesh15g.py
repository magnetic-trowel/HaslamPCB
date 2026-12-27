# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Bounded AC refinement on fixed PCB copper, including nonlocal return currents."""
from time import perf_counter
import numpy as np
from broad15b import StageBoard,thermal_geometry,assemble,simulate,BAND
from adaptive15e import estimate
from amr10 import indicators,condition
from kernel12d import magnetic
from energy15f import corrected
from switch15 import metrics
from catalog13 import require


class Interactions:
    """One generation of verified pair integrals. No disk or cross-job state."""
    def __init__(self):
        self.previous = {}

    def stage(self,mesh,grant,cost,stats):
        if self.previous and cost+self.previous['matrix'].nbytes>grant:
            self.previous.clear()
        staged = self.previous.copy()
        old = staged.get('indices',{})
        def kernel(current,cache):
            require(current is mesh and staged is cache,'unexpected cache owner')
            g = magnetic(mesh,cache)
            mask = np.zeros(len(g),bool)
            for key,i in cache['indices'].items():
                mask[i] = key in old
            n = int(mask.sum())
            stats.update(reused=n*(n-1)//2,pairs=len(g)*(len(g)-1)//2,
                         cache_bytes=g.nbytes)
            return corrected(mesh,g,stats,retained=mask)
        return kernel,staged


def priorities(mesh,fs,B,arms,area,dc,modes,model):
    # Resolve the full multiport transfer at octave intervals. Normalizing
    # separately protects weak ports under a different commutation sequence.
    require(0<fs<=model.band,'invalid switching band')
    hz = np.unique(np.r_[fs*2.**np.arange(1+int(np.log2(model.band/fs))),model.band])
    z = 2j*np.pi*hz[:,None]*model.tau
    weights = (z/(1+z))[:,:,None]*model.g
    ac = dc-modes @ weights
    fields = np.column_stack([dc,*ac])
    features,size = indicators(mesh,B,arms,area,fields)
    # Favor large unresolved triangles over repeatedly splitting short pad
    # edges. Use the actual modal change as well as total AC and DC fields.
    dynamic,_ = indicators(mesh,B,arms,area,np.column_stack(list(ac-dc)))
    score = np.maximum(features,dynamic).max(axis=1)*size**2
    return score


def split(mesh,score,grant,fraction):
    order = np.argsort(-score,kind='stable')
    total = score.sum()
    count = min(int(np.searchsorted(np.cumsum(score[order]),fraction*total))+1,
                np.count_nonzero(score),max(1,len(score)//10))
    while count:
        child = condition(mesh.refine(order[:count],longest=True))
        if estimate(child)<=grant:
            return child,float(score[order[:count]].sum()/total)
        count //= 2
    return None,0.


def levels(path,m,*,grant=4<<30,span=3.5,steps=2,cache=True,fraction=.65,process=None):
    """Yield successive solves. Stop early by closing the generator."""
    require(type(steps)==int and steps>=0 and 0<fraction<=1 and
            np.isfinite(span) and span>0 and type(grant)==int and grant>0,'invalid AMR policy')
    start = perf_counter()
    pairs = Interactions()
    reuse = None
    for _ in range(8):
        d = StageBoard(path,m['kind'],span,True,repair_seams=True,process=process)
        if estimate(d.mesh)<=.7*grant or span>=12:
            break
        span = min(12.,span*1.4)
    d = thermal_geometry(d)
    for j in range(steps+1):
        mesh = d.mesh
        cost = estimate(mesh)
        if cost>grant:
            raise MemoryError('boundary mesh exceeds field budget')
        info = dict(span_mm=span,estimate=cost)
        def observe(*args):
            nonlocal score
            score = priorities(mesh,m['fs'],*args)
        score = None
        kernel,stage = pairs.stage(mesh,grant,cost,info)
        options = dict(kernel=kernel,observe=observe if j<steps else None)
        f = assemble(d,False,BAND,grant,True,[],start,options,cache=stage,reuse=reuse)
        if cache:
            pairs.previous = stage
            reuse = f['thermal']
        info.update(f['energy'])
        info.update(faces=f['faces'],cycles=f['cycles'],integrals_s=f['integrals_s'],
                    thermal_s=f['thermal_s'],assembly_s=perf_counter()-start)
        yield f,info
        del f,kernel,stage,options
        if j==steps:
            return
        start = perf_counter()
        child,share = split(mesh,score,grant,fraction)
        info['marked_share'] = share
        if child is None:
            return
        d.mesh = child


def screen(path,m,r,*,cache=True,steps=2,grant=4<<30):
    start = perf_counter()
    history = []
    for f,info in levels(path,m,cache=cache,steps=steps,grant=grant):
        rows = simulate(m,f,[1.25,1.],retry_transition=True)
        info.update(metrics=metrics(rows),elapsed=perf_counter()-start,
                    modes=[x['mode'] for x in rows],transition=any(x.get('transition_unresolved') for x in rows))
        history.append(info)
        del f
    return dict(history=history,rows=rows,seconds=perf_counter()-start)
