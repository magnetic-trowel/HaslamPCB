# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Shared electrothermal stage and complete-board solves, with conditional copper requests."""

from collections import defaultdict
from copy import deepcopy
from functools import lru_cache
import math
from types import SimpleNamespace

import numpy as np
from shapely.geometry import Point
from shapely.ops import unary_union

from haslam import materials as mat
from haslam.board import transform
from haslam.em.thermal import Thermal
from haslam.excite import dc, heat
from haslam.intent.facts import typical
from haslam.route.critical_modules import DT_MAX_K
from haslam.route.critical_recheck import pad_poly
from . import dc_screen, escape
from .copper import _track_geom, net_clearance


class MissingInput(ValueError):
    """An input the model needs that neither the facts nor the parts give (a conductive heat sink's temperature): the
    verdict stays unresolved until the facts state it; it is never replaced by a default."""


def assumption(subject, what, typ, lo, hi, unit, source, basis, fact):
    """One assumed value as the brief lists them (haslam.circuit.resolve.assumptions): what the facts key `fact`
    states."""
    return dict(subject=subject, what=what, value=typ, unit=unit, interval=[lo, hi], source=source, basis=basis,
                fact=fact)


@lru_cache(maxsize=2)
def _library(path):
    from .ledger import library
    return library(path)


def _datasheet(ctx, uuid):
    """The datasheet library's record of part `uuid` (haslam.stage.ledger), or None."""
    from .ledger import DEFAULT_LIBRARY, datasheet_for
    lib = _library(DEFAULT_LIBRARY)
    return datasheet_for(ctx.text(uuid), ctx.value(uuid), lib) if lib and uuid else None


def switch_resistance(ref, uuid, *, ctrl, facts, params, corner, ctx):
    """(typ, lo, hi, source, basis) of one switch's own on-resistance: the facts' parts.<ref>.R_on_ohm; for a switch
    integrated in the controller the heat band's value (its part table, else its labelled integrated-switch prior,
    haslam.excite.heat.params) or the cell's part-table corner; for a discrete FET its datasheet (the library), its
    part table, else the discrete-FET prior (haslam.physics.priors.R_ON_DISCRETE_OHM). Never another part's."""
    from haslam.excite.beliefs import lookup
    from haslam.intent.facts import interval
    from haslam.physics.priors import R_ON_DISCRETE_OHM
    from .ledger import ds_value
    stated = ((facts.get("parts") or {}).get(ref) or {}).get("R_on_ohm")
    if stated is not None:
        t, lo, hi = interval(stated, f"facts.parts.{ref}.R_on_ohm")
        return t, lo, hi, "intent", f"parts.{ref}.R_on_ohm (the facts)"
    integrated = ref == ctrl
    if integrated:
        p = params.get(("heat:" + ref, "R_on_ohm"))
        if p is not None:
            return p.typ, p.lo, p.hi, p.source, p.basis
        if corner.get("R_on_ohm"):
            r = corner["R_on_ohm"]
            return r, r, r, "part_table", f"{ref}'s on-resistance in the part table (the cell's ledger corner)"
    ds = _datasheet(ctx, uuid)
    for key in (("R_on_high_ohm", "R_ds_on_ohm", "R_on_ohm") if integrated else ("R_ds_on_ohm", "R_on_ohm")):
        v = ds_value(ds, key)
        if v:
            return v[0], v[1], v[2], "datasheet", f"{key}: {v[3]}"
    tab = lookup(ctx.text(uuid)) if uuid else {}
    if "r_on_ohm" in tab:
        t, lo, hi, src = tab["r_on_ohm"]
        return t, lo, hi, "part_table", str(src)
    if integrated:
        lo, t, hi = heat.R_ON
        return t, lo, hi, "prior", "integrated switch class range (haslam.excite.heat.R_ON); no datasheet value"
    t, lo, hi = R_ON_DISCRETE_OHM
    return t, lo, hi, "prior", ("discrete MOSFET R_DS(on): median and quartiles of the datasheet library's "
                                "(haslam.physics.priors.R_ON_DISCRETE_OHM); no datasheet value")


def junction_limit(ref, uuid, kind, facts, ctx):
    """(T_j max in C, assumption row or None): the facts' parts.<ref>.T_j_max_C, else the part's datasheet (the
    library's T_j_max_C), else the class rating of its kind (haslam.excite.heat.T_MAX), labelled as a prior; a part of
    a kind the table has no rating for takes the lowest class rating in it."""
    from haslam.intent.facts import interval
    from .ledger import ds_value
    fact = f"parts.{ref}.T_j_max_C"
    stated = ((facts.get("parts") or {}).get(ref) or {}).get("T_j_max_C")
    if stated is not None:
        return interval(stated, f"facts.{fact}")[1], None
    v = ds_value(_datasheet(ctx, uuid), "T_j_max_C")
    if v:
        return v[1], None
    if kind in heat.T_MAX:
        t, basis = heat.T_MAX[kind], f"{kind} class rating (haslam.excite.heat.T_MAX); no datasheet value"
    else:
        t = min(heat.T_MAX.values())
        basis = (f"kind {kind or 'unknown'} has no class rating: the lowest class rating in haslam.excite.heat.T_MAX; "
                 "no datasheet value")
    return t, assumption(ref, "T_j_max_C", t, min(heat.T_MAX.values()), max(heat.T_MAX.values()), "C", "prior",
                         basis, fact)


def cell_duty(cell, corner, nets):
    """(D, assumption row or None) of a commutation cell: the evaluator's operating point's (the ledger corner, from
    V_in, V_out and the topology), else the topology's conversion ratio from its rails' volts (haslam.physics.
    converter.duty; an assumption where a rail's volts are), else unknown: the middle of its physical range 0-1,
    labelled, so each switch's share of the conduction is an assumption too."""
    from haslam.physics import converter as CV
    if corner.get("D") is not None:
        return min(1.0, max(0.0, corner["D"])), None
    top = cell.get("topology") or cell.get("class")
    vi, vo = ((nets.get(cell.get(k)) or {}) for k in ("vin", "vout"))
    fact = f"cells.{cell['id']}.V_out_V"
    if vi.get("volts") and vo.get("volts"):
        try:
            d = CV.duty(top, vi["volts"], vo["volts"])
        except (ValueError, ZeroDivisionError):
            d = None
        if d is not None:
            assumed = [n for n, x in (("vin", vi), ("vout", vo)) if x.get("volts_assumed")]
            return d, (assumption(cell["id"], "D", d, d, d, "", "derived",
                                  f"{top} duty from its rails' volts, assumed for {', '.join(assumed)}", fact)
                       if assumed else None)
    return 0.5, assumption(cell["id"], "D", 0.5, 0.0, 1.0, "", "prior",
                           f"duty unknown ({top or 'no'} conversion ratio, no output volts): the middle of 0-1; each "
                           "switch's share of the conduction loss ranges over 0-1", fact)


def sink_temperature(i, hs, vals, ambient):
    """The temperature of heat sink i's region above ambient (K): its stated T_C; a sink that only adds surface
    cooling (h_W_m2K: air over the face) is at the ambient air's; a conductive sink (theta_C_W) at no stated T_C is a
    MissingInput."""
    t = typical(hs.get("T_C"))
    if t is not None:
        return t - ambient
    if vals.get((f"heat:sink{i}", "G_W_K")):
        raise MissingInput(f"requirements.thermal.heatsinks[{i}]: a conductive sink ({hs.get('side', 'bottom')} "
                           "face) with no T_C: state the sink's temperature")
    return 0.0


def environment_priors(facts):
    """{T_amb_C, airflow_h_W_m2K: Param}: the ambient and the surface cooling as the heat band reads them
    (haslam.excite.heat.params, the one place they are resolved): the facts' requirements.thermal values where they
    state them (source "intent"), else its labelled priors with their intervals (source "prior")."""
    vals = {p.name: p for p in heat.params(SimpleNamespace(part_kind={}), SimpleNamespace(loads=[], feeds={}), {},
                                            facts)
            if p.subject == "heat"}
    return {"T_amb_C": vals["T_amb_C"], "airflow_h_W_m2K": vals["h_W_m2K"]}


def _switch_table(dcp, ctx, facts, params, cv, uuids):
    """{cell source: {"main": row, "sync": row or None}} for every converter cell of the DC plan: each switch's part
    (haslam.excite.heat.switch_parts: the external FET where there is one, else the controller) and its own
    on-resistance (switch_resistance), for the cell models that price conduction per switch (haslam.stage.cycle)."""
    out = {}
    for f in dcp.feeds.values():
        if f["kind"] != "cell":
            continue
        c = f["cell"]
        corner = cv.get(c["src"]) or {}
        rows = {"main": None, "sync": None}
        for ref, _, main in heat.switch_parts(c, 0.0):        # which part is which; their shares are not read here
            typ, lo, hi, source, basis = switch_resistance(ref, uuids.get(ref), ctrl=c["ctrl"], facts=facts,
                                                           params=params, corner=corner, ctx=ctx)
            rows["main" if main else "sync"] = dict(ref=ref, value=typ, interval=[lo, hi], source=source, basis=basis)
        out[c["src"]] = rows
    return out


def package_plan(full, facts):
    """One sustained load vector for all packages and sheet sources, before extraction."""
    from .ledger import thermal_facts

    facts = deepcopy(facts or {})
    facts = facts.get("facts", facts)
    board = deepcopy(full)
    bd, plan, cv, ledger, brief = dc._nominal_plan(board, facts, None, thermal_plan=True)
    parts = facts.setdefault("parts", {})
    cells = [c for c in brief["structures"] if c["kind"] == "commutation_cell"]
    for c in cells:
        for ref, row in thermal_facts(board, c, dict(brief=brief)).items():
            for k, v in row.items():
                parts.setdefault(ref, {}).setdefault(k, v)
    hp = heat.params(bd, plan, ledger, facts)
    vals = {(v.subject, v.name): v.typ for v in hp}
    params = {(v.subject, v.name): v for v in hp}
    from .demand import assumed as demand_assumed
    from .ledger import _Ctx
    ctx = _Ctx(board, brief)
    # every value this plan reads that the facts do not state: the loads haslam.stage.demand assumed, the heat band's
    # priors and this plan's own (duty, switch resistances, junction limits), as the brief lists its assumptions
    assumed = list(demand_assumed(facts).values())
    assumed += [assumption(v.subject, v.name, v.typ, v.lo, v.hi, v.unit, v.source, v.basis, None)
                for v in hp if v.source == "prior"]
    amb = vals["heat", "T_amb_C"]
    h = vals["heat", "h_W_m2K"]
    if not math.isfinite(h) or h <= 0:
        raise ValueError("nonpositive surface cooling coefficient")
    cv = heat.sustained_load_corner(bd, plan, facts, cv)
    # In boost mode a four-switch cell's buck leg may have zero switching
    # current. Follow the commutating leg when pricing the shared package.
    for f in plan.feeds.values():
        c = f.get("cell") or {}
        if c.get("src2") and cv.get(c["src2"], {}).get("I_A", 0.0) > cv.get(c["src"], {}).get("I_A", 0.0):
            cv[c["src"]] = dict(cv[c["src2"]])
    warnings = []
    # The evaluator limits a downstream load at the weakest upstream feed.
    # Report that reduction alongside its resulting heat, never as success at demand.
    limits = []
    delivered = dc.load_currents(plan, cv, limits=limits)
    shortfalls = [dict(ref=ld["ref"], rail=ld["rail"], requested_A=cv[ld["key"]], delivered_A=a)
                  for ld, a in zip(plan.loads, delivered) if a + 1e-9 < cv.get(ld["key"], 0.)]
    inj = dc.injections(plan, cv, warnings)
    inj, notes = dc.element_terminals(plan.pads, bd.circuit.elems, inj)
    slopes, loss = {}, {}
    power = heat.part_heat(bd, plan, cv, vals, inj, losses=loss, tsens=slopes)
    unknown = []
    for rail, ref in heat.unpriced_feeds(bd, plan):
        unknown.append(ref)

    def add(ref, w, alpha=0.0, t0=25.0):
        if ref and w > 0:
            power[ref] = power.get(ref, 0.0) + w
            loss[ref] = loss.get(ref, 0.0) + w
            if alpha:
                slopes.setdefault(ref, []).append((w, alpha, t0))

    # The efficiency-based heat model already subtracts the winding share.
    # Recover passive I²R once from the terminal currents on either side.
    for e in bd.circuit.elems:
        if e.kind not in heat.LUMP_HEAT_KINDS or not e.pa or not e.pb:
            continue
        current = max(abs(inj.get(e.pa, 0.0)), abs(inj.get(e.pb, 0.0)))
        if current:
            add(e.name, current**2 * float(e.z(1.0).real), mat.ALPHA_CU if e.kind == "L" else 0.0, mat.T_REF_C)
    priced = {
        name
        for feed in plan.feeds.values()
        if feed["kind"] == "cell"
        for name in (feed["cell"]["src"], feed["cell"].get("src2"))
    }
    refs = {f.uuid: f.ref for f in full.footprints}
    estimates, through = [], {}
    for c in cells:
        src = "cell:" + c["id"]
        if src in priced:
            continue
        # Standalone bridge legs need not be a feed in the DC rail tree.
        p = cv.get(src, {})
        ctrl = refs.get(c.get("controller"))
        if c["class"] != "half_bridge" or not {"I_A", "V_V", "f_sw_Hz"} <= p.keys():
            if ctrl and ctrl not in power:
                unknown.append(ctrl)
            continue
        # Motor/bridge supply demand includes power delivered off-board.
        # Without a load model, counting all of it again as package heat
        # (on top of switch losses) gives a fictitious concentrated heater.
        if ctrl and ctrl not in through and ctrl in power:
            through[ctrl] = max(0.0, power[ctrl] - loss.get(ctrl, 0.0))
            power[ctrl] -= through[ctrl]
        d, row = cell_duty(c, p, brief.get("nets") or {})
        if row:
            assumed.append(row)
        switches = c.get("switches") or {}
        for side, fraction in (("high", d), ("low", 1 - d)):
            uuid = switches.get(side) or c.get("controller")
            ref = refs.get(uuid)
            if not ref:
                unknown.append(c["id"])
                continue
            ron, lo, hi, source, basis = switch_resistance(ref, uuid, ctrl=ctrl, facts=facts, params=params,
                                                           corner=p, ctx=ctx)
            if source in ("prior", "class prior"):
                assumed.append(assumption(ref, "R_on_ohm", ron, lo, hi, "ohm", source, basis, f"parts.{ref}.R_on_ohm"))
            alpha = typical(parts.get(ref, {}).get("R_on_tc_per_K"))
            if alpha is None:
                alpha = heat.R_ON_TC[1]
                assumed.append(assumption(ref, "R_on_tc_per_K", alpha, heat.R_ON_TC[0], heat.R_ON_TC[2], "1/K", "prior",
                                          "switch R_on temperature coefficient class range (haslam.excite.heat.R_ON_TC); "
                                          "no datasheet curve", f"parts.{ref}.R_on_tc_per_K"))
            add(ref, p["I_A"] ** 2 * ron * fraction, alpha)
            if side == "high":
                add(ref, heat.switching_loss(p["V_V"], p["I_A"], p))
            estimates.append(ref)
    # A specified sustained dissipation is a total at this part.
    for ref, entry in parts.items():
        if "P_sustained_W" in entry:
            power[ref] = typical(entry["P_sustained_W"])
            if power[ref] < 0:
                raise ValueError("negative package dissipation")
            slopes.pop(ref, None)
            loss.pop(ref, None)
    packages = {}
    uuids = {f.ref: f.uuid for f in full.footprints}
    for ref, w in sorted(power.items()):
        if not w:
            continue
        param = heat.junction_param(bd, facts, ref)
        if param.typ <= 0:
            raise ValueError("nonpositive junction-to-board resistance")
        terms = slopes.get(ref, [])
        sink = vals.get(("heat:" + ref, "R_sink"))
        limit, row = junction_limit(ref, uuids.get(ref), bd.part_kind.get(ref, ("",))[0], facts, ctx)
        if row:
            assumed.append(row)
        packages[ref] = dict(
            W=float(w + sum(q * a * (amb - tr) for q, a, tr in terms)),
            slope=float(sum(q * a for q, a, _ in terms)),
            R=float(param.typ),
            R_source=param.source,
            sink_G=1.0 / sink if sink else 0.0,
            source="specified"
            if "P_sustained_W" in parts.get(ref, {})
            else "bridge_estimate"
            if ref in estimates
            else "model",
            loss_W=loss.get(ref),
            limit_C=limit,
        )
    from .exposed import stage_evidence

    evidence = list(stage_evidence(full, cells))
    return dict(
        parts=packages,
        supply_limits=limits,
        shortfalls=shortfalls,
        injection=inj,
        ambient=amb,
        h=h,
        unknown=sorted(set(filter(None, unknown))),
        source_lands=evidence,
        through=through,
        notes=list(notes) + list(warnings) + list(plan.notes),
        sinks=heat.heatsinks(facts),
        vals=vals,
        assumed=assumed,
        switch_R=_switch_table(plan, ctx, facts, params, cv, uuids),
        area=unary_union(full.outline).area,
        cells=cells,
    )


# Peak memory of one thermal network solve (bytes) per node, per log2 node and per copper layer: the network and its
# sparse LU (haslam.em.thermal.Thermal; 13-18 bytes per factor nonzero), measured as the growth of the peak resident
# size over the factor and one solve: obd-solar (2 layers) at 0.35, 0.175, 0.0875 mm read 55, 58, 59; a 4-layer corpus
# board (1phonetucked sd-net) at 0.2, 0.1 mm read 56, 54. The raster's node count (every cell of every layer) bounds
# the network's (its active cells), so the estimate is an upper envelope.
GRID_BYTES_PER_NODE_LOG_LAYER = 60.0
# The mesh is refined until every reported temperature (the peak rise, each package's junction) moves less than this
# between two successive halvings of the pitch: the steady state's own certified precision (haslam.excite.heat.TCR_TOL_K),
# below which a finer mesh cannot be told from the solver's error.
MESH_TOL_K = heat.TCR_TOL_K


def grid_bytes(nodes, layers):
    from haslam.physics.memory import nlogn
    return GRID_BYTES_PER_NODE_LOG_LAYER * layers * nlogn(nodes)


class Grid:
    """Physical layer mesh. Share the EM heat solver without relabeling a routed netlist.

    pitch is kept unless the memory available cannot hold the network (haslam.physics.memory.fit, grid_bytes): then
    it is coarsened and `coarsened` says from what, why and by how much. No cell count caps the mesh."""

    def __init__(self, b, fills, pitch):
        from haslam.physics import memory
        if not b.stackup or not b.stackup.copper or not math.isfinite(pitch) or pitch <= 0:
            raise ValueError("invalid thermal mesh pitch")
        self.board = b
        st = b.stackup
        self.names = st.copper
        self.layers = [SimpleNamespace(name=l, t=t) for l, t in zip(st.copper, st.cu_thickness)]
        self.outline = unary_union(b.outline)
        if self.outline.is_empty or len(self.layers) != len(self.names):
            raise ValueError("need routed outline and complete stackup")
        self.x0, self.y0, x1, y1 = self.outline.bounds
        L = len(st.copper)

        def size(p):
            return math.ceil((x1 - self.x0) / p), math.ceil((y1 - self.y0) / p)

        pitch, self.coarsened = memory.fit(pitch, lambda p: grid_bytes(math.prod(size(p)) * L, L))
        self.nx, self.ny = size(pitch)
        self.pitch = pitch
        self.spec = (self.x0, self.y0, pitch, self.ny, self.nx)
        self.lab = np.full((len(st.copper), self.ny, self.nx), -1, dtype=int)
        self.active = heat._substrate_mask(self, b)
        self.area = self.active.sum() * pitch**2
        if not self.area:
            raise ValueError("empty thermal mesh")
        self.contacts = defaultdict(set)
        sites = defaultdict(list)
        self.vias = []
        from .compound import _contact

        for fp in b.footprints:
            # Plated holes within a shared exposed pad and the opposite
            # landing conduct through the board, not directly from the die.
            groups = defaultdict(list)
            for p in fp.pads:
                groups[p.number, p.net].append(p)
            passive = set()
            for group in groups.values():
                if len(group) < 2:
                    continue
                rows = [
                    (fp, p, pad_poly(fp, p, next((l for l in st.copper if escape._on(p, l)), st.copper[0])))
                    for p in group
                ]
                if _contact(rows, st.copper):
                    top = st.copper[-1] if fp.side == "B" else st.copper[0]
                    passive.update(id(p) for p in group if p.drill or not escape._on(p, top))
            for p in fp.pads:
                if p.kind == "np_thru_hole":
                    continue
                for k, l in enumerate(st.copper):
                    if not escape._on(p, l):
                        continue
                    g = pad_poly(fp, p, l)
                    sites[l, p.net].append(g)
                    if id(p) in passive:
                        continue
                    j, i = np.nonzero(self.cells_in(g) & self.active)
                    if not len(j):
                        y, x = self.cell(p.x, p.y)
                        if 0 <= x < self.nx and 0 <= y < self.ny and self.active[y, x]:
                            j, i = [y], [x]
                    self.contacts[fp.ref].update((k, y, x) for y, x in zip(j, i))
                if p.drill:
                    self.vias.append(SimpleNamespace(x=p.x, y=p.y, drill=p.drill, layers=range(len(st.copper))))
        for t in b.tracks:
            sites[t.layer, t.net].append(_track_geom(t))
        for v in b.vias:
            ends = [st.copper.index(l) for l in v.layers if l in st.copper]
            span = range(len(st.copper)) if v.type == "through" else range(min(ends), max(ends) + 1)
            self.vias.append(SimpleNamespace(x=v.x, y=v.y, drill=v.drill, layers=span))
            for k in span:
                sites[st.copper[k], v.net].append(Point(v.x, v.y).buffer(v.size / 2))
        for n, layers in fills.items():
            for l, polys in layers.items():
                sites[l, n].extend(polys)
        self.sites = sites
        for (l, n), geoms in sites.items():
            if l in st.copper:
                self.lab[st.copper.index(l)][self.cells_in(unary_union(geoms))] = 1
        for points in self.contacts.values():
            for k, j, i in points:
                self.lab[k, j, i] = 1

    def cells_in(self, g):
        from .copper import _rasterize

        return _rasterize(g, self.x0, self.y0, self.nx, self.ny, self.pitch)

    def cell(self, x, y):
        return math.floor((y - self.y0) / self.pitch), math.floor((x - self.x0) / self.pitch)


class Scene:
    """One thermal domain. Sources stay fixed when testing extra conductor area."""

    def __init__(self, b, fills, plan, exits=None, *, pitch=0.35, grid_factory=Grid, sheet_pitch=.25,
                 sections=False):
        self.grid = m = grid_factory(b, fills, pitch)
        self.isolated = exits is not None
        self.plan = plan
        self.refs = sorted(r for r in plan["parts"] if m.contacts.get(r))
        local = {f.ref for f in b.footprints}
        self.missing = sorted(local.intersection(set(plan["parts"]) - set(self.refs)))
        self.unknown = sorted(local.intersection(plan["unknown"]))
        self.junctions = [
            (sorted(m.contacts[r]), 1.0 / plan["parts"][r]["R"], plan["parts"][r]["sink_G"]) for r in self.refs
        ]
        self.p = np.array([plan["parts"][r]["W"] for r in self.refs])
        self.s = np.array([plan["parts"][r]["slope"] for r in self.refs])
        self.q = np.zeros_like(m.lab, dtype=float)
        inj = plan["injection"]
        contacts = deepcopy(exits or [])
        for e in contacts:
            ids = {f"{fp.ref}.{p.number}" for fp in b.footprints for p in fp.pads if p.net == e["net"]}
            known = ids & inj.keys()
            e["port"]["current_A"] = abs(math.fsum(inj[t] for t in known)) if known else None
        self.rows = dc_screen.screen(b, fills, contacts, inj, pitch=sheet_pitch, heat_grid=m.spec,
                                     heat_out=dict(zip(m.names, self.q)), sections=sections)
        # A boundary raster cell may have its centre outside a curved outline.
        if self.q[:, ~m.active].any():
            from scipy.ndimage import distance_transform_edt

            yi, xi = distance_transform_edt(~m.active, return_distances=False, return_indices=True)
            for a in self.q:
                np.add.at(a, (yi[~m.active], xi[~m.active]), a[~m.active])
                a[~m.active] = 0.0
        self.sinks, self.temps = [], []
        self.remote_W = 0.0
        if self.isolated:
            # Model a continuation into the parent laminate. Far-board heating
            # is a mean-field estimate until actual placement/refill is available.
            from scipy.ndimage import binary_erosion

            rim = m.active & ~binary_erosion(m.active)
            h = plan["h"]
            self.remote_W = sum(d["W"] for r, d in plan["parts"].items() if r not in local)
            remote_K = self.remote_W / (2 * h * max(plan["area"], m.area) * 1e-6)
            gs = mat.K_FR4_IN * sum(b.stackup.gaps) * 1e-3
            edge_g = math.sqrt(2 * h * gs) * m.pitch * 1e-3 / len(m.names)
            for k in range(len(m.names)):
                self.sinks.append((k, rim * edge_g))
                self.temps.append(remote_K)
        else:
            from shapely.geometry import box

            for i, hs in enumerate(plan["sinks"]):
                if "region" not in hs:
                    continue
                mask = m.active.copy()
                if hs["region"] != "board":
                    mask &= m.cells_in(box(*hs["region"]))
                if mask.any():
                    key = f"heat:sink{i}"
                    g = plan["vals"].get((key, "G_W_K"), 0.0) / mask.sum()
                    g += plan["vals"].get((key, "h_W_m2K"), 0.0) * (m.pitch * 1e-3) ** 2
                    self.sinks.append((0 if hs.get("side") == "top" else len(m.names) - 1, mask * g))
                    self.temps.append(sink_temperature(i, hs, plan["vals"], plan["ambient"]))

    _base = None

    def _network(self, extra=None, stitches=()):
        """The scene's conduction network, factored once; extra = (layer, polygon): the same network with copper added
        there, and stitches (objects with x, y, drill, size, through every layer): vias with their pads' copper, both a
        variant of it (Thermal.variant: solved by CG on the base factor, exact to its tolerance)."""
        m = self.grid
        key = (m, self.plan["h"], self.junctions, self.sinks)       # a copied scene with another grid (a stitch probe) builds its own
        if self._base is None or any(a is not b for a, b in zip(self._base[0], key)):
            gaps = m.board.stackup.gaps
            if len(gaps) != len(m.names) - 1 or any(g <= 0 for g in gaps):
                raise ValueError("incomplete dielectric gaps")
            self._base = key, Thermal(m, gaps, h=self.plan["h"], substrate=m.active, junctions=self.junctions,
                                      sinks=self.sinks)
        base = self._base[1]
        if not extra and not stitches:
            return base
        add = np.zeros(m.lab.shape, bool)
        if extra:
            layer, poly = extra
            add[m.names.index(layer)] |= m.cells_in(poly)
        for v in stitches:
            add[:, m.cells_in(Point(v.x, v.y).buffer(v.size / 2))] = True
        sheet = base.g + (add & (m.lab < 0)) * base.g_cu[:, None, None]
        return base.variant(sheet=sheet, vias=[SimpleNamespace(x=v.x, y=v.y, drill=v.drill, layers=range(len(m.names)))
                                               for v in stitches])

    bypass_heat = None
    external_ripple_W = 0.0

    def _steady(self, th):
        amb = self.plan["ambient"]
        return heat.etc_solve(
            th,
            np.zeros_like(self.q) if self.bypass_heat is None else self.bypass_heat,
            self.q,
            1.0 + mat.ALPHA_CU * (amb - mat.T_REF_C),
            self.temps,
            pj=self.p,
            s=self.s,
            tol=1e-6,
        )

    def solve(self, extra=None, *, capture=False, stitches=()):
        return self.solve_sources(self._network(extra, stitches), capture=capture)

    def solve_sources(self, th, *, capture=False):
        """Reprice sources only while geometry, contacts and cooling stay fixed."""
        m = self.grid
        amb = self.plan["ambient"]
        T, J, Q, P, state = self._steady(th)
        if capture:
            self.field = T.copy()
        if not state["converged"] or not np.isfinite(T).all() or not np.isfinite(J).all():
            return dict(state="runaway" if state["runaway"] else "nonconverged", gain=state["gain"])
        bypass = float(self.bypass_heat.sum()) if self.bypass_heat is not None else 0.0
        watts = float(P.sum() + Q.sum()) + bypass
        cooling = self.plan["h"] * (m.pitch * 1e-3) ** 2 * (T[0] + T[-1]).sum()
        cooling += sum((g * (T[k] - temp)).sum() for (k, g), temp in zip(self.sinks, self.temps))
        cooling += sum(j[2] * t for j, t in zip(self.junctions, J))
        packages = {
            ref: dict(self.plan["parts"][ref], hot_W=float(P[i]), junction_C=amb + float(J[i]))
            for i, ref in enumerate(self.refs)
        }
        limits = {r: d["junction_C"] - d["limit_C"] for r, d in packages.items()}
        peak = float(T.max())
        return dict(
            state="estimated",
            package_W=float(P.sum()),
            copper_W=float(Q.sum()),
            **({"bypass_W": bypass} if self.bypass_heat is not None else {}),
            total_W=watts,
            peak_board_C=amb + peak,
            peak_rise_K=peak,
            junction_C=amb + float(J.max()) if len(J) else None,
            excess_K=max([peak - DT_MAX_K, *limits.values()]),
            packages=packages,
            high_parts=[r for r, d in limits.items() if d > 0],
            energy_residual_W=float(cooling - watts),
            gain=state["gain"],
        )


def cooling_budget(plan, goal=DT_MAX_K):
    """Optimistic whole-board bound. Uniform temperature, both faces fully exposed.

    At the allowed rise, ideal in-plane spreading can only reject 2 h A ΔT.
    Ignore copper loss and positive temperature feedback for this lower bound.
    A part or board sink changes the boundary conditions and needs the actual solve.
    """
    if goal <= 0 or plan["h"] <= 0:
        raise ValueError("positive rise and film coefficient required")
    if plan.get("sinks") or any(p.get("sink_G") or p.get("slope", 0) < 0 or p["W"] < 0
                                for p in plan["parts"].values()):
        return dict(state="requires_sink_model")
    watts = math.fsum(p["W"] for p in plan["parts"].values())
    area = plan["area"]
    if area <= 0:
        return dict(state="unknown_area")
    g = 2 * plan["h"] * area * 1e-6
    deficit = max(0., watts / goal - g)
    return dict(state="additional_cooling" if deficit else "spreading_not_ruled_out",
                scope="whole_board_package_sources", rise_goal_K=goal, package_floor_W=watts,
                board_area_mm2=area, ideal_rise_K=watts/g, minimum_extra_W_K=deficit,
                equivalent_extra_board_mm2=deficit*1e6/(2*plan["h"]),
                minimum_h_W_m2K=watts*1e6/(2*area*goal))


def summarize(scene, result):
    return dict(
        result,
        schema="haslam.stage.thermal/1",
        verified=False,
        scope="stage_with_estimated_boundary" if scene.isolated else "routed_board",
        pitch_mm=scene.grid.pitch,
        **({"mesh_coarsened": scene.grid.coarsened} if getattr(scene.grid, "coarsened", None) else {}),
        ambient_C=scene.plan["ambient"],
        h_W_m2K=scene.plan["h"],
        bridge_unallocated_W={r: w for r, w in scene.plan.get("through", {}).items() if r in scene.refs},
        remote_package_W=scene.remote_W,
        unresolved_packages=scene.missing + scene.unknown,
        missing_networks=scene.plan["notes"],
        solved_rails=sum(r["state"] == "nominal" for r in scene.rows),
        unresolved_rails=[r["net"] for r in scene.rows if r["state"] != "nominal"],
        spread_goal_K=DT_MAX_K,
        supply_limits=scene.plan.get("supply_limits", []),
        shortfalls=scene.plan.get("shortfalls", []),
        assumed=scene.plan.get("assumed", []),
        cooling_budget=cooling_budget(scene.plan) if "area" in scene.plan else None,
        requests=[],
    )


def _polys(g):
    if not g.is_empty:
        if g.geom_type == "Polygon":
            yield g
        elif hasattr(g, "geoms"):
            for child in g.geoms:
                yield from _polys(child)


def _encode(shape, anchor):
    def ring(r):
        return [
            transform.to_local(x, y, anchor.x, anchor.y, anchor.rot, anchor.side) if anchor else (x, y)
            for x, y in r.coords
        ]

    return [dict(outline=ring(p.exterior), holes=[ring(h) for h in p.interiors]) for p in _polys(shape)]


def _rooms(scene, fills, cells, exits):
    """Clearance and approach envelope shared by both request policies."""
    from shapely.geometry import LineString
    from shapely.ops import nearest_points

    m = scene.grid
    b = m.board
    nets = {c.get("ret") or c.get("gnd") for c in cells}
    nets -= {c.get("sw") for c in scene.plan["cells"]}
    # Leave a full approach beyond the convex hull on *all* layers. A
    # single pour up to the cut line consumes the outside of every port.
    rim = max((e["port"]["w_mm"] + net_clearance(b, e["net"]) for e in exits), default=0.0)
    edge = m.outline.buffer(-((b.rules.edge_clearance or 0.0) + rim + 0.01))
    for net in sorted(filter(None, nets)):
        width = b.rules.track_min or escape._spec(b, net)[0]
        block = escape.obstacles(b, fills, net, m.outline)
        for k, layer in enumerate(m.names):
            if not m.sites.get((layer, net)):
                continue
            old = unary_union(m.sites[layer, net])
            avoid = [g.buffer(c + 0.01) for kind, _, c, g in block[layer] if kind != "via_keepout"]
            for rule in b.keepouts:
                if rule.outline is not None and (
                    not rule.layers or layer in rule.layers or any("*" in l for l in rule.layers)
                ):
                    avoid.append(rule.outline)
            for e in exits:
                p = e.get("port")
                if e["net"] == net or not p or p["layer"] != layer:
                    continue
                start = Point(p["x"], p["y"])
                end = nearest_points(start, m.outline.boundary)[1]
                radius = p["w_mm"] / 2 + max(net_clearance(b, net), net_clearance(b, e["net"]))
                avoid.append(LineString([start, end]).buffer(radius + 0.01))
            room = edge.difference(unary_union(avoid))

            yield net, k, layer, width, old, room, block


def spreading(scene, fills, result, cells, exits, anchor):
    """One alternative at a time, retaining an overlap with existing return copper.
    Reprice spreading only, leaving the DC flow unchanged until the layout is refilled.
    """
    m = scene.grid
    choices = []
    for net, k, layer, width, old, room, _ in _rooms(scene, fills, cells, exits):
        def connected(room):
            smooth = room.buffer(-width / 2).buffer(width / 2)
            return unary_union([p for p in _polys(smooth) if p.intersection(old).area > 1e-6])
        shape = connected(room)
        area = shape.difference(old).area
        if area < m.pitch**2:
            continue
        def trial(shape):
            if shape.is_empty:
                return None
            r = scene.solve((layer, shape))
            if (
                r["state"] == "estimated"
                and r["excess_K"] < result["excess_K"] - 1e-5
                and r["peak_rise_K"] <= result["peak_rise_K"]
                and (r["junction_C"] or 0.0) <= (result["junction_C"] or 0.0)
                and set(r["high_parts"]) <= set(result["high_parts"])
            ):
                return r
        after = trial(shape)
        if not after:
            continue
        if after["excess_K"] <= 0:
            # Keep the smallest successful trial. Heat transfer need not be monotone.
            _, j, i = np.unravel_index(scene.field.argmax(), scene.field.shape)
            hot = Point(m.x0 + (i + 0.5) * m.pitch, m.y0 + (j + 0.5) * m.pitch)
            lo, hi = 0.0, math.hypot(m.nx, m.ny) * m.pitch
            for _ in range(5):
                radius = (lo + hi) / 2
                smaller = connected(room.intersection(hot.buffer(radius)))
                test = trial(smaller)
                if test and test["excess_K"] <= 0:
                    shape, after, hi = smaller, test, radius
                else:
                    lo = radius
        local_layer = transform.flip_layer(layer, len(m.names)) if anchor and anchor.side == "B" else layer
        choices.append(
            dict(
                net=net,
                layer=local_layer,
                thickness_mm=m.layers[k].t,
                added_mm2=shape.difference(old).area,
                geometry=_encode(shape, anchor),
                predicted_rise_K=after["peak_rise_K"],
                predicted_junction_C=after["junction_C"],
                gain_K=result["excess_K"] - after["excess_K"],
                remaining_K=max(0.0, after["excess_K"]),
                target_met=after["excess_K"] <= 0,
            )
        )
    return sorted(choices, key=lambda r: (r["remaining_K"], r["added_mm2"]))


def _temperatures(result):
    """{name: K or C} of every temperature a solve reports: the peak board rise and each package's junction."""
    return {"peak_rise_K": result["peak_rise_K"],
            **{f"junction_C:{ref}": p["junction_C"] for ref, p in result["packages"].items()}}


def converge(board, fills, plan, exits=None, *, pitch=0.35, sheet_pitch=.25, tol=MESH_TOL_K, **kw):
    """(scene, result, mesh) of the solve refined to convergence: from the given pitches (thermal raster and copper
    sheet, halved together) until every reported temperature moves less than `tol` between two levels (MESH_TOL_K),
    bounded only by the memory available (Grid: a level the memory cannot hold at its pitch stops the refinement
    there, and `mesh` says so; so does a finer level whose allocation fails). mesh: state converged | memory_bound | unsolved, tol_K, and each level's pitch and
    temperatures (history)."""
    history, best, state = [], None, None
    while True:
        try:
            scene = Scene(board, fills, plan, exits, pitch=pitch, sheet_pitch=sheet_pitch, **kw)
            result = scene.solve(capture=True)
        except MemoryError:
            if best is None:
                raise
            # the failed allocation is the measurement (the sparse factor outgrew the grid's estimate): keep the
            # last solved level
            history.append(dict(pitch_mm=pitch, sheet_pitch_mm=sheet_pitch, state="memory_bound",
                                note=f"the {pitch:g} mm level ran out of memory"))
            state = "memory_bound"
            break
        row = dict(pitch_mm=scene.grid.pitch, sheet_pitch_mm=sheet_pitch, state=result["state"])
        history.append(row)
        if result["state"] != "estimated":
            # a finer level that does not solve is reported as it is, never replaced by a coarser one
            best, state = (scene, result), "unsolved"
            break
        if best is not None and scene.grid.pitch >= best[0].grid.pitch:
            history[-1]["note"] = scene.grid.coarsened["reason"]
            state = "memory_bound"
            break
        now = _temperatures(result)
        row.update(peak_rise_K=result["peak_rise_K"], junction_C=result["junction_C"])
        if best is not None:
            before = _temperatures(best[1])
            delta = max(abs(now[k] - before[k]) for k in now) if now.keys() == before.keys() else math.inf
            row["delta_K"] = delta
        best = scene, result
        if len(history) > 1 and row["delta_K"] <= tol:
            state = "converged"
            break
        if scene.grid.coarsened:
            row["note"] = scene.grid.coarsened["reason"]
            state = "memory_bound"
            break
        pitch, sheet_pitch = pitch / 2, sheet_pitch / 2
    scene, result = best
    return scene, result, dict(state=state, tol_K=tol, history=history)


def evaluate(board, fills, plan, exits=None, *, ids=None, anchor=None, requests=True, refine=True, opportunities=False, **mesh):
    """The thermal screen of a board or stage: solved on a mesh refined to convergence (converge; refine=False: at the
    given pitch only), then, if a limit is exceeded, the spreading requests on that converged mesh."""
    if refine:
        scene, raw, info = converge(board, fills, plan, exits, **mesh)
    else:
        scene = Scene(board, fills, plan, exits, **mesh)
        raw, info = scene.solve(capture=True), None
    result = summarize(scene, raw)
    if info is not None:
        result["mesh"] = info
    result.update(frame="anchor" if anchor else "board", request_mode="alternatives_refill_required")
    if result["state"] != "estimated":
        return result
    result["outside_class_limits"] = bool(result["high_parts"])
    if not result["total_W"]:
        result["state"] = "unexcited"
    elif requests and result["excess_K"] > 0:
        cells = [c for c in plan["cells"] if ids is None or c["id"] in ids]
        if opportunities:
            from .thermal_opportunity import survey

            result["requests"], result["opportunities"] = survey(scene, fills, result, cells, exits or [], anchor)
        else:
            result["requests"] = spreading(scene, fills, result, cells, exits or [], anchor)
    return result


def annotate(module, path, plan, *, opportunities=False):
    from haslam.board.kicad_file import load
    from haslam.route.critical_recheck import fills_of

    board = load(str(path))
    anchor = next(f for f in board.footprints if f.ref == module["anchor"]["ref"])
    stress = module.get("cell_stress")
    scope = "board_plan"
    exits = module["escapes"]
    if stress:
        # A declared load test on an otherwise undriven stage. Never override
        # a recognized load, or count this current on the complete board.
        if any(plan["injection"].get(pin) for pin in stress["injection"]):
            raise ValueError("stress overlaps existing load")
        plan = dict(plan, injection={**plan["injection"], **stress["injection"]})
        exits = stress["ports"]
        scope = "isolated_stress_no_additional_winding_heat"
    fills = fills_of(str(path))
    module["thermal"] = evaluate(board, fills, plan, exits, ids=module["cells"], anchor=anchor, opportunities=opportunities)
    module["thermal"]["load_scope"] = scope
    from .exposed import stage_evidence

    module["thermal"]["source_lands"] = [row for row in plan.get("source_lands", []) if row["ref"] in module["parts"]]
    module["thermal"]["stage_lands"] = list(stage_evidence(board, plan["cells"], fills))
    module["thermal"]["land_frame"] = "diagnostic_coordinates_in_respective_files_only"
    return module["thermal"]


class Screen:
    """Cache the original circuit's load plan across poses. Preserve unsupported geometry for repair."""

    def __init__(self, full, facts, *, opportunities=False):
        self.opportunities = opportunities
        self.full, self.facts = full, facts
        self.plan = None

    def __call__(self, completed):
        for module, path in completed:
            try:
                if self.plan is None:
                    self.plan = package_plan(self.full, self.facts)
                annotate(module, path, self.plan, opportunities=self.opportunities)
            except (ValueError, ArithmeticError, RuntimeError, KeyError, StopIteration, OSError) as exc:
                module["thermal"] = dict(
                    state="unresolved", reason=f"{type(exc).__name__}: {exc}", verified=False, requests=[]
                )
        return completed


def placed(request, place, flip=None):
    """Transform the landings and holes together, including the layer on a back-side module."""
    from shapely.geometry import Polygon

    shapes = [place(Polygon(g["outline"], g["holes"])) for g in request["geometry"]]
    out = dict(request, geometry=shapes, layer=flip(request["layer"]) if flip else request["layer"])
    if "stitches" in request:
        out["stitches"] = [dict(v, xy=place(Point(v["xy"])).coords[0]) for v in request["stitches"]]
    return out
