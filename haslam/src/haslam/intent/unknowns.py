# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Which unidentified part matters: what the terms of an intent would be with each part it could be, and the question that settles it.

haslam.excite.unknowns groups the parts known by value and body alone. For each group this module takes PARTS of the parts it could be
(haslam.parts.generic_joint: whole records, so an ESR comes with its ESL) and prices each through the intent, without a field solve: an
inductor's winding from the heat band at both ends of its range (the evaluation's `unknowns`), a capacitor by the advisor's circuit what-if.
A limit that some of them keep and others break is what the part number decides. An inductor's saturation current is read against the peak
current of its converter: no term judges it, and the text says so.

`advise` returns one entry a group that matters (kind facts.part), one line on those that change nothing, and one targeted re-solve for the
capacitors that carry a converter's switched current, which the what-if cannot judge."""
from __future__ import annotations

import math
import re
from itertools import permutations

import numpy as np
from shapely import affinity
from shapely.geometry import box
from shapely.ops import unary_union

from haslam.circuit import values
from haslam.excite import unknowns as UN
from haslam.parts import generic as G
from haslam.parts import generic_joint as J

PARTS = round(1 / G.TAIL)            # each stands for as large a share of the population as the tail an estimate's range leaves out
SHOWN = dict(DCR=(1e3, "mOhm", "DCR"), ESR=(1e3, "mOhm", "ESR"), ESL=(1e9, "nH", "ESL"), k=(1.0, "of its nominal C", "C at its DC bias"),
             Isat=(1.0, "A", "saturation current (30 % drop)"))
WORDS = dict(inductor="inductor", capacitor="capacitor")


def _show(q, v):
    s, unit, _ = SHOWN[q]
    return f"{v * s:.3g} {unit}"


NO_RECORD = "one the library has no record of settles nothing, and the assumptions say so"


def candidates(row):
    """(PARTS dicts {quantity: SI value} by rising first quantity, whether they are the records' population) of a group: without a population
    the two ends of each range together, which have no share."""
    ask, names = row["ask"], list(row["ask"]["quantities"])
    pop = J.draws(ask["kind"], ask["facts"], tuple(q for q, _ in ask["quantities"].values()), same=ask["same"], shares=ask.get("shares") or ())
    if pop:
        V = pop.complete().at((np.arange(PARTS) + .5) / PARTS)
        out = []
        for v in V:
            d = {}
            for n, x in zip(names, v):
                unit = ask["quantities"][n][1]
                if n == "k" and np.isnan(x) and isinstance(ask["same"], tuple):
                    d[n] = 1.0                              # a class 1 chip keeps its capacitance
                elif not np.isnan(x):
                    d[n] = float(x * unit if unit else 1 / (1 + x))
            out.append(d)
        if all(n in d for d in out for n in row["quantities"]):
            return out, True
    return [{n: q[e] for n, q in row["quantities"].items()} for e in ("lo", "hi")], False


def _at(row, ref, d):
    """A candidate's values for one part of the group: k at that part's own bias, at the same place in its range as at the first part's."""
    own, first = row["of"][ref], row["quantities"]
    out = {n: v for n, v in d.items() if n in own}
    if "k" in out and own["k"] != first["k"]:
        a, b = first["k"], own["k"]
        x = math.log(out["k"] / a["lo"]) / math.log(a["hi"] / a["lo"])
        out["k"] = min(b["lo"] * (b["hi"] / b["lo"]) ** x, 1.0)
    return out


def edits(row, d):
    return [f"model:{r}:" + ":".join(f"{n}={v:.4g}" for n, v in _at(row, r, d).items()) for r in row["refs"]]


def _state(st):
    """{limit: (it holds, value as text, what it asks)} of a status: its terms with a bound, and the evaluator's references no term asks about."""
    out = {}
    for r in st.get("terms") or []:
        if "met" in r and not r.get("incomplete"):
            out["term", r["id"]] = r["met"], r.get("value"), f"{r['id']} ({r['obs']} {r['limit']}; {r.get('dominant')})"
    for u in st.get("unclaimed") or []:
        if u.get("ratio"):
            out["reference", u["obs"], u["label"]] = u["ratio"] <= 1, u["worst"], f"{u['label']} within {u['reference']}, which no term asks for"
    return out


def _side(cands, holds, names):
    """(quantity, 'max' or 'min', value of the last candidate that holds, value of the first that does not) where one quantity alone tells
    the parts that hold from the others, else None."""
    for n in names:
        yes, no = [d[n] for d, h in zip(cands, holds) if h], [d[n] for d, h in zip(cands, holds) if not h]
        if max(yes) < min(no):
            return n, "max", max(yes), min(no)
        if min(yes) > max(no):
            return n, "min", min(yes), max(no)
    return None


def _round(v, side):
    """Two figures, to the safe side."""
    e = 10.0 ** (math.floor(math.log10(v)) - 1)
    return (math.floor if side == "max" else math.ceil)(v / e * (1 + 1e-12 if side == "max" else 1 - 1e-12)) * e


def judge(row, price, cands, exact):
    """What the candidates do to the intent: dict(total (low, high), decides [{what, holds, values, need}]). price(candidate) -> (status, key);
    exact: any value may be priced, so a requirement is found between two candidates."""
    done = [price(d) for d in cands]
    totals = [k[1] for _, k in done]
    states = [_state(st) for st, _ in done]
    out = []
    for k in states[0]:
        holds = [s[k][0] for s in states if k in s]
        if len(holds) < len(states) or all(holds) or not any(holds):
            continue
        side = _side(cands, holds, row["quantities"])
        need = None
        if side:
            n, way, good, bad = side
            for _ in range(8 if exact else 0):
                mid = math.sqrt(good * bad)
                if _state(price({n: mid})[0]).get(k, (False,))[0]:
                    good = mid
                else:
                    bad = mid
            need = dict(quantity=n, side=way, value=_round(good, way))
        by = sorted(range(len(done)), key=lambda i: (holds[i], -totals[i]))
        out.append(dict(limit=k[0], what=states[0][k][2], holds=round(float(np.mean(holds)), 3), need=need, values=(states[by[-1]][k][1], states[by[0]][k][1])))
    out.sort(key=lambda d: (d["limit"] != "term", d["holds"]))
    return dict(total=(min(totals), max(totals)), decides=out)


def _heat_price(pr, moves, row):
    """The price of a winding resistance: every heat observation it moves, in proportion below and above the value the evaluation took."""
    q = row["quantities"]["DCR"]
    at = {(o["id"], (o.get("scope") or {}).get("part")): i for i, o in enumerate(pr.ev["observations"])}
    mine = [(at[m["id"], m["part"]], m) for m in moves if (m["id"], m["part"]) in at]

    def price(d):
        x = d["DCR"] - q["typ"]
        end, share = ("lo", x / (q["lo"] - q["typ"])) if x < 0 and q["lo"] < q["typ"] else ("hi", x / (q["hi"] - q["typ"]) if q["hi"] > q["typ"] else 0.0)
        return pr.price({i: [v + share * y for v, y in zip(pr.ev["observations"][i]["values"], m[end])] for i, m in mine})
    return price


def _carriers(wi, cir, specs):
    """The aggressors whose current the edited parts carry, so that the what-if on stored potentials does not hold for them (CARRY_MAX)."""
    from .advise import CARRY_MAX
    bands = {}
    for idx in wi.by_observer.values():
        for i in idx:
            ob = wi.obs[i]
            bands.setdefault(ob["scope"]["source"], {ob["transfer"][b]["f_Hz"] for b in ("fund", "edge")})
    return {s for s, fs in bands.items() if max(cir.carried(specs, s, f) for f in fs) > CARRY_MAX}


def _peak(cir, corners, refs):
    """(the largest peak current of the converters these inductors serve over the points, that converter's source), (None, None) where unknown."""
    from haslam.excite import ripple as RP
    out = [(max(c.get("I_pk_A") or 0.0 for c in corners[s.name]), s.name) for s in cir.srcs
           if s.kind == "cell" and corners.get(s.name) and RP.inductor_elem(cir.bd, cir.brief, s)[1] in refs]
    out = [x for x in out if x[0] > 0]
    return max(out, default=(None, None))


def _meets(value, need):
    return value is not None and (value <= need["value"] if need["side"] == "max" else value >= need["value"])


CHIP_RX = re.compile(r"(\d{4}) \(\d{4} metric\)")          # a chip capacitor's record: 0805 (2012 metric)


def fits(fp, rec):
    """Whether the part of a library record goes on the footprint `fp` as it is on the board. A chip by its size code. Any other part needs its body
    inside the courtyard and, terminal by terminal, more of the maker's land and the board's pad in common than not; without a land pattern or a
    courtyard nothing shows that it fits."""
    package = rec.get("package") or {}
    size, chip = values.package(fp.lib_id).size, CHIP_RX.match(str(package.get("name")))
    if size and chip:
        return size == chip[1]
    room = unary_union(fp.courtyard or fp.body or [])
    if any(p.drill for p in fp.pads):                       # the records' lands are for surface mounting
        return False
    lands, pads = {}, {}
    for pin, x, y, w, h in package.get("lands_mm") or []:
        lands.setdefault(str(pin), []).append(box(x - w / 2, y - h / 2, x + w / 2, y + h / 2))
    for p in fp.pads:
        w, h = p.size
        pads.setdefault(p.number, []).append(affinity.rotate(box(p.lx - w / 2, p.ly - h / 2, p.lx + w / 2, p.ly + h / 2), -p.lrot, origin=(p.lx, p.ly)))
    if room.is_empty or not package.get("body_mm") or not lands or len(lands) != len(pads) or len(lands) > 4:
        return False
    lands, pads = [unary_union(v) for v in lands.values()], [unary_union(v) for v in pads.values()]
    middle = lambda gs: box(*unary_union(gs).bounds).centroid                       # noqa: E731
    a, b = middle(lands), middle(pads)
    l, w = package["body_mm"][:2]
    slack = 1e-6
    for turn in (0, 90, 180, 270):
        to = lambda g: affinity.translate(affinity.rotate(g, turn, origin=a), b.x - a.x, b.y - a.y)          # noqa: E731, B023
        if room.envelope.buffer(slack).covers(to(box(-l / 2, -w / 2, l / 2, w / 2))) and any(
                all(p.intersection(q).area > .5 * p.union(q).area for p, q in zip(pads, order)) for order in permutations([to(g) for g in lands])):
            return True
    return False


def records(row, needs, fps, most=3):
    """Up to `most` real parts of this value that meet every need and fit every footprint of `fps` (`fits`), the nearest body first: ([(text, mpn)],
    how many meet the needs but do not fit). A record silent on a need is left out."""
    ask = row["ask"]
    facts, qs = ask["facts"], ask["quantities"]
    value, body = ("inductance_uH", "side_mm") if row["kind"] == "inductor" else ("capacitance_uF", "area_mm2")
    found = {}
    for r in G.rows(ask["kind"]):
        if not r.get(value) or abs(r[value] / facts[value] - 1) > .01 or ask["same"] and r.get("same") not in (ask["same"] if isinstance(ask["same"], tuple) else (ask["same"],)) \
                or facts.get("rated_V") and (r.get("rated_V") or 0) < facts["rated_V"] or not (r.get(body) and facts.get(body)):
            continue
        have = {}
        for n, (q, unit) in qs.items():
            if r.get(q) and (unit or r["bias_V"] >= (facts.get("bias_V") or 0)):
                have[n] = r[q] * unit if unit else 1 / (1 + r[q])
        old = found.setdefault(r["mpn"], (r, {}))[1]
        for n, v in have.items():
            old[n] = max(v, old.get(n, 0.0)) if n == "k" else v          # (the row at the bias next above the part's own)
    out = []
    for r, have in found.values():
        if all(_meets(have.get(n["quantity"]), n) for n in needs):
            size = r[body] if row["kind"] == "inductor" else math.sqrt(r[body])
            out.append((abs(math.log(r[body] / facts[body])), r["mpn"],
                        f"{r['mpn']} ({r['maker']}, body about {size:.2g} mm, " + ", ".join(f"{SHOWN[n['quantity']][2]} {_show(n['quantity'], have[n['quantity']])}"
                                                                                              for n in needs) + ")"))
    real, no = [], 0
    for _, m, t in sorted(out):
        hit = G.named(ask["kind"], m)
        if hit and all(fits(f, hit[1]) for f in fps):
            real.append((t, m))
        else:
            no += 1
    return real[:most], no


def _choices(row):
    """What parts.<ref>.technology may say of a group."""
    return G.KINDS["inductor"] if row["kind"] == "inductor" else ("polymer", "electrolytic")


def _names(refs):
    return ", ".join(refs) if len(refs) < 6 else f"{', '.join(refs[:5])} and {len(refs) - 5} more"


def _merge(needs):
    """The tightest of several needs on one quantity."""
    out = {}
    for n in needs:
        k = n["quantity"], n["side"]
        if k not in out or (n["value"] < out[k]["value"]) == (n["side"] == "max"):
            out[k] = n
    return list(out.values())


def _entry(row, cands, known, got, peak, cur, total0, fps):
    refs, one = row["refs"], len(row["refs"]) == 1
    decides, needs = list(got["decides"]) if got else [], []
    needs = [d["need"] for d in decides if d["need"]]
    lines = []
    ranges = "; ".join(f"{SHOWN[n][2]} {_show(n, q['typ'])} taken, {_show(n, q['lo'])} .. {_show(n, q['hi'])} possible" for n, q in row["quantities"].items())
    rec = row["ask"].get("record")
    lines.append(f"haslam ASSUMED, {f'the record of {rec} does not state it' if rec else 'nothing on the board states it'}: {ranges} (a range over comparable parts, not a value of this one)")
    sat = peak and peak["holds"] < 1
    of = "of the possible parts" if known else "of the two ends of the range"
    for d in decides:
        s = f"decides {d['what']}: holds for {d['holds']:.0%} {of}, value {d['values'][0]} at best .. {d['values'][1]} at worst"
        if d["need"]:
            s += f"; it holds with {SHOWN[d['need']['quantity']][2]} {'up to' if d['need']['side'] == 'max' else 'of at least'} {_show(d['need']['quantity'], d['need']['value'])}"
        lines.append(s)
    if sat:
        needs.append(dict(quantity="Isat", side="min", value=_round(peak["I"], "min")))
        lines.append(f"decides whether it saturates: the peak current of {peak['source']} is up to {peak['I']:.3g} A"
                     + (" at a load haslam assumed" if peak["assumed"] else "") + f", and {peak['holds']:.0%} of the possible parts keep their "
                     f"inductance there (30 % drop); no term judges this")
    if got:
        lo, hi = got["total"]
        lines.append(f"total over the possible parts: {lo:.4g} .. {hi:.4g} {cur} ({total0:.4g} with the assumed one)")
    fields = [f"facts.parts.{r}.mpn" for r in refs]
    lines.append(f"settled by another part whose record states it: {_names(fields)}" if rec else
                 f"settled by the part number: {_names(fields)} ({NO_RECORD})"
                 + (f"; or the winding resistance in ohm from its datasheet: {_names([f'facts.parts.{r}.DCR_ohm' for r in refs])}" if row["kind"] == "inductor" else ""))
    narrow = [f"facts.parts.{r}.technology" for r in refs] if row["ask"].get("technology") else []
    if narrow:
        q = "DCR" if row["kind"] == "inductor" else "ESR"
        each = "; ".join(f"{_show(q, a)}" + (f" .. {_show(q, b)}" if b > a else "") + f" if {t}" for t, (a, b) in row["ask"]["technology"].items())
        what = ("whether its coil has a magnetic core (power inductors, ferrite chips) or none (RF and air coils), which neither its text nor its size tells"
                if q == "DCR" else "whether it is a polymer or an aluminium electrolytic can, which its footprint does not tell")
        lines.append(f"narrowed by {what}: {_names(narrow)} = " + " or ".join(f'"{k}"' for k in _choices(row)) + f" ({q} {each})")
    needs = _merge(needs)
    if needs:
        want = " and ".join(f"{SHOWN[n['quantity']][2]} {'<=' if n['side'] == 'max' else '>='} {_show(n['quantity'], n['value'])}" for n in needs)
        real, no = records(row, needs, fps)
        none = (f"{no} records of this value meet it, none is known to fit the footprint: the requirement stands alone" if no else
                "No record of this value in the library is known to meet it")
        lines.append(f"if the part is still open, require {want}: " + (
            "then all of the above holds. " if all(d["need"] for d in decides) else "that settles only the lines above that name it. ") + (
            "Real parts of this value that meet it and fit the footprint: " + "; ".join(t for t, _ in real) if real else none))
    else:
        real = []
    question = f"which part {'is' if one else 'are'} {_names(refs)} ({row['value']}, {row['footprint']})?" + (
        "" if not narrow else " Or at least: with a magnetic core or without?" if row["kind"] == "inductor" else " Or at least: polymer or aluminium electrolytic?")
    if rec:
        question = f"does {_names(refs)} stay {rec} ({row['value']}, {row['footprint']}), whose record states no {' or '.join(SHOWN[n][2] for n in row['quantities'])}?"
    e = dict(kind="facts.part", key=f"facts.part:{row['text']}", parts=refs, remedy=question + ("" if rec else " The board does not say."), lines=lines,
             decides=[dict(d, values=list(d["values"])) for d in decides] + ([dict(limit="saturation", what="saturation", holds=peak["holds"], need=needs and next(
                 (n for n in needs if n["quantity"] == "Isat"), None))] if sat else []),
             require=needs, meets=[m for _, m in real], confidence=dict(level="first-order", basis="the possible parts priced without a field solve"),
             decide=dict(by="llm", question=question, needs=[dict(field=f, ask="the part number", unit="") for f in fields]
                         + [dict(field=f, ask=" or ".join(_choices(row)), unit="") for f in narrow]), applies="facts (intent)")
    if got:
        e["swing"] = round(got["total"][1] - got["total"][0], 4)
    return e


def _drawn(ev, board):
    """Entries for the switches and rectifiers the corners draw whole (haslam.excite.beliefs.Parts), from what the evaluation wrote on its
    observations: possible_parts, dict(text, holds)."""
    by = {}
    for o in ev.get("observations") or []:
        p = o.get("possible_parts")
        if p:
            by.setdefault(p["text"], []).append((p["holds"], o.get("label") or o["id"]))
    out = []
    for text, obs in by.items():
        own = {f.ref: values.part_text(f.value, f.lib_id, getattr(f, "fields", None)).strip() for f in board.footprints}
        own = {r: t for r, t in own.items() if f"{text} ".startswith(t + " ")}              # (the facts' words come after the board's)
        fps = [f for f in board.footprints if f.ref in own and len(own[f.ref]) == max(map(len, own.values()))]
        said = UN.same_part("", fps[0].value, fps[0].lib_id) if fps else text
        refs = sorted(f.ref for f in fps)
        fields = [f"facts.parts.{r}.mpn" for r in refs]
        amps = [s for f in fps for s in UN.settled_by(f.ref, own[f.ref]) if s.endswith("rated_A")]
        kinds = [s for f in fps for s in UN.settled_by(f.ref, own[f.ref]) if s.endswith("technology")]
        q = f"which part {'is' if len(refs) == 1 else 'are'} {_names(refs) or text} ({said})?"
        out.append(dict(kind="facts.part", key=f"facts.part:{text}", parts=refs, remedy=q + " The board does not say.",
                        lines=["haslam ASSUMED its values from comparable parts; nothing on the board states them"]
                        + [f"decides the evaluator's reference for {label}: holds for {h:.0%} of the possible parts" for h, label in sorted(obs)]
                        + [f"settled by the part number: {_names(fields)} ({NO_RECORD})"]
                        + [f"narrowed by its semiconductor, which its text does not tell: {_names(kinds)} = " + " or ".join(f'"{k}"' for k in G.KINDS["mosfet"])] * bool(kinds)
                        + [f"narrowed by its rated current in A, of which the package alone tells little: {_names(amps)}"] * bool(amps),
                        decides=[dict(limit="reference", what=label, holds=h, need=None) for h, label in sorted(obs)], require=[], meets=[],
                        confidence=dict(level="corners", basis="the evaluation's own points"),
                        decide=dict(by="llm", question=q, needs=[dict(field=f, ask="the part number", unit="") for f in fields]
                                    + [dict(field=f, ask=" or ".join(G.KINDS["mosfet"]), unit="") for f in kinds]
                                    + [dict(field=f, ask="rated current", unit="A") for f in amps]), applies="facts (intent)"))
    return out


def advise(pr, cir, wi, min_share):
    """The entries on the board's unidentified parts, those that decide a limit first. pr, cir, wi: haslam.intent.advise's pricer, circuit and
    what-ifs."""
    from .facts import NAMING, facts_of
    ev, corners, cur = pr.ev, pr.ev.get("corners") or {}, pr.base.get("currency", "")
    total0 = pr.key0[1] or 1e-30
    said = facts_of(pr.intent).get("parts") or {}
    applied = ev.get("named_parts") or {}
    moves = {u["text"]: u["moves"] for u in ev.get("unknowns") or []}
    loads = {q["cell"] for q in ev.get("questions") or [] if q.get("kind") == "assumed_load"}
    loads |= {q["subject"] for q in ev.get("questions") or [] if q["name"] == "I_A"}
    out, quiet, unjudged, stated, old, srcs = _drawn(ev, cir.b), [], [], [], [], set()
    for row in UN.rows(cir.bd, cir.b):
        name = f"{_names(row['refs'])} ({row['value']})"
        new = [r for r in row["refs"] if any((said.get(r) or {}).get(k) not in (None, (applied.get(r) or {}).get(k)) for k in NAMING)]
        if new:
            stated += new
        if len(new) == len(row["refs"]):
            continue
        cands, known = candidates(row)
        got = peak = None
        if row["kind"] == "inductor":
            if row["text"] not in moves:
                old.append(name)
            else:
                got = judge(row, _heat_price(pr, moves[row["text"]], row), cands, True)
            I, src = _peak(cir, corners, row["refs"])
            amps = [d.get("Isat", math.inf) for d in cands] if known and any("Isat" in d for d in cands) else [d["Isat"] for d in cands if "Isat" in d]
            if I and amps and not row["isat"] and (row["ask"]["facts"].get("rated_A") or 0) < I:
                peak = dict(I=I, source=src, holds=round(float(np.mean([a >= I for a in amps])), 3), assumed=any(src.endswith(x) for x in loads))
        elif wi is not None and wi.by_observer:
            obs = sorted(wi.by_observer)
            worst = max(cands, key=lambda d: d.get("ESL", 0.0) + d.get("ESR", 0.0))
            by = _carriers(wi, cir, edits(row, worst))
            if by:
                unjudged.append((row, cands))
                srcs |= by
                continue

            def price(d):
                st, key, _, _ = wi.run(edits(row, d), obs)
                return (st, key) if st is not None else (pr.base, pr.key0)
            got = judge(row, price, cands, False)
        else:
            unjudged.append((row, cands))
            continue
        if (got and (got["decides"] or got["total"][1] - got["total"][0] > min_share * total0)) or (peak and peak["holds"] < 1):
            out.append(_entry(row, cands, known, got, peak, cur, pr.key0[1], [f for f in cir.b.footprints if f.ref in row["refs"]]))
        elif name not in old:
            quiet.append(name)
    out.sort(key=lambda e: (not e["decides"], e["decides"] and e["decides"][0]["limit"] != "term", -e.get("swing", 0.0)))
    if quiet:
        out.append(dict(kind="none", key="parts.quiet", remedy="unidentified parts that decide nothing seen here, whichever they are (assumed values "
                        "stand, no answer needed): " + "; ".join(quiet)))
    if old:
        out.append(dict(kind="none", key="parts.old", remedy=f"unidentified inductors whose winding is not judged (the evaluation has no heat band at the "
                        f"ends of its range): {'; '.join(old)}"))
    if srcs:
        poor = [s for row, cands in unjudged for s in edits(row, {n: (min if n == "k" else max)(d[n] for d in cands) for n in row["quantities"]})]
        names = "; ".join(f"{_names(r['refs'])} ({r['value']})" for r, _ in unjudged)
        out.append(dict(kind="facts.part_check", key="facts.part_check", parts=[r for row, _ in unjudged for r in row["refs"]],
                        solve=dict(edits=poor, sources=sorted(srcs)),
                        remedy=f"not judged: {names}. Nobody states which parts they are, and they carry the switched current of {', '.join(sorted(srcs))}",
                        lines=["haslam ASSUMED their ESR, ESL and loss of capacitance; nothing on the board states them",
                               "one targeted re-solve" + (f" (less than the evaluation's {ev['seconds']:.0f} s)" if ev.get("seconds") else "") + " with all of "
                               "them at the poor end of their ranges, highest ESR and ESL and lowest C, tells whether they can matter: if every limit holds "
                               "there, their part numbers are hardly needed (a resonance can be worse between the ends)"],
                        confidence=dict(level="needs-solve", basis="they carry an aggressor's current: the copper's potentials change with them"),
                        decide=dict(by="llm", question="spend one targeted re-solve on them, or state their part numbers?",
                                    needs=[dict(field=f"facts.parts.{r}.mpn", ask="the part number", unit="") for row, _ in unjudged for r in row["refs"]]
                                    + [dict(field=f"facts.parts.{r}.technology", ask="polymer or electrolytic", unit="") for row, _ in unjudged
                                       if row["ask"].get("technology") for r in row["refs"]]),
                        applies="solve or facts (intent)"))
    elif unjudged:
        out.append(dict(kind="none", key="parts.unjudged", remedy="unidentified parts not judged (the evaluation stored no transfer they are read with): "
                        + "; ".join(f"{_names(r['refs'])} ({r['value']})" for r, _ in unjudged)))
    if stated:
        out.append(dict(kind="none", key="parts.stated", remedy=f"{_names(stated)}: stated since this evaluation, which still holds the assumed values; "
                        "evaluate again"))
    return out
