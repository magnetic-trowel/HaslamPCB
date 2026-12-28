# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The commander's facts about a board, kept beside it and applied to its brief.

A board's intent (haslam.intent/1, docs/topics/architecture/intent-driven-objectives.md) may live beside the
board as `<stem>.haslam_intent.json`, a project file like the .kicad_pro and .kicad_dru: every copy of the
project carries it (INTENT_EXT is in haslam.board.project.PROJECT_EXTS) and the step cache keys on it. Its
`facts` are the operating conditions the board itself does not say:

    "facts": {
      "nets":  {"SYS": {"V_V": 13.5, "range_V": [12.0, 15.0], "source": "U101", "from": "PV_IN",
                        "kind": "switching", "eta": [0.85, 0.95], "why": "..."}},
      "parts": {"U101": {"f_sw_Hz": 1.2e6, "v_sw_max_V": 27.5, "theta_jb_C_W": 40, "why": "..."}},
      "cells": {"cell:buck:U101": {"V_V": [5, 25], "I_A": [0.02, 0.85], "t_i_s": [1e-9, 5e-9]}},
      "requirements": {"thermal": {"T_amb_C": [-20, 60]}}
    }

A value is a number, [lo, hi] (typical: their geometric mean) or [lo, typ, hi], read by `interval` (every reader
of the facts goes through it). `apply(brief, facts)` writes them into the brief (haslam.brief/1) before any
consumer reads it, so the placer's physics terms, the joint loop's recheck, the functional evaluator, the
router and the default testbench all start from the same operating points:

- nets.<net>.V_V: the net's volts (role 'rail' when it names a source), with a belief carrying range_V;
- cells.<id> and parts.<controller>: a commutation cell's excite (V, I, f_sw_Hz, t_sw_ns, V_abs); a part's
  facts apply to every cell it controls, a cell's own facts win;
- For a floating buck V_out_V is the voltage across vout and output_return. A net voltage cannot replace it.
- cells.<id>.{I_out_A, V_in_V, V_out_V, eta, I_switch_A}: a converter's operating point (the facts compiler's
  output); the cell's excite I is its commutated current by topology (haslam.physics.converter.from_intent, as the
  evaluator reads it), unless the cell states I_A;
- deprecated spellings (DEPRECATED_CELL_KEYS) are read as their replacements by `facts_of` and said in
  brief["facts"]["deprecated"]; none is dropped;
- what matches nothing on the board, or contradicts another statement, comes back in brief["facts"]["unmatched"]
  (errors as results), and
  every value the brief replaced is listed with what it was.

haslam.excite reads the same facts through `facts_of` (its ledger cites them as source "intent").
"""
from __future__ import annotations

import json
import math
import re
from contextlib import contextmanager
from pathlib import Path

from haslam.circuit import cellid

INTENT_EXT = ".haslam_intent.json"
SCHEMA = "haslam.intent/1"
# t_r_s: the net's fastest edge (10-90 %, s), as its driver's datasheet or IBIS model gives it; it replaces the driver-family
# default of haslam.circuit.edges in the brief's nets.<net>.edge (the return-path critic, haslam.physics.return_path)
NET_KEYS = ("V_V", "range_V", "source", "from", "kind", "eta", "I_A", "t_r_s", "why")
# a cell's converter operating point, as the facts compiler (tools/research/physics/intent_from_spec.py) writes it
# and haslam.physics.converter.from_intent reads it: I_out_A at V_in_V -> V_out_V and eta gives the commutated
# current by the cell's topology; I_switch_A, stated, overrides (docs/topics/physics/converter-currents.md)
CELL_OPERATING_KEYS = ("I_out_A", "V_in_V", "V_out_V", "eta", "I_switch_A")
CELL_KEYS = ("V_V", "I_A", "f_sw_Hz", "t_i_s", "v_sw_max_V", "vin", "vout") + CELL_OPERATING_KEYS + ("why",)
CELL_VALUE_KEYS = tuple(k for k in CELL_KEYS if k not in ("vin", "vout", "why"))
# old spellings stored facts sets still carry, read as their replacement (never dropped): cells.<id>.V_max_V was
# the switch rating on branch dc-signed (ec386372; intent-inv/compiled-39e63fb, rf-ab-operating-7f6a8af74b6c)
DEPRECATED_CELL_KEYS = {"V_max_V": "v_sw_max_V"}
# a controller's facts that are its cells' too. Not I_A: parts.<ref>.I_A is the part's own supply draw
# (haslam.excite.dc's load current, the operating facts' "load current"), not the current its cells commutate
PART_CELL_KEYS = ("f_sw_Hz", "t_i_s", "v_sw_max_V")
# a part's transient core source (haslam.excite.params.generic, sources.add_all): core false (none: a passive
# switch), else its current step on each supply rail, the step's edge and its repetition
# (docs/topics/workflow/intent-file-fields.md#a4b-core-sources-partsrefcore)
PART_CORE_KEYS = ("core", "core_I_A", "core_t_s", "core_f_Hz")
# a part's current per rail, {rail net: value} (haslam.excite.dc, heat): a connector's exports to a board that
# draws its rails unequally; the rails it does not name share parts.<ref>.I_A / I_sustained_A by supply pads
PART_BY_RAIL_KEYS = ("I_A_by_rail", "I_sustained_A_by_rail")
SECTIONS = ("nets", "parts", "cells", "requirements")      # what apply() writes into the brief
# requirements that are limits: one number each (haslam.excite.dc, haslam.route.critical, haslam.intent.advise)
REQUIREMENT_LIMITS = ("dT_max_K", "drop_share", "copper_loss_share", "quiescent_max_A")
# sections other readers own, left to them here: the schematic's pin facts (haslam.board.pinfacts), the radios
# (haslam.excite.observe, sources) and the compiler's citations. The physics set's operating facts carry them
# all (intent-213/compiled-*), and refusing them failed every evaluation of those boards
OTHER_SECTIONS = ("pins", "radios", "provenance")


class FactsError(ValueError):
    pass


def sidecar(board_path):
    """The intent file beside a board (it need not exist)."""
    return Path(board_path).with_suffix(INTENT_EXT)


def load_doc(path):
    """The haslam.intent/1 document at `path` (checked by haslam.intent.objective.load), or None if absent."""
    p = Path(path)
    if not p.exists():
        return None
    from .objective import load
    # a bad relation drops only itself (listed in doc["relations_dropped"]); the facts and terms stay
    doc = load(json.loads(p.read_text()), bad_relations="drop")
    check_facts(doc.get("facts") or {})
    return doc


def for_board(board_path):
    """(doc, path) of the board's own intent file, or (None, None)."""
    if not board_path:
        return None, None
    p = sidecar(board_path)
    doc = load_doc(p)
    return (doc, p) if doc is not None else (None, None)


def fact_field(subject, name):
    """The fact that states an assumed value (the evaluation's ledger: subject, name), "facts....", or None
    where no fact does. A core's keys are its own (PART_CORE_KEYS): parts.<ref>.I_A is the part's supply draw."""
    head, _, rest = subject.partition(":")
    if subject == "heat":
        return {"T_amb_C": "facts.requirements.thermal.T_amb_C", "h_W_m2K": "facts.requirements.thermal.airflow_h_W_m2K"}.get(name)
    if head == "cell":
        return f"facts.cells.{rest if rest.startswith('cell:') else subject}.{name}" if name in CELL_VALUE_KEYS else None
    if head == "core":
        key = {"I_A": "core_I_A", "t_i_s": "core_t_s", "f_sw_Hz": "core_f_Hz"}.get(name)
        return key and f"facts.parts.{rest.partition(':')[0]}.{key}"
    if head == "dc" and "@" in rest and name == "I_A":
        return f"facts.parts.{rest.partition('@')[0]}.I_A"
    if head == "heat" and name in ("R_jp", "R_on_tc_per_K"):
        return f"facts.parts.{rest}.{'theta_jc_bot_C_W' if name == 'R_jp' else name}"
    return None


# what the facts say a part is, written into the board's part fields: the part number where the board's own would stand, a part's own value
# under this prefix (no board file has such a field)
NAMING = ("mpn", "DCR_ohm", "rated_A", "technology")
NAMED = "facts.parts."


TECHNOLOGIES = ("electrolytic", "polymer", "hybrid")
OWN_TEXT = "the board's own text"


def _own_kind(text, said, at):
    """(what the part's record or the board's own text says of an inductor's core or a MOSFET's semiconductor (haslam.parts.generic.KINDS), of which
    `said` is stated, or None; the same with where it says so)."""
    from haslam.excite.generics import FET_RX
    from haslam.parts import generic as G
    kind = "mosfet" if said in G.KINDS["mosfet"] else "inductor"
    hit = G.named(kind, text)
    of, fet = hit[0]["same"] if hit else "", FET_RX.search(text)
    if kind == "mosfet":
        if said != "silicon" and (of == "P-channel" or not hit and fet and fet[1].upper() == "P"):
            raise FactsError(f"{at}.technology is {said!r}, and {'record ' + hit[1]['mpn'] if hit else OWN_TEXT} says a P-channel MOSFET, "
                             f"which is silicon: it does not fit this part")
        if not hit and not fet:
            raise FactsError(f"{at}.technology is {said!r}, and the board's own text does not call it an N- or P-channel MOSFET: give the part number of a record ({at}.mpn)")
        of = of and (of.partition(" ")[2] or "silicon")
    if of:
        return of, f"{of} (record {hit[1]['mpn']})"
    return (G.core_of(text) if kind == "inductor" else G.stated_semiconductor(text),) * 2


def part_words(fp, d):
    """(the words that say a part's stated rating and technology (`d`: its facts) where its own text would, what the board's own text says against
    them). A stated technology holds over the board's text, which is a word in a field; the contradiction is told. A rating in the text is the
    designer's own figure: another one is a FactsError, and so is a technology that parts of this kind do not have."""
    from haslam.circuit import capacitors, values
    from haslam.excite.generics import amps
    from haslam.parts.generic import KINDS
    text, at, out, against = values.part_text(fp.value, fp.lib_id, fp.fields), f"facts.parts.{fp.ref}", [], ""
    if d.get("rated_A") is not None:
        A, on = interval(d["rated_A"], f"{at}.rated_A")[0], amps(text)
        if on and abs(on / A - 1) > .01:
            raise FactsError(f"{at}.rated_A is {A:g} A and the board's own text says {on:g} A; correct one of them, or give the part number ({at}.mpn)")
        out += [] if on else [f"{A:g} A" if A >= 1 else f"{A * 1e3:g} mA"]
    if d.get("technology") is not None:
        said, kinds = d["technology"], [k for ks in KINDS.values() for k in ks]
        if said not in (*TECHNOLOGIES, *kinds):
            raise FactsError(f"{at}.technology: {said!r} is none of {', '.join(TECHNOLOGIES)} (a polarized capacitor), {', '.join(kinds)}")
        if said in kinds:
            was, why = _own_kind(text, said, at)
        else:
            is_a = capacitors.of(text, fp.lib_id)
            was, why = (is_a.tech, f"{is_a.tech} ({is_a.why})") if is_a.level in ("number", "word") else (None, "")
            if was and not is_a.polarized:
                raise FactsError(f"{at}.technology is {said!r}, one of a polarized capacitor, and the board's own text says {why}: it does not fit this part")
            said = capacitors.STATED + said
        if was and was not in (d["technology"], *(f"{metal} {d['technology']}" for metal in ("aluminium", "tantalum"))) and (was, d["technology"]) != ("tantalum", "electrolytic"):
            against = f"{at}.technology is {d['technology']!r} and {'the part number' if '(record ' in why else OWN_TEXT} says {why}: "
            against += ("the record is taken; correct the fact, or the part number (%s.mpn)" if "(record " in why else "the fact is taken; its part number (%s.mpn) would settle it") % at
        out.append(said)
    return " ".join(out), against


def _check_naming(ref, d):
    if "DCR_ohm" in d and not interval(d["DCR_ohm"], f"facts.parts.{ref}.DCR_ohm")[1] > 0:
        raise FactsError(f"facts.parts.{ref}.DCR_ohm: a winding's resistance is above 0 ohm, not {d['DCR_ohm']!r}")


def check_fit(ref, kind, fields):
    """FactsError where a stated technology is none that a part of this kind (the brief's) can have. The circuit asks it, which knows the kind."""
    from haslam.parts.generic import KINDS
    said = (fields or {}).get(NAMED + "technology")
    of = {k: what for ks, what in ((TECHNOLOGIES, "capacitor"), (KINDS["inductor"], "inductor"), (KINDS["mosfet"], "transistor")) for k in ks}.get(said)
    if said and kind != of:
        raise FactsError(f"facts.parts.{ref}.technology is {said!r}, which a{'n' if of == 'inductor' else ''} {of} can be, and the board has {ref} as {kind}")


def part_text(p, facts=None):
    """The words a part of a brief is looked up by: its value and footprint with its part-number and description fields, as the circuit joins
    them (haslam.circuit.values.part_text; the brief's `text` where the fields say something). A part number that the facts give
    (`facts`, or the brief's own, which `apply` wrote) stands in place of every one the board names (haslam.parts.identity)."""
    from haslam.parts import identity
    own, number = p.get("text") or " ".join(str(w) for w in (p.get("value"), p.get("lib_id")) if w), part_number(p, facts)
    if not number or p.get("mpn") == number and identity.holds(number, own):       # (built with the number: the words have it already)
        return own
    number, lib = str(number), str(p.get("lib_id") or "")
    before, _, after = own.partition(lib) if lib else (own, "", "")
    words = [identity.restate(number, before)[0].strip(), identity.footprint(number, lib), identity.without(number, after)[0].strip()]
    return " ".join(filter(None, (*words, "" if identity.holds(number, " ".join(words)) else number)))


def part_name(p, facts=None):
    """The text that decides which part it is (haslam.excite.beliefs.part_words): the part number the facts give, else the
    board's value with its part-number fields."""
    return str(part_number(p, facts) or p.get("numbers") or p.get("value") or "")


def part_number(p, facts=None):
    """The part number the facts state for a part of a brief, where it is another part than the board's own (identity.own); or None."""
    from haslam.parts import identity
    d = ((facts or {}).get("parts") or {}).get(p.get("ref"))
    said = d.get("mpn") if isinstance(d, dict) else None
    if said is None or p.get("mpn") == str(said):
        return p.get("mpn")
    whole = " " in str(said) and identity.holds(str(said), p.get("numbers") or "")          # `numbers` joins the fields: a number of several words in one
    return None if not p.get("mpn") and (whole or identity.own(said, p.get("value"), [p.get("numbers")], p.get("lib_id"))) else str(said)


@contextmanager
def named(board, facts):
    """The board with the part numbers the facts state (as name_parts writes them) while a brief is built from it; its own value and fields
    again afterwards."""
    parts, before = facts_of(facts).get("parts") or {}, []
    for fp in getattr(board, "footprints", None) or []:
        if number := (parts.get(fp.ref) or {}).get("mpn"):
            before.append((fp, dict(vars(fp))))
            _state(fp, number)
    try:
        yield board
    finally:
        for fp, was in before:
            vars(fp).clear()
            vars(fp).update(was)


def own_facts(board):
    """The facts of the board's own intent file, {} without one: what a reader that is given no facts goes by, as haslam.circuit.brief.build does."""
    return facts_of(for_board(getattr(board, "path", None))[0])


def _state(fp, number):
    """Write a stated part number into a footprint, from what its file says whatever was stated before; the part numbers that went, or None where
    the number is the board's own (identity.own), which changes nothing."""
    from haslam.circuit.values import NUMBER_FIELDS
    from haslam.parts import identity
    said = (fp.fields or {}).get(NAMED + "mpn")
    if said == str(number):
        return ()
    value, fields = filed = getattr(fp, "board_says", (fp.value, fp.fields))
    if said:
        fp.value, fp.fields = filed
    if identity.own(number, value, [str((fields or {}).get(k) or "") for k in NUMBER_FIELDS], fp.lib_id):
        return None
    fp.board_says, fp.value, fp.fields = filed, *filed
    fp.value, fp.fields, gone = restated(fp, number)
    return gone


def restated(fp, number):
    """(value, fields, the part numbers that went) of a footprint which the facts say is part `number`: that number in place of every other one, so that
    each reader of the board's text, of records and of name patterns alike, sees one part. What the board says of ratings, value and kind stays."""
    from haslam.circuit.values import NUMBER_FIELDS
    from haslam.parts import identity
    number = str(number)
    value, gone = identity.restate(number, fp.value)
    value = identity.values_kept(value, fp.value, gone)
    fields, described = {}, []
    for k, v in (fp.fields or {}).items():
        if k in NUMBER_FIELDS:                                            # nothing but a part number, or a description (1000uF 6.3V SMD electrolytic)
            if any(identity.SAID.fullmatch(w) for w in str(v or "").split()):
                described.append(identity.without(number, str(v))[0])
            gone += (str(v),) if v and str(v) != number else ()
        elif k in ("Description", "description", "Comment", "Val"):
            fields[k], more = identity.without(number, str(v or ""))
            gone += more
        else:
            fields[k] = v
    if described:
        fields["Description"] = " ".join(filter(None, (fields.get("Description"), *described)))
    return value, {**fields, "MPN": number, NAMED + "mpn": number}, tuple(dict.fromkeys(gone))        # NAMED: haslam.circuit.roles.stated_number


def _unrecorded(ref, number, gone):
    from haslam.parts import identity
    if identity.recorded(number):
        return []
    had = [w for w in gone if identity.recorded(w)]
    return [f"facts.parts.{ref}.mpn is {number}, of which the library has no record" + (
        f": nothing that the library knows of {' or '.join(had)}, which the board names, is taken for it" if had else "")]


def name_parts(board, facts):
    """Write what the facts say a part is into its board fields before the circuit is built, which reads them first (haslam.excite.models):
    parts.<ref>.mpn (its part number), DCR_ohm (an inductor's winding), rated_A (its current rating) and technology (a polarized
    capacitor's TECHNOLOGIES; an inductor's core or a MOSFET's semiconductor, haslam.parts.generic.KINDS). The circuit then takes that part's record or that resistance, or estimates from that rating or technology, in
    place of what it would assume. A part number stands in place of the board's in its value too (`restated`), unless it is the board's own, and one that the library has no
    record of is told: nothing it knows of the board's part holds for another. Returns what was applied, {ref: {fact: value}}: an evaluation
    records it (`named_parts`) and `board_of` applies it again. Values of an earlier call go."""
    parts = facts_of(facts).get("parts") or {}
    done = {}
    for fp in board.footprints:
        if hasattr(fp, "board_says"):
            fp.value, fp.fields = fp.__dict__.pop("board_says")
        d = {k: parts[fp.ref][k] for k in NAMING if parts[fp.ref].get(k) is not None} if fp.ref in parts else {}
        if d:
            _check_naming(fp.ref, d)
            as_filed, notes = (fp.value, fp.fields), []
            if "mpn" in d and (gone := _state(fp, str(d["mpn"]))) is not None:
                notes += _unrecorded(fp.ref, str(d["mpn"]), gone)
            try:
                words, against = part_words(fp, d)
            except FactsError:
                fp.value, fp.fields = as_filed
                fp.__dict__.pop("board_says", None)
                raise
            fp.board_says, against = as_filed, "; ".join(filter(None, (*notes, against)))             # as the file has them, for the next call
            fp.fields = dict(fp.fields or {}, **{NAMED + k: d[k] for k in ("DCR_ohm", "technology") if k in d}, **({NAMED + "against": against} if against else {}))
            if words:
                fp.fields["Comment"] = f"{fp.fields.get('Comment') or ''} {words}".strip()
            done[fp.ref] = d
    return done


def board_of(ev):
    """The board of an evaluation as its circuit was built: the file, the pin facts and the part facts of that evaluation. A fact stated since
    is not in its stored transfers, so it is not in the circuit they are read with either."""
    from haslam.board import pinfacts as PF
    from haslam.board.kicad_file import load
    b = load(ev["board"])
    PF.apply(b, ev.get("pins"))
    name_parts(b, {"parts": ev.get("named_parts") or {}})
    return b


def brief_of(ev, intent=None):
    """The brief of an evaluation's board as the evaluator built it (haslam.excite.evaluate): its pin facts, its
    inverting cells and the intent's facts, or without an intent those of the board's own intent file."""
    from haslam.circuit import brief as B
    from haslam.circuit.roles import cells_inverting
    from .objective import load
    return B.build(board_of(ev), facts=facts_of(load(intent)) or None if intent else None, inverting=cells_inverting(True))


def facts_of(doc):
    """The facts of an intent: a haslam.intent/1 document's `facts`, or a bare facts dict, with deprecated
    spellings read as their replacements (`normalize`)."""
    if not doc:
        return {}
    return normalize(doc.get("facts") or {} if doc.get("schema") == SCHEMA else doc)


def normalize(f):
    """The facts with every deprecated key (DEPRECATED_CELL_KEYS) renamed to its replacement: `f` itself when it
    has none, else a copy whose provenance.deprecated lists each rename (facts.apply copies it into the brief's
    record). A deprecated key beside its replacement with another value is a FactsError (which one is meant?)."""
    cells = f.get("cells") if isinstance(f, dict) else None
    if not isinstance(cells, dict) or not any(isinstance(d, dict) and set(d) & set(DEPRECATED_CELL_KEYS)
                                              for d in cells.values()):
        return f
    out, notes = dict(f), []
    out["cells"] = {}
    for cid, d in cells.items():
        d = dict(d)
        for old, new in DEPRECATED_CELL_KEYS.items():
            if old not in d:
                continue
            v = d.pop(old)
            if new in d and d[new] != v:
                raise FactsError(f"facts.cells.{cid}: {old} {v!r} (deprecated spelling of {new}) and {new} "
                                 f"{d[new]!r} disagree; keep {new} only")
            d[new] = v
            notes.append(f"cells.{cid}.{old} read as cells.{cid}.{new} ({old} is deprecated; write {new})")
        out["cells"][cid] = d
    prov = dict(out.get("provenance") or {})
    prov["deprecated"] = list(prov.get("deprecated") or []) + notes
    out["provenance"] = prov
    return out


def interval(v, what="value"):
    """(typ, lo, hi) of a fact's value: a number, [lo, hi] (typical: their geometric mean, or their midpoint when lo
    <= 0) or [lo, typ, hi]. The one reader of the value forms check_facts accepts: every consumer (haslam.excite's
    dc, heat and ledger, haslam.intent) reads a value through it, so a form the checker passes cannot crash or be
    dropped by one of them (dc.plan unpacked two values from a [lo, typ, hi] I_A; heat ignored a listed
    I_sustained_A). FactsError names `what` for any other form."""
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return float(v), float(v), float(v)
    if isinstance(v, list) and len(v) in (2, 3) and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in v):
        if len(v) == 3:                          # [lo, typ, hi]: the typical operating point stated
            lo, typ, hi = (float(x) for x in v)
            if not lo <= typ <= hi:
                raise FactsError(f"{what}: [lo, typ, hi] needs lo <= typ <= hi, not {v!r}")
            return typ, lo, hi
        lo, hi = sorted(float(x) for x in v)
        typ = math.sqrt(lo * hi) if lo > 0 else (lo + hi) / 2
        return typ, lo, hi
    raise FactsError(f"{what}: a value is a number, [lo, hi] or [lo, typ, hi], not {v!r}")


_interval = interval


def typical(v):
    """The typical value of a fact (interval's), or None when v is absent or no value form: for readers that skip an
    unreadable value rather than fail (the router's and placer's copper and heat sizing)."""
    if v is None:
        return None
    try:
        return interval(list(v) if isinstance(v, tuple) else v)[0]
    except FactsError:
        return None


def check_facts(f):
    """Shape check of a facts dict; FactsError names the first problem and how to fix it."""
    for sec in f:
        if sec not in SECTIONS + OTHER_SECTIONS:
            raise FactsError(f"facts.{sec}: unknown section; use {', '.join(SECTIONS + OTHER_SECTIONS)}")
    for net, d in (f.get("nets") or {}).items():
        bad = [k for k in d if k not in NET_KEYS]
        if bad:
            raise FactsError(f"facts.nets.{net}: unknown keys {bad}; use {NET_KEYS}")
        if "V_V" in d and not isinstance(d["V_V"], (int, float)):
            raise FactsError(f"facts.nets.{net}.V_V: the typical volts as a number; put the interval in range_V")
        for k in ("range_V", "eta", "I_A"):
            if k in d:
                _interval(d[k], f"facts.nets.{net}.{k}")
        if d.get("kind") not in (None, "linear", "switching", "external"):
            raise FactsError(f"facts.nets.{net}.kind: 'linear', 'switching' or 'external' (a connector that brings the rail in)")
        if "t_r_s" in d and (isinstance(d["t_r_s"], bool) or not isinstance(d["t_r_s"], (int, float)) or d["t_r_s"] <= 0):
            raise FactsError(f"facts.nets.{net}.t_r_s: the edge time in seconds, one positive number (e.g. 5e-10)")
    for cid, d in (f.get("cells") or {}).items():
        bad = [k for k in d if k not in CELL_KEYS and k not in DEPRECATED_CELL_KEYS]
        if bad:
            raise FactsError(f"facts.cells.{cid}: unknown keys {bad}; use {CELL_KEYS}")
        for k in CELL_VALUE_KEYS + tuple(DEPRECATED_CELL_KEYS):
            if k in d:
                _interval(d[k], f"facts.cells.{cid}.{k}")
    req = f.get("requirements") or {}
    for k in REQUIREMENT_LIMITS:
        # a limit is one number (the DC band's float() and the router's raised TypeError on a list after the
        # facts had passed this check)
        if k in req and (isinstance(req[k], bool) or not isinstance(req[k], (int, float))):
            raise FactsError(f"facts.requirements.{k}: a limit is one number, not {req[k]!r}")
    normalize(f)                                 # a deprecated key that disagrees with its replacement
    for ref, d in (f.get("parts") or {}).items():
        if "core" in d and not isinstance(d["core"], bool):
            raise FactsError(f"facts.parts.{ref}.core: true or false (false: the part has no clocked core source)")
        _check_naming(ref, d)
        for k in PART_CORE_KEYS[1:]:
            lo = interval(d[k], f"facts.parts.{ref}.{k}")[1] if k in d else 1.0
            if lo < 0 or lo == 0 and k != "core_I_A":
                raise FactsError(f"facts.parts.{ref}.{k}: must be positive (core_I_A may be 0), not {d[k]!r}")
        for k, v in d.items():
            if k in PART_BY_RAIL_KEYS:
                # a part's current on each of its rails on its own (a connector's exports): {rail: value}
                if not isinstance(v, dict) or not all(isinstance(r, str) for r in v):
                    raise FactsError(f"facts.parts.{ref}.{k}: {{rail net: value}}, not {v!r}")
                for r, x in v.items():
                    _interval(x, f"facts.parts.{ref}.{k}.{r}")
            elif k == "pins":
                # what the part's pins respond to, {pin function: {name: value}} (haslam.excite.receivers)
                if not isinstance(v, dict) or not all(isinstance(x, dict) for x in v.values()):
                    raise FactsError(f"facts.parts.{ref}.pins: {{pin name: {{f_c_Hz, V_th_rise_V, ...: value}}}}, not {v!r}")
                for fn, x in v.items():
                    for name, y in x.items():
                        if name != "why" and not isinstance(y, (str, bool)):
                            _interval(y, f"facts.parts.{ref}.pins.{fn}.{name}")
            elif k != "why" and not isinstance(v, (str, bool)):      # a yes/no fact (cff_required) is no interval
                _interval(v, f"facts.parts.{ref}.{k}")
    return f


def apply(brief, facts, origin="intent"):
    """Write the facts into the brief in place; returns the brief. brief["facts"] records what was applied,
    what each value replaced, and what matched nothing (by name, so the commander can fix it)."""
    rec = dict(origin=str(origin), applied=[], unmatched=[])
    if not facts:
        return brief
    check_facts(facts)
    facts = normalize(facts)
    if (facts.get("provenance") or {}).get("deprecated"):
        rec["deprecated"] = list(facts["provenance"]["deprecated"])
    nets = brief.setdefault("nets", {})
    uuid_of = {p.get("ref"): u for u, p in (brief.get("parts") or {}).items()}
    ref_of = {u: r for r, u in uuid_of.items()}
    before = {}                                  # a stated net's volts before the facts (a name's or divider's)
    for name, d in (facts.get("nets") or {}).items():
        if name not in nets:
            rec["unmatched"].append(f"nets.{name}: no such net on the board")
            continue
        n = nets[name]
        if "V_V" in d:
            before[name] = n.get("volts")
            v = float(d["V_V"])
            lo, hi = interval(d.get("range_V", v), name)[1:]
            rec["applied"].append(dict(what=f"nets.{name}.volts", value=v, was=n.get("volts")))
            n["volts"] = v
            n.pop("volts_assumed", None)
            n["volts_belief"] = {"value": v, "unit": "V", "exactness": "E4", "relative_to": f"{origin}: nets.{name}",
                                 "interval": [lo, hi], "lineage": [d.get("why") or "the commander's intent"]}
        if "t_r_s" in d:
            was = (n.get("edge") or {}).get("t_r_ns")
            n["edge"] = dict(n.get("edge") or {}, t_r_ns=round(float(d["t_r_s"]) * 1e9, 6), assumed=False,
                             source=f"{origin}: nets.{name}.t_r_s" + (f" ({d['why']})" if d.get("why") else ""))
            n["edge"].pop("judged_by", None)
            rec["applied"].append(dict(what=f"nets.{name}.edge.t_r_ns", value=n["edge"]["t_r_ns"], was=was))
        if d.get("source"):
            if n.get("role") not in ("rail", "ground"):
                rec["applied"].append(dict(what=f"nets.{name}.role", value="rail", was=n.get("role")))
                n["role"], n["subrole"] = "rail", "rail"
            if d["source"] not in uuid_of:
                rec["unmatched"].append(f"nets.{name}.source: no part {d['source']} on the board")
            else:
                n["source"] = {"part": uuid_of[d["source"]], "ref": d["source"], "from": d.get("from"),
                               "kind": d.get("kind"), "origin": origin}
    cells = [s for s in brief.get("structures") or [] if s.get("kind") == "commutation_cell"]
    for ref in (facts.get("parts") or {}):
        if ref not in uuid_of:
            rec["unmatched"].append(f"parts.{ref}: no such part on the board")
        else:
            if facts["parts"][ref].get("mpn"):
                p = brief["parts"][uuid_of[ref]]
                if number := part_number(p, facts):               # (the board's own number changes nothing)
                    p["mpn"] = number                             # part_text, part_name
                rec["applied"].append(dict(what=f"parts.{ref}.mpn", value=str(facts["parts"][ref]["mpn"]), was=None))
            if facts["parts"][ref].get("pins"):    # its pins' responses (haslam.excite.receivers), for the placer's coupling
                brief["parts"][uuid_of[ref]]["pins"] = facts["parts"][ref]["pins"]
                rec["applied"].append(dict(what=f"parts.{ref}.pins", value=sorted(facts["parts"][ref]["pins"]), was=None))
    known = {s["id"] for s in cells}
    for cid in (facts.get("cells") or {}):
        channels = sorted(i for i in known if cellid.shared(i) == cid)
        if channels:
            rec.setdefault("shared", []).append(dict(what=f"cells.{cid}", cells=channels))
        elif cid not in known:
            rec["unmatched"].append(f"cells.{cid}: no such commutation cell; this board's cells are {sorted(known)}")
    stated = {n for n, d in (facts.get("nets") or {}).items() if "V_V" in d and n in nets}
    _tied_volts(cells, nets, stated, rec, origin)
    for p in [s for s in brief.get("structures") or [] if s.get("kind") == "power_path"]:
        _path_volts(p, nets, stated, before, rec, origin)
        _path_current(p, facts.get("nets") or {}, rec, origin)
    for s in cells:
        ctrl = ref_of.get(s.get("controller"))
        merged = {k: v for k, v in ((facts.get("parts") or {}).get(ctrl) or {}).items() if k in PART_CELL_KEYS}
        merged.update({k: v for k, v in cellid.entry(facts, s["id"]).items() if k != "why"})
        if not merged:
            _cell_bus_volts(s, nets, stated, rec, origin)
            continue
        for k in ("vin", "vout"):
            if k in merged:
                if merged[k] not in nets:
                    rec["unmatched"].append(f"cells.{s['id']}.{k}: no net {merged[k]} on the board")
                    continue
                rec["applied"].append(dict(what=f"{s['id']}.{k}", value=merged[k], was=s.get(k)))
                s[k] = merged.pop(k)
        merged.pop("vin", None)
        merged.pop("vout", None)
        ex = s.setdefault("excite", {})
        basis = ex.setdefault("basis", [])
        for key, field, scale in (("V_V", "V", 1.0), ("I_A", "I", 1.0), ("f_sw_Hz", "f_sw_Hz", 1.0),
                                  ("t_i_s", "t_sw_ns", 1e9), ("v_sw_max_V", "V_abs", 1.0)):
            if key not in merged:
                continue
            typ, lo, hi = interval(merged[key], f"{s['id']}.{key}")
            if key == "v_sw_max_V":
                typ = lo                     # a rating: the lowest stated value
            rec["applied"].append(dict(what=f"{s['id']}.excite.{field}", value=typ * scale, was=ex.get(field),
                                       interval=[lo * scale, hi * scale]))
            ex[field] = typ * scale
            ex.setdefault("interval", {})[field] = [lo * scale, hi * scale]
            if field == "V_abs":             # a stated rating: the hot-loop budgets take it (priors.budget_v_abs)
                ex["V_abs_source"] = "intent"
                basis[:] = [x for x in basis if not x.startswith("V_abs = ")]
            basis.append(f"{field} = {typ * scale:g} [{lo * scale:g}, {hi * scale:g}] from the {origin}")
        if "I_switch_A" in merged or ("I_A" not in merged and "I_out_A" in merged):
            _cell_current(s, merged, nets, facts.get("nets") or {}, brief.get("structures") or [], rec, origin)
        if "V_V" not in merged:                  # the cell's own V_V stands; else its operating point's; else its bus's
            if not _cell_operating_volts(s, merged, rec, origin):
                _cell_bus_volts(s, nets, stated, rec, origin)
    _heat(brief, facts, rec, origin)
    brief["facts"] = rec
    return brief


def four_switch_rails(s, structs):
    """Identify the two physical rails without borrowing another channel's winding."""
    ctrl, coil = s.get("controller"), s.get("inductor")
    pair = [x for x in structs if x.get("topology")=="buck_boost_4switch"
            and x.get("controller")==ctrl and x.get("inductor")==coil]
    if ctrl and coil and len(pair)==2 and {x.get("class") for x in pair}=={"buck","boost"}:
        rails = {x["class"]:x.get("rail") for x in pair}
        return rails["buck"],rails["boost"]
    return (s.get("rail"),None) if s.get("class")=="buck" else (None,s.get("rail"))


def _cell_current(s, merged, nets, fn, structs, rec, origin):
    """A cell's commutated current (excite I) from its converter operating point (I_switch_A, else I_out_A at
    V_in_V / V_out_V and eta through its topology; haslam.physics.converter.from_intent, as the evaluator's
    haslam.excite.params.cell and the router's critical_modules._intent_converter read it). The rails' volts
    stand in for an unstated V_in_V / V_out_V, the output rail's nets.<rail>.eta for an unstated cell eta."""
    from haslam.physics import converter as CV
    volts = lambda net: (nets.get(net) or {}).get("volts") if net else None
    cls = s.get("class") or ""
    vi, vo = (volts(s.get("vin")), volts(s.get("rail"))) if cls == "boost" else (volts(s.get("rail")), volts(s.get("vout")))
    eta_net = s.get("vout") or (s.get("rail") if cls == "boost" else None)
    if s.get("topology") == "floating_buck":
        vo,eta_net = None,None
    elif s.get("topology") == "buck_boost_4switch":
        rail_in,rail_out = four_switch_rails(s,structs)
        eta_net = s.get("vout") or rail_out
        vi,vo = volts(s.get("vin") or rail_in),volts(eta_net)
    vo_c = CV._iv(merged.get("V_out_V"))
    vi_c = CV._iv(merged.get("V_in_V"))
    top, leg = CV.topology_of(cls, s, vo_c[0] if vo_c else vo,vi_c[0] if vi_c else vi)
    eta_n = _interval(fn[eta_net]["eta"], f"nets.{eta_net}.eta") if (fn.get(eta_net) or {}).get("eta") is not None else None
    try:
        cc = CV.from_intent(merged, top, leg, vi, vo, eta_n)     # eta_n (typ, lo, hi), as params.cell passes it
    except (TypeError, ValueError, ZeroDivisionError) as e:
        rec["unmatched"].append(f"cells.{s['id']}: its operating point gives no current ({e})")
        return
    if cc is None:
        return
    ex = s.setdefault("excite", {})
    typ, lo, hi = (float(x) for x in cc.I)
    rec["applied"].append(dict(what=f"{s['id']}.excite.I", value=typ, was=ex.get("I"), interval=[lo, hi],
                               basis=cc.basis))
    ex["I"] = typ
    ex.setdefault("interval", {})["I"] = [lo, hi]
    basis = ex.setdefault("basis", [])
    basis[:] = [x for x in basis if not x.startswith("I =")]
    basis.append(f"I = {typ:g} [{lo:g}, {hi:g}] A from the {origin}: {cc.basis}")


HEAT_SOURCE_MIN_W = 0.1              # haslam.circuit.structures.HEAT_SOURCE_MIN_W
CONVERTER_ETA = 0.88                 # haslam.circuit.structures.CONVERTER_ETA


def _heat(brief, facts, rec, origin):
    """Re-size each regulator's and converter's loss from the facts, after they are applied. haslam.circuit sized it
    (a part's P_W, its heat source's P_W) from the cell's excite V and I and its rails' volts as the board read
    them, at 88 % efficiency; the facts may state those volts and currents and the converter's efficiency
    (nets.<vout>.eta), and the placer's heat sources, its loss split and the router's current priors read the
    brief's P_W. Only a loss with a stated input changes; its basis names the facts it used and the replaced
    value is in brief["facts"]["applied"]. A source that falls under 0.1 W leaves the heat sources (as the
    build leaves one out); one that rises over it joins them."""
    parts = brief.get("parts") or {}
    nets = brief.get("nets") or {}
    fn = facts.get("nets") or {}
    fp = facts.get("parts") or {}
    structs = brief.setdefault("structures", [])
    cells = {x["id"]: x for x in structs if x.get("kind") == "commutation_cell"}
    touched = {a["what"].rsplit(".excite.", 1)[0] for a in rec["applied"] if ".excite." in a["what"]} | \
        {a["what"].rsplit(".", 1)[0] for a in rec["applied"] if a["what"].endswith((".vin", ".vout"))}
    for u, p in parts.items():
        m = p.get("P_W_model")
        if not m:
            continue
        r = _loss(m, p.get("ref"), cells, nets, fn, fp, touched, facts.get("cells") or {})
        if r is None:
            continue
        P, lo, hi, basis, used = r
        was = p.get("P_W")
        hs = next((x for x in structs if x.get("kind") == "heat_source" and x.get("part") == u), None)
        if was is not None and round(P, 3) == round(was, 3):
            continue
        P = round(P, 3)
        rec["applied"].append(dict(what=f"heat:{p.get('ref')}.P_W", value=P, was=was, via=used,
                                   interval=[round(lo, 4), round(hi, 4)], basis=basis))
        p["P_W"] = P
        belief = {"value": P, "unit": "W", "class": "E4", "basis": f"{basis} (facts {', '.join(used)}, the {origin})",
                  "interval": [round(lo, 4), round(hi, 4)], "replaces": was}
        if P >= HEAT_SOURCE_MIN_W and hs is not None:
            hs["P_W"], hs["P_W_belief"] = P, belief
        elif P >= HEAT_SOURCE_MIN_W:
            structs.append({"id": f"heat:{p.get('ref')}", "kind": "heat_source", "confidence": 0.6,
                            "evidence": [{"kind": "derived", "fact": belief["basis"], "weight": 1.5}],
                            "part": u, "P_W": P, "P_W_belief": belief, "members_ref": {u: p.get("ref")}})
        elif hs is not None:
            structs.remove(hs)
            rec["applied"].append(dict(what=f"heat:{p.get('ref')}", value=None, was="heat_source",
                                       why=f"its loss {P:g} W is under {HEAT_SOURCE_MIN_W:g} W"))


def _loss(m, ref, cells, nets, fn, fp, touched, fc=None):
    """(P typ, lo, hi, basis, [facts used]) of a part's loss by its law (P_W_model), or None when no stated fact
    reaches its inputs (the build's estimate stands) or it cannot be sized."""
    def volts(net):
        return (nets.get(net) or {}).get("volts") if net else None

    def vint(net):
        d = nets.get(net) or {}
        iv = (d.get("volts_belief") or {}).get("interval") or [d.get("volts"), d.get("volts")]
        return abs(float(iv[0])), abs(float(iv[1]))
    law = m.get("law")
    if law in ("converter", "bridge"):
        c = cells.get(m.get("cell"))
        if c is None:
            return None
        ex = c.get("excite") or {}
        used = [f"cells.{c['id']}"] if c["id"] in touched else []
        I = ex.get("I")
        ilo, ihi = (ex.get("interval") or {}).get("I") or [I, I]
        if law == "bridge":
            if not used or not I:
                return None
            f = lambda i: min(3.0, 0.15 * i ** 1.5)
            return f(I), f(ilo), f(ihi), f"integrated bridge conduction and switching loss, class estimate at {I:g} A", used
        floating = c.get("topology")=="floating_buck"
        vo_net = None if floating else c.get("vout")
        vo = volts(vo_net)
        if vo_net in fn and "V_V" in fn[vo_net]:
            used.append(f"nets.{vo_net}.V_V")
        cf, vr = cellid.entry(dict(cells=fc), c["id"]), None
        if not vo and cf.get("V_out_V") is not None:   # the cell's stated output volts, its rail unread
            vo_net = None
            t_, lo_, hi_ = _interval(cf["V_out_V"], f"cells.{c['id']}.V_out_V")
            vo, vr = t_, tuple(sorted((abs(lo_), abs(hi_))))
            used.append(f"cells.{c['id']}.V_out_V")
        if floating and not vo:
            return None  # half of Vin is no evidence of the differential LED voltage
        eta, eta_at = (fn.get(vo_net, {}).get("eta"), f"nets.{vo_net}.eta") if vo_net else (None, None)
        if eta is None and cf.get("eta") is not None:      # the cell's own stated efficiency
            eta, eta_at = cf["eta"], f"cells.{c['id']}.eta"
        if eta is not None:
            used.append(eta_at)
        if not used or not I or not (vo or ex.get("V")):
            return None
        k = 1.0 if vo else 0.5
        v, (vlo, vhi) = (abs(vo), vr or vint(vo_net)) if vo else (abs(ex["V"]), tuple((ex.get("interval") or {}).get("V") or
                                                                                  [abs(ex["V"])] * 2))
        # excite.I is the commutated current: the share of it that reaches the output (1 for a buck; a boost's is
        # V_in eta / V_out, haslam.physics.converter.output_share), as haslam.circuit.structures sizes the prior
        vi, share = volts(c.get("vin")), 1.0
        if vo and vi and c.get("class") != "buck":
            from haslam.physics import converter as CV
            top = CV.topology_of(c.get("class"), c, vo, vi)[0]
            if top:
                share = CV.output_share(top, vi, vo, _interval(eta, eta_at)[0] if eta is not None else CONVERTER_ETA)
        k *= share
        pout = v * I * k
        if eta is not None:
            et, elo, ehi = _interval(eta, eta_at)
            P = (1 / et - 1) * pout
            lo, hi = (1 / ehi - 1) * vlo * ilo * k, (1 / elo - 1) * vhi * ihi * k
            how = f"(1/eta - 1) P_out, eta {et:.3g} [{elo:g}, {ehi:g}]"
        else:
            P = (1 / CONVERTER_ETA - 1) * pout
            lo, hi = P / 3, P * 3
            how = f"conversion loss at {CONVERTER_ETA:.0%} efficiency (none stated)"
        return P, lo, hi, f"{how} of P_out {pout:.3g} W = {v:g} V x {I:g} A" + ("" if vo else " x 0.5") + \
            (f" x {share:.3g} (the output's share of the commutated current)" if share != 1.0 else ""), used
    if law == "linear":
        # the pass current is its output rail's: nets.<vout>.I_A when stated (not parts.<ref>.I_A, which
        # haslam.excite.dc reads as the regulator's own supply draw, its quiescent current)
        used = [f"nets.{n}.V_V" for n in (m.get("vin"), m.get("vout")) if n in fn and "V_V" in fn[n]]
        iv = (fn.get(m.get("vout")) or {}).get("I_A") if m.get("vout") else None
        if iv is not None:
            used.append(f"nets.{m['vout']}.I_A")
        if not used:
            return None
        vi = volts(m.get("vin"))
        vo = volts(m.get("vout")) if m.get("vout") else m.get("vout_V")
        if not vi or vo is None:
            return None
        I, ilo, ihi = interval(iv, f"nets.{m['vout']}.I_A") if iv is not None else (m["I_A"], m["I_A"] / 3, m["I_A"] * 3)
        d = max(abs(vi) - abs(vo), 0.0)
        return d * I, d * ilo, d * ihi, f"(Vin {abs(vi):g} - Vout {abs(vo):g}) V x {I:g} A", used
    return None


def _path_volts(p, nets, stated, before, rec, origin):
    """A power path's voltage (excite V, read from its rails' names when the brief was built) from a rail whose
    volts the facts state: the rail whose old reading it carried, else (V unknown) its input, else its output."""
    ex = p.setdefault("excite", {})
    ends = [n for n in (p.get("rail_in"), p.get("rail_out")) if n in stated]
    if not ends:
        return
    was = ex.get("V")
    hit = next((n for n in ends if was is not None and before.get(n) is not None
                and abs(float(before[n])) == abs(float(was))), None) if was is not None else ends[0]
    v = (nets.get(hit) or {}).get("volts") if hit else None
    if not v or (was is not None and abs(v) == abs(was)):
        return
    rec["applied"].append(dict(what=f"{p['id']}.excite.V", value=abs(v), was=was, via=f"nets.{hit}"))
    ex["V"] = abs(v)
    ex.setdefault("basis", []).append(f"V = {abs(v):g} V, the volts of {hit} from the {origin}"
                                      + (f" (replaces {was:g} V)" if was is not None else ""))


def _path_current(p, fn, rec, origin):
    """A power path's current (excite I, from its pass elements' ratings when the brief was built) from its output
    rail's stated current, nets.<rail_out>.I_A: the path carries the rail's whole current (haslam.circuit.resolve
    asks for it by that key)."""
    d = fn.get(p.get("rail_out")) or {}
    if "I_A" not in d:
        return
    typ, lo, hi = interval(d["I_A"], f"nets.{p.get('rail_out')}.I_A")
    ex = p.setdefault("excite", {})
    rec["applied"].append(dict(what=f"{p['id']}.excite.I", value=typ, was=ex.get("I"), interval=[lo, hi],
                               via=f"nets.{p.get('rail_out')}.I_A"))
    ex["I"] = typ
    ex.setdefault("interval", {})["I"] = [lo, hi]
    ex.setdefault("basis", []).append(f"I = {typ:g} [{lo:g}, {hi:g}] A, the current of {p.get('rail_out')} from the {origin}")


def _cell_operating_volts(s, merged, rec, origin):
    """A cell's switched voltage (excite V) from its stated operating point: a buck's or half bridge's V_in_V, a
    boost's V_out_V, an inverting buck-boost's V_in_V + |V_out_V| (as haslam.excite.params.cell reads it). True when
    the facts state it: a stated value wins over the bus net's reading."""
    cls = s.get("class") or ""
    try:
        vi = interval(merged["V_in_V"], f"{s['id']}.V_in_V") if "V_in_V" in merged else None
        vo = interval(merged["V_out_V"], f"{s['id']}.V_out_V") if "V_out_V" in merged else None
    except (FactsError, TypeError, ValueError):
        return False
    if cls == "inverting" and s.get("topology") != "inverting_buck":
        v = tuple(abs(a) + abs(b) for a, b in zip(vi, vo)) if vi and vo else None
    else:
        v = vo if cls == "boost" else vi
    if not v:
        return False
    typ, lo, hi = (abs(x) for x in v)
    ex = s.setdefault("excite", {})
    was = ex.get("V")
    rec["applied"].append(dict(what=f"{s['id']}.excite.V", value=typ, was=was, interval=[lo, hi]))
    basis = ex.setdefault("basis", [])
    basis[:] = [x for x in basis if not x.startswith("V ")]
    ex["V"] = typ
    ex.setdefault("interval", {})["V"] = [lo, hi]
    basis.append(f"V = {typ:g} [{lo:g}, {hi:g}] from the {origin}'s operating point"
                 + (f" (replaces {was:g} V)" if was is not None else ""))
    return True


def _tied_volts(cells, nets, stated, rec, origin):
    """A cell's bus and its controller's input net behind a fitted 0-ohm resistor (`bus_tied`, haslam.circuit.structures) are
    one voltage: stated for either net, it is stated for both. Two different statements both stand and are reported."""
    from haslam.circuit.resolve import _cell_bus
    for s in cells:
        a, b = s.get("bus_tied"), _cell_bus(s)
        if a not in nets or b not in nets or not {a, b} & stated:
            continue
        if {a, b} <= stated:
            (alo, ahi), (blo, bhi) = (nets[n]["volts_belief"]["interval"] for n in (a, b))
            why = f"nets.{a}.V_V = {nets[a]['volts']:g} V, nets.{b}.V_V = {nets[b]['volts']:g} V: a 0-ohm resistor joins them ({s['id']})"
            if (ahi < blo or bhi < alo) and why not in rec["unmatched"]:
                rec["unmatched"].append(why)
            continue
        src, dst = (a, b) if a in stated else (b, a)
        n, was, belief = nets[dst], nets[dst].get("volts"), nets[src]["volts_belief"]
        n["volts"] = nets[src]["volts"]
        n.pop("volts_assumed", None)
        n["volts_belief"] = dict(belief, relative_to=f"{origin}: nets.{src}, a 0-ohm resistor away", interval=list(belief["interval"]))
        rec["applied"].append(dict(what=f"nets.{dst}.volts", value=n["volts"], was=was, via=f"nets.{src}"))
        stated.add(dst)


def _cell_bus_volts(s, nets, stated, rec, origin):
    """A cell's switched voltage (excite V) from its bus rail (haslam.circuit.resolve._cell_bus; an inverting
    buck-boost's V_in + |V_out|). A bus whose volts the facts state sets it even over a value read from the rail's name or a divider
    (stated facts win over name guesses: the placer, the router and the evaluator's observers price the cell
    at it); a bus without a stated voltage only fills an unknown V. The replaced value and its basis are
    recorded."""
    ex = s.setdefault("excite", {})
    from haslam.circuit.resolve import _cell_bus
    bus = _cell_bus(s)              # its rail, as the evaluator reads it (a boost's output, a buck's input)
    v = (nets.get(bus) or {}).get("volts")
    if v and s.get("class") == "inverting" and s.get("topology") != "inverting_buck":
        vo = (nets.get(s.get("vout")) or {}).get("volts")
        if vo is None:
            return
        v = abs(v) + abs(vo)        # an inverting buck-boost's switch swings V_in + |V_out|
    if not v or (ex.get("V") is not None and bus not in stated) or ex.get("V") == abs(v):
        return
    was = ex.get("V")
    rec["applied"].append(dict(what=f"{s['id']}.excite.V", value=abs(v), was=was, via=f"nets.{bus}"))
    basis = ex.setdefault("basis", [])
    if was is not None:                      # the name's or divider's reading is no longer the basis
        basis[:] = [x for x in basis if not x.startswith("V ")]
    ex["V"] = abs(v)
    basis.append(f"V = {abs(v):g} V, the volts of {bus} from the {origin}"
                 + (f" (replaces {was:g} V)" if was is not None else ""))
