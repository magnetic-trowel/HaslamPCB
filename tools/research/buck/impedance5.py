# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""M5 import of single-part impedance sweeps at one bias and temperature."""
from dataclasses import dataclass
import numpy as np
from scipy.optimize import nnls


@dataclass(frozen=True)
class Conditions:
    part: str
    source: str
    revision: str
    bias_V: float
    temperature_C: float
    tolerance: float
    plane: str  # 'terminal' excludes lands, 'mounted' includes them

    def __post_init__(self):
        if (not all(s.strip() for s in (self.part,self.source,self.revision))
                or not np.isfinite([self.bias_V,self.temperature_C,self.tolerance]).all()
                or not 0<=self.tolerance<1 or self.plane not in ('terminal','mounted')):
            raise ValueError("invalid measurement metadata")


def basis(hz,poles):
    s = 2j*np.pi*hz[:,None]
    a = s*poles
    # Series R, L, 1/C, parallel-RL and parallel-RC branches.
    return np.hstack((np.ones_like(s),s,1/s,a/(1+a),1/(1+a)))


@dataclass
class Fit:
    conditions: Conditions
    band: tuple
    poles: np.ndarray
    coefficients: np.ndarray
    withheld_error: float

    def impedance(self,hz,*,bias_V,temperature_C,add_lands=False):
        if bias_V!=self.conditions.bias_V or temperature_C!=self.conditions.temperature_C:
            raise ValueError("no second bias correction or temperature extrapolation")
        if add_lands and self.conditions.plane=='mounted':
            raise ValueError("mount already included")
        hz = np.atleast_1d(np.asarray(hz,float))
        if hz.ndim!=1 or not np.all((hz>=self.band[0]) & (hz<=self.band[1])):
            raise ValueError("outside measured band")
        return basis(hz,self.poles) @ self.coefficients


def load_sweep(path,conditions,*,max_error=.05):
    """CSV with Hz, real ohms and signed imaginary ohms, increasing frequency."""
    data = np.genfromtxt(path,delimiter=',',names=True,encoding='utf-8-sig')
    if (not isinstance(conditions,Conditions) or data.dtype.names!=('Hz','real_ohm','imag_ohm')
            or data.size<20 or not 0<max_error<1):
        raise ValueError("invalid complex sweep")
    f = data['Hz']
    z = data['real_ohm']+1j*data['imag_ohm']
    if (not np.all(np.isfinite(z) & np.isfinite(f) & (f>0) & (z.real>0))
            or not np.all(np.diff(f)>0) or not z[0].imag<0<z[-1].imag):
        raise ValueError("expected passive capacitor sweep spanning resonance")
    near = np.argmin(abs(z))
    if not 2<=near<len(f)-2:
        raise ValueError("resonance not resolved")
    hold = np.zeros(len(f),bool)
    hold[2:-2:5] = True
    hold[near-1:near+2] = True
    poles = 1/(2*np.pi*np.geomspace(f[0],f[-1],12))
    A = basis(f,poles)/abs(z[:,None])
    B = np.vstack((A[~hold].real,A[~hold].imag))
    target = z[~hold]/abs(z[~hold])
    scale = np.linalg.norm(B,axis=0)
    coeff = nnls(B/scale,np.r_[target.real,target.imag])[0]/scale
    errors = abs(A @ coeff-z/abs(z))
    if coeff[2]<=0 or not np.max(errors)<=max_error:
        raise ArithmeticError("insufficient passive fit")
    return Fit(conditions,(f[0],f[-1]),poles,coeff,float(max(errors[hold])))
