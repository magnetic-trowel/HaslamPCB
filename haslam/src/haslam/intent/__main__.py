# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The commander's view of an evaluation, under an intent. No physics runs: an evaluation's saved
observations (python -m haslam.excite.evaluate BOARD -o EVAL.json) are re-scored in seconds.

    python -m haslam.intent catalog EVAL.json                 what haslam measures on this board, and its sections
    python -m haslam.intent status EVAL.json [--intent I.json] [--detailed] [--no-advice] [-o STATUS.json]
    python -m haslam.intent compare EVAL_A.json EVAL_B.json ... [--intent I.json]

Without --intent the board's own intent file (`<board>.haslam_intent.json` beside the evaluated board,
haslam.intent.facts.sidecar) supplies the terms, knobs, currency and facts, as it does for the evaluator and
the brief; neutral/1 only when the board has none. The status names the intent it used (status["intent"]).
    python -m haslam.intent relations BOARD [--intent I.json] [--input IN] [-o REL.json]
                                                           the placement relations measured on BOARD
    python -m haslam.intent priors BOARD [--intent FACTS.json] [--json]
                                                           ICs and modules whose supply draw, core source or
                                                           cell current is a class prior, and the fact key that
                                                           states it (haslam.excite.prior_parts; no field solve)
"""
from __future__ import annotations

import argparse
import json
import sys

from . import objective as OB
from . import sections as SE
from .facts import board_of, brief_of


def resolve_intent(intent, ev):
    """(intent path or None, where it came from): an explicit --intent, else the evaluated board's own intent
    file beside it, else None (neutral/1). The same rule as the facts (haslam.excite.beliefs.board_facts)."""
    if intent:
        return intent, "--intent"
    from haslam.intent import facts as F
    _, path = F.for_board(ev.get("board"))
    if path is not None:
        return str(path), "the board's intent file"
    return None, "none: neutral/1 defaults"


def catalog(ev, brief):
    secs = SE.from_brief(brief)
    kinds = {}
    for o in ev.get("observations") or []:
        kinds.setdefault(o["id"], []).append(o.get("label"))
    return dict(schema="haslam.catalog/1", board=ev.get("board"),
                kinds={k: dict(unit=u, description=d, instances=len(kinds.get(k, [])),
                               examples=kinds.get(k, [])[:3]) for k, (u, d) in OB.KINDS.items()},
                scope_keys=OB.SCOPE_KEYS, tiers=OB.TIERS, aggs=OB.AGGS,
                sections={s.id: dict(kind=s.kind, parts=sorted(s.parts)[:12], nets=sorted(s.nets)[:8])
                          for s in secs.values()},
                not_yet=["knobs (router consumption) arrive with the router's intent support",
                         "bands above the quasi-static limit (~300 MHz) are not computable"])


def text(st, detailed=False):
    out = []
    if st.get("tiers") is None:
        return f"{st.get('board')}: no score ({st.get('why_incomplete')})"
    t = st["tiers"]
    out.append(f"{st['board']}  [intent generation {st['observedGeneration']}, defaults {st['defaults']}]")
    if st.get("intent"):
        out.append(f"  intent: {st['intent'].get('path') or '(none)'} ({st['intent'].get('source')})")
    out.append(f"  hard violations {t['hard']:g}; limits {t['limit']:.4g} + costs {t['cost']:.4g} = "
               f"{t['limit'] + t['cost']:.4g} {st['currency']}")
    if st.get("not_computed"):
        out.append(f"  INCOMPLETE: copper open for {', '.join(st['not_computed'][:6])}; "
                   f"terms {', '.join(st.get('incomplete_terms') or []) or '(none)'} are reported, not priced")
    for r in st["terms"]:
        if r["tier"] == "ignore":
            out.append(f"  {r['id']:4s} ignore  {r['obs']} ({r['matched']} matched): {r.get('why')}")
            continue
        met = "" if "met" not in r else ("  met" if r["met"] else "  NOT MET")
        lim = f" vs {r['limit']} (margin {r['margin']})" if r.get("limit") else ""
        if r.get("incomplete"):
            con = f"  -> INCOMPLETE (not computed: {', '.join(r['not_computed'][:4])}; partial, not priced)"
        else:
            con = f"  -> {r['contribution']:.4g} {st['currency']} ({r['share']:.0%})" if "contribution" in r else ""
        out.append(f"  {r['id']:4s} {r['tier']:6s} {r['obs']}: {r.get('value', '-')} ({r.get('agg')}, "
                   f"{r['matched']} matched){lim}{met}{con}")
        if r.get("dominant"):
            out.append(f"         dominant: {r['dominant']}" + (f" at {r['f_MHz']} MHz" if r.get("f_MHz") else ""))
        if detailed and r.get("rests_on"):
            out.append(f"         rests on values haslam assumed: {'; '.join(r['rests_on'])}")
    n = len(st["unclaimed"])
    if n:
        out.append(f"  unpriced (no term asks about them), largest against the evaluator's old reference first:")
        for u in st["unclaimed"][: (n if detailed else 6)]:
            ref = f" (reference {u['reference']}, x{u['ratio']:g})" if u.get("reference") else ""
            out.append(f"    {u['obs']:16s} {u['worst']:>12s}{ref}  {u['label']}"
                       + (f"  IMPLAUSIBLE: {u['implausible']}" if u.get("implausible") else ""))
    if st.get("cells"):
        from haslam.excite.hotloop import summary
        for line in summary(st["cells"]):
            out.append(f"  cell {line}")
    for oc in st.get("open_cells") or []:
        out.append(f"  OPEN hot loop {oc['source']}: priced at its caps in {', '.join(oc['priced']) or '(no term)'}: "
                   f"{oc['why']}")
    for im in st.get("implausible") or []:
        out.append(f"  priced at its cap ({im['capped_at']:.3g} V): {im['label']}: {im['why']}")
    qs = st["questions"]
    for q in qs[: (len(qs) if detailed else 4)]:
        out.append(f"  question {q['id']}: {q['ask']}")
    if len(qs) > 4 and not detailed:
        out.append(f"  {len(qs) - 4} more questions (--detailed)")
    adv = st.get("advice") or []
    if adv:
        out.append("  advice (what-ifs re-priced through this intent; haslam applies none of them):")
    for a in [a for k, a in enumerate(adv) if detailed or k < 5 or (a.get("key") or "").startswith(("facts.part", "parts."))]:
        out += advice_lines(a, st.get("currency", ""), detailed)
    return "\n".join(out)


def advice_lines(a, cur, detailed=False):
    """One advice entry as text: what, by how much, how sure, what the commander decides."""
    est = a.get("estimate") or {}
    head = f"  {a['id']:3s} {a.get('kind', '')}: {a.get('remedy', '')}"
    if a.get("decided"):
        return [head + f" [{a['decided']}]"]
    if a.get("lines") and not est:           # an unidentified part (haslam.intent.unknowns): its own words, whole
        return [head] + [f"        {x}" for x in a["lines"]]
    if not est:
        b = a.get("bound") or {}
        out = [head] + ([f"        not estimated ({(a.get('confidence') or {}).get('level')}): at most "
                         f"{b['max_gain']:.4g} {cur} ({b.get('basis', '')})"] if b else [])
        if a.get("mechanism") and a.get("kind") != "none":
            out.append(f"        why: {a['mechanism']}")
        dec = a.get("decide") or {}
        if dec.get("question"):
            out.append(f"        decide ({dec.get('by', 'llm')}): {dec['question']}")
        for n in dec.get("needs") or []:
            out.append(f"        needs {n['field']}" + (f" = {n['known']} (facts)" if "known" in n else f": {n['ask']}"))
        for r in (a.get("risks") or []) if detailed else []:
            out.append(f"        unpriced: {r}")
        return out
    terms = ", ".join(f"{t['term']} {t['before']} -> {t['after']}" + (" (met)" if t.get("met_after") else "")
                      for t in est.get("terms") or [])
    if a.get("kind") == "facts.question":              # its estimate is a band, not a gain
        terms = "; ".join(f"{t['term']} up to {t['before']}, {t['after']} at the better end" for t in est.get("terms") or [])
    band = ((a.get("decide") or {}).get("tradeoff") or {}) if a.get("kind") == "facts.question" else None
    out = [head, f"        an answer narrows the total's band of {band['swing']:.4g} {cur}; it is no gain by itself" + (f"; {terms}" if terms else "")] \
        if band else [head, f"        total {est['total_before']:.4g} -> {est['total_after']:.4g} {cur} "
                 f"(delta {est['delta']:+.4g}{'; ' + est['note'] if est.get('note') else ''})"
                 + (f"; {terms}" if terms else "")]
    for u in est.get("unpriced") or []:
        out.append(f"        unpriced flag {u['label'][:60]}: {u['before']:.4g} -> {u['after']:.4g}")
    if a.get("mechanism"):
        out.append(f"        why: {a['mechanism']}")
    if a.get("return_note"):
        out.append(f"        {a['return_note']}")
    dec = a.get("decide") or {}
    if dec.get("question"):
        tr = dec.get("tradeoff")
        out.append(f"        decide ({dec.get('by', 'llm')}): {dec['question']}" + (f" {tr}" if tr and detailed else ""))
    for n in dec.get("needs") or []:
        out.append(f"        needs {n['field']}" + (f" = {n['known']} (facts)" if "known" in n else f": {n['ask']}"))
    conf = a.get("confidence") or {}
    if detailed and conf:
        out.append(f"        confidence {conf.get('level')}: {conf.get('basis')}")
    for r in (a.get("risks") or []) if detailed else []:
        out.append(f"        unpriced: {r}")
    if detailed and a.get("verify"):
        out.append(f"        verify: {a['verify']}")
    return out
def relations(board_path, intent=None, input_path=None):
    """haslam.relations-status/1 of a board (haslam.place.relations.Bundle.status, the oracle `haslam place` runs on
    its output): the intent (default: the board's own <stem>.haslam_intent.json) compiled on the input board
    (default: the board itself; `hold` measures against it) and measured on `board_path`."""
    from haslam.board.kicad_file import load
    from haslam.place.relations import compile_intent
    from haslam.place.stubs import make_brief
    from .facts import sidecar
    src = input_path or board_path
    if intent is None:
        p = sidecar(src)
        if not p.is_file():
            raise OB.IntentError(f"no --intent and no intent file {p.name} beside {src}")
        intent = str(p)
    b_in = load(src)
    brief, _ = make_brief(b_in)
    bun = compile_intent(intent, b_in, brief, src)
    if bun is None:
        raise OB.IntentError(f"{intent}: no relations")
    st = bun.status(load(board_path))
    st["board"] = str(board_path)
    return st


def main(argv=None):
    ap = argparse.ArgumentParser(prog="haslam.intent")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("catalog")
    c.add_argument("eval")
    s = sub.add_parser("status")
    s.add_argument("eval")
    s.add_argument("--intent")
    s.add_argument("--detailed", action="store_true")
    s.add_argument("--no-advice", action="store_true", help="skip the physics advisor (haslam.intent.advise)")
    s.add_argument("-o")
    m = sub.add_parser("compare")
    m.add_argument("evals", nargs="+")
    m.add_argument("--intent")
    r = sub.add_parser("relations")
    r.add_argument("board")
    r.add_argument("--intent", help="haslam.intent/1 file (default: the board's own <stem>.haslam_intent.json)")
    r.add_argument("--input", help="the board the relations are compiled on (default: BOARD)")
    r.add_argument("-o")
    pr = sub.add_parser("priors", help="parts whose supply draw, core source or cell current rests on a class prior")
    pr.add_argument("board")
    pr.add_argument("--intent", help="facts or haslam.intent/1 file (default: the board's own <stem>.haslam_intent.json)")
    pr.add_argument("--json", action="store_true", help="the rows as JSON (haslam.excite.prior_parts.parts_on_priors)")
    a = ap.parse_args(argv)
    try:
        if a.cmd in ("status", "compare"):
            first = json.load(open(a.eval if a.cmd == "status" else a.evals[0]))
            a.intent, src = resolve_intent(a.intent, first)
            if src != "--intent":
                print(f"intent: {a.intent or '(none)'} ({src})", file=sys.stderr)
        if a.cmd == "priors":
            from haslam.excite import prior_parts as PP
            rows = PP.parts_on_priors(a.board, json.load(open(a.intent)) if a.intent else None)
            if a.json:
                print(json.dumps(rows, indent=1))
            else:
                for ln in PP.lines(rows):
                    print(ln)
                print(f"{len(rows)} part(s) on class priors" + (": state the facts above in the intent file" if rows else ""))
            return 0
        if a.cmd == "relations":
            st = relations(a.board, a.intent, a.input)
            for x in st["rows"]:
                print(f"  {x['id']:26s} {x['kind']:9s} {x['strength']:8s} {str(x.get('measured')):34s} "
                      f"target {str(x.get('target')):22s} {'met' if x['met'] else 'NOT MET' if x['met'] is False else '-'}"
                      f"  [{x['enforced']}]")
            sm = st["summary"]
            print(f"{sm['met']}/{sm['n']} met; conflicts {sm['conflicts']}; measured only {sm['measured_only']}")
            if a.o:
                json.dump(st, open(a.o, "w"), indent=1, default=str)
        elif a.cmd == "catalog":
            ev = json.load(open(a.eval))
            print(json.dumps(catalog(ev, brief_of(ev)), indent=1))
        elif a.cmd == "status":
            ev = json.load(open(a.eval))
            brief = brief_of(ev, a.intent)
            st = OB.evaluate(ev, a.intent, brief)
            if (ev.get("capabilities") or {}).get("plan",{}).get("diagnostic"):
                st.update(complete=False,why_incomplete="Diagnostic scope only")
            st["intent"] = dict(path=a.intent, source=src)
            if not a.no_advice:
                from . import advise as AD
                st["advice"] = AD.advise(ev, a.intent, brief, board=board_of(ev))
            print(text(st, a.detailed))
            if a.o:
                json.dump(st, open(a.o, "w"), indent=1, default=str)
        else:
            evs = [json.load(open(p)) for p in a.evals]
            brief = brief_of(evs[0], a.intent)       # versions of one board share its parts and structures
            sts = [OB.evaluate(ev, a.intent, brief) for ev in evs]
            from haslam.physics.coverage import comparable
            comparable(evs)
            common = OB.common_terms(sts)          # only the terms every layout computed
            dropped = sorted({r["id"] for s in sts for r in s["terms"]} - common)
            if dropped:
                print(f"compared on the terms every layout computed; left out for all: {', '.join(dropped)}")
            order = sorted(range(len(sts)), key=lambda i: OB.key(sts[i], common))
            for rank, i in enumerate(order, 1):
                k = OB.key(sts[i], common)
                top = max((r for r in sts[i]["terms"] if "contribution" in r and r["id"] in common),
                          key=lambda r: r["contribution"], default=None)
                print(f"{rank}. {a.evals[i]}: hard {k[0]:g}, {k[1]:.4g} {sts[i]['currency']}"
                      + (f"; dominant {top['id']} {top['obs']} = {top.get('value')}" if top else ""))
    except (OB.IntentError, SE.SectionError, ValueError) as e:
        print(f"intent error: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
