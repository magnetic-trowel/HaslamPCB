# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Grow DC paths toward free space, preserving the original swept disk."""
import numpy as np
import shapely as sh
from haslam.route.critical_recheck import pad_poly


def _end_directions(start, normal, i, j, shapes, margin):
    """Move each end away from its own closest obstruction, including barrel radii."""
    away = np.zeros_like(start)
    for end in (0, 1):
        pts = sh.points(start[i,end])
        space = sh.distance(pts, shapes[j]) - margin[j]
        order = np.lexsort((j, space, i))
        ids, first = np.unique(i[order], return_index=True)
        k = order[first]
        near = sh.get_point(sh.shortest_line(pts[k], shapes[j[k]]), -1)
        vec = start[ids,end] - sh.get_coordinates(near)
        length = np.linalg.norm(vec, axis=1)
        away[ids,end] = vec / np.where(length > 0, length, 1.)[:,None]
    # Each endpoint stays within the radial increment of its old position.
    # Convexity then guarantees containment of the entire old swept disk.
    both = np.broadcast_to(normal[:,None,:], start.shape)
    return np.stack([away, *[np.stack((away[:,0], d[:,1]),axis=1) for d in (both,-both)],
                     *[np.stack((d[:,0],away[:,1]),axis=1) for d in (both,-both)]], axis=1)


def continuous(board, lines, width, vias, eligible, *, gap, limit, voids=(), steer=False):
    """Grow swept disks toward either side, up to each net's width cap.

    For radial growth g, translate the centerline by at most g along its
    normal. With steer, also try independent endpoint displacements away
    from nearby obstacles. Each larger trial contains every smaller capsule on that
    side, including the two round ends. Clearance is monotone, so bisect
    to a micron of width instead of sampling offsets proportional to the
    largest permitted track. Also try zero shift and prefer it on ties.

    The order of the net-to-cap mapping awards contested space. A cap
    below an existing width never requests shrinkage. As for shoulders,
    callers still check pair rules and refill the resulting host.
    """
    xy = np.array([t[2:] for t in lines], float)
    widths = np.array(width, float)
    if not len(lines) or not eligible:
        return list(lines), widths
    names = np.array([t[0] for t in lines])
    layers = np.array([t[1] for t in lines])
    outline = sh.union_all(board.outline)
    edge = outline.boundary
    copper = getattr(getattr(board, "stackup", None), "copper", ())
    fixed = [(v["net"], -1, sh.Point(v["x"], v["y"]), v["size"]/2 + .002) for v in vias]
    fixed.extend((None, -1, g, 0.) for g in voids)
    for f in board.footprints:
        for p in f.pads:
            if copper and getattr(p, "layers", None):
                for z in range(len(copper)):
                    layer = copper[-z]
                    if p.drill or layer in p.layers or "*.Cu" in p.layers:
                        fixed.append((p.net, z, pad_poly(f, p, layer), 0.))
            else:
                fixed.append((p.net, -1 if p.drill else 0, pad_poly(f, p), 0.))

    for net, cap in eligible.items():
        ceiling = int(np.floor(min(cap, limit)*1000 + 1e-9))
        targets = (names == net) & (widths*1000 < ceiling)
        for z in np.unique(layers[targets]):
            idx = np.flatnonzero(targets & (layers == z))
            other = (names != net) & (layers == z)
            obstacles = [(g, margin) for n, level, g, margin in fixed if n != net and level in (-1, z)]
            obstacles.extend(zip(sh.linestrings(xy[other]), widths[other]/2))
            shapes = np.array([g for g, _ in obstacles], dtype=object)
            margin = np.array([m for _, m in obstacles])
            tree = sh.STRtree(shapes)
            # At most a diameter of new reach. Prefilter once, including
            # large via radii rather than approximating them by polygons.
            i, j = tree.query(sh.linestrings(xy[idx]), predicate="dwithin",
                              distance=ceiling/1000 + gap + margin.max(initial=0.))
            start = xy[idx]
            vec = start[:, 1] - start[:, 0]
            length = np.linalg.norm(vec, axis=1)
            normal = vec[:, ::-1] * [-1, 1] / np.where(length > 0, length, 1)[:, None]
            directions = normal[:, None, :] * np.array([0., 1., -1.])[None, :, None]
            # A grid-aligned axial shift of half a micron is exact. Other
            # directions reserve a nanometre for KiCad endpoint rounding.
            axial = (vec == 0).any(axis=1) & (np.round(start, 6) == start).all(axis=(1, 2))
            exact = axial & (np.round(widths[idx], 3) == widths[idx])
            reserve = np.where(exact, 0., 1e-6)[:, None]
            directions = np.repeat(directions[:,:,None,:], 2, axis=2)
            if steer and len(i):
                directions = np.concatenate((directions, _end_directions(start,normal,i,j,shapes,margin)),axis=1)
                reserve = np.column_stack((np.repeat(reserve,3,axis=1),np.full((len(idx),5),1e-6)))
            count = directions.shape[1]
            low = np.repeat(np.floor(widths[idx, None]*1000).astype(int), count, axis=1)
            high = np.full_like(low, ceiling + 1)
            best = np.repeat(start[:, None], count, axis=1)
            while np.any(high - low > 1):
                mid = (low + high) // 2
                growth = (mid/1000 - widths[idx, None])/2
                delta = np.maximum(growth - reserve, 0.)[:, :, None, None] * directions
                pts = np.round(start[:, None] + delta, 6)
                paths = sh.linestrings(pts)
                room = sh.distance(paths, edge) - .51
                if len(i):
                    dist = sh.distance(paths[i], shapes[j, None]) - margin[j, None] - gap
                    np.minimum.at(room, i, dist)
                # Only floating-point cancellation at the same serialized
                # coordinate. This is a millionth of a KiCad grid unit.
                fits = (mid > low) & (room + 1e-12 >= mid/2000) & sh.contains(outline, paths)
                fits &= np.linalg.norm(pts - start[:, None], axis=-1).max(axis=2) <= growth + 1e-12
                if count > 3:
                    fits[:,3:] &= np.sum((pts[:,3:,1]-pts[:,3:,0])*vec[:,None],axis=-1) > 0
                best[fits] = pts[fits]
                low[fits] = mid[fits]
                high[~fits] = mid[~fits]
            winner = low.argmax(axis=1)
            rows = np.arange(len(idx))
            xy[idx] = best[rows, winner]
            widths[idx] = np.maximum(widths[idx], low[rows, winner]/1000)
    return [(n, z, tuple(a), tuple(c)) for (n, z, *_), (a, c) in zip(lines, xy)], widths


def shoulders(b,lines,width,vias,eligible,gap=.166,limit=3.1,*,voids=()):
    """Translate and expand a capsule only if it contains the original.

    Keep both ends covered at the old radius, including corners. Process
    competing nets in sequence, updating obstacles after each grant.
    Angled trunks need no orthogonal connector or disconnected filler.
    """
    xy=np.array([t[2:] for t in lines],float)
    radii=np.array(width)/2
    layer=np.array([t[1] for t in lines])
    name=np.array([t[0] for t in lines])
    fixed=[(p.net,-1 if p.drill else 0,pad_poly(f,p)) for f in b.footprints for p in f.pads]
    fixed.extend((v['net'],-1,sh.Point(v['x'],v['y']).buffer(v['size']/2+.002)) for v in vias)
    fixed.extend(('',-1,g) for g in voids)
    if fixed:
        labels,z,poly=map(np.asarray,zip(*fixed))
    else:
        labels,z,poly=np.array([],str),np.array([],int),np.array([],object)
    bounds=np.reshape(b.outline[0].bounds,(2,2))
    for net in eligible:
        target=np.flatnonzero((name==net)&(radii<limit/2))
        if not len(target):
            continue
        other=name!=net
        shapes=np.r_[poly[labels!=net],sh.linestrings(xy[other])]
        levels=np.r_[z[labels!=net],layer[other]]
        margin=np.r_[np.zeros(np.sum(labels!=net)),radii[other]]
        tree=sh.STRtree(shapes)
        d=xy[target,1]-xy[target,0]
        norm=d[:,::-1]*[-1,1]/np.linalg.norm(d,axis=1)[:,None]
        origin=xy[target].copy()
        original=radii[target].copy()
        step=np.arange(1,9)/8
        dist=(limit/2-original)[:,None]*np.r_[step,-step]
        pts=origin[:,None,:,:]+(dist[:,:,None]*norm[:,None,:])[:,:,None,:]
        pts=pts.reshape(-1,2,2)
        room=np.minimum((pts-bounds[0]).min(axis=(1,2)),(bounds[1]-pts).min(axis=(1,2)))-.51
        paths=sh.linestrings(pts)
        i,j=tree.query(paths,predicate='dwithin',distance=limit+gap)
        keep=(levels[j]<0)|(levels[j]==np.repeat(layer[target],dist.shape[1])[i])
        i,j=i[keep],j[keep]
        np.minimum.at(room,i,sh.distance(paths[i],shapes[j])-margin[j]-gap)
        r=np.floor(np.minimum(room.reshape(dist.shape),limit/2)*1000)/1000
        # Additional 1 um allowance for the serialized endpoints.
        gain=r-original[:,None]
        gain[gain<np.abs(dist)+.000001]=-1
        best=np.argmax(gain,axis=1)
        select=gain[np.arange(len(best)),best]>0
        idx=target[select]
        xy[idx]=pts.reshape(*dist.shape,2,2)[np.arange(len(best)),best][select]
        radii[idx]=r[np.arange(len(best)),best][select]
    return [(n,z,tuple(a),tuple(c)) for (n,z,*_), (a,c) in zip(lines,xy)],2*radii


def allocate(b,tracks,vias,eligible,*,limit=3.1,wire=.16,gap=.166,voids=()):
    """Subdivide long power runs. Share free space with neighbouring nets."""
    lines=[]
    for net,z,a,c in tracks:
        n=int(np.ceil(np.hypot(a[0]-c[0],a[1]-c[1])/1.5)) if net in eligible else 1
        points=np.linspace(a,c,n+1) if n>1 else [a,c]
        lines.extend((net,int(z),tuple(x),tuple(y)) for x,y in zip(points,points[1:]))
    names=np.array([t[0] for t in lines])
    z=np.array([t[1] for t in lines])
    xy=np.array([t[2:] for t in lines])
    paths=sh.linestrings(xy)
    moving=np.isin(names,list(eligible))
    obstacles=[(p.net,-1 if p.drill else 0,pad_poly(f,p)) for f in b.footprints for p in f.pads]
    obstacles.extend((v['net'],-1,sh.Point(v['x'],v['y']).buffer(v['size']/2+.002)) for v in vias)
    obstacles.extend(('',-1,g) for g in voids)
    label,layer,poly=map(np.asarray,zip(*obstacles))
    room=np.minimum(xy.min(axis=(1,2)),(np.asarray(b.outline[0].bounds[2:])-xy).min(axis=(1,2)))-.51
    room=np.minimum(room,np.where(moving,limit/2,wire/2))
    for other,kind,height in ((poly,label,layer),(paths,names,z)):
        indices=np.where(moving)[0]
        i,j=sh.STRtree(other).query(paths[indices],predicate='dwithin',distance=limit+gap)
        i=indices[i]
        ok=(names[i]!=kind[j])&((height[j]<0)|(z[i]==height[j]))
        i,j=i[ok],j[ok]
        d=sh.distance(paths[i],other[j])-gap
        if other is paths:
            d=np.where(moving[j],d/2,d-wire/2)
        np.minimum.at(room,i,d)
    return lines,np.maximum(wire,np.floor(room*2000)*.001)
