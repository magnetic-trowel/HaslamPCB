<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Check electric pickup without a known switching waveform

An improvement in resistance or hot-loop inductance can raise the charge
delivered to an adjacent input. Check this after widening, adding vias,
moving a hot part or spreading copper. Use the changing net, the actual
sensitive pins' nets and the reference conductors from the schematic.
For example, save the following as `sources.json`, replacing the names.

```json
{"sources":[{"net":"SW","victims":["FB","SENSE+"],"reference":["GND"]}]}
```

```sh
haslam-review current.kicad_pcb --charge sources.json
haslam-review trial.kicad_pcb --before current.kicad_pcb --charge sources.json --refine
```

Keep each board's native project and rules next to it. A comparison
uses both saved layouts and can place a common mesh across a changed
switch boundary. It requires the same parts, pad assignments, rules,
outline and stack. Complete the native refill, connectivity and DRC
steps first. If a zone looks stale, use [the editor's refill record](improve.md)
only when it attests the exact trial. A checksum or unchanged polygon
alone cannot make that assertion. Do not invent a receipt.

Each source is excited separately at 1 V with all other conductors at
zero. A reference list reports the charge on those particular conductors.
Any victim or reference name is optional. Use distinct nonempty names and
no repeated source. Input current, frequency and edge shape are unnecessary.
With a supported absolute slew add `dv_dt_V_s` to the corresponding source.
Then the tool also reports the clamped displacement current magnitude
under that prescribed ramp. Use [a waveform and closed paths](switching.md)
for switching losses and magnetic or shared-return pickup.

Read `holds` and `warnings` first. Exit 1 means incomplete evidence.
For each source inspect `tests[net].axes`.

| Quantity | Use |
|---|---|
| `source_pF` | Charge per volt required from the driver |
| `victim_pF/name` | Mutual charge magnitude per volt on the clamped receiver |
| `reference_pF` | Magnitude summed over the named references |
| `world_pF` | Net charge per volt of the modeled conductors, an exterior-field proxy |
| `clamped_A/name` | Optional current into an ideal clamp, before receiver impedance |

The ranges span two nested grids and reciprocal victim tests. `--refine`
adds a half-cell translation of the finer grid. Each named source,
victim and reference must gain panels between the centered grids on
each copy. If an electrode misses the first refinement, the solver
tries one local refinement within the same memory budget. If that
fails, preserve both layouts. Inspect `driven_panels`, `clamped_panels`
and the editor provenance in `refill_evidence` when present. The
editor's attestation is an external assertion. Direction requires
nonoverlapping ranges across these samples. Read `levels` for actual
pitch, panel count and residual. Numerical agreement across these
samples cannot bound modeling error. Keep both choices if changes
overlap or objectives disagree. Escalate critical decisions to a
higher-resolution solver on the same fills and stack.

The electrostatic model treats every island as held at fixed potential
and uses an effective dielectric slab. It excludes vertical metal walls,
mask, component bodies, edge dielectric and external wiring. A floating,
tracking or simultaneously switching conductor needs a different boundary
condition. No result here establishes leakage through insulation, receiver
voltage, radiated emissions, stability or EMC compliance.

On a portfolio hold, keep every copy in `pending_review`. An empty
`retained` list means none qualified for ranking. A magnetic sign
disagreement can leave the surface-charge measurement available.
Read those columns in `charge.order` and treat `diagnostic_only`
values as clues for investigation. They cannot clear any hold.

Compare variants in one call. Changing a shield or a pour can change
the mesh selected for a single board. Even a correct trend can reverse
if two independently meshed numbers are subtracted. The common grid
refines some clipped cells near both electrodes and around guard openings
before the solve. Reported pitches describe the outer registration.
Local edge tiles can be a quarter of that pitch. Inspect the full range
including shifted grids, especially for weak pickup behind a ground plane.

If a large layout exhausts the panel budget, retry with `--refine`.
When the ordinary partition does not fit, the refined call can use up
to 5,400 panels per solve. It marks larger runs with
`expanded_panel_budget`. This can take tens of seconds and several
hundred MiB. It applies the same support to every drawing in a comparison.
An invalid charge sign, polarity reversal or missing conductor still
needs investigation. A finer solve cannot dismiss earlier contradictory
evidence. Never interpret a missing receiver or an overlap as immunity.
