<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# R11 paired placement trial

The question is whether advice improves the yield and quality of boards
routed from blank layouts as the number of free components increases.
The unit of replication is a circuit. Two router seeds and independent
model starts per circuit are repeated measurements. Report each board.
Do not infer generalization from the largest example alone.

## Before comparing

* Use terminal11.json and the public acquisition, schematic parity, novelty,
  and native checks of R10. Use a neutral common pose, original fixed
  interfaces, rules and outline, with the common reference fill policy.
  Reject unresolved fixed courtyard collisions and locked copper before
  enrollment. Original CAD stays on the reference side. Use the same
  imposed, balanced probe, heat and loop cases for every layout of a circuit.
  These are controlled tests. They do not predict total product efficiency,
  RF compliance or actual workload.
* Share one byte-identical blind Astra 6.3 drawing across the three arms.
  Each arm gets two model drawings, two seeded native routing slots and
  native refill and DRC. Use the R10 router at 150 s, two passes, no finish
  and the 0.50 mm screen. Never rerun a bad draw, change an interface, or
  give unspent slots to the better arm. Log placement, native DRC, opens,
  unresolved physics, missing selections, and all costs separately.
* Unaided uses literal poses with native diagnostics. R10 uses the released
  0.8 projection and measured revision feedback. Both follow the R10 public
  placement protocol. R11 can share the projected first route, then retain
  the initial concept and compete it against a second arrangement, guided
  changes and an independent construction before spending slot two.
  The model supplies priorities. Report the short menu and save all options.
  A repeated exact placement can share the same native trial, charged in
  full. Hold out the human, native and solver outcomes from policy tuning.
* Freeze choices before independent scoring. Compare end-to-end routing
  yield including every failed start, and physical directions only on
  common, eligible, measured designs. Always show coverage. No weighted
  score and no replacement of a failed choice by the solver winner.
  Any later copper editing, ablations or rescue runs must be separate.
  Include all model input (also show cached input), output, model seconds,
  serial placement and routing cost, and independent grader cost separately.
  Historical human labor and token costs are unavailable.

## Verification

Use the independent native, field, DC and thermal referee in
[the R10 campaign](../r10/referee). Reopen exact saved files and project
rules. Require actual connectivity and DRC and distinguish refill changes.
Retain numerical overlap, sensitivity and missing fields. A native pass
is a routing result only. An unverified candidate is never a verified
winner. The independent check can withhold a nomination but cannot change
the menu retrospectively.
