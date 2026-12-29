# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Read signed loop moments and capacitive injection from existing field solves.

Keep the carrier and two odd harmonics as individual screens. Even harmonics
can be large at non-half duty. These are neither a sum nor an emissions limit.
"""
import math

import numpy as np


_ORDERS = (1, 3, 5)


def context(model):
    return dict(
        origin_mm=model.get("area", {}).get("origin_mm"),
        axes="PCB x,y and copper depth +z from F.Cu toward B.Cu. Area is an axial vector.",
        convention="exp(+j omega t), signed complex mm^2 per unit ordered loop current. "
                   "Selected n=1,3,5 only. Source moment in A mm^2 RMS.",
        magnetic="Ideal electrodes, actual contact flux and straight package closure. "
                 "straight_links also excites the sheet with that closure. "
                 "uniform_field_V_per_T is omega times the area norm in m^2 for a spatially "
                 "uniform incident field. No measured emissions or loaded victim transfer.",
        electric="Voltage follows the declared centered trapezoid with finite rise and fall. "
                 "Displacement current magnitudes into fixed-potential victims. "
                 "Tracking moves only the declared followers with the source.")


def project(moments, points, vectors, columns, radial, basis, rotation):
    """Reduce displacement and area once, in the same modes as AC dissipation.

    DC moments already contain terminal-to-terminal closure. A circulation has
    zero net drive at every contact but exchanges current along its boundary.
    Close those flows at the same electrical node as the DC contact. A
    constant sheet current integrates exactly at its triangle centroid.
    """
    origin = moments[0, :3]
    drive = moments[:, 3:]
    dc = .5*np.cross(moments[:, :3]-origin, drive).sum(axis=0)
    zero = drive.sum(axis=0)
    reduced = np.empty((0, 6))
    if rotation is not None:
        out = np.zeros((basis.shape[0], 6))
        for pts, vec, cols in zip(points, vectors, columns, strict=True):
            out[cols, :3] = vec
            out[cols, 3:] = .5*np.cross(pts-origin, vec)
        for start, end, col, weights in radial:
            flow = (end-start)*weights[:, None]
            # Several boundary edges can contribute to one sheet coordinate.
            np.add.at(out[:, :3], col, flow)
            np.add.at(out[:, 3:], col, .5*np.cross(start-origin, flow))
        reduced = rotation.T @ (basis.T @ out)
    return dict(origin_mm=origin.tolist(), dc_mm2=dc.tolist(), dc_residual_mm=zero.tolist(),
                closure=reduced[:, :3].tolist(), area=reduced[:, 3:].tolist())


def magnetic(model, f, energy, factors, amps):
    """Complex effective area vector. Only the RMS source moment scales with load."""
    from .eddy import amplitudes
    area = model["area"]
    n = np.array(_ORDERS)
    unit = np.tile(np.asarray(area["dc_mm2"], complex), (len(n), 1))
    residual = np.tile(np.asarray(area["dc_residual_mm"], complex), (len(n), 1))
    if model["order"]:
        modes = amplitudes(model, f, n, factors[n-1])
        unit += modes @ area["area"]
        residual += modes @ area["closure"]
    rows = []
    for i, order in enumerate(_ORDERS):
        hz = order*f
        norm = float(np.linalg.norm(unit[i]))
        err = float(np.linalg.norm(residual[i]))
        current = math.sqrt(energy[order-1])*amps
        # Same displacement tolerance as the closed DC moments in loops._loop.
        if not err <= 1.e-4:
            raise ValueError(f"harmonic {order} current moments do not close")
        moment = norm*current
        sensitivity = 2*math.pi*hz*norm*1.e-6
        if not all(math.isfinite(x) for x in (moment, sensitivity)):
            raise ValueError("unrepresentable magnetic harmonic")
        rows.append(dict(n=order, frequency_Hz=hz, rms_A=current, closure_mm=err,
                         real_mm2=unit[i].real.tolist(), imag_mm2=unit[i].imag.tolist(),
                         area_mm2=norm, source_moment_rms_A_mm2=moment,
                         uniform_field_V_per_T=sensitivity))
    return rows


def electric(corner, coupling):
    """Use i = C dv/dt for the same finite ramps as the specified voltage edge."""
    from .switching import spectrum
    f = corner["frequency_Hz"]
    _, _, energy, _ = spectrum(f, corner["duty"], corner["rise_s"], corner["fall_s"], 0.)
    rows = []
    for n in _ORDERS:
        hz = n*f
        voltage = math.sqrt(energy[n-1])*corner["swing_V"]
        rms = {}
        for victim, row in coupling.items():
            rates = {"fixed": row["pF"]}
            if "tracking_pF" in row:
                rates["tracking"] = row["tracking_pF"]
            rms[victim] = {k: 2*math.pi*hz*voltage*v*1.e-12 for k, v in rates.items()}
            if not all(math.isfinite(x) for x in rms[victim].values()):
                raise ValueError("unrepresentable electric harmonic")
        rows.append(dict(n=n, frequency_Hz=hz, swing_rms_V=voltage, injected_rms_A=rms))
    return rows
