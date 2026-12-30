<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Layout skill decision log

## 30 December 2026, 07:48 UTC

**Goal** — help the same designer deliver better PCBs across sizes and
circuit families. A tighter drawing or an extra pass through a router
alone is insufficient. See the [protocol](PROTOCOL.md) and [frozen
sample](REGISTRY.md). Continue to expose physical tradeoffs.

**Gap** — R11 increased the number of legal submissions but showed no
clear improvement in conductive loss on its few field-comparable pairs.
In the other branch, independent critique transferred more convincingly
than delegating the whole design. Both can miss a long feeder made worse
by placing a small satellite close to a single IC pin.

**Development evidence** — R11 Storm reached native closure on both starts
with pin escape information. Both remained electrically ungraded because
a physical tie crosses nominal net ownership. In the earlier Pixels case,
a fresh measured editor reduced copper loss and current concentration
versus the plain fresh editor, but increased loop area and mutual pickup.
An additional local spreading proposal reduced estimated rise and current
concentration. On Preamp it also worsened pickup. Keep the original and
require another check. These are development examples.

**Allocation and next test** — placement explores contacts at both ends of
the same loaded part. The copper editor isolates human-readable feedback,
deterministic spreading and their combination on one draft. A separate
referee audits physical gates, copper, thermal and field evidence. The
lead owns the offline skill, paired experiment, charge accounting and
freeze. The first 40 common drawings and 20 role response receipts are
sealed. No inspection of their placements, routing results or fields
until the remaining policy is frozen. Next compare ordinary feedback,
R11 and the combined workflow, isolating model and geometry effects on
the same simple, intermediate and complex circuits.

## 08:15 UTC, added controls

* The offline handoff now returns a connection witness ahead of a copper
  suggestion, even for an unrelated unloaded split. Smoke tests refuse
  reuse of a DC staging receipt for a different PWM declaration. The
  0.10.1 installation passed local offline checks with socket and child
  process access blocked. The blank run stays on the frozen 0.10.0
  engine. Recheck the shipping package separately on the same boards.
* Pin-only placement feedback cleared one native open in the Storm
  development ablation. The net-only version produced the same geometry.
  The optional second-end connector rule reduced a straight span and
  eliminated a via on Preamp, yet increased routed length from 20.73 to
  22.46 mm, loss from 3.71 to 4.28 µW and loop area from 8.73 to
  22.38 mm². Tap error fell from 19.74 to 18.70 µV. Preserve it as
  research evidence. Keep the previous policy in the experiment.
* A weak test would let the shared router hide the model's difficulty
  with actual copper. Add a separate direct pencil challenge. Seven
  additional circuits passed the terminal fingerprint checks against
  128 earlier case entries. Two starts per circuit, seeds 8087 and
  25229, 2 to 51 movable parts. Use all seven including ambiguous
  footprints and the jumpers. Use one shared complete first proposal,
  three revisions per condition, and native feedback throughout.
  The program can steer explicit paths only in the assisted condition.
  No common autorouter. The controls are described in [DRAW10](../r10/DRAW10.md).
  Do not pool these results with those of the placement experiment.
* The eight irrevocable first-batch drafts passed input preflight and
  generated measured reviews. Four original proposals needed revision,
  with matched plain and assisted opportunities. These are operational
  counts, not wins. Policy and fixture seals precede evaluation.

| Frozen artifact | SHA-256 |
|---|---|
| Copper implementation and inputs to its harness, batch A | `f66ab2895fae866646b2bec5f31d23dffc1683edfa9fe8cdf5cc84c4c29ec4b9` |
| Independent runner | `3497030b59d4ade71ad358058df1cc908963b78b43aed05236a79aa4cc711293` |
| Direct fixtures | `2a6a13b53b3dbfcef3e56a7150a5e2f391c98f3f2487a9501ba789041d7987c0` |
| Direct grid plan | `c8cd5ca63339e23ed1403d453accf1a8ac73203d90943a92711af025a4868e06` |
| Direct program and policy | `9c625cea7b261002bcdba20acdc5b52b30f8baa9d08057205ca32ffec1ef2844` |
| Direct first questions | `7b1a5caeccfc8bbdd37009f81e4df445c1605f9071c20f209929dada26db8a61` |

## 08:33 UTC, goal check

The most important unresolved question remains whether the **selected**
artifact improves beyond the same model on the same task. More completed
layouts can help without improving the physics of the already routable
ones. Keep that distinction visible even if the yield difference is large.

* The first 80 route attempts and both sets of 40 placement revisions
  are recorded. A returned answer is not automatically valid. Lock the
  two-slot choices before opening scores. Measure the human layout in its
  own right, then compare over common supports. Add the re-ranker control
  on identical literal candidates to separate selection from drafting.
* Reallocate independent examination toward the irrevocable shared parents
  first while the blank routes complete. Fourteen have been released by
  fixed order. Eight have complete proposed edit ledgers, including
  abstentions and failures. A separate freehand author now tests the whole
  trace task from two to 51 movable components without common routing.
* Eight regression tests cover the independent decision analysis and the
  comparison to the installed wheel. Withhold unsupported directions,
  non-refined paths and sign changes across analytic bounds. Report
  missing estimates per axis even when a layout passes native checks.
* Development profiling only, not a held-out result. A symmetric minimum
  degree column ordering took 6.45 versus 3.53 s on the finer Pixels
  thermal matrix and 4.32 versus 2.23 s on Preamp. Keep the original
  factorization. Reusing the existing electrical vertex indexing method
  reduced the four index steps from 0.18–0.55 s to 0.04–0.07 s with
  identical vertices, inverse maps and complete JSON. The whole solve is
  still dominated by geometry and field calculations.
* Next test the installed workflow on every eligible submitted geometry
  against the sealed independent results. Inventory missing coverage by
  complexity, losses incurred at gates, proposals with conflicting
  objectives, and changes that the final decision actually retains.
  If no improvement survives matching, report it.
