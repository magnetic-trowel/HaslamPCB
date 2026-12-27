<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# M18i incremental field extraction

[Commands](../../../tools/research/converter/README.md#m18i-incremental-extraction) · [Numerical evidence](converter-m18i-evidence.json) · [M18h](converter-m18h.md)

## Experiment

Use the [same 1.8 V and 25 °C profile](converter-m18g.md), six controller candidates, 75 µm process capability and five workers. Seed 9275103 gives 12 batches of 68 placement attempts each. The batch size follows the 17 distinct land-pattern groups. Both campaigns retain the M18h evolution policy, including random starts and placement mutations of prior leaders. The longer budget is three times the M18h benchmark. The direct replay uses separate terminal solves and a dense magnetic matrix on the same routed boards.

On 34 older pilot boards, only 2,278 of 38,450 triangular faces repeated at exactly the same coordinates and thickness. A placement mutation can trigger new routing, copper fills, triangulation and subsequent changes in global current sharing. The implementation therefore recomputes the DC solution and full port projection after every change.

- Initial version. Reuse finite-thickness edge integrals using edge length, perpendicular height, signed projection and thickness. A hash chooses a slot. A hit requires all four values to match without rounding.
- First iteration. Assign worker-local serials to triangles including their three ordered coordinates and thickness. Store the symmetric near-volume interactions under both serials. Evicted serials never return. Hash collisions become misses. Equal-thickness coplanar panels use reflected quadrature only when opposite depths match about the common plane. Other panels retain the original integration. Far interactions remain cheap enough to recompute.
- Second iteration. Cache small constrained triangulations including boundary order, interior holes, mesh spacing and face limit. Use compact edge construction, restrict roundoff repairs to identified endpoints, and omit thermal setup for electrical-only extraction.

Workers retain at most 32,768 edge slots, 8,192 face identifiers, 65,536 near-volume slots and 256 small triangulations each. Values are local to a worker, with no disk persistence or cross-process copying. Worker assignment can affect hits. Edge and near counters distinguish reuse of entries created in earlier batches from reuse inside the current batch. Region counts include both. This is reuse of geometry integrals, not an incremental update to a previously factored global circuit matrix.

## Timing and limits

The more controlled replay ran both solvers on each of 270 fresh control files and repeated each board in reverse method order. Average both timings per board before computing statistics. M18i used 164.44 aggregate worker seconds against 177.71 for M18h, a 7.47% reduction. Median time went from 512 to 482 ms and the 95th percentile from 1.709 to 1.650 s. M18i was faster on 162 boards. Poured and unpoured boards saw reductions of 6.99% and 8.79% respectively. The four-way pilot on the first 67 boards took 39.88, 36.68, 38.69 and 33.41 worker seconds in implementation order. The pair-cache iteration gave back some of the initial gain. Keep M18i opt-in pending a repeatable whole-search gain.

Separate full searches measured 124.27 s and 942.7 MiB for M18h versus 229.31 s and 994.2 MiB for M18i. The full M18i run was slower. Worker routing seconds rose from 147.3 to 281.3 and scoring seconds from 0.178 to 0.346 despite identical routing and scoring logic. These are single observations under changing system load. The clocks exclude the independent audit. Sampled RSS includes the Python parent and worker processes and omits external KiCad processes.

Across 810 routed candidates the workers reused 348,426 of 2,147,511 edge integrals from earlier generations (16.22%). Only 11,737 of 20,422,828 near-volume interactions (0.057%) came from earlier generations. The region cache hit 610 times in 18,730 calls including within-generation matches. Larger near tables alone look unpromising for this mutation policy. A better experiment would hold unaffected routing and triangulation fixed while moving one local group and compare that policy with full rerouting at equal compute.

## Design trade-offs

The battery example remains a 2–4.3 V common-ground input delivering 1.80 V and 5, 25 and 50 mA for 80%, 15% and 5% of the time. The hypothetical 1 Ah cell uses a published OCV shape and an assumed 0.12 Ω series resistance. Hours are a comparison scenario. No capacity or service life is guaranteed.

| Selection | Controller | Battery efficiency | Loop nH | Placement mm² | Ripple proxy mV |
|---|---|---:|---:|---:|---:|
| Longest modeled runtime | TPS628437 | 91.06% | 1.278 | 127.0 | 16.93 |
| Lowest loop inductance | TPS628438 | 90.85% | 0.922 | 113.2 | 16.93 |
| Smallest placement | TPS62840 | 90.47% | 2.242 | 68.8 | 9.17 |
| Lowest ripple estimate | TPS62840 | 90.48% | 2.952 | 101.8 | 7.39 |

Placement excludes surrounding copper area. The 438 uses a family efficiency proxy and the 840 has unresolved startup behavior. The pulse charge estimate does not establish transient ripple. Operating assumptions and outstanding hardware checks carry over from [M18g](converter-m18g.md). The differences in modeled runtime between the leading TI variants are smaller than the interpolation uncertainty.

## Independent audit

Six attempts failed routing. All 810 distinct routed boards underwent full KiCad checks. Two copper slivers were found outside the frontier and excluded, leaving 808 eligible layouts and 1,235 component/layout choices. M18h and M18i produced identical copper, component geometry, stackups, candidates and ordered frontiers. Five families reached the frontier. The SGM6029 layouts were dominated.

Against separate terminal solves on all 810 boards, maximum entrywise deviations were 4.86 × 10⁻¹⁷ Ω and 2.98 × 10⁻²³ H. A second panel implementation agreed within 4.97 × 10⁻²⁴ H on twelve boards. All 761,995 candidate pairs on each of ten objectives retained their directions and ties against both the direct results and M18h. Several objectives are field-independent. Exhaustive dominance retained all 169 direct choices with no extras. These checks share the physical model and cannot establish physical accuracy. The five controller leaders passed 45 prescribed-timing switched RL checks with less than 0.061 µW conduction discrepancy.

## Did the optimizer settle?

| Attempts | Best hours | Minimum loop nH | Minimum placement mm² | Members of final frontier found | Three-axis coverage |
|---:|---:|---:|---:|---:|---:|
| 68 | 182.701 | 1.305 | 82.89 | 16 | 88.70% |
| 136 | 182.701 | 1.254 | 77.77 | 33 | 92.33% |
| 272 | 182.701 | 1.054 | 68.80 | 64 | 98.38% |
| 408 | 182.701 | 0.970 | 68.80 | 92 | 98.93% |
| 544 | 182.701 | 0.970 | 68.80 | 110 | 99.10% |
| 680 | 182.701 | 0.970 | 68.80 | 134 | 99.59% |
| 748 | 182.720 | 0.967 | 68.80 | 151 | 99.86% |
| 816 | 182.720 | 0.922 | 68.80 | 169 | 100% |

Each row uses only eligible designs discovered by that checkpoint. Columns show independent extrema. Coverage is exact dominated volume in normalized negative runtime, loop inductance and placement area, divided by the final volume, with the observed worst value of each axis as the common reference. This retrospective measure excludes seven ranking objectives and is not a global optimality certificate. The last batch still contributed 18 new final members. The best runtime improved by only 71 seconds after 272 attempts but minimum loop inductance improved by 12.5%. A runtime-only stopping rule would have missed useful designs.
