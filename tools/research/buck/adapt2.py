# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Output-directed refinement. Thresholds apply to RMS observations at the stated drive."""
import numpy as np
from field2 import Dense, Unsupported, geometry, maxwell


MATERIAL = "Not evaluated. All material properties held fixed during refinement."


def adaptive_charge(mesh, *, grant, eps_r=1., levels=6, floor_F=1e-18):
    """Mark panels by the largest charge per sqrt(area) across unit excitations."""
    if not np.isfinite(floor_F) or floor_F <= 0 or levels < 1:
        raise ValueError("invalid refinement policy")
    def finish(state, reason):
        return dict(state=state, reason=reason, levels=rows, material_uncertainty=MATERIAL)

    rows, stable = [], 0
    for level in range(levels):
        try:
            names, C, q = maxwell(mesh, grant=grant, eps_r=eps_r)
            change = None
            if rows:
                change = np.max(abs(C-rows[-1]["C"])/np.maximum(.01*abs(C), floor_F))
                stable = stable+1 if change < 1 else 0
            rows.append(dict(faces=len(mesh.xyz), C=C, ratio=change, names=names))
            if stable == 2:
                return finish("converged", "two successive refinements")
            if level+1 < levels:
                score = np.max(abs(q), axis=1)/np.sqrt(geometry(mesh)[1])
                mesh = mesh.refine(np.argsort(-score, kind="stable")[:max(1, int(.15*len(score)))])
        except MemoryError as exc:
            return finish("memory_bound", str(exc))
        except (ArithmeticError, np.linalg.LinAlgError) as exc:
            return finish("unresolved", str(exc))
    return finish("unresolved", "refinement limit")


def _weights(x):
    return x/max(np.sum(x), np.finfo(float).tiny)


def _jump(mesh, current):
    # RT0 normal flux is continuous but tangential gradients need not be.
    # Prefer sheet regions where the computed current is changing rapidly.
    from mesh2 import _edges, _key
    seen = {}
    result = np.zeros(len(current))
    for i, tri in enumerate(mesh.xyz):
        for a, b in _edges(tri):
            j = seen.setdefault(_key(a, b), i)
            if i != j:
                delta = abs((current[i]-current[j]) @ (a-b))
                result[i] += delta**2
                result[j] += delta**2
    return result


def indicators(mesh, drive, reciprocal):
    """Local power and reciprocal current products weighted by cell diameter.

    A heuristic for selecting refinements. Only measured output changes
    count toward convergence. Include pure charge modes and a coverage term.
    """
    _, area, _ = geometry(mesh)
    diameter = np.linalg.norm(mesh.xyz-np.roll(mesh.xyz, 1, axis=1), axis=2).max(axis=1)
    jumps = _jump(mesh, drive.sheet_A_m)
    score = _weights(drive.heat_W) + .25*_weights(abs(drive.charge)) + 2*_weights(jumps)
    for adj in reciprocal:
        score += _weights(np.sqrt(drive.heat_W*adj.heat_W))
        score += 2*_weights(np.sqrt(jumps*_jump(mesh, adj.sheet_A_m)))
        score += .25*_weights(abs(adj.charge))
    # Include the receiving trace even when it carries almost no real power.
    for adj in reciprocal:
        score += .5*_weights(adj.heat_W)
    return diameter*(score+.5*_weights(area))


def adaptive(mesh, frequency, drive, probes, *, grant, loads=(), eps_r=1., edge_s=None,
             levels=7, rtol=.01, voltage_floor=1e-8, loss_floor=1e-10, backend=Dense):
    """One ampere at drive. Each probe is an ordered pair of electrode names.

    Record real and imaginary parts separately so a large DC resistance
    cannot mask an inaccurate inductance. Weak terms use absolute floors.
    """
    if not (0 < rtol <= .01 and voltage_floor > 0 and loss_floor > 0 and levels >= 1):
        raise ValueError("invalid refinement policy")
    if not all(np.isfinite([voltage_floor, loss_floor])):
        raise ValueError("invalid absolute floor")
    if "input" in probes:
        raise ValueError("input is a reserved observation")
    rows, stable = [], 0
    def finish(status, reason):
        return dict(state=status, reason=reason, levels=rows, material_uncertainty=MATERIAL)

    for level in range(levels):
        try:
            op = backend(mesh, frequency, grant=grant, loads=loads, eps_r=eps_r, edge_s=edge_s)
            r = op.solve(*drive)
            diff = lambda pair: r.voltage[pair[0]]-r.voltage[pair[1]]
            metrics = {"loss_W": float(r.heat_W.sum())}
            for name, pair in {"input": drive, **probes}.items():
                value = diff(pair)
                metrics[name+"_real_V"] = float(value.real)
                if frequency:
                    metrics[name+"_imag_V"] = float(value.imag)
            if abs(r.balance_W) > loss_floor+1e-8*metrics["loss_W"]:
                raise ArithmeticError("power balance")
            changes = {}
            if rows:
                for k, v in metrics.items():
                    limit = max(rtol*abs(v), loss_floor if k == 'loss_W' else voltage_floor)
                    changes[k] = abs(v-rows[-1]["metrics"][k])/limit
                stable = stable+1 if max(changes.values()) < 1 else 0
            rows.append(dict(faces=len(mesh.xyz), metrics=metrics, ratios=changes,
                             residual=float(r.residual), kcl_A=float(r.kcl_A),
                             balance_W=float(r.balance_W), estimate=op.estimate,
                             delay_s=float(op.delay_s), resonance_floor_Hz=op.resonance_floor_Hz))
            if stable == 2:
                return finish("converged", "two successive refinements")
            if level+1 < levels:
                dual = [op.solve(*p) for p in probes.values()]
                score = indicators(mesh, r, dual)
                k = max(1, int(np.ceil(len(score)*.10)))
                marked = np.argsort(-score, kind="stable")[:k]
                del op, dual, r
                mesh = mesh.refine(marked)
        except MemoryError as exc:
            return finish("memory_bound", str(exc))
        except Unsupported as exc:
            return finish("unsupported", str(exc))
        except (ArithmeticError, np.linalg.LinAlgError) as exc:
            return finish("unresolved", str(exc))
    return finish("unresolved", "refinement limit")
