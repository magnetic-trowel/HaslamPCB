# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The assumption ledger: every circuit parameter the physics uses, as an interval with its source.

No parameter is a bare number. Each is a Param (typical value, low, high, unit) with the source it
came from, in order of trust:

    intent      the commanding program's intent file (a datasheet it read, a design target, a
                measurement); points or intervals as it states them
    board       the board's own fields (part values, net names)
    part_table  the parts library (haslam.parts.board): full records by part number, board records by
                pattern, each fact citing its document and saying where records disagree
    physics     derived from other parameters by a stated law (e.g. a voltage edge from the switch
                node's capacitance and the current that charges it)
    prior       a class default, always as a wide interval, flagged

Results are computed across the intervals (`corners`): seeded Latin-hypercube samples plus the
extremes, so a decision that holds only at one assumed value shows up as one that flips.
"""
from __future__ import annotations

import json
import math
import re
import zlib
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from statistics import NormalDist

import numpy as np

from haslam.excite import generics
from haslam.parts import board as part_records
from haslam.parts import generic as part_generic
from haslam.parts.lookuptable import candidates
from haslam.parts.library import match_problem  # noqa: F401  the limits of a record's match, re-exported

SOURCES = ("intent", "board", "part_table", "physics", "prior")


@dataclass(frozen=True)
class Unknown:
    """A parameter that is a value of a part nobody identified (haslam.parts.generic_joint): what it shares with others."""
    population: object    # generic_joint.Population: the parts it could be, each with all its values
    quantity: str
    scale: float          # the population's unit in the parameter's
    text: str             # value and footprint: parts of one text are one purchase
    part: str             # the part on this board: the spread from piece to piece is its own
    rest: tuple = (0.0, 0.0)    # an independent interval added to the part's value (a FET's capacitance beside the rectifier's)

    @property
    def key(self):
        return (*self.population.key, self.text)


@dataclass
class Param:
    subject: str          # what it describes (a part ref, a cell id, a net)
    name: str             # e.g. f_sw_Hz, t_i_s, I_A
    typ: float
    lo: float
    hi: float
    unit: str
    source: str
    basis: str
    unknown: "Unknown | None" = field(default=None, repr=False, compare=False)     # the unidentified part behind an estimate

    def __post_init__(self):
        self.lo, self.hi = min(self.lo, self.hi), max(self.lo, self.hi)
        self.typ = min(max(self.typ, self.lo), self.hi)

    @property
    def spread(self):
        """hi / lo (1 for a point)."""
        return self.hi / self.lo if self.lo > 0 else float("inf")


@dataclass
class Ledger:
    params: dict = field(default_factory=dict)      # (subject, name) -> Param

    def add(self, p: Param):
        self.params[(p.subject, p.name)] = p
        return p

    def get(self, subject, name):
        return self.params.get((subject, name))

    def rows(self):
        return [{k: v for k, v in vars(p).items() if k != "unknown"} for p in self.params.values()]

    def flagged(self):
        """Parameters resting on a prior: what the commander could supply."""
        return [p for p in self.params.values() if p.source == "prior"]


def load_intent(path):
    """The intent file (JSON): {"parts": {ref: {name: value | [lo, hi]}}, "nets": {net: {...}},
    "cells": {cell id: {...}}, "requirements": {...}}. Missing file: empty intent."""
    if not path:
        return {}
    return json.loads(Path(path).read_text())


def board_facts(intent, board_path):
    """The facts the physics reads for a board: `intent` (a facts dict or a haslam.intent/1 document) when given,
    else the board's own intent file beside it (haslam.intent.facts); {} when there is neither."""
    from haslam.intent import facts as F
    if intent is None:
        intent, _ = F.for_board(board_path)
    return F.facts_of(intent)


def parts_table():
    """The part table: ({match (regex), data {name: value | [lo, hi]}, source}, ...), from the board records of the parts
    library (haslam.parts.board)."""
    return part_records.table()


@lru_cache(maxsize=None)          # one pattern per record: a cache smaller than the table compiles every pattern again at each lookup
def _compiled(pattern):
    pat = re.sub(r"^\(\?i\)", "", pattern or "")
    try:
        return re.compile(r"(?<![A-Za-z0-9])(?:" + pat + ")", re.I) if pat else None
    except re.error:
        return None


def match_of(pattern, text):
    """The match of a part-table pattern in a text, from a word boundary, or None."""
    rx = _compiled(pattern)
    return rx.search(text or "") if rx else None


def match_rank(pattern, text, value=None):
    """How well a part-table or datasheet-library pattern names a part: None when it does not match, else a
    sortable key (it matched the value itself, the length of the match, how early it starts). A match must start at a word
    boundary ('CM5' names a Compute Module 5, not the 'PCM5102' it sits inside), and the longest match is the
    most specific ('AP2112K-1.8' beats a family-wide 'AP2112' that a 3.3 V variant's entry carries). Of two equally
    long ones the earlier in the text wins: the value stands before the footprint, which is often a similar part's."""
    for on_value, t in ((True, value), (False, text)):
        if m := match_of(pattern, t):
            return (on_value, len(m.group(0)), -m.start())
    return None


def best_match(entries, pattern_of, text, value=None, name_of=None):
    """The entry whose pattern names the part best, or None: an entry whose own part number is the value
    first (name_of), then match_rank; ties go to the earlier entry."""
    norm = lambda x: re.sub(r"[^a-z0-9]", "", (x or "").lower())
    best, key = None, None
    for e in entries:
        k = match_rank(pattern_of(e), text, value)
        if k is not None:
            k = (bool(value) and name_of is not None and norm(name_of(e)) == norm(value),) + k
        if k is not None and (key is None or k > key):
            best, key = e, k
    return best


@lru_cache(maxsize=4096)
def _names(text):
    """The text with which a record names this one (the match of the best board record, or the word of a full record), or ''."""
    hits = [m.group(0) for e in candidates(text) if (m := match_of(e["match"], text))]
    return max([*hits, part_records.full(text)[2]], key=len)


# a word of a value that is a part number: letters and at least two digits, but no quantity (100uF, 3V3), no size (128x64) and no
# order code of a distributor (C2920042) and no land pattern (SOT95P280X145-5N), which say nothing against the footprint
_NO_PART = re.compile(r"[A-Z]+\d+P\d+X\d+[\dA-Z-]*|\d[\d.]*[a-zA-Z]{1,4}\d?|\d+(\.\d+)?x[\dx.]+(mm)?|C\d{4,}", re.I)


def names_a_part(value):
    """True when a value holds a part number, known or not."""
    return any(len(p := part_records.plain(w)) >= 5 and re.search(r"[A-Z]", p) and len(re.findall(r"\d", p)) >= 2
               and not _NO_PART.fullmatch(w) for w in re.split(r"[\s_:,;()/]+", value or ""))


def part_words(text, value):
    """The words of a board's text that may name its part. A value that names a part decides: the footprint, often that of a
    similar part, is left out, except where it spells out the part that the value names (ESP32 on ESP32-S3-WROOM-1) or is the
    start of the value (LM2596-5.0 on LM2596). Any other value ('MCU', '~') leaves it to the whole text. The footprint's library
    nickname never counts: it names the library's subject (RP2040_minimal:LED_0603), not the part."""
    value = value or ""
    rest = text[len(value):] if text.startswith(value) else text
    rest = re.sub(r"(?<!\S)[^\s:]+:(?=\S)", "", rest).strip()
    known = part_records.plain(_names(value))
    if known:
        return " ".join([value, *(n for n in rest.split() if any(
            part_records.plain(n[m.start():]).startswith(known) for m in re.finditer(r"(?<![A-Za-z0-9])[A-Za-z0-9]", n)))])
    if names_a_part(value):
        starts = lambda n: len(part_records.plain(n)) >= part_records.FAMILY_MIN and re.search(r"\d", n) \
            and part_records.plain(value).startswith(part_records.plain(n))
        return " ".join([value, *(n for n in rest.split() if starts(n))])
    return f"{value} {rest}".strip()


def part_text(part):
    """The words that may name a brief's part: haslam.intent.facts.part_text, with the value or the stated number deciding (part_words)."""
    from haslam.intent import facts as F
    return part_words(F.part_text(part), F.part_name(part))


def lookup(text, amps=None, maker="", value=None):
    """{name: (typ, lo, hi, source text)} for the part a board's text names: the full record with that part number, else the
    range over the family it starts, with the board record that names it best (match_rank: from a word boundary, the most
    specific) for what those leave out (haslam.parts.board.lookup). The source text starts with the document and says
    AMBIGUOUS where the records disagree. A text that no record matches but that names a kind (a Schottky diode, an N-MOSFET) gets the
    range over the records of that kind (haslam.excite.generics.facts; generics.source tells the ledger it is a prior). Of a MOSFET or diode
    whose record leaves such a fact out, the fact alone is estimated, from the record's kind and ratings, and its source says so.

    text: the part's value, footprint and part-number fields, in that order; amps: a diode's forward current, for its drop
    vf_V; maker: whom the board names as the part's maker, without whom a type number many makers use is no one part there;
    value: the value (with part-number fields, where the caller has them) on its own, which then decides against the
    footprint (part_words)."""
    from haslam.intent.facts import interval
    whole = text
    if value is not None:
        text = part_words(text, value)
    best = best_record(text)
    extra = best_match(part_records.supplements(), lambda e: e["match"], text)
    found = {k: (*interval(v, f"parts library {text}: {k}"), src) for k, (v, src) in part_records.lookup(
        text, best, amps, maker, supplement=extra).items()}
    if not (found or best or part_records.full(text)[2]):
        return generics.facts(whole)
    gap = gap_of(text, best, found)
    return {**generics.facts(whole, gap=gap), **found} if gap else found


def gap_of(text, best, found):
    """What haslam.excite.generics.facts fills the gaps of a MOSFET's or diode's record from: (which record, the paths of the full records, ((fact,
    typical value), ...) it states); None where no such record names the part or it leaves nothing out. best: the board record of the text."""
    paths, _, word = part_records.full(text)
    kind = paths[0].parent.name if paths else best["class"] if best else ""
    if kind not in generics.WANT or all(n in found for n, *_ in generics.WANT[kind]):
        return None
    names = [p.stem for p in paths] or [best["mpn"]]
    return (names[0] if len(names) == 1 else f"family {word} ({len(names)} records)", paths,
            tuple((n, found[n][0]) for n, *_ in generics.WANT[kind] if n in found))


def best_record(text):
    """The board record (an entry of haslam.parts.board.table) that names a text best, or None."""
    best = best_match(candidates(text), lambda e: e["match"], text)
    return best and part_records.entry(best["name"])


def recorded(text):
    """Whether a record matches a board's text, with facts for the reader or without: then no generic answers for it."""
    return bool(part_records.full(text)[2] or best_match(candidates(text), lambda e: e["match"], text))


def intent_value(intent, section, key, name):
    """(typ, lo, hi) from the intent file, or None: haslam.intent.facts.interval, the checker's own reader."""
    from haslam.intent.facts import interval
    v = ((intent or {}).get(section) or {}).get(key, {}).get(name)
    if v is None:
        return None
    return interval(v, f"facts.{section}.{key}.{name}")


# The points a band is evaluated at: the typical point, N_LHS Latin-hypercube samples, the all-low and all-high
# vertices, and the benign and adverse vertices (each parameter at the end that lowers, raises the band's harm)
EXTRA_POINTS = 5
# parameters whose low end is the harmful one when nothing measures the direction: an efficiency (more input
# current and loss), a cooling coefficient (heat stays), a commutation or edge time (faster edges ring and radiate
# more), a voltage rating. Every other parameter does more harm at its high end (a current, a voltage, a theta, an on-resistance, an
# ambient). corners(score=...) measures the direction instead
LOW_IS_WORSE = ("eta", "h_W_m2K", "G_W_K", "t_i_s", "t_v_s", "V_max_V", "V_abs_per_bus")


TAIL = part_generic.TAIL        # an estimate's low and high are its 5 % and 95 % points


def n_points(n_corners):
    """How many points corners(n=n_corners) returns (every band's per-corner lists have this length)."""
    return n_corners + EXTRA_POINTS


def _stream(seed, p):
    """A parameter's own random stream, keyed by its name: its samples do not depend on which other parameters the
    band has (a shared stream re-drew every column when one parameter was added: martinberlin's D1 read a worst T_j
    of 133 C, then 117 C, when an inductor's theta_jb joined the heat band). crc32, not hash(): stable across runs."""
    return np.random.default_rng([int(seed) & 0xFFFFFFFF, zlib.crc32(f"{p.subject}\x00{p.name}".encode())])


def _at(p, x):
    """The value at fraction x of p's interval (log-uniform where lo > 0)."""
    if p.lo > 0 and p.hi > p.lo:
        return math.exp(math.log(p.lo) + x * (math.log(p.hi) - math.log(p.lo)))
    return p.lo + x * (p.hi - p.lo)


def charge_time(capacitance, voltage, current):
    """Switch-node charge time, retaining the ledger's static-leg current floor."""
    return capacitance * abs(voltage) / max(current, 1e-9)


def _apart(order, others):
    """A permutation of the n strata with its normal scores as little correlated with those of `others` as exchanging any two entries of
    `order` can make them (the sum of the squared correlations no longer falls)."""
    if not others:
        return order
    n = len(order)
    score = np.array([NormalDist().inv_cdf((i + .5) / n) for i in range(n)])
    A, x = score[np.array(others)], order.copy()
    i, j = np.triu_indices(n, 1)
    while True:
        c = A @ score[x]
        after = ((c[:, None] - (A[:, i] - A[:, j]) * (score[x[i]] - score[x[j]])) ** 2).sum(0)
        k = int(np.argmin(after))
        if after[k] >= (c @ c) * (1 - 1e-9) or c @ c < 1e-18 * n * n:
            return x
        x[[i[k], j[k]]] = x[[j[k], i[k]]]


def _stand_ins(h, w, u, n):
    """For each n-th of a population ordered by harm (h, weights w, their running sum u), the member whose harm is nearest the mean harm of
    that n-th. Not the middle one: the harms of the last n-th run far out, and `harm.robust` is a mean."""
    out = []
    for i in range(n):
        inside = np.clip(np.minimum(u, (i + 1) / n) - np.maximum(u - w, i / n), 0, None)
        some = np.flatnonzero(inside > 0)
        out.append(some[np.argmin(np.abs(h[some] - inside[some] @ h[some] / inside[some].sum()))] if len(some) else len(h) - 1)
    return np.array(out)


class Parts:
    """Which of the possible parts every unidentified part of a board is at each point of `corners`. One draw a text: its quantities come from
    one real part, and all parts of that text are that part. Made once for a board (haslam.excite.heat.part_draws) and handed to each band's
    `corners`, so that a FET is the same FET in the switching and in the heat band.

    1 .. n           a Latin hypercube: the population ordered by harm, of each n-th of it the one nearest its mean harm,
                     whole (a random one of the last n-th would let the seed decide whether the rarest part is in), the
                     texts paired with the least correlation (_apart: by chance the worst parts of several fall on
                     one point or on none, and the largest total moved with the seed). The pairing knows only the
                     texts, not the harm, so that two layouts of a board are judged at the same parts;
    the vertices     the design point (Hasofer and Lind): of the combinations as harmful as a share TAIL of all, the most likely one. An
                     unknown with the share a_i of the harm's spread (sum a_i^2 = 1) is at the quantile Phi(z a_i), z that of 1 - TAIL: at its
                     own 95 % point where it is alone, nearer the middle the more of them there are. The low and benign vertices take its
                     mirror image, the high and adverse ones itself.

    What the mean of the worst fifth (harm.robust) still misses: `score` is a linear harm (watts), the price of a violated limit rises
    steeper, and 21 points hold no more than one part of the last sixteenth and no piece-to-piece spread at the vertices. Against a Monte
    Carlo (tools/parts/generic_corners.py) it is within 5 % for a harm that grows with the watts of all parts, 5 to 15 % low for a price far
    beyond its limit and for the hottest of many different parts. No factor makes up for it.

    harm[key]: the harm of each member with every other parameter typical, by `score` (point -> harm). Without a score, or where it does not
    see the part, each per cent of a value counts alike, in the direction of LOW_IS_WORSE."""

    def __init__(self, params, n, seed=0, score=None):
        self.n, self.members, self.harm, self.weights, self.typical, self.rows = n, {}, {}, {}, {}, {}
        params = list(params)
        typ = {(p.subject, p.name): p.typ for p in params}
        of = {}
        for p in params:
            if p.unknown is not None:
                of.setdefault(p.unknown.key, []).append(p)
        place, strata = {}, []
        for key, ps in sorted(of.items(), key=lambda kv: repr(kv[0])):
            pop = ps[0].unknown.population.complete()
            at = [pop.quantities.index(p.unknown.quantity) for p in ps]
            ok = ~np.isnan(pop.vectors[:, at]).any(1)
            if not ok.any():
                continue
            V, w = pop.vectors[ok], pop.weights[ok] / pop.weights[ok].sum()
            values = np.array([V[:, j] * p.unknown.scale + math.sqrt(p.unknown.rest[0] * p.unknown.rest[1]) for j, p in zip(at, ps)]).T
            h0 = score(typ) if score else 0.0
            h = np.array([score({**typ, **{(p.subject, p.name): x for p, x in zip(ps, v)}}) for v in values]) if score else np.zeros(len(V))
            if np.ptp(h) <= 1e-12 * np.abs(h).max():
                sign = np.array([-1 if p.name in LOW_IS_WORSE else 1 for p in ps])
                h, h0 = np.log(values) @ sign, float(np.log([p.typ for p in ps]) @ sign)
            self.members[key] = {q: V[:, j] for j, q in enumerate(pop.quantities)}
            self.harm[key], self.weights[key], self.typical[key] = h, w, h0
            place[key] = self._by_share(pop, ok, h, w)
            r = np.random.default_rng([int(seed) & 0xFFFFFFFF, zlib.crc32(repr(key).encode())])
            order = np.argsort(h, kind="stable")
            u = np.cumsum(w[order])
            strata.append(_apart(r.permutation(n), strata))
            draw = order[_stand_ins(h[order], w[order], u, n)[strata[-1]]]
            self.rows[key] = [None, *map(int, draw)]
        z = NormalDist().inv_cdf(1 - TAIL)
        rise = {k: max(self.harm[k][place[k](1 - TAIL)] - self.typical[k], 0.0) for k in place}
        size = math.sqrt(sum(d * d for d in rise.values()))
        for k in place:
            a = rise[k] / size if size else 1 / math.sqrt(len(place))
            good, bad = (place[k](NormalDist().cdf(x * a)) for x in (-z, z))
            self.rows[k] += [good, bad, good, bad]
        self.seed, self.unit = int(seed) & 0xFFFFFFFF, {}

    def _of_unit(self, x):
        """The factor from piece to piece of one part's quantity, by point (a band may ask for one that this was not made with: the drop of a
        diode whose capacitance the cells hold)."""
        if (x.part, x.quantity) not in self.unit:
            n, pop = self.n, x.population
            r = np.random.default_rng([self.seed, zlib.crc32(f"{x.part}\x00{x.quantity}".encode())])
            e = float(np.nan_to_num(pop.unit[pop.quantities.index(x.quantity)]))
            self.unit[x.part, x.quantity] = [1.0, *np.exp(e * (2 * (r.permutation(n) + r.random(n)) / n - 1)), 1.0, 1.0, 1.0, 1.0]
        return self.unit[x.part, x.quantity]

    def __bool__(self):
        return bool(self.members)

    @staticmethod
    def _by_share(pop, ok, h, w):
        """share -> the member that this share of the parts does no more harm than, the unseen part counted as one more vote (as
        generic.quantile). Where nothing says how often each population a text leaves open is meant, it is that of the worse one (at a low
        share, the better one): a share taken over an invented mixture would hide it."""
        comp = pop.component[ok]
        apart = len(pop.components) > 1 and not all(c.basis for c in pop.components)
        groups = [np.flatnonzero(comp == c) for c in np.unique(comp)] if apart else [np.arange(len(h))]
        n = pop.votes

        def one(g, share):
            o = g[np.argsort(h[g], kind="stable")]
            c = np.cumsum(w[o]) / w[o].sum()
            s = 1 - (1 - share) * (n + 1) / n if share > .5 else share * (n + 1) / n
            return int(o[min(np.searchsorted(c, min(max(s, 0.0), 1.0) - 1e-12), len(o) - 1)])
        return lambda share: (max if share > .5 else min)((one(g, share) for g in groups), key=lambda i: h[i])

    def has(self, p):
        x = p.unknown
        return x is not None and x.key in self.members and x.quantity in self.members[x.key] and not np.isnan(self.members[x.key][x.quantity]).any()

    def value(self, p, c, rest):
        """The parameter at point c (not the typical one); rest: 0 .. 1 in the independent interval it holds besides."""
        x = p.unknown
        lo, hi = x.rest
        more = lo * (hi / lo) ** rest if lo > 0 else lo + rest * (hi - lo)
        return float(self.members[x.key][x.quantity][self.rows[x.key][c]] * x.scale * self._of_unit(x)[c] + more)

    def holds(self, us):
        """Whether a limit (u <= 1 at the points, us) is a matter of an unidentified part: None where it is not seen to be, else dict(text,
        holds: the share of the possible parts that keep it with everything else typical; 0 is a violation by every one of them, 1 one that
        other parameters make). The part is the one whose harm the hypercube's u follows best, if the correlation is significant at TAIL
        shared over the unknowns; u then goes in proportion to that harm."""
        y = np.array(us[1:self.n + 1], float)
        if not self or self.n < 4 or max(us) <= 1 or np.ptp(y) == 0:
            return None
        def r_of(k):
            x = self.harm[k][self.rows[k][1:self.n + 1]]
            return float(np.corrcoef(x, y)[0, 1]) if np.ptp(x) > 0 else 0.0
        r, key = max((r_of(k), k) for k in sorted(self.members, key=repr))
        t = NormalDist().inv_cdf(1 - TAIL / len(self.members))
        if math.atanh(min(r, 1 - 1e-12)) * math.sqrt(self.n - 3) < t:          # Fisher's z
            return None
        x = self.harm[key][self.rows[key][1:self.n + 1]]
        u = us[0] + float(np.cov(x, y)[0, 1] / np.var(x, ddof=1)) * (self.harm[key] - self.typical[key])
        return dict(text=key[-1], holds=round(float(self.weights[key][u <= 1].sum()), 3))


def corners(params, n=16, seed=0, score=None, limit=None, parts=None):
    """Sample points over the parameters' intervals, a list of {(subject, name): value} of length n_points(n):

    0           the typical point;
    1 .. n      a Latin hypercube: each independent parameter's n strata in its own seeded order with its own jitter (log-uniform
                where lo > 0), from a stream keyed by the parameter's name (_stream), so adding or removing a
                parameter leaves every other parameter's samples as they were;
    n+1, n+2    the all-low and the all-high vertex;
    n+3, n+4    the benign and the adverse vertex: each parameter at the end that does the band less (more) harm.
                The direction is measured one parameter at a time from the typical point when `score` (point ->
                the band's harm, larger is worse) is given, else LOW_IS_WORSE.
                limit (point -> how much of a limit is used, larger is worse) is for a harm that costs nothing up to its limit
                (haslam.excite.harm.price's overshoot): there `score` does not move, although the harm comes nearer. Two adverse
                vertices are then tried: each parameter by `limit`, or by `score`, with the other where the first does not
                move. The one of higher score is taken, `limit`'s when equal: where one corner cannot be the worst of
                both, it is the worst of the band's total.

    Why the adverse vertex: the worst of n random samples over k parameters is a random variable (the chance that
    one sample has every parameter in its harmful fifth is 0.2^k per sample), so the robust and worst totals moved
    with the seed and with any change to the parameter set. For a harm monotone in each parameter (a junction
    temperature in ambient, theta, current and cooling; a drop in each load current) the adverse vertex is the exact
    worst over the box, the same for every seed. A harm that is not monotone (an emission in the switching
    frequency) is still covered at both ends of each parameter by the all-low and all-high vertices and the
    hypercube; a parameter that raises one observer of the band and lowers another takes the band total's
    direction.

    parts: the board's Parts. A parameter of an unidentified part takes its value there (made here from `params` where None): the vertices above
    hold for stated tolerances and class ranges, whose ends all count; for estimates that combination has a vanishing probability."""
    # t_v's ledger interval is an envelope over C, V and I. Sampling it independently
    # breaks charge conservation, including during the one-at-a-time direction probes.
    ps = list(params)
    keys = {(p.subject, p.name) for p in ps}
    derived = {p.subject for p in ps if p.name == "t_v_s" and p.source == "physics"
               and all((p.subject, k) in keys for k in ("C_sw_F", "V_V", "I_A"))}
    ps = [p for p in ps if p.name != "t_v_s" or p.subject not in derived]

    def resolve(pt):
        for sub in sorted(derived):
            pt[sub, "t_v_s"] = charge_time(pt[sub, "C_sw_F"], pt[sub, "V_V"], pt[sub, "I_A"])
        return pt

    if parts is None:
        parts = Parts(ps, n, seed, score and (lambda pt: score(resolve(dict(pt)))))
    typ = {(p.subject, p.name): p.typ for p in ps}
    pts = [dict(typ)]
    if not ps:
        return pts + [dict(typ) for _ in range(n + EXTRA_POINTS - 1)]
    cols = {}
    for p in ps:
        r = _stream(seed, p)
        cols[(p.subject, p.name)] = (r.permutation(n) + r.random(n)) / n
    for i in range(n):
        pts.append({(p.subject, p.name): _at(p, cols[(p.subject, p.name)][i]) for p in ps})
    pts.append({(p.subject, p.name): p.lo for p in ps})
    pts.append({(p.subject, p.name): p.hi for p in ps})
    def vertex(worse_hi, adverse=True):
        return {(p.subject, p.name): (p.hi if worse_hi[p.subject, p.name] == adverse else p.lo) for p in ps}

    def directions(*by):
        worse_hi = {}
        for p in ps:
            k = (p.subject, p.name)
            worse_hi[k] = p.name not in LOW_IS_WORSE
            if by and p.hi != p.lo:
                for f in by:
                    lo, hi = f(resolve({**typ, k: p.lo})), f(resolve({**typ, k: p.hi}))
                    worse_hi[k] = hi >= lo
                    if not math.isclose(lo, hi, rel_tol=1e-9):
                        break
        return worse_hi

    if score is not None and limit is not None:
        worse_hi = max((directions(limit, score), directions(score, limit)), key=lambda w: score(resolve(vertex(w))))
    else:
        worse_hi = directions(*([score] if score is not None else []))
    pts += [vertex(worse_hi, False), vertex(worse_hi)]
    for p in ps:
        if parts.has(p):
            k = (p.subject, p.name)
            bad = float(worse_hi[k])
            for c, x in enumerate([*cols[k], 0.0, 1.0, 1 - bad, bad], 1):
                pts[c][k] = parts.value(p, c, x)
    return [resolve(pt) for pt in pts]
