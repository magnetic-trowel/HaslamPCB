# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Conforming sheet PEEC. SI units. FFT accelerates distant interactions only."""
from math import pi
import numpy as np
from numba import njit
from scipy import sparse as sp, fft
from scipy.sparse import linalg as sla
from scipy.spatial import cKDTree
from . import surface_field as sf
from .surface_mesh import topology
from .magnetic_kernel import geometry_data, near


@njit(cache=True)
def local(rows,cols,reuse,old,raw,same,ix,iy,iz,frac,weights,green,tri,center,normal,area,radius,length,unit,points,offset,t,cov,trace):
    out=np.empty((len(rows),2))
    for k in range(len(rows)):
        a,b=rows[k],cols[k]
        if same and reuse[k]>=0:
            raw[k,0]=old[reuse[k],2]
            raw[k,1]=old[reuse[k],3]
            out[k,0]=old[reuse[k],0]
            out[k,1]=old[reuse[k],1]
            continue
        interpolated=0.
        for i in range(16):
            for j in range(16):
                x=abs(ix[a]-ix[b]+i//4-j//4)
                y=abs(iy[a]-iy[b]+i%4-j%4)
                dz=iz[a]-iz[b]
                value=green[abs(dz),x,y]
                if frac[a] or frac[b]:
                    wa,wb=frac[a],frac[b]
                    value=((1-wa)*(1-wb)+wa*wb)*value+wa*(1-wb)*green[abs(dz+1),x,y]+wb*(1-wa)*green[abs(dz-1),x,y]
                interpolated+=weights[a,i]*weights[b,j]*value
        for l in range(2):
            if a==b:
                out[k,l]=-interpolated
            else:
                if reuse[k]>=0:
                    integral=old[reuse[k],l+2]
                else:
                    integral=.5*(near(a,b,l==1,tri,points,normal,area,length,unit,offset)
                              +near(b,a,l==1,tri,points,normal,area,length,unit,offset))
                if len(raw):
                    raw[k,l]=integral
                out[k,l]=integral-interpolated
    return out


def lagrange(d):
    return np.column_stack([-d*(1-d)*(2-d)/6,(1+d)*(1-d)*(2-d)/2,
                            (1+d)*d*(2-d)/2,-(1+d)*d*(1-d)/6])


def images(r2,gap,er,cross):
    """Both interfaces exposed to air. Excludes the primary Green term."""
    r=(er-1)/(er+1)
    out=np.zeros_like(r2)
    for j in range(1,512):
        n=2*j+int(cross)
        factor=(1+r)*r**(n-1)
        if factor<1e-12:
            return out
        out+=factor/np.sqrt(r2+(n*gap)**2)
    raise ArithmeticError("dielectric series did not converge")


@njit(cache=True)
def close_pairs(ii,jj,c,rad,t,step):
    keep=np.empty(len(ii),np.bool_)
    for k in range(len(ii)):
        i,j=ii[k],jj[k]
        s=rad[i]+rad[j]
        limit=max(2*s,4*step,s+4*(t[i]+t[j]))
        keep[k]=np.sqrt(sum3(c,i,j))<=limit
    return keep


@njit(cache=True)
def sum3(c,i,j):
    return (c[i,0]-c[j,0])**2+(c[i,1]-c[j,1])**2+(c[i,2]-c[j,2])**2


class NearCache:
    """One predecessor. Reuse corrected pairs only in the identical grid frame.

    Exact vertex order and thickness identify a prism. Retain physical
    integrals across grid shifts. Connectivity, materials and all
    circuit and port responses are assembled afresh.
    """
    def __init__(self):
        self.frame=None
        self.faces={}
        self.keys=np.empty(0,np.int64)
        self.values=np.empty((0,4))

    def match(self,mesh,i,j):
        records=np.column_stack((mesh.xyz.reshape(len(mesh.xyz),9),mesh.thickness))
        faces={row.tobytes():k for k,row in enumerate(records)}
        if len(faces)!=len(records):
            raise ValueError("coincident mesh faces")
        old=np.fromiter((self.faces.get(key,-1) for key in faces),np.int64)
        a,b=old[i],old[j]
        target=np.minimum(a,b)*len(self.faces)+np.maximum(a,b)
        indices=np.searchsorted(self.keys,target)
        valid=(a>=0)&(b>=0)&(indices<len(self.keys))
        valid[valid] &= self.keys[indices[valid]]==target[valid]
        indices[~valid]=-1
        return faces,indices,old

    def replace(self,faces,i,j,values,raw,frame,diag):
        keys=i.astype(np.int64)*len(faces)+j
        order=keys.argsort()
        keys=keys[order]
        data=np.column_stack((values[order],raw[order]))
        self.frame,self.diag,self.faces,self.keys,self.values=frame,diag,faces,keys,data


@njit(cache=True)
def mix_layers(spectra,kernel,stride):
    """Multiply a symmetric Toeplitz block per planar frequency in place."""
    for batch in range(spectra.shape[0]):
        for i in range(spectra.shape[2]):
            a=spectra[batch,0,i]
            if spectra.shape[1]==1:
                spectra[batch,0,i]=kernel[0,i]*a
            elif spectra.shape[1]==2:
                b=spectra[batch,1,i]
                spectra[batch,0,i]=kernel[0,i]*a+kernel[stride,i]*b
                spectra[batch,1,i]=kernel[stride,i]*a+kernel[0,i]*b
            else:
                b=spectra[batch,1,i]
                c=spectra[batch,2,i]
                d=spectra[batch,3,i]
                # Symmetric and antisymmetric layer pairs decouple.
                u,v=kernel[0,i],kernel[1,i]
                w,z=kernel[2,i],kernel[3,i]
                plus=(u+z)*(a+d)+(v+w)*(b+c)
                minus=(u-z)*(a-d)+(v-w)*(b-c)
                spectra[batch,0,i]=.5*(plus+minus)
                spectra[batch,3,i]=.5*(plus-minus)
                plus=(v+w)*(a+d)+(u+v)*(b+c)
                minus=(v-w)*(a-d)+(u-v)*(b-c)
                spectra[batch,1,i]=.5*(plus+minus)
                spectra[batch,2,i]=.5*(plus-minus)


def slab_images(r2,h,er,a,b):
    """Air / uniform slab / air. Return primary multiplicity and regular images.

    Even reflections translate the source by 2nh. Odd ones reflect in one
    interface before translating. Collect coincident primary terms exactly
    so they receive the same analytic near correction as the source.
    """
    if not 0<=a<=h or not 0<=b<=h or h<=0 or er<1:
        raise ValueError("invalid slab")
    r=(er-1)/(er+1)
    scale=1.
    acc=np.zeros_like(r2,dtype=float)
    for n in range(512):
        w=r**(2*n+1)
        if w<1e-13:
            return scale,acc
        for d,f,primary in (
                (2*n*h+a+b,w,n==0 and (a==0 or b==0)),
                (2*n*h+(h-a)+(h-b),w,n==0 and (a==h or b==h)),
                (2*(n+1)*h+a-b,w*r,n==0 and a==0 and b==h),
                (2*(n+1)*h-a+b,w*r,n==0 and a==h and b==0)):
            if primary:
                scale+=f
            else:
                acc+=f/np.sqrt(r2+d*d)
    raise ArithmeticError("slab reflection series did not converge")


@njit(cache=True)
def plane_delta(i,j,ix,iy,w,green,levels,iz,frac,z,step):
    """Undo vertical grid interpolation for the near electrostatic correction."""
    diff=np.zeros(len(i))
    for k in range(len(i)):
        a,b=i[k],j[k]
        if levels[a]<0 or levels[b]<0 or (not frac[a] and not frac[b]):
            continue
        gap=z[levels[a]]-z[levels[b]]
        dz=iz[a]-iz[b]
        wa,wb=frac[a],frac[b]
        for u in range(16):
            for v in range(16):
                x=abs(ix[a]-ix[b]+u//4-v//4)
                y=abs(iy[a]-iy[b]+u%4-v%4)
                interp=(((1-wa)*(1-wb)+wa*wb)*green[abs(dz),x,y]+
                        wa*(1-wb)*green[abs(dz+1),x,y]+wb*(1-wa)*green[abs(dz-1),x,y])
                d=(x*x+y*y)*step**2+gap*gap
                exact=1/np.sqrt(d) if d else 0.
                diff[k]+=w[a,u]*w[b,v]*(interp-exact)
    return diff


class Green:
    """Adjoint cubic translation on mesh centroids plus analytic near corrections."""
    def __init__(self,mesh,step,er,grant,cache=None,*,reduced=True):
        self.reduced=reduced
        if not np.isfinite([step,er,grant]).all() or step<=0 or er<1 or grant<=0:
            raise ValueError("invalid interaction parameters")
        c,a,n=sf.geometry(mesh)
        z=np.unique(mesh.xyz[np.ptp(mesh.xyz[:,:,2],axis=1)==0,0,2])
        if not len(z) or (len(z)==1 and er!=1):
            raise ValueError("missing dielectric interfaces")
        self.multilayer=len(z)>2
        gap=z[-1]-z[0]
        layers=4 if gap else 1
        height=np.round(3*(c[:,2]-z[0])/gap,12) if gap else np.zeros(len(c))
        iz=height.astype(int)
        frac=height-iz
        self.faces=np.flatnonzero(np.ptp(mesh.xyz[:,:,2],axis=1)==0)
        self.level=iz
        xy=(c[:,:2]-c[:,:2].min(0))/step
        base=np.floor(xy).astype(int)
        nx,ny=map(int,base.max(0)+4)
        self.shape=(layers,nx,ny)
        self.pad=tuple(fft.next_fast_len(2*i) for i in self.shape)
        if 160*np.prod(self.pad)>grant:
            raise MemoryError("far interaction budget")
        i,j=np.indices((4,4)).reshape(2,-1)
        w=lagrange(xy[:,0]-base[:,0])[:,i]*lagrange(xy[:,1]-base[:,1])[:,j]
        ids=(iz[:,None]*nx+base[:,0,None]+i)*ny+base[:,1,None]+j
        self.P=sp.csr_matrix((w.ravel(),ids.ravel(),np.arange(len(c)+1)*16),shape=(len(c),layers*nx*ny))
        if frac.any():
            indices=np.minimum(ids+nx*ny,layers*nx*ny-1)
            top=sp.csr_matrix((w.ravel(),indices.ravel(),np.arange(len(c)+1)*16),shape=self.P.shape)
            self.P=self.P+sp.diags(frac) @ (top-self.P)
        axes=[np.minimum(np.arange(k),k-np.arange(k))**2 for k in self.pad]
        r2=(axes[1][:,None]+axes[2])*step**2
        d=r2[None]+axes[0][:,None,None]*(gap/3)**2
        d[0,0,0]=np.inf
        if not gap:
            d[1]=np.inf
        green=1/np.sqrt(d)
        self.far=self.spectrum(green)
        diag,args=geometry_data(mesh,diagonal=cache is None)
        rad=args[4]
        bound=max(4*rad.max(),4*step,2*rad.max()+8*mesh.thickness.max())
        tree=cKDTree(c)
        count=tree.count_neighbors(tree,bound)
        if count*104+160*np.prod(self.pad)>grant:
            raise MemoryError("near interaction budget")
        ii,jj=tree.query_pairs(bound,output_type="ndarray").T
        keep=close_pairs(ii,jj,c,rad,mesh.thickness,step)
        ii=np.r_[ii[keep],np.arange(len(c))]
        jj=np.r_[jj[keep],np.arange(len(c))]
        reused=np.full(len(ii),-1,np.int64)
        old=np.empty((0,4))
        same=False
        pairs=len(ii)-len(c)
        if cache is not None:
            from types import SimpleNamespace
            frame=(step,*c[:,:2].min(0),*z)
            same=cache.frame==frame
            faces,reused[:pairs],prev=cache.match(mesh,ii[:pairs],jj[:pairs])
            diag=np.empty(len(c))
            known=prev>=0
            if known.any():
                diag[known]=cache.diag[prev[known]]
            if not known.all():
                m=SimpleNamespace(xyz=mesh.xyz[~known],thickness=mesh.thickness[~known])
                diag[~known]=sf._volume_self(m,(None,a[~known],None))
            old=cache.values
        self.reused=int(np.count_nonzero(reused>=0))
        self.pairs=pairs
        raw=np.empty((pairs if cache is not None else 0,2))
        vals=local(ii,jj,reused,old,raw,same,*base.T,iz,frac,w,green,*args)
        if cache is not None:
            cache.replace(faces,ii[:pairs],jj[:pairs],vals[:pairs],raw,frame,diag)
        def correction(col,exact):
            matrix=sp.coo_matrix((vals[:,col],(ii,jj)),shape=(len(c),len(c))).tocsr()
            return matrix+matrix.T+sp.diags(exact-vals[-len(c):,col])
        self.mag=correction(1,diag)
        self.diag=diag
        lengths=args[5]
        # atanh(edge / sum of other edges), stable even on slivers
        self.self_e=np.zeros(len(c))
        for k in range(3):
            v=mesh.xyz[:,k]-mesh.xyz[:,k-1]
            u=mesh.xyz[:,(k+1)%3]-mesh.xyz[:,k-1]
            unit=(u-v)/lengths[:,k,None]
            along=np.einsum('ij,ij->i',v,unit)
            height=2*a/lengths[:,k]
            self.self_e+=(4/3)*(np.arcsinh((along+lengths[:,k])/height)-np.arcsinh(along/height))/lengths[:,k]
        self.elec=correction(0,self.self_e)
        self.scale=2/(1+er)
        if self.multilayer:
            # Charge uses the literal foil heights, including nonuniform stacks.
            # Keep the magnetic translation and its exact near corrections.
            count=len(z)
            extra=count**2*r2.size*(8 if reduced else 16)
            if extra+len(ii)*104+160*np.prod(self.pad)>grant:
                raise MemoryError("layer interaction budget")
            level=np.full(len(c),-1,dtype=int)
            level[self.faces]=np.searchsorted(z,mesh.xyz[self.faces,0,2])
            face_levels=level[self.faces]
            indices=(ids[self.faces]%(nx*ny))+face_levels[:,None]*(nx*ny)
            self.Q=sp.csr_matrix((w[self.faces].ravel(),indices.ravel(),np.arange(len(self.faces)+1)*16),
                                 shape=(len(self.faces),count*nx*ny))
            self.scale=1/er
            self.charge_far=np.empty((count,count,self.pad[1],self.pad[2]//2+1 if reduced else self.pad[2]),
                                     dtype=float if reduced else complex)
            factor=np.empty((count,count))
            for u in range(count):
                for v in range(u,count):
                    scale,g=slab_images(r2,gap,er,z[u]-z[0],z[v]-z[0])
                    factor[u,v]=factor[v,u]=scale
                    d=r2+(z[u]-z[v])**2
                    if u==v:
                        d[0,0]=np.inf
                    g+=scale/np.sqrt(d)
                    self.charge_far[u,v]=self.charge_far[v,u]=fft.rfft2(g).real if reduced else fft.fft2(g)
            delta=plane_delta(ii,jj,*base.T,w,green,level,iz,frac,z,step)
            vals[:,0]+=delta
            q=correction(0,self.self_e)[self.faces][:,self.faces].tocoo()
            q.data*=factor[face_levels[q.row],face_levels[q.col]]
            self.elec=q.tocsr()
            self.preconditioner=self.scale*self.self_e[self.faces]*factor[face_levels,face_levels]
        elif gap and er!=1:
            r=(er-1)/(er+1)
            # Direct opposite-face contribution has a transmission factor.
            self.cross=r
            g=np.zeros_like(green)
            g[0]=images(r2,gap,er,False)
            g[3]=g[-3]=images(r2,gap,er,True)
            # Only the two outer sheets carry charge. Fuse primary,
            # transmitted and image interactions into one convolution.
            g[3]+=r*green[3]
            g[-3]+=r*green[-3]
            self.charge_far=self.spectrum(green+g)
            q=self.elec.tocoo()
            q.data[abs(iz[q.row]-iz[q.col])==3]*=1+r
            self.elec=q.tocsr()
        else:
            self.charge_far=self.far

    def spectrum(self,green):
        if not self.reduced:
            return fft.rfftn(green)
        # Even in both planar axes, so the frequency response is real.
        # Only nonnegative differences of occupied heights are required.
        return fft.rfft2(green[:self.shape[0]]).real.copy()

    def convolve(self,x,kernel,*,outer=False):
        if not self.reduced:
            return self.full(x,kernel)
        nz,nx,ny=self.shape
        # Electrostatic charge is confined to the two outer sheets.
        # Magnetic currents also occupy barrel panels between them.
        stride=nz-1 if outer and nz>1 else 1
        q=(self.P.T @ x).T.reshape(-1,nz,nx,ny)
        y=fft.rfft2(q[:,::stride],self.pad[1:])
        mix_layers(y.reshape(*y.shape[:2],-1),kernel.reshape(nz,-1),stride)
        cropped=fft.irfft2(y,self.pad[1:],overwrite_x=True)[:,:,:nx,:ny]
        if stride>1:
            v=np.zeros_like(q)
            v[:,::stride]=cropped
        else:
            v=cropped
        return self.P @ v.reshape(-1,self.P.shape[1]).T.reshape(self.P.shape[1],*x.shape[1:])

    def full(self,x,kernel):
        shape=self.shape+x.shape[1:]
        q=(self.P.T @ x).reshape(shape)
        axes=(0,1,2)
        y=fft.rfftn(q,self.pad,axes=axes)
        y*=kernel if x.ndim==1 else kernel[...,None]
        v=fft.irfftn(y,self.pad,axes=axes)
        return self.P @ v[tuple(slice(k) for k in self.shape)].reshape(self.P.shape[1],*x.shape[1:])

    def magnetic(self,x):
        return self.convolve(x,self.far)+self.mag @ x

    def electric(self,q):
        if self.multilayer:
            _,nx,ny=self.shape
            x=(self.Q.T @ q).reshape(-1,nx,ny)
            transform=fft.rfft2 if self.reduced else fft.fft2
            inverse=fft.irfft2 if self.reduced else fft.ifft2
            y=transform(x,self.pad[1:])
            field=np.einsum("ijxy,jxy->ixy",self.charge_far,y)
            v=inverse(field,self.pad[1:]).real[:,:nx,:ny]
            return self.scale*(self.Q @ v.ravel()+self.elec @ q)
        x=np.zeros(len(self.level))
        x[self.faces]=q
        value=self.convolve(x,self.charge_far,outer=True)+self.elec @ x
        return value[self.faces]*self.scale

def capacitance(mesh,g,net,tol=1e-8,charges=None):
    """One Maxwell column over every horizontal conductor. Units F."""
    names=np.asarray(mesh.nets)[g.faces]
    if net not in names:
        raise ValueError("absent switch node")
    rhs=(names==net).astype(float)
    n=len(names)
    op=sla.LinearOperator((n,n),matvec=g.electric,dtype=float)
    inv=sp.diags(1/getattr(g,"preconditioner",g.scale*g.self_e[g.faces]))
    q,info=sla.cg(op,rhs,M=inv,rtol=tol,maxiter=600)
    error=np.linalg.norm(op @ q-rhs)/np.linalg.norm(rhs)
    if info or not np.isfinite(error) or error>2*tol or rhs @ q<=0:
        raise ArithmeticError("unresolved Maxwell column")
    column={k:4*pi*8.8541878128e-12*q[names==k].sum() for k in sorted(set(mesh.nets))}
    if sum(column.values())<0 or any(x>0 for k,x in column.items() if k!=net):
        raise ArithmeticError("nonphysical Maxwell column")
    if charges is not None:
        charges[g.faces]=q
    return column,error


class Coupled:
    """Solve all conductor and component currents in one constrained system."""
    def __init__(self,mesh,green,contacts):
        self.g=green
        self.mesh=mesh
        B,D,nodes=topology(mesh)
        self.D=D
        self.B=B
        self.contacts=contacts
        c,self.area,_=sf.geometry(mesh)
        self.arms=(c[:,None]-mesh.xyz)/2
        self.var=np.sum(self.arms**2,axis=(1,2))/12
        self.W=sp.vstack([sum(sp.diags(self.arms[:,k,axis]) @ B[k::3]
                              for k in range(3)) for axis in range(3)],format="csr")
        div=B[::3]+B[1::3]+B[2::3]
        self.local=div.T @ sp.diags(green.diag*self.var) @ div
        self.names=list(contacts)+[e.name for e in mesh.electrodes]
        if len(set(self.names))!=len(self.names):
            raise ValueError("duplicate terminal")
        rows=[]
        cols=[]
        weights=[]
        for col,name in enumerate(contacts):
            ids,w=contacts[name]
            rows.extend(nodes[ids])
            weights.extend(w)
            cols.extend([col]*len(ids))
        for i in range(len(mesh.electrodes)):
            rows.append(i)
            cols.append(len(contacts)+i)
            weights.append(1.)
        self.H=sp.csr_matrix((weights,(rows,cols)),shape=(D.shape[0],len(self.names)))

    def flux(self,current):
        points=(self.W @ current).reshape(3,-1).T
        field=self.g.magnetic(np.column_stack((points.real,points.imag)))
        potential=field[:,:3]+1j*field[:,3:]
        return 1e-7*(self.W.T @ potential.T.ravel()+self.local @ current)

    def solve(self,hz,patterns,loads=(),tol=1e-8):
        if not np.isfinite(hz) or hz<0:
            raise ValueError("invalid frequency")
        D=self.D
        mesh=self.mesh
        omega=2*pi*hz
        ratio=sf.skin_ratio(mesh.thickness,mesh.sheet*mesh.thickness,hz).real
        R=sf._mass(self.B,self.arms,self.var,mesh.sheet*ratio/self.area)
        p=len(self.names)
        inj=np.zeros((p,len(patterns)),complex)
        indices={name:i for i,name in enumerate(self.names)}
        for i,j in enumerate(patterns):
            for pad,value in j.items():
                if not np.isfinite(value):
                    raise ValueError("invalid port current")
                if abs(value)>1e-12:
                    inj[indices[pad],i]+=value
        if loads:
            start,end,z=zip(*loads)
            if not np.all(np.isfinite(z)) or np.any(np.real(z)<0):
                raise ValueError("invalid component impedance")
            path=self.H[:,[indices[k] for k in start]]-self.H[:,[indices[k] for k in end]]
            D=sp.hstack((D,path),format="csr")
            R=sp.block_diag((R,sp.diags(z)),format="csr")
        # Component correction currents and sheet currents obey the same KCL.
        # Bipartite connectivity avoids a quadratic clique at a broad pad.
        graph=sp.bmat([[None,D],[D.T,None]],format="csr")
        graph.eliminate_zeros()
        _,all_groups=sp.csgraph.connected_components(graph,directed=False)
        _,groups=np.unique(all_groups[:D.shape[0]],return_inverse=True)
        count=groups.max()+1
        rhs=self.H @ inj
        imbalance=np.zeros((count,len(patterns)),complex)
        np.add.at(imbalance,groups,rhs)
        if abs(imbalance).max()>1e-8:
            raise ValueError("unbalanced island")
        keep=np.ones(len(groups),bool)
        keep[np.unique(groups,return_index=True)[1]]=False
        A=D[keep]
        e=R.shape[0]
        nb=self.D.shape[1]
        system=sp.bmat([[R*1000,-A.T],[A,None]],format="csc",dtype=complex)
        lu=sla.splu(system)
        result=[]
        for src in rhs.T:
            drive=np.r_[np.zeros(e),src[keep]]
            dc=lu.solve(drive)
            def induction(x):
                return np.r_[1j*omega*1000*self.flux(x[:nb]),np.zeros(len(drive)-nb)]
            def project(x):
                return x+lu.solve(induction(x))[:e]
            if hz:
                op=sla.LinearOperator((e,e),matvec=project,dtype=complex)
                current,err=sla.gmres(op,dc[:e],rtol=tol,restart=50,maxiter=12)
                if err:
                    raise ArithmeticError("unconverged magnetic feedback")
                x=lu.solve(drive-induction(current))
            else:
                x=dc
            voltage=np.zeros(len(keep),complex)
            voltage[keep]=x[e:]*.001
            kcl=float(abs(D @ x[:e]-src).max())
            feedback=induction(x) if hz else 0
            residual=float(np.max(abs(system @ x+feedback-drive)))
            value=self.H.T @ voltage
            power=float(np.vdot(x[:e],R @ x[:e]).real)
            if (not np.isfinite([residual,kcl,power]).all() or kcl>1e-7 or
                    residual>max(1e-6,1000*tol) or power<0 or
                    not np.isclose(np.vdot(src,voltage).real,power,atol=1e-10,rtol=1e-5)):
                raise ArithmeticError(f"field residual {residual:g}, KCL {kcl:g}, power {power:g}")
            if hz and np.vdot(x[:nb],feedback[:nb]).imag<0:
                raise ArithmeticError("negative magnetic energy")
            result.append((value,x[:e],residual,kcl))
        transfer=inj.T @ np.column_stack([v for v,*_ in result])
        if not np.allclose(transfer,transfer.T,atol=1e-9,rtol=1e-5):
            raise ArithmeticError("nonreciprocal network")
        if np.linalg.eigvalsh(transfer.real).min()<-1e-10 and not np.iscomplex(inj).any():
            raise ArithmeticError("nonpassive real port response")
        return transfer,result
