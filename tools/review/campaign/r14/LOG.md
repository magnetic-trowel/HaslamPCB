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

## 2026-12-31 21:53 UTC

* Goal check. Beat unaided layouts on unseen circuits without substituting a proxy win for a physical tradeoff. The largest measured gain is restoring valid placements. Leaving out one board at a time leaves a 19.0–28.6 percentage point yield gain over unaided and 0–4.8 over R13. There is little evidence yet for a general gain over the previous skill.
* The supplemental manifest closed with 95 native results and one missing author plan. Kept interrupted artifacts separately. Sockets regenerated exactly the same routed file. Six native timeouts remain charged. Matched second attempts have started. The independent grader and portable replay are working on separate evidence.
* On 27 shared controls the first model copper patch was clean in 3 of 8 cases. Feasible subsets of those same requests and the model's own retry each reached 7 of 8. These are implementation checks pending field comparison. Extra physical alternatives do not automatically count as improvements.
* Offline 0.12.2 includes pin heat sharing sensitivity. This post-freeze diagnostic cannot change the comparison. Next inspect missing thermal evidence, duplicate geometries, wins lost to mesh uncertainty and the incremental value of each suggestion source.

## 2026-12-31 22:38 UTC

* Goal check. Seek additional independently measured, usable choices for a new circuit. Automatic feasibility improves one-try yield from 13 to 22 of 24 on the same initial answers. The software alone passed 15, the extra instruction alone 11 and the instructed hybrid 18. Six supplemental timeouts count against those controls. The difference between R13 and R14 needs a physical comparison.
* Stopping after a clean native result would save 22 calls in R14 and still yield 24 starts in this cohort. In the first four combined field groups this misses five unique R14 frontier entries. Keep the physical alternative when the designer wants tradeoffs. Check the result again with all eight groups and the independent instructions.
* The optional layered solver agreed within 1.26e-8 K of direct at matching electrical and thermal meshes on seven published layouts. On Chime the larger system now solves with all supplied loads. The ground net moves another 4.7% after a 0.14% mesh step. Overlapping temperatures alone cannot qualify the underlying electrical field. Preserve these as sensitivity checks outside the frozen comparison.
* Next verify measured bottleneck locations, resource costs, repeat controls and the contribution of the 36 additional distinct legal copper edits. Separate service use, design work and independent evaluation.

## 2026-12-31 23:23 UTC

* Goal check. Improve the chance of getting an independently valid board and retaining good physical alternatives. The 109 clean primary labels reduce to 84 different placements and 84 different copper masks. Count starts for yield, distinct designs for retained options and board families for generalization. With a common elapsed limit R13 got to 18 starts before R14. R14 got to 23 before R13. Only R14 got to 24.
* The 64 counterbalanced prompts on repeated initial poses showed no improvement in total opens or strict yield with the extra hints. Keep direct mechanical and pad checks. Measure physical outcomes of the different revisions separately.
* R14 package 0.12.4 fixes the layout identity of charge warnings when one or more drawings have refused magnetic measurements. Four targeted tests reproduced the defect before correction. All 1,013 package tests and four subtests passed, then 44 experiment tests and 12 subtests. On identical routed menus we are timing the isolated 0.11.0 and 0.12.4 clients in one lane. Do not use a selective subset to claim faster comparisons.
* Current risk is crediting a router default to the skill. The Sockets reference moves from 3.125 to 1.973 mW simulated copper loss with only the common ground plane added. The five required DC methods agree on that direction. R14 brings this down to 0.375 mW on one start, but the human route with the plane keeps lower mutual and victim capacitance. Further compare the common router using the original placement. The old human drawings with zero zones receive no refill assertion after file conversion. Check actual shapes and rule hashes again during scoring.
* Follow up on missing field support and data needed for actual client decisions. Alternate Chime mesh registrations and supplementary thermal pairs must remain independent diagnostics. Keep the predeclared assay and all missing cases.

## 2027-01-01 00:08 UTC

* Goal check. Improve a model's chance of producing a valid layout and of finding a physical improvement. The main advantage here is feasibility. Comparing against the original host placement with the same router gives 21/24 strict successes. R14 has 24/24 and R13 has 23/24. Retain the independent gate and describe the common host and human plane assumptions.
* Scoped the reference ranking. The frozen nine-axis method excludes human competitors and treats electrostatic observations separately. In six complete combined starts among the first five families it would exclude three of 25 layouts. Five distinct pair decisions, previously nine with aliases, all show an opposing charge movement under both electrostatic panel conventions. The package retained all 25. A separate two-grid sensitivity analysis spans alternative heat-contact solutions. Preserve all holds and the original scoring.
* Identical layouts recur on the same starts. Check distinct interventions and what the user can actually learn from retained choices. The second Gain layout on start 38867 gives up substantial loss, inductance and temperature for less input and exterior coupling. Report that tradeoff without assigning global weights.
* Package 0.12.5 flags a lost anchor lock before field work. The first three Sockets diagnostics took under five seconds each. Independent mechanical checks confirmed the marginal Chime courtyard conflict. All five distinct strict generated four-layer layouts now have two supplementary DC grids under the smaller resource guard. These do not supply a missing full grade. Further checks will cover grid registration and transfer.
* Next finish the field and client studies, including routing controls, timing and false directions. Examine whether the offline interface can communicate the costs of choosing one design over another concisely, with all candidates still available. Keep those follow-ups separate from the unseen tests.

## 2027-01-01 00:53 UTC

* The goal remains a small, general tool an author can use to get a feasible route and understand the alternatives. Twenty-four starts are still only eight circuits. The one extra R14 route over R13 is weak evidence. Retain paired, incremental and repeated author comparisons.
* A fresh offline audit found two versions of hidden costs. Rail loss and missing thermal information are now explicit. On the same 24 archived menus (199,430 JSON bytes), 0.12.6 needed 38,401 bytes for the short replies. Client 0.12.7 uses 45,965 bytes, showing 21 additional retained entries without individual minima, 18 with a measured cost. It also reports polarity in displayed units and explains how to regenerate legacy reports. The 1,031 tests and 13 subtests passed. Byte comparison found no change to the field engine between these portable builds.
* Scan 58309 is the first opposite placement-independent screen direction. Both clients and two generated edits expose a single shared-return issue. Preserve that counterexample versus the registered PEEC comparison. Swapping source and receiver, moving the mesh, and comparing an independent cut-face FV modeling method make this a disputed reference direction. See [the plan](SHARED-RETURN.md). Run the same FV check more widely, keep independent topology checks and record actual refusals.
* The four-layer Chime supplementary solver now passes independent DC and magnetic controls, and initial thermal results differ with heat assignment. Leave primary evidence as frozen. Next close the remaining full grades, repeat the delivery readback on the complete menus and compare named winners, with attention to whether different objectives require different drawings.

## 2027-01-01 01:38 UTC

* Keep assistance focused on usable alternatives. The five repeated-feedback circuits assessed so far have 101 reversals among 300 correlated start, phase and probe summaries. The first two chances are more valuable when the author can inspect both routed outputs. Test the final client's choices with each author's own copies, even when other authors supplied a better route.
* On Register 12721 all five conductor solutions on the generated-only grids favor the R14 revision for loss. R13 has about 0.8 nH magnetic transfer against 18.7 nH for R14. The original shared first layout leads on loss at 58309. Keep this off the paired human ranking. The illustrated comparison and the new data views passed the local report link check.
* The [charge-panel sensitivity test](PANEL-ALLOCATION.md) shows that resolving more relative changes can worsen typical absolute accuracy. Test one shallower and one local-scale hierarchy on the sealed release menus as retrospective diagnostics. The released model, frozen author inputs, refusals and grading decisions stay fixed.
* The latest count was 67 independent result sets with 53 thermal follow-ups. Finish the registered fields and the client and finite-volume comparisons, including any discrepancies and failed attempts. Keep the workflow autonomous while the reference solver runs.

## 2027-01-01 02:23 UTC

* Rechecked the goal against all eight sealed families. Lower copper loss than the unaided author in 10 starts and higher in two is encouraging. Against R13 the magnetic transfer result goes the other way, five to ten. Complete coverage, attachment to an actual port and honest mixed results matter more than a count of minima. Keep the two references distinct and show that cost next to the wins.
* The bare-layout observer stopped at the third no-zone original. Native reads and KiCad's constructor verified that an absent placement block and its exact empty, disabled default have the same behavior. The older bindings were rechecked. The geometry audit reproduced all 84 original identities, 219 within-start comparisons and 526 cross-start comparisons. Preserve the first refusal and the stricter, versioned recheck. Nothing edits the physical inputs.
* Finish the direct-client and grid-order ablations, independent heat and shared-return replay. Check the operator handoff on all eligible menus. Keep alternate independent reference fits separate from the primary set, particularly where geometry, memory or conditioning limits may explain an apparent win.

## 2027-01-01 03:08 UTC

* The goal is to help an author choose a working board. A measured opportunity does not prove that the author can identify the right drawing. The 0.12.7 test sealed 864 choices for 72 author starts before reading the opponent measurements. Against all eligible Astra alternatives, R14 identified eight of ten lower-loss options compared with two if the earliest legal drawing was always used. On magnetic transfer it found five of seven. It only identified one of four loop-inductance opportunities and neither of two thermal ones. Keep the abstentions, conflicts and reruns.
* A referee review raised five reporting risks. Separate duplicate single-receiver totals, identical portfolios without support, the single matched human loss reference, componentwise portfolio bounds and the denominator for two distinct layouts. The offline examples and the verified paired table illustrate actual choices. Their numerical readback needs only Python.
* All 24 blank and 27 routed input slots have been reconciled. Two blank slots have a single distinct geometry and one routed parent has no distinct offered change. The archived-menu census caught a mistaken assumption of 49 rather than 48 live comparisons. Require the complete set of individual slot receipts and every eligible measurement. Reconcile all saved reports and alternative grids against that set. Preserve every failure.
* Complement the frozen comparisons with the independent human field and thermal results. Even all 16 Rails layouts with lower loss than the original have higher shared-impedance magnitude. Review the single equal-contact thermal reversal on Gain. Finish and spot-check the retained and missing alternatives, especially where physical evidence is sparse.

## 2027-01-01 03:53 UTC

* Check the actual designer benefit. The frozen readback experiment identified eight of ten possible R14 copper wins over Astra and ten of twelve over R13. Loop inductance remained difficult at one of four and one of five. Fresh placement yield remains 24/24 vs 23/24 and 18/24. The common router and ground policy matter. Neither temperature nor coupling follows from loss alone.
* The 48 charge portfolios were reproduced from the saved client operands. The faster shallow grid reversed five directions. A local-target alternative increased worst receiver discrepancy. Keep the existing grid and archive the ablation. The charge-aware reference restored all three discarded placements and nine edited layouts. No client removed a supported candidate or demonstrated useful pruning on complete client comparisons.
* Adding enrolled part heat recovered primary support for ten directions, with eleven named choices lacking primary evidence. Register exposed a third-grid capacity failure and a residual drift. A real denser intermediate grid and one true-residual restart under the same safeguards resolved them in pilot runs. 0.12.8 passed 1,040 review tests and 13 subtests, isolated install, offline examples and integrity checks. Recheck the entire 44-pair heat roster and independently compare both heat injections with direct factorization. Retain the original 0.12.7 results.
* Complete the independent shared-return sensitivity and release audit. For a final diagnostic on existing drafts, test how often the fixed default edit and the named loss choice close an existing disadvantage to a human. Use identical physical supports inside each registered edit cohort and expose any costs, including increases in coupling. No further model calls, changes to primary grades or new human layouts.

## 2027-01-01 04:14 UTC

* All 76 independently checked groups completed. The clean-route advantage was six of 24 starts over the raw author at equal opportunities, split evenly across difficulty bands. R14's extra start over R13 did not repeat. The larger research gap is helping an author protect a sensitive circuit while retaining lower loss. [The next test](RESULTS.md) separates relocating components from editing actual copper on new circuits.
* The 0.12.8 package recovered three original heat holds and retained every earlier reading. The direct sparse comparison covered 34 solves. [Cross-model return checks](SHARED-RETURN.md) completed on 215 of 261 file identities. There were two opposing directions after physical duplicate removal, both on one Scan parent. Keep its shared-return order unresolved.
* The [routed follow-up](POST-EDIT.md) recovered six loss deficits against two originals as saved, using an operation shared with R13. No strict human reversals. Every such Lights edit increased coupling to the named receiver. Keep the original available.
* The compact offline report contains eight byte-matched illustrations and two results tables. The source report includes all grades and holds. Independent checks matched all 40 summary cells. The latest archive has passed the isolated examples and privacy checks. Work remains local with the privacy hook intact.
