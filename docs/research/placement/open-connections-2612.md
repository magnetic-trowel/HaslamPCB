<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Open connections seen from the placement (2026-12-25)

Scope: stored-data tests on `starts-16`: can the placement tell which connection stays open after routing, and are opens tied to pin order; and how much via room small legal moves give. Not here: causes of opens by board, stopping rules between starts -> [joint loop](../joint/haslam-joint-loop.md); the earlier attempts -> [dead-ends-2611 §§ 4, 5](../dead-ends-2611.md#4-learned-placement-level-failure-model).
Keys: open connections, unrouted, predictor, via spots, escape cut, pin order, bus inversion, pin swap, starts-16, choosing a start, place n route m, open_links, via room, via-spot polish

**Status:** finding *which* connection opens: works, held out. Choosing a start by it: not shown better than the stored signals, so the preset kill line fires and no mechanism was built. Pin order: passes its preset rule, but its control shows no effect; undecided. Via-spot polish, offline: small legal moves give room to 28 % of the connections that lack it, its preset rule passes; what it does to opens is not measured. **Data:** 102 boards (102 repositories) × 16 starts, 1,626 placements, main bccc0bda, no new routing. **Code:** `tools/research/diagnostics/open_links_extract.py`, `open_links.py`, `open_links_density.py`, `via_room*.py`; branch `housekeep/open-connection-predictor`.

## Method of the open-connection tests

- Connection: a minimum-spanning-tree link over a net's pads at the placement. Open: its two pads end in different pieces of the net's finished copper. Pads of nets with a zone are labelled by the stored diagnosis and kept apart.
- 133,186 connections, 4,322 open. The reconstructed count equals KiCad's in 1,611 of 1,626 starts (4,647 of 4,706 opens). Missing 59: 37 in one start with two parts off the board, 20 on one board and 2 on another (cause not found).
- Score: AUC within a board (chance that an open connection ranks above a closed one), mean over the 37 boards with ≥ 5 open. All scores held out, 10 folds by repository. Intervals: 95 %, repositories resampled.
- "Same connection": the AUC between starts where one connection is open and starts where it is closed. Net, part and pitch cannot help there; only the placement can.
- Kill lines were written before the results. Added after the first look: the paired intervals of the CPU replay, the row "length + via spots" for ranking starts, the stratum "same connection × length".

## Which connection stays open

| Predictor | AUC within a board | minus length | same connection |
|---|---|---|---|
| length alone | 0.663 [0.610, 0.712] | | 0.552 [0.518, 0.590] |
| length, crossings, channel (what the placer prices) | 0.690 [0.641, 0.737] | +0.028 [0.000, 0.057] | 0.588 [0.553, 0.624] |
| via spots alone | 0.786 [0.737, 0.831] | +0.124 [0.050, 0.200] | 0.672 [0.630, 0.718] |
| length + via spots | 0.816 [0.772, 0.854] | +0.153 [0.090, 0.218] | 0.686 [0.644, 0.735] |
| length + escape cut | 0.804 [0.757, 0.846] | +0.141 [0.075, 0.208] | 0.679 [0.636, 0.727] |
| all 23 features | 0.841 [0.790, 0.882] | +0.178 [0.110, 0.245] | 0.701 [0.656, 0.749] |

- **Room at the pads carries it.** Via spots: of 48 positions round a pad (16 directions, 3 distances), those where the board's own via and clearance fit; the worse of the two ends counts, a through-hole pad counts as 48. Escape cut: nets that must leave a circle round the pad over the tracks that fit through its free arc. The two are nearly interchangeable: leaving either out costs about 0.01.

| Legal via spots at the worse end | 0 | 1-3 | 4-7 | 8-15 | 16-31 | 32-47 | 48 |
|---|---|---|---|---|---|---|---|
| connections | 1,562 | 4,627 | 8,566 | 23,034 | 39,828 | 24,918 | 30,651 |
| open | 37 % | 28 % | 8.6 % | 5.4 % | 0.9 % | 0.3 % | 0.06 % |

- Connections with fewer than 4 spots: 4.6 % of all, 43 % of the open ones (pooled over boards, so the hard boards weigh most).
- Leaving out any other single group (pin pitch, net degree, density, demand over space, straight-line cover, pin order, crossings) costs 0.006 or less.
- Without the 15 boards with known geometry faults or rules tighter than their own design: all 0.862, length 0.694, difference +0.169 [0.087, 0.246] (23 boards).
- **Not local crowding:** the same connection over starts, < 4 spots against ≥ 4, Mantel-Haenszel odds ratio of open: 3.30 [2.68, 4.61]; at equal density (pad copper within 2 mm, board deciles) 3.13 [2.46, 4.44]; at equal density and length 2.72 [2.10, 3.86]. The reverse, density above the board's median at equal spots: 1.48 [0.96, 2.37].
- Limit: still association; only density, length and the gap to other parts were held equal.

## Choosing a start by predicted opens

Pair accuracy on completion within a board (51 boards, chance 0.5), starts ranked by summed predicted risk:

| Ranking | Accuracy | minus stored signals |
|---|---|---|
| 36 stored placement signals combined, same folds | 0.606 [0.557, 0.657] | |
| all features, connections (the planned test) | 0.629 [0.576, 0.680] | +0.023 [−0.033, 0.076] |
| all features, with pads of zone nets | 0.644 [0.591, 0.696] | +0.038 [−0.026, 0.094] |
| length + via spots, with pads of zone nets | 0.641 [0.593, 0.688] | +0.035 [−0.021, 0.090] |
| length alone | 0.533 [0.479, 0.589] | −0.073 [−0.140, −0.013] |

- **Kill line fired:** the gain over the stored signals (61 %) is not shown; every interval contains 0.
- Replay at equal CPU, against routing every start (inherited input errors not counted): place 4, route 2 costs 2.59 starts; clean +0.009 [−0.001, 0.020], opens −0.129 [−0.240, −0.044] per board from about 2.3. Place 8, route 3 (4.48 starts): clean +0.008 [−0.009, 0.024], opens −0.141 [−0.294, −0.029]. No clean gain is shown in any of 8 combinations; opens fall about 6 %, uncorrected for the 8 looks.
- Why a good per-connection score buys so little: most of it separates hard connections from easy ones, which every start shares.

## Pin order and open connections

Inverted: the order of a connection against another one of the same two parts differs between the two ends. Mantel-Haenszel odds ratio (OR) of open; "explains" = share of all opens that would go if the ratio were causal.

| Exposure | Compared within | OR | Explains |
|---|---|---|---|
| inverted | board × length (the planned test) | 1.40 [1.08, 1.84] | 9.1 % [2.3, 14.3] |
| inverted | + number of connections between the two parts | 1.24 [0.98, 1.66] | 6.2 % [−0.6, 12.5] |
| inverted | same connection (the planned control) | 1.07 [0.86, 1.38] | 2.2 % [−5.3, 8.6] |
| lines cross within the pair | same connection | 1.22 [0.96, 1.58] | 5.0 % [−1.3, 10.3] |
| crosses connections of other parts | same connection × length | 1.54 [1.28, 1.93] | 20.6 % [12.8, 28.2] |

- **The preset rule is passed** (interval above 1; 31 % of all opens are inverted), **the control is not:** when starts turn the same connection from ordered to inverted, it does not open measurably more often. Inversion mostly marks part pairs with many connections. An effect of up to about 9 % of the opens is not excluded.
- Crossings with other parts' connections do matter for the same connection. The placer already prices crossings.

## What a mechanism would look like

Neither is built into the placer; both are the smallest form.

1. **Via-spot polish** (from the connection result): after legalization, move parts a little where a connection's end has no room for a via. No weight: a count, and legality from the board's own via and clearance. Offline step run: next section.
2. **Pin swap** (from the pin-order result). Swap pins inside the known swap groups of inverted part pairs, on a fixed placement, and route both. ~18 CPU-h for 20 boards × 4 placements × 2 arms (routing 0.115 CPU-h per start). Ceiling: the 9.1 % above times the share of pairs that may be swapped (34 % of opens sat on a bus with a swappable end, 15 % by strict classes, [dead-ends-2611 § 5](../dead-ends-2611.md#5-pin-and-gate-swaps-as-a-search-variable)). Not worth its cost on this evidence.

## Via-spot polish, offline

How many connections with fewer than 4 legal via spots at the worse end can small legal moves give 4 more, and at what cost? Starts 0 and 1 of the 52 boards that have such connections, main fce4f3725's placer code, nothing routed, 0.16 CPU-h.

- Move: one part near the end, a shift up to via + 2 clearances or a quarter turn, at most 3 moves an end. Locked and mechanical parts, panel connectors and parts at one pose in every start stay.
- Refused: any exact-check finding, more silk conflicts, a broken protection order, a worse zone cost, more ratsnest crossings, another end left below 4, a physics term worse than the evaluator can tell apart (90th percentile of its change under transformations that keep the physics: decoupling and commutation loops 1.8 %, ESD chains 0.1 %, all others none).
- Differs from what failed before: [escape bands](escape-keepouts.md) reserve surface strips round ball grids and fine-pitch rings during the anneal and look for no via; [untangle](placement-routability-2611.md) lowers crossings by swaps and half turns.

| Rule, written before the results | Result | |
|---|---|---|
| on ≥ 1/3 of the boards with ≥ 3 such connections, ≥ 1/3 of them gain | 18 of 35 boards (51 %) | pass |
| odds ratio at equal density above 1 | 3.13 [2.46, 4.44] | pass |
| ≤ half of the gained on escape-band packages | 61 of 189 (32 %) | pass |

| | gained | of the open ones | boards passing | weighted length, changed placements |
|---|---|---|---|---|
| as planned | 189 of 679 (28 %) | 31 of 207 (15 %) | 18 of 35 | median +0.09 %, p90 +1.6 %, max +4.2 % |
| no connection's move may add length | 85 (13 %) | 14 | 11 of 35 | 0 |
| twice the reach | 190 (28 %) | 42 | 19 of 35 | median +0.19 %, p90 +2.2 %, max +9.8 % |

- Cost, as planned: 187 moves of 151 parts on 57 of 95 placements, median shift 0.60 mm; exact findings 0, physics terms worse 0, crossings 1,975 → 1,969. Without added length the board share is 31 %, just under the rule's third: the gain is mostly paid in length.
- No gain on 490: 203 are limited by the part's own pads, 65 by parts that stay, 222 by movable neighbours that no single accepted move clears.
- **The hard ones resist:** connections that ended open gain in 15 %, closed ones in 33 % (158 of 472).
- **Ceiling:** the 31 are 5.5 % of the 559 opens in these starts, on 8 boards; expected fall 3.6 % of the opens if the odds ratio is causal.
- **Routed test not run.** 48 boards × 4 starts × 2 arms (~67 CPU-h) would see an expected fall of 0.69 standard errors, about 10 % power. The 8 boards × 16 starts (~45 CPU-h) reach 2.6, about 75 %, but speak only for boards picked on stored outcomes. The pass has no hook in the placer yet.
- Not judged: 9 placements on 5 boards (95 of 774 connections) where the exact check, strict and level C, finds errors in the stored placement; if none of them could gain, the board share is 18 of 39.
- The spot count differs from the stored one on 146 of 7,923 connections, almost all on 4 boards (stacked pads of one pin; exact ties, one spot); without those boards 15 of 32 pass.

## Reproduction

```
open_links_extract.py BOARD out                      # ~30 s a board, one core; needs the starts-16 records
open_links.py out SIGNALS CORPUS/boards --errors E   # SIGNALS: output of starts-16/signals.py; E: errors per start without the input's own
```
```
open_links_density.py out CORPUS/boards              # opens against via spots at equal density
via_room.py BOARD out room [--strict-length] [--lane 2]; via_room_read.py room   # ~10 s a start
via_room_power.py out room
```
Net-class rules came from the corpus project file, not the task's copy (not compared).
