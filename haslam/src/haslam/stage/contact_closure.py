# SPDX-License-Identifier: GPL-3.0-or-later
"""Close a signed contact solve against a separate thermal background."""

from copy import copy

import numpy as np

from haslam import materials as mat


def _equal(a, b):
    if not np.allclose(a, b, rtol=2e-7, atol=1e-11):
        raise ArithmeticError("contact power mismatch")


def _positive(values):
    if not np.isfinite(values).all() or np.any(values < 0):
        raise ValueError("invalid contact power")


class Samples:
    """Stage 08 signed callback. Lock physical keys and sample order before solving."""

    def __init__(self, scene, owners, *, board_fraction):
        if (
            scene.isolated
            or scene.missing
            or scene.unknown
            or scene.plan.get("shortfalls")
            or scene.rows
            or np.any(scene.q)
        ):
            raise ValueError("need an unexcited host with resolved packages")
        if (
            not 0 <= board_fraction <= 1
            or not owners
            or not set(owners.values()) <= set(scene.refs)
        ):
            raise ValueError("explicit contact ownership required")
        self.scene = scene
        self.owners = dict(owners)
        self.fraction = board_fraction
        self.index = {}
        self.factors = {}

    def __call__(self, kind, layer, key, xy, factor):
        tag = kind, layer, key
        m = self.scene.grid
        if (
            tag in self.index
            or layer not in m.names
            or kind not in ("lead", "interface", "foil", "barrel")
        ):
            raise ValueError("invalid or duplicate sample identity")
        f = np.asarray(factor)
        if f.ndim != 3 or not f.size or not np.isrealobj(f) or not np.isfinite(f).all():
            raise ValueError("invalid signed factors")
        if kind in ("lead", "interface") and key not in self.owners:
            raise ValueError("unowned land")
        idx = None
        if kind != "lead":
            points = np.asarray(xy, float)
            if points.shape != (len(f), 2) or not np.isfinite(points).all():
                raise ValueError("invalid sample positions")
            x, y = np.floor((points - [m.x0, m.y0]) / m.pitch).astype(int).T
            if (
                np.any(x < 0)
                or np.any(x >= m.nx)
                or np.any(y < 0)
                or np.any(y >= m.ny)
                or not m.active[y, x].all()
            ):
                raise ValueError("sample outside active board")
            idx = m.names.index(layer), y, x
            if kind == "interface":
                # A subcell pad may fall back to its centre cell. Require
                # same-face overlap without requiring exact raster equality.
                cells = m.contacts[self.owners[key]]
                if not any((idx[0], j, i) in cells for j, i in zip(y, x, strict=True)):
                    raise ValueError("interface misses package contact on this layer")
        elif xy is not None:
            raise ValueError("lead needs a package owner")
        self.index[tag] = idx
        self.factors[tag] = f.copy()

    def reference(self, second, terminal_W):
        """Contract the full uncentered second moment once, including DC."""
        from .contact_envelope import heat

        values = {tag: heat(f, second) for tag, f in self.factors.items()}
        _equal(sum(w.sum() for w in values.values()), terminal_W)
        return values

    def validate(self):
        for kind in ("lead", "interface"):
            keys = [k for t, l, k in self.index if t == kind]
            if len(keys) != len(self.owners) or set(keys) != set(self.owners):
                raise ValueError("missing physical contact")
        if not any(t == "foil" for t, l, k in self.index):
            raise ValueError("missing foil")
        for (kind, layer, key), f in self.factors.items():
            if kind == "interface" and ("lead", layer, key) not in self.index:
                raise ValueError("unpaired land")
            if kind != "barrel":
                continue
            _, start, end = key
            if start == end or layer not in (start, end) or len(f) != 1:
                raise ValueError("invalid barrel span")
            other = ("barrel", end if layer == start else start, key)
            if (
                other not in self.index
                or self.index[other][1:] != self.index[kind, layer, key][1:]
            ):
                raise ValueError("unpaired barrel ends")
            _equal(f, self.factors[other])

    def multipliers(self, rise):
        """Per-sample resistance ratios at the same cells used for deposition."""
        alpha = 1 + mat.ALPHA_CU * (self.scene.plan["ambient"] + rise - mat.T_REF_C)
        if not np.isfinite(alpha).all() or np.any(alpha <= 0):
            raise ValueError("nonphysical copper resistance")
        return {
            tag: alpha[idx]
            if tag[0] in ("foil", "barrel")
            else np.ones(len(self.factors[tag]))
            for tag, idx in self.index.items()
        }

    def deposit(self, values):
        """Partition reference watts at the latest currents, before copper TCR."""
        if values.keys() != self.index.keys():
            raise ValueError("sample identity changed")
        s = self.scene
        q = np.zeros_like(s.q)
        fixed = np.zeros_like(q)
        p = np.zeros_like(s.p)
        for tag, idx in self.index.items():
            kind, _, key = tag
            w = np.asarray(values[tag], float)
            if w.shape != (len(self.factors[tag]),):
                raise ValueError("sample order or length changed")
            _positive(w)
            if kind == "barrel" and tag[1] == key[1]:
                _equal(w, values["barrel", key[2], key])
            if kind in ("foil", "barrel"):
                np.add.at(q, idx, w)
            else:
                share = self.fraction if kind == "interface" else 0.0
                if share:
                    np.add.at(fixed, idx, w * share)
                p[s.refs.index(self.owners[key])] += w.sum() * (1 - share)
        return q, fixed, p

    def solve(
        self, respond, *, tolerance_K=1e-5, steps=40, relax=1.0, on_converged=None
    ):
        """respond(ratios) returns reference watts at redistributed currents and hot terminal W."""
        if not 0 < relax <= 1 or not 0 < tolerance_K <= 0.001 or steps < 1:
            raise ValueError("invalid closure settings")
        self.validate()
        base = self.scene
        if np.any(base.q) or base.rows:
            raise ValueError("background already has sheet power")
        s = copy(base)
        net = base._network()
        rise = np.zeros_like(s.q)
        history = []
        for _ in range(steps):
            ratios = self.multipliers(rise)
            values, watts = respond({tag: r.copy() for tag, r in ratios.items()})
            q, fixed, p = self.deposit(values)
            if not np.isfinite(watts) or watts < 0:
                raise ValueError("invalid terminal power")
            _equal(sum(np.dot(ratios[tag], w) for tag, w in values.items()), watts)
            s.q = q
            s.bypass_heat = (
                fixed if base.bypass_heat is None else base.bypass_heat + fixed
            )
            s.p = base.p + p
            result = s.solve_sources(net, capture=True)
            if result["state"] != "estimated":
                return {"verified": False, "state": result["state"], "history": history}
            error = float(np.max(np.abs(s.field - rise)))
            deposited = result["copper_W"] + fixed.sum() + p.sum()
            history.append((error, float(deposited - watts)))
            if error <= tolerance_K and abs(deposited - watts) <= 1e-8 + 1e-7 * watts:
                if abs(result["energy_residual_W"]) > 1e-6 * max(
                    1.0, result["total_W"]
                ):
                    raise ArithmeticError("thermal balance mismatch")
                hot = self.multipliers(s.field)
                barrels = [
                    {
                        "span": k,
                        "layer": l,
                        "reference_W": float(values[t, l, k][0]),
                        "resistance_ratio": float(hot[t, l, k][0]),
                        "hot_W": float(hot[t, l, k] @ values[t, l, k]),
                    }
                    for t, l, k in hot
                    if t == "barrel"
                ]
                result["fixed_board_W"] = result.pop("bypass_W")
                if on_converged is not None:
                    on_converged(s)
                return dict(
                    result,
                    verified=False,
                    state="conditional",
                    history=history,
                    terminal_W=float(watts),
                    barrel_ends=barrels,
                    land_package_W=dict(zip(s.refs, p.tolist(), strict=True)),
                )
            if len(history) > 1 and error >= history[-2][0]:
                relax = max(relax / 2, min(0.125, relax))
            rise += relax * (s.field - rise)
        return {"state": "nonconverged", "verified": False, "history": history}


def _reference(model):
    if getattr(model, "_hot", False) or any(
        np.any(np.asarray(getattr(b, "half_mean_C", mat.T_REF_C)) != mat.T_REF_C)
        for b in getattr(model, "barrels", ())
    ):
        raise ValueError("need unheated reference model")


def reprice(model, ratios):
    """Direct reference reassembly for Stage 08 ContactSheet and ContactStack."""
    from scipy.sparse import coo_matrix

    _reference(model)
    hot = copy(model)
    hot._hot = True
    hot.factor = model.factor.copy()
    for layer, section in model.faces:
        hot.factor[section] /= ratios["foil", layer, None]
    i, j = np.broadcast_arrays(model.ids[:, :, None], model.ids[:, None, :])
    k = (model.grad.transpose(0, 2, 1) @ model.grad) * hot.factor[:, None, None]
    shape = model.matrix.shape
    hot.matrix = coo_matrix((k.ravel(), (i.ravel(), j.ravel())), shape=shape).tocsc()
    if hasattr(model, "barrels"):
        hot.resistance = model.resistance.copy()
        if hasattr(model, "half_ohm"):
            hot.half_ohm = model.half_ohm.copy()
        for n, b in enumerate(model.barrels):
            key = b.key, b.start, b.end
            if hasattr(model, "half_ohm"):
                hot.half_ohm[n] *= [
                    ratios["barrel", side, key][0] for side in (b.start, b.end)
                ]
                hot.resistance[n] = hot.half_ohm[n].sum()
            else:
                hot.resistance[n] *= _span_ratio(ratios, key)
        i, j = model.ends.T
        g = 1 / hot.resistance
        hot.matrix += coo_matrix(
            (np.r_[g, g, -g, -g], (np.r_[i, j, i, j], np.r_[i, j, j, i])), shape=shape
        ).tocsc()
    return hot


def _span_ratio(ratios, key):
    _, start, end = key
    return 0.5 * sum(float(ratios["barrel", layer, key][0]) for layer in (start, end))


def fixed_drive(
    scene,
    model,
    drives,
    second,
    owners,
    *,
    specific,
    board_fraction,
    lead_ohm=0.0,
    groups=None,
    redistribute=True,
    **settings,
):
    """Prescribed terminal second moment. No AC impedance or voltage rebalance."""
    from .contact_envelope import heat

    if np.iscomplexobj(drives) or np.iscomplexobj(second):
        raise ValueError("expected real drives and real second moment")
    _reference(model)
    grid = scene.grid
    args, kwargs = model._rebuild
    thickness = (
        {layer: t for layer, (_, t) in args[0].items()}
        if hasattr(model, "barrels")
        else {kwargs["layer"]: kwargs["thickness_mm"]}
    )
    for layer, t in thickness.items():
        if not np.isclose(t, grid.board.stackup.cu_thickness[grid.names.index(layer)]):
            raise ValueError("foil thickness differs from thermal host")
    for b in getattr(model, "barrels", ()):
        start, end = sorted([grid.names.index(b.start), grid.names.index(b.end)])
        matches = [
            v
            for v in grid.vias
            if start in v.layers
            and end in v.layers
            and np.allclose((v.x, v.y), b.xy, rtol=0, atol=1e-7)
            and np.isclose(v.drill, b.drill_mm)
        ]
        if (
            len(matches) != 1
            or not np.isclose(b.plating_mm, mat.VIA_PLATING_MM)
            or not np.isclose(b.span_mm, sum(grid.board.stackup.gaps[start:end]))
        ):
            raise ValueError("barrel geometry differs from thermal host")
    d = np.asarray(drives, float)
    moment = np.asarray(second, float)
    if d.ndim != 2 or moment.shape != (len(d), len(d)):
        raise ValueError("incompatible drive and moment")
    samples = Samples(scene, owners, board_fraction=board_fraction)
    options = {"groups": groups, "lead_ohm": lead_ohm}
    cold = model.solve(d, specific, signed=samples, **options)

    def power(result):
        return float(np.sum((d @ result.volts.T) * moment))

    baseline = samples.reference(moment, power(cold))

    def respond(ratios):
        if not redistribute:
            return baseline, sum(float(w @ ratios[tag]) for tag, w in baseline.items())
        hot = reprice(model, ratios)
        values = {}

        def emit(kind, layer, key, xy, f):
            tag = kind, layer, key
            # Older stacks divide span power evenly. New stacks already
            # price each end locally. Undo exactly the multiplier emitted.
            factor = ratios[tag]
            if kind == "barrel" and not hasattr(hot, "half_ohm"):
                factor = _span_ratio(ratios, key)
            values[tag] = heat(f, moment) / factor

        result = hot.solve(d, specific, signed=emit, **options)
        return values, power(result)

    result = samples.solve(respond, **settings)
    if "barrel_ends" in result:
        spans = {k: i for i, k in enumerate(getattr(cold, "span_keys", ()))}
        for row in result["barrel_ends"]:
            idx = spans[row["span"]]
            row["rms_A"] = float(
                np.sqrt(2 * row["reference_W"] / model.resistance[idx])
            )
            amps = cold.barrel_A[:, idx]
            row["cold_rms_A"] = float(np.sqrt(max(0.0, amps @ moment @ amps)))
    return dict(
        result,
        cold_terminal_W=power(cold),
        redistributed=redistribute,
        scope="fixed drive contact subsystem, other rails and impedance unverified",
    )


def contact_point(result, rise_K, limits_A):
    """For operating_limits.boundary. Require explicit RMS limits per physical span."""
    from .operating_limits import number, point

    out = point(result, number(rise_K))
    out.update(verified=False, scope="contact subsystem only")
    if out["state"] == "unknown":
        return out
    if not result["redistributed"]:
        return dict(out, state="unknown", reason="frozen current split")
    rows = {row["span"]: row for row in result["barrel_ends"]}
    if rows.keys() != limits_A.keys() or any(number(x) <= 0 for x in limits_A.values()):
        raise ValueError("require one positive RMS limit per span")
    if rows:
        ratios = {
            key: number(row["rms_A"]) / limits_A[key] for key, row in rows.items()
        }
        key = max(ratios, key=ratios.get)
        out.update(
            limiting_span=key,
            max_barrel_rms_ratio=ratios[key],
            rms_A=rows[key]["rms_A"],
            cold_rms_A=rows[key]["cold_rms_A"],
            span_limit_A=limits_A[key],
        )
        if ratios[key] > 1:
            out["failures"].append("via_rms")
            out["state"] = "exceeds"
    return out
