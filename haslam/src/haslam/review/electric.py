# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Local Maxwell diagonal for small switched copper islands.

Reduce planar copper to clipped tiles. Use a normalized in-plane Gaussian
charge per panel with the same Coulomb self-energy as an equal-area disk.
Include polarization at the two faces of an infinite dielectric slab using
images. This is a board-level sensitivity model, with explicit approximations
for stack, nearby conductors and dielectric edges.
"""
from functools import lru_cache
import math
import warnings

import numpy as np
from scipy import linalg
import shapely as sh

from .fills import drill_mask


EPS_PF_MM = .0088541878128
MODEL = ("Planar zero-thickness conductors at dielectric surfaces, all other copper at AC ground. "
         "Area-matched patches and dielectric images, effective homogeneous slab in air. "
         "Excludes mask, vertical walls, component bodies, off-board conductors and board-edge dielectric.")


def _faces(snapshot, net, victims=(), followers=()):
    mask = drill_mask(snapshot)
    stack = snapshot.board.stackup
    if (not stack.gaps or len(stack.gaps) != len(stack.copper)-1 or len(stack.er) != len(stack.gaps)
            or not all(h and math.isfinite(h) and h > 0 for h in stack.gaps)
            or not all(e and math.isfinite(e) and e >= 1 for e in stack.er)):
        raise ValueError("check dielectric thickness and permittivity before estimating board capacitance")
    depth = np.cumsum([0., *stack.gaps])
    er = depth[-1]/math.fsum(h/e for h,e in zip(stack.gaps,stack.er))
    kind = {name:-v for v,name in enumerate(victims,1)}
    kind.update({name:2 for name in followers})
    kind[net] = 1
    faces, found = [], set()
    for layer, z in zip(stack.copper, depth):
        by_code = {}
        for n,g,_ in snapshot._shapes.get(layer, ()):
            by_code.setdefault(kind.get(n,0),[]).append(g)
            if n in kind and g.area:
                found.add(n)
        for code,gs in sorted(by_code.items(), reverse=True):
            shape = mask(layer, sh.union_all(gs))
            if shape.area > 0:
                faces.append((code, float(z), shape))
    if set(kind) != found:
        raise ValueError("missing switching surfaces: "+", ".join(sorted(set(kind)-found)))
    return faces, float(depth[-1]), float(er)


def _exact_clip(leaf, shape):
    """A boundary touch or empty tile has no panel area. Invalid metal is unresolved."""
    clipped = sh.intersection(leaf,shape)
    if not sh.is_valid(clipped).all():
        raise ValueError("invalid switch panel after exact intersection")
    return clipped


def _clip(leaf, shape):
    """Linear-time rectangle clipping with a topology fallback per tile."""
    if len(leaf)<3:
        return _exact_clip(leaf,shape)
    try:
        cropped = np.asarray([sh.clip_by_rect(shape,*bounds) for bounds in sh.bounds(leaf)],object)
    except sh.errors.GEOSException:
        # GEOS can reject a degenerate ring at a tile corner before it
        # returns anything for the per-tile validity check below.
        return _exact_clip(leaf,shape)
    # clip_by_rect can drop touches and can return invalid polygons.
    # Recheck those tiles with full overlay. The caller also checks the
    # mass and first moment of the complete face, including slots.
    uncertain = ~sh.is_valid(cropped) | sh.is_empty(cropped)
    if uncertain.any():
        cropped[uncertain] = _exact_clip(leaf[uncertain],shape)
    return cropped


def _receiver_tiles(cut, parts, owner, keep, areas, target, probe, size):
    """Mark clipped cells on geometry alone, before any field solution."""
    delay = np.zeros(len(cut),bool)
    # Narrow traces can straddle a shielding strip inside one cell. Resolve
    # the crossing locally, leaving isolated pads and solid planes alone.
    mixed = sh.dwithin(probe,cut,size/4) & sh.dwithin(target,cut,size/4)
    eligible = keep & mixed[owner]
    if eligible.any():
        b = sh.bounds(cut)[owner[eligible]]
        p = sh.bounds(parts[eligible])
        crosses = ((p[:,:2]<=b[:,:2]) | (p[:,2:]>=b[:,2:])).any(axis=1)
        delay[owner[eligible][crosses]] = True

    # A guard around a slot can put its effective charge centre on the
    # receiver. Use the same in-plane Gaussian sigma as the Maxwell solve.
    centre = sh.centroid(parts)
    sigma = (3*np.pi/32)*np.sqrt(areas)
    near = keep & ~delay[owner] & sh.dwithin(probe,centre,sigma)
    if near.any():
        bad = (~sh.contains(parts[near],centre[near])
               | (sh.get_num_interior_rings(parts[near])>0))
        delay[owner[near][bad]] = True
    return delay


def _panels(high, z, shape, target, origin, span, pitch, limit, *, probe=None, _exact=False):
    """Split near the active conductor. Do not turn the whole PCB into a fine raster."""
    size = pitch * 2**max(0, math.ceil(math.log2(span/pitch)))
    centres = np.array([origin])
    out = []
    while len(centres):
        x, y = centres.T
        cells = sh.box(x-size/2, y-size/2, x+size/2, y+size/2)
        hits = sh.intersects(shape, cells)
        centres, cells = centres[hits], cells[hits]
        split = sh.dwithin(target, cells, 1.25*size) if size > pitch else np.zeros(len(cells), bool)
        leaf = cells[~split]
        if len(leaf):
            full = sh.covers(shape,leaf)
            if full.any():
                xy = centres[~split][full]
                if len(xy)+sum(map(len,out)) > limit:
                    return None
                out.append(np.column_stack((xy, np.full(len(xy),z),
                                            np.full(len(xy),size**2),np.full(len(xy),high))))
            cut = leaf[~full]
            cropped = (_exact_clip if _exact else _clip)(cut,shape)
            if probe is None:
                parts = sh.get_parts(cropped)
            else:
                parts,owner = sh.get_parts(cropped,return_index=True)
                # An exact overlay can contain a nested multipolygon.
                # Disconnected pieces must never share a charge centre.
                while (sh.get_type_id(parts)>3).any():
                    parts,parent = sh.get_parts(parts,return_index=True)
                    owner = owner[parent]
            # A polygon can meet another tile only at a point. Keep only
            # positive-area material, never a full crossing cell.
            areas = sh.area(parts)
            keep = areas > np.finfo(float).eps*size**2
            if probe is not None and size>pitch/4 and keep.any():
                # At most two levels below the common nominal pitch.
                # Remove each selected parent before emitting its children.
                delay = _receiver_tiles(cut,parts,owner,keep,areas,target,probe,size)
                split[np.flatnonzero(~split)[~full]] = delay
                keep &= ~delay[owner]
            if keep.any():
                xy = sh.get_coordinates(sh.centroid(parts[keep]))
                out.append(np.column_stack((xy, np.full(len(xy), z), areas[keep], np.full(len(xy), high))))
        if sum(map(len, out)) > limit or split.sum() > 2*max(1,limit):
            return None
        size *= .5
        centres = (centres[split, None] + size*np.array(
            [[-.5,-.5], [-.5,.5], [.5,-.5], [.5,.5]]))[..., :].reshape(-1, 2)
    answer = np.vstack(out) if out else np.empty((0, 5))
    if shape.area:
        areas = answer[:,3]
        discrepancy = (answer[:,:2]-np.asarray(shape.centroid.coords[0])).T @ areas
        if (not math.isclose(float(areas.sum()),shape.area,rel_tol=1e-10)
                or np.max(abs(discrepancy))>1.e-10*span*shape.area):
            if _exact:
                raise ValueError("exact switch panels do not conserve surface area and first moment")
            return _panels(high,z,shape,target,origin,span,pitch,limit,probe=probe,_exact=True)
    return answer


def _mesh(faces, fine, *, recovery=False):
    metal = [g for high,_,g in faces if high>0]
    if not metal:
        raise ValueError("switch node has no supported surface")
    target = sh.union_all(metal)
    sh.prepare(target)
    x0,y0,x1,y1 = target.bounds
    centre = np.array([(x0+x1)/2, (y0+y1)/2])
    span = 2*max(abs(x-centre[i%2]) for _,_,g in faces for i,x in enumerate(g.bounds))
    # Bound dense work. Publish the realized pitch and fail closed when
    # panel counts no longer increase on the requested refinement.
    limit = STANDARD_PANELS if recovery else 1040 if fine else 440
    h = max(math.sqrt(target.area)/6, max(x1-x0,y1-y0)/32.)
    pitch = h/3 if recovery else h/2 if fine else h
    for _,_,shape in faces:
        sh.prepare(shape)
    for _ in range(12):
        panels = []
        for high,z,shape in faces:
            chunk = _panels(high, z, shape, target, centre, span, pitch, limit-sum(map(len,panels)))
            if chunk is None:
                break
            panels.append(chunk)
        else:
            if sum(map(len, panels)) <= limit:
                return np.vstack(panels), float(pitch)
        pitch *= 1.25
    raise ValueError("switch copper exceeds the local panel budget")


@lru_cache(maxsize=1)
def _quadrature():
    x, w = np.polynomial.legendre.leggauss(16)
    theta = (x+1)*np.pi/4
    return np.sin(theta)**2, np.tan(theta)**2, w*(np.pi/4)*math.sqrt(2/np.pi)


def _kernel(r2, dz, sigma2):
    """E[1/r] for two planar Gaussian clouds, combined variance sigma2.

    Substitute sqrt(2)*sigma*t = tan(theta) in the Laplace integral
    1/r = 2/sqrt(pi) integral exp(-r² t²) dt. Use its second moment in
    the far field. A disk of radius a has mean self term 16/(3 pi a).
    """
    z2 = dz*dz
    d2 = r2+z2
    near = d2 < 36*sigma2
    far = np.where(near, 1., d2)
    g = (1 + .5*sigma2*(r2-2*z2)/far**2)/np.sqrt(far)
    if near.any():
        s = sigma2[near]
        u, v = r2[near]/(2*s), z2[near]/(2*s)
        acc = np.zeros_like(s)
        for a,b,w in zip(*_quadrature()):
            acc += w*np.exp(-a*u-b*v)
        g[near] = acc/np.sqrt(s)
    return g

def _images(za, zb, depth, er):
    """Collect equal-distance images once, including both surface reflections."""
    images = {abs(za-zb): 1.}
    rho = (er-1)/(er+1)
    weight, order = rho, 0
    while weight > 1e-5:
        order += 1
        if order > 96:
            raise ValueError("dielectric contrast exceeds image-series budget")
        u = za+zb-depth if order % 2 else za-zb
        for z in (order*depth-u, order*depth+u):
            images[z] = images.get(z, 0.)+weight
        weight *= rho
    return order, sorted(images.items())


def _spline(knots, a, b, t, scale):
    """Evaluate both image sums on the same uniform log-distance grid."""
    from scipy.interpolate import CubicSpline
    c = CubicSpline(knots, np.column_stack((a,b))).c
    # The knot interval is exactly 1/96. The two polynomial pieces
    # coincide at a boundary, including a rounded tie.
    i = np.minimum((96*t).astype(np.intp),len(knots)-2)
    u = t-knots[i]
    values = np.zeros_like(t)
    for row in c:
        values *= u
        values += row[i,0]+scale*row[i,1]
    return values


def _field(r2, var, images):
    """Tabulate smooth distant images in log-distance, per layer pair.

    The first image includes the direct singularity and always gets full
    quadrature. The remaining point and second-moment terms are smooth
    functions of r². Re-evaluate the exceptional wide panel pairs exactly.
    """
    z, w = images[0]
    field = w*_kernel(r2, np.full_like(r2,z), var)
    if len(images) < 4 or len(r2) < 512:
        for z,w in images[1:]:
            field += w*_kernel(r2, np.full_like(r2,z), var)
        return field
    start = images[1][0]**2
    t = np.log1p(r2/start)
    knots = np.arange(2+math.ceil(96.*float(t.max())))/96.
    x = start*np.expm1(knots)
    a, b = np.zeros_like(x), np.zeros_like(x)
    # Only the largest patches approach any remaining image.
    need = 36*var-r2
    wide = np.flatnonzero(need>start)
    for z,w in images[1:]:
        z2 = z*z
        g = w/np.sqrt(x+z2)
        a += g
        b += g*(.5*x-z2)/(x+z2)**2
    tail = _spline(knots,a,b,t,var)
    if len(wide):
        # The far expansion can diverge for a wide panel close to an
        # image. Replace the entire tail on those pairs to avoid subtracting
        # two large, nearly equal approximations on different grids.
        r,v = r2[wide],var[wide]
        tail[wide] = sum(w*_kernel(r,np.full_like(r,z),v) for z,w in images[1:])
    return field+tail


STANDARD_PANELS=1800
_INTERACTION_TILE=384


def _panel_voltages(a,active):
    """Preserve the lower triangle for an independent residual without a second dense array."""
    from scipy.linalg import blas,lapack
    if not a.flags.f_contiguous or a.dtype!=np.float64 or not np.isfinite(a).all():
        raise ValueError("invalid electrostatic matrix")
    scale=lapack.dlange("1",a)
    diagonal=np.diag(a).copy()
    factor,info=lapack.dpotrf(a,lower=0,overwrite_a=1,clean=0)
    if info:
        raise ValueError("unresolved electrostatic panel system")
    reciprocal,info=lapack.dpocon(factor,scale,uplo="U")
    if info or not np.isfinite(reciprocal) or reciprocal<np.finfo(float).eps:
        raise ValueError("ill-conditioned electrostatic panel system")
    q,info=lapack.dpotrs(factor,active,lower=0)
    if info or not np.isfinite(q).all():
        raise ValueError("unresolved electrostatic panel solution")
    # POTRF leaves the lower triangle intact. Discard the factor
    # and evaluate every equation using only the original coefficients.
    np.fill_diagonal(a,diagonal)
    residual=max(float(np.max(np.abs(blas.dsymv(1.,a,col,lower=1)-v)))
                 for col,v in zip(q.T,active.T,strict=True))
    return q,residual


def _pair_blocks(first,second,diagonal,block):
    """Visit each unordered interaction once without an entire layer of work arrays."""
    for start in range(0,len(first),block):
        row=first[start:start+block]
        for left in range(0,start+1 if diagonal else len(second),block):
            col=second[left:left+block]
            if diagonal and start==left:
                i,j=np.triu_indices(len(row))
                yield row[i],row[j]
            else:
                yield np.repeat(row,len(col)),np.tile(col,len(row))


def _maxwell(panels, depth, er, *, observe=()):
    """Solve driven, tracking or reciprocal conditions with one factorization.

    Electrode codes: 1 = excited rail, 2 = bootstrap followers,
    0 = fixed copper, -1, -2, ... = individual fixed potential victims.
    """
    x, y, z, area, code = panels.T
    variance = area*(3*np.pi/32)**2
    n = len(x)
    # Keep the existing small-grid solver and numerical order. One
    # additional panel level can use less workspace than a second matrix.
    bounded=n>STANDARD_PANELS
    block=_INTERACTION_TILE if bounded else max(n,1)
    a = np.empty((n,n),order="F" if bounded else "C")
    groups = [np.flatnonzero(z==v) for v in np.unique(z)]
    # A dense array is still appropriate at this size. Bound temporary
    # distance, image and index arrays on large layers. Matrix assembly
    # order can change. All interactions and the positivity check remain.
    for u, group in enumerate(groups):
        for v in range(u+1):
            other=groups[v]
            order,images=_images(z[group[0]],z[other[0]],depth,er)
            for i,j in _pair_blocks(group,other,u==v,block):
                r2=(x[i]-x[j])**2+(y[i]-y[j])**2
                a[i,j]=a[j,i]=_field(r2,variance[i]+variance[j],images)/er
    driven = [code==1.]
    if (code==2.).any():
        driven.append(code>0.)
    driven.extend(observe)
    active = np.array(driven, dtype=float).T
    if bounded:
        q,residual=_panel_voltages(a,active)
    else:
        with warnings.catch_warnings():
            warnings.simplefilter("error", linalg.LinAlgWarning)
            try:
                q = linalg.solve(a,active,assume_a="pos",check_finite=True)
            except (linalg.LinAlgError, linalg.LinAlgWarning) as exc:
                raise ValueError("unresolved electrostatic panel system") from exc
        residual = float(np.max(np.abs(a @ q-active)))
    q *= 4*math.pi*EPS_PF_MM
    pf = np.sum(active*q,axis=0)
    if not np.all(np.isfinite(pf) & (pf>0)) or not residual < 1.e-7:
        raise ValueError("unresolved switch capacitance")
    return pf, q, residual, order


def _solve(panels, depth, er):
    pf, _, residual, order = _maxwell(panels,depth,er)
    return float(pf[0]),residual,order


class UnresolvedCoupling(ValueError):
    """Only a failed sign on an otherwise valid panel solve is retryable."""
    def __init__(self, name, values, count, pitch):
        super().__init__("unresolved electric coupling to "+name)
        self.attempt = dict(panels=count,pitch_mm=pitch,victim=name,
                            signed_pF=[float(v) if np.isfinite(v) else None for v in values])


def _evaluate(geometry, victims, followers, *, fine, recovery=False):
    faces, depth, er = geometry
    p,h = _mesh(faces,fine,recovery=recovery)
    pf,q,residual,order = _maxwell(p,depth,er)
    code = p[:,4]
    result = dict(pF=float(pf[0]),pitch_mm=h,panels=len(p),active_panels=int((code==1).sum()),
                  dielectric_mm=depth,effective_er=er,image_orders=order,
                  residual_V=residual,model=MODEL)
    if followers:
        if len(pf)!=2:
            raise ValueError("unable to resolve the specified follower surfaces")
        result["tracking_pF"] = float(pf[1])
    if victims:
        coupled = {}
        for i,name in enumerate(victims,1):
            match = code==-i
            if not match.any():
                raise ValueError("unable to resolve victim "+name)
            # For a grounded victim the integrated charge has opposite sign.
            # A resolved wrong sign is a discretization failure, never a win.
            values = -np.sum(q[match],axis=0)
            if not np.all(np.isfinite(values) & (values>0)):
                raise UnresolvedCoupling(name,values,len(p),h)
            coupled[name] = dict(pF=float(values[0]))
            if followers:
                coupled[name]["tracking_pF"] = float(values[1])
        result["coupling"] = coupled
    return result


def capacitance(snapshot, net, *, fine, observations=None):
    request = observations or {}
    victims, followers = request.get("victims",[]),request.get("followers",[])
    return _evaluate(_faces(snapshot,net,victims,followers),victims,followers,fine=fine)


def sweep(snapshot, net, *, refine, observations=None):
    """One prepared geometry. Require two consecutive positive, denser
    samples if the initial mesh failed. No clamping or sign inversion.
    """
    request = observations or {}
    victims, followers = request.get("victims",[]),request.get("followers",[])
    geometry = _faces(snapshot,net,victims,followers)
    try:
        first = _evaluate(geometry,victims,followers,fine=False)
    except UnresolvedCoupling as exc:
        if not refine:
            raise
        first = _evaluate(geometry,victims,followers,fine=True)
        second = _evaluate(geometry,victims,followers,fine=True,recovery=True)
        samples = (exc.attempt,first,second)
        if any(a["panels"]>=b["panels"] or a["pitch_mm"]<=b["pitch_mm"]
               for a,b in zip(samples,samples[1:])):
            raise ValueError("unresolved electric refinement after a sign failure") from exc
        for sample in (first,second):
            sample["discarded_mesh"] = exc.attempt
        yield first
        yield second
    else:
        yield first
        if refine:
            yield _evaluate(geometry,victims,followers,fine=True)
