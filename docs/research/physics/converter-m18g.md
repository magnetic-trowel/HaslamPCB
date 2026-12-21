<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# M18g battery-aware 1.8 V module search

[Numerical evidence](converter-m18g-evidence.json) · [Reproduction](../../../tools/research/converter/README.md#m18g-battery-buck) · [M18f control](converter-m18f.md)

## Decision

Keep TPS628437DRLR as the reference candidate. The 438 uses a transferred efficiency curve and adds a resistor. Their predicted runtime difference is about two minutes per normalized 1 Ah. Treat this as a tie. Neither is a released module.

The nonisolated 1.8 V output supplies 5, 25 and 50 mA for 80%, 15% and 5% of time at 25 °C. Mean delivered power is 18.45 mW. The search considers the entire 2–4.3 V envelope and integrates a separate battery scenario. Each row leads its controller on modeled runtime. Efficiency is delivered energy divided by source energy, including estimated source loss.

| Controller | Battery efficiency | Worst sampled line | Hours per example Ah | Ripple proxy |
|---|---:|---:|---:|---:|
| TPS628437DRLR | 91.05% | 90.19% | 182.71 | 16.93 mV |
| TPS628438DRLR | 91.04% | 90.17% | 182.67 | 20.89 mV |
| MAX38640AELT+T | 90.63% | 89.64% | 181.85 | 58.57 mV |
| TPS62840DLCR | 90.47% | 89.33% | 181.54 | 7.39 mV |
| ST1PS01DJR | 89.37% | 88.43% | 179.33 | 60.20 mV |
| SGM6029CYG/TR | 88.58% | 87.57% | 177.74 | 8.46 mV |

## What changed

- Integrate a piecewise linear open-circuit voltage curve over discharged charge. The example uses [published SOC and OCV data](https://www.mdpi.com/2313-0105/9/4/214), normalized to 1000 mAh with a hypothetical 120 mΩ series resistance. Solve loaded voltage per state. Average input watts over the independent load states and integrate hours per mAh with three Gauss nodes per interval, split at efficiency knots. Repeating with seven nodes changed the six estimates by less than 0.008 seconds. Self-discharge, aging, cutoff dynamics, state-dependent source resistance and correlation of load with charge remain open.
- Read Samsung lands, small-signal bias capacitance, temperature scaling relative to 25 °C, tolerance and ESR curves from [the parts library](../../../tools/research/converter/parts/capacitor). The leader uses CL10A475KO8NNNC and CL21A226MAQNNNE. The latter models 14.33 µF at 1.8 V and 11.47 µF at the low tolerance corner despite its 22 µF nameplate. Estimate incremental loss from capacitor current variance and ESR at pulse rate relative to assumed 10 and 6 mΩ references. The source iteration excludes these small corrections and routed losses. Ripple uses charge per pulse and low capacitance. It is not a transient guarantee. Temperature and bias dependence are assumed separable. No thermal corners were validated.
- Add [TPS628438 with 10 kΩ VSET, table 7-1](https://www.ti.com/lit/ds/symlink/tps62843.pdf). The 437 family curve and timing are proxies. Keep MAX38656 out until a usable curve exists. SGM uses a 0.47 µH winding scenario with 80 mΩ DCR and 1.5 A peak capability. No qualified winding is implied. Other component and endpoint-clamping assumptions carry over from M18f.
- Escape round, labeled FC8 and WLCSP6 lands on the front layer with 75 and 100 µm rules respectively. Reserve the stubs before ordinary routing. The first 34-layout trial exposed three pad clearance errors. Placement now reserves land extents as well as bodies. Two failed fine escapes in trial two motivated extra breakout space and retries. Verify manufacturer mask, paste, copper thickness, assembly tolerances and full footprints before use. Placement envelope area excludes the surrounding host and pours.
- Share one extraction across substitutions with matching lands. Persistent KiCad Python workers refill zones and check connectivity. Run full CLI DRC on the frontier, removing failures and repeating until no unchecked choice remains. Repeat DRC on actual exports. The research check accepts library lookup warnings. The separate audit found one copper sliver among 168 additional boards. It was dominated and removing it left the frontier intact. Screen-only records must never authorize release.

## Matched comparison

Five workers, seed 5924107 and 240 placement slots per method. The search clocks include different controller mixes and validation schedules. They exclude independent post-run checks, vendor simulation and image generation. These are single runs, not a throughput confidence interval.

| Search | DRC-valid layouts | Search time | Sampled peak RSS |
|---|---:|---:|---:|
| M18f | 239 | 78.45 s | 996 MiB |
| M18g | 238 | 98.11 s | 1039 MiB |

M18g produced 365 eligible BOM/layout combinations and 88 nondominated choices. The search invoked full DRC on 71 placements. The field solve dominated aggregate successful worker time at 245.47 s versus 86.55 s routing and 0.09 s scoring. Caching and deferral reduced validation calls, but total search time rose 25%. Optimize extraction next.

With the M18f loss model and identical battery curve applied to both winners, worst-line efficiency changed from 90.2917% to 90.2951%, loop inductance from 3.32 to 1.72 nH and runtime from 182.880 to 182.885 hours. The layout effect on efficiency is unresolved. The updated ESR assumptions explain the larger change in the reported M18g efficiency. The placement metric also changed to include land extents.

## Independent checks and remaining uncertainty

Thirty reserved readings from the same vendor figures show 0.331 percentage point mean absolute interpolation error and 1.0 point maximum. They test interpolation only. Direct field replay on six leaders changed worst-line loss by zero at stored precision. Across 54 independent ngspice switched RL cases with prescribed timing, maximum discrepancies were 0.062 µW conduction loss and 3.37 µA peak current. This checks integration, not the proprietary control law.

The [TI TPS62843 transient model](https://www.ti.com/product/TPS62843) ran with nominal reference winding and the leader's 14.33 µF output model and 3 mΩ ESR. Eight of twelve initialized points completed on the first pass. The three 2 V points and 3.15 V at 5 mA needed a 0.1 pF numerical shunt and revised time settings. Across twelve completed points the largest mean output deviation was 2.77 mV. Mean absolute differences versus predicted peak current and pulse rate were 4.86% and 4.77%. These short windows and solver retries limit precision. This bench does not measure conversion efficiency.

Separate 10 µF reference cold starts at 5 mA reached 90% of output within 0.975 ms at both endpoints for TPS628437. Changing 120 ns to 60 ns and tightening relative tolerance from 1% to 0.5% changed final-window mean by at most 0.31 mV. [TPS62840](https://www.ti.com/product/TPS62840) startup remains unverified. A shunt-assisted 2 V retry completed at 1.832 V mean, 32 mV above the target. The 4.3 V retry stopped near 203 µs. Do not transfer these results to other silicon or claim hardware accuracy. Obtain measured curves and validate startup with actual capacitors, loads and source impedance before fabrication.
