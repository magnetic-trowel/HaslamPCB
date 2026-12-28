# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The objective a board is held to, from its intent (docs/topics/architecture/intent-driven-objectives.md).

The evaluator measures; the intent decides what matters. An evaluation's observations (physical values per
operating corner, each with its scope) are matched by the intent's terms:

    {"id": "T2", "tier": "limit", "obs": "drop.rail", "where": {"rail": "+1V8"}, "max": "27 mV",
     "rate": "2 mW_eq/mV", "source": "U5 datasheet", "why": "core rail tolerance"}

- tier "hard": never traded; any violation ranks a layout below every layout without one.
  Limits and costs share the intent's currency (their rates say what each is worth), so they rank together:
  key = (hard violations, limit + cost).
- tier "limit": met costs nothing; beyond it, rate x the excess (in the limit's own unit).
- tier "cost": rate x the value, summed. Only an observation of a cost type (haslam.excite.quantity.COST_TYPES: Energy,
  Dissipation, Magnitude, Clamp) can be a cost: on a Transfer, Level, Temperature or Rise it is an IntentError (a
  value that can be negative would be priced as a reward; a temperature is held to a limit with a side). A cost's
  observation with a negative value (an evaluation from before its kind was typed) is invalid there, its term
  incomplete: never a reward.
- tier "report": listed, unpriced (a bound on it is still judged met or not); "ignore": dropped from the report.
- contract: every term says why (a 'why' or a 'source'); a limit needs a rate (a bound nobody prices is a
  report term: rejected, not silently downgraded); a hard term takes no rate. A bound without a 'source' is
  marked `assumed` in its row and listed in status["assumed_limits"].
- temperatures: °C (C, degC) is absolute against temp.junction and a rise against heat.track and temp.rise
  (IPC-2221's "10 °C rise"); K is a rise only, rejected against an absolute temperature.
- an observation the evaluator flags `implausible` (noise beyond half its rail) is priced at that cap (its
  values clipped to it), the same for every layout: left unpriced, it let the worse of two layouts escape
  its term whenever only that one crossed the cap. The status lists them under "implausible", with the reason.
- a switching cell whose hot loop is open (unrouted copper: haslam.excite.evaluate's `open_cells`) gets explicit
  observations of overshoot.peak, loss.loop and loss.loop_ac at their caps (the switch's absolute maximum, the
  cell's throughput V I); terms on those kinds price them, never leave the cell out (a cell an arm left open
  must count against it, not drop from its median). The status lists them under "open_cells".
- where: scope filters (glob patterns): section, from, to (a boundary: from a section's sources into
  another section's observers), observer, source, kind, rail, load, net, part, to_part, connector. part matches
  either side of a pair (the aggressor's parts or the victim's); to_part only the victim's (a noise limit on a
  radio's own pins must not price the radio's noise into other parts).
- agg over corners: worst (default for hard and limit), cvar20 (mean of the worst fifth; default for cost), typ.
- combine over matched instances: each (default for hard and limit: each instance against the limit),
  sum (default for cost), max.
- specificity: an observation two terms of one tier (and one bound side) both match is priced by the more
  specific one only: part-scoped (part, load, net, rail, connector) > section-scoped (section, from, to,
  source, observer) > board-scoped (no where, or only kind). Equal specificity is an IntentError naming both.

Contracts between sections are limit or hard terms with from/to. Defaults when the intent is silent
("defaults": "neutral/1"): copper dissipation is a cost at 1 mW_eq/mW; nothing else is priced, everything
is reported against the evaluator's old bounds, which are references, not limits. "legacy/u" reproduces the
evaluator's own total (sum of phi(u) per corner, mean of the worst fifth) for regression."""
from __future__ import annotations

import fnmatch
import json
import math
import re
from pathlib import Path

from haslam.circuit import cellid
from haslam.excite import quantity as QT
from haslam.physics import criteria as CR

from . import sections as SE
from . import units as U

SCHEMA = "haslam.intent/1"
TIERS = ("hard", "limit", "cost", "report", "ignore")
AGGS = ("worst", "cvar20", "typ")
CVAR_SHARE = 0.2
# the catalogue of observation kinds: what haslam measures, for a model to read (haslam.intent.catalog)
KINDS = {
    "loss.copper": ("W", "Copper dissipation of the DC band (and, in the wideband evaluator, the switching "
                    "harmonics): every rail's current through its copper, at each operating corner."),
    "drop.rail": ("V", "DC voltage drop from a rail's source to one load's pins (rail and ground copper together)."),
    "heat.track": ("K", "Temperature rise of the hottest track (IPC-2221 outer, IPC-2152 inner) at each corner; scope names it."),
    "pickup.peak": ("V", "Peak noise the layout's copper couples from one aggressor (a switching cell, a clock, "
                    "an IC's core current) into one victim pin (feedback, analog, reset), switching fundamental "
                    "plus edge: the layout's share only (routed minus ideal copper). Its u is the pickup through "
                    "what the pin responds to (haslam.excite.receivers: a loop's crossover, a threshold's margin); "
                    "its reference the pin peak that receiver tolerates."),
    "supply.peak": ("V", "Peak noise on one IC's supply pin from one aggressor through the layout's copper."),
    "overshoot.peak": ("V", "Peak ring voltage above the bus of a switching cell's own loop: from the switches' charges where "
                       "their records and gate drive are known, else its inductance times di/dt, which reads low (its `ring` "
                       "says which, the share of the switch's rating and what is assumed), plus the fundamental."),
    "cable_cm.v": ("V", "Common-mode voltage between two connectors' grounds at its worst harmonic (f_Hz per "
                   "corner), driven by an aggressor through shared ground copper. It radiates only if cables "
                   "are attached: declare them in environment.cables to get emission.cable_E."),
    "loss.part": ("W", "A part's own dissipation at the DC operating point: a switch's conduction and switching "
                  "loss, a rectifier's forward loss, a linear regulator's drop times its current, a converter "
                  "without a cell model at its efficiency. Loads' own consumption is not a loss and is left out."),
    "loss.loop": ("W", "Energy a switching cell's commutation loop inductance (the copper's share) dumps into the "
                  "switch at every turn-off, 1/2 L_loop I^2 f_sw: the hot loop's layout cost in efficiency."),
    "loss.loop_ac": ("W", "A switching cell's hot loop's copper resistance (the layout's share) carrying the loop's "
                     "pulsed current: with a cell window, the sum over harmonics of I_n^2 R_loop(n f_sw), R from the "
                     "window solve with skin and proximity crowding (haslam.excite.hotloop); without one, "
                     "I^2 D (1 - D) R(f_sw) of the board solve, which has none (a lower bound)."),
    "loss.copper_ac": ("W", "A switching cell's inductor ripple current (a triangle of dI = V D (1 - D) / (L f_sw) "
                       "peak to peak) through the board's copper, summed over its harmonics with skin crowding "
                       "(haslam.excite.ripple): the AC copper loss neither loss.copper (DC) nor loss.loop_ac (the "
                       "commutated current) prices. Priced like loss.copper when the intent says nothing else."),
    "loss.swnode": ("W", "The layout's capacitance of a switch node (its copper to every other net and the world, "
                    "in the board's stackup) charged through the switch every cycle, 1/2 C V^2 f_sw."),
    "temp.junction": ("C", "A dissipating part's junction temperature: its junction node in the board's heat flow "
                      "(copper I^2 R, every part's heat, face cooling), joined to its pads through R_jp, at each "
                      "corner."),
    "temp.rise": ("K", "The same junction's rise above the corner's ambient (temp.junction - T_amb): a bound that must "
                  "hold at every ambient, e.g. a sensor's self-heating error ('max': '10 mK', where part)."),
    "emission.cable_E": ("dBuV/m", "Field at 10 m from a declared cable driven by cable_cm.v (Ott 12-7: "
                         "E = 1.26e-6 f l I / r capped at 2 x 60 I / r, I = V / 150 Ohm), per connector pair with a declared cable."),
}
SCOPE_KEYS = ("section", "from", "to", "observer", "source", "kind", "rail", "load", "net", "part", "to_part", "connector")


class IntentError(ValueError):
    pass


PART_KEYS = ("part", "to_part", "load", "net", "rail", "connector")       # name board members
SECTION_KEYS = ("section", "from", "to", "source", "observer")  # name structures (sections)
PRICED = ("hard", "limit", "cost")


def specificity(t):
    """2 for a part-scoped term, 1 for a section-scoped one, 0 for a board-scoped one (its most specific key)."""
    w = t.get("where") or {}
    return 2 if any(k in w for k in PART_KEYS) else 1 if any(k in w for k in SECTION_KEYS) else 0


def _group(t):
    """Terms compete for an observation within one tier and one bound side (a max and a min term make a window)."""
    return t["tier"], ("max" if "max" in t else "min" if "min" in t else None)


def resolve(terms, what="an observation"):
    """The terms that price one observation out of `terms` (all matching it): per tier and bound side, the most
    specific; a tie at the top is an IntentError naming the tied ids. report and ignore terms all stay."""
    out, groups = [], {}
    for t in terms:
        if t["tier"] in PRICED:
            groups.setdefault(_group(t), []).append(t)
        else:
            out.append(t)
    for (tier, side), ts in groups.items():
        top = max(specificity(t) for t in ts)
        best = [t for t in ts if specificity(t) == top]
        if len(best) > 1:
            lvl = ("part", "section", "board")[2 - top]
            raise IntentError(f"terms {[t['id'] for t in best]} are {tier} terms{' (' + side + ')' if side else ''} "
                              f"of equal ({lvl}) specificity that both match {what}: scope one more narrowly, "
                              f"or merge them")
        out += best
    return out


def load(path_or_dict, bad_relations="raise"):
    """The intent (dict) from a file or a dict; checked for shape. Missing: the neutral defaults.

    bad_relations="drop": a relation that fails its shape check is left out and listed in `relations_dropped`
    ([{id, error}]) instead of failing the whole document, so one bad row does not cost the facts, terms and
    every other relation (obd-solar FRICTION.md #58). Every other error still raises."""
    if path_or_dict is None:
        it = {}
    elif isinstance(path_or_dict, dict):
        it = dict(path_or_dict)
    else:
        it = json.loads(Path(path_or_dict).read_text())
    if it.get("schema", SCHEMA) != SCHEMA:
        raise IntentError(f"schema '{it.get('schema')}' unknown; this haslam reads {SCHEMA}")
    it.setdefault("schema", SCHEMA)
    it.setdefault("generation", 0)
    it.setdefault("currency", "mW_eq")
    it.setdefault("defaults", "neutral/1")
    if it["currency"] not in U.CURRENCY:
        raise IntentError(f"currency '{it['currency']}' unknown; use one of {list(U.CURRENCY)}")
    if it["defaults"] not in ("neutral/1", "legacy/u", "none"):
        raise IntentError(f"defaults '{it['defaults']}' unknown; use neutral/1, legacy/u or none")
    seen = set()
    for t in it.get("terms", []):
        tid = t.get("id")
        if not tid or tid in seen:
            raise IntentError(f"term {t}: every term needs a unique 'id'")
        seen.add(tid)
        if t.get("tier") not in TIERS:
            raise IntentError(f"term {tid}: tier '{t.get('tier')}' unknown; use one of {TIERS}")
        if not t.get("obs"):
            raise IntentError(f"term {tid}: 'obs' names what it measures; kinds: {sorted(KINDS)}")
        if not any(fnmatch.fnmatch(k, t["obs"]) for k in KINDS):
            raise IntentError(f"term {tid}: obs '{t['obs']}' matches no kind; kinds: {sorted(KINDS)}")
        bad = [k for k in (t.get("where") or {}) if k not in SCOPE_KEYS]
        if bad:
            raise IntentError(f"term {tid}: where keys {bad} unknown; use {SCOPE_KEYS}")
        if t.get("agg", "worst") not in AGGS:
            raise IntentError(f"term {tid}: agg '{t['agg']}' unknown; use {AGGS}")
        if t["tier"] in ("hard", "limit") and not ("max" in t or "min" in t):
            raise IntentError(f"term {tid}: a {t['tier']} term needs 'max' or 'min' (a quantity with its unit)")
        if t["tier"] == "hard" and "rate" in t:
            raise IntentError(f"term {tid}: a hard term is never traded, so it takes no 'rate'; drop the rate, or "
                              f"make it a 'limit' if exceeding it may be bought at that rate")
        if t["tier"] == "limit" and "rate" not in t:
            raise IntentError(f"term {tid}: a limit term needs a 'rate' (what exceeding it by one unit costs, e.g. "
                              f"'2 mW_eq/mV'); without one, make it 'hard' or 'report'")
        if t["tier"] == "cost" and "rate" not in t:
            raise IntentError(f"term {tid}: a cost term needs a 'rate', e.g. '1 mW_eq/mW'")
        if not (t.get("why") or t.get("source")):
            raise IntentError(f"term {tid}: say why (a 'why' or a 'source'): every priced quantity is traceable")
    # placement relations (haslam.intent.relations: shape here; names against the board in haslam.place.relations)
    from . import relations as REL
    clash = sorted(seen & {r.get("id") for r in it.get("relations") or [] if isinstance(r, dict)})
    if clash:
        raise IntentError(f"ids {clash} name both a term and a relation; ids are unique across both")
    try:
        it["relations"] = REL.check(it.get("relations"), defaults_off=it.get("defaults_off"))
    except IntentError:
        if bad_relations != "drop" or not isinstance(it.get("relations"), list):
            raise
        REL.check([], defaults_off=it.get("defaults_off"))           # a bad defaults_off still raises
        kept, dropped, seen = [], [], set()
        for r in it["relations"]:
            rid = r.get("id") if isinstance(r, dict) else None
            try:
                if rid in seen:
                    raise IntentError(f"relation {rid}: every relation needs a unique 'id' (duplicate)")
                kept += REL.check([r])
                seen.add(rid)
            except IntentError as e:
                dropped.append({"id": rid, "error": str(e)})
        it["relations"], it["relations_dropped"] = kept, dropped
    return it


# ----------------------------------------------------------------------------------- observations
def _emission(ob, cables):
    """emission.cable_E for a cable_cm.v observation whose pair has a declared cable (the longer one)."""
    lens = [c.get("length_m", 1.0) for c in cables if c.get("connector") in ob["scope"].get("connectors", [])]
    if not lens:
        return None
    l = max(lens)
    # v is the harmonic's peak amplitude; a receiver reads its field as the RMS, 3 dB lower
    vals = [U.to_log(CR.cable_e(f, v / CR.Z_CM, l) / CR.PEAK_PER_RMS, "dBuV/m") if f else -300.0
            for v, f in zip(ob["values"], ob.get("f_Hz") or [0.0] * len(ob["values"]))]
    sc = dict(ob["scope"])
    sc["cable_m"] = l
    # derived here from stored data: never strict (an evaluation from before a type existed must still load)
    return QT.check(strict=False, ob=dict(id="emission.cable_E", unit="dBuV/m", values=vals, u=None, scope=sc,
                        reference=dict(value=30.0, basis="CISPR 32 class B, 30-230 MHz, 10 m"),
                        label=f"cable emission at 10 m via {'-'.join(sc.get('connectors', []))} ({l:g} m) <- "
                              f"{sc.get('source')}", f_Hz=ob.get("f_Hz")))


def observations(ev, intent):
    """The evaluation's observations plus those derived from the intent's environment."""
    obs = list(ev.get("observations") or [])
    cables = (intent.get("environment") or {}).get("cables") or []
    if cables:
        obs += [e for e in (_emission(o, cables) for o in obs if o["id"] == "cable_cm.v") if e]
    return obs


def _match(t, ob, secs):
    if not fnmatch.fnmatch(ob["id"], t["obs"]):
        return False
    sc = ob["scope"]
    for k, pat in (t.get("where") or {}).items():
        pats = pat if isinstance(pat, list) else [pat]
        if k in ("section", "from", "to"):
            ids = [s for s in secs if any(fnmatch.fnmatch(s, p) for p in pats)]
            if not ids:
                raise IntentError(f"term {t['id']}: where.{k} {pats} names no section; sections: {sorted(secs)[:40]}")
            sides = ("from", "to") if k == "section" else (k,)
            if not any(SE.side(secs[i], sc, w) for i in ids for w in sides):
                return False
            continue
        vals = {"observer": cellid.names(sc.get("observer")), "source": cellid.names(sc.get("source")), "kind": [sc.get("kind")],
                "rail": [sc.get("rail")], "load": [sc.get("load")],
                "net": sc.get("nets", []) + sc.get("to_nets", []) + sc.get("from_nets", []),
                "part": sc.get("parts", []) + sc.get("to_parts", []) + sc.get("from_parts", []),
                "to_part": sc.get("parts", []) + sc.get("to_parts", []),       # the victim's side only
                "connector": sc.get("connectors", [])}[k]
        if not any(v and fnmatch.fnmatch(str(v), p) for v in vals for p in pats):
            return False
    return True


def _agg(vals, how, side=None):
    """The corners' values aggregated: typical, worst, or the mean of the worst CVAR_SHARE. For a
    'min' bound the worst corners are the smallest (max judged it at its best corner)."""
    if how == "typ":
        return vals[0]
    lo = side == "min"
    if how == "worst":
        return min(vals) if lo else max(vals)
    k = max(1, math.ceil(CVAR_SHARE * len(vals)))
    return sum(sorted(vals)[:k] if lo else sorted(vals)[-k:]) / k


def _in(ob, dim):
    """The observation's per-corner values in the term's dimension (a log unit converts from SI; a dB
    limit on a log-unit observation compares its values as they are)."""
    if dim == "dB" and ob["unit"] in U.LOG:
        return ob["values"]
    if dim in U.LOG and ob["unit"] != dim:
        return [U.to_log(v, dim) for v in ob["values"]]
    if ob["unit"] == "C" and dim == "K":
        # an absolute temperature against a bound in K: kelvin is a rise here, and '398 K' would be read as
        # 398 C; nothing is guessed
        raise IntentError(f"{ob['id']} is an absolute temperature in °C; write its bound in °C (e.g. '125 °C'), "
                          f"not in K (K is a temperature rise)")
    if ob["unit"] == "K" and dim == "C":
        return ob["values"]                     # a rise against a bound written in °C ('10 °C' rise): same steps
    if dim not in ("", ob["unit"]) and not (dim == "dB" and ob["unit"] in U.LOG):
        raise IntentError(f"{ob['id']} is in {ob['unit']}; a limit in {dim} cannot be compared with it")
    return ob["values"]


def _defaults(intent, obs, terms):
    out = []
    # AC copper loss is copper loss: an intent that prices loss.copper and says nothing of loss.copper_ac prices it alike
    has_ac = any(o["id"] == "loss.copper_ac" for o in obs)      # an evaluation from before the kind prices as before
    if has_ac and not any(fnmatch.fnmatch("loss.copper_ac", t["obs"]) for t in terms):
        for t in terms:
            if t["obs"] == "loss.copper" and t["tier"] == "cost" and not t.get("where"):
                out.append(dict(t, id=t["id"] + "ac", obs="loss.copper_ac",
                                why=f"AC copper loss priced as {t['id']} prices the DC copper loss: {t.get('why') or ''}"))
                break
    if intent["defaults"] == "neutral/1" and not any(fnmatch.fnmatch("loss.copper", t["obs"]) for t in terms):
        out.append(dict(id="D1", tier="cost", obs="loss.copper", rate="1 mW_eq/mW", agg="cvar20",
                        why="neutral/1: energy needs no assumed bound; every other quantity waits for intent"))
        if has_ac and not any(fnmatch.fnmatch("loss.copper_ac", t["obs"]) for t in terms + out):
            out.append(dict(id="D1ac", tier="cost", obs="loss.copper_ac", rate="1 mW_eq/mW", agg="cvar20",
                            why="neutral/1: AC copper loss is copper loss, priced as D1"))
    return out


def evaluate(ev, intent=None, brief=None):
    """The status of one evaluation (haslam.excite.evaluate's result) under an intent: tiers, a row per term,
    the unclaimed observations against their references, and questions. Deterministic; no physics runs."""
    intent = load(intent)
    if brief is None:
        from .facts import brief_of
        brief = brief_of(ev, intent)           # the evaluator's own: the same sections
    secs = SE.apply(SE.from_brief(brief), intent.get("sections"), brief)
    obs = observations(ev, intent)
    cur = intent["currency"]
    complete = (ev.get("total") or {}).get("complete", True)
    missing = list((ev.get("total") or {}).get("not_computed") or []) if not complete else []
    opened = [c["source"] for c in ev.get("open_cells") or []]
    status = dict(schema="haslam.status/1", observedGeneration=intent["generation"], board=ev.get("board"),
                  complete=complete, currency=cur, defaults=intent["defaults"], terms=[], unclaimed=[],
                  questions=[], sections=sorted(secs), not_computed=missing, stackup=ev.get("stackup"))
    if ("solver_stats" in ev or "ac_loss" in ev) and "capabilities" not in ev:
        status.update(complete=False, tiers=None, why_incomplete="Re-evaluate board for physics coverage")
        return status
    if "capabilities" in ev:
        from haslam.physics.coverage import audit, verified
        status["capabilities"] = ev["capabilities"]
        plan = (ev.get("capabilities") or {}).get("plan") or {}
        if not verified(ev) and not plan.get("diagnostic"):
            try:
                gaps = audit(ev,plan)["missing"]
            except (KeyError,TypeError,AttributeError,ValueError):
                gaps = []
            reason = "Missing physics evidence: "+", ".join(gaps) if gaps else "Invalid or stale physics receipt"
            status.update(complete=False, tiers=None, why_incomplete=reason)
            return status
    if intent["defaults"] == "legacy/u":
        if not complete:
            status["tiers"] = None
            status["why_incomplete"] = f"uncomputed sources {missing}: no legacy total"
            return status
        return _legacy(ev, status)
    if not obs:
        # nothing observed (haslam.excite.wideband emits no observations): every term would match nothing and
        # the board rank as perfect (0, 0); missing data is no score
        status["tiers"] = None
        status["complete"] = False
        status["why_incomplete"] = "the evaluation has no observations: no score"
        return status
    obs = [_capped(ob) for ob in obs]
    terms = list(intent.get("terms", [])) + _defaults(intent, obs, intent.get("terms", []))
    claimed = set()
    hard = limit = cost = 0.0
    rows = []
    hits = {t["id"]: [i for i, ob in enumerate(obs) if _match(t, ob, secs)] for t in terms}
    # each observation priced once per tier and side, by its most specific term (the others lose it)
    lost = {}
    for i, ob in enumerate(obs):
        both = [t for t in terms if i in hits[t["id"]]]
        if len(both) > 1:
            won = resolve(both, ob.get("label") or ob["id"])
            for t in both:
                if t not in won:
                    hits[t["id"]].remove(i)
                    lost.setdefault(t["id"], set()).update(w["id"] for w in won if _group(w) == _group(t))
    for t in terms:
        hit = hits[t["id"]]
        tier = t["tier"]
        claimed |= set(hit) if tier != "report" else set()
        if tier == "ignore":
            rows.append(dict(id=t["id"], tier=tier, obs=t["obs"], matched=len(hit), why=t.get("why")))
            continue
        if tier == "cost":
            for i in hit:
                ty = QT.type_of(obs[i])
                if ty not in QT.COST_TYPES:
                    raise IntentError(
                        f"term {t['id']}: a cost prices rate x value, and observation {obs[i]['id']} "
                        f"({obs[i].get('label') or ''}) is a {ty.__name__ if ty else 'untyped quantity'}, not one of "
                        f"{[c.__name__ for c in QT.COST_TYPES]}: hold it to a limit with a side (tier 'limit' with "
                        f"'max' or 'min' and a rate), or price a magnitude kind")
        # a cost's value from before its kind was typed (a stored signed drop.rail) may be negative: invalid for this
        # term (checked on a copy; the row and the other terms see it as stored), never a reward
        neg = {i for i in hit if tier == "cost" and not obs[i].get("invalid")
               and QT.check(dict(obs[i]), strict=False).get("invalid")}
        agg = t.get("agg", "cvar20" if tier == "cost" else "worst")
        combine = t.get("combine", "sum" if tier == "cost" else "each")
        bound, side_ = None, None
        if "max" in t or "min" in t:
            side_ = "max" if "max" in t else "min"
            bound, dim = U.quantity(t[side_])
        else:
            dim = ""
        r = None
        if "rate" in t:
            r, rdim = U.rate(t["rate"], cur)
        inst = []
        bad = sorted({obs[i]["scope"].get("source") or obs[i].get("label") or obs[i]["id"] for i in hit
                      if obs[i].get("invalid") or i in neg})
        if bad:
            # an observation the evaluator marks invalid (a cell's L_loop that is no inductance, a value its type
            # forbids) is no value: the term is incomplete for it, never priced with it
            hit = [i for i in hit if not obs[i].get("invalid") and i not in neg]
        for i in hit:
            ob = obs[i]
            vals = _in(ob, dim) if dim else ob["values"]
            inst.append((_agg(vals, agg, side_), ob))
        row = dict(id=t["id"], tier=tier, obs=t["obs"], where=t.get("where"), matched=len(hit), agg=agg,
                   why=t.get("why"), source=t.get("source"))
        if bound is not None and not t.get("source"):
            # a bound nobody sourced (a datasheet, a standard, a measurement): priced as the intent says, but
            # marked, so the commander can see which limits are its own guesses
            row["assumed"] = True
        if t["id"] in lost:
            row["overridden_by"] = sorted(lost[t["id"]])          # more specific terms price those observations
        gap = _gap(t, missing, opened) + [f"{b}: invalid" for b in bad]
        if ev.get("scope") == "losses":
            out_ = [k for k in KINDS if fnmatch.fnmatch(k, t["obs"]) and k not in SCOPE_LOSSES]
            if out_:
                gap = gap + [f"scope losses: {k}" for k in out_]      # not evaluated in this scope: never a zero
        if gap:
            # a source this term could see was not computed (open copper): the value below covers only the
            # sources that were; it is reported, never priced, and never read as zero
            row.update(incomplete=True, not_computed=gap)
        if not inst:
            if tier == "hard" and not gap and t["id"] not in lost:
                # An explicit requirement on a controller cannot be
                # discharged by an observation on its external switch.
                row.update(incomplete=True, not_computed=["no matching observation"])
                status.setdefault("unmatched_hard", []).append(t["id"])
            row.update(note=("every observation it matched is priced by a more specific term" if t["id"] in lost
                             else "matched no observation on this board")
                       + ("" if not gap else " (its sources were not computed)"))
            rows.append(row)
            continue
        unit_ = dim or inst[0][1]["unit"]
        if unit_ == "C" and inst[0][1]["unit"] == "K":
            unit_ = "K"                                           # a bound in °C on a rise: shown as a rise
        if r is not None and rdim != unit_ and not (rdim == "dB" and unit_ in U.LOG) \
                and not (rdim == "K" and unit_ == "C"):          # per K = per °C
            raise IntentError(f"term {t['id']}: rate '{t['rate']}' is per {rdim}, the quantity is in {unit_}")
        if combine == "sum":
            val = sum(v for v, _ in inst)
            dom = max(inst, key=lambda x: x[0])
        else:
            dom = (max if side_ != "min" else min)(inst, key=lambda x: x[0])
            val = dom[0]
        shown = (lambda x: f"{x:.4g} C") if inst[0][1]["unit"] == "C" else (lambda x: U.fmt(x, unit_))
        row.update(value=shown(val), dominant=dom[1].get("label"), rests_on=_rests(dom[1], ev))
        op_ = sorted({ob["scope"].get("source") for _, ob in inst if ob.get("open")})
        if op_:
            row["open_cells"] = op_                  # priced at their caps (haslam.excite.evaluate.open_cell_observations)
        f_hz = [f for f in (dom[1].get("f_Hz") or []) if f is not None]   # a DC observation has no frequency
        if f_hz:
            row["f_MHz"] = round(max(f_hz) / 1e6, 1)
        contrib = 0.0
        if bound is not None:
            excess = [(v - bound) if side_ == "max" else (bound - v) for v, _ in inst]
            if combine == "sum":
                excess = [(val - bound) if side_ == "max" else (bound - val)]
            over = [max(0.0, e) for e in excess]
            row.update(limit=f"{side_} {t[side_]}", met=all(o <= 0 for o in over),
                       margin=U.fmt(-max(excess), unit_))
            if tier == "hard":
                h = sum(o / max(abs(bound), 1e-30) for o in over)
                row["hard"] = round(h, 6)
                hard += 0.0 if gap else h
            elif tier == "limit":
                contrib = r * sum(over)
        if tier == "cost":
            contrib = r * val
        if tier in ("limit", "cost"):
            row["contribution"] = round(contrib, 4)
            if not gap:
                if tier == "limit":
                    limit += contrib
                else:
                    cost += contrib
        rows.append(row)
    total = limit + cost
    for row in rows:
        if "contribution" in row and not row.get("incomplete"):
            row["share"] = round(row["contribution"] / total, 3) if total > 0 else 0.0
    status["tiers"] = dict(hard=round(hard, 6), limit=round(limit, 4), cost=round(cost, 4))
    status["terms"] = rows
    status["incomplete_terms"] = [r["id"] for r in rows if r.get("incomplete")]
    status["assumed_limits"] = [r["id"] for r in rows if r.get("assumed")]
    if missing:
        status["why_incomplete"] = (f"uncomputed sources {missing}: the tiers count only the terms none of those "
                                    f"sources could feed; {status['incomplete_terms']} are reported, not priced")
    if status.get("unmatched_hard"):
        status["complete"] = False
        reason = "No matching observation for hard requirements " + ", ".join(status["unmatched_hard"])
        status["why_incomplete"] = " ".join(filter(None, (status.get("why_incomplete"), reason)))
    # what nobody asked about, largest against its old reference first
    un = []
    for i, ob in enumerate(obs):
        if i in claimed:
            continue
        ref = (ob.get("reference") or {}).get("value")
        w = max(ob["values"])
        un.append(dict(obs=ob["id"], label=ob.get("label"), worst=U.fmt(w, ob["unit"]),
                       reference=U.fmt(ref, ob["unit"]) if ref else None,
                       ratio=round(w / ref, 3) if ref else None, basis=(ob.get("reference") or {}).get("basis")))
        if ob.get("implausible"):
            un[-1]["implausible"] = ob["implausible"]
    un.sort(key=lambda x: (not x.get("implausible"), -(x["ratio"] or 0)))
    status["unclaimed"] = un
    # observations priced at their cap (implausible: noise beyond half the rail), with why
    status["implausible"] = [dict(label=ob.get("label"), id=ob.get("id"), capped_at=ob.get("capped_at"),
                                  worst=max((v for v in ob.get("values") or []), default=None), why=ob["implausible"])
                             for ob in obs if ob.get("implausible")]
    status["open_cells"] = [dict(source=c["source"], why=c["why"],
                                 priced=sorted({r["id"] for r in rows if c["source"] in (r.get("open_cells") or [])}))
                            for c in ev.get("open_cells") or []]
    # each switching cell's hot-loop primaries (haslam.excite.hotloop): L_loop, R_loop at f_sw and its harmonics, the
    # overshoot peak, or its state (open, not computed); reported for cell-by-cell comparison, not priced here
    status["cells"] = [{k: c.get(k) for k in ("cell", "source", "state", "why", "L_loop_nH", "R_loop_mohm",
                                               "R_harmonics", "overshoot_V", "global") if k in c}
                       for c in ev.get("cells") or []]
    status["questions"] = _questions(ev, intent, obs, rows)
    return status


def _rests(ob, ev):
    """The ledger priors behind an observation's source (what the commander could supply)."""
    src = (ob.get("scope") or {}).get("source")
    return [f"{q['subject']} {q['name']} {q['lo']:.3g}..{q['hi']:.3g} {q['unit']}" for q in ev.get("questions", [])
            if src and q["subject"] in src][:4]


EXPORT_QUESTIONS = 16      # connector-export questions listed by name in status (the rest summed in one)


PRIOR_QUESTIONS = 8         # subjects on class values asked about one by one in status (the rest named in one line)


def _nearness(subject, obs):
    """The largest value over reference among the observations an assumption feeds: an aggressor's own, a part's or every temperature, a load's
    drops."""
    head, _, rest = subject.partition(":")

    def fed(o):
        sc = o.get("scope") or {}
        if head == "heat":
            return o["id"].startswith("temp.") and rest in ("", sc.get("part"))
        if head == "victim":
            return sc.get("observer") == subject
        if head == "dc":
            return o["id"] == "drop.rail"
        return (sc.get("source") or "").endswith(subject)
    return max((max(o["values"]) / o["reference"]["value"] for o in obs if (o.get("reference") or {}).get("value") and fed(o)), default=0.0)


def _short(basis):
    """A value's basis as a question tells it: without the address of a sheet, the count of the records, and what settles it, which the
    question says itself. The whole basis stays with the evaluation's question."""
    basis = re.sub(r"\s*https?://[^\s)]+", "", basis)
    basis = re.sub(r" by \d+ records? of \d+ series(?:, \d+ near)?(?: \([^)]*\))?", "", basis)
    return re.sub(r"[;,] its part number, or [^;]* settles it", "", basis)


def _prior_question(subject, qs):
    from .facts import fact_field
    first = {}                                      # a basis that holds for several of them is told once
    for q in qs:
        first.setdefault(q["basis"], q["name"])
    why_ = lambda q: _short(q["basis"]) if first[q["basis"]] == q["name"] else f"as {first[q['basis']]}"           # noqa: E731
    said = [f"{q['name']} {q['lo']:.3g}" + (f" .. {q['hi']:.3g}" if q["hi"] > q["lo"] else "") + f" {q['unit']}".rstrip() + f" ({why_(q)})" for q in qs]
    fields = {q["name"]: fact_field(subject, q["name"]) for q in qs}
    part = list(dict.fromkeys(f for q in qs for f in q.get("settled_by") or []))
    have, none = [f for f in fields.values() if f], [q["name"] for q in qs if not fields[q["name"]] and not q.get("settled_by")]
    ask = f"{subject}: haslam ASSUMED, nobody stated: " + "; ".join(said) + "."
    if have:
        ask += " If you know " + ("it" if len(qs) == 1 else "any of them") + f", state {', '.join(have)}."
    if part:
        why = ["its semiconductor: \"silicon\", \"SiC\" or \"GaN\""] * any(f.endswith("technology") for f in part) + [
            "its rated current in A: the package alone tells little"] * any(f.endswith("rated_A") for f in part)
        ask += f" Which part it is settles {', '.join(q['name'] for q in qs if q.get('settled_by'))}: state {' or '.join(part)}" + (f" ({'; '.join(why)})." if why else ".")
    if none:
        ask += f" No fact states {', '.join(none)} by itself."
    return dict(id=f"Q-{subject}", ask=ask, fields=have + part, assumed={q["name"]: [q["lo"], q["hi"], q["unit"]] for q in qs}, schema={"type": "object"})


def _questions(ev, intent, obs, rows):
    qs = []
    env = intent.get("environment") or {}
    if any(o["id"] == "cable_cm.v" for o in obs) and "cables" not in env:
        conns = sorted({c for o in obs if o["id"] == "cable_cm.v" for c in o["scope"].get("connectors", [])})
        qs.append(dict(id="Q-cables", ask=f"Which of {', '.join(conns)} carry cables in use, and how long? "
                       "(environment.cables: [{connector, length_m}]); until then cable emissions are not judged.",
                       schema={"type": "array"}))
    # inductors whose value field states none (haslam.excite.models.inductance_questions): one by one on a converter, whose
    # ripple and losses follow it; the others together
    un = [q for q in ev.get("questions", []) if q.get("kind") == "unstated_inductance"]
    for q in [q for q in un if q["converter"]]:
        qs.append(dict(id=f"Q-value-{q['subject']}", kind=q["kind"], ask=q["ask"], field=q["field"], schema={"type": "string"}))
    rest = [q for q in un if not q["converter"]]
    if rest:
        qs.append(dict(id="Q-value-inductors", kind="unstated_inductance", field=[q["field"] for q in rest], schema={"type": "object"},
                       ask=rest[0]["ask"] if len(rest) == 1 else
                       f"What are the inductances of {', '.join(q['subject'] for q in rest)}? Their value fields state none "
                       f"({rest[0]['basis']}); state them in the parts' value fields."))
    # parts whose value field holds a part number or a body size (haslam.excite.models.unstated_questions): one per text
    for q in [q for q in ev.get("questions", []) if q.get("kind") == "unstated_value"]:
        qs.append(dict(id=f"Q-value-{q['subject'].split(',')[0]}", kind=q["kind"], ask=q["ask"], field=q["field"], schema={"type": "string"}))
    # buses of external switches at an assumed voltage (haslam.excite.params.assumed_bus_questions): before every load, one per rail, and
    # before the cables when the bus moves the total more than the cables' whole share of it (at the typical point)
    from haslam.excite.harm import phi
    cable = sum(phi(o["u"][0]) for o in obs if o["id"] == "cable_cm.v" and o.get("u"))
    ahead = []
    for q in {q["field"]: q for q in ev.get("questions", []) if q.get("kind") == "assumed_bus"}.values():
        row = dict(id=f"Q-bus-{q['cell']}", kind="assumed_bus", ask=q["ask"], field=q["field"], assumed_V=q["assumed_V"],
                   band_V=q["band_V"], basis=q["basis"], priority=q["priority"],
                   schema={"oneOf": [{"type": "number"}, {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2}]})
        (ahead if q.get("swing", 0.0) is None or q.get("swing", 0.0) > cable else qs).append(row)
    qs = ahead + qs
    # converter stages the DC plan ran at an assumed load (haslam.excite.dc.assumed_load_questions): first, each by
    # name, with the value, its basis (fraction x the weakest part's rating, the role) and the facts key to state
    for q in sorted([q for q in ev.get("questions", []) if q.get("kind") == "assumed_load"], key=lambda q: q["cell"]):
        qs.append(dict(id=f"Q-load-{q['cell']}", kind="assumed_load", ask=q["ask"], field=q["field"], also=q.get("also"),
                       assumed_A=q["assumed_A"], band_A=q.get("band_A"), basis=q.get("basis"), role=q.get("role"),
                       rating_A=q.get("rating_A"), priority=q.get("priority"),
                       schema={"oneOf": [{"type": "number", "minimum": 0},
                                         {"type": "array", "items": {"type": "number", "minimum": 0},
                                          "minItems": 2, "maxItems": 2}]}))
    # connector exports the DC plan assumed at 1 % of their rating (haslam.excite.dc.export_questions): each one
    # asked by name, likely-different ones first; they never block, the assumed value stands until answered
    ex = [q for q in ev.get("questions", []) if q.get("kind") == "export_current"]
    for q in sorted(ex, key=lambda q: (q.get("priority") != "high", q["ref"], q["rail"]))[:EXPORT_QUESTIONS]:
        qs.append(dict(id=f"Q-export-{q['ref']}-{q['rail']}", kind="export_current", ask=q["ask"], field=q["field"],
                       also=q.get("also"), assumed_A=q["assumed_A"], rating_A=q["rating_A"], band_A=q.get("band_A"),
                       priority=q.get("priority"), might_differ=q.get("might_differ") or [],
                       schema={"oneOf": [{"type": "number", "minimum": 0},
                                         {"type": "array", "items": {"type": "number", "minimum": 0},
                                          "minItems": 2, "maxItems": 2}]}))
    if len(ex) > EXPORT_QUESTIONS:
        qs.append(dict(id="Q-export-more", kind="export_current", schema={"type": "object"},
                       ask=f"{len(ex) - EXPORT_QUESTIONS} more connector exports are assumed at 1 % of their rating "
                           f"(the evaluation's questions, kind export_current); state parts.<ref>.I_A for any that "
                           f"carry more."))
    # a series part's own current: its field and band are the question
    for q in [q for q in ev.get("questions", []) if q.get("kind") == "series_current"]:
        qs.append(dict(id=f"Q-{q['subject']}-{q['name']}", kind=q["kind"], field=q["field"], ask=q["ask"], basis=q["basis"], band_A=[q["lo"], q["hi"]],
                       schema={"type": "number", "minimum": 0, "maximum": q["hi"]}))
    # class values nobody replaced: one question a subject, the one behind the quantity nearest to (or farthest over) its reference first
    by = {}
    for q in ev.get("questions", []):
        if q.get("kind") not in ("export_current", "assumed_load", "series_current", "unstated_inductance", "unstated_value", "assumed_bus"):
            by.setdefault(q["subject"], []).append(q)
    asked = [_prior_question(s, by[s]) for s in sorted(by, key=lambda s: -_nearness(s, obs))]
    first = [q for q in asked if q["fields"]][:PRIOR_QUESTIONS]
    qs += first
    if rest := [q["id"][2:] for q in asked if q not in first]:
        qs.append(dict(id="Q-more", schema={"type": "object"}, ask="haslam's class values also stand for " + ", ".join(rest)
                       + ": farther from their limits than the above, or stated by no fact (the evaluation's questions)"))
    return qs


def _legacy(ev, status):
    """The evaluator's own total from the observations' u (regression: equals ev['total']['robust'])."""
    from haslam.excite import harm as HA
    obs = [o for o in ev.get("observations") or [] if o.get("u")]
    n = len(obs[0]["u"]) if obs else 0
    tot = [sum(HA.price("overshoot" if HA.on_rating(o) else o.get("id"), o["u"][c]) for o in obs) for c in range(n)]
    status["tiers"] = dict(hard=0.0, limit=0.0, cost=round(HA.robust(tot)[0], 2) if tot else 0.0)
    status["terms"] = [dict(id="L1", tier="cost", obs="*", matched=len(obs), agg="cvar20", value=status["tiers"]["cost"],
                            why="legacy/u: sum of the margin price of u per corner, worst fifth")]
    return status


DC_KINDS = ("loss.copper", "drop.rail", "heat.track", "loss.part", "temp.junction", "temp.rise")      # the DC band's observations


# what an evaluation of scope "losses" observes (haslam.excite.evaluate.SCOPE_KINDS)
SCOPE_LOSSES = ("overshoot.peak", "loss.loop", "loss.loop_ac", "loss.swnode", "loss.copper", "loss.copper_ac",
                "loss.part", "drop.rail", "heat.track", "temp.junction", "temp.rise")

# the kinds an open cell is observed in (at their caps), and loss.swnode, which needs no closed loop: a term on
# these alone is complete for an open cell
OPEN_KINDS = ("overshoot.peak", "loss.loop", "loss.loop_ac", "loss.swnode")


def _gap(t, missing, opened=()):
    """The uncomputed sources ("dc" for the DC band, "observer:<name>" for an open victim, else an aggressor's name)
    this term could have seen. An open
    cell (`opened`) is no gap for a term on OPEN_KINDS only: its observations there are explicit, at their caps."""
    if not missing:
        return []
    kinds = [k for k in KINDS if fnmatch.fnmatch(k, t["obs"])]
    pat = (t.get("where") or {}).get("source")
    pats = pat if isinstance(pat, list) else [pat] if pat else []
    out = []
    if ("thermal" in missing and any(k in ("loss.copper", "drop.rail", "loss.part", "temp.junction", "temp.rise") for k in kinds)
            and (not pats or any(fnmatch.fnmatch("dc", p) for p in pats))):
        out.append("thermal")
    if "loss.loop_ac" in kinds:
        out.extend(s for s in missing if s.startswith("harmonics:")
                   and (not pats or any(fnmatch.fnmatch(s.removeprefix("harmonics:"), p) for p in pats)))
    # an observer whose own net is open: a gap in what is observed at it, from any source, and in nothing else
    wo = (t.get("where") or {}).get("observer")
    wo = wo if isinstance(wo, list) else [wo] if wo else []
    if any(k not in DC_KINDS and k not in OPEN_KINDS and not k.startswith("loss.") for k in kinds):
        out.extend(s for s in missing if s.startswith("observer:")
                   and (not wo or any(fnmatch.fnmatch(s.removeprefix("observer:"), p) for p in wo)))
    missing = [s for s in missing if s != "thermal" and not s.startswith(("harmonics:", "observer:"))]
    if all(k in OPEN_KINDS or k == "loss.copper_ac" for k in kinds if k not in DC_KINDS):
        # only a switching cell (a source named cell:..., its ripple ripple:...) has these observations
        cell_only = [k for k in kinds if k not in DC_KINDS]
        missing = [s for s in missing if s == "dc" or (s.startswith("cell:") and s not in opened)
                   or (s.startswith("ripple:") and "loss.copper_ac" in cell_only)]
    else:
        missing = [s for s in missing if not s.startswith("ripple:") or "loss.copper_ac" in kinds]
    if "dc" in missing and any(k in DC_KINDS for k in kinds):
        out.append("dc")
    ac = [s for s in missing if s != "dc"]
    if ac and any(k not in DC_KINDS for k in kinds):
        out += [s for s in ac if not pats or any(fnmatch.fnmatch(s, p) for p in pats)]
    return out


def _capped(ob):
    """An implausible observation (haslam.excite.observe.implausible) with its values clipped at its cap:
    cap_V, or for an evaluation from before that field, half the rail its reason names."""
    if not ob.get("implausible"):
        return ob
    if ob.get("cap_values"):                     # a per-corner cap (haslam.excite.evaluate.LOOP_LOSS_FRAC of V I)
        cv = ob["cap_values"]
        return dict(ob, values=[min(v, c) if c > 0 else v for v, c in zip(ob.get("values") or [], cv)],
                    capped_at=max(cv))
    cap = ob.get("cap_V")
    if cap is None:
        m = re.search(r"exceeds (\d+)% of its ([0-9.eE+-]+) V rail", ob["implausible"])
        # the rail's magnitude: a negative rail ("-5 V rail") caps its noise at +2.5 V, never at a negative voltage
        cap = (QT.type_of(ob) or QT.Magnitude).cap(float(m.group(1)) / 100 * float(m.group(2))) if m else None
    if cap is None:
        return ob
    return dict(ob, values=[min(v, cap) for v in ob.get("values") or []], capped_at=cap)


def key(status, terms=None):
    """The ranking key: hard violations first, then limit cost plus cost (smaller is better). With `terms`
    (ids), only those terms count: comparing layouts of one board on the terms complete for all of them."""
    t = status.get("tiers")
    if t is None or (terms is None and status.get("unmatched_hard")):
        return (math.inf, math.inf)
    if terms is None:
        return (t["hard"], t["limit"] + t["cost"])
    rows = [r for r in status.get("terms") or [] if r["id"] in terms]
    return (sum(r.get("hard", 0.0) for r in rows), sum(r.get("contribution", 0.0) for r in rows))


def common_terms(statuses):
    """The term ids complete in every status (a term one layout could not compute is left out for all)."""
    ids = [{r["id"] for r in s.get("terms") or [] if not r.get("incomplete")} for s in statuses]
    return set.intersection(*ids) if ids else set()
