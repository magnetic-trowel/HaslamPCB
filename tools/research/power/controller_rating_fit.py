# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The rating prior of a converter controller that no datasheet or table rates (haslam.excite.loads.CLASS_A): its
output-current rating by topology class, from the datasheet library's verified I_out max of switching regulators and
chargers.

    python controller_rating_fit.py [LIBRARY]          (default $HASLAM_DATASHEETS or ~/haslam-datasheets)

Class from the datasheet's own words (the facts' family, notes and part text): "buck-boost", "SEPIC", "inverting" ->
buckboost (the 4-switch and inverting stages); "boost" or "step-up" -> boost; "buck" or "step-down" -> buck; a charger
(kind charger) is a buck unless its words say otherwise. Without such words, from its voltages: an output range whose
top is above the input's maximum is a boost, one below it a buck (equal: left out).
One value per part (the build_part_table rule: typical, else max, else min); a family's variants count once (the same
part name). Per class: n, the median (the typical) and the 10 / 90 % quantiles (the interval), and the classes pooled.
Package: the facts' package text is binned by its pin count (<= 6 pins: SOT-23-5/6, TSOT, SC-70; 7-12: SOIC-8, DFN,
MSOP-10; > 12) to see whether a package's size tightens the prior (printed; not used unless it separates cleanly).
"""
import glob
import json
import os
import re
import statistics
import sys

BUCKBOOST = re.compile(r"buck[- ]?boost|sepic|inverting|cuk", re.I)
BOOST = re.compile(r"\bboost|step[- ]?up", re.I)
BUCK = re.compile(r"\bbuck|step[- ]?down", re.I)


def value(v):
    if not isinstance(v, dict) or not v.get("verified"):
        return None
    for c in ("typ", "max", "min"):
        if isinstance(v.get(c), (int, float)) and v[c] > 0:
            return float(v[c])
    return None


def pins(pkg):
    m = re.search(r"(\d+)", (pkg or "").replace("SOT-23-", "SOT23_").replace("SOT23_", "SOT-")) if pkg else None
    t = (pkg or "").upper()
    if re.search(r"SOT-?23-?[56]|TSOT|SC-?70|SOT-?563|SOT-?23\b|SOT-?89|TO-?92", t):
        return "<=6"
    m = re.search(r"(?:SO|SOIC|MSOP|DFN|QFN|SON|WSON|TSSOP|HTSSOP|VQFN|LGA|BGA|ESOP|SOP|HSOP|TO-220|TO-263|DDPAK)[-_ ]?(\d+)", t)
    if not m:
        m = re.search(r"-(\d+)\b", t)
    if not m:
        return None
    n = int(m.group(1))
    return "<=6" if n <= 6 else "7-12" if n <= 12 else ">12"


def rows(lib):
    out, seen = [], set()
    for p in sorted(glob.glob(os.path.join(os.path.expanduser(lib), "facts", "*.json"))):
        d = json.load(open(p))
        if not d.get("identified") or d.get("kind") not in ("switching_regulator", "charger"):
            continue
        v = d.get("values") or {}
        I = value(v.get("I_out_max_A"))
        if I is None:
            continue
        words = " ".join(str(d.get(k) or "") for k in ("family", "notes", "part", "query"))
        cls = "buckboost" if BUCKBOOST.search(words) else "boost" if BOOST.search(words) else \
            "buck" if BUCK.search(words) or d.get("kind") == "charger" else None
        if cls is None:
            vo, vi = v.get("V_out_V"), v.get("V_in_max_V")
            top = lambda x: max([x[c] for c in ("min", "typ", "max") if isinstance(x, dict) and isinstance(x.get(c), (int, float))] or [0])
            if isinstance(vo, dict) and isinstance(vi, dict) and top(vo) and top(vi):
                cls = "boost" if top(vo) > top(vi) else "buck" if top(vo) < top(vi) else None
        name = re.sub(r"[-_ (].*", "", d.get("part") or "").upper()
        if not cls or (name, cls) in seen:
            continue
        seen.add((name, cls))
        pk = v.get("package")
        pk = " ".join(str(pk.get(k) or "") for k in ("typ", "value", "conditions")) if isinstance(pk, dict) else pk
        out.append(dict(part=d.get("part"), cls=cls, I=I, pkg=str(pk or ""), pins=pins(str(pk or ""))))
    return out


def q(xs, p):
    xs = sorted(xs)
    k = p * (len(xs) - 1)
    lo = int(k)
    return xs[lo] + (xs[min(lo + 1, len(xs) - 1)] - xs[lo]) * (k - lo)


def stats(xs):
    return dict(n=len(xs), median=round(statistics.median(xs), 3), q10=round(q(xs, 0.1), 3), q90=round(q(xs, 0.9), 3)) \
        if xs else dict(n=0)


if __name__ == "__main__":
    rs = rows(sys.argv[1] if len(sys.argv) > 1 else os.environ.get("HASLAM_DATASHEETS", "~/haslam-datasheets"))
    out = {c: stats([r["I"] for r in rs if r["cls"] == c]) for c in ("buck", "boost", "buckboost")}
    out["pooled"] = stats([r["I"] for r in rs])
    out["by_package_pins"] = {c: {b: stats([r["I"] for r in rs if r["cls"] == c and r["pins"] == b])
                                  for b in ("<=6", "7-12", ">12")} for c in ("buck", "boost")}
    out["package_unread"] = sum(1 for r in rs if r["pins"] is None)
    # the prior haslam.excite.loads.CLASS_A takes: per class, by package (<= 6 pins, > 6 pins) where a bin holds at least
    # MIN_N parts, else the class; a class under MIN_N parts takes the pooled converters
    MIN_N = 10
    prior = {}
    for c in ("buck", "boost", "buckboost"):
        cl = [r["I"] for r in rs if r["cls"] == c]
        base = stats(cl) if len(cl) >= MIN_N else dict(stats([r["I"] for r in rs]), pooled=True)
        bins = {}
        for b, sel in (("<=6", ("<=6",)), (">6", ("7-12", ">12"))):
            xs = [r["I"] for r in rs if r["cls"] == c and r["pins"] in sel]
            bins[b] = stats(xs) if len(cl) >= MIN_N and len(xs) >= MIN_N else base
        prior[c] = dict(any=base, **bins)
    out["prior"] = prior
    print(json.dumps(out, indent=1))
    for r in sorted(rs, key=lambda r: (r["cls"], r["I"])):
        print(f"{r['cls']:9s} {r['I']:6.3g} A  {r['pins'] or '?':5s} {r['pkg'][:30]:30s} {r['part'][:40]}", file=sys.stderr)
