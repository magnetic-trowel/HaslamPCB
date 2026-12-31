<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# R14 experiment log

Goal — help an author obtain more connected, physically valid layouts,
retain the original, and supply measured alternatives on routes the
author can actually change. Unit of generalization is a new circuit.
Count every enrolled slot. Compare the same design under the same
probes and native gates. Avoid a house score, assumed tradeoff weights
or application limits inferred from the cohort.

## First checkpoint

* Full [first-drawing plan](runner.md) and [copper plan](COPPER_PLAN.md)
  recorded before opening their corresponding outcomes. Both role tests
  and author revision opportunities matter. See the [signals tested in
  development](ACCESS.md). The 24 fresh placement instructions are a
  separate intervention from the shared 24 unguided first responses.
* Earlier Flyup shared-route probe. The two extra offers took the parent
  from about 4.47 mW to 1.39 and 1.67 mW. Estimated switch-to-feedback
  capacitance fell from 0.462 fF to 0.424 and 0.419 fF respectively.
  The latter two tested grid ranges span 0.4230–0.4246 and
  0.4171–0.4219 fF. Model uncertainty outside those grids is unquantified.
* Earlier Touch shared-route probe. The loss forecast gave the lowest
  measured DC loss (0.868 µW vs 5.94 µW starting value) but the two
  receiver readings grew from about 99 and 65 fF to 210 and 220 fF.
  The new intermediate proposal cost 3.36 µW and measured near 100 and
  65 fF. Retain all of these tradeoffs. No thermal win is inferred.
* On the eight fresh circuits, initial strict successes are 13 of 24
  literal, 22 R13, 22 R14. Fourteen successful R13/R14 pairs are
  byte-identical. On Chime, 0/3, 2/3 and 2/3 respectively. On Register,
  all three methods passed 3/3. Complexity alone cannot define a win.
* The first two new portable copper portfolios have unresolved
  electrostatic sign on a shared mesh. The original and other proposals
  stay available. Do not silently promote any held comparison to a
  success. Audit the remaining measurements individually. Compare model
  revisions, a deterministic alternate, instructions alone, fitted
  instructions, and a software-only start. Keep the reference checks
  independent of these experiments.
* A blind offline test on an older board found useful geometry missing
  from an art collision message. Expose the actual obstacle on its
  physical face and check hollow and solid copper, contacts, vias,
  staging and saved identity. No fresh outcomes inform edits to the
  frozen placement or offer engines.

## Second checkpoint

* Eight blind routed controls and 16 distinct model opportunities in
  addition to the 96 blank and revision sessions. The trial set has 86
  labels including parents, with 72 distinct board geometries after
  checking placement, copper, saved fills and project rules. The
  separate instructed-author study adds 24 responses, 23 parseable.
* On the first five circuits with matched first-round field grades
  (Gain, Clip, Scan, Sockets, Lights), 8/15 literal placements passed.
  Both assisted methods passed 14/15. R14 preserved all eight valid
  literal boards. Among the 14 qualified R13/R14 pairs, nine outcomes
  were identical. DC loss estimates across methods favored R14 on two,
  overlapped on two and lacked method agreement on one. This subset
  is ordered by solver completion and is not the headline comparison.
* Gain illustrates a problem the research needs to address. R13 and R14
  generated the same low-loss widening, which also increased the
  clamped victim reading dramatically. An independently drawn edit and
  the software extension had much lower readings. Retain those proposals
  even though neither minimizes loss. On Clip the lower drive-loop
  placement had larger mutual coupling. Test measurements and selection
  separately, including held cases.
* Independent archive replay without a CAD program on PATH reproduced
  every first placement. Repeated interleaved magnetic microbenchmarks
  on the development Flyup probe cost 51.0 vs 24.9 CPU seconds. An
  earlier sequential comparison in changing system load showed a slower
  wall time despite the reduced work. Report matched timings and do not
  assume the same factor for routing or portfolio review.
* Next, test [four additional placement arms](ABLATION.md), finish the
  support audit for the two-round cohorts and assess electric field
  signs on development controls before checking fresh layouts. Keep
  fresh holdouts unchanged even if an alternative is promising.

## 2026-12-31 21:07 UTC

* The primary improvement so far is completion across the same two
  opportunities per start. No difference in first-pass closures versus
  R13. All 200 author sessions are accounted for, including the new 64
  matched revisions. The next question is whether a fresh author adds
  value beyond spending the second trial on a distinct software option.
* Prioritize full, signed measurement, including adverse results.
  Five of eight first-round fields and two combined cohorts are ready.
  Preserve missing thermal support. Keep every scheduled timeout charged
  even if a later replay succeeds. Several extra control trials have
  stalled in native file I/O. Test process-local path isolation on an
  exact duplicate, separately from the registered trial.
* The new receiver meshes improved support on old and analytic
  controls and held another aggregate in fresh screening. Keep those
  versions separate. Continue matching archive output to final native
  artwork, with no credit for a held sign or unchanged geometry.

## Reproducibility and host interruption

* The Linux worker restarted at about 21:13 UTC on 31 December.
  The 144 primary outcomes and all 200 author calls were already saved.
  Retained 51 completed extra placements. Archived hashes for 78
  unsealed files before resuming. Four extra slots (all 58309) had
  no receipt. Repeat the same proposal and policy once for Clip
  alternate, Scan both, Gain instruct and Sockets instruct. Report
  sensitivity treating those slots as unavailable. The first two
  had no route, Gain had file I/O failure, and Sockets had a native
  file in the review stage. Compare Sockets to the archive after the
  restart. Two unsealed Rails screens and one partial portable replay
  also restarted. Wall and resource records for aborted stages are
  incomplete. Checkpointed solver work must keep its original inputs.
* In a separate host sensitivity test, [io14.py](io14.py) replayed the
  first filed R14 board for each circuit. Alternated the starting order
  of two KiCad child environments. Dropping Windows mount directories
  from the Linux search PATH reduced median DRC time from 7.57 to 2.84
  seconds. All 16 outputs exactly matched the original after removing
  the date. This is local execution evidence under load. New child
  processes used Linux tools and the same absolute KiCad executable.
  Original timed failures stay charged, even if their files can be
  read later.
