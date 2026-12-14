# SPDX-License-Identifier: GPL-3.0-or-later
"""Passive reduced copper network for coherent commutation loops."""
from dataclasses import dataclass
import numpy as np
from . import loop_matrix, loop_pose


@dataclass(frozen=True)
class Model:
    patterns: tuple
    transform: np.ndarray
    r: np.ndarray
    l: np.ndarray
    band: tuple

    def at(self, hz):
        if not self.band[0] <= hz <= self.band[1]:
            raise ValueError("outside extraction band")
        n = self.transform.shape[1]
        w = 2*np.pi*hz
        z = self.r + 1j*w*self.l
        reduced = z[:n, :n].copy()
        if n < len(z):
            reduced -= z[:n, n:] @ np.linalg.solve(z[n:, n:], z[n:, :n])
        full = self.transform @ reduced @ self.transform.T
        return loop_matrix.LoopMatrix(self.patterns, hz, full.real, full.imag/w, n)


def project(snapshots, resistance, flux, patterns, transform, band):
    """Use one particular current and zero-injection redistributions.

    Real and imaginary solutions give a real subspace. Congruence preserves
    dissipated power and magnetic energy. Only internal currents are eliminated.
    """
    x = snapshots[0].real
    delta = np.column_stack([s.imag for s in snapshots]+[s.real-x for s in snapshots[1:]])
    u, singular, _ = np.linalg.svd(delta, full_matrices=False)
    q = np.column_stack([x, u[:, singular > 1e-8*max(1., singular[0])]])
    r = q.T @ (resistance[:, None]*q)
    l = np.column_stack([q.T @ flux(chunk.astype(complex)).real
                         for chunk in np.array_split(q, (q.shape[1]+3)//4, axis=1)])
    for a in (r, l):
        if (not np.isfinite(a).all() or not np.allclose(a, a.T, atol=1e-16, rtol=1e-7)
                or np.linalg.eigvalsh(a)[0] < -1e-10*np.linalg.norm(a)):
            raise ArithmeticError("nonpassive projected network")
    return Model(patterns, transform, (r+r.T)/2, (l+l.T)/2, band)


def extract(mesh, banks, anchors, checks):
    """Fresh unloaded mesh. Return validation residuals at unused frequencies."""
    from haslam.em.solve import Network, Operator, potentials_many
    from .builder import shared_paths
    anchors, checks = sorted(set(anchors)), sorted(set(checks))
    if (mesh.lumped or len(anchors)<2 or not checks or anchors[0] <= 0 or
            not np.isfinite(anchors+checks).all() or set(anchors)&set(checks)
            or not anchors[0] < checks[0] <= checks[-1] < anchors[-1]):
        raise ValueError("need copper-only mesh and independent in-band checks")
    drives, patterns = shared_paths(banks)
    basis, tx = loop_pose.drive_basis(drives)
    net = Network(mesh)
    op = Operator(net)
    samples, direct = [], {}
    for f in anchors+checks:
        rows = potentials_many(mesh, basis, f, net=net, op=op, tol=1e-10,
                               light=True, leak=1e-12, skip_open=True)
        if any(v is None or not info["converged"] for v, info in rows):
            raise ArithmeticError("open or unresolved copper")
        if f in anchors:
            samples.append(np.column_stack([info["I"] for _, info in rows]))
        z = np.array([[sum(v[k]*w for k,w in d.items()) for v,_ in rows] for d in basis])
        direct[f] = tx @ z @ tx.T
    model = project(samples, net.R, lambda x: op.L_apply(x)+net.Lc_apply(x),
                    patterns, tx, (anchors[0], anchors[-1]))
    errors = {}
    for f, z in direct.items():
        field = model.at(f)
        err = field.resistance_ohm + 2j*np.pi*f*field.inductance_H - z
        errors[f] = dict(held_out=f in checks, max_ohm=float(abs(err).max()),
                         relative=float(np.linalg.norm(err)/np.linalg.norm(z)))
        if not np.isfinite(errors[f]["relative"]):
            raise ArithmeticError("invalid comparison")
    return model, errors


def source_bank(bank, supply, return_pin):
    """Replace the capacitor pair by a physical connector for a source drive."""
    from dataclasses import replace
    first = bank.names[0]+"."
    drive = bank.drives[0]
    ends = [k for k in drive if k.startswith(first)]
    if (len(ends) != 2 or sorted(drive[k] for k in ends) != [-1., 1.] or
            supply == return_pin or supply in drive or return_pin in drive):
        raise ValueError("ambiguous external source")
    path = {k:v for k,v in drive.items() if k not in ends}
    path.update({supply: 1., return_pin: -1.})
    return replace(bank, names=((supply, return_pin), *bank.names),
                   parts=(None, *bank.parts), drives=(path, *bank.drives))


def pwm(harmonics, *, duty, current_A, ripple_pp_A, phase_turns, edge_fraction):
    """AC RMS coefficients of a linear on-ramp convolved with a centered box."""
    h = np.asarray(harmonics)
    if (not np.isfinite([duty,current_A,ripple_pp_A,phase_turns,edge_fraction]).all()
            or not 0 < edge_fraction < min(duty, 1-duty)
            or current_A <= 0 or abs(ripple_pp_A) >= 2*current_A
            or not np.all((h > 0) & (h == np.floor(h)))):
        raise ValueError("invalid finite-edge continuous-current pulse")
    x = np.pi*h*duty
    ramp = .5j*ripple_pp_A*(np.cos(x)-np.sinc(h*duty))/x
    return (np.sqrt(2)*duty*np.exp(-2j*np.pi*h*(phase_turns+duty/2))
            *np.sinc(h*edge_fraction)*(current_A*np.sinc(h*duty)+ramp))


def spectrum(model, series, pulses, *, fundamental_Hz, harmonics, frozen_Hz=None, resolve_edges=False):
    """Coherent switching on a common clock. AC only, one physical bank."""
    from dataclasses import replace
    amps = excitation(pulses, harmonics)
    h = np.arange(1,harmonics+1)
    frozen = model.at(frozen_Hz) if frozen_Hz is not None else None
    rows = []
    for f, x in zip(h*fundamental_Hz, amps, strict=True):
        field = model.at(f)
        if frozen is not None:
            field = replace(frozen, frequency_Hz=f)
        rows.append(loop_matrix.simultaneous(field, series, x))
    branch = np.stack([r["branch_A"] for r in rows])
    volts = np.stack([r["sink_V"] for r in rows])
    result = summarize(branch,volts,sum(r["copper_W"] for r in rows),
                     sum(r["external_W"] for r in rows))
    if resolve_edges:
        if frozen is not None:
            raise ValueError("use the same broadband realization throughout")
        result.update(edge_span(model,series,pulses,fundamental_Hz,amps,volts))
    return result


def excitation(pulses, harmonics):
    if not pulses or type(harmonics) is not int or harmonics < 1:
        raise ValueError("empty spectrum")
    h = np.arange(1, harmonics+1)
    amps = np.zeros((harmonics,len(pulses)), complex)
    for j, pulse in enumerate(pulses):
        params = dict(pulse)
        multiple = params.pop("clock_multiple", 1)
        if type(multiple) is not int or not 1 <= multiple <= harmonics:
            raise ValueError("need positive integer multiple of common clock in band")
        active = h % multiple == 0
        amps[active,j] = pwm(h[active]//multiple, **params)
    return amps


def summarize(branch, volts, copper, external):
    harmonics, sinks = volts.shape
    h = np.arange(1,harmonics+1)
    # Bound peak interpolation error using a second derivative bound.
    count = 32*harmonics
    wave = np.fft.irfft(np.vstack([np.zeros(sinks), volts]), n=count, axis=0)
    span = np.ptp(wave*count/np.sqrt(2), axis=0)
    error = np.sqrt(2)*np.sum(abs(volts)*(np.pi*h[:, None]/count)**2, axis=0)
    return dict(branch_rms_A=np.linalg.norm(branch,axis=0).tolist(),
                sink_rms_V=np.linalg.norm(volts,axis=0).tolist(),
                vpp_sample_V=span.tolist(), vpp_upper_V=(span+error).tolist(),
                copper_W=float(copper),
                external_W=float(external),
                harmonics=harmonics, verified=False)


def native(path, cells, cap_ids, shares, *, pitch, anchors, checks, source=None, contacts=()):
    """Rebuild every drive on the complete delivered refill, retaining idle contacts."""
    from haslam.board.kicad_file import load
    from haslam.circuit.brief import build
    from haslam.em.kicad import BoardMesh, canonical_order
    from haslam.excite import models
    from haslam.excite.evaluate import board_window
    from haslam.route.critical_recheck import fills_of
    if len(set(cells)) != len(cells) or not cells or not 0 < pitch < np.inf:
        raise ValueError("invalid cell list or pitch")
    b = canonical_order(load(str(path)))
    brief = build(b)
    elems = models.build(b, brief).circuit.elems
    by_id = {c["id"]: c for c in brief["structures"] if c["kind"] == "commutation_cell"}
    ids = set(cap_ids)
    for key in cells:
        ids.update(by_id[key]["caps"])
    banks = [loop_pose.bank(b, dict(by_id[key], caps=ids), elems, shares) for key in cells]
    if source is not None:
        banks = [source_bank(bank, *source) for bank in banks]
    labels = sorted(set(contacts).union(*(d for bank in banks for d in bank.drives)))
    mesh = BoardMesh(str(path), board_window(b), pitch, nsub=2, b=b, fills=fills_of(str(path)))
    for label in labels:
        mesh.pad(label)
    identity = tuple(sorted((f.ref, p.number, p.uuid, p.net) for f in b.footprints
                            for p in f.pads if f.ref+"."+p.number in labels))
    model, errors = extract(mesh.m, banks, anchors, checks)
    return model, errors, banks, identity


def impedance_peaks(model, series, grid):
    """Refine sampled driving-point peaks, keeping other sink currents zero.

    Searches are conditional on modal and user samples. No global peak bound.
    """
    from scipy.optimize import minimize_scalar
    from .impedance_search import with_modes
    grid = np.unique(np.asarray(grid, float))
    if (len(grid)<2 or not np.isfinite(grid).all() or grid[0]<model.band[0]
            or grid[-1]>model.band[1] or not series):
        raise ValueError("invalid impedance grid")
    if series[0][2] is None:
        grid = with_modes(grid,series)
    size = len(model.patterns)//len(series)
    if not size or size*len(series)!=len(model.patterns):
        raise ValueError("invalid source count")
    cache = {}
    def impedance(hz):
        if hz not in cache:
            field = model.at(hz)
            cache[hz] = [float(abs(loop_matrix.simultaneous(field, series, row)["sink_V"][k]))
                         for k,row in enumerate(np.eye(size))]
        return cache[hz]
    values = np.array([impedance(f) for f in grid])
    results = []
    for k,y in enumerate(values.T):
        j = y.argmax()
        peak, at = y[j], grid[j]
        for i in range(1,len(grid)-1):
            if y[i] >= max(y[i-1], y[i+1]):
                opt = minimize_scalar(lambda f:-impedance(f)[k],method="bounded",
                                      bounds=(grid[i-1],grid[i+1]))
                if not opt.success:
                    raise ArithmeticError("unresolved impedance peak")
                if -opt.fun > peak:
                    peak, at = -opt.fun, opt.x
        results.append(dict(peak_ohm=float(peak), at_Hz=float(at)))
    return results


def phase_trials(model, series, pulses, settings, *, fundamental_Hz, harmonics, resolve_edges=False):
    """Screen explicit phase plans with one multiport transfer per harmonic.

    Returns AC objectives, including one summed power for each physical source
    exactly once. Independent waveform delays are fractions of the local period.
    """
    from .port_moves import impedances
    if type(harmonics) is not int or harmonics < 1 or not pulses:
        raise ValueError("missing waveforms")
    n = len(pulses)
    h = np.arange(1, harmonics+1)
    frequencies = h*fundamental_Hz
    voltage, branch = [], []
    for f in frequencies:
        field = model.at(f)
        rows = [loop_matrix.simultaneous(field, series, col) for col in np.eye(n)]
        voltage.append(np.stack([r["sink_V"] for r in rows]))
        branch.append(np.stack([r["branch_A"] for r in rows]))
    v, b = np.array(voltage), np.array(branch)
    esr = impedances(frequencies, series).real
    for setting in settings:
        if len(setting) != n:
            raise ValueError("one phase per switch required")
        delayed = [dict(p,phase_turns=x) for p,x in zip(pulses,setting)]
        currents = excitation(delayed,harmonics)
        volts = np.einsum("hi,hij->hj",currents,v)
        parts = np.einsum("hi,hij->hj",currents,b)
        losses = (currents.conj()*volts).real.sum(axis=1)
        external = (abs(parts)**2*esr).sum(axis=1)
        copper = losses-external
        if not np.isfinite(copper).all() or (copper < -1e-10*np.maximum(1.,losses)).any():
            raise ArithmeticError("invalid coherent power balance")
        result = summarize(parts,volts,copper.sum(),external.sum())
        if resolve_edges:
            result.update(edge_span(model,series,delayed,fundamental_Hz,currents,volts))
        yield tuple(setting), result


def feedthrough(model, series):
    """Leading inductive and resistive terms of this finite RL realization."""
    n = len(series)
    k = len(model.patterns)//n
    u = len(model.r)-model.transform.shape[1]
    if k*n != len(model.patterns) or not k:
        raise ValueError("unmatched paths")
    # First source supplies all sinks. Each remaining source can displace
    # current from it via sink 0. Internal copper currents follow these modes.
    paths = np.zeros((k*n,k+n-1))
    paths[::n,:k] = np.eye(k)
    paths[1:n,k:] = np.eye(n-1)
    paths[0,k:] = -1.
    branch = np.pad(paths.reshape(k,n,-1).sum(axis=0),((0,0),(0,u)))
    basis = np.zeros((len(model.r), k+n-1+u))
    basis[:model.transform.shape[1],:k+n-1] = model.transform.T @ paths
    if u:
        basis[-u:,-u:] = np.eye(u)
    r,l = [basis.T @ mat @ basis + branch.T @ np.diag([x[i] for x in series]) @ branch
           for i,mat in enumerate((model.r,model.l))]
    h = np.vstack([np.eye(k),-np.linalg.solve(l[k:,k:],l[k:,:k])])
    return h.T @ r @ h, h.T @ l @ h


def edge_span(model, series, pulses, frequency, amps, volts):
    """Vpp of the piecewise prompt response plus the retained dispersive tail.

    This extrapolates only the formal R and L feedthrough of the fitted
    circuit. It is an edge sensitivity diagnostic, never a physical bound.
    """
    r,l = feedthrough(model,series)
    h = np.arange(1,len(amps)+1)
    tail = volts-amps @ r.T-2j*np.pi*frequency*h[:,None]*(amps @ l.T)
    count = 32*len(h)
    t = np.arange(count)/count
    events = []
    curvature = np.zeros(len(pulses))
    for j,p in enumerate(pulses):
        m = p.get("clock_multiple",1)
        e,d = p["edge_fraction"],p["duty"]
        curvature[j] = abs(p["ripple_pp_A"])*m*m/(d*e)
        for v in (-e/2,e/2,d-e/2,d+e/2):
            events.extend(((np.arange(m)+p["phase_turns"]+v)/m)%1)
    events = np.unique(events)
    remainder = np.fft.irfft(np.vstack([np.zeros(len(pulses)),tail]),n=count,axis=0)*count/np.sqrt(2)
    extra = np.sqrt(2)*(np.exp(2j*np.pi*events[:,None]*h) @ tail).real
    remainder = np.vstack([remainder,extra,extra])
    # Evaluate both sides of every slope discontinuity, including period wrap.
    t = np.r_[t,events,events]
    side = np.r_[np.ones(count),-np.ones(len(events)),np.ones(len(events))]
    value, slope = [], []
    for p in pulses:
        m = p.get("clock_multiple",1)
        x = t*m-p["phase_turns"]
        e,d = p["edge_fraction"],p["duty"]
        a,b = p["current_A"]-p["ripple_pp_A"]/2,p["ripple_pp_A"]/d
        def primitive(z):
            w = np.minimum(z%1,d)
            return np.floor(z)*d*p["current_A"]+a*w+b*w*w/2
        def ramp(z):
            w = z%1
            eps = 32*np.finfo(float).eps*(m+abs(p["phase_turns"])+1)
            w = np.where(np.minimum(w,1-w)<eps,np.where(side>0,0.,1.),w)
            w = np.where(abs(w-d)<eps,np.where(side>0,1.,d),w)
            return np.where(w<=d,a+b*w,0.)
        value.append((primitive(x+e/2)-primitive(x-e/2))/e-d*p["current_A"])
        slope.append(m*frequency*(ramp(x+e/2)-ramp(x-e/2))/e)
    v = remainder + np.array(value).T @ r.T + np.array(slope).T @ l.T
    span = np.ptp(v,axis=0)
    bound = abs(r) @ curvature + np.sqrt(2)*np.sum(abs(tail)*(2*np.pi*h[:,None])**2,axis=0)
    return dict(edge_sample_V=span.tolist(),edge_upper_V=(span+bound/(4*count**2)).tolist())
