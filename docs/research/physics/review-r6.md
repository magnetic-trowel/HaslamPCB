# R6 paired layout experiment

## Editor contract

The offline wheel accepts a saved board and a separate JSON placement request
via `--plan moves.json`. For example, a local bypass group can use

```json
{"move":["C1","U1"],"drive":[["VCC","C1.1","U1.5"],["GND","U1.2","C1.2"]],
 "angles":[0,90,180,270],"step_mm":0.5,"rounds":4,"limit":5}
```

- Supply movable references and ordered, directed same-net pad pairs. Check
  the actual pinout, edge, keepouts, mechanical anchors and allowed angles.
  Treat pad-only extents as uncertain. The planar check cannot clear 3D parts.
- Search across rotations, pad alignments, adjacent locations, joint group
  shifts and progressively smaller displacements. Preserve competing
  direct-length, fan-area, net-span and longest-leg estimates within the
  explored set. The search is bounded and can miss better placements.
- Use the short list for separate reroutes. Archive the baseline and full
  reports. The proposed coordinates are absolute mm and degrees on the
  existing side. A proposal carries no electrical credit.
- Use `--report file.json --actions` for compact measurements and stroke
  changes. Check hashes, unavailable measurements and truncation. Full
  reports remain authoritative.
- The optional Python helper `review.actions.route_trials` accepts a trusted
  host callback returning a fresh report, native error count and open count.
  Alternatively use `--frontier` on clean reroutes. Select comparable axes
  explicitly. Keep inconclusive cases available for remeasurement.
  The wheel itself requires neither KiCad nor a routing backend.

## Trial design

Four library boards, seeds 83 and 149. Remove free placement and routing
from the human design, preserve fixed mechanical interfaces and netlists,
and add a reference plane. Place once per seed and share the new routed
draft across both treatments. Each arm has a separate agent for each board,
working on its two seeds together. No access to human solutions. Each agent
can request two new placements with complete rerouting and three width
edits per seed. The agent picks its own result. The ordinary editor provides
geometry, trace IDs, lengths, vias and native DRC. The treatment adds the
installed wheel's placement options, measured edits, loop and loss feedback
and guarded archive. The editor supplies the skill workflow programmatically.
The experiment measures assisted editing with a common router.

Independently refill and run native DRC on each selection and human reference.
Check component/net equivalence, anchors and planar envelopes. Run the full
excitation solver with two corners at 0.32/0.16 and 0.24/0.12 mm global/cell
pitches. Report first observation values. Separately reconstruct explicit
DC tests from the full board parser and compare against cold offline reads
at 0.0625 mm requested pitch. That comparison shares the copper kernel.
The full excitation model uses inferred operating conditions. Neither
comparison validates physical board performance. Two pitches reveal
sensitivity and do not prove convergence.

## Findings

The eight searches tried 17,217 poses, of which 5,583 passed the local
geometry checks. Their estimated frontiers contained 333 entries in total.
Agents attempted 80 edits. Native checks found zero opens and zero errors
on 24/40 ordinary and 37/40 assisted revisions, including 10/16 and 13/16
placement reroutes respectively. All 16 selections and four references
passed native checks and matched the design. All agent boards passed the
2D screen. On the human TPS565201 board the inferred J4 envelope intersects
C11 and R3. Confirm body models. The USB edge contact region needs a mating
keepout review. None of these checks establish build readiness.

Full solver DC copper loss at the finer setting, first observation.
The human column repeats the same reference for both seeds.

| Board | Seed | Human | Ordinary | Assisted |
|---|---:|---:|---:|---:|
| LM397 µW | 83 | 6.539 | 2.846 | 3.278 |
| LM397 µW | 149 | 6.539 | 0.602 | 0.487 |
| ATtiny85 µW | 83 | 1.054 | 1.357 | 0.821 |
| ATtiny85 µW | 149 | 1.054 | 1.674 | 1.610 |
| TPS5430 mW | 83 | 9.273 | 8.332 | 10.147 |
| TPS5430 mW | 149 | 9.273 | 9.257 | 14.705 |
| TPS565201 mW | 83 | 3.915 | 13.262 | 8.183 |
| TPS565201 mW | 149 | 3.915 | 16.781 | 14.646 |

All eight paired directions persisted across the two settings. Median
absolute difference relative to the finer reading was 2.56%, maximum
12.86%. Matched explicit DC path totals agreed within 0.094% across all
20 cold reads. The skill won four of eight explicit path comparisons
and five of eight full-model loss comparisons. Full loop inductance
decreased on all four converter pairs, median decrease 39.7%.
The human TPS5430 still reached 1.447 nH versus 1.954 to 4.754 nH
assisted. For TPS565201 seed 149, checking the assisted agent's runner-up
independently gave 2.643 nH and 13.725 mW versus 1.403 nH and 14.646 mW
selected. Keep that trade-off visible.

| Cumulative editor usage | Ordinary | Assisted |
|---|---:|---:|
| Agent seconds including waits | 859.30 | 978.99 |
| Fresh input | 38,823 | 23,268 |
| Output | 4,921 | 3,379 |
| Cached input | 886,526 | 653,293 |
| Total tokens | 930,270 | 679,940 |

Shared drafts took 200.30 summed seconds. The two verification passes
totalled 1,071 worker seconds. Concurrency and tool waits confound timing.
Four board families and one agent per treatment per family limit inference.

## Follow-up

29 of 45 clean assisted reports including drafts remained unresolved in
the live archive. The mesh budget can force identical node counts. Replaying
all 45 after selection at 0.5 and 0.25 mm allowed all to be compared. This
does not validate the original unranked choices. Automate distinct-mesh
selection and preserve the finest reading. Include functional placement
and mating constraints, and expose return and output path alternatives
alongside loop proposals. On TPS5430 seed 149 the assisted ground probe
alone lost 4.58 mW versus 0.69 mW ordinary. On TPS565201 seed 83 the
assisted output path lost 13.37 mW versus the human's 6.17 mW.
