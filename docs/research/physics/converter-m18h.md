<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# M18h field extraction benchmark

[Reproduction](../../../tools/research/converter/README.md#m18h-accelerated-field-extraction) · [Numerical results](converter-m18h-evidence.json) · [Component assumptions](converter-m18g.md)

## Method

The input remains the M18g 1.80 V battery example. M18h changes only the field computation. The same seed, 7983157, generated 272 placement attempts per method with five workers and a 75 µm minimum feature capability. The layouts used for tuning came from an earlier pilot. The fresh comparison includes 270 distinct routed copper patterns, 144 with pours and 126 without, up to 2627 faces. Copper hashes cover tracks, lands, vias and normalized fills. The same placement, stack and BOM are required for matched replay. KiCad serialization identifiers can differ.

Initial profiling of four pilot boards placed about half of extraction time in the magnetic kernel and its finite-thickness self integral. Optimizations were evaluated in two stages.

1. Compute the field of all port currents together in blocks of at most 256 faces by 256 faces. Accumulate both halves of each symmetric block pair. Retain the full mutual coupling matrix, including signed cross terms. Omit a face only if its entire moment and divergence are exactly zero. Reuse identical edge integrals computed with the original 48 angular and 10 depth nodes. The largest single interaction block is 0.5 MiB. Pair work still grows quadratically.
2. Index split edges by exact endpoint coordinates and generate children only for affected faces. Preserve split direction, tie ordering, projection and three-way barrel seams. Avoid allocating and scanning a dense all-zero shunt matrix for unloaded DC. AC and loaded assembly retain their previous paths.

## Measurements

| Run | Wall seconds | Sampled peak RSS MiB |
|---|---:|---:|
| M18g complete search | 114.62 | 1013 |
| M18h complete search | 69.88 | 995 |
| M18g extraction replay | 68.32 | 1023 |
| First iteration replay | 46.47 | 983 |
| Second iteration replay | 45.35 | 867 |
| Separate terminal solves and dense projection | 78.74 | 979 |

Each replay was a separate process with identical input files, mesh settings and worker count. The clock includes pool launch, reading, hash checks, extraction and result collection. Runs used the existing Numba disk cache. Typical per-board field times measured by the workers fell from 862 to 507 ms (median). Aggregate worker time on poured layouts fell from 234 to 139 seconds. On unpoured layouts it fell from 74 to 52 seconds. The first iteration was slightly faster on unpoured layouts in this run. The second iteration mainly reduced memory.

End-to-end search includes synthesis, routing and selective DRC. Independent post-run verification, SPICE, rendering and packaging are outside both clocks. RSS sampling covers the Python parent and multiprocessing workers at roughly 100 ms intervals and excludes separate KiCad subprocesses. The control search overlapped some profiling work and worker routing times varied. Prefer the isolated replay comparison for attributing speedup. These single runs cannot establish a stable timing margin between the two accelerated stages.

## Verification

All 270 routed designs passed full KiCad checks under the M18g rules, including 183 screens independently checked after selection. Two other attempts failed routing in both campaigns. Matching land patterns allowed 413 BOM and layout combinations. The direct electrical replay found maximum entrywise discrepancies of 4.17 × 10⁻¹⁷ Ω and 1.82 × 10⁻²³ H. Recomputing the magnetic interactions with the vectorized panel implementation on the smallest mesh in each of twelve controller and pour groups agreed with the dense control within 1.0 × 10⁻²³ H.

The ten objectives each had 85,078 unordered comparisons. There were zero reversals and zero changes to ties against both M18g and the separately solved drives. Several objectives are independent of field extraction, so the most relevant checks are loss, runtime and loop inductance. Exhaustive dominance retained 99 of 99 direct Pareto choices with zero extras. Both campaigns ranked the frontier identically. This says nothing about layouts outside the sampled set.

The six exported leaders underwent 54 switched RL checks. Maximum errors were 0.0613 µW conduction loss and 3.39 µA peak current. Export now identifies substitutions by component reference, which allowed the ST leader to change C2 while keeping an initially identical C1. The converter suite passed 320 tests.

| Runtime leader by family | Battery efficiency | Worst sampled line | Loop nH | Placement mm² |
|---|---:|---:|---:|---:|
| TPS628437 | 91.05% | 90.18% | 2.34 | 107 |
| TPS628438 | 91.02% | 90.15% | 3.02 | 110 |
| MAX38640 | 90.64% | 89.65% | 2.36 | 110 |
| TPS62840 | 90.48% | 89.35% | 2.43 | 82 |
| ST1PS01 | 89.38% | 88.43% | 4.89 | 150 |
| SGM6029 | 88.65% | 87.65% | 2.26 | 127 |

The top two remain within the interpolation uncertainty. The TPS62840 gives a smaller placement envelope, but startup remains unresolved. Placement area excludes the host copper pour. The results compare the solvers on fresh designs rather than attempting to beat previously published winners.

## Scope

The reference separately solves each terminal pair, superposes currents and computes the full magnetic matrix. A second vectorized implementation of panel interactions checks a subset. The mesh, physical approximations and component curves remain shared. These tests measure numerical preservation, not hardware accuracy. The staged RL SPICE decks use prescribed timing. Startup, feedback, actual battery life and fabrication still need the checks described in M18g. The TPS628438 transfers a family efficiency curve and the SGM winding remains a proxy.
