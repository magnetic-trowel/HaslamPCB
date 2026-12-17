# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""M8b.6 conforming two-sheet thermal FEM. Coordinates in mm, power in W."""
import numpy as np
import shapely as sh
from scipy import sparse as sp
from scipy.spatial import Delaunay,cKDTree
from scipy.sparse.linalg import splu
from haslam.em.thermal import K_CU,K_FR4,K_FR4_IN


def triangulate(lines,outline,pitch,nodes=None,holes=None,*,keep_grid=None,presplit=None):
    """Recover noded interfaces to the 2 um tolerance by local bisection."""
    if not np.isfinite(pitch) or pitch<=0 or not outline.equals(outline.envelope):
        raise ValueError('expected a rectangular coupon and positive pitch')
    if outline.area/pitch**2>80000:
        raise MemoryError('thermal grid budget')
    network = sh.segmentize(sh.union_all(lines,grid_size=1e-6),pitch)
    points,group = sh.get_coordinates(sh.get_parts(network),return_index=True)
    edges = np.stack((points[:-1],points[1:]),axis=1)[np.diff(group)==0]
    if nodes is None:
        x,y,u,v = outline.bounds
        xx,yy = np.mgrid[x+pitch/2:u:pitch,y+pitch/2:v:pitch]
        grid = np.c_[xx.ravel(),yy.ravel()]
        grid = grid[sh.contains_xy(outline,*grid.T)&~sh.contains_xy(holes,*grid.T)]
        if keep_grid is not None:
            grid = grid[keep_grid(grid)]
        tree = sh.STRtree(sh.linestrings(edges))
        near = tree.query(sh.points(grid),predicate='dwithin',distance=.025)[0]
        nodes = np.unique(np.vstack((points,np.delete(grid,np.unique(near),axis=0))),axis=0)
    if presplit is not None:
        nodes,edges = presplit(nodes,edges)
    for _ in range(20):
        if len(nodes)>80000 or len(edges)>80000:
            raise MemoryError('thermal interface budget')
        tri = Delaunay(nodes)
        # Find missing constrained segments using sorted integer edge keys.
        dist,ids = cKDTree(nodes).query(edges)
        if dist.max()>1e-5:
            raise ArithmeticError('lost material vertex')
        n = len(nodes)
        faces = tri.simplices.astype(np.int64)
        def code(a,b):
            return np.minimum(a,b)*n+np.maximum(a,b)
        keys = code(faces,np.roll(faces,1,axis=1))
        missing = ~np.isin(code(*ids.T),keys,kind='sort')
        # Acute overlay intersections can require infinite bisection. Bound
        # unresolved segments to 2 um and audit actual area at assembly.
        missing &= np.linalg.norm(edges[:,1]-edges[:,0],axis=1)>.002
        if not missing.any():
            if len(tri.coplanar):
                reduced = Delaunay(np.delete(nodes,tri.coplanar[:,0],axis=0))
                if len(reduced.coplanar):
                    raise ArithmeticError('thermal vertices omitted')
                reduced.pitch = pitch
                return reduced
            tri.pitch = pitch
            return tri
        mid = edges[missing].mean(1)
        # An existing grid vertex may already lie on the segment.
        seg = edges[missing]
        edges = np.vstack((edges[~missing],np.stack((seg[:,0],mid),axis=1),
                           np.stack((mid,seg[:,1]),axis=1)))
        nodes = np.unique(np.vstack((nodes,mid)),axis=0)
    raise ArithmeticError('interface recovery stalled')


def patches(faces,n):
    """Count components joined by shared nodes, including point contacts."""
    a,b,c = faces.T
    adj = sp.coo_matrix((np.ones(2*len(a)),(np.r_[a,b],np.r_[b,c])),shape=(n,n))
    count = sp.csgraph.connected_components(adj,directed=False,return_labels=False)
    return count-n+len(np.unique(faces))


def mass(faces,area,n):
    values = area[:,None,None]*(1+np.eye(3))/12
    return assemble(faces,values,n)


def assemble(faces,values,n):
    i,j = np.broadcast_arrays(faces[:,:,None],faces[:,None,:])
    return sp.coo_matrix((values.ravel(),(i.ravel(),j.ravel())),shape=(n,n)).tocsr()


def operators(points,faces):
    p = points[faces]
    sides = np.roll(p,-1,axis=1)-np.roll(p,-2,axis=1)
    a,b = sides[:,0],sides[:,1]
    twice = a[:,0]*b[:,1]-a[:,1]*b[:,0]
    if np.min(twice)<=0:
        raise ArithmeticError('invalid thermal cell')
    grads = sides[:,:,::-1]*[-1,1]/twice[:,None,None]
    return twice/2,grads


def conduction(points,faces,area,grads,sheet,reference):
    n = len(points)
    if not reference:
        return assemble(faces,(grads @ grads.transpose(0,2,1))*(area*sheet)[:,None,None],n)
    # Independent cotangent edge stencil with symmetric fluxes.
    a,b,c = [np.roll(faces,j,axis=1).ravel() for j in (0,1,2)]
    u,v = points[b]-points[a],points[c]-points[a]
    w = (u*v).sum(1)*np.repeat(sheet/(4*area),3)
    off = sp.coo_matrix((w,(b,c)),shape=(n,n)).tocsr()
    off = off+off.T
    return sp.diags(np.asarray(off.sum(1)).ravel())-off


class Domain:
    spacing_mm = .4
    gap_m = .382e-3
    conductivity = 1.
    def __init__(self,mesh,outline,contacts):
        self.mesh,self.outline,self.contacts = mesh,outline,contacts
        xyz = mesh.xyz*1e3
        z = xyz[:,:,2]
        lo,hi = z.min(),z.max()
        if hi==lo and np.isclose(hi,.409):
            # Front-only routing still has a laminate back surface.
            lo = hi-.4
        if not np.isclose(hi-lo,.4) or not np.all(np.isin(z,[lo,hi])):
            raise ValueError('expected M7 stack')
        self.top = hi
        self.foils = []
        self.patches = []
        self.thickness = []
        lines = [outline.boundary]
        for height in (hi,lo):
            ids = np.all(z==height,axis=1)
            if not ids.any():
                self.foils.append(sh.Polygon())
                self.patches.append(0)
                self.thickness.append(0.)
                continue
            vertices,index = np.unique(xyz[ids,:,:2].reshape(-1,2),axis=0,return_inverse=True)
            self.patches.append(patches(index.reshape(-1,3),len(vertices)))
            foil = sh.union_all(sh.polygons(xyz[ids,:,:2]),grid_size=1e-6)
            self.foils.append(foil)
            t, = np.unique(mesh.thickness[ids])
            self.thickness.append(t)
            lines.append(foil.boundary)
        self.pads = []
        for name in contacts:
            shape = sh.union_all([sh.polygons(sh.get_coordinates(p.shape.exterior)*1e3)
                                  for p in mesh.electrodes if p.name.split('.')[0]==name])
            if not shape.area:
                raise ValueError('missing thermal contact')
            self.pads.append(shape)
            lines.append(shape.boundary)
        # Take one top rim segment from each plated wall quadrilateral.
        top_wall = np.sum(z==hi,axis=1)==2
        rim = xyz[top_wall]
        self.plating = mesh.thickness[top_wall]
        self.rim = rim[rim[:,:,2]==hi,:2].reshape(-1,2,2)
        self.holes = sh.union_all(sh.get_parts(sh.polygonize(sh.linestrings(self.rim))))
        self.lines = lines
        for g in self.foils+self.pads+[self.holes]:
            sh.prepare(g)

    def transfer(self,tri):
        xyz = self.mesh.xyz*1000
        # Positive degree-two triangle quadrature, interpolated on each foil.
        q = ((np.eye(3)*.5+1/6) @ xyz).reshape(-1,3)
        ix = tri.find_simplex(q[:,:2],tol=1e-8)
        if ix.min()<0:
            raise ValueError('source outside board')
        T = tri.transform[ix]
        w = np.einsum('nij,nj->ni',T[:,:2],q[:,:2]-T[:,2])
        w = np.c_[w,1-w.sum(1)]/3
        side = (self.top-q[:,2])/self.spacing_mm
        mat = []
        for scale in (1-side,side):
            mat.append(sp.coo_matrix(((w*scale[:,None]).ravel(),
                       (tri.simplices[ix].ravel(),np.repeat(np.arange(len(xyz)),9))),
                       shape=(len(tri.points),len(xyz))))
        transfer = sp.vstack(mat,format='csr')
        if not np.allclose(transfer.sum(0),1.,rtol=0,atol=1e-10):
            raise ArithmeticError('source conservation')
        return transfer


class Native:
    def __init__(self,domain,tri,reference=False,h=40.):
        if not np.isfinite(h) or h<=0:
            raise ValueError('expected positive convection')
        self.domain,self.tri,self.h = domain,tri,h
        nodes = tri.points
        all_faces = tri.simplices
        centers = nodes[all_faces].mean(1)
        faces = all_faces[sh.contains_xy(domain.outline,*centers.T)
                          & ~sh.contains_xy(domain.holes,*centers.T)]
        self.faces = faces
        center = nodes[faces].mean(1)
        n = len(nodes)
        self.shape = (2,n)
        area,grads = operators(nodes,faces)
        self.area,self.grads = area,grads
        gap = domain.gap_m
        M = mass(faces,area*1e-6,n).tocsr()
        self.p2 = np.asarray(M.sum(axis=1)).ravel()
        self.sheet = []
        A = []
        for g,t,count in zip(domain.foils,domain.thickness,domain.patches):
            metal = sh.contains_xy(g,*center.T)
            if abs(area[metal].sum()-g.area)>1e-4:
                raise ArithmeticError('unresolved copper boundary')
            # Even a tiny spurious connection between two copper islands
            # would bias spreading resistance. Count connected nodal patches.
            if patches(faces[metal],n)!=count:
                raise ArithmeticError('thermal copper topology changed')
            sheet = domain.conductivity*K_FR4_IN*gap/2+metal*K_CU*t
            self.sheet.append(sheet)
            A.append(conduction(nodes,faces,area,grads,sheet,reference)+h*M)
        # Through-core conduction plus distributed plated-wall conductance.
        rim = domain.rim
        wall = np.linalg.norm(rim[:,1]-rim[:,0],axis=1)*K_CU*domain.plating/domain.spacing_mm
        dist,idx = cKDTree(nodes).query(rim.reshape(-1,2))
        if len(dist) and dist.max()>2e-6:
            raise ArithmeticError('missing rim')
        link = domain.conductivity*K_FR4/gap*M+sp.diags(np.bincount(idx,np.repeat(wall/2,2),minlength=n))
        R = np.array(list(domain.contacts.values()))
        if not np.isfinite(R).all() or np.any(R<=0):
            raise ValueError('invalid pad resistance')
        links = []
        for g,r in zip(domain.pads,R):
            mask = sh.contains_xy(g,*center.T)
            if abs(area[mask].sum()-g.area)>1e-4:
                raise ArithmeticError('unresolved contact')
            local = mass(faces[mask],area[mask]/(r*area[mask].sum()),n)
            A[0] = A[0]+local
            links.append(np.asarray(local.sum(1)).ravel())
        L = sp.csr_matrix(np.array(links).T)
        self.K = sp.bmat([[A[0]+link,-link,-L],[-link,A[1]+link,None],
                          [-L.T,None,sp.diags(1/R)]],format='csc')
        self.factor = splu(self.K,permc_spec='MMD_AT_PLUS_A',
                           diag_pivot_thresh=0.,options={'SymmetricMode':True})
        self.transfer = domain.transfer(tri)

    def solve_j(self,cells,parts):
        rhs = np.r_[cells.ravel(),parts]
        solution = self.factor.solve(rhs)
        grid = solution[:cells.size].reshape(self.shape)
        return grid,solution[cells.size:]

    def refine(self,watts,parts,fraction=.55):
        """Mark by flux jumps under the supplied heat load and retriangulate."""
        if not 0<fraction<=1:
            raise ValueError('invalid marking fraction')
        cells = (self.transfer @ watts).reshape(self.shape)
        grid,_ = self.solve_j(cells,parts)
        f = self.faces
        pts = self.tri.points
        edges = np.stack((np.roll(f,1,axis=1),np.roll(f,-1,axis=1)),axis=-1)
        pairs,ix = np.unique(np.sort(edges.reshape(-1,2),axis=1),axis=0,return_inverse=True)
        delta = pts[pairs[:,1]]-pts[pairs[:,0]]
        score = np.zeros(len(f))
        for layer,T in enumerate(grid):
            flux = np.einsum('ni,nij->nj',T[f],self.grads)*self.sheet[layer][:,None]
            jump = np.zeros_like(delta)
            sign = np.sign(edges[:,:,1]-edges[:,:,0])
            np.add.at(jump,ix.ravel(),(sign[:,:,None]*flux[:,None,:]).reshape(-1,2))
            error = (jump[:,0]*delta[:,1]-jump[:,1]*delta[:,0])**2
            score += error[ix.reshape(-1,3)].sum(1)
        order = np.argsort(-score)
        count = np.searchsorted(np.cumsum(score[order]),fraction*score.sum())+1
        chosen = order[:min(count,len(f)//4)]
        # Bisect selected longest edges, including the interfaces themselves.
        selected = ix.reshape(-1,3)[chosen]
        longest = np.linalg.norm(delta[selected],axis=2).argmax(1)
        mid = pts[pairs[np.unique(selected[np.arange(len(chosen)),longest])]].mean(1)
        return Native(self.domain,triangulate(self.domain.lines,self.domain.outline,self.tri.pitch,
                                               np.vstack((pts,mid))),h=self.h)
