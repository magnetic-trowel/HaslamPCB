<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# R15 receiver-aware placement

The unit of generalization is the circuit. Arrays and Memory are the two
small circuits. Clock and Tester have 23 and 53 movable components.
These four graphs were excluded from 147 earlier campaign identities.
All were screened for native input and locked-part feasibility.
They were not used to tune the placement estimator. Pretraining exposure
is unknown. Use seeds 17431 and 49367. Those are solver seeds, with no
assumption of repeatable model inference.

## Frozen comparison

The author receives the neutral blank, fixed interfaces and schematic
intent. One initial Astra 6.3 answer is shared across all three arms.
The same router can use two rounds and 210 s per opportunity. Preserve
the first route. One fresh model session per arm sees only its own
first placement and feedback. Compare the two opportunities as a set.
Never impute a win for missing evidence. Reusing an identical route
charges each arm the time it would take separately.

* `raw` and `retry` use literal Astra poses.
* `fit` and `hybrid` use R14 version 0.12.8.
* `capacity` and `capacity2` use R15 version 0.13.0.

Both aided arms use local routing trials and five positions in their
menu. The R15 wheel SHA-256 is
`5341f31d6f6d5d05f9d6c64f1c78836153d448c796a5d379435d25f7ef5176e0`.
The R14 wheel SHA-256 is
`e666667d647b641ed0213f2f06c3368fbc823581817260e54033e2148b153082`.
See [the runner](run15.py), [session accounting](runstats15.py),
[operating assumptions](terminals15.json) and [charge sources](sources15.json).
Raw benchmark files, response metadata and local paths stay outside the skill.

Independently check source identity, opens and pad connectivity, refill,
mechanical constraints and native DRC. Keep conditions on each published
board explicit. Field comparisons use the R14 multi-method rules, requiring
common numerical support. A one-axis portfolio minimum may be supplied
by a different drawing than the minimum on another axis. The joint check
requires a single drawing to beat every eligible competing drawing on
both copper loss and the other named quantity. No weighted objective.
See [decision logic](assess15.py).

## Follow-ups on the same circuits

The following diagnostics are separate from the primary experiment.
They cannot increase its success rate. This design was recorded after
the first attempts showed identical R14 and R15 route hashes, before the
final paired field results.

1. Route the first R15 advice ID without a second model response on
   every start, using the same host and routing budget. Check it against
   the original route. Compare changes to the chord estimates. A weaker
   estimated field alone never earns a win.
2. Given two distinct eligible R15 author routes, use the frozen reviewer
   on these two files alone. Include declared heat and the named source.
   Keep numerical holds explicit. Give a fresh Astra session the saved
   response under anonymous labels with order reversed between seeds.
   Ask it to select independently for copper loss, drive inductance,
   mutual transfer, board rise and clamped receiver capacitance. A '?'
   is an abstention. Compare to reading separated minima directly and
   to the original first drawing. Verify against sealed independent
   measurements. No other arm, human reference or independent fields
   may reach the prompt. See [blind handoff](blind15.py).
3. Separately test the new copper editing path on routed R14 controls.
   These are development examples, not fresh victories.

## Placement development evidence

On the 84 distinct eligible historical R14 drawings, compare actual pad
geometry within circuit and seed against paired PEEC transfer. A midpoint
rule had 61 correct and 36 incorrect directions. Analytic integration on
one segment with symmetric exchange had 60 correct and 37 incorrect.
Both had 18 ties, eight missing and eight overlapping comparisons. The
analytic version integrates one coordinate exactly to reduce sensitivity
to sample alignment on close parallel runs. Both estimates regularize distance. It is used for proposal generation only.
[Replay](probe15.py) on actual saved boards. The summed absolute
pair terms provide an alternative that does not rely on cancellation.
Neither projection knows the eventual route of a plane return.
