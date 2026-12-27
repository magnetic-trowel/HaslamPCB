# M18b. Host-constrained flybacks and a common-return buck

[Machine-readable evidence](converter-m18b-evidence.json) ·
[Commands](../../../tools/research/converter/README.md)

## Electrical inputs

The low-voltage profile draws 5, 25 and 50 mA at 1.81 V for 80%, 15% and
5% of the time. That is 10.25 mA and 18.5525 mW at target voltage.
The separate 95/5 studies draw 0.1 W for 95% and rated output for 5%.
Check both endpoints and the midpoint. Rank by the largest time-weighted
loss at any of these lines. Compute energy efficiency separately per line
as integrated output divided by integrated input. The buck uses predicted
terminal voltage at constant current. All use 25 °C ambient.

## Buck

The [TPS62260 data sheet](https://www.ti.com/lit/ds/symlink/tps62260.pdf)
provides the DDC pinout, 2–6 V range, 2.25 MHz oscillator, 15 µA sleep
current, 0.6 V reference, typical 240/185 mΩ switches at 3.6 V and the
typical 1% PFM voltage positioning. Sections 8 and 9 describe time-controlled
pulses, 100% duty operation and the LPS3015 2.2 µH example with 110 mΩ.
Use a 180 kΩ bottom divider and search nominal PWM, centered and PFM targets.
The optimized top values are continuous approximations rounded to 100 Ω.
No stocked tolerance or exact nominal is assumed.

Integrate both series RL intervals analytically. Solve PWM duty at periodic
current when adjacent PFM pulses would overlap. Iterate the shared port
drops, including the source and delivered DC currents. Extract four current
drives, the commutation inductance and mean copper loss from the routed
KiCad board. Check charge and power closure. Evolve placement, orientation
and routing with a fresh-start fraction. Voltage error is a Pareto objective.

The two leading choices use 357.6 kΩ and 360.3 kΩ respectively.
The centered choice predicts 1.8010–1.8190 V with 94.12% worst-line
efficiency. At 2 V input and 50 mA that choice gives 1.8010 V, compared
with 1.7918 V for the 94.20% loss leader. Centering costs 21.67 µW.
At the bottom of the range the input equals the minimum specified pin
voltage. Source and trace drop can take the part outside its specified
range. DC dropout is distinct from the minimum permitted IC supply.

The empirical PFM on-time multiplier and switching event energy are
uncalibrated. Varying them over 0.75–1.25 and 0.25–2 nJ spans
86.31–97.23% for the loss leader. This is a sensitivity exercise.
The nominal 1 nJ includes no independently verified gate or core model.
DC resistance at the actual gate voltage, ripple, capacitor bias,
reference limits and real control transitions can change the ranking.

Of 96 fresh starts, 92 passed routing and evaluation. Four ground nets
failed. Search took 42.95 s with three workers, 641 MiB peak tree RSS.
The independent replay took 26.20 s and 694 MiB. Replay reimported the
boards, solved each terminal pair separately and retained all 65 front
members with no extras. All 25,116 direction comparisons agreed.
For 189 prescribed switched RL points including both leaders, ngspice
differed by at most 16.63 nW in conduction, 0.656 µA in peak and 0.670 µA
in mean current. The timing and terminal offsets are shared. These tests
cannot establish switching energy or voltage regulation accuracy.

## Flyback reference families

- [LT8302](https://www.analog.com/media/en/technical-documentation/data-sheets/LT8302-8302-3.pdf).
  Typical 0.87–4.5 A peak range, 80 mΩ switch, 380 µA active bias,
  160 ns minimum on time, 350 ns sampling interval, 12 kHz minimum
  and 380 kHz upper clock. Limit applied switch voltage to 65 V.
  Use a boundary detector with no explicit valley delay.
- [LT1615](https://www.analog.com/media/en/technical-documentation/data-sheets/16151fas.pdf).
  Model a 350 mA trip with an approximate 100 ns delay, 400 ns minimum
  off time, 20 µA bias and effective resistance from 250 mV at 300 mA.
  The isolated comparison is a hypothetical application of the switch.
- Coilcraft [MSD1260-103](https://www.coilcraft.com/en-us/products/power/coupled-inductors/1-1-shielded-coupled/msd/msd1260/msd1260-103/)
  and [MSD1260-153](https://www.coilcraft.com/en-us/products/transformers/power-transformers/power-converter-transformers/msd1260/msd1260-153/)
  and [LPD5030-103](https://www.coilcraft.com/en-us/products/power/coupled-inductors/1-1-shielded-coupled/lpd/lpd5030/lpd5030-103/)
  and [LPD5030-153](https://www.coilcraft.com/en-us/products/power/coupled-inductors/1-1-shielded-coupled/lpd/lpd5030/lpd5030-153/).
  Use the published 1:1 ratios, winding inductance, leakage, maximum
  winding DCR and saturation current. Derive magnetizing inductance by
  subtracting the series leakage. The saturation-based flux proxy, core
  loss power law, capacitance, hot DCR and isolation remain unvalidated.

Controller names describe electrical envelopes. The LT8302 actually
uses primary sensing and internal compensation. The research PI target
and isolated receiver represent a hypothetical feedback system. Their
settings cannot be directly programmed into either IC. Retain generic
lands, lumped clamp, rectifier and capacitor-bank contacts. A bank unit
is 100 µF for the high-power cases and 22 µF for the low-voltage case.
Bank count is an objective. Individual capacitor footprints, package
area changes and detailed AC current sharing are outstanding.

## Algorithms and independent checks

Boundary regulation solves secondary charge at the lesser of the clock
and the reset-limited rate. The separate generic fixed-clock solver
shoots for periodic valley and peak. It integrates the reverse diode
commutation at turn-on and removes the unused exponential tails.
The 36-point fixture tested 18 continuous, 12 discontinuous and six
skipped cases. Maximum ngspice discrepancy was 0.020% for these points.
The fixed-clock exercise does not establish subharmonic stability.

The host supplies a simple polyline crossing a rectangular module slot,
polygon keepouts and optional fixed connector centers. Place the transformer
and receiver across the seam. Approximate keepouts with conservative
slabs for routing and check final pads, tracks, vias and fills by geometric
distance on both layers. An early experiment rasterized empty polygon
slices into NaNs. This forced minimum width during clearance expansion.
Exclude empty pieces, reject nonfinite bounds and regression-test available
width. All five preferred widths appeared in the rerun. A separate
fixed peak iteration error was found on the LT1615 study. Recompute the
limit from the immutable ceiling and rerun on new seeds. The final evidence
combines the corrected cell study with the three separate high-power runs.

| Input | Output | Front / assignments | Efficiency | Loss | Peak | Search |
|---|---|---:|---:|---:|---:|---:|
| 18–30 V | 5 V, 5 W | 678 / 1440 | 80.35% | 84.35 mW | 66.2 °C | 58.5 s |
| 9–15 V | 12 V, 4.2 W | 770 / 1440 | 83.00% | 62.46 mW | 47.4 °C | 61.1 s |
| 15–24 V | 3.3 V, 4.95 W | 828 / 1440 | 76.46% | 105.44 mW | 85.4 °C | 74.4 s |
| 2–4.3 V | 1.81 V, three loads | 231 / 480 | 70.49% | 7.77 mW | 26.3 °C | 72.6 s |

The three 95/5 cohorts had 80 distinct routed boards each. Four search
workers used up to 955 MiB sampled process-tree RSS. Direct replay used
two workers and up to 580 MiB. Campaigns overlapped. Timings exclude
packet preparation, the later pulse-aware retuning and separate audits.
Replaying 4,320 assignments on reimported copper preserved 2,276/2,276
front members with no extras under brute-force dominance. One hash-selected
assignment per board gave 94,800/94,800 signed objective comparisons.
Ties count as matches, including the discrete bank-size objective.
Projected evaluation took 14.73 aggregate worker seconds versus 140.96
direct, 9.57× after setup. Direct extraction took another 274.24 worker
seconds. This ratio is not the total pipeline speedup. Both paths share
the circuit model and control objectives. The separate cell flyback
retained 231/231 front members and 7,800/7,800 objective directions.

The 480 high-power SPICE checks comprised low-line rated boundary
switching and high-line skipped pulses. Two required a tolerance retry.
Another 120 points covered the cell flyback. Across all 600 the largest
relative differences were 0.0065% primary peak, 0.0304% secondary peak,
0.0133% charge, 0.0125% average primary input and 0.221% clamp loss.
The finer SPICE subset moved by at most 0.099%. Refining the field mesh
on a separate subset moved cycle loss by up to 0.156 mW. All four
flyback leaders stayed first among three finalists each at 0.8 mm.
Do not infer exact fine-mesh front preservation from this test.

## Control limitations

At each winding, clamp and bank, test nine averaged PI settings at both
input and receiver-gain endpoints. Rank the stable settings by the worst
excursion including startup and load transitions. The linearized
characteristic includes the output integrator, control integrator and
sensor pole. The independent ngspice averaged circuit uses a ramped
reference and switched constant current loads with a startup foldback.
It measures open-loop return ratio separately. Maximum time-domain
difference across original and retuned controllers was 73 µV. Minimum
modeled phase margin was 33.27°. This is numerical agreement for a
continuous receiver model.

A separate finalist diagnostic accumulates requested charge, imposes
minimum pulse energy and transformer busy time and distributes output
charge over secondary conduction. It retunes the nine settings at 50 ns
and replays the selected one at 25 ns. Excursions at the two resolutions
were 129/120 mV, 120/110 mV, 297/290 mV and 16.3/16.3 mV in table order.
The largest final-window endpoint errors for the 12 V and 3.3 V examples
were 86 and 68 mV. Treat these as unresolved. The pulse diagnostic
is separate from Pareto scores and lacks a closed-loop switched SPICE
or hardware reference. All exported boards are research fixtures.
