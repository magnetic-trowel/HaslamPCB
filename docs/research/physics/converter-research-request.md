<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Converter research request for the LLM

M13a offline handoff. Send this whole document together with the completed project header, all applicable field lists, available library records and empty response files in **one request before synthesis**. No hidden second questionnaire. The agent may use multiple searches and local checks while preparing one submission. Use the generated manifest and response.schema.json for the exact wire format. M14 runs reviewed synchronous buck applications within their component domains. M15 supports reference CCM boost and four-switch buck-boost stages. Provide positive input and output ports sharing a return, a line range, the regulated voltage, rated current or power and correlated operating scenarios. Select applicable card references from catalog.json. Preserve unsupported requirements for review.

## Project header supplied by HaslamPCB

Include the following on every request, with explicit unknowns for missing items. Supply the whole list even if no chip has been identified yet.

- Original human brief, context, immutable request ID, schema version, catalog and evidence hashes, accepted source policies, engineering units, assembly region and date, quantity, currency and supplier constraints.
- Known input and output ports with polarity and return references, source limits, line and load ranges and profiles, transient cases, isolation boundaries, direction of power flow, accepted operating modes, environmental and mechanical constraints, fabrication options, target markets and mandatory checks.
- Hard requirements with IDs and original quotes, preferences, proposed assumptions, unresolved human questions and separately available measurements or fabrication data.
- Supported topology, control, device and model families, validity ranges, available component pools, exact reviewed card IDs, fabrication stack IDs, evidence already on file, requested analysis coverage and all conditional sections below. Include the union of all plausible families when topology is open. Attach model-specific axes, units, coverage ranges and allowed interpolation rules. Where exact operating points depend on synthesis, request the published characterization domain rather than one guessed point.
- Output directory, local documentation and tool paths, applicable check commands and supported artifact types. Include a machine-readable field manifest with every field ID, type, unit, applicability expression, permitted evidence grade, owner and what its absence blocks. Include the human-readable equivalent for agents without tools.

## Assignment

Translate the brief faithfully. Research a **portfolio** of compatible orderable ICs and required companion parts. Include materially different approaches where available, such as an integrated regulator and an external-switch controller. Cover the plausible step-down, step-up or crossing regions. Include mandatory devices even when evidence disqualifies them. State the search scope, exclusions and why each remaining option adds coverage. If the catalog already provides enough reviewed candidates, reference their IDs and return only changes. No minimum number of chips or invented alternatives.

Use the repository's `haslamsynth api`, `parts search`, `datasheet`, `fp-fetch` and JLC tools when available. Read manufacturer tables, drawings, notes, errata, curves and reference circuits. Record page and table or figure for every technical claim. A search result is a lead. Confirm the exact suffix, pin map and package drawing. Provide facts, dependencies and alternatives. Leave part combinations, topology selection, component sizing, operating-point calculations, coordinates, routing and scoring to HaslamPCB.

## One submission

Run `python converter.py request brief.txt --out JOB` in [the converter tools directory](../../../tools/research/converter). Send the complete generated directory. Return the five JSON files or provide an equivalent combined object with keys `request`, `parts`, `applications`, `sources` and `gaps`. Use the exact field names from `manifest.json`. The generated `example.json` is the existing control request. It demonstrates whole-card references. Keep the actual project's ID and verbatim brief when working on a different design.

Use `templates.json` for new parts. Combine fields for all roles and features. Copy the scalar or table shape for available facts and the gap shape for missing ones. Every field initialized with a null gap in a blank template needs a real response. Record external files by reference for separate review. The validator handles inline tables only. All technical observations must carry their own evidence, even when they share a source.

## Human intent

For a boost or noninverting buck-boost request use topology values `boost` or `buck_boost` with a supporting quotation. Use `auto` only for unconstrained architecture within these step-up and crossing families. Use a common return, positive ports and full-load cases at the requested output. Include all relevant operating points up front. Select the exact packet entries in catalog.json for the intended candidates. The engine checks eligibility and selects among supplied candidates. M15b binds application references to controller lands, power connections and averaged control assumptions. The engine sizes the compensation network. Supply any required ramp, prebias, inrush, stability, transient, protection, package, cooling or approval constraints up front. Treat these estimates as research evidence. Production BOM, switch timing and thermal calibration remain open. Record unsupported operating modes and hard constraints for review.

Entries under leads and unresolved supply evidence for investigation. Never convert a lead into a packet digest or substitute a related suffix. Check the manufacturer's exact device identity and submit a separate evidence packet for onboarding if needed.

Preserve all requirements, including those without a supported model. Separate mandatory limits, goals, suggested parts and unresolved decisions. Retain units and polarity, correlations among line, load and temperature, named measurement points and bandwidth. Cover startup, shutdown, prebias, reverse current, quiescent operation, regulation, ripple, load steps, fault behavior, lifetime, EMI, cost and size **when stated**. Include numeric bounds and test conditions where given. A preference for low ripple supplies no ceiling. Do not turn an unspecified feature into a prohibition. Put unresolved user decisions in one short grouped question only when they change what can be designed. Keep unavailable vendor facts and laboratory requests out of the human questionnaire.

### Weighted operation

Keep the rated output in requirements. When time shares are specified,
add `operating_profile` to request.json and retain matching operating points
in scenarios. For 95% at 100 mW and 5% at 5 W, use

```json
"operating_profile": [
  {"fraction": 0.95, "power_W": 0.1},
  {"fraction": 0.05, "power_W": 5}
]
```

Power is delivered output. Positive fractions must sum to one.
Add `vin_V` on a state only for a known correlated input. Otherwise
all unpinned states share the same swept line voltage. Repeat a power
level at different line voltages to describe a joint distribution.
An explicitly disabled zero-output state requires measured or assumed
total supply current in `standby_A`. Keep enabled light load distinct
from shutdown. Reveal assumed values, missing evidence and transition
times. Do not infer a duty distribution from a rated power alone.

Optionally provide `profile_models` keyed by exact reviewed controller MPN.
Include `basis` with source, locator, conditions and assumptions. Within
`loss_model`, supply ordered low, central, high triples for supported
quantities. Use `iq_mA` for bias, `gate_nJ` for drive per period,
`node_pF` for effective switched capacitance, `edge_scale` for the
commutation multiplier and `core_mW` at 500 kHz and 1 A peak-to-peak
ripple. Attribute external magnet assumptions to the particular pairing
and avoid applying them across incompatible magnet options. Add
`reverse_limit_A` for boost or four-switch parts when justified. For
integrated bucks, optional `peak_floor_A`, integer `burst_count` and
`wake_nJ` specify the minimum packet peak, group size and group overhead.
These are research overrides and never modify the reviewed catalog.
The engine selects the layout and reports the default estimates and
overrides. Do not present these assumptions as guaranteed efficiency.

## Evidence conventions for every section

Every applicable field must have a value or explicit gap. Existing frozen cards are referenced as a whole using library_digest. Use `published`, `measured`, `digitized`, `unavailable`, `conflict` or `not_applicable`. Give a reason for the last three. Never replace unknowns with zero, typical values with limits or absolute ratings with operating ranges. Keep competing sources separately. A model approved for one variant or package needs evidence of transfer to another.

- Scalars carry unit, grade (recommended, absolute, guaranteed, typical or characterization), available min/typ/max or value, tolerances, dependencies, conditions, source ID and locator. Record temperature reference and bias. SI units with explicit °C for temperature. Preserve original value and unit when converting. Retain signed currents and voltages. Do not manufacture a midpoint.
- Curves use numeric rows with named axes and units, test circuit, swept and fixed variables, sample frequency or excitation, reference plane, citable figure or file, extraction method and uncertainty. Include original point order and discontinuities. Complex impedance may use frequency, real and imaginary columns. Keep amplitude convention, phase convention and de-embedding explicit.
- Sources include publisher, document ID, revision, URL, retrieval date, local file reference and digest when available. Link distribution-restricted assets locally. Give model dialect, model pin order, supported analyses, limitations and permitted use. No automatic execution of submitted code. Tooling computes hashes and checks file identities.
- Commercial observations include exact seller code, manufacturer, package variant, lifecycle, stock, price breaks, currency, MOQ, reel orientation, assembly tier, setup fees, region, timestamp and source. Price and availability can expire independently of physical evidence.

## Complete component and application checklist

Apply sections by role, including integrated functions. A record can implement several roles. Repeat for each option, or reference a shared reviewed pool. If a new architecture becomes relevant, include the corresponding section from this same packet. For an unrecognized family use the extension section and flag missing engine support.

| Applies to | Return the following facts with their conditions |
|---|---|
| All parts | Exact manufacturer and MPN, variants, package, ratings, tolerance and aging, lifecycle, symbol or numbered pins, pin names, functions, electrical types, alternate functions, NC versus DNC, exposed pads, duplicate pads, required connections, footprint and source, land pattern, dimensions and tolerances, height, pin 1, rotation, courtyard, paste, mask, thermal pad and via restrictions, assembly and sourcing facts. |
| Every conversion IC | Supported topologies, rectification, switch and driver integration, control law, operating input and output ranges, startup versus running limits, supply rails, bias current by state, shutdown current, maximum ratings per pin including pulses, reference accuracy and drift, feedback input current, current envelopes, junction limits, thermal paths and test conditions, efficiency and dissipation maps with reference BOM and layout. |
| Timing and regulation | Fixed or programmable frequency, tolerance, RT law and allowed values, synchronization, spread spectrum, minimum on/off time, duty limits, dropout, bootstrap refresh, dead time, mode pins, CCM/DCM, pulse skipping, burst and forced PWM behavior, thresholds, hysteresis, reverse operation and transition behavior. Provide the programmed settings of each application. |
| Control and protection | Internal or external compensation, transfer data, plant assumptions, allowed L/C/ESR region, sense method, gain, offsets, filtering, slope compensation, blanking, delays, comparator thresholds and direction, peak/valley/average current limits, UVLO/OVLO, soft start, prebias, enable, tracking, power good, short circuit, hiccup, reverse blocking and shutdown with timing. Include source equations and example networks. |
| Integrated switches, external FETs and drivers | Switch configuration, channel resistance against temperature and drive, gate charge partitions, charge or capacitance versus voltage, output energy, diode drop and reverse recovery, switching energies or edge waveforms against current, voltage and gate network, driver source/sink behavior, gate supply, package R/L and thermal paths. For inaccessible internal nodes give measured external behavior and missing fields. |
| Diodes, clamps and snubbers | Forward curves and recovery, capacitance, leakage, reverse and surge ratings, breakdown and clamp curves, repetitive energy limits, thermal impedance, pulse conditions and application restrictions. |
| Inductors and coupled magnetics | Inductance versus bias, frequency and temperature, saturation definition and curve, RMS heating basis, DCR versus temperature, AC winding and core loss versus waveform, flux or ripple, shielding, resonance, interwinding capacitance and thermal data. For transformers add turns, dots, leakage, magnetizing branch, core geometry/material, insulation system and winding constraints. |
| Capacitors | Nominal value, tolerance, dielectric, voltage and temperature rating, aging, DC bias, AC amplitude, temperature and frequency dependence, terminal impedance and resonance, ESR/ESL, ripple-current rating, self-heating and lifetime. State whether package or mounting parasitics are included. |
| Resistors, shunts and auxiliary parts | Available values, tolerance, temperature coefficient, drift, power and pulse derating, parasitics, sense and Kelvin terminals, special bias or operating constraints, and any additional IC functions using the relevant sections above. Reference approved resistor or capacitor series where interchangeable. |
| Every application circuit | Exact device variants, source figure, pin-to-functional-net map, alternative pin straps, required and optional networks, bias start paths, programming equations and valid intervals, companion part restrictions, component pools, state-dependent connections, Kelvin pairs, commutation paths, sensitive nodes, thermal contacts, mandatory geometry and prohibited connections. Mark example BOMs and layouts as examples. |
| Crossing, multiphase and bidirectional | Region selection, blend or bypass behavior, leg timing and phase relationships, current sharing, phase shedding, synchronization, direction changes, source/sink restrictions, reverse startup and fault transitions. |
| Isolated, mains or high-energy | Winding and barrier domains, feedback isolation and bias supply, insulation ratings and evidence, approved component certifications, surge and stress data, applicable product and installation requirements, missing safety decisions and review owner. Flag unsupported qualification. |
| Extension and validation | Unmapped pin behavior, unknown state transitions, dependencies outside existing models, reference board geometry, measured waveforms, efficiency, stability, transient and thermal evidence. Record conditions, uncertainty and which data can be held out for validation. |

## Completion report

Return all candidate records and a gap matrix together. For each gap identify owner, affected candidate, affected analyses, scope searched and supporting references. The engine determines whether the gaps block a claim. Submit even when some options are incomplete. Local schema checks may guide edits before submission. HaslamPCB must be able to finish, narrow its claims or report all blockers without asking for a new class of data mid-run.
