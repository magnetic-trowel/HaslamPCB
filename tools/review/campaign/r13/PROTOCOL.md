<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# R13 paired placement study

[Enrollment](ENROLLMENT.md) covers four circuits with two paired starts
each. The first question file has SHA-256
`75ad77fe9f08f1014fdd9489e519c4500d3d79fc34cc74f15f626285d2665b52`.
The independent plan was frozen before model results at
`1de301bc8e5451ecb3ab679d76a46c82170bf31cbc11fe3db9d2acf53197ab89`.
This note records the comparison and changes after pilot evidence.
It is not a preregistration.

* Start from blank geometry. Compare the same Astra 6.3 poses literally,
  through the R12 fitter and through the R13 exit planner. Give each
  one routing opportunity per round under the R12 host budget. A separate
  automatically constructed proposal tests whether independent geometry
  helps. No use of publication poses for movable components. Human
  layouts are historical references with unknown creation budgets.
* The placement wheel for the first R13 comparison is SHA-256
  `bd2b81ab60ea8d3beb0890fe9bd9c38b0e53b01b8ee5c35b97ead71b3edc151e`.
  The first pilot experienced router slot waits. Repeat with separate
  slots and report failures, waits and attempt costs. The same authored
  drawings are reused. These repeats are not additional circuit samples.
* Preserve the fixed-copper holds from the original experiment. Report
  subsequent geometry support for this condition separately. No branch
  of the solver may ignore a fixed copper object to obtain a route.
* Require independent checks of exact saved geometry, physical constraints,
  connectivity and native DRC with refill. Compare field evidence only
  for compatible cases. No combined score. Keep opposing directions,
  unknowns, open jobs, model failures and unresolved mesh comparisons
  visible. Report any success among multiple proposals as a coverage
  ceiling separately from the preselected route.
* The post-layout digest and tradeoff interface is tested separately.
  The initial comparison measures placement under a shared router.
  It cannot establish the effect of the complete workflow on a designer
  drawing their own tracks.
