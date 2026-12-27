# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Recognize, bind and audit converter stages on the normal host layout path."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import json
import os
import sys
import tempfile

from haslam.board.kicad_file import load

SCHEMA = "haslam.modules/1"


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def project_evidence(board):
    """Bind both the presence and the contents of the staged project sidecars."""
    files = (board.with_suffix(ext) for ext in (".kicad_pro", ".kicad_dru", ".haslam_intent.json"))
    return {p.name: digest(p) if p.is_file() else None for p in files}


def verified_alternative(folder, study, key):
    """Locate an unchanged pre-finish option. It still requires full host validation."""
    if not study.get("complete"):
        raise ValueError("incomplete refinement")
    entry = study["handoff"]["alternatives"][key]
    root = Path(folder).resolve(strict=True)
    board = (root / entry["board"]).resolve(strict=True)
    if not board.is_relative_to(root) or board.name != "board.kicad_pcb":
        raise ValueError("invalid alternative location")
    if digest(board) != entry["sha256"]:
        raise ValueError("alternative board changed")
    if entry.get("project") != project_evidence(board):
        raise ValueError("missing or changed alternative project evidence")
    return board


def _routing_limits(path, report=None):
    """Read the same per-net maxima as the width gate, never injection shapes."""
    src = Path(path).with_name("netlist.json")
    raw = src.read_bytes() if src.is_file() else None
    stamp = sha256(raw).hexdigest() if raw is not None else None
    if report is not None and report.get("routing_netlist_sha256", stamp) != stamp:
        raise ValueError("changed routing netlist")
    if raw is None:
        return None, [], None
    doc = json.loads(raw)
    if not isinstance(doc, dict):
        return stamp, [], None
    return stamp, doc.get("nets", []), (doc.get("board") or {}).get("trace_rise_c")


def winding_demand(board, cell, rows):
    """Use a common declared winding rating only on an exact pin binding."""
    import math
    from .commutation import switch_nodes
    ratings = []
    for name in switch_nodes(cell):
        matches = [row for row in rows if isinstance(row,dict) and row.get("name")==name]
        if len(matches)!=1:
            return None
        row, = matches
        value = row.get("i_max")
        if type(value) not in (int,float) or not math.isfinite(value) or value<=0:
            return None
        pins = {(f.ref,p.number) for f in board.footprints for p in f.pads if p.net==name}
        nodes = row.get("nodes")
        if not pins or not isinstance(nodes,list) or not all(
                isinstance(n,list) and len(n)==2 and all(isinstance(k,str) for k in n) for n in nodes):
            return None
        if pins != set(map(tuple,nodes)):
            return None
        ratings.append(float(value))
    return ratings[0] if len(set(ratings))==1 else None


def recognize(board):
    """Use circuit membership and terminal connectivity, independent of placement."""
    from haslam.circuit.brief import build
    brief = build(board, facts=False)
    parts = brief["parts"]

    def refs(ids):
        return sorted({parts[i]["ref"] for i in ids if i in parts})

    feedback = {}
    quiet = {}
    for victim in brief["structures"]:
        if victim.get("class")=="feedback":
            quiet.setdefault(victim.get("ic"),set()).update(victim.get("nets",[]))
        if victim.get("class")=="feedback" and victim.get("divider"):
            divider = victim["divider"]
            feedback.setdefault((victim.get("ic"),divider.get("sense_net")),set()).update(
                refs([divider.get("top"),divider.get("bottom")]))
    from haslam.circuit.structures import converter_cells
    cells = []
    for c in converter_cells(brief):
        kind = c["class"]
        paired = kind=="buck_boost_4switch"
        floating = kind=="buck" and c.get("topology")=="floating_buck"
        roles = {k: refs([c.get(k)]) for k in ("controller", "inductor", "bootstrap_cap")}
        if paired:
            roles["bootstrap_cap"]=refs(c.get("bootstrap_caps",()))
            for side,links in c.get("links",{}).items():
                for key in ("shunt","series"):
                    if links.get(key):
                        roles[side+"_"+key]=refs([links[key]])
        for k in ("input_caps", "output_caps"):
            roles[k] = refs(c.get(k) or [])
        # The hot bank lies on opposite sides of a buck and a boost.
        hot = {"buck":"input_caps", "boost":"output_caps"}.get(kind)
        if hot:
            roles[hot] = sorted(set(roles[hot]) | set(refs(c.get("caps") or [])))
        roles["switches"] = refs(v for v in (c.get("switches") or {}).values() if isinstance(v,str))
        if floating:
            roles["series_shunt"]=refs(c.get("series_shunt",()))
            roles["rectifier"]=refs([c.get("switches",{}).get("rectifier")])
        roles["feedback"] = sorted(feedback.get((c.get("controller"),c.get("vout")),()))
        roles = {k:v for k,v in roles.items() if v}
        terminals = ("vin","vout","sw","gnd")+(("sw_out",) if paired else ())
        if floating:
            terminals+=("output_return",)
        nets = {k:c[k] for k in terminals if c.get(k)}
        if kind=="buck" and c.get("rail"):
            nets.setdefault("vin",c["rail"])
        reason = None
        if (paired or floating) and c.get("reason"):
            reason=c["reason"]
        elif floating and (len(roles.get("rectifier",()))!=1 or not roles.get("series_shunt")
                           or not roles.get("output_caps")):
            reason="unresolved floating output current path"
        elif kind not in ("buck","boost","buck_boost_4switch"):
            reason = "no qualified converter adapter for "+kind
        elif not c.get("sw") or not roles.get("inductor"):
            reason = "no exposed switch and winding pair"
        elif not roles.get("controller"):
            reason = "no controller anchor"
        elif len(set(nets.values()))!=len(terminals):
            reason = "missing or ambiguous terminal nets"
        elif not all(roles.get(k) for k in (("input_caps","output_caps") if paired else (hot,))):
            reason = "no commutating capacitor bank"
        cells.append(dict(cell=c["id"], topology="floating_buck" if floating else kind, roles=roles, nets=nets,
                          sensitive=sorted(quiet.get(c.get("controller"),())), required=False, origin="inferred", reason=reason))
        if paired:
            cells[-1]["leg_ids"]=c["leg_ids"]
            for side,links in c.get("links",{}).items():
                for key,net in (("shunt","return_net"),("series","bank_net")):
                    if links.get(key):
                        if not roles.get(side+"_"+key) or not links.get(net):
                            cells[-1]["reason"]="unresolved four-switch conductor"
                        else:
                            cells[-1].setdefault("links",{})[side+"_"+key]=links[net]
            if not reason and not c.get("integrated_switches"):
                devices={k:refs([v]) for k,v in c["switches"].items()}
                if (devices.keys()!={"in_high","in_low","out_high","out_low"} or
                        any(len(v)!=1 for v in devices.values())):
                    cells[-1]["reason"]="unresolved four-switch devices"
                else:
                    cells[-1]["devices"]={k:v[0] for k,v in devices.items()}
        if floating:
            cells[-1]["shunt_sense"]=c.get("shunt_sense")
            if not reason:
                pair=[nets["vout"],nets["output_return"]]
                loads=sorted(f.ref for f in board.footprints if
                             parts.get(f.uuid,{}).get("kind") in ("connector","led","unknown")
                             and set(pair)<={p.net for p in f.pads})
                cells[-1]["operating_inputs"]=dict(
                    cell=c["id"],V_in_V=[nets["vin"],nets["gnd"]],V_out_V=pair,
                    I_out_A="total load current from positive to negative output",
                    load_candidates=loads,
                    load_binding=f"parts.<ref>.I_A_by_rail[{pair[0]}] must match I_out_A for ambiguous loads",
                    verify="Confirm the conducting shunt path and jumper assembly state")
    return cells


def resolve(cells, spec):
    """Explicit roles assert identity. Contradictions never rewrite a netlist."""
    if not isinstance(spec,dict) or spec.get("schema") != SCHEMA or set(spec)-{"schema","modules","automatic","trials","synthesis"}:
        raise ValueError("invalid module specification")
    auto = spec.get("automatic", True)
    trials = spec.get("trials",8)
    modules = spec.get("modules",[])
    if type(auto) is not bool or type(trials) is not int or trials < 1 or not isinstance(modules,list):
        raise ValueError("invalid automatic, trials or modules")
    result = {c["cell"]:dict(c) for c in cells}
    for entry in modules:
        if not isinstance(entry,dict) or set(entry)-{"roles","topology","nets","cell","required"}:
            raise ValueError("unknown module fields")
        roles = entry.get("roles",{})
        nets = entry.get("nets",{})
        if not isinstance(roles,dict) or not isinstance(nets,dict) or type(entry.get("required",True)) is not bool:
            raise ValueError("invalid module constraints")
        if not entry.get("cell") and not roles.get("controller"):
            raise ValueError("identify a cell or controller")
        candidates = [c for c in result.values() if entry.get("cell",c["cell"]) == c["cell"]
                      and entry.get("topology",c["topology"]) == c["topology"]
                      and all(c["nets"].get(k) == v and v for k,v in nets.items())]
        for key, values in roles.items():
            values = [values] if isinstance(values,str) else values
            if not isinstance(values,list) or not values or not all(isinstance(v,str) and v for v in values):
                raise ValueError("invalid role "+key)
            candidates = [c for c in candidates if set(values) <= set(c["roles"].get(key,()))]
        if len(candidates)!=1 or candidates[0]["origin"] != "inferred":
            raise ValueError(f"unmatched, ambiguous or duplicate module {entry}")
        cell = candidates[0]
        # Explicit bank membership disambiguates shared supply rails. Leave
        # other decoupling capacitors available to the rest of the board.
        cell["roles"] = dict(cell["roles"])
        for role in ("input_caps","output_caps"):
            if role in roles:
                values = roles[role]
                cell["roles"][role] = [values] if isinstance(values,str) else sorted(set(values))
        cell.update(origin="declared", required=entry.get("required",True), declared=roles)
    return [c for c in result.values() if auto or c["origin"]=="declared" or "synthesis" in spec]


def model_inputs(board,path,cells):
    from . import boundaries
    try:
        return boundaries.requests(board,path,cells)
    except (ValueError,KeyError,RuntimeError) as exc:
        # A missing operating model must not suppress a geometry proposal.
        return {"board":{"unavailable":str(exc)[:320]}}


def prepare(path, folder, spec, supplied=None, *, feedback=None):
    from haslam.stage import integrate
    board = load(path)
    cells = resolve(recognize(board), spec)
    for c in cells:
        c["excitation"] = ("two equally weighted 1 A winding charge and discharge layout probes"
                           if c.get("leg_ids") or c["topology"]=="floating_buck"
                           else "1 A normalized layout probe")
    # Synthesis establishes membership only. Never import an upstream pose,
    # objective or route as a competing host layout.
    if "synthesis" in spec and not supplied:
        raise ValueError("synthesis requires pipeline power and board binding")
    if supplied:
        files = integrate.module_files(path,supplied)
        if not files:
            raise ValueError("empty bound module directory")
        for _, module in integrate.load_modules(files):
            src = module["source"]
            cell = next((c for c in cells if c["cell"] == src["cell"]), None)
            if not cell or src["anchor"] not in cell["roles"].get("controller",()):
                raise ValueError("unmatched bound converter "+src["cell"])
            refs = sorted({src["anchor"],*(s["ref"] for s in module["slots"])})
            if refs != cell.get("bound",refs):
                raise ValueError("inconsistent bound converter membership")
            declared = {ref for vs in cell.get("declared",{}).values()
                        for ref in ([vs] if isinstance(vs,str) else vs)}
            if not declared.issubset(refs):
                raise ValueError("explicit roles outside synthesized BOM")
            cell.update(bound=refs,required=True)
    if not spec.get("automatic",True):
        cells = [c for c in cells if c.get("bound") or c["origin"]=="declared"]
    inputs=model_inputs(board,path,cells)
    report=_offers(board,path,folder,cells,spec.get("trials",8),feedback)
    report["model_inputs"]=inputs
    return report


def expand(path, folder, report, trials, *, feedback=None):
    """Regenerate poses without broadening membership or losing synthesis bindings."""
    _routing_limits(path, report)
    if report.get("schema")!=SCHEMA or digest(path)!=report["input_sha256"]:
        raise ValueError("changed dispatch input")
    board = load(path)
    entries = [dict(cell=c["cell"],roles=c["declared"],required=c["required"])
               for c in report["cells"] if c.get("origin")=="declared"]
    recognized = resolve(recognize(board),dict(schema=SCHEMA,modules=entries,trials=trials))
    by_id = {c["cell"]: c for c in recognized}
    cells = []
    refs = {f.ref for f in board.footprints}
    for old in report["cells"]:
        c = by_id.pop(old["cell"],None)
        if c is None or any(c.get(k)!=old.get(k) for k in ("roles","nets","topology","devices","leg_ids","links","shunt_sense","operating_inputs")):
            raise ValueError("changed cell binding")
        if "bound" in old:
            if not set(old["bound"])<=refs or not set(c["roles"]["controller"]).intersection(old["bound"]):
                raise ValueError("unmatched bound converter")
            c["bound"] = old["bound"]
        c.update(required=old["required"],excitation=old["excitation"])
        cells.append(c)
    result=_offers(board,path,folder,cells,trials,feedback)
    result["model_inputs"]=model_inputs(board,path,cells)
    return result


def _offers(board,path,folder,cells,trials,feedback):
    from haslam.stage import integrate
    from . import halo_offer
    report = dict(schema=SCHEMA, input_sha256=digest(path), cells=cells, complete=False,
                  implementation="M19m+M19n")
    report["routing_netlist_sha256"], limits, rise = _routing_limits(path)
    root = Path(tempfile.mkdtemp(prefix="dispatch-",dir=folder))
    offers = root/"offers"
    offers.mkdir()
    if any(not c["reason"] for c in cells):
        from . import switching
        from .path_screen import Context
        from haslam.excite.beliefs import board_facts
        from .spatial import Atlas
        currents = integrate.feed_currents(board,path,[]) if any(f.pads and f.locked for f in board.footprints) else None
        paths = Context(board,currents,board_facts(None,str(path))) if currents is not None else None
        atlas = Atlas(board,currents)
        store = switching.boundary.Store(folder/"switching.sqlite")
        try:
            for i,c in enumerate(cells):
                if c["reason"]:
                    continue
                prior = None
                failures = Counter()
                rating = winding_demand(board,c,limits) if limits else None
                c["winding_limit_A"] = rating
                c["trace_rise_c"] = rise
                from itertools import chain
                retries = []
                # Append capacity trials only for failed or trapped layouts.
                # Preserve the exact original seed order and replay history.
                for seed, demand in chain(((s, None) for s in range(trials)), retries):
                    tag = ".capacity" if demand is not None else ""
                    offsets = []
                    try:
                        hint=(feedback or {}).get(c["cell"]) if seed%4 else None
                        if hint:
                            hint=dict(hint,negotiated=bool(seed%2))
                        module,metrics,history = switching.variant(board,c,seed,store,c.get("bound",()),
                            prior if not tag else None, feedback=hint,offsets=offsets,routing_A=demand)
                        if not tag:
                            prior = history
                    except Exception as exc:
                        if tag:
                            c.setdefault("capacity_failures",[]).append(dict(trial=seed,error=repr(exc)[:300]))
                            continue
                        if not isinstance(exc, ValueError):
                            raise
                        if rating is not None:
                            retries.append((seed,rating))
                        failures[str(exc)] += 1
                        continue
                    def publish(candidate, details, suffix=""):
                        candidate["path_cell"] = {k:c[k] for k in ("cell","roles","nets","links") if k in c}
                        if currents is not None:
                            from .pathways import proposals,merge
                            extra, path_extra = [], []
                            if currents:
                                candidate["feeds"] = {pin:float(amp) for pin,amp in currents.items()}
                                candidate["feeds_source"] = "derived"
                            fits = proposals(board,candidate,c,feeds=currents,avoid=(hint or {}).get("links",()),
                                             capacity=details.get("negotiated",False),atlas=atlas,extra=extra,
                                             path_context=paths,path_extra=path_extra)
                            details["guided"]=bool(hint)
                            details["interface_turns"] = len(fits)
                            if fits:
                                details["path_probe_mm"] = fits[0][0]
                            merge(candidate,details,[pose for _,pose in fits],extra)
                            if path_extra:
                                # Keep separate so a rejected baseline still invokes the usual grid search.
                                candidate["current_path_poses"] = [list(p) for _,p in sorted(path_extra)
                                                                   if list(p) not in candidate.get("host_poses",())]
                                details["path_dc_A2mm"] = min(path_extra)[0]
                                details["current_path_added"] = len(candidate["current_path_poses"])
                        dest = offers/f"stage-{i}-{seed}{suffix}.module.json"
                        dest.write_text(json.dumps(candidate,allow_nan=False))
                        # The routed population shortlists from the receipt.
                        # Capture the final child's screen, including any
                        # fanout changes, rather than inheriting parent costs.
                        details = dict(details, **candidate.get("screen", {}))
                        c.setdefault("offers",[]).append(dict(file=dest.name,sha256=digest(dest),
                            engine=candidate["source"]["engine"],metrics=details))
                    # Different outlines require independent host access proposals.
                    # A failed optional variant cannot remove the original offer.
                    def outlines(parent, evidence, suffix):
                        alternate = None
                        try:
                            alternate = halo_offer.alternative(board,parent)
                        except Exception as exc:
                            c.setdefault("halo_failures",[]).append(dict(trial=seed,error=str(exc)[:300]))
                        publish(parent,dict(evidence),suffix)
                        if alternate:
                            candidate, changes = alternate
                            try:
                                publish(candidate,dict(evidence,complete_thermal_pads=changes),suffix+".halo")
                            except ValueError as exc:
                                c.setdefault("halo_failures",[]).append(dict(trial=seed,error=str(exc)[:300]))
                    def family(parent, evidence, suffix=""):
                        from . import egress
                        info=evidence.get("pin_egress",{})
                        pins=[p for p in info.get("ports",()) if p.get("status")=="via"]
                        if info and not info.get("unknown"):
                            parent["screen"]["unlaunched_ports"]=len(pins)
                        if not pins or info.get("unknown"):
                            outlines(parent,evidence,suffix)
                            return
                        # Compute before publish adds pose proposals for
                        # the parent's (different) occupied host area.
                        try:
                            fan=egress.fanout(board,parent,pins,ports=info["ports"])
                        except Exception as exc:
                            fan=None
                            c.setdefault("fanout_failures",[]).append(dict(trial=seed,error=str(exc)[:300]))
                        outlines(parent,evidence,suffix)
                        if fan:
                            try:
                                details=dict(evidence,fanout=fan["source"]["fanout"],
                                             tracks=len(fan["tracks"]),vias=len(fan["vias"]))
                                outlines(fan,details,suffix+".fanout")
                            except Exception as exc:
                                c.setdefault("fanout_failures",[]).append(dict(trial=seed,error=str(exc)[:300]))
                    def publish_family(parent, evidence, suffix, challengers):
                        family(parent, evidence, suffix)
                        for child, detail in challengers:
                            try:
                                mode = next((s for s in ("taper","steer","spread") if child["source"].get("switch_"+s)), "offset")
                                family(child, detail, suffix+"."+mode)
                            except Exception as exc:
                                c.setdefault("offset_failures", []).append(
                                    dict(trial=seed, parent=suffix, error=str(exc)[:300]))
                    try:
                        publish_family(module,metrics,tag,offsets)
                    except Exception as exc:
                        if not tag:
                            raise
                        c.setdefault("capacity_failures",[]).append(dict(trial=seed,error=repr(exc)[:300]))
                        continue
                    # Preserve the ordinary result and its incremental
                    # history. Only a proven outline miss triggers this.
                    try:
                        envelope = switching.host_envelope(board,module)
                        if envelope:
                            offsets = []
                            compact, details, _ = switching.variant(board,c,seed,store,c.get("bound",()),
                                                                     feedback=hint,envelope_mm=envelope,offsets=offsets,routing_A=demand)
                            publish_family(compact,dict(details,host_envelope_mm=list(envelope)),tag+".fit",offsets)
                    except ValueError as exc:
                        c.setdefault("fit_failures",[]).append(dict(trial=seed,error=str(exc)[:300]))
                    trapped=metrics.get("pin_egress",{}).get("trapped",())
                    if trapped:
                        if not tag and rating is not None:
                            retries.append((seed,rating))
                        # A separate maze search. Do not contaminate the next
                        # baseline seed's incremental routing history.
                        try:
                            offsets = []
                            retry, detail, _ = switching.variant(board,c,seed,store,c.get("bound",()),
                                                                feedback=hint,reserve=trapped,offsets=offsets,routing_A=demand)
                            publish_family(retry,detail,tag+".egress",offsets)
                        except Exception as exc:
                            c.setdefault("egress_failures",[]).append(dict(trial=seed,error=str(exc)[:300]))
                c["failures"] = dict(failures)
                if not c.get("offers"):
                    c["reason"] = "no feasible switching layout"
            store.flush()
        finally:
            store.db.close()
    report["offers"] = str(offers.resolve())
    return report


def _zone_ownership(board, module, planned, eps):
    """Match each transformed outline once, independently of zone filling.

    An underlying plane can cover a missing module zone. Even an owned,
    wider proposal can cover the original, so compare in both directions.
    """
    import shapely as sh
    source = module.get("source") or {}
    cell = source.get("cell")
    strict = bool(source.get("engine"))
    prefix = f"haslam-pst:{cell}:"
    names = set()
    for z in module.get("copper", ()):
        role = z.get("net")
        if cell and role and z.get("name") in (prefix + role, prefix + role + ":plane"):
            names.add(z["name"])
    policy = "owned" if strict else "legacy_exact"
    used, rows = set(), []
    for t in planned:
        name = t.get("name") or ""
        layer = t["layer"]
        row = dict(name=name, layer=layer, net=t["net"])
        rows.append(row)
        if (strict or name.startswith("haslam-pst:")) and name not in names:
            row["reason"] = "missing or inconsistent owner"
            continue
        allowed = {name} if name else {"", "module"}
        poly = sh.Polygon(t["outline"], t.get("holes") or [])
        if poly.is_empty or not poly.is_valid:
            row["reason"] = "invalid requested outline"
            continue
        candidates = []
        for i, z in enumerate(board.zones):
            if (z.net != t["net"] or layer not in z.layers or (getattr(z,"name",None) or "") not in allowed
                    or z.outline is None or z.outline.is_empty or not z.outline.is_valid):
                continue
            if z.outline.buffer(eps).covers(poly) and poly.buffer(eps).covers(z.outline):
                candidates.append(i)
        if len(candidates) != 1:
            row["reason"] = "ambiguous outline" if candidates else "missing matching outline"
        elif (candidates[0],layer) in used:
            row["reason"] = "outline already claimed"
        else:
            used.add((candidates[0],layer))
            row["uuid"] = getattr(board.zones[candidates[0]],"uuid",None)
    return dict(policy=policy, matched=len(used), zones=rows)


def measure(board, module):
    """Reconstruct intended land positions and metal at the delivered controller."""
    import math
    import shapely as sh
    from haslam.module import plan
    from haslam.stage.integrate import board_inside
    p = plan(board,module,module["anchor"]["ref"],inside=board_inside(board))
    by_id = {f.uuid:f for f in board.footprints}
    # KiCad stores positions to a nanometre. Allow rounding on rigid transforms.
    eps = 1e-5
    moved = []
    for uid,(x,y,rot,side) in p["moves"].items():
        f = by_id[uid]
        if (math.dist((x,y),(f.x,f.y)) > eps or f.side != side or
                abs((rot-f.rot+180)%360-180) > eps):
            moved.append(f.ref)
    expected = {module["anchor"]["ref"],*(s["ref"] for s in module["slots"])}
    missing = sorted(expected.symmetric_difference(p["refs"]))
    # Segment splitting and power widening are legal. Every original trace
    # envelope must still be covered by matching net/layer track copper.
    from haslam.board.geom import track_line
    traces = {(t["net"], t["layer"]): [] for t in p["tracks"]}
    for t in board.tracks:
        group = traces.get((t.net, t.layer))
        if group is not None:
            group.append(track_line(t, tol=eps / 2).buffer(t.width / 2))
    shapes = {k:sh.union_all(v).buffer(eps) for k,v in traces.items()}
    lost = 0
    for t in p["tracks"]:
        target = sh.LineString([t["a"],t["b"]]).buffer(t["width"]/2)
        metal = shapes.get((t["net"],t["layer"]))
        lost += int(metal is None or not metal.covers(target))
    vias = sum(any(v.net == t["net"] and math.dist((v.x,v.y),(t["x"],t["y"])) <= eps
                   and v.size+eps >= t["size"] and abs(v.drill-t["drill"]) <= eps
                   for v in board.vias) for t in p["vias"])
    ownership = _zone_ownership(board, module, p["zones"], eps)
    want = [len(module.get(k) or []) for k in ("tracks","vias","copper")]
    got = [len(p["tracks"])-lost,vias,ownership["matched"]]
    ok = (not missing and not moved and not p["unmatched"] and len(expected)>1 and len(p["zones"]) == want[2]
          and got==want and bool(want[0] or want[2]))
    return dict(retained=ok, members=sorted(expected), missing=missing, moved=moved,
                expected=want, retained_counts=got, zone_ownership=ownership)


def added_barrels(parent, child):
    """Multiset difference on KiCad's 1 nm grid, also used after finishing."""
    def signature(board):
        if board is None:
            return Counter()
        return Counter((v.net,*(round(x,6) for x in (v.x,v.y,v.size,v.drill))) for v in board.vias)
    return sorted((signature(child)-signature(parent)).elements())


def spatial_match(module,board):
    """Compare the delivered anchor to new poses at the host's 4-decimal precision."""
    poses = module.get("spatial_poses",())
    if not poses:
        return False
    anchor = next((f for f in board.footprints if f.ref==module["anchor"]["ref"]),None)
    if anchor is None:
        return False
    # The host records 4 decimals and KiCad may normalize the rotation.
    def key(x,y,r):
        return round(x,4),round(y,4),round(r%360,4)%360
    actual = key(anchor.x,anchor.y,anchor.rot)
    return any(key(*p)==actual for p in poses if p in module["host_poses"])


def audit(report, path, final, stage):
    _routing_limits(path, report)
    if report["input_sha256"] != digest(path):
        raise ValueError("input changed during layout")
    board = load(final)
    def pins(b):
        return Counter((f.ref,f.lib_id,f.value,p.number,p.net) for f in b.footprints for p in f.pads)
    from .mechanics import anchor_parts, inspect
    source = load(path)
    anchors = anchor_parts(source)
    report["mechanics"] = inspect(board,anchors)
    report["pads_match"] = pins(board)==pins(source)
    report["output_sha256"] = digest(final)
    summary = stage.get("summary") or {}
    report["placement_evidence"]={k:stage[k] for k in ("checkpoint_sha256","resume_parent_sha256",
        "thermal_access","hold_error") if k in stage}
    fallback=(stage.get("default_flow") or {}).get("delivered")=="default flow"
    choices={} if fallback else summary.get("chosen",{})
    # A killed joint run may have written the held copper before writing its
    # final report. Never present new specialist zones as an ordinary layout.
    def owned(b):
        names = (getattr(z,"name",None) or "" for z in getattr(b,"zones",()))
        return Counter(name for name in names if name.startswith("haslam-pst:"))
    unbound = sorted(name for name in (owned(board)-owned(source))
                     if not any(name.startswith(f"haslam-pst:{cell}:") for cell in choices))
    report["unbound_specialist_zones"] = unbound
    if choices.keys()-{c["cell"] for c in report["cells"]}:
        raise ValueError("selected stage outside dispatch")
    for c in report["cells"]:
        choice = choices.get(c["cell"])
        for key in ("selected","geometry","engine"):
            c.pop(key,None)
        c["used"] = False
        c["spatial_pose_matched"] = False
        if c["cell"] not in choices:
            if any(name.startswith("haslam-pst:"+c["cell"]+":") for name in unbound):
                c["reason"] = "specialist copper without verified selection"
                continue
            c["reason"] = c["reason"] or stage.get("hold_error") or str(
                (summary.get("not_held") or {}).get(c["cell"]) or "host selected ordinary layout")
            continue
        if not choice or not choice.get("module"):
            raise ValueError("missing selected stage")
        for offer in c.get("offers",[]):
            if Path(choice["module"]).name != offer["file"]:
                continue
            file = Path(report["offers"])/offer["file"]
            if digest(file) != offer["sha256"]:
                raise ValueError("candidate changed after dispatch")
            if report.get("implementation") and offer["engine"]!="M19m":
                raise ValueError("unexpected specialist implementation")
            module = json.loads(file.read_text())
            if report.get("implementation"):
                origin=module.get("source",{})
                if (origin.get("cell")!=c["cell"] or origin.get("engine")!=offer["engine"]
                        or origin.get("anchor") not in c["roles"]["controller"]
                        or origin.get("leg_ids")!=c.get("leg_ids")):
                    raise ValueError("changed specialist binding")
            c["reason"]=None
            c.update(engine=offer["engine"],selected=file.name,geometry=measure(board,module))
            c["used"] = report["pads_match"] and c["geometry"]["retained"]
            c["spatial_pose_matched"] = spatial_match(module,board)
            expected = (c.get("study") or {}).get("added_barrels",[])
            if expected:
                actual = Counter(added_barrels(None,board))
                c["geometry"]["missing_added_barrels"] = list((Counter(map(tuple,expected))-actual).elements())
                if c["geometry"]["missing_added_barrels"]:
                    c["used"] = False
            break
        if not c.get("selected"):
            raise ValueError("selected stage absent from dispatch offers")
        if not c["used"]:
            c["reason"] = "selected stage did not survive final routing"
    from . import via_policy
    report["via_in_pad"] = via_policy.audit(board, report["cells"], path)
    report["complete"] = not unbound and report["pads_match"] and report["mechanics"]["clear"] and report["via_in_pad"]["complete"] and all(
        c["used"] or not (c["required"] or c.get("selected")) for c in report["cells"])
    return report


def restart_stage(root):
    """Follow only the kept restart's ancestry. Final geometry is audited separately."""
    def read(file):
        return json.loads(file.read_text()) if file.is_file() else {}
    summary=read(root/"summary.json")
    resumed=summary.get("kept")==2 and summary.get("second")=="open-alt"
    kept=summary.get("kept")
    folder=root/f"policy{kept}"/"restarts" if kept in (1,2,3) else root
    if resumed:
        # The open-window phase has no placement of its own. Require its
        # exact start board before attributing the prior placement decision.
        start=root/"policy2"/"best_in.kicad_pcb"
        parent=root/"policy1"/"out.kicad_pcb"
        if not start.is_file() or not parent.is_file() or digest(start)!=digest(parent):
            return dict(hold_error="cannot verify restart parent")
        folder=root/"policy1"/"restarts"
    for name in ("report.json","report-origin.json"):
        attempt=read(folder/name)
        stage=attempt.get("stage")
        if stage and (stage.get("summary") or stage.get("hold_error") or stage.get("default_flow")):
            if attempt.get("checkpoint_sha256"):
                stage["checkpoint_sha256"]=attempt["checkpoint_sha256"]
            if resumed:
                stage["resume_parent_sha256"]=digest(start)
                route=read(root/"policy2"/"report.json").get("stage") or {}
                if route.get("thermal_access"):
                    stage["thermal_access"]=route["thermal_access"]
            return stage
    return {}


def main(args):
    from . import evidence
    command, src, *rest = args
    path = Path(src)
    if command=="inputs":
        board=load(path)
        print(json.dumps(model_inputs(board,path,recognize(board)),indent=2))
        return 0
    dest,*extra = rest
    folder=Path(dest)
    receipt = folder/"eval/modules.json"
    if command=="prepare":
        stamp,components=evidence.controller_document(path)
        if components:
            evidence.bind(load(path),components)
        spec_path = Path(os.environ.get("HASLAM_MODULE_SPEC") or path.with_suffix(".haslam_modules.json"))
        spec = json.loads(spec_path.read_text()) if spec_path.is_file() else dict(schema=SCHEMA)
        if os.getenv("HASLAM_MODULE_SPEC") and not spec_path.is_file():
            raise FileNotFoundError(spec_path)
        report = prepare(path,folder/"work",spec,os.getenv("HASLAM_POWER_MODULES"))
        report["components_sha256"] = stamp
        receipt.write_text(json.dumps(report,indent=2)+"\n")
        if any(c["required"] and not c.get("offers") for c in report["cells"]):
            raise ValueError("required specialist unavailable, see eval/modules.json")
        if any(c.get("offers") for c in report["cells"]):
            print(report["offers"])
        return 0
    elif command in ("refine","audit"):
        stage = restart_stage(folder/"work/restarts")
        final = Path(extra[0])
        report = json.loads(receipt.read_text())
        stamp,components=evidence.controller_document(path,report)
        report = audit(report,path,final,stage)
        if command=="refine":
            host_cache = {}
            for i,c in enumerate(report["cells"]):
                if c["used"]:
                    from .switching import refine
                    trial = Path(report["offers"]).parent/f"refine-{i}"
                    c["study"] = refine(final,c,trial,components=components,host_cache=host_cache)
                    from haslam.drc_items import TRACK_CHECK
                    c["study"]["track_check"] = TRACK_CHECK
                    c["study"]["components_sha256"] = stamp
            report["complete"] = False  # only the post-finish audit can certify delivery
            receipt.write_text(json.dumps(report,indent=2)+"\n")
            return 0
        if report.get("implementation"):
            from haslam.drc_items import TRACK_CHECK
            for c in report["cells"]:
                if c["used"] and not c.get("study",{}).get("complete"):
                    c["reason"] = c.get("study",{}).get("reason") or "missing verified M19n refinement"
                    report["complete"] = False
                elif c["used"] and c["study"].get("components_sha256")!=stamp:
                    raise ValueError("refinement used different controller evidence")
                elif c["used"] and c["study"].get("track_check")!=TRACK_CHECK:
                    raise ValueError("refinement requires complete track checks")
        receipt.write_text(json.dumps(report,indent=2)+"\n")
        for warning in report["via_in_pad"]["warnings"]:
            print("assembly warning", warning)
        if not report["via_in_pad"]["complete"]:
            print("forbidden specialist via contacts", len(report["via_in_pad"]["contacts"]))
        for c in report["cells"]:
            print(c["cell"],c["engine"] if c["used"] else "fallback",c["reason"] or "retained")
        return int(not report["complete"])
    else:
        raise ValueError(command)


if __name__=="__main__":
    sys.exit(main(sys.argv[1:]))
