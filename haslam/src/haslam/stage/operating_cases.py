# SPDX-License-Identifier: GPL-3.0-or-later
"""Fixed-copper experiments. No physical approvals or changes to stored intent."""
from copy import deepcopy
import math
import hashlib
import pickle
from math import isclose, isfinite

from . import feedback, thermal
from haslam.route.critical_modules import DT_MAX_K


def _between(lo, hi, t):
    """The point a share t in [0, 1] of the way from lo to hi on a log scale (the facts' own reading of an interval,
    haslam.intent.facts.interval: its typical is the geometric mean)."""
    if not 0 <= t <= 1 or not 0 < lo <= hi:
        raise ValueError("invalid interval position")
    return lo * (hi / lo) ** t


def probe(facts, *, load=None, hot=False, rail=None, endpoint=None):
    """Move only the loads haslam.stage.demand assumed, each over its own assumed interval, together with the
    generated allocations that share them. load: a position t in [0, 1] within each assumed interval (0 its low
    end, 1 its high end, log scale). hot: the hot end of the thermal environment (thermal_environment)."""
    from .demand import assumed
    data = deepcopy(facts)
    rows = assumed(data)
    if load is not None:
        by_rail = {}
        cells = [r for r in rows.values() if r.get("what") == "I_out_A"]
        if not cells:
            raise ValueError("no assumed load to move")
        for r in cells:
            cell = data["cells"][r["subject"]]
            if "I_A" in cell or "I_switch_A" in cell:
                raise ValueError("ambiguous generated demand")
            new = _between(*r["interval"], load)
            by_rail.setdefault(r.get("rail"), []).append(new / cell["I_out_A"])
            cell["I_out_A"] = new
            r.update(value=new, case=f"load at {load:g} of its assumed interval")
        for r in rows.values():
            if "share_of" not in r:
                continue
            if "I_A" in data.get("nets", {}).get(r["share_of"], {}):
                raise ValueError("explicit rail demand conflicts with allocation")
            owners = by_rail.get(r["share_of"], [])
            if len(owners) != 1:
                raise ValueError("generated allocation without one owning load")
            shares = data["parts"][r["subject"]][r["what"]]
            shares[r["rail"]] *= owners[0]
            r["value"] = shares[r["rail"]]
    if hot:
        spec = data.setdefault("requirements", {}).setdefault("thermal", {})
        for key, (value, row) in thermal_environment(facts, end="hot").items():
            spec[key] = value
            if row:
                data.setdefault("provenance", {}).setdefault("assumed", {})[f"requirements.thermal.{key}"] = row
    if rail is not None:
        net = data["nets"][rail]
        if endpoint not in (0, -1) or "range_V" not in net:
            raise ValueError("unsupported rail endpoint")
        v = net["range_V"][endpoint]
        if not isfinite(v) or v <= 0:
            raise ValueError("invalid rail voltage")
        net.update(V_V=v, range_V=[v, v])
    return data


def thermal_environment(facts, end):
    """{T_amb_C, airflow_h_W_m2K: (value, assumption row or None)} at one end of the thermal environment: "hot" the
    highest ambient and the weakest surface cooling, "typical" their typical values. Each from the facts where they
    state it, else from the heat band's labelled priors (haslam.stage.thermal.environment_priors), whose row says so."""
    from .thermal import environment_priors
    out = {}
    for key, p in environment_priors(facts).items():
        value = (p.hi if key == "T_amb_C" else p.lo) if end == "hot" else p.typ
        row = None if p.source == "intent" else dict(
            subject="requirements.thermal", what=key, value=value, unit=p.unit, interval=[p.lo, p.hi],
            source=p.source, basis=p.basis, fact=f"requirements.thermal.{key}")
        out[key] = (value, row)
    return out


def envelope(facts, records, dense=False):
    """One factor at a time. Leave explicit cell voltages and upstream outputs fixed."""
    from .demand import assumed
    yield "nominal", "required", facts
    generated = any(r.get("what") == "I_out_A" for r in assumed(facts).values())
    if generated:
        for name, t in (("low", 0.), ("high", 1.)):
            yield f"load-{name}", "probe", probe(facts, load=t)
    yield "hot", "probe", probe(facts, hot=True)
    outputs = {r.get("out_net") for r in records.values()}
    for net, spec in sorted(facts.get("nets", {}).items()):
        users = [k for k, r in records.items() if r.get("in_net") == net]
        if not users or net in outputs or not spec.get("range_V"):
            continue
        if any("V_in_V" in facts["cells"][k] or "V_V" in facts["cells"][k] for k in users):
            continue
        for end, name in [(0, "low"), (-1, "high")]:
            yield f"{net}-{name}", "probe", probe(facts, rail=net, endpoint=end)
    if dense:
        # the corners of the thermal environment's own intervals (stated, else the labelled priors), and with
        # assumed loads each quarter of their intervals at both ends of the environment
        typical = {k: v for k, (v, _) in thermal_environment(facts, "typical").items()}
        hot = {k: v for k, (v, _) in thermal_environment(facts, "hot").items()}
        if not generated:
            for amb in sorted({typical["T_amb_C"], hot["T_amb_C"]}):
                for h in sorted({typical["airflow_h_W_m2K"], hot["airflow_h_W_m2K"]}):
                    q = deepcopy(facts)
                    spec = q.setdefault("requirements", {}).setdefault("thermal", {})
                    spec.update(T_amb_C=amb, airflow_h_W_m2K=h)
                    if q != facts:
                        yield f"thermal-{amb:g}-{h:g}", "challenge", q
        else:
            for t in (.25, .5, .75, 1.):
                for warm in (False, True):
                    if warm or t != 1.:
                        yield f"check-{t:g}-{'hot' if warm else 'base'}", "challenge", probe(facts, load=t, hot=warm)


def check_point(kind, op):
    vi, vo = op["V_in"], op.get("V_out")
    if not all(isfinite(x) and x > 0 for x in (vi, op["I"], op["f"])):
        raise ValueError("invalid excitation")
    if kind in ("buck", "boost"):
        if not vo or not isfinite(vo) or vo <= 0 or (vi <= vo if kind == "buck" else vi >= vo):
            raise ValueError("outside conversion region")


def stamp(*items):
    """Ephemeral mutation guard for local model objects. Never deserialize input."""
    return hashlib.sha256(pickle.dumps(items, protocol=5)).digest()


class Mesh:
    """One private, immutable board and refill per session. Never share between designs."""
    def __init__(self, board, fills):
        self.board, self.fills = board, fills
        self.grids = {}
        self._stamp = stamp(board, fills)

    def __call__(self, board, fills, pitch, budget):
        if board is not self.board or fills is not self.fills:
            raise ValueError("new geometry requires new session")
        if stamp(board, fills) != self._stamp:
            raise ValueError("changed board or refill requires new session")
        key = pitch, budget
        if key not in self.grids:
            self.grids[key] = thermal.Grid(board, fills, pitch, budget)
        return self.grids[key]


def assess(module):
    """Smallest signed headroom in K, with via/width ratios mapped by I² scaling."""
    t = module["thermal"]
    if t["state"] != "estimated":
        return dict(state=t["state"], margin_K=None)
    gaps = [k for k in ("shortfalls", "unresolved_packages") if t.get(k)]
    if any(r["state"] == "unresolved" for s in feedback.SCREENS for r in module[s]["results"]):
        gaps.append("unresolved path")
    if any(r["state"] == "no_dc_excitation" for r in module["dc_screen"]["results"]):
        gaps.append("unexcited exit")
    paths = list(feedback.paths(module))
    currents = {e["net"]: e["port"].get("current_A") for e in module.get("escapes", [])}
    for path in module["output_stress"]["results"]:
        if path.get("declared_A") and path["state"] == "nominal":
            current = currents.get(path["net"])
            if current is None or current + 1e-6 < path["declared_A"]:
                gaps.append("DC plan below independent output demand")
    if not paths:
        gaps.append("no solved path")
    margins = [(DT_MAX_K - t["peak_rise_K"], "board")]
    margins.extend((v["limit_C"] - v["junction_C"], ref) for ref, v in t["packages"].items())
    for (field, _, net), row in paths:
        margins.append((DT_MAX_K * (1 - feedback.stress(row)), f"{field}/{net}"))
        if row["over_limit"] and margins[-1][0] >= 0:
            gaps.append("unpriced overload")
    if not all(isfinite(v) for v, _ in margins):
        raise ValueError("nonfinite margin")
    value, control = min(margins)
    return dict(state="partial" if gaps else "estimated", gaps=gaps, margin_K=value, control=control)


def rank(candidates, names, tolerance=0.):
    """Same scenarios for all. Minimize nominal hot copper W and maximize worst headroom."""
    names = tuple(names)
    if "nominal" not in names or not isfinite(tolerance) or tolerance < 0:
        raise ValueError("need nominal and a finite nonnegative tolerance")
    rows = {}
    for label, results in candidates.items():
        if any(results.get(n, {}).get("state") != "estimated" for n in names):
            continue
        if any(not isfinite(results[n]["margin_K"]) for n in names):
            continue
        nominal = results["nominal"]
        worst = min(names, key=lambda n: results[n]["margin_K"])
        metrics = nominal["copper_W"], -results[worst]["margin_K"]
        if all(map(isfinite, metrics)) and metrics[0] >= 0:
            rows[label] = metrics
    if not rows:
        return dict(nominal=None, robust=None, pareto=[])
    best = min(rows, key=rows.get)
    front = [k for k, (w, p) in rows.items()
             if not any(a <= w and b <= p and (a, b) != (w, p) for a, b in rows.values())]
    allowed = [k for k in front if rows[k][0] <= rows[best][0] * (1 + tolerance)
               and candidates[k]["nominal"]["margin_K"] >= min(0., candidates[best]["nominal"]["margin_K"])]
    return dict(nominal=best, robust=min(allowed, key=lambda k: rows[k][::-1], default=None), pareto=front)


def winding(kind, op, limits=None):
    """Conditional triangular CCM estimate. Ratings must be supplied at this temperature."""
    if kind not in ("buck", "boost"):
        return dict(mode="independent terminal stress", missing=["phase waveform"])
    check_point(kind, op)
    d = op["V_out"] / op["V_in"] if kind == "buck" else 1 - op["V_in"] / op["V_out"]
    if not isclose(d, op["D"], abs_tol=1e-8) or not op.get("L_ind"):
        return dict(mode="unknown", missing=["unclamped duty or inductance"])
    mean = op["I"] if kind == "buck" else op["I_switch"]
    if not mean or mean <= 0:
        return dict(mode="unknown", missing=["inductor current"])
    ripple = op["V"] * d * (1 - d) / (op["L_ind"] * op["f"])
    # Boost volt-seconds use Vout, buck volt-seconds use Vin.
    if ripple >= 2 * mean:
        return dict(mode="possible discontinuous conduction", missing=["light load control law"])
    peak = mean + ripple / 2
    rms = math.sqrt(mean**2 + ripple**2 / 12)
    demand = dict(saturation_A=peak, switch_peak_A=peak, rms_A=rms)
    margins = {}
    for key, value in (limits or {}).items():
        if key not in demand or not isfinite(value) or value <= 0:
            raise ValueError("invalid winding rating")
        margins[key] = value - demand[key]
    return dict(mode="conditional CCM", peak_A=peak, rms_A=rms, ripple_pp_A=ripple,
                margins_A=margins, missing=sorted(demand.keys() - margins.keys()))


def compare(candidates, names, challenges=(), tolerance=0.):
    """Separate covered ranking from measurements of incomplete designs."""
    names, challenges = list(names), list(challenges)
    if "nominal" not in names or not isfinite(tolerance) or tolerance < 0:
        raise ValueError("need nominal and a finite nonnegative tolerance")
    table = {}
    for label, results in candidates.items():
        def worst(keys):
            values = [(results[n]["margin_K"], n) for n in keys
                      if results.get(n, {}).get("margin_K") is not None]
            margin, name = min(values, default=(None, None))
            return dict(name=name, margin_K=margin,
                        missing=[n for n in keys if results.get(n, {}).get("state") != "estimated"])
        sparse = worst(names)
        dense = worst(names + list(challenges))
        table[label] = dict(screen=sparse, challenge=dense,
                            missed_failure=None if dense["missing"] else dense["margin_K"] < 0 <= sparse["margin_K"])
    return dict(table=table, screen=rank(candidates, names, tolerance),
                dense=rank(candidates, names + list(challenges), tolerance))


def check_widths(board, exits):
    widths = [t.width for t in board.tracks] + [e["port"]["w_mm"] for e in exits]
    if any(not isfinite(w) or w <= 0 for w in widths):
        raise ValueError("nonpositive or invalid copper width")


def terminal_capacity(board, exits, path):
    """Conditional 10 K single-terminal capacity, assuming unchanged linear DC flow."""
    from .escape import _current_width
    if path["state"] != "nominal" or not path.get("load_A"):
        return None
    port = next(e["port"] for e in exits if e["net"] == path["net"])
    width, layer = port["w_mm"], port["layer"]
    # Invert the configured stackup-specific width law, including internal layers.
    low, high = 0., path["load_A"]
    for _ in range(32):
        if _current_width(board, high, layer) > width:
            break
        high *= 2
    else:
        return None
    for _ in range(32):
        middle = (low + high) / 2
        if _current_width(board, middle, layer) > width:
            high = middle
        else:
            low = middle
    bounds = {"width": low}
    if path["rise_K"] > 0:
        bounds["sheet"] = path["load_A"] * math.sqrt(DT_MAX_K / path["rise_K"])
    if path.get("max_via_util"):
        bounds["barrel"] = path["load_A"] / path["max_via_util"]
    return dict(conditional_A=min(bounds.values()), bounds_A=bounds)


def compare_envelopes(documents, tolerance=0.):
    """Compare like for like, refusing modified loads, boards, or mesh policies."""
    first = next(iter(documents.values()))
    keys = ("board_sha256", "fine", "cases", "records")
    names = [name for name, role, _ in first["cases"] if role != "challenge"]
    held = [name for name, role, _ in first["cases"] if role == "challenge"]
    groups = {}
    for label, doc in documents.items():
        if any(doc[k] != first[k] for k in keys):
            raise ValueError("unmatched operating envelopes")
        for entry in doc["candidates"]:
            group = groups.setdefault(tuple(sorted(entry["cells"])), {})
            if label in group:
                raise ValueError("duplicate group")
            group[label] = {} if "rejected" in entry else entry["rows"]
    return [dict(cells=list(group), **compare({k: rows.get(k, {}) for k in documents}, names, held, tolerance))
            for group, rows in groups.items()]
