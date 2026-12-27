# M18e. Component selection under model uncertainty

[Reproduction commands](../../../tools/research/converter/README.md#m18e-screening-and-replay) · [Numerical evidence](converter-m18e-evidence.json)

## Selection

The competition provider accepts a profile, generates and routes package-specific boards, and reuses copper only for substitutions with matching pins and lands. Each score evaluates both input endpoints and their midpoint. At a given line efficiency is total delivered energy divided by total input energy. Duty fractions weight watts before division. No output ripple limit is assumed.

The default recommendation minimizes the highest stressed profile loss over the three lines. The Pareto set retains the other physical axes, nominal loss and alternative event allocations. This is dominance across stated scenarios. No probability or simultaneous worst-case tolerance guarantee is implied. A first pulse unable to reach the current threshold with the assumed capacitance sends the candidate to a diagnostic list. It can still be examined in the raw ledger. The returned selection, named group leaders and all diagnostic IDs are separate from the unconstrained nominal frontier. The parts, source links and inherited priors from [M18d](converter-m18d.md) still apply.

## Burst operation

Solve the series high-side resistance, inductor and output capacitor with ESR under a constant load plus divider. Start at zero current and the feedback set point. Locate the first current maximum analytically and solve for the first threshold crossing on its rising side. The critical effective capacitance follows by solving for zero peak-current margin across the line and load states. The design assumes 10 µF effective and 6 mΩ. The [LTC3409](https://www.analog.com/media/en/technical-documentation/data-sheets/3409fc.pdf) and [A variant](https://www.analog.com/media/en/technical-documentation/data-sheets/3409af.pdf) use 0.2 A, the [LTC3549](https://www.analog.com/media/en/technical-documentation/data-sheets/3549f.pdf) uses 0.1 A. These are typical values. Bias, tolerance, aging and temperature may reduce actual capacitance.

The interpolated vendor loss residual after fixed terms is divided between switching and packet wakes. One pulse per wake at reference gives the reference event and packet energies. Preserve the reference wake cadence where possible, limiting wakes to the pulse rate. Report event-only, wake-only and equal energy partition. The equal partition is an explicit nominal hypothesis. The published curve cannot identify both energies. Stress subtracts 4.41 efficiency points before computing the residual and takes the greater of fixed residual power and event scaling. This sensitivity uses the [M18c readback discrepancy](converter-m18c.md), extrapolated across the family. The curve clips beyond 2.5–4.2 V. The nearest variants share a curve and cannot be distinguished experimentally by this calculation.

Independent ngspice checks cover 81 turn-ons and 18 perturbations at ±1% of the calculated capacitance boundary. All reachability classifications agree. Across the 81, maximum crest error was 0.054 µA and maximum crossing-time error under 0.2 ps. A self-timed switched challenge at 2 V compared peak-only reset, a 61 mV feedback overvoltage comparator and an ideal target comparator at 10 ns and 5 ns. The 2.2 µH LTC3409 needs about 6.63 µF effective. Its peak-only final interval spans 1.810–1.849 V. The 3.3 µH case requires 10.61 µF for first-pulse reset, yet can eventually cycle between 1.810 and 1.884 V. The 4.7 µH case requires 19.33 µF and stays near 1.973–2.010 V with current-only reset. The overvoltage comparator alone permits excursions to 1.991 V. The ideal target reset is diagnostic. Neither the proprietary reset law nor actual switching efficiency has been measured.

## Magnetics and circuit review

Added [YA8779-BLD](https://www.coilcraft.com/getmedia/26e99d96-72df-4173-a685-a01606cc3452/ya8779.pdf) and [YA9034-ALD and YA9035-ALD](https://www.coilcraft.com/getmedia/e9dffeb8-3588-432e-9968-0900ff989a32/ya903x.pdf) as single EP7 alternatives to [ZA967x](https://www.coilcraft.com/getmedia/0f8fd810-1bf0-425a-b891-560cf65450ea/za967x.pdf). Treat published application power and current as screening scope. The 1.5 A brief exceeds all three new secondary application currents. The YA903x inductance table says 3 A while footnote 3 says 2 A. Use the lower current as the evidence limit and retain the 3 A table point for the flux proxy. All scored EP7 peaks were below 1.84 A. Characterization frequency, assumed capacitance and shared core-loss law need measurements. Flyback stress removes the modeled sleep saving and doubles the estimated core loss at the same operating point. It leaves the nominal temperature score unchanged.

The independent net and coordinate table checks controller and exposed-pad wiring, mode, enable, bypass, divider and feed-forward, feedback, rectifier and clamp orientation, bank population and transformer polarity. The EP7 uses 1 for supply, 4 for drain, 7/8 for rectification and 5/6 for return. Pads 2 and 3 remain electrically open and occupy physical area. The solver projects two equal secondary contact drives onto one port. The export rechecks actual values and landed pins after substitution. Controller references include [LT8302](https://www.analog.com/media/en/technical-documentation/data-sheets/LT8302-8302-3.pdf), [LT8304](https://www.analog.com/media/en/technical-documentation/data-sheets/8304fa.pdf), [LM25183](https://www.ti.com/lit/ds/symlink/lm25183.pdf) and [LM25184](https://www.ti.com/lit/ds/symlink/lm25184.pdf).

These checks support research ranking only. Generic diode pads use pin 1 as anode. Select and verify real rectifier, clamp, connector and capacitor footprints before manufacturing. The switch challenge uses equivalent direct sensing. Primary sampling dynamics, winding imbalance, magnetic saturation, dielectric safety, temperature dependence and closed-loop stability remain open. None of the outputs has production clearance.

## Profiling

A six-board buck pilot spent 4.16 of 18.10 s on unused thermal setup. A four-board isolated pilot took 8.37 s including 1.83 s of thermal extraction. The search now omits the unused thermal work on the buck, caches zero-layout calibration states, writes the full ledger once and shares the flyback thermal response within each physical board. Independent checks retain full extraction. Interleaved warmed replay on identical boards took 16.206 → 7.770 s for eight buck R/L extractions and 4.806 → 0.776 s for six flyback assignment batches after field extraction. Maximum numerical change in those comparisons was zero. These are stage timings on a shared machine. The complete run includes routing, KiCad and field solves.

## Fresh results

| Brief | Distinct / attempted | Scored | Eligible | Pareto | Search wall s | Peak MiB | SPICE states |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1.81 V | 237 / 240 | 1068 | 592 | 165 | 167.6 | 985 | 189 |
| 5 V | 96 / 96 | 264 | 264 | 223 | 134.7 | 1240 | 138 |
| 12 V | 95 / 96 | 714 | 714 | 571 | 329.8 | 1164 | 150 |
| 3.3 V | 96 / 96 | 656 | 656 | 375 | 285.9 | 1282 | 168 |

Search clocks exclude independent replay. The 524 distinct copper patterns come from fresh seeds and include shared hosts. Substitutions are counted separately. The buck uses 5/25/50 mA for 80/15/5% of time. Each isolated supply spends 95% at 0.1 W and 5% at rating.

| Output | Stressed-loss choice | Nominal efficiency | Nominal / stressed mW | Alternative |
|---|---|---:|---:|---|
| 1.81 V | LTC3409, 2.2 µH | 80.28% | 4.556 / 5.895 | LTC3549, 4.7 µH at 78.04% with 19.0 vs 38.9 mV estimated ripple bound |
| 5 V | LM25184, two ZA9672 | 82.07% | 75.38 / 78.23 | LT8302 at 83.00%, 70.68 / 80.90 mW |
| 12 V | LM25183, one YA9035 | 87.92% | 41.91 / 43.32 | LT8302 at 88.20%, 40.80 / 45.64 mW |
| 3.3 V | LM25184, two ZA9671 | 76.19% | 107.04 / 109.60 | LT8302 at 76.86%, 103.14 / 111.56 mW, 78.4 vs 86.4 °C |

The LT8302 leads nominally on every isolated brief. Bench evidence for sleep current and core loss is worth more than fine ranking these close choices. The 12 V layout has a long input run to a fixed port. Include host harness impedance and input filter stability in the next comparison.

Re-extraction and direct replay on family leaders and sampled boards differed by at most 6.24 nW in profile loss. Independent ngspice comparisons on prescribed switching intervals gave maximum absolute buck conduction error below 0.089 µW and maximum relative flyback primary-input and clamp errors below 0.021% and 0.146% respectively. The separate self-timed simulations check startup and load steps at both input endpoints. They cannot establish absolute efficiency.

The startup models reached approximately 317 kHz locally on flybacks. This is below the controller clock, above the 300 kHz steady-state screening assumption for the selected transformers. Check transient magnetic loss and saturation separately. Keep all three isolated layouts on research hold. The 12 V route failure was the feedback net. Three buck attempts failed on VIN.

When reopening a stored frontier, compare its membership and recompute the reviewed order. The 12 V nominal vectors included exact ties for the LT8304 variants. An ID tie-break makes the list reproducible across Python processes.
