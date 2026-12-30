# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only pad connectivity and DC sheet analysis, in mm, A, V and W."""
from collections import Counter, defaultdict
from hashlib import sha256
import math
from pathlib import Path

import shapely as sh

from haslam.board.transform import flip_layer, place_geom
from haslam.place.legalize import hole_shape, pad_shape
from haslam.route.arcs import track_coords
from .fills import read_saved_copper


def _via_sheets(net, board, fills, layers):
    """Model via lands as sheet copper up to an equipotential barrel wall.

    Add whole discs to the sheet union. The field kernel subtracts the
    drill-width electrodes and keeps each barrel's original cross-section.
    This transformation only affects the solve, never the board or a DRC
    obstacle. It prevents one via ring shorting multiple ideal pad nodes.
    """
    from dataclasses import replace
    barrels = []
    copper = {layer:list(shapes) for layer,shapes in fills.items()}
    for via in board.vias:
        if via.net!=net:
            continue
        if not 0 < via.drill < via.size or not math.isfinite(via.size):
            raise ValueError("invalid via drill or land diameter")
        span = tuple(layers) if via.type in ("through",None,"") else tuple(via.layers)
        if not span or not set(span)<=set(layers):
            raise ValueError("unsupported via span")
        disc = sh.Point(via.x,via.y).buffer(via.size/2)
        for layer in span:
            copper.setdefault(layer,[]).append(disc)
        barrels.append(replace(via,size=via.drill))
    return barrels,copper


def _finite_joins(shapes, pairs):
    """Require a conducting cross section at the sheet clip precision.

    A shared edge joins abutting copper. A single vertex does not. Snap
    the intersection, never the shapes, so rounding cannot close a gap.
    The grid is the numerical precision in copper_sheet._triangles, not
    an assumed manufacturing clearance. Bound temporary overlay storage.
    """
    import numpy as np
    metal = np.asarray(shapes,dtype=object)
    for i in range(0,len(pairs),512):
        batch = pairs[i:i+512]
        a,b = np.asarray(batch).T
        joint = sh.intersection(metal[a],metal[b])
        width = sh.length(sh.set_precision(joint, 1e-7))
        for (left,right),touch,resolved in zip(batch,joint,width>0):
            yield left,right,None if resolved else touch


def pitch_plan(board, previous=None, *, heat=False):
    """Request two useful grid scales without learning anything from the scores.

    Aim the first DC grid at the regular cell budget. The second request
    can then use the bounded reserve. Heat has no reserve, so size its
    second grid to the per-layer limit. The normal post-solve refinement
    tests remain authoritative on clipped copper and constrained meshes.
    """
    from haslam.physics.copper_sheet import GRID_CELLS, grid_floor
    sizes = []
    for snapshot in (board, previous):
        if snapshot is None:
            continue
        bounds = [g.bounds for g in snapshot.board.outline if not g.is_empty]
        if not bounds:
            raise ValueError("auto sizing needs a board outline, supply an explicit pitch in mm")
        x,y,u,v = zip(*bounds)
        w,h = max(u)-min(x),max(v)-min(y)
        if not (w>0 and h>0 and math.isfinite(w*h) and snapshot.z):
            raise ValueError("invalid extents or stack for automatic sizing")
        item = dict(span_mm=[w,h],layers=len(snapshot.z),dc_mm=grid_floor(w,h,GRID_CELLS))
        if heat:
            from .heat_mesh import MAX_GRID
            item["thermal_mm"] = grid_floor(w,h,MAX_GRID/len(snapshot.z))
        sizes.append(item)
    first = max(.125, *(s["dc_mm"] for s in sizes), *(2*s.get("thermal_mm",0) for s in sizes))
    return dict(first_mm=first,second_mm=first/2,geometry=sizes,
                scope="Requested screening grids. Confirm distinct samples and stability. "
                      "Use a shared numeric pitch across alternatives on different outlines.")


def _mesh(points):
    """Identify sampled cells independently of triangle order and pitch requests."""
    import numpy as np
    stamp = sha256()
    count = 0
    for layer,xy in points:
        p = xy.mean(axis=1) if xy.ndim==3 else xy
        order = np.lexsort((p[:,1],p[:,0]))
        count += len(p)
        stamp.update(layer.encode()+b"\0"+len(p).to_bytes(8, "little"))
        stamp.update(np.ascontiguousarray(p[order], dtype="<f8"))
    return dict(mesh_sha256=stamp.hexdigest(), sample_count=count)


class Snapshot:
    def __init__(self, path, *, previous=None):
        path = Path(path)
        self.saved, self.board = read_saved_copper(path, with_board=True)
        if previous is not None:
            self.saved = self.saved.compared_to(previous)
        b = self.board
        if sha256(path.read_bytes()).hexdigest() != self.saved.board_sha256:
            raise ValueError("board changed during review")
        st = b.stackup
        self.thickness = dict(zip(st.copper, st.cu_thickness))
        self.z = {}
        depth = 0.
        for i, layer in enumerate(st.copper):
            self.z[layer] = depth + st.cu_thickness[i]/2
            depth += st.cu_thickness[i] + (st.gaps[i] if i < len(st.gaps) else 0.)
        self.pads = defaultdict(list)
        self.fills = defaultdict(lambda: defaultdict(list))
        self.issues = defaultdict(set)
        self.zones = defaultdict(set)
        self._shapes = defaultdict(list)
        self._terminals = defaultdict(list)
        self._electrodes = {}
        self._parent = []
        self._holes = []
        self._plated = defaultdict(list)
        self._local_gap = {}
        self.warnings = list(self.saved.warnings) + list(b.warnings)
        self._tie_owner = {} if any(f.net_ties for f in b.footprints) else None
        modes = {(i,j):(ends,zones) for i,j,ends,zones in self.saved.conditional_pads}
        pending = defaultdict(list)
        for idx, f in enumerate(b.footprints):
            if f.cu_text:
                self.warnings.append(f"{f.ref} copper text requires native glyph check")
            for local, shapes in f.graphics.items():
                layer = flip_layer(local, len(self.z)) if f.side == "B" else local
                if layer in self.z:
                    for shape in shapes:
                        g = place_geom(shape, f.x, f.y, f.rot, f.side)
                        if f.net_ties:
                            self._tie_owner[id(g)] = (idx, None, g)
                        self._add(layer, "", g)
            for ordinal, p in enumerate(f.pads):
                layers = [l for l in p.layers if l in self.z]
                hole = hole_shape(p)
                if hole is not None:
                    hole = place_geom(hole, f.x, f.y, f.rot, f.side)
                    if p.kind == "np_thru_hole":
                        self._holes.append(hole)
                    else:
                        for l in self.z:
                            self._plated[l].append((p.net,hole))
                if not layers or p.kind == "np_thru_hole":
                    continue
                key = f"{f.ref}.{p.number}"
                contact = self._node()
                if p.net:
                    self._terminals[p.net].append((key, contact))
                    self._electrodes[contact] = key
                lands = []
                for l in layers:
                    shape = place_geom(pad_shape(p, l), f.x, f.y, f.rot, f.side)
                    lands.append(shape)
                    land = shape.difference(hole) if hole is not None else shape
                    mask = p.mask_margin if p.mask_margin is not None else b.rules.mask_margin
                    self._local_gap[id(land)] = max(p.clearance, b.rules.mask_to_copper + mask, 0.)
                    if f.net_ties:
                        self._tie_owner[id(land)] = (idx, p.number, land)
                    self._add(l, p.net, land, contact)
                    mode = modes.get((idx, ordinal))
                    if mode and hole is not None and p.net and not f.net_ties:
                        ends, forced = mode
                        if l not in forced and not (ends and l in (st.copper[0],st.copper[-1])):
                            pending[l].append((p.net,key,contact,hole,land,layers))
                if any(not lands[0].equals(g) for g in lands[1:]):
                    self.issues[p.net].add("layer-dependent padstack")
                if len(layers) > 1 and p.kind != "thru_hole":
                    self.issues[p.net].add("unplated multilayer pad")
                self.pads[p.net].append((key, lands[0], layers))
        self._strokes = defaultdict(list)
        for t in b.tracks:
            shape = sh.LineString(track_coords(t)).buffer(t.width/2, quad_segs=12)
            self._strokes[t.net, t.layer].append((t, shape))
            self._add(t.layer, t.net, shape)
        for v in b.vias:
            node = self._node()
            self._electrodes[node] = f"via({v.x:g},{v.y:g})"
            point = sh.Point(v.x, v.y)
            drill = point.buffer(v.drill/2)
            land = point.buffer(v.size/2).difference(drill)
            for l in v.layers:
                self._plated[l].append((v.net,drill))
                self._add(l, v.net, land, node)
        for row in self.saved.layers:
            self.zones[row.net].add(row.status)
            for g in row.polygons:
                self.fills[row.net][row.layer].append(g)
        for net, by_layer in b.copper.items():
            for l, shapes in by_layer.items():
                self.fills[net][l].extend(shapes)
        for net, by_layer in self.fills.items():
            for l, shapes in by_layer.items():
                for g in shapes:
                    self._add(l, net, g)
        for l, shapes in self.saved.artwork.items():
            for g in shapes:
                self._add(l, "", g)
        removed = self._remove_unused(pending)
        self.connectivity = self._connect()
        if removed:
            self.connectivity["omitted_pad_rings"] = removed
        from .fill_precision import inspect as inspect_fills
        self.grid_variants, alerts = inspect_fills(self.fills)
        if alerts:
            self.connectivity["fill_precision"] = alerts
            self.warnings.insert(0,"Inspect same-net fill joins at 1 nm precision on " +
                                 ", ".join(sorted({a["net"] for a in alerts})))
        self.connectivity["conditional_nets"] = sorted(n for n, states in self.zones.items() if states)
        self.connectivity["refill_required"] = sorted(n for n, states in self.zones.items()
                                                      if "refill_required" in states)

    def with_refill(self, evidence):
        """Bind a trusted editor's actual fill result to this exact saved copy.

        An editor may remove an entire island. Only explicit empty-layer
        attestations can resolve an absent polygon. A generic receipt, an
        unsupported outline, or a failure to parse copper does not suffice.
        Never mutate a shared Session snapshot.
        """
        from copy import copy
        from dataclasses import replace
        from .summary import digest

        if (not isinstance(evidence,dict) or evidence.get("board_sha256")!=self.saved.board_sha256
                or evidence.get("fill_inputs_sha256")!=digest(self.saved.inputs)
                or evidence.get("refilled") is not True or not isinstance(evidence.get("producer"),str)
                or not evidence["producer"].strip()):
            raise ValueError("refill attestation must identify the editor, board and exact fill inputs")
        if "routes" in evidence:
            from .realization import require
            require(self.board,evidence["routes"])
        board=copy(self)
        stamp=board.refill_evidence=dict(status="externally asserted, not authenticated",producer=evidence["producer"])
        if "routes" in evidence:
            stamp["routes_matched"]=True
        if "empty_zone_layers" not in evidence:
            return board
        empty=evidence["empty_zone_layers"]
        if not isinstance(empty,list) or not empty or not all(isinstance(e,dict) and
                set(e)=={"id","layer","net"} and all(isinstance(v,str) for v in e.values())
                and e["id"] and e["layer"] and e["net"] for e in empty):
            raise ValueError("expected explicit nonempty editor list of empty zones with id, net and layer")
        ids={(e["id"],e["layer"],e["net"]) for e in empty}
        def key(r):
            return (r.zone,r.layer,r.net)
        absent=[r for r in self.saved.layers if r.status=="absent"]
        address=Counter((r.zone,r.layer) for r in self.saved.layers)
        if (len(ids)!=len(empty) or len(absent)!=len(empty) or ids!={key(r) for r in absent}
                or any(address[r.zone,r.layer]!=1 or r.polygons for r in absent)):
            raise ValueError("empty fills must name exactly the unique absent zone layers")
        # No hypothetical copper or new contacts. Feed only the saved
        # polygons to all downstream consumers and surface the attestation.
        board.saved=replace(self.saved,layers=tuple(
            replace(r,status="saved_unverified") if key(r) in ids else r for r in self.saved.layers))
        board.zones=defaultdict(set)
        for r in board.saved.layers:
            board.zones[r.net].add(r.status)
        stamp["empty_zone_layers"]=[dict(e) for e in empty]
        return board

    def _node(self):
        self._parent.append(len(self._parent))
        return len(self._parent)-1

    def _add(self, layer, net, shape, node=None):
        self._shapes[layer].append((net, shape, self._node() if node is None else node))

    def _root(self, i):
        while i != self._parent[i]:
            self._parent[i] = self._parent[self._parent[i]]
            i = self._parent[i]
        return i

    def _remove_unused(self, pending):
        """Resolve conditional through-hole lands against the entire saved copy.

        Evaluate every candidate before removing any. A same-net trace,
        pad, via or saved zone contact keeps the land. The plated hole
        still occupies every layer even where its annulus is absent.
        """
        removed = []
        plan = defaultdict(list)
        for layer, pads in pending.items():
            items = self._shapes[layer]
            tree = sh.STRtree([g for _,g,_ in items])
            for net,key,node,hole,land,layers in pads:
                if any(items[i][2]!=node and items[i][0]==net
                       for i in tree.query(land, predicate="intersects")):
                    continue
                plan[node].append((net,key,layer,hole,layers))
        discard = defaultdict(set)
        self._bare_barrels = defaultdict(list)
        for node, entries in plan.items():
            net,key,_,_,layers = entries[0]
            if len(entries)==len(layers):
                self.issues[net].add("no confirmed copper layer on conditional through-hole pad")
                continue
            for _,_,layer,hole,_ in entries:
                layers.remove(layer)
                discard[layer].add(node)
                self._bare_barrels[layer].append((net,hole))
                removed.append(dict(pin=key,layer=layer))
        for layer, nodes in discard.items():
            self._shapes[layer] = [item for item in self._shapes[layer] if item[2] not in nodes]
            if not self._shapes[layer]:
                del self._shapes[layer]
        return removed

    def _connect(self):
        shorts, thin = {}, []
        ties, named = [], {}
        if getattr(self, "_tie_owner", None) is not None:
            from .net_tie import inspect
            ties, named = inspect(self)
        for layer, items in self._shapes.items():
            shapes = [row[1] for row in items]
            tree = sh.STRtree(shapes)
            for net,hole in getattr(self, "_bare_barrels", {}).get(layer, ()):
                for i in tree.query(hole, predicate="intersects"):
                    other,land,_ = items[i]
                    if other==net:
                        self.issues[net].add("unresolved contact on a bare barrel")
                        continue
                    pair = tuple(sorted((net,other)))
                    p = hole.intersection(land).representative_point()
                    shorts[layer, pair] = dict(layer=layer,nets=pair,xy_mm=[p.x,p.y],
                                               bare_barrel=True)
                    for n in pair:
                        self.issues[n].add("foreign or unassigned copper contact")
            for hole in self._holes:
                for i in tree.query(hole, predicate="intersects"):
                    self.issues[items[i][0]].add("nonplated hole intersects copper")
            same = []
            for i, j in tree.query(shapes, predicate="intersects").T:
                if i >= j:
                    continue
                a, ga, u = items[i]
                b, gb, v = items[j]
                if a == b:
                    if u!=v:
                        same.append((i,j))
                else:
                    pair = tuple(sorted((a, b)))
                    tie = named.get((layer, min(id(ga), id(gb)), max(id(ga), id(gb)))) if named else None
                    # Preserve the contact gate. An actual foreign contact on the
                    # same nets and layer always takes priority over a local tie.
                    prior = shorts.get((layer, pair))
                    if not prior or ("tie_ref" in prior and not tie):
                        p = ga.intersection(gb).representative_point()
                        shorts[layer, pair] = dict(layer=layer, nets=pair, xy_mm=[p.x, p.y], **(tie or {}))
                    if not tie:
                        for n in pair:
                            self.issues[n].add("foreign or unassigned copper contact")
            for i,j,touch in _finite_joins(shapes,same):
                a,ga,u = items[i]
                _,gb,v = items[j]
                if touch is None:
                    self._parent[self._root(u)] = self._root(v)
                else:
                    p = touch.representative_point() if not touch.is_empty else sh.shortest_line(ga,gb).centroid
                    thin.append((layer,a,u,v,p,"point" if touch.length==0 else "below sheet precision"))
            # Rotation can leave a sub-ulp separation. The field kernel may
            # identify these electrodes. Never use its idealization to prove
            # connectivity in the saved geometry.
            electrodes = [i for i,(_,_,node) in enumerate(items) if node in self._electrodes]
            lands = [shapes[i] for i in electrodes]
            if lands:
                for i,j in sh.STRtree(lands).query(lands,predicate="dwithin",distance=1e-10).T:
                    if i>=j:
                        continue
                    a,ga,u = items[electrodes[i]]
                    b,gb,v = items[electrodes[j]]
                    if a==b and u!=v and ga.disjoint(gb):
                        thin.append((layer,a,u,v,sh.shortest_line(ga,gb).centroid,"numerical gap"))
        groups = {}
        for net, terminals in self._terminals.items():
            parts = defaultdict(list)
            for key, i in terminals:
                parts[self._root(i)].append(key)
            groups[net] = sorted(sorted(s) for s in parts.values())
        result = dict(terminal_groups=groups, split_nets=sorted(n for n, g in groups.items() if len(g)>1),
                      possible_shorts=list(shorts.values()))
        if ties:
            result["net_ties"] = ties
        if thin:
            result["contact_limits"] = [
                dict(layer=l,net=n,xy_mm=[p.x,p.y],kind=reason,
                     electrodes=[self._electrodes[k] for k in (u,v) if k in self._electrodes],
                     alternate_path=self._root(u)==self._root(v)) for l,n,u,v,p,reason in thin]
        return result

    def solve(self, net, injection, *, pitch=.125, field=False, tracks=False, film=None, sections=False,
              _widen=None, _closed=False, _projection=False):
        """Positive currents enter copper. No demand is inferred from trace width."""
        from haslam.physics import copper_sheet
        tracks = tracks or sections
        if not math.isfinite(pitch) or pitch <= 0:
            raise ValueError("pitch must be positive and finite")
        films = dict.fromkeys(self.z, 0.)
        if film is not None:
            if (not isinstance(film, dict) or set(film) != set(self.z)
                    or any(type(h) not in (float, int) or not math.isfinite(h) or h <= 0 for h in film.values())):
                raise ValueError("supply a positive effective W/(m² K) coefficient for every copper layer")
            films = {l: h * 1e-6 for l, h in film.items()}
        if not isinstance(injection, dict) or not all(type(a) in (float, int) and math.isfinite(a)
                                                       for a in injection.values()):
            raise ValueError("expected finite currents by pad")
        injection = {p: a for p, a in injection.items() if a}
        amps = sum(v for v in injection.values() if v > 0)
        if not amps or not math.isfinite(amps) or not math.isclose(amps, -sum(v for v in injection.values() if v < 0), rel_tol=1e-10):
            raise ValueError("positive and negative terminal currents must balance")
        counts = Counter(p for p, _, _ in self.pads.get(net, ()))
        if any(counts[k] != 1 for k in injection):
            return dict(error="unknown or ambiguous terminal")
        status = self.zones.get(net, set())
        if "refill_required" in status:
            return dict(error="unchanged saved copper after a fill input edit", fills=sorted(status))
        if status - {"saved_unverified"}:
            return dict(error="missing or unsupported zone fill", fills=sorted(status))
        if self.issues.get(net):
            return dict(error=sorted(self.issues[net]))
        if not any(set(injection).issubset(group) for group in self.connectivity["terminal_groups"][net]):
            if any(r["net"]==net and not r["alternate_path"]
                   for r in self.connectivity.get("contact_limits",[])):
                return dict(error="injected terminals disconnected without a point or unresolved contact")
            return dict(error="injected terminals disconnected")
        b = self.board
        pads = [(key if counts[key] == 1 else f"{key}#{i}", g, ll)
                for i, (key, g, ll) in enumerate(self.pads[net])]
        routes = b.tracks
        if _widen is not None:
            # Widening preserves all existing contacts. Caller screens newly
            # occupied space. Original track boundaries cannot attribute this trial.
            from dataclasses import replace
            target, width = _widen
            if tracks or target.net != net or target.locked or not width > target.width:
                raise ValueError("invalid widening probe")
            routes = [replace(t, width=width) if t is target else t for t in routes]
        # The shared kernel solves a unit-current problem. Key its cache by
        # distribution so a new operating amplitude reuses the same fields.
        distribution = {pad: current/amps for pad, current in injection.items()}
        try:
            barrels,sheets = _via_sheets(net,b,self.fills.get(net,{}),self.thickness)
            def solve(grid):
                return copper_sheet.evaluate(net, routes, barrels, pads, sheets,
                    distribution, self.thickness, b.stackup.thickness, films, pitch=pitch, z=self.z,
                    electrical_only=film is None, projection=_projection, grid=grid,
                    loss_map="closed" if _closed else ("review_triangles" if tracks else "review"))
            try:
                r = solve("reserve")
            except copper_sheet.ConditioningError as exc:
                # Retry once with a different grid registration. No changes
                # to copper, connectivity, integration or acceptance checks.
                r = solve("shifted")
                r["mesh_recovery"] = dict(reason=str(exc),grid="half-pitch translation")
        except (copper_sheet.Unsupported, copper_sheet.OpenCircuit, ValueError) as exc:
            return dict(error=str(exc))
        for group in r["ideal_pad_groups"]:
            drive = [injection.get(p,0.) for p in group]
            if min(drive)<0<max(drive):
                return dict(error="opposing currents share one ideal electrode", terminals=list(group))
        if _closed:
            # Internal normalized unit-current moments including pad and barrel links.
            r.update(_mesh((l,xy) for l,xy,_ in r["loss_map"]))
            return r
        out = dict(drop_V=r["drop"]*amps, loss_W=r["power"]*amps**2, worst_sink=r["load"],
                   reference_pad=min(injection), injection_A=injection,
                   pad_V={p: v.real*amps for p, v in r["pad_V"].items()},
                   vias=[(x, y, l, a*amps, w*amps**2) for x, y, l, a, w in r["via_dc"]],
                   nodes=r["nodes"], fills=sorted(status), copper_source=b.stackup.cu_source,
                   pitch_mm=pitch, **_mesh((l,xy) for l,xy,_,_ in r["density"]))
        # The response cache uses a unit current. P scales as I², and
        # the numerator of the loss-weighted density as I⁴.
        numerator = r["concentration_W_A2_mm4"]
        out["concentration_W_A2_mm4"] = numerator*(amps**2)**2
        out["j_eff_A_mm2"] = math.sqrt(numerator/r["power"])*amps
        if "mesh_recovery" in r:
            out["mesh_recovery"] = r["mesh_recovery"]
        if r.get("dc_one_ports"):
            out["dc_one_ports"] = [
                dict(unloaded_pads=list(pads),boundary_pads=list(pins),via_landings_mm=list(vias))
                for pads,pins,vias in r["dc_one_ports"]]
        if r["ideal_pad_groups"]:
            out["ideal_pad_groups"] = [list(group) for group in r["ideal_pad_groups"]]
        out["sheet_loss_W"] = {}
        if film is not None:
            out["rise_K"] = r["rise"]*amps**2
            out["rejected_W"] = r["rejected"]*amps**2
            out["layer_hotspots"] = {}
        peaks = []
        if field:
            out["field"] = {}
        if tracks:
            out["attribution"] = {}
        for l, xy, j, watts in r["density"]:
            if tracks:
                from .loss import attribute
                try:
                    contacts = []
                    if sections:
                        contacts = [g for _,g,layers in pads if l in layers]
                        contacts.extend(sh.Point(v.x,v.y).buffer(v.drill/2) for v in barrels if l in v.layers)
                    out["attribution"][l] = attribute(self._strokes.get((net, l), []),
                                                       sheets.get(l, []), xy, watts*amps**2,
                                                       density=j*amps if sections else None,
                                                       thickness=self.thickness[l],contacts=contacts)
                except (ValueError, sh.errors.GEOSException) as exc:
                    out["attribution"][l] = dict(error=str(exc))
                xy = xy.mean(axis=1)
            out["sheet_loss_W"][l] = float(watts.sum())*amps**2
            idx = int((j*j).sum(axis=1).argmax())
            peaks.append(dict(layer=l, xy_mm=xy[idx].tolist(), J_A_mm2=(j[idx]*amps).tolist()))
            if field:
                out["field"][l] = dict(xy_mm=xy.tolist(), J_A_mm2=(j*amps).tolist(),
                                       loss_W=(watts*amps**2).tolist())
            if film is not None:
                rise = r["rise_map"][l]*amps**2
                hot = int(rise.argmax())
                out["layer_hotspots"][l] = dict(xy_mm=xy[hot].tolist(), centroid_rise_K=float(rise[hot]))
                if field:
                    out["field"][l]["rise_K"] = rise.tolist()
        out["mesh_peaks"] = peaks
        return out
