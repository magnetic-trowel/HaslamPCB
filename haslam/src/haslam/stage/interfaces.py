# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Loaded, collocated multi-port host models. See docs/research/physics/host-interfaces.md."""
import math
import numpy as np
from scipy import linalg
from haslam.physics.diffusion import Spectrum

SCHEMA = "haslam.host-interface/1"


def _check(obj,required,optional=()):
    if not isinstance(obj,dict) or set(required)-obj.keys() or obj.keys()-set(required)-set(optional):
        raise ValueError(f"expected {required}, optional {optional}")


def _number(value):
    if type(value) not in (float,int) or not math.isfinite(value):
        raise ValueError("expected a finite number")
    return float(value)


def _array(value,shape):
    a = np.asarray(value)
    if a.dtype.kind not in "iuf" or a.shape!=shape or not np.isfinite(a).all():
        raise ValueError(f"expected finite real values of shape {shape}")
    return a.astype(float)


def _passive(value,n):
    a = _array(value,(n,n))
    tol = np.finfo(float).eps*n*linalg.norm(a,ord=2)
    if linalg.norm(a-a.T,ord=2)>tol or linalg.eigvalsh(a)[0]<-tol:
        raise ValueError("nonreciprocal or nonpassive host matrix")
    return (a+a.T)*.5


def _phasor(value,shape,hz):
    if not isinstance(value,dict):
        return _array(value,shape)
    _check(value,("real","imag"))
    imag = _array(value["imag"],shape)
    if not hz and np.any(imag):
        raise ValueError("imaginary DC input")
    return _array(value["real"],shape)+1j*imag


def _electrical(model,n,band,order):
    _check(model,("band_Hz","samples","R_ohm","L_H","tau_s","g_sqrt_ohm"),("reduction",))
    m = len(model["tau_s"])
    tau = _array(model["tau_s"],(m,))
    if np.any(tau<=0):
        raise ValueError("nonpositive magnetic relaxation time")
    g = _array(model["g_sqrt_ohm"],(m,n) if m else (0,)).reshape(m,n)
    full = Spectrum(_passive(model["R_ohm"],n),_passive(model["L_H"],n),tau,g,band)
    reduced = full.compact(order) if order else full
    return (m,full.impedance),(len(reduced.tau),reduced.impedance)


def _thermal(model,n,band,order):
    _check(model,("band_Hz","samples","G_W_K","C_J_K","contacts"),("reduction",))
    m = len(model["G_W_K"])
    if not m:
        raise ValueError("empty thermal host")
    g = _passive(model["G_W_K"],m)
    c = _passive(model["C_J_K"],m)
    factor = linalg.cho_factor(g)  # each connected region needs an ambient path
    b = _array(model["contacts"],(m,n))
    if np.any(b<0) or not np.allclose(b.sum(axis=0),1.,rtol=m*np.finfo(float).eps,atol=0):
        raise ValueError("contact heat fractions must sum to one per port")
    # Energy passivity alone would allow a positive heat source to cool
    # another contact below ambient. Check the actual input/output ports.
    dc = linalg.cho_solve(factor,b)
    rise = b.T @ dc
    if np.min(rise)<-m*np.finfo(float).eps*np.max(abs(rise)):
        raise ValueError("negative steady-state thermal transfer")
    def transfer(G,C,B):
        return len(G),lambda f: B.T @ linalg.solve(G+2j*np.pi*f*C,B)
    full = transfer(g,c,b)
    if not order or order*n>=m:
        return full,full
    # Congruence preserves positive conductance and nonnegative storage.
    # Include DC exactly and interpolate at positive real shifts.
    shifts = np.linspace(0.,2*np.pi*band,order)
    q = linalg.orth(np.column_stack([dc]+[linalg.solve(g+s*c,b,assume_a="pos") for s in shifts[1:]]))
    return full,transfer(q.T @ g @ q,q.T @ c @ q,q.T @ b)


def _loaded(z,load,drive):
    # v = Z(i - Yv). A converter can draw negative incremental current.
    system = np.eye(len(drive))+z @ load
    sigma = linalg.svdvals(system)
    if sigma[-1]<=np.finfo(float).eps*len(drive)*max(1.,sigma[0]):
        raise ValueError("singular source/load interaction")
    return linalg.solve(system,z @ drive),float(sigma[-1])


def _compare(model,n,electrical):
    if not isinstance(model,dict) or not {"band_Hz","samples"}<=model.keys():
        raise ValueError("missing validated band or interface samples")
    drive_key,limit_key,tolerance_key = (
        ("injection_A","max_V","max_error_V") if electrical else
        ("heat_W","max_rise_K","max_error_K"))
    band = _number(model["band_Hz"])
    if band<=0 or not isinstance(model["samples"],list) or not model["samples"]:
        raise ValueError("require a positive validated band and actual samples")
    order = tolerance = None
    if "reduction" in model:
        opt = model["reduction"]
        _check(opt,("order",tolerance_key))
        order,tolerance = opt["order"],_number(opt[tolerance_key])
        if type(order) is not int or order<1 or tolerance<0:
            raise ValueError("invalid order or error tolerance")
    make = _electrical if electrical else _thermal
    (full_size,full),(size,reduced) = make(model,n,band,order)
    rows = []
    use = size<full_size
    for s in model["samples"]:
        _check(s,("frequency_Hz",drive_key),(limit_key,"load_S") if electrical else (limit_key,))
        f = _number(s["frequency_Hz"])
        if not 0<=f<=band:
            raise ValueError("sample outside the validated band")
        drive = _phasor(s[drive_key],(n,),f)
        if not electrical and not f and np.any(drive.real<0):
            raise ValueError("negative DC heat")
        row = dict(frequency_Hz=f)
        row[drive_key] = dict(real=drive.real.tolist(),imag=drive.imag.tolist())
        if electrical:
            # Omitting a shunt is an explicitly current-driven port.
            y = _phasor(s["load_S"],(n,n),f) if "load_S" in s else np.zeros((n,n))
            row["load_supplied"] = "load_S" in s
            row["active_incremental"] = bool(linalg.eigvalsh(y+y.conj().T)[0]<0)
            value,sigma = _loaded(full(f),y,drive)
            row["min_singular_I_plus_ZY"] = sigma
        else:
            value = full(f) @ drive
        if not np.isfinite(value).all():
            raise ArithmeticError("unresolved full interface")
        row["full"] = dict(real=value.real.tolist(),imag=value.imag.tolist())
        limits = None
        if limit_key in s:
            limits = _array(s[limit_key],(n,))
            if np.any(limits<0):
                raise ValueError("negative magnitude limit")
            row[limit_key] = limits.tolist()
            row["within_limits"] = (abs(value)<=limits).tolist()
        if size<full_size:
            try:
                z = reduced(f)
                estimate = _loaded(z,y,drive)[0] if electrical else z @ drive
                error = float(max(abs(value-estimate)))
                if not math.isfinite(error):
                    raise ArithmeticError("nonfinite reduction")
                row["max_abs_error"] = error
                row["reduced"] = dict(real=estimate.real.tolist(),imag=estimate.imag.tolist())
                row["qualified"] = error<=tolerance and (
                    limits is None or np.array_equal(abs(estimate)<=limits,abs(value)<=limits))
            except (ArithmeticError,ValueError,linalg.LinAlgError) as exc:
                row.update(qualified=False,reduction_failure=str(exc))
            use &= row["qualified"]
        rows.append(row)
    return dict(band_Hz=band,full_states=full_size,reduced_states=size,passive_host=True,order=order,
                used="reduced" if use else "full",tolerance=tolerance,
                units="V" if electrical else "K",samples=rows)


def evaluate(spec,*,board=None,fills=None,pitch=.24):
    """Check a supplied host boundary at the declared samples only.

    A valid passive host does not imply closed-loop stability of active loads.
    A missing limit is unknown. No nominal currents or temperature limits
    are filled in by this adapter.
    """
    _check(spec,("schema","source","ports"),("electrical","thermal","copper_dc","thermal_dc"))
    ports = spec["ports"]
    if (spec["schema"]!=SCHEMA or not isinstance(ports,list) or not ports
            or not all(isinstance(v,str) and v.strip() for v in [spec["source"],*ports])
            or len(set(ports))!=len(ports)):
        raise ValueError("invalid interface binding")
    result = dict(schema=SCHEMA,source=spec["source"],ports=list(ports),
                  validity="supplied frequencies and loads only",closed_loop_stability="unverified")
    checks = []
    if "copper_dc" in spec:
        from . import host_ports
        if board is None or fills is None:
            raise ValueError("DC interface needs a routed board and refilled copper")
        result["copper_dc"]=host_ports.evaluate(spec["copper_dc"],ports,board,fills,pitch)
        checks.extend(r.get("within_limits") for r in result["copper_dc"]["samples"])
    if "thermal_dc" in spec:
        from . import host_thermal
        if board is None or fills is None:
            raise ValueError("thermal interface needs a routed board and refilled copper")
        result["thermal_dc"]=host_thermal.evaluate(spec["thermal_dc"],ports,board,fills,pitch)
        checks.extend(r.get("within_limits") for r in result["thermal_dc"]["samples"])
    for key in ("electrical","thermal"):
        if key in spec:
            result[key] = _compare(spec[key],len(ports),key=="electrical")
            checks.extend(r.get("within_limits") for r in result[key]["samples"])
    if not checks:
        raise ValueError("no host boundary supplied")
    result["limits_ok"] = (False if any(c is not None and not all(c) for c in checks)
                           else None if None in checks else True)
    result["complete"] = True
    return result
