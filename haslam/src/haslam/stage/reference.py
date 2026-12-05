# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The reference lane of the power-stage search: a precise evaluation run beside the fast one, and the arithmetic
that says whether the two still agree (tools/research/power/reference_lane.py is the worker).

Fast is what the search steers by: the cell quote through its space-mapping correction (lane "quote": watts, L_loop,
R_loop of every trial) and the single full-evaluator call (lane "judge": every objective of a judged trial). Precise
(`precise`) is the same evaluator on the same stage alone with its mesh noise beaten down: the mean over `n`
sub-pitch positions of the mesh under the unchanged copper (`shifts`), optionally at a finer board pitch. Nothing
here is a new physical model: what the evaluator leaves out, the precise lane leaves out too.

Per objective (`judged_vector`: W.<term> for every loss term, W.stage, W.total, u.<limit>, L_loop, R_loop) the
tracker (`Tracker`) keeps, for the designs referenced since the lane's last refit:

- the fast/precise ratio as r = ln(fast / precise). Under the noise model r has mean 0 and variance s_fast^2 +
  se_precise^2 (judge: s_fast the judge's relative standard deviation over mesh positions; quote: the residual of
  the search's own quote-to-judge fit; p from Student's t with the degrees of freedom s_fast was measured with).
  Every suffix of the sequence (the last m designs, every m) is tested,
  z_m = sum r / sqrt(sum var): a change that began anywhere is seen at its own length, with no window size;
- the pairwise ranking agreement (concordance) of fast and precise over the same suffixes, against its distribution
  under the noise model (Monte Carlo: the precise means as truth, fast drawn around them), and each pair's own
  confidence (haslam.stage.front.confidence).

The noise model is measured, not chosen: haslam.stage.front.NOISE (mesh positions on 4 cells) pooled by degrees of
freedom with the lane's own shift samples of this cell (`pooled_noise`); the lane re-measures it on every design.

Divergence (the signals `Tracker.add` returns): a suffix whose ratio or concordance has p below FALSE_SIGNALS /
tests (`Tracker.level`): the deviation is measured in the noise model's units, the level is a stated false-signal
budget for the whole run (the one policy number of the lane; every p is in the log, so it can be re-read at another).
It is a report, never a gate: the search's decisions do not wait for it. On a signal the lane refits that
objective's correction over the flagged suffix, ln(precise) = a + b ln(fast) (the search's own space-mapping fit,
handed in as `fit`), says so, and restarts that objective's sequence under the new correction.

Which design is referenced next (`next_pick`): the lane's cycle is pick, quote-rejected, dominated, quote-rejected.
A ranking error only shows on a pair the search decided between, and the pairs between two classes number
n_1 n_2, largest at equal counts for a given total. The quote decides judged against not judged: half the lane's
designs are quote-rejected. The judge decides archive against dominated: the judged half splits evenly again.
"""
import math

from . import front as FR

R2 = 1.32471795724474602596      # the plastic number: x^3 = x + 1 (Roberts 2018, the R2 low-discrepancy sequence)
CYCLE = ("pick", "quote_rejected", "dominated", "quote_rejected")
LANES = ("quote", "judge")
# The one number here that is a policy and not a measurement: how many false divergence signals a whole lane run may
# be expected to raise when fast and precise agree within the noise model. The deviation itself is always in units of
# the measured noise (z, p); this only says how small p must be before the lane says "diverged" and refits. Every
# state and report carries p, so another level can be read off the log without a new run.
FALSE_SIGNALS = 0.05


def shifts(n, pitch):
    """n positions (dx, dy) of the mesh under the copper, inside one cell of `pitch` mm: points 1..n of the R2
    sequence (frac(i / g), frac(i / g^2), g the plastic number), which fills the unit square evenly for every n and
    never repeats a phase of a finer mesh whose pitch divides `pitch` (judge_noise.py's i / n steps of 0.25 mm give
    only three phases of the 0.0625 mm window mesh in six shifts). The unshifted position (0, 0), where the search's
    own judge call sits, is not among them: the precise value's error is independent of the fast one's."""
    return [(pitch * ((i / R2) % 1.0), pitch * ((i / (R2 * R2)) % 1.0)) for i in range(1, n + 1)]


def judged_vector(rec):
    """The objectives the lane tracks, from a judged record (a search trial or one precise shift): W.<term> in watts
    for every loss term as the evaluator gives it, W.stage (the cell's terms under K_DEV), W.total (cost_W),
    u.<limit> (CVaR 20 % over the limit's corners, as haslam.stage.front.vector), L_loop (nH), R_loop (mohm)."""
    from . import terms as T
    out = {}
    terms = rec.get("terms") or {}
    for t, w in terms.items():
        out[f"W.{t}"] = w
    if terms:
        out["W.stage"] = T.cost_from_terms({t: v for t, v in terms.items() if t != "loss.copper"})
        out["W.total"] = T.cost_from_terms(terms)
    for k, v in FR.vector(dict(limit_us=rec.get("limit_us"), limit_u=rec.get("limit_u")), layers=False).items():
        if k.startswith("u."):
            out[k] = v
    row = rec.get("cell_row") or {}
    if row.get("state") in (None, "ok"):
        out["L_loop"], out["R_loop"] = row.get("L_loop_nH"), row.get("R_loop_mohm")
    return {k: float(v) for k, v in out.items() if v is not None}


def quote_vector(rec):
    """What the quote says of a staged trial, uncorrected: W.total (the quote's watts), L_loop (nH), R_loop (mohm)."""
    q = rec.get("quote") or {}
    out = {"W.total": rec.get("quote_W"), "L_loop": q.get("L_nH"), "R_loop": q.get("R_mohm")}
    return {k: float(v) for k, v in out.items() if v is not None and v > 0}


# ----------------------------------------------------------------------------- the precise evaluation
def precise(board, facts, cell_id, work, n, pitch=0.25, cell_pitch=None, drc=None, project_files=(), evaluate=None,
            log=None):
    """The stage-alone board `board` judged at `n` mesh positions (shifts(n, pitch)): the rectangular outline is redrawn
    shifted, the copper does not move, the mesh origin follows the outline. dict(shifts=[{shift, vector, seconds}],
    mean, sd, se, n, pitch, cell_pitch, seconds): mean per objective over the shifts, sd the sample standard deviation
    of one position (absolute), se = sd / sqrt(n). One evaluation is in memory at a time. `drc`: the DRC report of
    the unshifted board (the copper is the same under every shift). `evaluate`: haslam.excite.evaluate.evaluate (a
    test hands in its own)."""
    import re
    import shutil
    import time
    from pathlib import Path
    from . import alone as AL
    from . import terms as T
    if evaluate is None:
        from haslam.excite.evaluate import evaluate
    text = Path(board).read_text(encoding="utf-8")
    m = re.search(r'\(gr_rect\s*\(start ([-\d.]+) ([-\d.]+)\)\s*\(end ([-\d.]+) ([-\d.]+)\)(?=[^()]*\(stroke'
                  r'(?:[^()]|\([^()]*\))*\)\s*\(fill \w+\)\s*\(layer "Edge\.Cuts"\))', text)
    if m is None:
        raise ValueError(f"{board}: no rectangular outline (not a stage-alone board)")
    x0, y0, x1, y1 = (float(v) for v in m.groups())
    work = Path(work)
    work.mkdir(parents=True, exist_ok=True)
    rows, t_all = [], time.time()
    for i, (dx, dy) in enumerate(shifts(n, pitch)):
        p = work / f"s{i}.kicad_pcb"
        shutil.copy2(board, p)
        for f in project_files:
            shutil.copy2(f, p.with_suffix(Path(f).suffix))
        AL.set_outline(p, (x0 - dx, y0 - dy, x1 - dx, y1 - dy))
        t0 = time.time()
        ev = evaluate(str(p), pitch=pitch, cell_pitch=cell_pitch, drc=drc if drc is not None else False,
                      log=lambda *a: None, intent=facts)
        v = T.alone_view(T.full_view(ev, cell_id))
        rec = dict(terms=T.term_sums(v), limit_us={k: [x["us"] for x in ns] for k, ns in v["limits"].items()},
                   cell_row=v["cell_row"])
        rows.append(dict(shift=[round(dx, 5), round(dy, 5)], vector=judged_vector(rec),
                         seconds=round(time.time() - t0, 1)))
        del ev, v
        for f in work.glob(f"s{i}.*"):
            f.unlink()
        if log:
            log(f"shift {i + 1}/{n}: {rows[-1]['seconds']} s")
    out = summarize_shifts([r["vector"] for r in rows])
    out.update(shifts=rows, pitch=pitch, cell_pitch=cell_pitch, seconds=round(time.time() - t_all, 1))
    return out


def summarize_shifts(vectors):
    """dict(mean, sd, se, n) per objective over the shifts' vectors (objectives every shift has)."""
    keys = [k for k in vectors[0] if all(k in v for v in vectors)]
    n = len(vectors)
    mean = {k: sum(v[k] for v in vectors) / n for k in keys}
    sd = {k: (math.sqrt(sum((v[k] - mean[k]) ** 2 for v in vectors) / (n - 1)) if n > 1 else None) for k in keys}
    return dict(mean=mean, sd=sd, se={k: (None if sd[k] is None else sd[k] / math.sqrt(n)) for k in keys}, n=n)


# ----------------------------------------------------------------------------- the noise model
def noise_key(k):
    """The entry of haslam.stage.front.NOISE an objective of the lane reads until the lane has measured its own:
    the cell's loss terms and the loop's L and R (which they are computed from) take the stage watts' figure, the
    stage's DC copper loss the own-copper figure, a limit the pooled u figure."""
    if k.startswith("u."):
        return "u"
    if k in ("W.loss.copper", "W.total"):
        return "W.own" if k == "W.loss.copper" else "W.total"
    return "W.stage"


def pooled_noise(designs, prior=None, prior_dof=None):
    """{objective: (relative sd of one judge call, degrees of freedom)}: the prior (haslam.stage.front.NOISE, its
    NOISE_N samples on 4 cells: NOISE_N - 4 degrees of freedom) pooled, variance by degrees of freedom, with the
    referenced designs' own shift samples (relative sd of each design, n - 1 degrees of freedom each)."""
    prior = FR.NOISE if prior is None else prior
    prior_dof = (FR.NOISE_N - 4) if prior_dof is None else prior_dof
    keys = []
    for d in designs:
        for k in d["precise"]["mean"]:
            if k not in keys:
                keys.append(k)
    out = {}
    for k in keys:
        ss, dof = prior.get(noise_key(k), 0.0) ** 2 * prior_dof, prior_dof
        for d in designs:
            p = d["precise"]
            mu, sd = p["mean"].get(k), (p.get("sd") or {}).get(k)
            if mu and sd is not None and p.get("n", 0) > 1:
                ss += (sd / mu) ** 2 * (p["n"] - 1)
                dof += p["n"] - 1
        out[k] = (math.sqrt(ss / dof) if dof else 0.0, dof)
    return out


# ----------------------------------------------------------------------------- which design next
def classify(records, summarize=None):
    """The search's visible trials by what it decided on them: dict(pick=[...], archive=[...], dominated=[...],
    quote_rejected=[...]), each a list of trial ids, newest last. `records`: trial records in log order, each with
    "trial". pick: the archive's reference-point pick (front.summarize); archive: its other members; dominated: judged,
    legal, not in the archive; quote_rejected: staged legal with a quote, not judged."""
    summarize = summarize or FR.summarize
    judged = [r for r in records if r.get("fidelity") == "full" and r.get("cost_W") is not None
              and r.get("drc_excess", 1) == 0]
    out = dict(pick=[], archive=[], dominated=[], quote_rejected=[
        r["trial"] for r in records if r.get("fidelity") != "full" and r.get("quote_W") is not None
        and r.get("drc_excess", 1) == 0 and r.get("knobs")])
    if judged:
        s = summarize([(r["trial"], r) for r in judged])
        members = [m["name"] for m in s.get("members") or []]
        pick = (s.get("pick") or {}).get("name")
        out["pick"] = [pick] if pick is not None else []
        out["archive"] = [t for t in members if t != pick]
        out["dominated"] = [r["trial"] for r in judged if r["trial"] not in members]
    return out


def next_pick(classes, done, step):
    """(class, trial) the lane references at its `step`-th turn (CYCLE), or None when nothing is left: the newest
    design of the turn's class not referenced yet; the turn "pick" takes the incumbent pick, else the newest other
    archive member. A turn whose class is empty passes to the next class of the cycle."""
    for j in range(len(CYCLE)):
        c = CYCLE[(step + j) % len(CYCLE)]
        pool = (classes["pick"] + classes["archive"][::-1]) if c == "pick" else classes[c][::-1]
        for t in pool:
            if t not in done:
                return ("pick" if t in classes["pick"] else "archive") if c == "pick" else c, t
    return None


# ----------------------------------------------------------------------------- the tracker
def _phi(z):
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def _p_two_sided(z, dof):
    """Two-sided p of z under Student's t with `dof` degrees of freedom: the standard deviation z was scaled by is
    itself measured with that many (a fit residual on four pairs has two; the normal tail would call its ordinary
    scatter a divergence)."""
    from scipy.special import stdtr
    return float(2.0 * stdtr(max(dof, 1), -abs(z)))


def fit_residual(pairs, ab):
    """Standard deviation of ln(target) - (a + b ln(coarse)) over the pairs a fit was made on (n - 2 degrees of
    freedom); None with fewer than 3 usable pairs."""
    pairs = [(q, f) for q, f in pairs if q and f and q > 0 and f > 0]
    if ab is None or len(pairs) < 3:
        return None
    res = [math.log(f) - (ab[0] + ab[1] * math.log(q)) for q, f in pairs]
    return math.sqrt(sum(x * x for x in res) / (len(pairs) - 2))


def concordance(fast, ref):
    """(share of pairs fast and ref order the same way, pairs counted): pairs tied in either are left out."""
    agree = n = 0
    for i in range(len(fast)):
        for j in range(i + 1, len(fast)):
            a, b = fast[i] - fast[j], ref[i] - ref[j]
            if a == 0 or b == 0:
                continue
            n += 1
            agree += (a > 0) == (b > 0)
    return (agree / n if n else None), n


def concordance_scan(fast, ref, rel_sd, n_draw, seed=0):
    """Concordance of fast against ref over every suffix (the last m designs, m = 2..n) with its p under the noise
    model: fast and ref measuring the same thing, fast = ref x exp(N(0, rel_sd_i)) (Monte Carlo, `n_draw` draws, one
    set for all suffixes; p = (1 + draws at or below the observed) / (1 + draws), and where no draw is that low
    the normal tail with the draws' mean and sd). [dict(last, value, pairs, p,
    null_mean)], suffixes without an untied pair left out."""
    import numpy as np
    n = len(ref)
    if n < 2:
        return []
    ref_a, fast_a = np.asarray(ref, float), np.asarray(fast, float)
    ii, jj = np.triu_indices(n, 1)
    order = np.argsort(-ii, kind="stable")            # pairs by their older design, newest first: suffixes are prefixes
    ii, jj = ii[order], jj[order]
    s_ref, s_fast = np.sign(ref_a[ii] - ref_a[jj]), np.sign(fast_a[ii] - fast_a[jj])
    live = (s_ref != 0) & (s_fast != 0)
    obs = np.cumsum((s_ref == s_fast) & live)
    cnt = np.cumsum(live)
    rng = np.random.default_rng(seed)
    le = np.zeros(len(ii))
    tot = np.zeros(len(ii))
    tot2 = np.zeros(len(ii))
    left = n_draw
    while left > 0:                                   # in blocks: bounded memory whatever n_draw
        m = min(left, 2000)
        left -= m
        f = ref_a * np.exp(rng.standard_normal((m, n)) * np.asarray(rel_sd, float))
        ok = (np.sign(f[:, ii] - f[:, jj]) == s_ref) & live
        c = np.cumsum(ok, axis=1)
        le += (c <= obs).sum(axis=0)
        tot += c.sum(axis=0)
        tot2 += (c.astype(float) ** 2).sum(axis=0)
    out = []
    for m in range(2, n + 1):
        e = int(np.searchsorted(-ii, -(n - m), side="right")) - 1      # last pair whose older design is >= n - m
        if e < 0 or cnt[e] == 0:
            continue
        mu = tot[e] / n_draw
        sd = math.sqrt(max(tot2[e] / n_draw - mu * mu, 0.0))
        if le[e] > 0 or sd == 0:
            p = (1 + le[e]) / (1 + n_draw)
        else:           # below every draw: the tail of a normal with the draws' mean and sd (continuity-corrected)
            p = min(1.0 / (1 + n_draw), _phi((obs[e] + 0.5 - mu) / sd))
        out.append(dict(last=m, value=float(obs[e] / cnt[e]), pairs=int(cnt[e]), p=float(p),
                        null_mean=float(mu / cnt[e])))
    return out


class Tracker:
    """The lane's state for one cell: the referenced designs in order and each (lane, objective)'s correction.

    add(design): design = dict(trial, cls, fast={lane: vector}, precise=dict(mean, sd, se, n), sd_fast={lane:
    {objective: relative sd}} (the quote lane's fit residuals at the time; the judge lane's come from the noise
    model)). Returns the signals this design raised (and refits on them when `fit` is given)."""

    def __init__(self, fit=None, n_draw=2000, seed=0, prior=None, prior_dof=None, false_signals=None):
        self.designs = []
        self.corr = {}                 # (lane, objective) -> (a, b): ln(precise) ~ a + b ln(fast)
        self.since = {}                # (lane, objective) -> index of the first design under the present correction
        self.tests = 0
        self.fit, self.n_draw, self.seed = fit, n_draw, seed
        self.prior, self.prior_dof = prior, prior_dof
        self.false_signals = FALSE_SIGNALS if false_signals is None else false_signals
        self.events = []

    def corrected(self, lane, k, x):
        a, b = self.corr.get((lane, k), (0.0, 1.0))
        return math.exp(a + b * math.log(x))

    def noise(self):
        return pooled_noise(self.designs, self.prior, self.prior_dof)

    def series(self, lane, k, start=None):
        """[(design index, ln(corrected fast / precise), its variance under the noise model, corrected fast,
        precise mean, relative sd of fast, degrees of freedom of that sd)] of the designs since the (lane, objective)'s last refit."""
        nz = self.noise()
        out = []
        for i, d in enumerate(self.designs):
            if i < (self.since.get((lane, k), 0) if start is None else start):
                continue
            x, mu = (d["fast"].get(lane) or {}).get(k), d["precise"]["mean"].get(k)
            if not x or not mu or x <= 0 or mu <= 0:
                continue
            s_one = nz[k][0]
            n = d["precise"].get("n", 1)
            s_fast = s_one if lane == "judge" else ((d.get("sd_fast") or {}).get(lane) or {}).get(k)
            if s_fast is None:
                continue
            dof = nz[k][1] if lane == "judge" else (((d.get("dof_fast") or {}).get(lane) or {}).get(k) or nz[k][1])
            f = self.corrected(lane, k, x)
            out.append((i, math.log(f / mu), s_fast ** 2 + s_one ** 2 / n, f, mu, s_fast, dof))
        return out

    def state(self, lane, k):
        """The (lane, objective)'s reading now: ratio (geometric mean of fast / precise since the refit, its z and
        p), the suffix the noise model allows least (ratio and concordance), each with p."""
        s = self.series(lane, k)
        if not s:
            return None
        out = dict(n=len(s), correction=list(self.corr.get((lane, k), (0.0, 1.0))))
        r, v = [x[1] for x in s], [x[2] for x in s]
        z = sum(r) / math.sqrt(sum(v)) if sum(v) > 0 else 0.0
        dofs = [x[6] for x in s]
        out["ratio"] = dict(geomean=math.exp(sum(r) / len(r)), z=z, p=_p_two_sided(z, min(dofs)))
        best = None
        for m in range(1, len(s) + 1):
            vm = sum(v[-m:])
            zm = sum(r[-m:]) / math.sqrt(vm) if vm > 0 else 0.0
            pm = _p_two_sided(zm, min(dofs[-m:]))        # the least-measured sd in the suffix decides the tail
            if best is None or pm < best["p"]:
                best = dict(last=m, geomean=math.exp(sum(r[-m:]) / m), z=zm, p=pm)
        out["ratio_scan"], out["ratio_tests"] = best, len(s)
        fast, ref, sdf = [x[3] for x in s], [x[4] for x in s], [math.sqrt(x[2]) for x in s]
        scan = concordance_scan(fast, ref, sdf, self.n_draw, self.seed)
        if scan:
            # each pair's confidence that one fast call orders it as precise does (front.confidence on the precise
            # means under the fast lane's relative sd): its mean is the concordance to expect
            conf = [max(c, 1 - c) for i in range(len(s)) for j in range(i + 1, len(s)) if ref[i] != ref[j]
                    for c in [FR.confidence({k: ref[i]}, {k: ref[j]}, [k], noise={k: math.hypot(
                        sdf[i] * ref[i], sdf[j] * ref[j]) / math.hypot(ref[i], ref[j])})[k]]]
            out["concordance"] = dict(value=scan[-1]["value"], pairs=scan[-1]["pairs"], p=scan[-1]["p"],
                                      expected=scan[-1]["null_mean"],
                                      mean_pair_confidence=sum(conf) / len(conf) if conf else None)
            out["concordance_scan"], out["concordance_tests"] = min(scan, key=lambda x: x["p"]), len(scan)
        return out

    def keys(self, lane):
        ks = []
        for d in self.designs:
            for k in (d["fast"].get(lane) or {}):
                if k not in ks and k in d["precise"]["mean"]:
                    ks.append(k)
        return ks

    def add(self, design, refit=True):
        self.designs.append(design)
        i = len(self.designs) - 1
        raised = []
        for lane in LANES:
            for k in self.keys(lane):
                if not (design["fast"].get(lane) or {}).get(k):
                    continue
                st = self.state(lane, k)
                if st is None:
                    continue
                self.tests += st["ratio_tests"] + st.get("concordance_tests", 0)
                level = self.level()
                why = []
                if st["ratio_scan"]["p"] < level:
                    why.append("ratio")
                cs = st.get("concordance_scan")
                if cs and cs["p"] < level:
                    why.append("concordance")
                if not why:
                    continue
                ev = dict(at=i, trial=design.get("trial"), lane=lane, objective=k, why=why, tests=self.tests, level=level,
                          ratio=st["ratio_scan"], concordance=cs, n=st["n"])
                if refit and self.fit is not None:
                    ev["refit"] = self.refit(lane, k, (st["ratio_scan"] if "ratio" in why else cs)["last"])
                raised.append(ev)
        self.events += raised
        return raised

    def level(self):
        """The p below which a deviation is called a divergence: false_signals / tests, tests being every test the
        lane has made so far (every suffix of every objective at every design), so the whole run is held to
        `false_signals` expected false signals under the noise model, not each look."""
        return self.false_signals / max(1, self.tests)

    def refit(self, lane, k, last=None):
        """ln(precise) = a + b ln(fast) by `fit` (the search's space-mapping fit) over the last `last` designs of
        the (lane, objective) (the suffix the scan flagged: where the divergence began; default all), on the raw
        fast values; the sequence then restarts after this design. dict(a, b, n, from_design) or None while that
        suffix has too few designs for the fit: the correction and the sequence stay, and the next design signals
        again."""
        idx = [i for i, d in enumerate(self.designs)
               if (d["fast"].get(lane) or {}).get(k) and d["precise"]["mean"].get(k)
               and d["fast"][lane][k] > 0 and d["precise"]["mean"][k] > 0]
        idx = idx[-last:] if last else idx
        ab = self.fit([(self.designs[i]["fast"][lane][k], self.designs[i]["precise"]["mean"][k]) for i in idx])
        if ab is None:
            return None
        self.since[(lane, k)] = len(self.designs)
        self.corr[(lane, k)] = (float(ab[0]), float(ab[1]))
        return dict(a=float(ab[0]), b=float(ab[1]), n=len(idx), from_design=idx[0] + 1)

    def report(self):
        """{lane: {objective: state}} now, the signals so far, the noise model in use."""
        return dict(designs=len(self.designs), tests=self.tests,
                    lanes={lane: {k: self.state(lane, k) for k in self.keys(lane)} for lane in LANES},
                    noise={k: dict(rel_sd=v[0], dof=v[1]) for k, v in self.noise().items()},
                    signals=self.events)
