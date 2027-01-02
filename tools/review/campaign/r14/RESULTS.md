<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# R14 paired layout results

**Use the fitter to get a first complete route. Keep the author's
original. Ask for another physical arrangement when the choice of
return, switching loop or nearby receiver matters.** Multiple viable
routes often trade lower dissipation against higher coupling. A model
can make that choice if the reviewer gives it the costs of both.

On these circuits the most repeatable improvement was turning an
initial model placement into something the common router could handle.
Neither the newer text hints nor the additional computation alone
explains a general advantage over R13. The eight human layouts are
references with their own plane conventions and unknown design goals.

## Comparison design

[Eight circuit graphs](ENROLLMENT.md) were absent from 139 earlier
campaign entries. Each had three new starts. Four designs have 4–11
movable components. The other four have 28–48, including a four-layer
switcher, radio and audio circuit. Model training exposure is unknown.
Use eight circuits as the units of generalization. The three starts
share a schematic, a human reference and many physical constraints.

[All three arms](runner.md) shared the same initial Astra 6.3 placement
on a neutral board. The assisted arms could keep it or change it.
Each arm could ask for one revision. All used the same host router
and ground policy. The Astra arm measures how the model's own placements
fare with that router. The [separate editing study](COPPER_PLAN.md)
asks the author to change actual copper on an already routed draft.

[Independent gates](grade.md) check the submitted and refilled project,
including electrical pad connectivity, opens, mechanical feasibility
and native DRC. Of 144 charged primary opportunities, 130 had
authenticated drawings. 109 passed. [Checking poses and real copper](physical_alias14.py)
found 84 distinct layouts. The human is never a second attempt.
Keep accepted first attempts even if a subsequent route fails.

| Method | First | Both attempts available | Simple | Complex | Gross tokens | Mean seconds per start | Peak local stage MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Astra 6.3 | 13/24 | 18/24 | 9/12 | 9/12 | 1,079,449 | 291.7 | 808 |
| R13 | 22/24 | 23/24 | 11/12 | 12/12 | 1,115,940 | 410.9 | 847 |
| R14 | 22/24 | 24/24 | 12/12 | 12/12 | 1,121,748 | 439.5 | 832 |

At equal opportunities R14 gained six starts over Astra with no paired
loss. The gain came from four circuits. Leaving out any one circuit
puts the yield difference between 19.0 and 28.6 percentage points.
Gains were three starts in each difficulty band. This offers no clear
evidence that the benefit grows with complexity. R14 gained one over R13,
Scan 38867. All four independent repeats on that start left an open.
Removing every native time-limit stop, including the ones with valid
output, gives 16, 19 and 20 qualifying starts respectively. One timed-out
DRC stage lacked a submission receipt. A later clean check did not
replace that failure. [Run details and timings](run-results.md).

The means charge all shared work to each competing arm as if run alone.
They include the model and local design stages. Full referee work runs
separately. Across all interventions the actual 200 model calls consumed
4,833,672 gross tokens, including 1,213,312 cached input tokens.
The [intervention accounting](CONTRIBUTIONS.md) separates those calls
from the experiments and solver work. Human effort and model server memory
are unknown.

## Which physics improved?

Each cell gives **R14 lower / R14 higher / undecided / missing evidence /
no eligible pair** out of 24 starts. Undecided includes overlaps, mixed
directions and identical portfolios with matched evidence. An identical
pair without the required numerical support counts as missing.
A lower value describes only the named quantity. The two attempts give
each method a set of choices. The [envelope](compare14.py) minimizes
the endpoints separately, so two bounds or quantities can come from
different layouts. Use individual drawings for an actual design.

| Quantity | vs Astra | vs R13 | vs strict human | vs eligible human as saved |
| --- | --- | --- | --- | --- |
| Copper loss | 10 / 2 / 2 / 4 / 6 | 12 / 3 / 2 / 6 / 1 | 3 / 0 / 0 / 6 / 15 | 9 / 6 / 0 / 6 / 3 |
| Maximum drop | 8 / 1 / 5 / 4 / 6 | 7 / 6 / 4 / 6 / 1 | 3 / 0 / 0 / 6 / 15 | 11 / 2 / 2 / 6 / 3 |
| Current concentration | 5 / 2 / 7 / 4 / 6 | 9 / 3 / 5 / 6 / 1 | 3 / 0 / 0 / 6 / 15 | 9 / 6 / 0 / 6 / 3 |
| Loop inductance | 4 / 5 / 5 / 4 / 6 | 5 / 5 / 7 / 6 / 1 | 3 / 0 / 0 / 6 / 15 | 14 / 1 / 0 / 6 / 3 |
| Magnetic transfer | 7 / 5 / 2 / 4 / 6 | 5 / 10 / 2 / 6 / 1 | 3 / 0 / 0 / 6 / 15 | 9 / 6 / 0 / 6 / 3 |
| Shared return | 5 / 6 / 3 / 4 / 6 | 2 / 10 / 5 / 6 / 1 | 3 / 0 / 0 / 6 / 15 | 14 / 1 / 0 / 6 / 3 |
| Sense error | 4 / 4 / 6 / 4 / 6 | 6 / 7 / 4 / 6 / 1 | 3 / 0 / 0 / 6 / 15 | 8 / 6 / 1 / 6 / 3 |
| Receiver coupling | 6 / 2 / 6 / 4 / 6 | 7 / 6 / 4 / 6 / 1 | 4 / 2 / 0 / 3 / 15 | 15 / 3 / 0 / 3 / 3 |
| Exterior charge | 8 / 3 / 3 / 4 / 6 | 4 / 11 / 2 / 6 / 1 | 6 / 0 / 0 / 3 / 15 | 14 / 4 / 0 / 3 / 3 |
| Board rise | 2 / 1 / 4 / 11 / 6 | 1 / 3 / 5 / 14 / 1 | 0 / 0 / 0 / 9 / 15 | 6 / 0 / 0 / 15 / 3 |

Loss, maximum drop and sense error need the PEEC result and four
finite-volume configurations on matched grids. Loop and induced voltage
terms need the matched conductor calculation. The field, thermal and
electrostatic panel assessments have different physical support.
No method wins by losing a numerical measurement. Read the [assumptions
and limitations](INSIGHTS.md) before interpreting transfer or thermal
values. This comparison has no measured EMI, stability margin, device
efficiency or junction temperature.

An independent [shared-return diagnostic](SHARED-RETURN.md) completed
215 of 261 submitted file measurements. After removing repeated editor
geometry, PEEC and the independent method agreed on 229 separated
comparisons and opposed on two. Both were edits of the same Scan layout.
370 of the 657 comparisons lacked common support. Most tests used
different pitches across the two methods. The sign of the small
Scan change remains unresolved.

R14 lowered copper loss relative to R13 on all three starts of Lights,
Rails and Sockets. On Lights, R13 had lower magnetic transfer every time.
The [single-drawing test](joint14.py) requires one physical layout to
beat **every** eligible competitor on both named quantities. R14 won on
loss and magnetic transfer together on five starts against Astra, with
zero reverse wins, and three against R13 with two reverse wins. Loss
and drive inductance gave 4–2 and 4–1. Loss and receiver coupling gave
4–0 and 5–0. Each tally leaves the other starts unresolved, split across
drawings or without sufficient eligibility or numerical support.

## Why human comparisons need controls

All eight originals were native-clean as saved. Only Sockets, Rails
and Register passed the complete primary policy. Four additional
mechanically eligible originals have a changed refill. The Chime human
layout failed the [independent mechanical check](contact-audit.md).
The as-saved column includes strict originals. Do not add those results
together. **Only Sockets has a matched strict human primary loss
comparison.** Its three favorable directions are comparisons with the
same reference. The [additional checks](grade.md) cannot replace an
unavailable primary measurement.

A [separate matched-grid check](human/notes.md) found that all 16
eligible generated Rails layouts beat the human on loss, drive
inductance and board rise. All 16 increased shared resistance and
12 increased magnetic coupling. On Register four distinct layouts had
matched field and thermal support. The other three had finite-volume
evidence only for loss, drop and DC sensing. Each of these seven
improved those three quantities. Both original human boards lacked
the host's default ground pour. These are comparisons with one
published layout per circuit under separate numerical assumptions.

The [unchanged human placement control](run-host.md) yielded 21/24
when rerouted by the host. Chime failed all three starts. Just filling
the common ground region without changing the original human traces
or placements reduced median PEEC loss for Sockets from 3.125 to
1.973 mW and for Register from 356 to 220 µW in the separate control.
That part of the benefit comes from host copper policy.

## Drawings worth inspecting

* **Sockets 12721.** The R14 revision used 373–376 µW of copper loss.
  The R13 revision used 404–406 µW, the Astra revision 1,038–1,041 µW
  and the original 3,109–3,141 µW. Astra had a lower drive inductance
  (26.5 versus 35.0 nH). R13 had less electric coupling to the named
  receiver (60–61 versus 150–151 fF).
* **Lights 58309.** The as-saved human layout had the lowest loss
  (171 µW) and much lower current concentration (about 3 versus
  10.5 A/mm²). R14 used 192 µW and had lower drive-loop inductance
  (3.3–3.6 versus 21.2–21.3 nH). The R14 revision spent 497–501 µW
  and lowered magnetic coupling to the probe. Keep both alternatives.
* **Rails 38867.** R14 reduced copper loss to 1.941–1.942 mW versus
  2.378–2.383 mW for R13 and 2.419–2.433 mW for Astra on the illustrated
  choices. R13 had lower drive inductance. Astra ran cooler on the
  assumed board-heating case.
* **Chime 58309.** A [separate two-grid check](chime_assess.md)
  supports the lower loss of the shared assisted drawing against the
  Astra route. The switching-loop magnetic pickup favors Astra by a
  wide margin. Both assisted methods supplied the same copper.
  This diagnostic supplies no primary grade. At 12721, adding an
  intermediate grid removed apparent separations in drive inductance
  and sense error.

Across the 24 primary starts the [loss leader test](leaders14.py)
found eight R14-only leaders, two R13, one Astra and one shared. Two
cases had no separated winner, two had one eligible option, and eight
lacked support. Counting the original copper as saved where eligible,
the two human layouts on Lights and Scan led all three starts each.
That comparison found four R14, two R13, one Astra and six human
leaders, plus two undecided, one unopposed and eight unsupported.

The nine-axis primary referee classified 41 distinct
generated layouts, retaining 38 and rejecting three as dominated.
**43 of the 84 were unclassified.** A survivor can reflect uncertainty.
The [expanded objectives](PARETO-CHECK.md) test whether those rejections
would still be justified with electrostatic effects included. All
three placements and all nine routed edits that would have been
discarded had at least one separated electric-field advantage in
each comparison against a dominating layout. The offline client
retained every supported alternative on fully comparable menus. It
also removed none. We have evidence for preservation and no evidence
for narrowing those choices automatically.

## What the copper edits added

A [separate follow-up](POST-EDIT.md) compared the same 27 submitted
drafts to the originals with each of two policies. There was no edit
on one draft. The default operation reduced copper loss on 20 of 26
drafts, with six lacking matched measurements. On four Lights and
two Scan drafts, it changed a higher loss than the original as saved
to a lower one. All six original comparisons are conditional on a
changed refill. R13 provided the same operation. The portable readback
identified a minimum on 16 drafts, of which 13 had a confirmed
decrease and three lacked reference measurements.

The Lights 12721 edit of the first R14 drawing lowered loss from
357 µW to about 55 µW with the default and 30 µW with the forecast.
Clamped receiver coupling rose from about 41 to 127 and 376 fF.
Increasing copper therefore needs a new field check, even if DRC and
current distribution improve.

## Practical use

When a valid route is the only goal, replaying a retry only after a
native failure retained 24/24 for R14 with 26 model calls and a mean
224.4 seconds, versus 48 calls and 439.5 seconds with a second option
every time. That shortcut would have missed five unique second-drawing
survivors, and a clean native report alone cannot check mechanical
constraints. For physical optimization keep both drawings and compare
the [author's own alternatives](OWNER.md). A user can choose a tradeoff
without accepting a built-in score.

On [the author's own layouts](PICKED.md) the 0.12.7 readback identified
eight of ten available R14 loss victories over Astra and ten of twelve
over R13. Taking the earliest eligible layout gave two and one.
It identified only one of four available drive-inductance victories
over Astra. Ask for distinct layouts with lower loop or receiver
coupling when those quantities matter. [Explicit device heat](REVIEW-HEAT.md)
is necessary for a thermal choice. With the heat inputs specified,
0.12.8 produced 38 of 44 replies, up from 35. The three extra replies lack
matched primary temperature measurements. Ten primary directions were
confirmed, zero opposite and three missed. The remainder were unconfirmed,
unresolved or held.

On [identical routed comparisons](PAIRED-REVIEW.md) the newer screening
client took 5,361 versus 8,802 seconds total. Its peak memory grew
from 752 to 763 MiB. In the matched [repeat experiment](run-feedback.md)
both prompt variants gave 29 qualifying revisions out of 32. The
[software fitter](CONTRIBUTIONS.md) supplied a much larger gain in
the first pass with fixed model output. This supports spending model
effort on distinct floorplans, physical intent and missing operating
data while reserving clearance, escape, copper and numerical checks
for the software.

See [the five changes](INSIGHTS.md), [costs and ablations](CONTRIBUTIONS.md),
[offline build](RELEASE.md) and [saved report checks](SAVED-MENUS.md).
The frozen placement intervention used its enrolled build. Later readback,
physics diagnostics and usability improvements on these same layouts get
no fresh-model or prospective route credit.

## Next experiment

Test whether the model can request a **physically different** layout
when shown where the drive current returns and which receiver it
couples to. Use new circuits and repeat the same first placement and
routing control. Compare keeping the initial route, automatic copper
editing alone, model relocation alone, and relocation followed by
editing. Recheck every routed result, including unchanged parents and
failed attempts. Give each method equal opportunities and show the
result at matching time and model-token budgets as well.

The strongest reason is Chime. The lower-loss placement can inject
much more voltage at an actual probe. Clip and Lights show that extra
copper can shift the electric field in the opposite direction to the
loss improvement. Report how often a **single** layout improves both
loss and coupling, how often each axis trades against the other and
how often the reviewer can identify that difference from its own
drawings. Keep the tradeoff explicit for the author. No single pickup
or loss target applies to all circuits.
