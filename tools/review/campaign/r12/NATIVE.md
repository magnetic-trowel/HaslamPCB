<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Which help gets a PCB through independent layout checks?

The strongest evidence favors fitting the author's first sketch. On the
same 40 starts, 24 fitted first placements passed independently against
15 literal first placements. On the same 14 freehand starts, 4 fitted
first drawings passed against 2 literal first drawings. Allowing retries
shrank both final leads to **one start**. This is insufficient evidence
of a consistent win or of an advantage increasing with board complexity.

See the [registration](REGISTRY.md), [arm definitions](COMPARE.md),
[27 inputs](panel.csv), [decision log](LOG.md), [every scheduled
decision](gates.csv) and [independent policy](referee/POLICY.md). The
inference unit is the circuit. The 20 placement cases exclude 108
previous campaign entries. The 7 additional drawing cases exclude all
128. This guards against reuse of our own cases. No model training
history is available. None of the performance replays below was eligible
to change these decisions.

## Two opportunities to place a blank board

Astra 6.3 drew the initial placement for both model arms. All arms used
the same downstream router, two passes, a 210 s routing allowance per
opportunity, project rules and sidecars. Layout generation could time
out before routing. A missing or withheld proposal counts against yield.
The order below separates construction, fitting, measured iteration and
selection. The last three columns are strict submissions out of all
scheduled starts at each complexity, grouped by movable parts.

| Method | Any strict option /40 | Submitted /40 | Strict /40 | 6–14 /12 | 18–25 /12 | 28–88 /16 |
|---|---:|---:|---:|---:|---:|---:|
| Literal + native retry | 22 | 26 | 22 | 11 | 5 | 6 |
| Same drawings, measured selection | 22 | 24 | 20 | 11 | 4 | 5 |
| Construction without model | 17 | 14 | 12 | 8 | 0 | 4 |
| Fit + pin seating | 26 | 24 | 22 | 12 | 2 | 8 |
| R11 | 26 | 24 | 22 | 12 | 3 | 7 |
| R12 | 27 | 25 | 23 | 12 | 4 | 7 |

Of 40 R12/literal pairs, 19 passed in both and 14 in neither. The four
R12 gains were actuator 31847, debug 50627, hall 31847 and hbridge 50627.
The three losses were actuator 50627, filter 50627 and pump 31847. The
actuator reverses across seeds. Aggregating repeats gives three improved,
two regressed and fifteen tied circuits, two-sided exact sign p = 1.
R12 adds servo 50627 to R11 with no new gate loss. An available menu
overstates what a user can take home. The selector withheld both starts
of filter and pump. Filter hit the same thermal grid twice. The other
case has an intentional jumper. The thermal and bridge diagnostics in
0.10.7 are post-study work.

**Every placement trial.** 320 scheduled slots yielded 258 saved attempts
(234 distinct native jobs). Other slots had 34 placement DRC failures,
12 timeouts, 12 missing candidates and 4 unavailable reservations. Of
the 258, 95 had opens and 3 had native errors, with overlap. There were
162 clean saved attempts and 146 passed all gates. Fourteen had physical
holds. No nomination had a saved open or native error. No method reached
a clean result on the 81- or 88-movable-part circuit. The largest is a
103-footprint, 388-terminal board. More effort is needed on routing
closure even with fast placement.

## Four opportunities to draw all copper

Here the author also draws traces, vias and optional polygons. The first
model response is shared, followed by three retries per arm. The assistant
can fit and steer authored geometry. No automatic completion is available.

| Method | Any strict /14 | Submitted /14 | Strict /14 | 2–11 /6 | 18–19 /4 | 30–51 /4 |
|---|---:|---:|---:|---:|---:|---:|
| Native feedback | 9 | 14 | 9 | 4 | 2 | 3 |
| Assisted, native-only ballot | 10 | 13 | 8 | 4 | 2 | 2 |
| Assisted, measured ballot | 10 | 13 | 10 | 6 | 2 | 2 |

The assisted branch had 4 invalid and 11 DRC-failing attempts in 56.
Native feedback had 3 invalid and 19 DRC failures. None of the 105
compiled drawings had opens. There were 29 strict assisted attempts
versus 21 native. By start, 8 passed both, 3 neither. Both gains were
thermometer (changed copper on native refill). The loss was radio 8087
(no eligible assisted result). The circuit sign test is one up, one
down and five tied, p = 1. The same assisted menu lost two strict
submissions with a native-only ballot. This selector effect had the
opposite sign on the literal placement menu. Both samples are small.

## Editing a shared routed input

The first eligible parent was frozen for 18 of the 20 placement boards,
with two proposals per method. This is a conditional intervention on
the same exact saved input. It adds zero independent circuits.

| Editor | Input retained | Revision chosen | Strict revision | Strict including input |
|---|---:|---:|---:|---:|
| Plain fresh reviewer | 12 | 6 | 6 | 16 |
| Deterministic | 9 | 9 | 8 | 16 |
| Guided fresh reviewer | 12 | 6 | 6 | 16 |
| One model and staged projection | 12 | 6 | 6 | 16 |

Every method inherits the same two failures, a component-identity hold
on codec and an overlap on transceiver. Every chosen layout has zero
native errors and opens. A clean revision needs separate physical
evidence to count as an improvement. Input holds never count as gains.

## What these checks do and do not cover

The frozen examiner tests identity, rule files, connectivity, physical
2D feasibility, native KiCad 10.0.9 on the submitted board and on a
refilled copy, and stability of copper. Holds can overlap. In the CSV
a missing slot has blank indicators. `submitted` concerns native errors
and opens before refill. `physical_hold` concerns 2D geometry. `issue`
flags diagnostic findings, including part identity. `strict` requires
all primary checks. No enclosure, electrical safety, component performance,
assembly release or EMC qualification follows.

All 27 original published boards passed the native error/open check on
their saved copper. Refilling changed 19 of the 20 placement references
and 6 of the 7 drawing references. Only one reference per panel passed
the entire repeatability test. Five placement and one drawing reference
have physical holds. Use electrically qualified as-saved human copper
separately. These outcomes cannot establish human inferiority.

Two follow-up checks also matter. Where the writer dropped nonexistent
inner layers from pad lists, rechecking pad membership only on installed
layers reconciled both codec submissions from R12 and R11, and one
unaided submission. The stricter original holds stand. Repeated artwork
was retained. The hbridge heatsink courtyard exceeds the laminate and
needs mechanical confirmation. Unclosed fabrication marks and silk-only
features leave access uncertain even on some gate passes.

## What the user pays

| Arm | Gross tokens | Cached input | Generated | Model s | Serial s | Median s/start | Peak MiB |
|---|---:|---:|---:|---:|---:|---:|---:|
| Placement, unaided | 2,269,771 | 679,168 | 116,492 | 3,350 | 14,584 | 360 | 665 |
| Placement, same drawings reranked | 2,240,076 | 724,224 | 121,052 | 3,441 | 16,244 | 398 | 714 |
| Placement, no model | 0 | 0 | 0 | 0 | 19,392 | 474 | 677 |
| Placement, fitted plus seating | 981,443 | 259,072 | 78,708 | 2,036 | 20,372 | 543 | 1,082 |
| Placement, R11 | 2,290,186 | 702,080 | 140,462 | 3,839 | 23,550 | 571 | 1,082 |
| Placement, R12 | 2,290,186 | 702,080 | 140,462 | 3,839 | 24,225 | 634 | 1,082 |
| Freehand, native feedback | 2,021,540 | 486,144 | 263,119 | 5,928 | 7,040 | 498 | 264 |
| Freehand, assisted then blind vote | 2,152,614 | 536,576 | 274,835 | 6,201 | 9,871 | 706 | 770 |
| Freehand, assisted | 2,197,125 | 531,072 | 274,663 | 6,200 | 9,870 | 705 | 770 |
| Edits, control | 926,176 | 272,000 | 41,857 | 1,203 | 3,354 | 148 | unknown |
| Edits, deterministic | 0 | 0 | 0 | 0 | 3,727 | 182 | unknown |
| Edits, guided reviewer | 949,481 | 251,648 | 42,706 | 1,222 | 4,400 | 188 | unknown |
| Edits, projection | 459,648 | 120,192 | 24,103 | 655 | 4,318 | 199 | unknown |

Gross includes cache hits. Generated includes reasoning. Costs per arm
include the shared first call and applicable reused work as if run
independently. Each edit arm starts at the common parent. Its earlier
generation is already covered by the placement experiment. Serial time
adds request and local work per opportunity, excluding independent
verification. Concurrent requests and workers overlap. For example, the
freehand driver measured 2,477 s elapsed local work, 3,353 CPU s and
4,781 summed local stage seconds. The model servers' peak memory,
combined host peak, complete end-to-end campaign wall time, original
human labor and edit arm peaks are unavailable. One placement model
response was invalid. The editor recorded one invalid plain review.
An oversized process argument in the first edit group required a
file-based transport retry with identical request bytes.

| Unique work | Sessions | Gross tokens | Cached input | Generated | Model s |
|---|---:|---:|---:|---:|---:|
| Placement | 152 | 3,578,514 | 1,122,176 | 178,246 | 5,153 |
| Direct drawing | 136 | 4,292,528 | 1,011,840 | 434,124 | 10,046 |
| Routed revisions | 54 | 1,416,009 | 403,456 | 60,460 | 1,770 |
| Total | 342 | 9,287,051 | 2,537,472 | 672,830 | 16,969 |

The log covers research design sessions on the frozen panels. It excludes developer chats and other development runs.
One way to economize is to buy the fitted first attempt and pin seating,
then decide whether another call is justified. That arm cost 57% fewer
tokens than R12 and passed 22 instead of 23 times. It did not have a
time advantage over the literal control. Its physical tradeoffs need
inspection before substitution.

## Reproduce

Use the private ledgers and independent native receipts from the
[paired experiments](COMPARE.md). The 458 native jobs include aliases
deduplicated within and between studies. The registrar checks receipt and manifest
digests, verifies saved-attempt conservation and keeps all absent starts.

```sh
python account12.py "$work" "$pen" "$editor" "$referee" account.json
python decisions12.py account.json "$work/selection/pins.json" "$work/direct/fixtures/pins.json" "$work/routed12/parents.json" gates.csv
```

* Native receipt map SHA-256 `25fe5533f913634f691eb71cac262124c4f229f471fc5631589c77b060559d82`
* Accounting SHA-256 `d415cb39b58980de7f80619445c8a10cb7c52f33eebc1f98b70e51aea0ff42b4`
* Decision CSV SHA-256 `ea5e4680da32327fa25792c54fbd464d4c5a2369c717980d88707b11b0d12661`
