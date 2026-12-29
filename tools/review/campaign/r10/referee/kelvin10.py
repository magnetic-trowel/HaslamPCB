# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Sufficient DC equality witness from polygon cuts, no voltage comparison.

Treat the given electrodes as equipotentials and every declared, nonzero
injection as active. If removing any one ideal electrode disconnects both
probe locations from every remaining active electrode, each passive piece
has only one potential on its current-carrying boundary. The homogeneous
conductivity problem then has its unique constant solution there, by
positivity of its integrated Joule power. Links need only be passive.
No equality is inferred from a small voltage, a nominal ampere cutoff,
a particular flow split or cancellation. Failure to prove is inconclusive.
"""
import argparse
from collections import defaultdict
from pathlib import Path
from dataclasses import replace
from math import isfinite,sqrt

import shapely as sh
from shapely import affinity

import lock10 as lock
import run10 as run


def reach(graph, seeds, omit=None):
    todo = list(set(seeds)-{omit})
    seen = set()
    while todo:
        v = todo.pop()
        if v in seen:
            continue
        seen.add(v)
        todo.extend(graph[v]-seen-{omit})
    return seen


def witness(vertices, active, pair, component):
    """component(root) returns all non-root nodes reachable from the probes."""
    if not (set(pair) | set(active)) <= set(vertices) or len(pair) != 2 or not active:
        raise ValueError("invalid contacts or excitation")
    if pair[0] == pair[1]:
        return dict(proved=True,contact=pair[0],reason="same ideal electrode")
    driven = set(pair) & set(active)
    if len(driven) == 2:
        return dict(proved=False,reason="both electrodes carry prescribed current")
    roots = sorted(driven or vertices)
    for root in roots:
        isolated = component(root)
        if not isolated.intersection(active):
            return dict(proved=True,contact=root,reason="passive one-boundary branch",
                        isolated=sorted(isolated))
    return dict(proved=False,reason="no ideal contact separates all sources")


def graph_witness(graph, active, pair):
    if not (set(pair) | set(active)) <= reach(graph,[pair[0]]):
        raise ValueError("disconnected terminal")
    return witness(graph,active,pair,lambda cut:reach(graph,pair,cut))


class ElectrodeCuts:
    """Remove a whole ideal electrode, including every shorted land and layer.

    Re-union the remaining polygons for each candidate electrode. Even point
    touches count as potential bypasses, making a proof harder. A via wall
    and the other end of its plated barrel are separate electrodes. Only a
    tied PTH pad (one contact name across sheets) is equipotential end to end.
    """
    def __init__(self, sheets, links):
        self.sheets = tuple(sheets)
        self.links = tuple(links)
        alias = {}
        def root(v):
            if alias.get(v,v) != v:
                alias[v] = root(alias[v])
            return alias.get(v,v)
        names = set()
        for sheet in self.sheets:
            shapes = [c.shape for c in sheet.contacts]
            if any(not c.is_valid or c.is_empty or not c.area for c in shapes):
                raise ValueError("invalid contact polygon")
            names.update(c.name for c in sheet.contacts)
            if not shapes:
                continue
            a,b = sh.STRtree(shapes).query(shapes,predicate="intersects")
            for i,j in zip(a,b):
                p,q = sorted((root(sheet.contacts[i].name),root(sheet.contacts[j].name)))
                if p != q:
                    alias[q] = p
        self.electrode = {name:root(name) for name in names}
        self.vertices = set(self.electrode.values())
        for link in self.links:
            if not (0 < link.ohm < float("inf")) or not {link.a,link.b} <= names:
                raise ValueError("invalid vertical connection")
        self.graphs = {}

    def graph(self, cut, margin):
        """Connectivity of the remaining metal with this electrode removed.

        The optional margin enlarges passive sheet metal and contracts the
        cut. This checks sensitivity on the parsed polygon domain, with
        nominal contact aliases held fixed. It is not a fabrication model.
        """
        token = (cut,margin)
        if token in self.graphs:
            return self.graphs[token]
        graph = {v:set() for v in self.vertices if v != cut}
        for link in self.links:
            x,y = self.electrode[link.a], self.electrode[link.b]
            if cut not in (x,y):
                graph[x].add(y)
                graph[y].add(x)
        for sheet in self.sheets:
            kept,removed = [],[]
            for c in sheet.contacts:
                label = self.electrode[c.name]
                if label == cut:
                    removed.append(c.shape)
                else:
                    kept.append((label,c.shape))
            if not kept:
                continue
            # Retain explicitly drawn copper beneath the ideal electrode.
            # The ideal land itself does not create a new passive annulus.
            metal = sh.union_all([sheet.metal]+[shape for _,shape in kept])
            if margin:
                metal = metal.buffer(margin)
            if removed:
                barrier = sh.union_all(removed)
                if margin:
                    barrier = barrier.buffer(-margin)
                metal = metal.difference(barrier)
            if not metal.is_valid:
                raise ValueError("cut produced invalid geometry")
            parts = [g for g in sh.get_parts(metal) if g.area>0]
            if not parts:
                continue
            tree = sh.STRtree(parts)
            adj = {k:set() for k in range(len(parts))}
            a,b = tree.query(parts,predicate="intersects")
            for i,j in zip(a,b):
                adj[int(i)].add(int(j))
            names = defaultdict(set)
            for label,shape in kept:
                for index in tree.query(shape,predicate="intersects"):
                    names[int(index)].add(label)
            seen = set()
            for k in names:
                if k in seen:
                    continue
                comp = reach(adj,[k])
                seen.update(comp)
                connected = set().union(*(names.get(j,set()) for j in comp))
                for v in connected:
                    graph[v].update(connected-{v})
        self.graphs[token] = graph
        return graph

    def prove(self, injection, probes, margin=0.):
        if not all(isfinite(v) for v in injection.values()) or not 0 <= margin < float("inf"):
            raise ValueError("invalid excitation or geometry envelope")
        active = {self.electrode[k] for k,v in injection.items() if v != 0}
        pair = tuple(self.electrode[k] for k in probes)
        if not (set(pair) | active) <= reach(self.graph(None,0.),[pair[0]]):
            raise ValueError("terminals are disconnected in nominal geometry")
        return witness(self.vertices,active,pair,lambda cut:reach(self.graph(cut,margin),pair,cut))


def finite_contact(sheets, active, scale):
    """Conserve pad copper while narrowing the ideal current-transfer region."""
    if not (0 < scale <= 1):
        raise ValueError("invalid footprint fraction")
    if scale == 1:
        return sheets
    out = []
    for sheet in sheets:
        polygons = [sheet.metal]
        contacts = []
        for c in sheet.contacts:
            if c.name in active:
                g = affinity.scale(c.shape,xfact=scale,yfact=scale,origin="centroid")
                if not c.shape.covers(g) or g.area<=0:
                    raise ValueError("contact is not contained in land")
                polygons.append(c.shape)
                c = replace(c,shape=g)
            contacts.append(c)
        out.append(replace(sheet,metal=sh.union_all(polygons),contacts=tuple(contacts)))
    return out


def checks(sheets, links, injection, probes):
    domain = ElectrodeCuts(sheets,links)
    nominal = domain.prove(injection,probes)
    envelope = domain.prove(injection,probes,margin=sqrt(2)*1e-6)
    if envelope["proved"] and not nominal["proved"]:
        raise ArithmeticError("nonmonotone geometric enlargement")
    return dict(nominal=nominal,database_diagonal=envelope)

def _sweep(sheets, links, active, excitation, probes, pitches, scale):
    import fv8
    model = finite_contact(sheets,active,scale)
    test = checks(model,links,excitation,probes)
    out = dict(test,samples=[])
    for pitch in pitches:
        for phase in fv8.PHASES:
            reply = fv8.solve(model,excitation,pitch,links=links,phase=phase)
            out["samples"].append(dict(pitch_mm=pitch,phase=phase,
                V=reply["port_V"][probes[0]]-reply["port_V"][probes[1]],
                loss_W=reply["loss_W"],kcl_relative=reply["kcl_relative"],
                energy_relative=reply["energy_relative"]))
    return out


def measure(board, fills, cfg, dc, field, scales=()):
    """Measure all independent voltage taps on the same saved copper."""
    import dc10
    import fv8
    import native10
    alt,_ = dc10.quantization(fills)
    rows = {}
    for name,tap in cfg["sense"].items():
        net = tap["net"]
        probes = tap["positive"],tap["negative"]
        excitation = {**dict.fromkeys(probes,0.),**cfg["loads"][net]}
        active = {q for q in probes if excitation[q]}
        rec = rows[name] = dict(net=net,pair=probes,injection_A=excitation,variants={},
                                field_V=[],contact_sensitivity={})
        if field:
            rec["field_V"] = [g["terminal"]["dc"]["sense_V"][name]
                              for g in field["grids"] if g.get("terminal")]
        for tag, geometry in (("native",fills), ("overlay",alt)):
            if net not in geometry and tag == "overlay":
                continue
            saved = native10.fv_input(geometry)
            sheets,links = fv8.net_model(saved,board,net,excitation)
            states = {"land":sheets}
            if links:
                states["wall"] = dc10.wall(sheets,board.vias)
            for contact, state in states.items():
                key = tag+"/"+contact
                result = rec["variants"][key] = dict(fv_V=[],reciprocal_V=[])
                if dc:
                    rails = dc.get("rails" if tag == "native" else "overlay_rails",{})
                    for sample in rails.get(net,{}).get("samples",[]):
                        if sample["contact"] == contact and name in sample.get("sense",{}):
                            result["fv_V"].append(sample["sense"][name]["V"])
                            result["reciprocal_V"].append(sample["sense"][name]["reverse_V"])
                try:
                    result.update(checks(state,links,excitation,probes))
                except (ValueError,ArithmeticError) as error:
                    result["unsupported"] = str(error)
                if not scales or tag != "native":
                    continue
                if (not dc or not dc["complete"] or len(active) != 1 or
                        sum(c.name in active for s in state for c in s.contacts) != 1):
                    rec["sensitivity_unavailable"] = "needs complete FV data and one single-layer force contact"
                    continue
                sweep = rec["contact_sensitivity"][contact] = {}
                for ratio in scales:
                    try:
                        answer = _sweep(state,links,active,excitation,probes,dc["pitches_mm"],ratio)
                    except (ValueError,ArithmeticError,RuntimeError) as error:
                        sweep[str(ratio)] = dict(unsupported=str(error))
                        continue
                    if ratio == 1. and [x["V"] for x in answer["samples"]] != result["fv_V"]:
                        raise ArithmeticError("full contact does not replay the primary FV samples")
                    sweep[str(ratio)] = answer
        for label in ("nominal","database_diagonal"):
            rec[label] = all(t.get(label,{}).get("proved",False) for t in rec["variants"].values())
    return rows


def audit(root, source, expected, chosen=False, scales=()):
    """Check exact job identity. Never write a primary grade or alter evidence."""
    run.independent()
    import inputs10
    from verify import plain
    if any(not 0 < x <= 1 for x in scales):
        raise ValueError("use centered linear scale factors in (0,1]")
    compare = sorted(set(scales)|{1.},reverse=True) if scales else []
    if lock.sha(source) != expected:
        raise ValueError("wrong manifest digest")
    raw = lock.read(source)
    if chosen:
        raw = [r for r in raw if r["chosen"]]
    manifest = lock.read(root/"manifest.json")
    if manifest != lock.seal(raw):
        raise ValueError("original candidate, request or fixture has changed")
    programs = {k:run.fingerprint(k) for k in ("native","dc","field")}
    jobs = {}
    for rec,item in zip(manifest["rows"],raw,strict=True):
        key = rec["job"]
        if key in jobs:
            continue
        directory = root/key
        report = jobs[key] = dict(senses={})
        native = run.read_cached(directory,programs["native"],key,"native")
        if not native:
            raise ValueError("missing original native checks")
        if not native["strict"]:
            report["skipped"] = "ineligible"
            continue
        _,board,fills = run.native_sources(directory,native)
        cfg = inputs10.inputs(item["data"],board)
        if not cfg["sense"]:
            report["skipped"] = "no declared taps"
            continue
        dc,field = (run.read_cached(directory,programs[k],key,k)
                    if (directory/(k+".json")).is_file() else None for k in ("dc","field"))
        try:
            report["senses"] = measure(board,fills,cfg,dc,field,compare)
        except (ValueError,KeyError) as error:
            report["unsupported"] = str(error)
    run.independent()
    if lock.seal(raw) != manifest or lock.sha(source) != expected:
        raise ValueError("sources changed during audit")
    if programs != {k:run.fingerprint(k) for k in programs}:
        raise ValueError("solver changed during audit")
    return plain(dict(manifest_sha256=manifest["manifest_sha256"],source_sha256=expected,
                      primary_credit=False,script_sha256=lock.sha(__file__),programs=programs,
                      centered_linear_fractions=compare,jobs=jobs))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("primary",type=Path)
    ap.add_argument("source",type=Path)
    ap.add_argument("output",type=Path)
    ap.add_argument("--sha256",required=True)
    ap.add_argument("--chosen",action="store_true")
    ap.add_argument("--scale",type=float,nargs="*",default=[])
    args = ap.parse_args()
    if args.output.exists():
        ap.error("choose a new path for the supplementary report")
    result = audit(args.primary,args.source,args.sha256,args.chosen,args.scale)
    lock.write(args.output,dict(result,sha256=lock.digest(result)))
    rows = [t for job in result["jobs"].values() for t in job["senses"].values()]
    print(len(rows),"tap submissions",sum(x["nominal"] for x in rows),"nominal proofs",
          sum(x["database_diagonal"] for x in rows),"survive the geometry perturbation")
