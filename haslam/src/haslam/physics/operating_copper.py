# SPDX-License-Identifier: GPL-3.0-or-later
"""RMS spectral loading with optional lumped, peak-temperature feedback."""

import math

from haslam import materials as mat
from . import copper_sheet, width


def spectrum(spec):
    """Distinct Fourier lines, expressed as fractions of total RMS current."""
    if "harmonics" not in spec:
        return [(spec.get("hz", 0.0), 1.0)]
    return [(h["hz"], h["rms_fraction"]) for h in spec["harmonics"]]


def validate(s):
    def finite(v):
        return type(v) in (int, float) and math.isfinite(v)

    if "ambient_c" in s and (not finite(s["ambient_c"]) or not -55 <= s["ambient_c"] <= 150):
        raise ValueError("ambient_c outside linear copper model (-55 to 150 C)")
    if type(s.get("adaptive_mesh", False)) is not bool:
        raise ValueError("adaptive_mesh requires a JSON boolean")
    if "harmonics" not in s:
        return
    lines = s["harmonics"]
    if "hz" in s or not isinstance(lines, list) or not 1 <= len(lines) <= 16:
        raise ValueError("Specify hz or 1 to 16 harmonics")
    for h in lines:
        if (
            not isinstance(h, dict)
            or set(h) != {"hz", "rms_fraction"}
            or not finite(h["hz"])
            or h["hz"] < 0
            or not finite(h["rms_fraction"])
            or not 0 < h["rms_fraction"] <= 1
        ):
            raise ValueError("Invalid harmonic frequency or RMS fraction")
    if len({h["hz"] for h in lines}) != len(lines) or not math.isclose(
        sum(h["rms_fraction"] ** 2 for h in lines), 1.0, abs_tol=1e-6
    ):
        raise ValueError("Frequencies must be unique and squared RMS fractions sum to one")


def multiplier(temp):
    return 1 + mat.ALPHA_CU * (temp - mat.T_REF_C)


def estimates(s, thickness):
    """Loss and RMS voltage multipliers at the maximum intended temperature."""
    scale = multiplier(s["ambient_c"] + s.get("rise_c", 10.0)) if "ambient_c" in s else 1.0
    terms = [(scale * copper_sheet.factor(hz / scale, thickness), weight) for hz, weight in spectrum(s)]
    return sum(r * w * w for r, w in terms), math.sqrt(sum((r * w) ** 2 for r, w in terms))


def target(s, amps, thickness, length):
    loss, voltage = estimates(s, thickness)
    thermal = width.ipc2221_width_mm(
        amps * math.sqrt(loss), s.get("rise_c", 10.0) * width.MARGIN, thickness * 1000
    )
    density = amps / (thickness * width.J_MAX * width.MARGIN)
    drop = (
        (mat.RHO_CU_OHM_MM * voltage * length * amps / (thickness * s["drop_mv"] * 0.001 * width.MARGIN))
        if s.get("drop_mv")
        else 0.0
    )
    return max(thermal, density, drop)


def evaluate(spec, net, tracks, vias, pads, fills, inj, **options):
    """Fixed film and common terminal split. Scale frequency by resistivity
    so both skin depth and the barrel X/R ratio track copper temperature.
    Peak summation bounds heating for lines with different hot spots.
    """
    amps, limit = spec["amps"], spec["rise_c"]
    options.update(v_allow=spec["drop_mv"] * 0.001, adaptive=spec.get("adaptive_mesh", False))
    if "ambient_c" not in spec and "harmonics" not in spec:
        return width.physics_net(
            net, tracks, vias, pads, fills, inj, amps, limit, frequency_hz=spec.get("hz", 0), **options
        )
    ambient = spec.get("ambient_c", mat.T_REF_C)
    temp = ambient
    lines = spectrum(spec)
    for iteration in range(1, 13):
        scale = multiplier(temp)
        loss = drop2 = rise = j2 = partial = mutual = 0.0
        currents = {}
        details = []
        for hz, fraction in lines:
            r = width.physics_net(
                net,
                tracks,
                vias,
                pads,
                fills,
                inj,
                amps * fraction,
                limit,
                frequency_hz=hz / scale,
                precise=True,
                **options
            )
            if r["resistance_model"] != "sheet":
                # a line the sheet cannot solve leaves the whole spectrum unresolved: r was taken at a fraction of
                # the current, cold, so its own verdict must not stand for the net
                return dict(r, physics_fail=sorted(set(r.get("physics_fail") or ()) | {"spectral_unresolved"}),
                            resistance_note=f"line {hz:g} Hz: {r.get('resistance_note', 'no sheet solve')}")
            loss += scale * r["loss_w"]
            drop2 += (scale * r["drop_mv"]) ** 2
            rise += scale * r["hot_rise_c"]
            j2 += r["j_a_mm2"] ** 2
            partial += r.get("via_partial_nh", 0.0) * fraction**2
            mutual += r.get("via_mutual_nh", 0.0) * fraction**2
            for b in r.get("barrel_currents", ()):
                k = b["x"], b["y"], b["layer"]
                currents[k] = currents.get(k, 0.0) + b["amps"] ** 2
            details.append(
                dict(
                    hz=hz,
                    amps=amps * fraction,
                    loss_mw=1000 * scale * r["loss_w"],
                    drop_mv=scale * r["drop_mv"],
                )
            )
        converged = "ambient_c" not in spec or abs(ambient + rise - temp) < 1e-4
        if converged or ambient + rise > 200:
            break
        temp = ambient + rise
    drop, density = math.sqrt(drop2), math.sqrt(j2)
    fail = [
        label
        for label, value, cap in (
            ("drop", drop, spec["drop_mv"]),
            ("heat", rise, limit),
            ("current_density", density, width.J_MAX),
        )
        if value > width.MARGIN * cap
    ]
    if not converged:
        fail.append("thermal_unresolved")
    out = dict(
        resistance_model="sheet",
        physics_fail=fail,
        loss_w=loss,
        resistance_ohm=loss / amps**2,
        drop_mv=drop,
        hot_rise_c=rise,
        j_a_mm2=density,
        mesh_nodes=r["mesh_nodes"],
        iterations=iteration,
        spectrum=details,
    )
    if "ambient_c" in spec:
        out["copper_c"] = ambient + rise if converged else None
    if currents:
        out.update(
            via_partial_nh=partial,
            via_mutual_nh=mutual,
            barrel_currents=[dict(x=x, y=y, layer=l, amps=math.sqrt(a)) for (x, y, l), a in currents.items()],
        )
    return out
