# Hosted power-stage comparison

This experiment extends stage-builder.md. Two entry points share a search and
report format. Preserve seeds, ordinary routing and matched host controls.
It does not certify a board or set a universal temperature-rise limit.

## One command

Use the kit Python, KiCad and the same source and tools paths as stage_synth.

    python tools/research/elastic/stage_builder.py INPUT.kicad_pcb REQUEST.json FRESH_DIRECTORY

INPUT is an unrouted, fixed-outline host with design intent. Each alternative is
a JSON array of normal complete stage module records, e.g. the selected
modules of a stage_synth result or a candidate produced by build_stage.
File names are relative to REQUEST. One identified buck with one physical
supply/return pair is supported by this CLI. An illustrative request follows.
Replace all sample contacts, IDs, loads and assumptions with project values.
The required supply order is positive then return. The operating current and
switching frequency come from the project's operating facts.

```json
{
  "alternatives": {"ordinary":"a.json", "paired":"b.json"},
  "seeds":[0,1,2],
  "objectives":["export_conversion_loss_W","barrel_rms_A","export_junction_C",
                "ac_copper_W","capacitor_A","ripple_V","peak_ohm"],
  "limits": {},
  "max_relative":0.001,
  "extraction":{
    "cells":["cell:buck:U1"], "source":["J1.1","J1.2"], "shares":{},
    "cap_ids":[], "pitches":[0.25,0.2],
    "anchors":[500000,4000000,32000000], "checks":[1500000,12500000]
  },
  "export":{
    "feed":{"J1.1":1,"J1.2":1}, "load":{"J2.1":1,"J2.2":1},
    "split":{}, "pitches":[0.35,0.175], "budget":220000
  },
  "cases":{
    "nominal":{"source_RL":[0.02,1e-8],"scales":[1.0],"frequency_Hz":500000,
               "harmonics":64,"grid_Hz":[500000,1000000,2000000,4000000,8000000,16000000,32000000]}
  }
}
```

Use one positive scale per capacitor, ordered by footprint UUID. Add cases for
bias, ESR/ESL uncertainty via separate part models, and source corners. Supply
explicit repeated-pad shares by physical UUID in export.split. Those shares
apply to the DC and switched thermal replay. In the AC field a repeated
number ties all its lands ideally. Use extraction.shares for groups of
distinct package pins, and contacts for any extra idle terminals.
Use a sufficiently dense grid covering the desired band. Refinement around
sampled maxima does not guarantee finding every pole.

The final report front.json includes every requested seed and both grids
for a successful alternative. Scoring minimizes the worst observed value
of each requested quantity. A missing replay fails the entire alternative.
Check failures, blocked, diagnostic and frontier separately. Only complete
evidence enters frontier. diagnostic keeps numerical tradeoffs visible even
when a package limit fails or current coverage is incomplete. The latter
is not a release recommendation. Use limits to set project-specific upper
bounds in the units of the objectives. Explicit rise requests and package
limits still apply. Legacy trace and via reports may continue to display
their own reference goals. The new host ranking uses barrel RMS current
directly. Never add the broadband AC power to the export conversion loss.
They overlap and have different load assumptions.

## Solver

broadband.extract computes real current subspaces of the unloaded PEEC mesh.
For each independent physical drive keep one particular unit-current
solution. Real differences and imaginary currents span internal circulation
with zero terminal injection. Project R and L by congruence, eliminate only
those internal coordinates at each frequency, then reconstruct dependent
loops. This preserves dissipation and magnetic energy for the retained basis.
The model captures conductor redistribution on the resolved mesh. It omits
unresolved thickness, package and dielectric dispersion. Reject artificial
raster bridge parts, opens, nonpassive fits and out-of-band queries.
Use independent in-band direct solves to check relative Frobenius error.
The reported residual is not a mesh error bound.

broadband.spectrum uses a common clock with integer multiples. The pulse is
a linear ramp over the conducting interval convolved with a centered box.
Current inputs are amperes. Phases and edge widths are fractions of each
local period. Each harmonic solves one physical RLC bank with simultaneous
complex RMS loads, including intermediate switch paths and shared returns.
DC is separate. The Vpp enclosure bounds interpolation of the retained
Fourier sum only. Check changes with harmonic count, mesh and component
assumptions. phase_trials reuses each harmonic's transfer across phase plans.
Only vary phases where the circuit permits it. Arbitrary scenarios are
sensitivity tests, not inferred firmware timing.

For multiple loads on one shared bank, hosted_front accepts named case
pulses and an independent audit_loads(path, modules) callback with matching
keys and per-case metrics and gaps. Provide every participating cell and a
consistent cap inventory. A physical source is required for host-fed cases.
Without one the diagnostic represents a capacitor bank in isolation. The
single-export cycle solver is not a simultaneous spatial heat model.
Confirm switching phases and device limits and resolve host current coverage
before relying on the resulting numerical front.

Run python -m pytest -q haslam/tests/test_stage_{broadband,builder}.py.

## Fast-edge sensitivity

Set resolve_edges to true in every case and include edge_ripple_V in
objectives to compare an additional time-domain estimate. For a projected
network the leading high-frequency terms of its driving impedance are
s Hᵀ L H + Hᵀ R H. H maps imposed loads to minimum-magnetic-energy
currents, including shared supply and internal circulation. Subtract their
voltage from each Fourier bin. Evaluate the subtracted terms directly as
L times the derivative of the smoothed current plus R times that current,
including one-sided limits at every edge. Add the residual harmonic sum.
This avoids reconstructing a voltage jump from a short Fourier series.

Keep the band-limited ripple_V for comparison. edge_ripple_V extrapolates the
prompt response of the reduced model outside the sampled band. Its numerical
enclosure covers interpolation for the retained residual only. Higher poles,
package resonances, edge shape, skin effects beyond the mesh and the unmodeled
residual tail remain sources of error. Compare at multiple harmonic counts.
