<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# What to offer on an already routed board

**Start a deterministic trial on a separate copy even when the author has
an idea.** Compare the saved original and both offers. Use the model for
design intent and for challenging assumptions after the measurements.
The hypothesis that a fresh reviewer with more advice will reliably make
better edits failed on copper loss.

See the [frozen experiment](REGISTRY.md), [native and cost tables](NATIVE.md),
[paired measurements](editor.csv), [observed frontier](front-editor.csv)
and [distinct axis leaders](front-editor.leaders.csv).
These are 18 shared inputs selected from the blank-placement study.
The four arms inherit the same two holds. The routing of each input
predates the editor. There are no additional independent circuits here.

## Independent reference results

Each menu includes the submitted input. Compare the selected revision
against its own input, including every unchanged option and every failure.
The following table uses the original common `all` supports. Loss direction
requires agreement and separation on each participating model, with both
PEEC and finite-volume evidence. A sole thermal failure leaves electrical
evidence usable for the individual probe. It does not qualify the board
for primary dominance.

| Selected method | Less copper loss | More | Overlap | Identical | Held | Missing | Complete distinct comparisons |
|---|---:|---:|---:|---:|---:|---:|---:|
| Plain second author | 4 | 0 | 0 | 10 | 2 | 2 | 2 |
| Deterministic | 6 | 0 | 1 | 8 | 2 | 1 | 3 |
| Guided second author | 3 | 0 | 1 | 10 | 2 | 2 | 2 |
| Author and staged projection | 4 | 0 | 0 | 10 | 2 | 2 | 3 |

In a separate [contact and thermal sensitivity](referee/SUPPLEMENTS.md),
both sides received the same additional treatment on affected circuits.
The registered outcomes above stay fixed. The next table uses the extended
contact sweep for loss and a separate split-cell check for steady rise.
Input comparisons use `all`. Direct comparisons with the plain second
author use `nominated`. Each triple counts lower / higher / overlapping.
Each row also has the indicated identical inputs and two holds. No
winner is inferred from an overlap.

| Selected method | Compared with | Loss | Drop | Temperature rise | Identical |
|---|---|---:|---:|---:|---:|
| Plain second author | Input | 6 / 0 / 0 | 4 / 0 / 2 | 4 / 0 / 2 | 10 |
| Deterministic | Input | 7 / 0 / 1 | 6 / 0 / 2 | 6 / 0 / 2 | 8 |
| Guided second author | Input | 5 / 0 / 1 | 3 / 0 / 3 | 4 / 0 / 2 | 10 |
| Author and projection | Input | 6 / 0 / 0 | 4 / 0 / 2 | 5 / 0 / 1 | 10 |
| Deterministic | Plain second author | 5 / 3 / 1 | 5 / 2 / 2 | 5 / 1 / 3 | 7 |
| Guided second author | Plain second author | 0 / 4 / 2 | 0 / 2 / 4 | 0 / 0 / 6 | 10 |
| Author and projection | Plain second author | 1 / 4 / 0 | 1 / 1 / 3 | 1 / 1 / 3 | 11 |

This is a legitimate niche for deterministic copper editing, without a
claim of general superiority. The plain reviewer and the tool each won
some loss comparisons. Paying for added instructions had no demonstrated
loss advantage over the plain reviewer.

## Why retaining alternatives matters

A second analysis fixes exactly the same set of independently qualified
points when adding objectives. Six of the 18 starts had multiple distinct
eligible designs on the nominal supports, including heat, drive, exterior
and receiver responses and current-density observations. Count an exact
copy once within each start, even when several arms proposed it.

| Compared on the same 27 layouts | Dominance pairs | Conflicting | Unresolved | Surviving layouts |
|---|---:|---:|---:|---:|
| Nine primary axis families | 5 | 38 | 13 | 24 |
| Add clamped receivers, source and exterior | 0 | 52 | 4 | 27 |

The deterministic menu contained five of five strictly separated loss
minima, five of five drop minima, five of five concentration minima,
three of four thermal minima and two of three loop-inductance minima.
Only two of the five loss leaders and one of the three loop leaders
were submitted by that method. These counts concern individual
objectives. A different layout can lead on a different objective. A
point can occur in several menus. The other three methods reached none
of those five loss leaders.

## Three decisions on changed copper

Examples were selected after the grade to make different outcomes visible.
The values below are medians from the shared `all` supports under the
declared loads. Directions use interval separation over like models.

* **High-side switch, 31847.** The automatic submission expanded copper
  coverage from 3,661 to 5,219 mm² summed across layers, retaining two vias.
  PEEC copper loss fell from 331.6 to 75.43 mW and the separate finite-volume
  result fell from 323.6 to 73.16 mW. Peak drop fell from 139.9 to 27.92 mV,
  RMS current concentration from 139 to 53 A/mm² and steady board rise from
  14.27 to 9.31 K. Loop inductance fell from 12.11 to 7.52 nH and mutual
  magnitude from 948 to 126 pH. Loop area increased from 36.3 to 75.6 mm²
  and driven capacitance increased from 1.32 to 1.45 pF on the coverage
  model. The smaller inductance on the larger area is a reason to measure
  both. They cannot serve as interchangeable proxies.
* **Servo controller, 50627.** A different automatic edit cut PEEC copper
  loss from 5.39 to 2.86 mW and loop inductance from 12.42 to 8.99 nH.
  Mutual magnitude rose from 1.17 to 1.29 nH, PWM coupling from 122 to
  132 fF and exterior capacitance from 106 to 125 fF. Current density
  overlapped. The primary heat comparison was unavailable.
* **Latch.** The faster offline handoff warned about the correct competing
  directions. The automatic edit cut PEEC loss from 2.30 to 0.70 mW
  and the finite-volume estimate from 1.87 to 0.55 mW. Coupling to the
  gate rose from 5.88 to 6.39 fF in the coverage model. The alternative
  merits review alongside the input. See the [two-reader trial](PACKAGE.md).

Only model estimates are available. A gate's voltage response depends
on its impedance, clamps and edge waveform. Board rise does not identify
the semiconductor junction temperature. The original drawings may have
other design goals.

## Post-study two-offer replay

The [12:18 decision](LOG.md) responds to the primary results. It is a
known-case experiment. Lock the first author proposal and an independent
automatic proposal, always preserving the original. No new model call,
second author edit, geometry generation or knowledge of the independent
physics grade enters this offer. Two parents failed strict checks. Eight
parents had both distinct offers and eight had only the independent
automatic trial. The latter keep an empty author slot.

| Offered set with input | Clean copies across 18 | Primary /24 | Expanded /27 | Loss /5 | RMS /5 | Loop /3 | Mutual /3 | Heat /4 | Receivers /3 | Exterior /6 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| First author alone | 24 | 7 | 9 | 0 | 0 | 1 | 1 | 0 | 1 | 3 |
| First automatic alone | 32 | 9 | 11 | 5 | 4 | 2 | 2 | 3 | 3 | 4 |
| Two automatic proposals | 47 | 12 | 15 | 5 | 5 | 2 | 2 | 3 | 3 | 4 |
| Plain second author | 34 | 9 | 11 | 0 | 0 | 1 | 1 | 0 | 1 | 3 |
| Guided second author | 36 | 10 | 12 | 0 | 0 | 1 | 1 | 1 | 1 | 3 |
| Author and projection | 38 | 10 | 12 | 0 | 0 | 1 | 1 | 0 | 1 | 4 |
| First author and first automatic | 40 | 13 | 15 | 5 | 4 | 3 | 3 | 3 | 3 | 5 |

The first numeric column counts distinct qualified copies within each
start. Remaining columns use only the six comparable starts and nominal
grid support above. The two frontier columns count **available** points,
not selected winners. Subsequent columns count uniquely separated minima.
The mixed offer restored loop and mutual alternatives. Two automatic
proposals retained a concentration leader the mixed offer missed. Under
the separate `all` support the mixed set reached 16 expanded survivors
and the fully automatic set reached 17. Do not promote one policy as
universally superior on this evidence.

The installed 0.10.12 command remeasured the sixteen usable portfolios.
Twelve returned a screen, four required attention. In actuator and clock
one proposal had unstable coupling polarity. Latch lacked a common
partial inductance result. Pump needed a joined-conductor model. A held
menu stays entirely undecided, including any withheld copy. No valid
screen removed a layout. Preserving these points mainly reflects the
offered set and the difficulty of eliminating candidates on every
objective. It does not demonstrate a better final choice by an LLM.

The 16 calls used 642.5 summed wall seconds, median 34.9 s, 642.1 CPU
seconds and up to 772 MiB RSS. This is the incremental remeasurement
cost with an initial 0.5 mm pitch. It excludes initial model work,
creating and refilling the saved trials, and the independent grade.
A fair new trial must price those too.

## Reproduce and interpret

Use the private inputs from [the comparison instructions](COMPARE.md).
The full numerical export contains individual probe names. Only the
direction summaries and counts are in this repository. A blank CSV
field lacks a measurement. `mixed` indicates directions differing by
named probe, `reversal` disagreement across models, `overlap` unresolved
separation. An identical layout counts once per start. The same
observations appear on multiple scopes, never as independent repeats.

```sh
python effects12.py editor "$work/selection/pins.json" "$panel" "$heat" matched-editor edita editb editc editd edite editf --parents "$work/routed12/parents.json"
python directions12.py matched-editor.json editor.csv
python front12.py editor "$work/selection/pins.json" front-editor "$panel"/edit?/judgments.json --parents "$work/routed12/parents.json"
python mix12.py "$panel" "$env/bin/haslam-review" offers
python mixjudge12.py "$panel" offers replay.json
python plate12.py "$referee" editd highside 31847 parent deterministic highside.png --scope all
```

| Binding | SHA-256 |
|---|---|
| Full paired intervals CSV | `5d39b883f0b64644a50c2404d9cee19ada70fb02d32da05cfc85486fa4af1b8d` |
| Original summary | `2a993cf10d3743035a8a6ac17a644f0329ffab5c00e5e00f9a05b89410059434` |
| Supplemental receipt | `86ada0606372aa190a1709e03fec3ff31a4ea8234c2d0fd5b63d25d6ac8e7dc6` |
| Offer lock | `3a75af4f4baba86707c7fa68388ad5af36eb1b17cb46a0e091afc51e25945496` |
| Remeasurement | `c22b7a8c444da8785f15a61401e2f701922daf1fb6f570763a07e0ff6be4ef3d` |
| Offer coverage | `4237712f15b57a5ab3694d3bd8ee1aaeb6cba2bec7c615c7363b3319e14c841f` |

## What changed when we halved the starting pitch?

The four initial holds received one additional paired measurement each.
Every original hold remains visible. On Clock the finer pair no longer
reversed coupling polarity. Latch now had two usable inductance samples.
Both kept all three copies. Neither finding clears the original
discrepancy without considering both pairs. Actuator exhausted distinct
ground meshes and Pump still had a joined-conductor hold. Further global
refinement cannot model the jumper. These were development reruns with
unchanged inputs, charge tests and reviewer.

The four runs took 189.1 seconds in series and 189.0 CPU seconds. Largest
individual RSS was 729 MiB under a 2 GiB process address limit. All four
returned a valid measurement or a reason for withholding one.

```sh
python recheck12.py "$env/bin/haslam-review" offers finer 2048
```

The plan SHA-256 was
`5e96e88012ccae54f490aaa3cda16da9fa61aff5e8d578507be9e7355536400f`.
The result SHA-256 was
`6be4b3668290184d8e3d1ad228540f2beffee592c576da970c14b70506943ffb`.

## What else did the thermal offers change?

An independent [changed-net calculation](referee/changed12.py) checked
the heat-spreading variants against their own inputs, including conductors
other than the originally nominated aggressor. This diagnostic concerns
offers. They did not all reach the editor's submission. There were 18
variants off the original, 13 off the guided review and 10 off the plain
review. Eleven had no submitted change, two were withheld and one had a
partial result due to a matrix sign check. The 27 complete comparisons
span 12 distinct starts. These are repeated measurements on related
geometry, separate from the frontier set above.

| Unit potential test | Higher | Lower | Overlap | Comparisons with at least one increase |
|---|---:|---:|---:|---:|
| Changed net to receiver | 17 | 0 | 23 | 15/27 |
| Changed net to surroundings | 24 | 1 | 3 | 24/27 |
| Changed net self capacitance | 17 | 0 | 11 | 17/27 |

Counts in the middle columns are individual probes. One variant raised
one exterior coupling and lowered another. The direction requires
separation across the matching numerical models. Preserve the original
when a thermal edit changes pickup and the drive is unknown. A large
ground patch can act as a shield or provide a return. Its unit-voltage
response is evidence to check the actual reference voltage and return
path, not a prediction of increased emissions.
