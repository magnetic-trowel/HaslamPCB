# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The physics brief (Contract 2): what each part, net and structure is doing physically.

    from haslam.board.kicad_file import load
    from haslam.circuit.brief import build, write
    brief = build(load('board.kicad_pcb'))          # a JSON-ready dict
    write(board, 'brief.json')

    python -m haslam.circuit.brief BOARD.kicad_pcb [-o brief.json] [--no-sheets]

  prints the values the board does not state and the brief assumed from its parts (brief["assumptions"], with
  the facts key that states each; haslam.circuit.resolve): answer them in the board's facts and build again.

Shape (keys beyond these are additions the consumers ignore):
- `nets`: {name: {role, subrole, volts, confidence, evidence, ...}}; role is one of ground,
  rail, switch_node, clock, high_speed, analog, rf, reset, boot, signal, no_connect; `volts`
  is a float or null and `volts_belief` the full E5 Belief.
- `parts`: {footprint uuid: {ref, kind, subtype, role, external, P_W, confidence, evidence, ...}};
  `external` is 'cable', 'antenna', 'board' or null.
- `structures`: a list of dicts with `id`, `kind`, `confidence`, `evidence` and members by
  footprint uuid (`members_ref` maps them back to references for reading). Kinds:
  commutation_cell, decap, crystal, oscillator, connector_chain, victim, heat_source,
  thermal_victim, antenna. `budget` entries {quantity: {value, unit, class, basis}} appear only
  where the board states a budget-relevant fact; generic priors live in haslam.physics.priors.
- `assumptions`: every value a stage reads that the board and the facts do not state, estimated from the parts
  (haslam.circuit.resolve): subject, what, value, interval, source, basis and the facts key `fact` that states it.
  Every rail and every net a structure names as its rail carries `volts` (an assumed one also `volts_assumed`);
  every commutation cell's excite carries V, I, f_sw_Hz and t_sw_ns, every power path's V and I (assumed fields
  in `excite.assumed`).
- `diff_pairs` (with `kicad_pair` and a `rename_proposal` for names KiCad will not pair), `placement_order` (structure ids, physically decisive first), `summary`.

Inputs are only what the .kicad_pcb states (names, values, footprints, lib ids, pin functions
and types, fields, net classes, schematic sheet names); positions are never read.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path

from .evidence import ev, evidence_json
from .netlist import Netlist
from .roles import ZDIFF, ZDIFF_SRC, cells_inverting, infer_roles, part_number_text, stated_number
from .resolve import need
from .structures import EXTERNAL, find_structures

SCHEMA = 'haslam.brief/1'
REF_FIELDS = {'controller', 'inductor', 'ic', 'crystal', 'connector', 'part', 'shunt', 'amp', 'bootstrap_cap', 'series_r',
              'feedback_r', 'caps', 'hf_caps', 'bulk_caps', 'load_caps', 'load_caps_xin', 'load_caps_xout', 'protection', 'series', 'match', 'output_caps',
              'input_caps', 'filter', 'phase_shunts', 'top', 'bottom', 'feedforward_cap', 'high', 'low', 'rectifier', 'bond',
              'series_shunt', 'bootstrap_r', 'charge_pump_caps', 'caps_in', 'caps_out', 'in_high', 'in_low', 'out_high',
              'out_low'}
PAIR_FIELDS = {'loop', 'chain', 'feed', 'loads', 'ic_pins'}
GROUP_FIELDS = {'snubbers', 'stages'}   # lists of reference groups: [[r, c], ...], [[q1, q2], [q3, q4]]
KEYED_FIELDS = {'caps_p', 'caps_p_all'}
NESTED = {'switches', 'divider', 'pin_caps'}
STRUCT_ORDER = ('commutation_cells', 'power_paths', 'antennas', 'crystals', 'oscillators', 'decaps', 'rail_groups', 'victims', 'chains',
                'heat_sources', 'thermal_victims')


# ------------------------------------------------------------------------------- uuid rewriting
class _Ids:
    """Part key -> footprint uuid (the reference when a loader gives no uuid)."""

    def __init__(self, nl: Netlist):
        self.u = {ref: (p.uuid or ref) for ref, p in nl.parts.items()}

    def __call__(self, ref):
        return None if ref is None else self.u.get(ref, ref)


def _rewrite(d: dict, ids: _Ids) -> dict:
    out = {}
    for k, v in d.items():
        if k == 'evidence':
            out[k] = evidence_json(v)
        elif k == 'group' and isinstance(v, str):
            out[k] = ids.u.get(v, v)                 # a power path's mux IC by uuid; 'or:<rail>' stays as it is
        elif k in REF_FIELDS:
            out[k] = [ids(x) for x in v] if isinstance(v, list) else ids(v) if isinstance(v, str) else v
        elif k in PAIR_FIELDS:
            # [[ref, pin], ...]; a flat list of references (rail_group loads) is rewritten as such
            out[k] = [ids(x) if isinstance(x, str) else [ids(x[0])] + list(x[1:]) for x in v] if v else v
        elif k in GROUP_FIELDS:
            out[k] = [[ids(x) for x in grp] for grp in v] if v else v
        elif k in KEYED_FIELDS:
            out[k] = {ids(r): p for r, p in v.items()}
        elif k == "power_links":
            out[k] = {role: ids(value) if role in ("series","shunt") else value
                      for role,value in v.items()}
        elif k in NESTED and isinstance(v, list):          # power_path switches: a list of references
            out[k] = [ids(x) for x in v]
        elif k in NESTED and isinstance(v, dict):
            if k == 'pin_caps':
                out[k] = {pin: [ids(x) for x in refs] for pin, refs in v.items()}
            else:
                out[k] = {kk: (ids(vv) if kk in REF_FIELDS and isinstance(vv, str) else vv) for kk, vv in v.items()}
        else:
            out[k] = v
    return out


# ------------------------------------------------------------------------------- part roles from structures
def _structure_roles(st: dict) -> dict:
    """ref -> (role, structure id) for parts whose role a structure decides."""
    r = {}

    def put(ref, role, sid):
        if ref and ref not in r:
            r[ref] = (role, sid)
    for c in st['commutation_cells']:
        sid = c['id']
        caps = c.get('caps') or []
        if caps:
            put(caps[0], 'commutation_cap', sid)
            for x in caps[1:]:
                put(x, 'commutation_cap_bulk', sid)
        put(c.get('inductor'), 'power_inductor', sid)
        sw = c.get('switches') or {}
        if sw.get('high') and sw['high'] != c.get('controller'):
            put(sw['high'], 'high_side_switch', sid)
        if sw.get('low') and sw['low'] not in (c.get('controller'), sw.get('rectifier')):
            put(sw['low'], 'low_side_switch', sid)
        if sw.get('rectifier'):
            put(sw['rectifier'], 'freewheel_diode' if c['class'] == 'buck' else 'boost_rectifier', sid)
        put(c.get('bootstrap_cap'), 'bootstrap_cap', sid)
        put(c.get('bootstrap_r'), 'bootstrap_resistor', sid)
        for x in c.get('series_shunt') or []:
            put(x, 'shunt', sid)
        for x in c.get('charge_pump_caps') or []:
            put(x, 'charge_pump_cap', sid)
        for r_, c_ in c.get('snubbers') or []:
            put(r_, 'snubber_r', sid)
            put(c_, 'snubber_c', sid)
        for x in c.get('output_caps') or []:
            put(x, 'output_cap', sid)
        put(c.get('controller'), 'switching_regulator' if c['class'] in ('buck', 'boost') else 'bridge', sid)
        put(c.get('shunt'), 'shunt', sid)
    for pp in st.get('power_paths', []):
        for q in pp.get('switches') or []:
            put(q, 'power_switch', pp['id'])
    for x in st['crystals']:
        for cpr in x.get('load_caps') or []:
            put(cpr, 'crystal_load_cap', x['id'])
        for rr in x.get('series_r') or []:
            put(rr, 'crystal_series_r', x['id'])
        for rr in x.get('feedback_r') or []:
            put(rr, 'crystal_feedback_r', x['id'])
    for v in st['victims']:
        if v['class'] == 'feedback' or v.get('subclass') == 'divider':
            d = v.get('divider') or {}
            put(d.get('top'), 'divider_top', v['id'])
            put(d.get('bottom'), 'divider_bottom', v['id'])
            put(d.get('feedforward_cap'), 'feedforward_cap', v['id'])
        if v['class'] == 'sense':
            for f in v.get('filter') or []:
                put(f, 'sense_filter', v['id'])
    for d in st['decaps']:
        for cpr in d.get('hf_caps') or []:
            put(cpr, 'decoupling' if d['function'] in ('load', 'bypass', 'split_supply') else d['function'] + '_cap', d['id'])
        for cpr in d.get('bulk_caps') or []:
            put(cpr, 'bulk' if d['function'] in ('load', 'bypass') else d['function'] + '_cap', d['id'])
    for pp in st.get('power_paths', []):      # a capacitor a decap group holds keeps that role
        for x in pp.get('caps_in') or []:
            put(x, 'path_input_cap', pp['id'])
        for x in pp.get('caps_out') or []:
            put(x, 'path_output_cap', pp['id'])
    for c in st['chains']:
        for pr in c.get('protection') or []:
            put(pr, 'connector_protection', c['id'])
        for s in c.get('series') or []:
            put(s, 'connector_series', c['id'])
    for a in st['antennas']:
        for m in a.get('match') or []:
            put(m, 'rf_match', a['id'])
    return r


# ------------------------------------------------------------------------------- priorities
def _priority(s: dict) -> tuple[float, str]:
    k = s['kind']
    if k == 'commutation_cell':
        ex = s.get('excite') or {}
        p = abs(need(ex, 'V', s['id'])) * need(ex, 'I', s['id'])
        return 100 + 10 * math.log10(1 + p), f"{s['class']} hot loop, ~{p:.1f} W switched"
    if k == 'power_path':
        p = s.get('P_W') or 0.0
        return 60.0 + 10 * math.log10(1 + p), f"{s['class']} power path, ~{p:.2f} W in the pass element(s)"
    if k == 'antenna':
        return 85.0, 'antenna feed and keep-out'
    if k == 'crystal':
        f = s.get('f_Hz') or 0
        return 75.0 + (2 if f and f < 1e6 else 0), 'crystal loop (pF budget)'
    if k == 'victim':
        return {'sense': 70.0, 'feedback': 65.0, 'crystal': 60.0, 'reference': 45.0}.get(s['class'], 40.0), f"{s['class']} victim"
    if k == 'oscillator':
        return 60.0, 'clock source next to its load'
    if k == 'decap':
        n = len(s.get('power_pins') or [])
        base = 55.0 if s.get('function', 'load') != 'load' else 50.0
        return base + 5 * math.log10(1 + n), f"decoupling of {n} power pin(s)"
    if k == 'rail_group':
        n = len(s.get('loads') or [])
        return 48.0 + 2 * math.log10(1 + n), f"{n} identical loads: capacitors pair with the nearest load"
    if k == 'connector_chain':
        return (45.0 if s.get('protection') else 20.0), 'protection order at a cable' if s.get('protection') else 'cable pin'
    if k == 'heat_source':
        return 30.0 + 10 * min(3.0, s.get('P_W') or 0), 'heat source'
    if k == 'thermal_victim':
        return 25.0, 'thermal victim'
    return 10.0, k


# ------------------------------------------------------------------------------- build
def build(board, *, use_sheets: bool = True, facts=None, inverting: bool | None = None) -> dict:
    """The brief for a haslam.board Board (or any object with Contract 1 field names). inverting: recognise inverting
    buck-boost cells (None: HASLAM_CELLS_INVERTING, off by default; haslam.circuit.roles.cells_inverting).

    facts: the commander's operating facts (haslam.intent.facts), applied before priorities are set. None reads
    the board's own intent file (`<board>.haslam_intent.json` beside it) when there is one; False ignores it."""
    from haslam.intent import facts as F
    doc, origin = None, "intent"
    if facts is None:
        doc, path = F.for_board(getattr(board, 'path', None))
        facts, origin = F.facts_of(doc), (f"intent file {Path(path).name}" if path else "intent")
    # a part number the facts state tells what a part is, before the circuit is recognised from its parts
    with F.named(board, facts or None):
        b = _build(board, use_sheets=use_sheets, inverting=inverting)
    if facts is not False:
        if doc:
            # the intent's terms the placer prices with its own physics (haslam.intent.uses), and who reads the rest
            from haslam.intent import uses as IU
            b['intent_use'] = IU.table(doc, IU.placer_budgets(b, doc))
        if facts:
            F.apply(b, F.facts_of(facts), origin=origin)
            b['summary']['rails'] = {n: d.get('volts') for n, d in b['nets'].items() if d.get('role') == 'rail'}
    # every value a stage reads, resolved once; what the board does not state is assumed from its parts and listed
    # (brief['assumptions'], the commander's questions before a run)
    from .resolve import resolve
    resolve(b)
    _order(b)
    return b


def _order(b):
    """Each structure's priority and the placement order (physically decisive first), from resolved values."""
    for s in b['structures']:
        s['priority'] = round(_priority(s)[0], 2)
    order = sorted(b['structures'], key=lambda s: (-s['priority'], s['id']))
    b['placement_order'] = [{'id': s['id'], 'priority': s['priority'], 'confidence': s['confidence']} for s in order
                            if s['kind'] not in ('thermal_victim',)]


def _build(board, *, use_sheets: bool = True, inverting: bool | None = None) -> dict:
    t0 = time.perf_counter()
    if inverting is None:
        inverting = cells_inverting(False)
    nl = Netlist.from_board(board)
    if not use_sheets:
        for p in nl.parts.values():
            p.sheet = None
    roles = infer_roles(nl, inverting=inverting)
    st = find_structures(nl, roles)
    ids = _Ids(nl)        # part key -> footprint uuid, for every part reference the brief emits
    sroles = _structure_roles(st)
    for ref, (role, sid) in list(sroles.items()):
        # an MCU or SoC that runs an internal SMPS keeps its own role
        if role == 'switching_regulator' and roles.parts[ref].subtype not in ('regulator_switching', 'regulator_module', 'pmic', 'charger', None):
            del sroles[ref]
    member_of = {}
    for key in STRUCT_ORDER:
        for s in st[key]:
            for ref in _refs_in(s):
                member_of.setdefault(ref, []).append(s['id'])
    # ---- nets (a victim structure makes a signal net analog-sensitive)
    for v in st['victims']:
        for n in v.get('nets', []):
            nr = roles.nets.get(n)
            # an analog victim outranks a fast edge found by haslam.circuit.edges (it was a plain signal before that)
            if nr is not None and (nr.role == 'signal' or nr.subrole == 'fast_edge'):
                nr.role, nr.subrole = 'analog', v.get('subclass') or v['class']
                nr.confidence = max(nr.confidence, v['confidence'])
                nr.evidence = list(nr.evidence) + [e for e in v['evidence'] if e.weight > 0][:2]
    # ---- a converter's input and output carry supply current whatever their names and pins say (a charger's input
    # behind its blocking FET has only FETs and capacitors on it): rails, so that they get a voltage, a feed and copper
    for c in st['commutation_cells']:
        if c['class'] not in ('buck', 'boost', 'inverting') or c.get('topology') == 'floating_buck':
            continue            # (a floating buck's output pair has no level against ground: no rail)
        for n, what in ((c.get('vin'), 'input'), (c.get('vout'), 'output'), (c.get('rail'), 'bus')):
            nr = roles.nets.get(n)
            if nr is not None and nr.role in ('signal', 'unknown') and n not in roles.rails:
                nr.role, nr.subrole = 'rail', None
                nr.confidence = max(nr.confidence, c['confidence'])
                nr.evidence = [e for e in nr.evidence if e.weight > 0] + [ev('topology', f"{what} of {c['id']}", 3.0)]
                roles.rails[n] = nr
    nets = {}
    for name, nr in sorted(roles.nets.items()):
        vb = nr.attrs.get('volts')
        d = {'role': nr.role, 'subrole': nr.subrole, 'volts': vb.get('value') if vb else None,
             'confidence': round(nr.confidence, 3), 'evidence': evidence_json(nr.evidence, 6)}
        if vb:
            d['volts_belief'] = vb
        for k in ('interface', 'speed', 'speed_source', 'pair', 'edge'):
            if nr.attrs.get(k):
                d[k] = nr.attrs[k]
        src = nr.attrs.get('source')
        if isinstance(src, str):          # a clock's source part (crystal or oscillator)
            src = {'kind': 'part', 'ref': src}
        if src:
            # parts by footprint uuid ('part'), with the reference beside it for reading
            d['source'] = {k: v for k, v in src.items() if k != 'ref'}
            if src.get('ref') in nl.parts:
                d['source'].update(part=ids(src['ref']), ref=nl.parts[src['ref']].refdes)
            if src.get('path'):
                d['source'].update(path=[ids(x) for x in src['path']], path_ref=[nl.parts[x].refdes for x in src['path']])
        if nr.tags:
            d['tags'] = nr.tags
        if nr.role == 'switch_node':
            sw = {}
            refs = []
            for k, v in nr.attrs.items():
                if k in ('inductors', 'high', 'low', 'ic') or (k == 'via' and isinstance(v, str) and v in nl.parts):
                    xs = v if isinstance(v, list) else [v]
                    refs += [x for x in xs if isinstance(x, str) and x in nl.parts]
                    sw[k] = [ids(x) for x in v] if isinstance(v, list) else ids(v) if isinstance(v, str) else v
                elif k in ('kind', 'via', 'of'):
                    sw[k] = v      # 'via' names a part (a phase shunt) by uuid above; 'of' is a net
            if refs:
                sw['members_ref'] = {ids(r): nl.parts[r].refdes for r in refs}
            d['switch'] = sw
        cls = nl.netclass(name)
        if cls:
            d['netclass'] = cls
        nets[name] = d
    # ---- parts
    parts = {}
    for ref, pr in nl.parts.items():
        r = roles.parts[ref]
        role, sid = sroles.get(ref, (r.role, None))
        ext = None
        if r.kind == 'connector':
            ext = EXTERNAL.get(r.subtype, 'cable')
        elif r.kind == 'antenna':
            ext = 'antenna'
        d = {'ref': pr.refdes, 'kind': r.kind, 'subtype': r.subtype, 'role': role, 'external': ext,
             'P_W': (st['P_W'][ref][0] if ref in st['P_W'] else None),
             'confidence': round(r.confidence if sid is None else max(r.confidence, min(r.kind_confidence, 0.9)), 3),
             'kind_confidence': round(r.kind_confidence, 3),
             'evidence': evidence_json(r.evidence, 6), 'value': pr.value, 'lib_id': pr.lib_id}
        if ref in st['heat_models']:
            # the law and inputs of its loss (P_W), which haslam.intent.facts.apply re-sizes from stated facts
            d['P_W_model'] = dict(st['heat_models'][ref])
        # the words the part is looked up by where its fields say more than its value and footprint (haslam.intent.facts.part_text, part_name)
        d.update({k: v for k, v, plain in (('text', pr.text().strip(), f"{pr.value} {pr.lib_id}".strip()),
                                           ('numbers', part_number_text(pr), pr.value)) if v != plain})
        if stated_number(pr):
            d['mpn'] = stated_number(pr)          # haslam.intent.facts.part_number: the words above have it already
        if r.told:
            d['told'] = r.told
        if r.attrs:
            d['attrs'] = {k: v for k, v in r.attrs.items() if v is not None}
        if member_of.get(ref):
            d['structures'] = member_of[ref]
        if pr.dnp:
            d['dnp'] = True
        if r.kind == 'mounting_hole' and any(p.net in roles.grounds for p in pr.pins):
            d['world'] = 'chassis_bond'
        parts[ids(ref)] = d
    # ---- structures
    structures = []
    for key in STRUCT_ORDER:
        for s in st[key]:
            refs = _refs_in(s)
            out = _rewrite(s, ids)
            out['members_ref'] = {ids.u.get(r, r): r.split('#')[0] for r in refs}
            structures.append(out)
    # ---- diff pairs
    pairs = []
    for dp in roles.pairs:
        d = {'p': dp.p, 'n': dp.n, 'interface': dp.interface, 'speed': dp.speed, 'confidence': round(dp.confidence, 3),
             'evidence': evidence_json(dp.evidence, 6), 'kicad_pair': dp.kicad_pair, 'rename_proposal': dp.rename}
        if dp.interface in ZDIFF:
            z, lo, hi = ZDIFF[dp.interface]
            d['budget'] = {'Zdiff': {'value': z, 'unit': 'ohm', 'class': 'E5', 'basis': ZDIFF_SRC[dp.interface],
                                     'interval': [round(lo, 1), round(hi, 1)]}}
        pairs.append(d)
    # ---- summary
    kinds = {}
    for s in structures:
        kinds[s['kind']] = kinds.get(s['kind'], 0) + 1
    by_kind = {}
    for r in roles.parts.values():
        by_kind[r.kind] = by_kind.get(r.kind, 0) + 1
    summary = {
        'parts': len(nl.parts), 'nets': len(nl.nets), 'structures': kinds, 'parts_by_kind': by_kind,
        'unknown_parts': sorted(nl.parts[r].refdes for r, x in roles.parts.items() if x.kind == 'unknown'),
        'low_confidence_parts': sorted(nl.parts[r].refdes for r, x in roles.parts.items() if x.kind != 'unknown' and x.kind_confidence < 0.6),
        'low_confidence_structures': [s['id'] for s in structures if s['confidence'] < 0.5],
        'grounds': roles.grounds, 'rails': {n: (roles.rails[n].attrs.get('volts') or {}).get('value') for n in roles.rails},
        'switch_nodes': sorted(roles.switch_nodes), 'sheets_used': use_sheets and any(p.sheet for p in nl.parts.values()),
        'power_pins_without_caps': [{'ic': nl.parts[u['ic']].refdes, 'rail': u['rail'], 'pins': u['pins']} for u in st['uncovered']],
        'caps_over_rating': caps_over_rating(nl, roles, ids),
        'ambiguous_values': ambiguous_values(nl, roles, ids),
        'converters_without_cell': [dict(u, ic=nl.parts[u['ic']].refdes, ic_value=nl.parts[u['ic']].value,
                                         inductors=[nl.parts[x].refdes for x in u['inductors']])
                                    for u in st.get('converters_without_cell') or []],
        'cells_not_priced': st.get('cells_not_priced') or [],
        'runtime_s': round(time.perf_counter() - t0, 3),
    }
    out = {'schema': SCHEMA, 'board': {'path': str(getattr(board, 'path', '') or ''), 'footprints': len(nl.parts),
                                       'nets': len(nl.nets)},
           'generator': {'module': 'haslam.circuit', 'inputs': 'names, values, footprints, lib ids, pin functions and types, '
                                                            'fields, net classes, zones (net only), schematic sheet names; no positions'},
           'nets': nets, 'parts': parts, 'structures': structures, 'diff_pairs': pairs,
           'summary': summary}
    # the board's own intent file (<stem>.haslam_intent.json beside it): its placement relations, which every
    # placer stage compiles (haslam.place.relations.from_brief); a brief without them has no such key
    from haslam.intent.relations import for_brief
    rel = for_brief(getattr(board, 'path', None))
    if rel:
        out['relations'] = rel
    return out


# the rail-voltage sources _rail_voltage reads that are an assumption, not a statement of the board
_LOW_VOLTS = ('assumed', 'estimate', 'unknown')


def caps_over_rating(nl, roles, ids) -> list:
    """Capacitors between a rail and a ground whose stated voltage rating (the 'Voltage' field, else
    the value: '10uF 25V') is below the rail's nominal voltage: the part fails in use (an MLCC
    cracks or shorts, an electrolytic vents). One row per part with the rating, the rail voltage
    and where that voltage comes from; `confident` is False when the voltage is only inferred
    (an assumed cell, conflicting sources, a weakly classified rail), for haslam.board_hazards'
    capacitor_over_voltage (block, or warn when not confident). Parts without a stated rating
    are not judged."""
    from . import values as V
    out = []
    for net, caps in sorted(roles.caps_to.items()):
        nr = roles.nets.get(net)
        vb = (nr.attrs.get('volts') if nr is not None else None) or {}
        v = vb.get('value')
        if v is None:
            continue
        for cref, gnd in caps:
            part = nl.parts[cref]
            fld = part.fields.get('Voltage') or ''
            rated = V.rated_voltage(fld) or V.rated_voltage(part.value)
            if not rated or rated + 1e-9 >= abs(v):
                continue
            src = str(vb.get('relative_to') or '')
            lineage = [str(x) for x in vb.get('lineage') or []]
            doubts = [x for x in lineage if x.startswith('conflict')]
            if any(w in src for w in _LOW_VOLTS):
                doubts.append(f"rail voltage {src}")
            if nr.confidence < 0.6:
                doubts.append(f"rail role confidence {nr.confidence:.2f}")
            out.append({'ref': part.refdes, 'part': ids(cref), 'value': part.value, 'rated_V': rated,
                        'rated_source': "field 'Voltage'" if V.rated_voltage(fld) else 'value',
                        'rail': net, 'ground': gnd, 'rail_V': v, 'rail_V_source': src,
                        'rail_V_interval': vb.get('interval'), 'confident': not doubts, 'doubts': doubts})
    return out


_VALUE_KINDS = {'capacitor': ('capacitance', 'rated_voltage'), 'resistor': ('resistance',), 'inductor': ('inductance',),
                'ferrite': ('inductance',), 'crystal': ('frequency',), 'oscillator': ('frequency',),
                'resonator': ('frequency',)}


def ambiguous_values(nl, roles, ids) -> list:
    """Parts whose value the parser had to guess (haslam.circuit.values.ambiguity): a digit group the text does
    not settle ('4,700pF' is 4.7 nF with a thousands comma, 4.7 pF with a decimal comma; '1.000k' 1 k or 1 M),
    or a bare number read by the part's convention ('100' on a capacitor: 100 pF, or 100 uF). What the text or
    the part makes obvious ('32,768kHz', '12' on a crystal, '100' on a resistor) is not listed. One row per part
    and quantity with the reading taken, why, and the other reading, for haslam.board_hazards' value_guessed."""
    from . import values as V
    out = []
    for ref, part in sorted(nl.parts.items()):
        pr = roles.parts.get(ref)
        for kind in _VALUE_KINDS.get(getattr(pr, 'kind', None), ()):
            texts = [('value', part.value)]
            if kind == 'rated_voltage':
                texts.insert(0, ("field 'Voltage'", str(part.fields.get('Voltage') or '')))
            for where, text in texts:
                a = V.ambiguity(text, kind)
                if a:
                    out.append({'ref': part.refdes, 'part': ids(ref), 'value': text, 'where': where, 'quantity': kind,
                                'what': a['what'], 'group': a['text'], 'taken': a['taken'], 'why': a['why'],
                                'other': a['other'], 'other_why': a['other_why'], 'unit': a['unit']})
                    break
    return out


def _refs_in(s: dict) -> list:
    out = []

    def add(x):
        if isinstance(x, str) and x and x not in out:
            out.append(x)
    for k, v in s.items():
        if k in REF_FIELDS:
            for x in (v if isinstance(v, list) else [v]):
                add(x)
        elif k in PAIR_FIELDS and v:
            for x in v:
                add(x if isinstance(x, str) else x[0])
        elif k in NESTED and isinstance(v, list):
            for x in v:
                add(x)
        elif k in GROUP_FIELDS and v:
            for grp in v:
                for x in grp:
                    add(x)
        elif k in NESTED and isinstance(v, dict):
            if k == 'pin_caps':
                for refs in v.values():
                    for x in refs:
                        add(x)
            else:
                for kk, vv in v.items():
                    if kk in REF_FIELDS:
                        add(vv)
    return out


def write(board, path, **kw) -> dict:
    brief = build(board, **kw)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(brief, f, indent=1, default=_json_default)
    return brief


def _json_default(o):
    if isinstance(o, float) and not math.isfinite(o):
        return None
    if isinstance(o, (set, frozenset, tuple)):
        return list(o)
    return str(o)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('board')
    ap.add_argument('-o', '--out', default=None)
    ap.add_argument('--no-sheets', action='store_true', help='ignore schematic sheet names (ablation)')
    a = ap.parse_args(argv)
    from haslam.board.kicad_file import load
    b = load(a.board)
    brief = build(b, use_sheets=not a.no_sheets)
    txt = json.dumps(brief, indent=1, default=_json_default)
    if a.out:
        open(a.out, 'w', encoding='utf-8').write(txt)
        s = brief['summary']
        print(f"{a.out}: {s['parts']} parts, {sum(s['structures'].values())} structures {s['structures']}, {s['runtime_s']} s")
    else:
        sys.stdout.write(txt + '\n')
    # the values the board does not state, assumed from its parts: the commander's questions before a run
    from .resolve import questions_text
    q = questions_text(brief)
    if q:
        print(q, file=sys.stderr if not a.out else sys.stdout)
    return 0


if __name__ == '__main__':
    sys.exit(main())
