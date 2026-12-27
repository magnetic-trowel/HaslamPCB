# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Route-derived thermal and reciprocal magnetic gradients for host relaxation."""
import numpy as np
from .relax_host import Relax


class Response:
    """Differential spreading at component sites, signed mutual to a victim.

    Source points follow their nearest movable group for proposals only.
    Recompute positions and currents after every accepted geometry change.
    """
    def __init__(self,xy,owner,watts,hot,heat,near,aggressors,victim,length):
        self.xy,self.owner=xy,owner
        self.probes=np.where(watts>0)[0]
        self.source=np.r_[xy[self.probes],hot]
        self.ids=np.r_[owner[self.probes],near(hot)]
        self.power=np.r_[watts[self.probes],heat]
        self.length=length
        self.pairs=[]
        x,u,h=victim
        for y,v,k in aggressors:
            a,b=np.nonzero(np.abs(u@v.T)>1e-12)
            self.pairs.append((x[a]-y[b],near(x)[a],near(y)[b],
                               (u[a]*v[b]).sum(axis=1),.04+(h[a]-k[b])**2,.04+(h[a]+k[b])**2))

    def thermal(self,shift):
        p=self.probes
        a=self.owner[p]
        delta=(self.xy[p]+shift[a])[:,None,:]-(self.source+shift[self.ids])
        r2=(delta**2).sum(axis=2)
        # Screened sheet spreading kernel. 2 mm finite source regularization.
        r=np.sqrt(4+r2)
        contrib=self.power*np.exp(-r/self.length)/r
        power=contrib.sum(axis=1)
        i=np.argmax(power)
        diff=-contrib[i]*(1/r[i]+1/self.length)/r[i]
        g=diff[:,None]*delta[i]
        grad=np.zeros_like(shift)
        grad[a[i]]=g.sum(axis=0)
        np.add.at(grad,self.ids,-g)
        return power[i],grad

    def noise(self,shift):
        grad=np.zeros_like(shift)
        total=0.
        for delta,a,b,dot,direct,image in self.pairs:
            d=delta+shift[a]-shift[b]
            r2=(d*d).sum(axis=1)
            inv=1/np.sqrt(r2+direct)
            opposite=1/np.sqrt(r2+image)
            mutual=dot@(inv-opposite)
            total+=mutual**2
            g=(2*mutual*dot*(opposite**3-inv**3))[:,None]*d
            np.add.at(grad,a,g)
            np.add.at(grad,b,-g)
        return total,grad


class Descent(Relax):
    def target(self,response,weights):
        self.response=response
        self.scale=np.array(weights)/np.maximum(1e-12,[super().value(self.zero)[0],
            response.thermal(self.zero)[0],response.noise(self.zero)[0]])

    def value(self,shift):
        watts,g=super().value(shift)
        heat,h=self.response.thermal(shift)
        noise,n=self.response.noise(shift)
        a,b,c=self.scale
        grad=a*g+b*h+c*n
        grad[-1]=0
        return a*watts+b*heat+c*noise,grad


class Allocation:
    """Try both operators then favour measured improvement per CPU second."""
    def __init__(self):
        self.count=np.zeros(2)
        self.gain=np.zeros(2)
        self.cost=np.zeros(2)

    def choose(self):
        if not self.count.all():
            return int(np.argmin(self.count))
        rate=(self.gain+1/self.count)/self.cost
        return int(np.argmax(rate))

    def record(self,index,gain,seconds):
        self.count[index]+=1
        self.cost[index]+=max(seconds,1e-9)
        self.gain[index]+=max(0.,gain)


def front(values):
    x=np.array(values)
    return [i for i,v in enumerate(x) if not np.any(np.all(x<=v,axis=1)&np.any(x<v,axis=1))]
