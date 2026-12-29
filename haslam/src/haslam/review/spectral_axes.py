# SPDX-License-Identifier: GPL-3.0-or-later
"""Expose waveform evidence to the chooser without summing unlike quantities."""

MAGNETIC = "source_moment_rms_A_mm2/"
LINKED = "linked_"+MAGNETIC
INJECTION = "injection_rms_A/"


def _path(*names):
    return "/".join(str(name).replace("~","~0").replace("/","~1") for name in names)


def _axes(net, sample):
    """Keep each excitation separate. Select a source, corner and order by name."""
    out = {}
    for name, corner in sample["corners"].items():
        for source, prefix in ((corner, MAGNETIC), (corner.get("straight_links",{}), LINKED)):
            for h in source.get("magnetic_harmonics", ()):
                out[prefix+_path(net,name,h["n"])] = h["source_moment_rms_A_mm2"]
        for h in corner.get("electric_harmonics", ()):
            for pad, values in h["injected_rms_A"].items():
                for state, current in values.items():
                    out[INJECTION+_path(net,name,h["n"],pad,state)] = current
    return out


def _missing(net, sample):
    if "harmonic_context" not in sample:
        return []
    if "unavailable" in sample["harmonic_context"]:
        return ["harmonics/"+_path(net)]
    missing = []
    for name, corner in sample["corners"].items():
        for row, prefix in ((corner,MAGNETIC), (corner.get("straight_links"),LINKED)):
            if row is not None and not row.get("magnetic_harmonics"):
                missing.append(prefix+_path(net,name))
        if "injected_A" in corner and not corner.get("electric_harmonics"):
            missing.append(INJECTION+_path(net,name))
    return missing


def record(net, samples, axes, missing):
    """Publish complete pairs only. Missing readouts prevent dominance, never count as zero."""
    if not any("harmonic_context" in s for s in samples):
        return
    rows = [_axes(net,s) for s in samples]
    common = set.intersection(*(set(x) for x in rows))
    unavailable = set.union(*(set(x) for x in rows))-common
    for s in samples:
        unavailable.update(_missing(net, s))
    missing.extend(sorted(unavailable))
    for k in sorted(common):
        axes[k] = [r[k] for r in rows]


def extend(net, sample, row):
    """The third current solve reuses the second electric grid."""
    readings = _axes(net, sample)
    axes = row["samples"]
    for k in list(axes):
        if not k.startswith((MAGNETIC+_path(net)+"/", LINKED+_path(net)+"/")):
            continue
        if k in readings:
            axes[k].append(readings[k])
        else:
            row["missing"].append(k)
            axes.pop(k)


def carrier(sample, fine=None):
    """Summarize one order. Full complex vectors stay in the saved report."""
    evidence, injections, limits = [], {}, set()
    for row in (sample, fine):
        if not row or not row.get("harmonic_context"):
            continue
        context = row["harmonic_context"]
        if "unavailable" in context:
            limits.add(context["unavailable"])
            continue
        active = row["corners"][row["operating"]]
        for source in (active, active.get("straight_links",{})):
            if msg := source.get("magnetic_harmonics_unavailable"):
                limits.add(msg)
            for h in source.get("magnetic_harmonics",()):
                if h["n"]==1:
                    evidence.append(h)
        if msg := active.get("electric_harmonics_unavailable"):
            limits.add(msg)
        for h in active.get("electric_harmonics",()):
            if h["n"]==1:
                for victim, values in h["injected_rms_A"].items():
                    for state, current in values.items():
                        injections.setdefault((victim,state),[]).append(current)
    if not (evidence or injections or limits):
        return {}
    def span(v):
        return [float(f"{f(v):.5g}") for f in (min,max)]
    out = dict(scope="Fundamental only. Sample ranges include available package closures. "
                     "No loaded victim, radiated compliance or absolute field prediction.")
    if evidence:
        out.update(frequency_Hz=evidence[-1]["frequency_Hz"],
                   source_moment_rms_A_mm2=span([h["source_moment_rms_A_mm2"] for h in evidence]),
                   uniform_field_V_per_T=span([h["uniform_field_V_per_T"] for h in evidence]))
    if injections:
        key = max(injections,key=lambda k:max(injections[k]))
        out.update(largest_injection=dict(net=key[0],state=key[1],rms_A=span(injections[key])))
    if limits:
        out.update(unavailable=sorted(limits))
    return dict(carrier=out)
