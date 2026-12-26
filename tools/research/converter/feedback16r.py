# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Periodically switched converter with a host return two-port and thermal backflow."""
import numpy as np
import scipy.sparse as sp
from scipy.sparse.linalg import splu
from boundary16q import interface,sheet
from joint16 import require,diagnostics
from broad15b import simulate
from switch15 import metrics
from interference16j import currents,score


class Contact:
    """Share the native thermal factor and joint responses across placements."""
    def __init__(self,mesh,pads):
        self.mesh = mesh
        self.C = interface(mesh.tri.points,pads,mesh.K.shape[0])
        self.W = mesh.factor.solve(self.C)
        self.Z = self.C.T @ self.W


class Network:
    def __init__(self,contact,host,xy,direct=False,*,cache=None):
        if cache is not None and not direct:
            from joint16 import digest
            key = digest([host,np.asarray(xy).tolist()])
            entries = cache.setdefault('sheets',{})
            if key in entries:
                self.E,self.R,self.transfer,self.host,self.J,self.heat = entries[key]
                self.contact,self.direct = contact,False
                self.Z = contact.Z+self.E.T @ self.J+20*np.eye(4)
                cache['hits'] = cache.get('hits',0)+1
                return
        basis = np.array([[[1.,0],[0,0]],[[0.,0],[0,1]],[[1.,1],[1,1]]])
        H,E,heat,_,self.R,self.transfer = sheet(host,xy,basis,direct)
        self.heat = heat
        self.contact = contact
        self.direct = direct
        self.E = E
        if direct:
            U = sp.csc_matrix(np.vstack((contact.C,-E)))
            K = sp.block_diag((contact.mesh.K,H),format='csc')+.05*(U @ U.T)
            self.factor = splu(K,permc_spec='COLAMD')
        else:
            factor = splu(H.tocsc())
            self.host = factor.solve(heat)
            self.J = factor.solve(E)
            self.Z = contact.Z+E.T @ self.J+20*np.eye(4)
            if cache is not None:
                if len(entries)>=32:
                    del entries[next(iter(entries))]
                entries[key] = E,self.R,self.transfer,self.host,self.J,heat

    def solve(self,cells,parts,M):
        q = np.r_[cells,parts]
        cross = M[0,1]
        mix = np.array([M[0,0]-cross,M[1,1]-cross,cross])
        contact = self.contact
        if self.direct:
            b = self.heat @ mix
            state = self.factor.solve(np.r_[q,b])
            T,B = state[:len(q)],state[len(q):]
        else:
            T = contact.mesh.factor.solve(q)
            B = self.host @ mix
            flux = np.linalg.solve(self.Z,contact.C.T @ T-self.E.T @ B)
            T -= contact.W @ flux
            B += self.J @ flux
        return T[:len(cells)].reshape(contact.mesh.shape),T[len(cells):],float(B.max())


def evaluate(m,f,contact,host,xy,aux,direct=False,*,network=None):
    if network is None:
        network = Network(contact,host,xy,direct)
    field = dict(f,host_network=network,record_ports=True,record_moment=True)
    model = dict(m,lines=m['lines'][::-1]) if direct else m
    rows = simulate(model,field,[1.,1.25],direct,retry_transition=True)
    if 'capture_cases' in f:
        f['capture_cases'].extend(rows)
    flags = diagnostics(m,rows,refinement=2)['flags']
    ext,samples = score(m,rows,*aux,256)
    v = dict(metrics(rows),**ext)
    losses = [x['loss_W']+x['host_W']+y['aux_W'] for x,y in zip(rows,samples)]
    spectrum = np.array([currents(m,x,f['R'],f['L'])[:,:2] for x in rows])
    coupled = spectrum @ network.transfer
    v.update(loss_W=max(losses),efficiency=min(1/(1+l/(x['current_A']*m['vo']))
             for l,x in zip(losses,rows)),max_C=max(v['max_C'],max(x['host_C'] for x in rows)),
             victim_V=float(abs(coupled[:,0]).max()),
             input_harmonics_A=float(np.linalg.norm(spectrum[:,:,0],axis=1).max()),
             victim_harmonics_V=float(np.linalg.norm(coupled,axis=1).max()))
    require(max(abs(x['residual_W']) for x in rows)<1e-7,'loaded energy mismatch')
    peak = int(np.argmax(losses))
    row = rows[peak]
    split = dict(parts_W=row['component_W'],copper_W=row['copper_W'],host_W=row['host_W'],
                 aux_W=samples[peak]['aux_W'],edge_in_U1_W=row['edge_W'],ac_in_copper_W=row['ac_increment_W'],
                 vin_V=row['vin'],load_A=row['current_A'],stress=row['stress'],
                 hottest=max(row['temperature_C'],key=row['temperature_C'].get))
    extra = {}
    if 'profile' in m:
        from profile17b import evaluate as cycle
        extra['duty'] = cycle(m,field,rows,samples,direct=direct)
        v.update(extra['duty']['metrics'])
    return dict(**extra,metrics=v,flags=flags,cases=len(rows),loss_split=split,
                iterations=sum(r['iterations'] for r in rows))
