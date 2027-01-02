<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# R14 methods and costs

## What actually changed

| Requested capability | Implementation | Independent check |
|---|---|---|
| Check multiple pad escapes before committing to a placement | [Contour-based exit and routing trials](../../../../haslam/src/haslam/review/trial_paths.py) consider neighboring traces and pads on their real layers. They report conflicts and unescaped pads. | [Replay on earlier boards](ACCESS.md) before enrollment, then [fresh routing](run-results.md) with genuine opens, geometry and native DRC. Missing local exits do not prove unroutability. |
| Keep legal originals and offer mechanically feasible physical alternatives | [Placement alternatives](../../../../haslam/src/haslam/review/trial_place.py) use requested pin relationships, current paths, loop and receiver geometry. Preserve the incumbent and explain one proposed alternative to the model. | [Separate guidance experiment](run-feedback.md) on the subset with the same first pose. The treatment includes both route estimates and one alternative. |
| Expose edits from an author and software without conflating them | [Copper proposals](../../../../haslam/src/haslam/review/copper_joint.py) can balance resistance against additional metal near a sensitive circuit. Track input identity, rejected operations, projections and extensions separately. | [Common routed starts](COPPER_PLAN.md), rule and geometry checks, full-solver regrading. |
| Improve electric and magnetic resolution and reliability | [Charge geometry](../../../../haslam/src/haslam/review/electric.py) resolves clipped panels near receivers. [Magnetic transfer](../../../../haslam/src/haslam/review/magnetic.py) reuses reciprocal terms with direct corrections. Preserve refusals per drawing. | [Analytic tests and historical controls](CHARGE-REPRO.md) and [direct interaction sums](magnetic14.py). Portable rankings are separate from the primary referee. |
| Make thermal checks cover larger boards and uncertain heat entry | [Thermal modeling](../../../../plugins/haslam/skills/review-pcb/references/heat.md) allows exposed-area and equal-pin sensitivity, contour-preserving mesh retries and a layered linear solve on the original temperature system. | [Dense controls](dense_controls.py) and [paired package runs](layered14.py). Report changes with grid and contact assumptions separately. |

## How to interpret this panel

Every fresh blank is a netlist and an outline with a common neutral placement,
fixed roles and host-defined plane rules. It includes no human routing answer.
Every AI arm sees the same first Astra 6.3 response. The host checks
mechanics, then uses the same route policy after placement. Each arm has
one new response and a second opportunity. Preserve passing originals.
Success here means an acceptable routed layout under the declared gates.
Revisions are separate sessions with a shared first response. Solver seeds do not force identical model
responses. The baseline in this experiment is Astra placement using the
common router. It does not measure arbitrary unaided trace-by-trace layout.
A separate intervention gives the model direct copper edits.

The independent checks covered electrical continuity at real pads,
required fixed objects, mechanical constraints, original and regenerated
KiCad checks, unaltered projects, and saved fill invariance. The 144 primary
slots include 130 submitted drawings. Fourteen failed before a qualifying
submission. Of 109 passing files, there are 84 distinct placements and
84 distinct copper geometries. The [alias audit](physical_alias14.py)
independently compared angles, sides, project rules, saved copper
primitives, filled metal and via structure. All 36 identical within-start
pairs were already accounted for by file identity. The 526 comparisons
across starts on the same circuit had different placements.

Both assisted methods preserved 11 of 13 successful unaided first
drawings byte-for-byte. The other two remained routable in each method.
Of 22 strict R13/R14 first pairs, 14 were identical. The others moved
components in eight pairs and rotated at least one part in seven.
Among the 18 strict R14 first/revision pairs, all moved parts and
15 included rotations. These are observations about returned layouts,
not proof that any particular rotation caused a field improvement.

[Budget replay](reach14.py) uses the recorded time at which a whole trial
finished. It never truncates the router or allocates more time to a
failure. At a common limit per start, R13 was first to reach 18 successes
(229.7 s), followed by R14 (278.5 s) and Astra (357.4 s). At 23 successes
R14 reached that yield first (441.2 s), followed by R13 (591.5 s).
Only R14 reached 24 (652.7 s). With a token budget instead, both aided
arms reached 18 at 28,134 tokens per start. Astra needed 62,397. These
are empirical breakpoints on this machine, including waits. Timers do
not indicate deterministic future deadlines.

### Workload and evidence

[Enrollment](ENROLLMENT.md) checked fresh circuit graphs against 139
earlier entries. The sample favors circuits with usable original designs
and comparison probes. Eight circuits are eight clusters, even when
there are hundreds of labels, paired comparisons or simulated grids.
Coverage of model pretraining is unknown. Human design effort and
first-pass failure rates are unknown. See the [receipt accounting](CONTRIBUTIONS.md)
for session totals and the [primary trial record](run-results.md)
for opportunity costs, attributed reuse, native stops and a lost DRC
receipt. Equal opportunity and equal elapsed budgets answer different
questions.

The [registered assessment](grade.md) computes voltage, DC copper loss,
current concentration, shared resistance, inductive transfer, electric
coupling and thermal rise on matching supports. Each reference direction
requires disjoint ranges and agreement of all designated methods on that
axis. The [independent transfer check](transfer14.py) preserves signed
polarity and compares magnetic, conductive and electric reciprocal terms
and conservation residuals. Small residuals show that a discretized model
was solved internally consistently. They do not bound modeling error.

All loads, current steps and heat rates are declared in the
[terminal file](terminals14.json). [One-volt sources](sources14.json)
model charge induced on conductors held at fixed potential. The reported
sense voltage is a DC potential difference. Mutual and shared transfer
magnitudes, drive-loop area, electric coupling and net exterior charge
describe different mechanisms. No measured leakage, radiated emissions,
receiver voltage, switching efficiency or junction temperature follows
from these tests. Hardware, airflow, component behavior and system
function remain unverified.
