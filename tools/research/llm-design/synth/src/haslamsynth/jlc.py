# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""JLCPCB/LCSC part numbers, stock and basic/extended flags for a design's parts.

`haslamsynth jlc designs/<slug>/design.py` looks up every generic resistor and ceramic capacitor (no MPN, no
LCSC field) in the JLCPCB parts search, and every part that carries an `LCSC` field (ICs, FETs, connectors) by
its code, and writes `designs/<slug>/jlc.json`: {key: {lcsc, model, basic, preferred, stock, spec, describe,
datasheet, query, at}} (passives keyed `R|value|pkg|tol` / `C|value|pkg|V|dielectric`, carded parts `LCSC|Cnnn`).
`haslamsynth build` reads that file (no network), puts `LCSC` and `JLC` fields on the parts, so the schematic,
the board and the fab BOM (synth/scripts/fab_outputs.py) carry them, checks stock against quantity x boards
(`bom.stock`) and counts setup fees (`bom.setup_fees`): `stock_findings`.

`haslamsynth jlc --search MPN_or_keyword ... [--basic] [--min-stock N] [--match REGEX]` prints candidates (code,
basic/extended, stock, package, description) to pick an IC, or to check a part before it goes on a card.

A candidate matches when its package is the part's, its value is the part's (0.1 %), a resistor's tolerance is
no worse and its power and voltage ratings no lower than the card's, and a capacitor's voltage is no lower and its dielectric no worse (X5R accepts X5R or X7R; X7R accepts
X7R, C0G/NP0). Parts with at least 1000 in stock come first, then basic parts (no per-order setup fee), then stock. A key with no match is written with
lcsc null and reported, so a person picks one by hand (add it to the part's fields in parts.py). A cached choice's
stock is asked again after a day, and another part is chosen when it is gone.

What JLC sells under a code is compared with the card it is on (`identity_findings`, in every build): the
manufacturer's part number and the package, or for a generic resistor or capacitor its value and ratings. A code for
another part is an error: the board would be assembled with it.

Searches go through `haslamsynth.fetch` (throttled, cached for a day under ~/.cache/haslamsynth/http).
"""
from __future__ import annotations

import datetime
import json
import re
import time
from pathlib import Path

from . import fetch
from .quote import one_line
from .units import fmt_si, parse_value

E24 = (1.0, 1.1, 1.2, 1.3, 1.5, 1.6, 1.8, 2.0, 2.2, 2.4, 2.7, 3.0, 3.3, 3.6, 3.9, 4.3, 4.7, 5.1, 5.6, 6.2, 6.8, 7.5,
       8.2, 9.1)


def e24_neighbours(v):
    """The nearest E24 values below and above v (v itself excluded when it is one)."""
    import math
    d = 10 ** math.floor(math.log10(v))
    ladder = sorted({round(m * d * k, 12) for k in (0.1, 1, 10) for m in E24})
    lo = max((x for x in ladder if x < v * (1 - 1e-9)), default=None)
    hi = min((x for x in ladder if x > v * (1 + 1e-9)), default=None)
    return [x for x in (lo, hi) if x]

API = "https://jlcpcb.com/api/overseas-pcb-order/v1/shoppingCart/smtGood/selectSmtComponentList"
DIELECTRIC_OK = {"X5R": ("X5R", "X7R", "X7S", "C0G", "NP0"), "X7R": ("X7R", "X7S", "C0G", "NP0"),
                 "C0G": ("C0G", "NP0"), "NP0": ("C0G", "NP0")}
_VAL = re.compile(r"(\d+(?:\.\d+)?)\s*([pnuµmkKM]?)(Ω|ohm|F)\b")
_VOLT = re.compile(r"(\d+(?:\.\d+)?)\s*V\b")
_POWER = re.compile(r"(?<![\d./])(\d+(?:\.\d+)?)(?:/(\d+))?\s*(m?)W\b")          # 100mW, 0.1W, 1/10W
_TOL = re.compile(r"±\s*(\d+(?:\.\d+)?)\s*%")
_MULT = {"": 1, "p": 1e-12, "n": 1e-9, "u": 1e-6, "µ": 1e-6, "m": 1e-3, "k": 1e3, "K": 1e3, "M": 1e6}


def kind_of(part):
    c = part.defn.category
    if c == "resistor":
        return "R"
    if c in ("capacitor", "capacitor_ceramic"):
        return "C"
    return None


def wants(part):
    """The part needs a looked-up number: generic, a resistor or ceramic capacitor, no LCSC field yet."""
    f = {**part.defn.fields, **part.fields}
    return part.on_board and part.defn.generic and kind_of(part) and not f.get("LCSC") and not part.dnp


def key_of(part):
    """The lookup key of a generic passive. A resistor's power and voltage rating are in it when the card states other
    ones than its package's usual (lib.R_PKG); the usual ones are checked too (`mismatch`). They were left out: a card
    with p_max=0.5 on an 0603 got the 0.1 W part, and its power warning went away (audit 2026-12-24)."""
    f = part.defn.fields
    pkg = f.get("Package") or re.sub(r".*_(\d{4})_\d{4}Metric$", r"\1", part.defn.footprint or "")
    if kind_of(part) == "R":
        r, (p, v) = part.defn.ratings, _usual(pkg)
        return f"R|{part.value}|{pkg}|{f.get('Tolerance', '1%')}" + "".join(
            f"|{x:g}{u}" for x, usual, u in ((getattr(r, "p_max", None), p, "W"), (getattr(r, "v_max", None), v, "V"))
            if x and x != usual)
    return f"C|{part.value}|{pkg}|{f.get('Voltage', '')}|{f.get('Dielectric', '')}"


def _usual(pkg):
    from .lib import R_PKG
    return R_PKG[pkg][1:] if pkg in R_PKG else (None, None)


def _ratings(key):
    """(W, V) a resistor key asks for: its own, else the usual ones of its package (None: unknown package)."""
    k = key.split("|")
    own = {x[-1]: float(x[:-1]) for x in k[4:]}
    p, v = _usual(k[2])
    return own.get("W", p), own.get("V", v)


def _query(key):
    k = key.split("|")
    if k[0] == "R":
        w = next((float(x[:-1]) for x in k[4:] if x[-1] == "W"), None)
        return f"{k[1]}Ω {k[2]} {k[3]}" + (f" {w:g}W" if w and w >= 1 else f" {w * 1e3:g}mW" if w else "")
    # value and package only: the voltage and dielectric are filtered after, so a basic 50 V part can serve a
    # 16 V line (a 16 V query found only extended 16 V parts)
    return f"{k[1]}{'' if k[1].endswith('F') else 'F'} {k[2]}"      # '1u 0603' finds nothing, '1uF 0603' does


def _candidates(key):
    """Search results that serve a key. One answer is 100 parts, so a resistor with a rating of its own is also searched
    without it: the parts rated higher than asked are not found by the rating."""
    k = key.split("|")
    seen = {}
    for q in dict.fromkeys((_query(key), _query("|".join(k[:4])) if k[0] == "R" else _query(key))):
        seen.update({c.get("componentCode"): c for c in _search(q) if matches(key, c)})
    return list(seen.values())


SEARCH_MAX_AGE = 24 * 3600     # stock moves; a day-old answer is fine for choosing parts


def search_raw(q, n=100, client=None, refresh=False):
    """JLC parts search for `q`: the API's raw component dicts, through the shared throttled, caching client
    (search() below filters and sorts them into rows)."""
    c = client or fetch.client()
    payload = {"keyword": q, "currentPage": 1, "pageSize": n}
    r = c.post_json(API, payload, max_age=SEARCH_MAX_AGE, refresh=refresh)
    d = r.json()
    if d.get("code") not in (None, 200):
        c.forget("POST", API, c.json_body(payload))
        raise fetch.FetchError(API, r.status, f"JLC API code {d.get('code')}: {d.get('message')}")
    return ((d.get("data") or {}).get("componentPageInfo") or {}).get("list") or []


_search = search_raw


def _value(text, unit):
    for num, pre, u in _VAL.findall(text):
        if (u == "F") == (unit == "F"):
            return float(num) * _MULT.get(pre, 1)
    return None


def mismatch(key, c):
    """Why JLC's part c (its raw search record) is not the generic passive `key` asks for, or None when it is."""
    k = key.split("|")
    text = " ".join(str(c.get(x) or "") for x in ("describe", "componentModelEn", "componentSpecificationEn"))
    if str(c.get("componentSpecificationEn") or "") != k[2]:
        return f"package {c.get('componentSpecificationEn') or 'not stated'}, not {k[2]}"
    want = parse_value(k[1])
    got = _value(text, "F" if k[0] == "C" else "Ω")
    if want is None or got is None or abs(got - want) > 1e-3 * want:
        return f"value {fmt_si(got) if got else 'not stated'}, not {k[1]}"
    if k[0] == "R":
        t = _TOL.search(text)
        if t is None or float(t.group(1)) > float(k[3].rstrip("%")):
            return f"tolerance {t.group(1) + '%' if t else 'not stated'}, not {k[3]}"
        stated = [[float(x) / float(d or 1) * _MULT[m] for x, d, m in _POWER.findall(text)], [float(x) for x in _VOLT.findall(text)]]
        for need, have, unit, own in zip(_ratings(key), stated, "WV", (_own(k, "W"), _own(k, "V"))):
            if need and (max(have) < need * (1 - 1e-6) if have else own):
                return f"rated {f'{max(have):g} {unit}' if have else f'for no stated {unit}'}, less than the {need:g} {unit} asked"
        return None
    v = _VOLT.search(text)
    if not v or float(v.group(1)) < float(k[3].rstrip("V") or 0):
        return f"rated {v.group(1) + ' V' if v else 'for no stated voltage'}, not {k[3]}"
    ok = DIELECTRIC_OK.get(k[4].upper(), (k[4].upper(),))
    return None if any(d in text.upper() for d in ok) else f"dielectric is not {k[4]} or better"


def _own(k, unit):
    return any(x.endswith(unit) for x in k[4:])


def matches(key, c):
    return mismatch(key, c) is None


def _raw(rec):
    """A cached record in the search API's field names, as `mismatch` reads them."""
    return dict(describe=rec.get("describe"), componentModelEn=rec.get("model"), componentSpecificationEn=rec.get("spec"))


def _still_good(key, hit, at, log, failures):
    """True when the cached choice for a key stands: it still matches the key and JLC still has it (asked again after
    a day; an unanswered question keeps the choice and is a failure)."""
    if not hit.get("lcsc") or not matches(key, _raw(hit)):
        return False
    if hit.get("at") == at:
        return True
    try:
        r = lookup(hit["lcsc"])
    except Exception as e:  # noqa: BLE001 - network: reported, retried next time
        log(f"  {key}: stock of {hit['lcsc']} not refreshed since {hit.get('at')} ({type(e).__name__}: {e})")
        failures.append(key)
        return True
    if r is None:
        hit.update(stock=0, at=at)
    else:
        hit.update(stock=r["stock"], basic=r["basic"], at=at)
    if not hit["stock"]:
        log(f"  {key}: {hit['lcsc']} {'is no longer listed' if r is None else 'has no stock'}: looking for another")
    return bool(hit["stock"])


def resolve(design, cache_path, log=print, suggest_basic=True, failures=None):
    """Look up the design's missing keys; returns the cache dict (also written to cache_path). `failures`: a list that
    receives each key or code JLC gave no answer for (network, API)."""
    failures = [] if failures is None else failures
    at = datetime.date.today().isoformat()
    cache = json.loads(Path(cache_path).read_text()) if Path(cache_path).exists() else {}
    keys = sorted({key_of(p) for p in design.all_parts() if wants(p)})
    for key in keys:
        if key in cache and _still_good(key, cache[key], at, log, failures):
            continue
        q = _query(key)
        try:
            cands = _candidates(key)
        except Exception as e:  # noqa: BLE001 - network: reported, retried next time
            log(f"  {key}: search failed ({type(e).__name__}: {e})")
            failures.append(key)
            continue
        # in stock first, then basic (no setup fee), then the most stock
        cands.sort(key=lambda c: ((c.get("stockCount") or 0) < 1000, c.get("componentLibraryType") != "base",
                                  -(c.get("stockCount") or 0)))
        if not cands:
            if (cache.get(key) or {}).get("lcsc") and matches(key, _raw(cache[key])):
                log(f"  {key}: no other match for '{q}'")         # keep the one without stock: bom.stock names it
                continue
            cache[key] = dict(lcsc=None, query=q, at=at)
            log(f"  {key}: no match for '{q}'")
            continue
        c = cands[0]
        cache[key] = dict(lcsc=c.get("componentCode"), model=c.get("componentModelEn"),
                          basic=c.get("componentLibraryType") == "base", stock=c.get("stockCount"),
                          spec=c.get("componentSpecificationEn"), describe=(c.get("describe") or "")[:120],
                          query=q, at=at)
        log(f"  {key}: {c.get('componentCode')} {c.get('componentModelEn')} "
            f"{'basic' if cache[key]['basic'] else 'extended'}, stock {c.get('stockCount')}")
    refresh_carded(design, cache, log, failures)
    if suggest_basic:
        _basic_alternatives(cache, keys, log)
    Path(cache_path).write_text(json.dumps(cache, indent=1, sort_keys=True) + "\n")
    return cache


def _basic_alternatives(cache, keys, log):
    """For each resistor that resolved to an extended part (a per-order setup fee) or to nothing, the nearest basic
    E24 values below and above with their error, so a calculation that tolerates it can switch (FRICTION #35).
    Two cached searches per value; the choice stays the designer's."""
    for key in keys:
        hit = cache.get(key) or {}
        if not key.startswith("R|") or hit.get("basic") or "basic_alternatives" in hit:
            continue
        k = key.split("|")
        want = parse_value(k[1])
        if not want:
            continue
        alts = []
        for v in e24_neighbours(want):
            alt = "|".join([k[0], fmt_si(v), *k[2:]])
            try:
                c = next((c for c in _candidates(alt) if c.get("componentLibraryType") == "base"
                          and (c.get("stockCount") or 0) >= 1000), None)
            except Exception as e:  # noqa: BLE001 - network: reported, retried next time
                log(f"  {alt}: search failed ({type(e).__name__}: {e})")
                return
            if c:
                alts.append(dict(value=fmt_si(v), lcsc=c.get("componentCode"), err_pct=round(100 * (v / want - 1), 2)))
        hit["basic_alternatives"] = alts
        cache[key] = hit
        if alts:
            log(f"  {key}: {'extended' if hit.get('lcsc') else 'no match'}; nearest basic: "
                + ", ".join(f"{a['value']} ({a['err_pct']:+.1f} %, {a['lcsc']})" for a in alts)
                + " - switch where the calculation tolerates it")


def apply(design, cache_path):
    """Put LCSC/JLC fields on the parts the cache resolves; returns [(ref, key)] still without a number."""
    if not Path(cache_path).exists():
        return [(p.ref or p.name, key_of(p)) for p in design.all_parts() if wants(p)]
    cache = json.loads(Path(cache_path).read_text())
    missing = []
    for p in design.all_parts():
        code = lcsc_of(p)
        hit = cache.get(f"LCSC|{code}") if code else None
        if hit and hit.get("stock") is not None:       # a carded part: the looked-up flags replace hand-typed ones
            p.fields["JLC"] = ("base" if hit.get("basic") else "expand") + f", stock {hit['stock']} on {hit.get('at')}"
        if not wants(p):
            continue
        hit = cache.get(key_of(p)) or {}
        if hit.get("lcsc"):
            p.fields["LCSC"] = hit["lcsc"]
            p.fields["JLC"] = ("base" if hit.get("basic") else "expand") + f", stock {hit.get('stock')} on {hit.get('at')}"
        else:
            missing.append((p.ref or p.name, key_of(p)))
    return missing


# ------------------------------------------------------------------------------------------- any part, by code or text
def row(c):
    """A search result as the fields haslamsynth keeps."""
    prices = c.get("componentPrices") or []
    return dict(lcsc=c.get("componentCode"), model=c.get("componentModelEn"), brand=c.get("componentBrandEn"),
                basic=c.get("componentLibraryType") == "base", preferred=bool(c.get("preferredComponentFlag")),
                stock=c.get("stockCount") or 0, spec=c.get("componentSpecificationEn"),
                describe=(c.get("describe") or "")[:160], price=prices[0].get("productPrice") if prices else None,
                datasheet=c.get("dataManualUrl"), url=c.get("lcscGoodsUrl"))


def search(query, basic=False, min_stock=0, match=None, n=50):
    """Candidates for one query (an MPN, an LCSC code or keywords): >= 1000 in stock first, then basic, then by
    stock. basic: basic parts only (no setup fee); min_stock: at least this many in stock; match: a regex the
    model, package or description must match, a crude parametric filter ('1.8V~5.5V', 'SOT-23', 'nA')."""
    rx = re.compile(match) if match else None          # case-sensitive: units (nA, mA, MHz) differ by case
    out = []
    for c in _search(query, n):
        r = row(c)
        if (basic and not r["basic"]) or r["stock"] < min_stock:
            continue
        if rx and not rx.search(" ".join(str(r[k] or "") for k in ("model", "spec", "describe", "brand"))):
            continue
        out.append(r)
    out.sort(key=lambda r: (r["stock"] < 1000, not r["basic"], -r["stock"]))
    return out


def lookup(code):
    """The JLC record of one LCSC code (exact match), or None."""
    for c in _search(code, 10):
        if str(c.get("componentCode")) == code:
            return row(c)
    return None


def lcsc_of(part):
    """The part's LCSC code from its card or instance fields, or None."""
    v = str({**part.defn.fields, **part.fields}.get("LCSC") or "").strip()
    return v or None


PAUSE_S = 1.0           # between carded-part lookups (refresh_carded)


def refresh_carded(design, cache, log=print, failures=None):
    """Look up every LCSC code a part card names (stock, basic/extended, datasheet URL); updates cache in place.
    Codes the passive lookup chose are already fresh and are not asked again."""
    chosen = {v.get("lcsc") for k, v in cache.items() if not k.startswith("LCSC|")}
    codes = sorted({lcsc_of(p) for p in design.all_parts() if p.on_board and lcsc_of(p)} - chosen)
    at = datetime.date.today().isoformat()
    for i, code in enumerate(codes):
        if i:
            time.sleep(PAUSE_S)                        # one public search endpoint, shared: ask gently
        try:
            r = lookup(code)
        except Exception as e:  # noqa: BLE001 - network: reported, retried next time
            log(f"  {code}: lookup failed ({type(e).__name__}: {e})")
            if failures is not None:
                failures.append(code)
            continue
        if r is None:
            cache[f"LCSC|{code}"] = dict(lcsc=code, stock=None, at=at, missing=True)
            log(f"  {code}: not found at JLC")
            continue
        cache[f"LCSC|{code}"] = dict(r, query=code, at=at)
        log(f"  {code}: {one_line(r['model'])} {'basic' if r['basic'] else 'extended'}, stock {r['stock']}")
    return cache


def by_code(cache):
    """{LCSC code: cache record}: the newest record of each code, whichever key found it."""
    out = {}
    for v in cache.values():
        code = v.get("lcsc")
        if code and (code not in out or str(v.get("at", "")) >= str(out[code].get("at", ""))):
            out[code] = v
    return out


# ------------------------------------------------------------------------------ is the code the part on the card?
# package names that share one land pattern or are each other's other name; the first group with a hit names the family.
# The pin count and, for leadless parts, the body size are compared beside it (JLC writes SOT-23-3L for SOT-23, a DFN for
# a WSON)
_FAMILY = [(re.compile(rx, re.I), fam, pins) for rx, fam, pins in (
    (r"T?SOT-?23|SOT-?2[56]\b|TSOP-?[56]\b|SC-?74|SC-?59|TO-?236", "SOT-23", 3), (r"SOT-?223|TO-?261", "SOT-223", None),
    (r"SOT-?89|TO-?243", "SOT-89", None), (r"SOT-?353|SC-?70-5|SC-?88A", "SOT-353", 5),
    (r"SOT-?363|SC-?70-6|SC-?88\b", "SOT-363", 6), (r"SOT-?323|SC-?70", "SOT-323", 3),
    (r"SOT-?5[68]3|SOT-?5X3|SOT-?666", "SOT-5x3", None), (r"SOT-?[45579]\d3|SC-?75|SC-?89", "SOT-small", None),
    (r"SOT-?143", "SOT-143", 4),
    (r"[HM]?[MV]SSOP|MSOP|uSOP|µSOP", "MSOP", None), (r"H?TSSOP", "TSSOP", None), (r"[QH]?SSOP|QSOP", "SSOP", None),
    (r"TSOP", "TSOP", None), (r"SOIC|SOP|(?<![A-Z])SO-?\d", "SOIC", None),
    (r"QFN|DFN|(?<![A-Z])[A-Z]{0,3}SON(?![A-Z])", "leadless", None), (r"LGA", "LGA", None),
    (r"BGA|WLCSP|CSP", "BGA", None), (r"QFP", "QFP", None),
    (r"SMAF|SMBF", "SMxF", None), (r"DO-?214AC|(?<![A-Z])SMA(?![A-Z])", "SMA", None),
    (r"DO-?214AA|(?<![A-Z])SMB(?![A-Z])", "SMB", None), (r"DO-?214AB|(?<![A-Z])SMC(?![A-Z])", "SMC", None),
    (r"SOD-?123", "SOD-123", None), (r"SOD-?323|SC-?76", "SOD-323", None), (r"SOD-?523|SC-?79", "SOD-523", None),
    (r"MiniMELF|LL-?34|SOD-?80", "MiniMELF", None), (r"TO-?252|D-?PAK(?!-?[37])|(?<!D2)DPAK", "TO-252", None),
    (r"TO-?263|D2PAK|DDPAK", "TO-263", None), (r"TO-?220", "TO-220", None), (r"TO-?247", "TO-247", None),
    (r"TO-?92", "TO-92", None), (r"DIP", "DIP", None))]


def package_facts(name):
    """(family, pins, body (mm, mm)) a package or footprint name states, each None when it does not: 'WQFN-16(3x3)' and
    'WQFN-16-1EP_3x3mm_P0.5mm' -> ('leadless', 16, (3, 3)); '0603' and 'R_0603_1608Metric' -> ('0603', 2, None)."""
    name = str(name or "").rpartition(":")[2]
    m = re.fullmatch(r"(\d{4})", name) or re.search(r"_(\d{4})_\d{4}Metric", name)
    if m:
        return m.group(1), 2, None
    for rx, fam, pins in _FAMILY:
        m = rx.search(name)
        if m:
            break
    else:
        return None, None, None
    n = re.match(r"(?:-(\d{1,3})(?!\d|\.))", name[m.end():])
    alias = {"SOT25": 5, "SOT26": 6, "TSOP5": 5, "TSOP6": 6}.get(m.group(0).upper().replace("-", ""))
    n = int(n.group(1)) if n else alias or pins
    if fam == "SOT-223" and n in (3, 4):          # three leads and the tab: counted either way
        n = None
    b = re.search(r"(\d+(?:\.\d+)?)\s*(?:mm)?[x×](\d+(?:\.\d+)?)", name[m.end():])
    return fam, n, tuple(sorted((float(b.group(1)), float(b.group(2))))) if b else None


def _soic_width(name):
    """The body width in mm that a SOIC name states: 'SOIC-8_3.9x4.9mm_P1.27mm' (KiCad: width first), 'SOIC-8-208mil'."""
    m = re.search(r"(\d{3})\s*mil", str(name), re.I)
    if m:
        return int(m.group(1)) * 0.0254
    m = re.search(r"(\d+(?:\.\d+)?)x\d+(?:\.\d+)?mm", str(name))
    return float(m.group(1)) if m else None


BODY_TOL_MM = 0.3       # names round a body to 0.1-0.5 mm (2x2 for 2.1 x 2.0)


def package_conflict(footprint, spec):
    """(True, why) when JLC's package cannot be the card's footprint, (False, '') when their names agree, (None, why)
    when a name does not say."""
    (f1, n1, b1), (f2, n2, b2) = package_facts(footprint), package_facts(spec)
    name = str(footprint or "").rpartition(":")[2]
    if f1 is None or f2 is None:
        return None, f"JLC's package '{spec or '-'}' cannot be compared with footprint {name}"
    if f1 != f2 or (n1 and n2 and n1 != n2):
        return True, f"package {spec}, but the card's footprint is {name}"
    if f1 in ("leadless", "LGA", "BGA") and b1 and b2 and any(abs(x - y) > BODY_TOL_MM for x, y in zip(b1, b2)):
        return True, f"package {spec}, but the card's footprint is {name} (another body size)"
    w1, w2 = (_soic_width(x) if f1 == "SOIC" else None for x in (footprint, spec))
    if w1 and w2 and abs(w1 - w2) > BODY_TOL_MM:
        return True, f"package {spec}, but the card's footprint is {name} (another body width)"
    return False, ""


def _core(mpn):
    """An MPN without packing marks (#TRPBF, /TR13, ',215', a trailing remark) and punctuation."""
    m = re.sub(r"(#.*|/TR\d*|,\d{3}|[ (].*)$", "", str(mpn or "").strip().upper())
    return re.sub(r"[^A-Z0-9.]", "", m)


def mpn_relation(card, model):
    """'same', 'suffix' (one is the other plus an ordering suffix) or 'other'. A digit after a digit is another part
    (AP3012 is not AP301)."""
    a, b = sorted((_core(card), _core(model)), key=len)
    if a == b and a:
        return "same"
    if len(a) >= 4 and b.startswith(a) and not (a[-1].isdigit() and b[len(a)].isdigit()):
        return "suffix"
    return "other"


def identity_findings(design, recs, add):
    """`bom.part_identity`: is what JLC sells under each LCSC code the part on the card? recs: {code: cache record}
    (`by_code`). An error for another MPN, another package or a passive of another value or rating, and for a code
    JLC does not list; a warning when the MPNs differ in the ordering suffix or the card has none. One warning
    (`bom.part_unverified`) for the codes never looked up, one info (`bom.part_package`) for the package names that
    could not be compared. Before, any code was taken: a 10 kohm resistor's code on an
    LDO card built with one warning fewer than no code at all (audit 2026-12-24)."""
    cards = {}
    for p in design.all_parts():
        code = lcsc_of(p)
        if code and p.on_board and not p.dnp and p.defn.in_bom:
            generic = kind_of(p) if not p.defn.mpn else None
            cards.setdefault((code, p.defn.mpn, p.defn.footprint, key_of(p) if generic else None), []).append(p.ref)
    unknown, unread = {}, {}
    for (code, mpn, fp, key), refs in sorted(cards.items(), key=lambda kv: (kv[0][0], str(kv[0]))):
        r = recs.get(code)
        who = f"{', '.join(refs[:6])}{' ...' if len(refs) > 6 else ''}"
        if r is not None and r.get("missing"):
            add("bom.part_identity", "error", f"{code} on {who} ({mpn or key}): JLC lists no such part (asked "
                f"{r.get('at')}): correct the code (`haslamsynth jlc --search`)", refs)
            continue
        if r is None or not (r.get("model") or r.get("describe")):
            unknown.setdefault(code, []).extend(refs)
            continue
        sold = f"{code} on {who} is {one_line(r.get('model'))}" + (f" ({one_line(r['brand'])})" if r.get("brand") else "")
        if key:
            why = mismatch(key, _raw(r))
            if why:
                add("bom.part_identity", "error", f"{sold}: {why} (the card asks for {key.replace('|', ' ')})", refs)
            continue
        rel = mpn_relation(mpn, r.get("model")) if mpn else None
        bad, why = package_conflict(fp, r.get("spec"))
        if rel == "other" or bad:
            add("bom.part_identity", "error", f"{sold}, " + " and ".join(
                ([f"not the card's {mpn}"] if rel == "other" else []) + ([why] if bad else []))
                + f": JLC would place that part; correct the code or the card [{one_line(r.get('describe'), 80)}]", refs)
            continue
        doubt = ([f"the card says {mpn}: confirm that the ordering suffix is the same part"] if rel == "suffix" else []) \
            + (["the card names no MPN to compare"] if not mpn else [])
        if bad is None and doubt:
            doubt.append(why)
        elif bad is None:
            unread[code] = f"{'/'.join(refs[:3])} {code} '{r.get('spec') or '-'}'"
        if doubt:
            add("bom.part_identity", "warning", f"{sold}: {'; '.join(doubt)}", refs)
    if unread:
        add("bom.part_package", "info", "the MPN is the card's, but JLC's package name says nothing to compare with the "
            "footprint: " + ", ".join(unread.values()), [])
    if unknown:
        add("bom.part_unverified", "warning", f"nothing confirms that {len(unknown)} LCSC codes are the parts on their "
            "cards: never looked up (run `haslamsynth jlc`): " + ", ".join(
                f"{c} ({'/'.join(r[:3])})" for c, r in list(sorted(unknown.items()))[:12]) + (" ..." if len(unknown) > 12 else ""), [])


DEFAULT_QUANTITY = 5        # boards per order when d.board(..., quantity=) is not given (JLC's minimum)


def stock_findings(design, cache_path, add):
    """`bom.part_identity` (identity_findings), `bom.stock` and `bom.setup_fees` from the cache (no network); add(check, severity, message, objects).

    Needed per code = its placed, assembled parts (on a board, in the BOM, not DNP) x their board's `quantity`.
    Stock 0 is an error, stock below the need a warning; codes the cache does not know are one warning (run
    `haslamsynth jlc`). Returns a summary dict for the report."""
    cache = json.loads(Path(cache_path).read_text()) if Path(cache_path).exists() else {}
    recs = by_code(cache)
    identity_findings(design, recs, add)
    need, refs = {}, {}
    for p in design.all_parts():
        code = lcsc_of(p)
        if not code or not p.on_board or p.dnp or not p.defn.in_bom:
            continue
        q = getattr(design.boards.get(p.block.board_name), "quantity", None) or DEFAULT_QUANTITY
        need[code] = need.get(code, 0) + q
        refs.setdefault(code, []).append(p.ref)
    unknown = []
    for code in sorted(need):
        r = recs.get(code)
        who = ", ".join(refs[code][:6]) + (" ..." if len(refs[code]) > 6 else "")
        if r is None or r.get("stock") is None:
            unknown.append(code)
            continue
        stock, at, what = r["stock"], r.get("at", "?"), one_line(r.get("model")) or who
        per = f"{len(refs[code])} per board x quantity, {who}"
        if stock <= 0:
            add("bom.stock", "error", f"{code} ({what}): JLC stock 0 on {at}; {need[code]} needed ({per}): pick "
                f"another part, or arrange global sourcing/consignment and waive this with the arrangement",
                refs[code])
        elif stock < need[code]:
            add("bom.stock", "warning", f"{code} ({what}): JLC stock {stock} on {at} < {need[code]} needed ({per})",
                refs[code])
    if unknown:
        add("bom.stock", "warning", f"stock unknown for {len(unknown)} LCSC codes (run `haslamsynth jlc`): "
            + ", ".join(unknown[:12]) + (" ..." if len(unknown) > 12 else ""), [])
    ext = sorted(c for c in need if c in recs and recs[c].get("basic") is False and not recs[c].get("preferred"))
    passive = [c for c in ext if any(design.find_part(r).defn.category in ("resistor", "capacitor_ceramic")
                                     for r in refs[c])]
    if need:
        add("bom.setup_fees", "info",
            f"{len(need)} distinct LCSC parts, {len(ext)} extended (a JLC setup fee each per order)"
            + (f": {', '.join(ext)}" if ext else "")
            + (f"; {len(passive)} of them resistors/capacitors ({', '.join(passive)}): where the value is free to "
               f"move, a basic value saves the fee (brief-to-board G17)" if passive else ""), [])
    return dict(codes=len(need), extended=ext, extended_passives=passive, unknown=unknown, need=need,
                stock={c: (recs.get(c) or {}).get("stock") for c in need})
