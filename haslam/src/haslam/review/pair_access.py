# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only witnesses for current-terminal access at the saved poses."""
from .anchors import mounting
from collections import Counter, defaultdict
from functools import lru_cache
from itertools import zip_longest
import math

import shapely as sh


def _pairs(loads, drive, unresolved):
    """DC branch currents are identifiable only with one source or one sink."""
    if not isinstance(loads, dict) or not isinstance(drive, (list, tuple)):
        raise ValueError("expected loads by net and a list of drive legs")
    pulse, dc = [], []
    for i, leg in enumerate(drive):
        if (not isinstance(leg, (list, tuple)) or len(leg) != 3 or leg[1] == leg[2]
                or not all(isinstance(x, str) and x for x in leg)):
            raise ValueError("expected drive legs [net,source,sink]")
        pulse.append((*leg, {"leg": i}))
    for net, currents in loads.items():
        if (not isinstance(net, str) or not net or not isinstance(currents, dict)
                or not all(isinstance(pin, str) and pin and type(v) in (int, float)
                           and math.isfinite(v) for pin, v in currents.items())):
            raise ValueError("expected terminal currents by net")
        src = [(k,v) for k,v in currents.items() if v > 0]
        dst = [(k,-v) for k,v in currents.items() if v < 0]
        total = sum(i for _,i in src)
        if not total or not math.isfinite(total) or not math.isclose(
                total, sum(i for _,i in dst), rel_tol=1e-10):
            raise ValueError("terminal currents must balance")
        if min(len(src),len(dst)) > 1:
            unresolved.append(dict(net=net, reason="many-to-many DC allocation unknown"))
            continue
        dc.extend((net, a, b, {"dc_A": i if len(dst)==1 else j})
                  for a,i in src for b,j in dst)
    # Keep drive order and interleave stronger DC branches under a display limit.
    dc.sort(key=lambda p: (-p[-1]["dc_A"], p[:3]))
    return [p for group in zip_longest(pulse, dc) for p in group if p]


def assess(snapshot, *, loads=None, drive=(), fixed=(), preserve_nets=(), limit=5):
    """Inspect existing geometry. No candidate changes, ranking or inferred roles."""
    s, board = snapshot, snapshot.board
    parts = {f.ref:f for f in board.footprints}
    if (type(limit) != int or limit < 0 or
            any(not isinstance(keys, (list,tuple,set,dict))
                or not all(isinstance(k,str) and k in known for k in keys)
                for keys,known in ((fixed,parts), (preserve_nets,board.nets)))):
        raise ValueError("supply known fixed references, preserved nets and a nonnegative limit")
    unresolved, rows, poses = [], [], {}
    pairs = _pairs({} if loads is None else loads, drive, unresolved)
    counts = Counter(f.ref for f in board.footprints)
    owners = {f"{f.ref}.{p.number}":f.ref for f in board.footprints for p in f.pads}
    held = set(preserve_nets)
    locked = {item.net for seq in (board.tracks,board.vias,board.zones)
              for item in seq if item.locked and item.net}
    contacts = defaultdict(list)
    for net, nodes in s._terminals.items():
        for pin,node in nodes:
            contacts[net,pin].append(node)
    lands = defaultdict(dict)
    for layer,items in s._shapes.items():
        for net,g,node in items:
            if node in s._electrodes and not g.is_empty:
                lands[node][layer] = g
    strokes = {id(g) for seq in s._strokes.values() for _,g in seq}
    fills = {id(g) for by in s.fills.values() for seq in by.values() for g in seq}
    outline = sh.union_all(board.outline)
    outline_ok = not outline.is_empty and not any("Edge.Cuts" in w for w in board.warnings)

    def pose(pin):
        if pin not in owners or owners[pin] in poses:
            return
        name = owners[pin]
        f = parts[name]
        hold = [reason for condition,reason in (
            (counts[name]!=1, "ambiguous"), (f.locked, "locked"),
            (name in fixed or mounting(f), "fixed"), (f.edge_cuts, "edge cuts"),
            ("haslam_pose_unknown" in f.attrs, "unknown pose"),
            (any(p.net in held for p in f.pads), "preserved net"),
            (any(p.net in locked for p in f.pads), "net with locked copper"))
            if condition]
        courtyard = ("check" if any(flag.startswith("courtyard_") for flag in f.flags)
                     else "present" if f.courtyard else "missing")
        poses[name] = dict(side=f.side, degrees=f.rot, courtyard=courtyard, hold=hold)

    @lru_cache(None)
    def obstacles(layer):
        rows = list(s._shapes.get(layer, ()))
        rows.extend((net,g,"drill") for net,g in s._plated.get(layer, ()))
        rows.extend(("",g,"unplated hole") for g in s._holes)
        rows.extend(("",k.outline,"track keepout") for k in board.keepouts
                    if layer in k.layers and k.tracks)
        return rows, sh.STRtree([g for _,g,_ in rows])

    def crossing(net, layer, line):
        items,tree = obstacles(layer)
        hits = {}
        if outline_ok and not outline.covers(line):
            hits["edge"] = dict(kind="edge or slot")
        for i in sorted(tree.query(line, predicate="intersects")):
            n,g,node = items[i]
            pin = s._electrodes.get(node)
            if isinstance(node,str):
                kind = node
            elif n == net:
                continue
            elif pin in owners:
                kind = "land"
                pose(pin)
            elif pin:
                kind = "via"
            elif id(g) in strokes:
                kind = "track"
            elif id(g) in fills:
                kind = "fill"
            else:
                kind = "unassigned copper"
            h = dict(kind=kind)
            if n:
                h["net"] = n
                if n in held or n in locked:
                    h["hold_net"] = True
            if kind == "land":
                h["pin"] = pin
            hits[kind, n, h.get("pin")] = h
        return list(hits.values())

    limits = {(p["net"],p["layer"]) for p in s.connectivity.get("contact_limits",())}

    @lru_cache(None)
    def sheet(net,layer):
        # Snapshot has already screened every intersection on a face. Skip
        # uncertain contacts rather than assuming that an alternate path
        # stays on this face. Keep the two ends of a via distinct.
        if s.issues.get(net) or (net,layer) in limits:
            return None
        items = [(g,node) for n,g,node in s._shapes[layer] if n==net]
        geometries,index = sh.get_parts([g for g,_ in items],return_index=True)
        if not sh.is_valid(geometries).all() or any(g.geom_type!="Polygon" for g in geometries):
            return None
        parent = list(range(len(geometries)))
        def head(i):
            while parent[i]!=i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i
        for i,j in sh.STRtree(geometries).query(geometries,predicate="intersects").T:
            if i<j:
                parent[head(i)] = head(j)
        groups = defaultdict(set)
        for i,source in enumerate(index):
            groups[items[source][1]].add(head(i))
        return groups

    def root(node):
        while node != s._parent[node]:
            node = s._parent[node]
        return node

    for net,a,b,role in pairs:
        pins = (a,b)
        if any(len(contacts[net,k])!=1 or k not in owners or counts[owners[k]]!=1
               or not lands[contacts[net,k][0]] for k in pins):
            unresolved.append(dict(net=net,pins=list(pins),reason="missing or ambiguous terminal"))
            continue
        if limit and len(rows)>=limit:
            continue
        u,v = (contacts[net,p][0] for p in pins)
        pose(a)
        pose(b)
        linked = root(u)==root(v)
        row = dict(net=net,pins=list(pins),**role,linked=linked,faces=[])
        for layer in lands[u]:
            if layer not in lands[v]:
                continue
            left,right = lands[u][layer],lands[v][layer]
            line = sh.shortest_line(left,right)
            paths = sheet(net,layer) if linked else {}
            face = dict(layer=layer,gap_mm=round(line.length,6),
                        line_mm=[[round(x,6),round(y,6)] for x,y in line.coords],
                        crosses=crossing(net,layer,line) if line.length else [],
                        sheet=None if paths is None else linked and bool(paths[u] & paths[v]))
            row["faces"].append(face)
        if not row["faces"]:
            row["land_layers"] = [list(lands[u]),list(lands[v])]
        if s.zones.get(net):
            row["fill_status"] = sorted(s.zones[net])
        if s.issues.get(net):
            row["issues"] = sorted(s.issues[net])
        rows.append(row)
    return dict(schema="haslam.review.pair-access/1", pairs=rows, poses=poses,
                omitted=len(pairs)-len(rows)-sum("pins" in e for e in unresolved),
                unresolved=unresolved, outline_checked=outline_ok,
                scope="Saved poses. leg is a zero-based commutation leg. One shortest land line per shared "
                      "face, no width or clearance. linked includes transfers. sheet tests one face. A null value means contact uncertainty. "
                      "Both depend on saved fills. Compare poses only if authorized, respect hold, "
                      "verify courtyards, reroute, refill and measure.")
