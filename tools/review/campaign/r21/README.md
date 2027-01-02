<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# R21 · What does the designer gain from physics feedback?

Use the same board, model, native diagnostics and host router. First test
whether adding physical evidence helps the designer on a second placement.
Then measure what deterministic routing and copper edits can add separately.
Never decide a design by counting the number of metrics it wins.

## Predeclared comparison

See [results](RESULTS.md), [copper comparisons](COPPER.md), [routing protocol](runner.md), [copper protocol](copper21.md) and [enrollment](ENROLLMENT.md).

Four previously unused native four-layer boards, two router seeds each
(41843 and 79357). Independent model calls share inputs, not sampling state.
Designs range from the regulator socket and M.2 supply to the camera
interposer and video boost interface. Two starts on one board are repeated
observations, not two independent board families. Even a perfect run on
these fixtures would need replication.

* **raw** is the first Astra 6.3 placement sent to the common host.
* **fit** is the R20 placement fit on that same proposal. Keep both.
* **capacity** attempts to carry candidate paths through to the actual
  host as wires on the placed copy. Compare directly to fit before edits.
* **retry** asks Astra again using the fit pose and native diagnostics.
* **capacity2** repeats that request with the compact R21 coach evidence.
  Both proposals go literally to the common routing path. No deterministic
  placement improvement is credited to either model. If the fit produced
  no board, keep the assignment and mark feedback missing.
* **hybrid** is R20 deterministic evolution of the shared fit. It requires
  a measurable draft. Report skipped attempts as well as completed ones.
* **human** is the original reference. Its saved-board physics is conditional
  on its own checks. It is one baseline per board, reused across seeds.

The primary comparison is capacity2 against retry. Evaluate the matched
opportunities first, including failures, then the physics of simultaneous
passes. Compare each of these directly with R20 and the original. Retain
all earlier feasible alternatives. A best-of-menu result is separate
from the performance of a single proposal. Extra candidate generation
and simulations consume resources.

## Five changes and their controls

1. Bind the revision brief to a measured board, fill inputs, loads and
   intent. Use signed terminal displacements, voltage spans, pickup and
   sense information. Fall back to geometric diagnostics on failed routes.
2. Preserve proposed paths through the host boundary using the existing
   reservation and staging tools. Recheck the exact placed copy, then
   inspect which tracks survive. Never discard the ordinary route.
3. On approved multilayers try a localized supply bridge with through
   contacts. Retain plane connectivity, protect sensitive nets and check
   real filled contacts separately. Compare with the unchanged parent and
   ordinary, balanced and guarded edits.
4. Try different escapes, component poses and local corridor release.
   The optional single-segment detour requires explicit net permission.
   Keep bridge experiments separate from primary placement yield.
5. Pair the literal author revisions on identical draft inputs. Record
   advice exposure, resources and behavior in addition to field results.

## Evidence rules

Use the sealed protocol and saved files. Native errors, opens, mechanical
and electrical identity, independent connectivity and geometric checks
gate generated designs. Do not transfer physics from a nearby layout.
After all primary independent grades, run
`python paired21.py ROOT OUT camera edge socket video`. This audit
compares saved artifact hashes, prompt inputs, requested pose changes,
and bands for each pair. A reduction requires disjoint bands in the
same direction across every required matched method. Compare DC, drop
and sense on the main solve and four independent grid/contact treatments.
Use panel and coverage methods for electric coupling. Keep steady heat
separate from area-split sensitivity. Missing coverage, unresolved order,
and failed gates are distinct. Report the full solver's own convergence
and coverage diagnostics alongside this directional test. These models
are stress scenarios, not bench verification of product performance.

For the supplemental comparison, keep original and changed support
separate. In a Bash shell with the export directory in R use

```sh
python supplement21.py "$R" "$R/matched-supplements.csv" "$R/data/contact-intervals.csv" "$R/data/mount-intervals.csv"
```

Read the study, methods and mesh columns together. The FV-only and
five-method rows share observations. Never count them as extra starts.
Only use paired human supports when comparing field results with an
original. Area heat is a separate sensitivity. To recreate the portable
gallery run loop21.py and socket21.py with the campaign working root
and export directory, then gallery21.py with the export directory.
