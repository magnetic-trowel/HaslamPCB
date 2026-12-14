# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The design's operating intent for haslam, written as `<slug>.haslam_intent.json` (haslam.intent/1).

haslam reads it beside the board (haslam.intent.facts): its facts set the operating points the physics starts from
(the brief's rail volts and commutation cells, the evaluator's ledger), its terms say what "better" means
(docs/topics/architecture/intent-driven-objectives.md). In design.py, through `d.haslam`:

    d.haslam.net("SYS", 13.5, source="U101", from_="PV_IN", kind="switching", eta=(0.85, 0.95), why="...")
    d.haslam.part("U101", f_sw_Hz=1.2e6, v_sw_max_V=27.5, why="LTC3130 DS p.3: 1.2 MHz; abs max 27.5 V")
    d.haslam.cell("U101", "buck", I_A=(0.01, 0.85), vin="PV_IN", vout="SYS", why="...")
    d.haslam.cable("J101", 3.0, why="panel lead <= 3 m (A-2)")
    d.haslam.term("T1", "limit", "pickup.peak", where={"net": "CHG/FB"}, max="5 mV", rate="2 mW_eq/mV", why="...")

Placement relations come from `d.place` (haslamsynth.placement) and the decoupling nears the circuit implies
(placement.infer_decaps); `relations()` writes them in haslam's relations vocabulary (haslam.intent/1, haslam branch
relations-unified, docs/topics/placement/relations-unified.md): near and far (keep_away) with `mag` an
ordinal (tight | close | loose, haslam scales it to the parts) or a datasheet length ("2 mm", from
within_mm=), group, edge as on_edge (edge:west ..., `any` as edge:nearest; haslam pins the part there facing
out), region as a compass cell or edge band, side, array and align as row. Every other relation is listed
with the reason it is not written (UNUSED).

Nets are named as in design.py ("SYS", "CHG/FB") and written with KiCad's names ("/CHG/FB"); a net's range_V
defaults to its declared v= interval. Every fact and term says why. The file is checked here (names exist,
values are numbers or [lo, hi]) and by haslam's own loader when haslam is importable (haslam.intent.objective.load,
haslam.intent.facts.check_facts): its errors are build findings.
"""
from __future__ import annotations

import json
import math

from .emit.project import kicad_net_name

CELL_CLASSES = ("buck", "boost", "half_bridge")
# facts that state a part's supply draw (haslam.excite reads I_A for DC and heat, core_I_A for the transient core)
SUPPLY_KEYS = ("I_A", "I_sustained_A", "core_I_A")
# design relations haslam does not read, and why they are not written to the intent file
UNUSED = {
    "separate": "domain spacing is in the .kicad_dru barrier rules haslamsynth writes, which the router and DRC enforce",
    "keepout": "a keep-out is a board rule area (board.json keepouts), which haslam treats as an obstacle",
    "keepout_around": "a keep-out is a board rule area (board.json keepouts), which haslam treats as an obstacle",
    "fixed": "positions come from board.json `fixed` (sch_to_board locks those parts)",
    "thermal": "dissipation is a fact (d.haslam.part), not a relation; the placer's heat terms read the brief",
    "orient": "haslam's orient takes a rotation set (allowed); a facing direction has no haslam spelling yet",
    "pins_toward": "haslam's pins_toward points pins at a place, not at a side of the part's own body",
    "symmetric": "no placer term yet (llm-relations-input.md R7 phase 3)",
}
HASLAM_EDGES = {"north": "edge:north", "south": "edge:south", "east": "edge:east", "west": "edge:west",
             "any": "edge:nearest"}
# d.place.region's `where` as haslam's region names: a side is that edge's band of thirds, a corner its cell
HASLAM_REGIONS = {"north": "edge:north", "south": "edge:south", "east": "edge:east", "west": "edge:west",
               "center": "region:c", "centre": "region:c"}
HASLAM_REGIONS.update({f"corner-{c}": f"region:{c}" for c in ("ne", "nw", "se", "sw")})


def _iv(v):
    if v is None:
        return None
    if isinstance(v, (tuple, list)) and len(v) == 3:     # (lo, typ, hi)
        return [float(x) for x in v]
    if isinstance(v, (tuple, list)):
        lo, hi = float(v[0]), float(v[-1])
        return [lo, hi] if lo != hi else lo
    return float(v)


def _volts(v):
    """A term bound such as "27.5 V" or "450 mV" in volts, else None (another unit, or not a voltage)."""
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return float(v)
    parts = str(v or "").split()
    if len(parts) != 2:
        return None
    try:
        x = float(parts[0])
    except ValueError:
        return None
    return {"V": x, "mV": x * 1e-3, "kV": x * 1e3}.get(parts[1])



def valid_rows(validate, rows, parts):
    """haslam.stage.assembly.validate row by row: keep every valid exposed-pad row and report each bad one by its
    own index (validate alone grants nothing when one row is bad). Duplicates are judged against the rows kept."""
    if not isinstance(rows, list):
        return validate(rows, parts)
    kept, errors = [], []
    for i, row in enumerate(rows):
        ok, bad = validate(kept + [row], parts)
        if bad:
            errors += [e.replace(f"assembly.exposed_pads[{len(kept)}]", f"assembly.exposed_pads[{i}]", 1)
                       for e in bad]
        else:
            kept = list(ok)
    return kept, errors


class HaslamIntent:
    def __init__(self, design):
        self.d = design
        self.nets, self.parts, self.cells, self.cables, self.terms = {}, {}, {}, [], []
        self.knobs = {}
        self._part_whys = {}            # ref -> [(fact keys, why)]: one reason per value

    # -- facts ------------------------------------------------------------------------------
    def net(self, net, V_V, range_V=None, source=None, from_=None, kind=None, eta=None, why=""):
        self.nets[net] = dict(V_V=V_V, range_V=range_V, source=source, from_=from_, kind=kind, eta=eta, why=why)

    def part(self, ref, why="", **params):
        """Part facts. Several calls on one part (d.converter's theta_jb_C_W, the design's f_sw_Hz) each keep their
        own reason: `why` becomes "keys: why; keys: why" when more than one source states its facts."""
        self.parts.setdefault(ref, {}).update(params)
        self._part_whys.setdefault(ref, []).append((tuple(params), why))
        self.parts[ref]["why"] = join_whys(self._part_whys[ref])

    def cell(self, controller, cls, why="", vin=None, vout=None, **params):
        if cls not in CELL_CLASSES:
            raise ValueError(f"cell {controller}: class {cls!r}; use one of {CELL_CLASSES}")
        self.cells[f"cell:{cls}:{controller}"] = dict(params, vin=vin, vout=vout, why=why)

    # -- environment, terms, knobs ------------------------------------------------------------
    def cable(self, connector, length_m, why=""):
        """A cable on a connector: haslam prices its common-mode emission (haslam.intent.objective). Only connector
        and length are written (haslam reads nothing else of a cable); `why` stays in design.py."""
        if not why:
            raise ValueError(f"haslam.cable {connector}: say why (the source of the length)")
        self.cables.append(dict(connector=connector, length_m=length_m))

    def term(self, id, tier, obs, where=None, why="", source="", **kw):
        self.terms.append(dict(id=id, tier=tier, obs=obs, where=dict(where or {}), why=why, source=source, **kw))

    def knob(self, key, value):
        self.knobs[key] = value

    def stage_electrical(self, request, vin=None, vout=None):
        """Attach the source, export and switching envelope to the generated design (internal: d.converter's
        electrical= binds it to the converter's cell and frequency). Pins and capacitor references are checked
        against the design's parts when the intent file is written (electrical_problems)."""
        from .ir import DesignError
        try:
            from haslam.stage.electrical_request import validate
        except ImportError as exc:
            raise DesignError(f"electrical: haslam is not importable ({exc}); put haslam/src on PYTHONPATH") from None
        if "electrical" in self.knobs.get("stage", {}):
            raise DesignError("electrical: one stage electrical request per design; it is already set")
        try:
            validate(request)
        except ValueError as exc:
            raise DesignError(str(exc)) from None
        self.knobs.setdefault("stage", {})["electrical"] = json.loads(json.dumps(request, allow_nan=False))
        self._electrical_nets = (vin, vout)

    def electrical_problems(self, request):
        """Generation-time checks of knobs.stage.electrical against the design: every REF.PIN names a pin of a part on
        the board, the positive source pin is on the converter's input net and the positive load pin on its output
        net, and every cap_scale reference is a capacitor on the board."""
        out, parts = [], {p.ref: p for p in self.d.all_parts() if p.on_board}
        nets = dict(zip(("source", "load"), getattr(self, "_electrical_nets", (None, None))))
        for key in ("source", "load"):
            for i, pin in enumerate(request.get(key) or []):
                ref, _, number = pin.partition(".")
                part = parts.get(ref)
                where = f"knobs.stage.electrical.{key}[{i}] {pin!r}"
                if part is None:
                    out.append(f"{where}: no part {ref!r} on the board; use 'REF.PIN' of a part in the design")
                    continue
                if number not in {p.number for p in part.pins}:
                    out.append(f"{where}: {ref} has no pin number {number!r}; use one of "
                               f"({', '.join(sorted({p.number for p in part.pins}))})")
                    continue
                want, net = nets[key], part.conn.get(number)
                try:
                    target = self.d.net_by_name(want) if want is not None else None
                except Exception:
                    target = None
                if i == 0 and target is not None and net is not target:
                    out.append(f"{where}: the positive {key} pin must be on {want}, it is on "
                               f"{kicad_net_name(net) if net is not None else 'no net'}")
        for name, case in (request.get("cases") or {}).items():
            for ref in (case.get("cap_scale") or {}):
                part = parts.get(ref)
                if part is None or not part.defn.category.startswith("capacitor"):
                    out.append(f"knobs.stage.electrical.cases.{name}.cap_scale.{ref}: "
                               + ("no part on the board" if part is None else f"{ref} is a {part.defn.category}, "
                                  "not a capacitor") + "; use the references of the converter's input capacitors")
        return out

    # -- checks ---------------------------------------------------------------------------------
    def exposed_pad(self, ref, pad, net, *, decision, **evidence):
        """Record each pad decision after checking the exact package PDF, fabricator and assembler. The compiler binds it to the actual part and land."""
        rows = self.knobs.setdefault("stage", {}).setdefault("exposed_pads", [])
        rows.append(dict(evidence, ref=ref, pad=str(pad), net=net, decision=decision))

    def package_questions(self):
        import re
        controllers = {cid.split(":")[-1] for cid in self.cells}
        entries = (self.knobs.get("stage") or {}).get("exposed_pads", [])
        reviewed = {(e.get("ref"), str(e.get("pad"))) for e in entries
                    if isinstance(e, dict) and e.get("decision") in ("allow", "forbid")}
        for p in self.d.all_parts():
            if not p.on_board:
                continue
            lib = p.defn.footprint or ""
            marked = {pin.number for pin in p.pins if re.match(
                r"^(?:E_|EP_|EPAD_|(?:EP|EPAD|EXPOSED PAD|THERMAL PAD)$)", pin.name or "", re.I)}
            pending = sorted(num for num in marked if (p.ref, num) not in reviewed)
            if not pending and any(ref == p.ref for ref, _ in reviewed):
                continue
            if pending or p.ref in controllers or re.search(r"QFN|DFN|CSP|W?SON[-_]|PowerPAD|ThermalVias|\dEP", lib, re.I):
                detail = " Check pads " + ", ".join(pending) + "." if pending else ""
                yield ("haslam_intent.exposed_pad",
                       f"{p.ref} ({p.value}, {lib}) needs a package check before layout.{detail} Read the manufacturer's "
                       "PDF pin table, land pattern and stencil drawings. Cite revision and pages. Identify each "
                       "exposed pad's net and plane, required vias, drill sizes, mask and paste. Check the fabricator "
                       "and assembler separately. Record d.haslam.exposed_pad for each pad. Withhold new holes "
                       "if the process is unknown.", [p.ref])

    def warnings(self):
        """[(check, message, objects)] for terms that cannot bind. An overshoot.peak term bounds the ring above
        the switch's bus (haslam.excite.harm: the observation is the peak minus V_bus), not the switch node's
        absolute voltage; with max equal to (or above) a switch's rating, v_sw_max_V, it never binds: the
        rating already reaches haslam from the facts (the evaluator's overshoot criterion, the placer's hot-loop
        budget). Restate it as a ring limit, V_abs - V_bus,max less a margin, or drop it."""
        _, dp = self.defaults()
        parts = {r: {**dp.get(r, {}), **self.parts.get(r, {})} for r in set(dp) | set(self.parts)}
        out = []
        for t in self.terms:
            mx = _volts(t.get("max"))
            if t.get("obs") != "overshoot.peak" or mx is None:
                continue
            w = t.get("where") or {}
            ref = w.get("part") or (str(w["cell"]).split(":")[-1] if w.get("cell") else None)
            if ref and "*" not in ref:
                rs = [_iv(parts.get(ref, {}).get("v_sw_max_V"))] + \
                     [_iv(c.get("v_sw_max_V")) for cid, c in self.cells.items() if cid.endswith(f":{ref}")]
                rs = [min(r) if isinstance(r, list) else r for r in rs if r is not None]
                if rs and mx >= min(rs) - 1e-9:
                    out.append(("haslam_intent.overshoot_at_rating",
                                f"{t['id']}: overshoot.peak max {mx:g} V is {ref}'s switch rating (v_sw_max_V "
                                f"{min(rs):g} V): the term bounds the ring above the bus, so it never binds, and the "
                                f"rating already reaches haslam from the facts. Restate it as the ring limit V_abs - "
                                f"V_bus,max less a margin, or drop it", [ref]))
        out += self.supply_priors(parts)
        out += list(self.package_questions())
        out += self.thermal_priors(parts)
        out += self.fsw_priors(parts)
        return out

    def fsw_priors(self, parts):
        """`haslam_intent.fsw_prior` (warning): a commutation cell whose switching frequency neither the cell, its
        controller's part facts nor haslam's curated part table (haslam.excite.parts.json) states, so haslam.excite
        evaluates it at a 1 MHz class prior (0.3-3 MHz): dcdc-50v-buck's 388 kHz LMR38020 was scored at 1 MHz
       . State it: d.converter(..., f_sw_Hz=...) or d.haslam.part(ref, f_sw_Hz=...)."""
        try:
            from haslam.excite.beliefs import lookup
        except Exception:
            lookup = None
        cards = {p.ref: p.defn for p in self.d.all_parts() if p.ref}
        out = []
        for cid, c in sorted(self.cells.items()):
            ref = cid.split(":")[-1]
            if c.get("f_sw_Hz") is not None or parts.get(ref, {}).get("f_sw_Hz") is not None:
                continue
            dfn = cards.get(ref)
            if lookup is not None and dfn is not None:
                try:
                    if "f_sw_Hz" in (lookup(f"{dfn.value or ''} {dfn.mpn or ''} {dfn.footprint or ''}") or {}):
                        continue
                except Exception:
                    pass
            out.append(("haslam_intent.fsw_prior",
                        f"{cid}: no switching frequency stated, so haslam evaluates it at a 1 MHz class prior "
                        f"(0.3-3 MHz); state the design's: d.converter(..., f_sw_Hz=...) or "
                        f"d.haslam.part({ref!r}, f_sw_Hz=...)", [ref]))
        return out

    def thermal_priors(self, parts):
        """`haslam_intent.thermal_prior` (warning): a converter controller (a d.haslam.cell) with no stated
        theta_jb_C_W, so haslam.excite takes a class prior by pin count (20 K/W, 10-40, for > 8 pins) for its
        junction-to-board path: obd-solar's LTC3115-1 read 251-261 C against a datasheet theta_JC of 10 C/W to its
        soldered exposed pad, and the hard Tj tier failed on every board (FRICTION #89). State it from the
        datasheet's package table (d.converter(..., theta_jb_C_W=...) or d.haslam.part(ref, theta_jb_C_W=...))."""
        out = []
        for ref in sorted({cid.split(":")[-1] for cid in self.cells}):
            if parts.get(ref, {}).get("theta_jb_C_W") is None:
                out.append(("haslam_intent.thermal_prior",
                            f"{ref}: a converter controller with no theta_jb_C_W; its junction temperature uses a "
                            f"class prior (20 K/W for > 8 pins). State the datasheet's theta_JB (or theta_JC to a "
                            f"soldered exposed pad): d.converter(..., theta_jb_C_W=...)", [ref]))
        return out

    def supply_priors(self, parts):
        """`haslam_intent.supply_prior` (warning), one per part card: ICs and modules on the board whose facts state
        no supply draw (SUPPLY_KEYS), so haslam.excite gives each a 10 mA class-prior core (FRICTION F36, F48: a
        2 uA I2C switch became the board's hottest part). Converter controllers (a d.haslam.cell or a net's
        source=) are left out: their draw is the power they convert. Only for a design that states haslam facts
        (`physics_facts`): one that states none is not taken through haslam's physics, and a warning per IC
        there is noise (the intent file it gets carries only its placement relations)."""
        if not self.physics_facts():
            return []
        ctrl ={cid.split(":")[-1] for cid in self.cells} | {f.get("source") for f in self.nets.values()}
        by_card = {}
        for p in self.d.all_parts():
            if not (p.on_board and p.ref and p.defn.in_bom and p.defn.category in ("ic", "module")) or p.ref in ctrl:
                continue
            if not any(k in (parts.get(p.ref) or {}) for k in SUPPLY_KEYS):
                by_card.setdefault(p.defn.mpn or p.defn.value, []).append(p.ref)
        return [("haslam_intent.supply_prior",
                 f"{', '.join(refs[:8])}{' ...' if len(refs) > 8 else ''} ({card}): no supply-draw fact, so haslam "
                 f"models it on a class prior (a 10 mA core for most ICs); state the datasheet's on the part card, haslam=dict(I_A=[lo, hi], "
                 f"I_sustained_A=typ, why=...) (core_I_A / core: false for its transient core), or d.haslam.part",
                 refs) for card, refs in sorted(by_card.items())]

    # -- emit -----------------------------------------------------------------------------------
    def _net(self, name, problems, what):
        try:
            return kicad_net_name(self.d.net_by_name(name))
        except Exception:
            problems.append(f"{what}: no net {name!r} in the design")
            return name

    def _ref(self, ref, problems, what):
        if not any(p.ref == ref for p in self.d.all_parts()):
            problems.append(f"{what}: no part {ref!r} in the design")
        return ref

    def physics_facts(self):
        """The design states operating facts for haslam's physics: a d.haslam net, part, cell, cable or term, or
        a part card on the board with haslam= facts (net v_typ alone does not count: every design may have it)."""
        return bool(self.nets or self.parts or self.cells or self.cables or self.terms
                    or any(p.on_board and p.defn.haslam for p in self.d.all_parts()))

    def empty(self):
        dn, dp = self.defaults()
        return not (self.knobs or self.nets or self.parts or self.cells or self.cables or self.terms or dn or dp
                    or self.d.place.relations or self.relations()[0])

    def defaults(self):
        """Facts the design already states: nets declared with v_typ (V_V, range_V from v=) and part cards with
        haslam= facts. Explicit d.haslam declarations override them."""
        nets, parts = {}, {}
        for n in self.d.all_nets():
            if n.v_typ is not None and n.pins:
                # v_typ: typical volts, or (lo, typ, hi) when the operating range is narrower than the stress
                # envelope v= (a battery terminal: v=(0, 16) for ratings, 11.5-15 V in operation)
                key = n.name if n.is_global else f"{n.block.name}/{n.name}"
                lo_typ_hi = isinstance(n.v_typ, (tuple, list))
                nets[key] = dict(V_V=n.v_typ[1] if lo_typ_hi else n.v_typ,
                                 range_V=(n.v_typ[0], n.v_typ[2]) if lo_typ_hi else None, source=None, from_=None,
                                 kind=None, eta=None, why=f"net declaration (v_typ {n.v_typ}, v={n.v})")
        for p in self.d.all_parts():
            if p.on_board and p.defn.haslam and p.ref:
                f = dict(p.defn.haslam)
                f.setdefault("why", f"part card {p.defn.mpn or p.defn.value}")
                parts[p.ref] = f
        return nets, parts

    def relations(self, geometry=None):
        """(haslam.intent/1 relations, [(relation, why it is not written)]): the design's d.place relations and
        the decoupling nears the circuit implies (an explicit relation on the same pair wins). geometry: the
        board.json dict (haslamsynth.boardgeom) thermal_isolate picks the nearest victims from; d.place.fixed is
        written there, not here."""
        from .placement import infer_decaps
        d = self.d
        parts = {p.ref: p for p in d.all_parts() if p.ref}
        explicit = []
        for r in d.place.resolve():
            if r["kind"] == "fixed" and geometry:
                continue                      # board.json `fixed` (haslamsynth.boardgeom); without one: unused
            explicit += expand_thermal(d, r, geometry) if r["kind"] == "thermal_isolate" else [r]
        explicit = [dict(r, source=r.get("source", "design")) for r in explicit]
        pairs = {(r.get("a"), r.get("b")) for r in explicit}
        rows, skipped, ids = [], [], set()

        def ref_ok(x):
            return isinstance(x, str) and x.split(".", 1)[0] in parts and parts[x.split(".", 1)[0]].on_board

        def rid(r):
            base = "-".join(str(r.get(k)).replace("block:", "") for k in ("kind", "a", "b", "block", "obj")
                            if r.get(k) is not None)
            i, out = 1, base
            while out in ids:
                i += 1
                out = f"{base}#{i}"
            ids.add(out)
            return out

        for r in explicit + [a for a in infer_decaps(d) if (a["a"], a["b"]) not in pairs]:
            k = r["kind"]
            why = r.get("note") or f"design.py d.place.{k}"
            if r.get("req") and r["req"] not in why:
                why = f"{why} ({r['req']})"
            row = None
            if k == "hot_loop":
                # a hot loop becomes requested near relations, every other part of the loop tight to its first (IC)
                # pin: the placer's cell terms alone price far input caps as parallel paths under a 50 nH budget and
                # left obd-solar's C306 48 mm from U301 (FRICTION.md #54); requested near relations brought it to 1.9 mm
                mem = [m for m in r.get("members") or [] if ref_ok(m)]
                if len(mem) < 2:
                    skipped.append((r, "a hot loop needs two members on the board"))
                    continue
                anchor = mem[0]
                others = []
                for m in mem[1:]:
                    ref = m.split(".", 1)[0]
                    if ref != anchor.split(".", 1)[0] and ref not in others:
                        others.append(ref)
                for ref in others:
                    rows.append({"id": rid({"kind": "near", "a": ref, "b": anchor}), "kind": "near", "a": ref,
                                 "b": anchor, "mag": "tight", "requested": True,
                                 "why": f"hot loop at {anchor}: {why}", "source": r.get("source", "design")})
                continue
            if k in ("near", "far"):
                if not (ref_ok(r["a"]) and ref_ok(r["b"])):
                    skipped.append((r, "haslam relates parts and pins on the board, not blocks, domains or nets"))
                    continue
                row = {"kind": "near" if k == "near" else "keep_away", "a": r["a"], "b": r["b"]}
                if k == "near" and r.get("within_mm") is not None:
                    row["mag"] = f"{float(r['within_mm']):g} mm"     # a datasheet distance, pad to pad
                else:
                    row["mag"] = r["strength"]
                if k == "near" and r.get("requested"):
                    row["requested"] = True
            elif k == "group":
                blk = str(r["block"]).removeprefix("block:")
                members = [p.ref for b in d.blocks if b.name == blk for p in b.parts if p.ref and p.on_board]
                if len(members) < 2:
                    skipped.append((r, "a group needs two parts on the board"))
                    continue
                row = {"kind": "group", "members": members, "mag": r["strength"]}
            elif k == "edge":
                if r.get("side") not in HASLAM_EDGES or not ref_ok(r.get("obj")) or "." in str(r.get("obj")):
                    skipped.append((r, "haslam's on_edge names one part and one of north/south/east/west/any"))
                    continue
                row = {"kind": "on_edge", "part": r["obj"], "edge": HASLAM_EDGES[r["side"]]}
            elif k == "region":
                if "block" in r:
                    blk = str(r["block"]).removeprefix("block:")
                    members = [p.ref for b in d.blocks if b.name == blk for p in b.parts if p.ref and p.on_board]
                else:
                    members = [m for m in r.get("members") or [] if ref_ok(m)]
                where = r.get("where")
                if not (where in HASLAM_REGIONS or str(where).startswith("area:")) or not members:
                    skipped.append((r, f"haslam's region names parts and one of {sorted(HASLAM_REGIONS)}"))
                    continue
                row = {"kind": "region", "members": members, "region": HASLAM_REGIONS.get(where, where)}
            elif k == "side":
                if not ref_ok(r.get("obj")):
                    skipped.append((r, "haslam's side names parts on the board"))
                    continue
                row = {"kind": "side", "members": [r["obj"].split(".", 1)[0]], "side": r["side"]}
            elif k in ("array", "align"):
                members = [m for m in r.get("members") or [] if ref_ok(m) and "." not in m]
                if len(members) < 2 or r.get("axis") not in ("x", "y"):
                    skipped.append((r, "haslam's row names two or more parts and an axis x or y"))
                    continue
                row = {"kind": "row", "members": members, "axis": r["axis"]}
                if k == "array" and r.get("pitch") in ("equal", "any"):
                    row["pitch"] = r["pitch"]
            else:
                skipped.append((r, UNUSED.get(k, "a custom relation: no placer term reads it")))
                continue
            if r.get("level") and row.get("kind") in ("region", "keep_away"):
                row["strength"] = r["level"]          # haslam's priority (haslam.intent.relations.STRENGTHS)
            if r.get("requested") is True and row.get("kind") in ("region", "keep_away"):
                row["requested"] = True               # keeps its strength against physics (relations_vs_physics)
            if r.get("category") and row.get("kind") in ("region", "keep_away"):
                row["category"] = r["category"]
            row = {"id": rid(r), **row, "why": why, "source": r.get("source", "design")}
            rows.append(row)
        return rows, skipped

    def document(self, relations=None):
        """(haslam.intent/1 dict, [problems]). relations: the rows to write (the build's checked
        `layout.check_relations` result), else every row `relations()` returns."""
        d, problems = self.d, []
        dn, dp = self.defaults()
        for k, v in dn.items():
            if k not in self.nets:
                self.nets[k] = v
        for k, v in dp.items():
            merged = {**v, **self.parts.get(k, {})}
            if k in self._part_whys:      # the card's reason for the facts it still sets, beside the explicit ones
                merged["why"] = join_whys([(tuple(x for x in v if x != "why"), v.get("why", ""))]
                                          + self._part_whys[k])
            self.parts[k] = merged
        nets = {}
        for name, f in self.nets.items():
            kn = self._net(name, problems, f"haslam.net {name}")
            n = None
            try:
                n = d.net_by_name(name)
            except Exception:
                pass
            if not f.get("why"):
                problems.append(f"haslam.net {name}: say why (the source of the value)")
            row = {"V_V": float(f["V_V"])}
            rng = f["range_V"] if f["range_V"] is not None else (n.v if n is not None and n.v else None)
            if rng is not None:
                row["range_V"] = _iv(rng) if isinstance(_iv(rng), list) else [float(_iv(rng))] * 2
            if f["source"]:
                row["source"] = self._ref(f["source"], problems, f"haslam.net {name}.source")
            if f["from_"]:
                row["from"] = self._net(f["from_"], problems, f"haslam.net {name}.from")
            for k in ("kind", "eta"):
                if f[k] is not None:
                    row[k] = _iv(f[k]) if k != "kind" else f[k]
            row["why"] = f["why"]
            nets[kn] = row
        parts = {}
        for ref, f in self.parts.items():
            self._ref(ref, problems, f"haslam.part {ref}")
            if not f.get("why"):
                problems.append(f"haslam.part {ref}: say why (datasheet, page)")
            # numbers and intervals as haslam reads them; flags and names (core: false, a class) as given
            parts[ref] = {k: (v if k == "why" or isinstance(v, (bool, str)) else _iv(v)) for k, v in f.items()}
        cells = {}
        for cid, f in self.cells.items():
            ctrl = cid.split(":")[-1]
            self._ref(ctrl, problems, f"haslam.cell {cid}")
            if not f.get("why"):
                problems.append(f"haslam.cell {cid}: say why")
            row = {k: _iv(v) for k, v in f.items() if k not in ("why", "vin", "vout") and v is not None}
            for k in ("vin", "vout"):
                if f.get(k):
                    row[k] = self._net(f[k], problems, f"haslam.cell {cid}.{k}")
            row["why"] = f["why"]
            cells[cid] = row
        lo, hi = d.ambient_c            # haslam reads it as facts.requirements.thermal.T_amb_C (haslam.excite.heat)
        env = {}
        if self.cables:
            env["cables"] = []
            for c in self.cables:
                self._ref(c["connector"], problems, f"haslam.cable {c['connector']}")
                env["cables"].append(dict(c))
        terms = []
        for t in self.terms:
            row = {k: v for k, v in t.items() if v not in ("", None, {})}
            w = dict(t["where"])
            for k in ("net", "rail"):
                if k in w and "*" not in w[k]:
                    w[k] = self._net(w[k], problems, f"haslam.term {t['id']}.where.{k}")
            for k in ("part", "load", "connector"):      # a ref, a glob (* ? [...]) or a list of them, as haslam reads
                for one in (w[k] if isinstance(w.get(k), list) else [w[k]] if k in w else []):
                    if not any(c in one for c in "*?["):
                        self._ref(one, problems, f"haslam.term {t['id']}.where.{k}")
            if w:
                row["where"] = w
            terms.append(row)
        # every field below has a reader in haslam (docs/topics/workflow/intent-file-fields.md); knobs and the
        # environment only when the design sets them
        doc = {"schema": "haslam.intent/1", "generation": 1, "currency": "mW_eq", "defaults": "neutral/1",
               "terms": terms,
               "relations": self.relations()[0] if relations is None else relations,
               "facts": {"nets": nets, "parts": parts, "cells": cells,
                         "requirements": {"thermal": {"T_amb_C": [lo, hi]}}}}
        if env:
            doc["environment"] = env
        if self.knobs:
            from copy import deepcopy
            doc["knobs"] = deepcopy(self.knobs)
            stage = doc["knobs"].get("stage") or {}
            if "electrical" in stage:
                problems += self.electrical_problems(stage["electrical"])
            if "exposed_pads" in stage:
                parts_by_ref = {p.ref:p for p in d.all_parts() if p.on_board}
                owners = []
                for ref,p in parts_by_ref.items():
                    owners.append(dict(ref=ref, value=p.value, lib_id=p.defn.footprint,
                                       lands=[[str(k),kicad_net_name(n)] for k,n in p.conn.items()]))
                for row in stage["exposed_pads"]:
                    p = parts_by_ref.get(row.get("ref"))
                    if p:
                        row.update(value=p.value,lib_id=p.defn.footprint)
                        row["net"] = self._net(row["net"], problems, "exposed_pad")
                try:
                    from haslam.stage.assembly import validate
                except ImportError:
                    problems.append("Cannot check exposed pad approvals without haslam.stage.assembly")
                    stage["exposed_pads"] = []
                else:
                    stage["exposed_pads"], errors = valid_rows(validate, stage["exposed_pads"], owners)
                    problems += errors
        problems += haslam_check(doc)
        return doc, problems


def join_whys(entries):
    """One `why` from [(fact keys, why)] in the order stated: a later entry's keys replace an earlier one's, an
    entry left with no keys drops out; one reason left is written as is, several as "keys: why; keys: why"."""
    live = []
    for i, (keys, why) in enumerate(entries):
        later = {k for ks, _ in entries[i + 1:] for k in ks}
        left = [k for k in keys if k not in later]
        if (left or not keys) and why:
            live.append((left, why))
    merged = {}
    for keys, why in live:                 # the same reason for several calls: one entry
        ks = merged.setdefault(why, [])
        ks.extend(k for k in keys if k not in ks)
    if len(merged) <= 1:
        return next(iter(merged), "")
    return "; ".join(f"{', '.join(keys)}: {why}" if keys else why for why, keys in merged.items())


HOT_CATEGORIES = ("ic", "module", "inductor", "transformer", "mosfet", "bjt", "diode")


def expand_thermal(d, r, geometry=None):
    """d.place.thermal_isolate (resolved) as the region and far relations it stands for (placement.py)."""
    common = dict(requested=r.get("requested", False), category="thermal", req=r.get("req"),
                  note=r.get("note") or "thermal isolation (d.place.thermal_isolate)")
    out = []
    parts = {p.ref: p for p in d.all_parts() if p.ref and p.on_board}
    src_parts = []
    for s in r["sources"]:
        if str(s).startswith("block:"):
            blk = str(s).removeprefix("block:")
            src_parts += [p.ref for b in d.blocks if b.name == blk for p in b.parts if p.ref in parts]
            if r.get("area"):
                out.append(dict(kind="region", block=s, where=f"area:{r['area']}", level="required", **common))
        elif s in parts:
            src_parts.append(s)
            if r.get("area"):
                out.append(dict(kind="region", members=[s], where=f"area:{r['area']}", level="required", **common))
    fixed = (geometry or {}).get("fixed") or {}
    victims = [v for v in r["victims"] if v in parts]
    if r.get("victim_area"):
        free = [v for v in victims if v not in fixed]
        if free:
            out.append(dict(kind="region", members=free, where=f"area:{r['victim_area']}", level="required", **common))
    hot = r.get("hot") or [x for x in src_parts if parts[x].defn.category in HOT_CATEGORIES]
    rect = next((k["rect"] for k in (geometry or {}).get("keepouts") or [] if k.get("name") == r.get("area")), None)
    near = victims
    if rect and victims and all(v in fixed for v in victims):
        def dist(v):
            x, y = fixed[v]["x"], fixed[v]["y"]
            return math.hypot(max(rect[0] - x, 0, x - rect[2]), max(rect[1] - y, 0, y - rect[3]))
        dmin = min(dist(v) for v in victims)
        near = [v for v in victims if dist(v) <= dmin + 1.0]       # the row next to the hot area
    for h in hot:
        for v in near:
            out.append(dict(kind="far", a=h, b=v, strength=r.get("strength", "close"), level=r.get("level"), **common))
    return out


def haslam_check(doc):
    """haslam's own checks of the document, when haslam is importable; [] otherwise (the build says which). The
    relations and terms by haslam.intent.objective.load, the facts by haslam.intent.facts where that haslam has it."""
    try:
        from haslam.intent import objective as OB
    except Exception:
        return []
    try:
        from haslam.intent import facts as F
    except Exception:
        F = None
    try:
        OB.load(json.loads(json.dumps(doc)))
        if F is not None:
            F.check_facts(doc.get("facts") or {})
    except Exception as e:  # IntentError, FactsError
        return [f"haslam rejects the intent: {e}"]
    return []


def haslam_available():
    try:
        import haslam.intent.objective  # noqa: F401
        return True
    except Exception:
        return False
