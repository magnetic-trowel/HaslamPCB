<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# R14 layout review

Use the [offline package](RELEASE.md) to help a model check a proposed
layout and decide whether to try another placement or edit. The package
and its examples need Python and the listed numeric libraries. The
experiment has separate dependencies for authoritative CAD checks and
independent simulation.

Start with [the paired results and winners](RESULTS.md) and
[what changed and what was measured](INSIGHTS.md).

## Follow the evidence

1. [Development](ACCESS.md) measured obstruction signals on earlier
   boards. [Enrollment](ENROLLMENT.md) froze eight new circuit graphs,
   placements, operating assumptions, probes and three starts per circuit.
2. [Blank-layout registration](runner.md) defines the three paired arms.
   [Execution](run-results.md) records costs, early failures, reused work
   and the native policy. [Assay](grade.md) explains the independent
   mechanical, electrical, native and simulation checks.
   [Host controls](run-host.md) separate the router and plane defaults
   from placement. [Contact audit](contact-audit.md) checks marginal
   mechanical failures against nominal geometry.
3. [Contributions](CONTRIBUTIONS.md) separates the shared model answer,
   instructions, software fitting, software-only placement, another
   deterministic choice and a model revision. [Matched prompts](run-feedback.md)
   isolate route hints in a distinct set of calls on reused starting states.
   [Feedback execution](run-feedback-results.md) includes the repeat counts.
4. [Routed drafts](COPPER_PLAN.md) test editor suggestions on fixed controls.
   Actual saved copper, eligibility and electrodes matter more than proposal
   counts. Keep the first raw model edit distinct from any repaired copy.
5. [End-to-end review](BLANK-REVIEW.md) and [client comparison](PAIRED-REVIEW.md)
   exercise the offline package on native files. [Controlled charge tests](CHARGE-REPRO.md)
   and [thermal comparisons](PORTABLE-COVERAGE.md) check solver behavior
   separately. The [charge allocation study](PANEL-ALLOCATION.md) tests
   alternative meshes on the earlier panels. [Topology replay](REPLAY-SUPPORT.md) documents a reference
   execution optimization and the cases that cannot be recycled.
   [Early context checks](CONTEXT.md) distinguish changed locks from
   moved anchors and identify incompatible comparisons before field work.
6. [Saved report inspection](SAVED-MENUS.md) checks concise responses,
   retained costs and the final portable archive on the same menus.
   [Choice verification](PICKED.md) measures how often the saved reply
   can identify a single layout that beats every competing alternative.
7. [Pareto sensitivity](PARETO-CHECK.md) examines layouts that the
   nine-axis comparison might discard despite better electrostatic behavior.
   Keep this separate from the original assay and the thermal sensitivities.
8. [Shared return diagnosis](SHARED-RETURN.md) examines a disagreement
   between discretizations, including exchanged terminals and cut-face
   finite volumes. This does not supersede the registered referee.
9. [Four-layer sensitivity](chime_assess.md) checks the separate Chime
   measurements and geometry failures. Use [the drawing program](show_chime14.py)
   with `--fields` and the exported CSV directory to plot only matched
   grids. The third mesh changes which ranges separate.
10. [Additional human comparisons](human/notes.md) evaluate Rails and
    Register under matched supplemental grids. [Component heating](REVIEW-HEAT.md)
    checks the same two-layout choices when the client is given heat inputs.
    Both use existing measurements to test the limits of the main evaluation.
11. [Routed copper and human references](POST-EDIT.md) checks what
    happens to earlier loss deficits when a saved layout receives a
    deterministic copper edit. The edit can increase coupling.

Private run directories contain CAD files, full prompts, model outputs and
machine-specific paths. Keep them separate from shareable skill archives.
The experiment log records [limitations and checkpoints](LOG.md).

## Offline results

[Build the complete local reader](report14.py) from the linked
experiment exports. [A compact alternative](winners14.py) embeds
eight existing PNG views and the decision counts in one HTML file.
It needs no script, network or external assets to read. It refuses
a different image or evidence table under the same captions.
Keep the report separate from the offline skill. The drawings describe
specific benchmark projects with their original provenance.

```sh
python report14.py "$EXPORTS/r14"
python winners14.py "$EXPORTS/r14" "$EXPORTS/R14-winners.html"
```

The complete report uses 76 local measurement galleries. Keep all
filenames and relative links together. The compact page alone can be
opened from any local directory. The skill can review a different board
without either report.
