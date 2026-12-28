# R8 release evidence

The [main report](../../../docs/research/physics/review-r8.md) explains how
to use the [offline skill](../../../plugins/haslam/skills/review-pcb/SKILL.md).
These tables separate the response experiment, the actual host and a
readback of those choices with the released code. The study used previously
seen board families. Samples include multiple seeds of the same circuit.

**Start with the program's two edits. Include an existing same-placement
route when available.** Use the extra switch options if the difference
between loop and charging losses matters. Ask the LLM for circuit intent,
locks, actual loads and a different arrangement when a route is blocked.
Giving it more measurements and asking it to draw wider tracks did little
for these routed inputs. Its independent alternative sometimes helped a lot.

## Which advice worked?

All rows use the same 29 routed parents. A win requires both lower probe
loss and lower worst drop with separated independent sample ranges.
Savings average the percentage improvement in summed diagnostic DC loss
on each parent. A rejected, missing or blocked edit leaves that parent
unchanged. The 17 reserved starts include new seeds on familiar designs.
The other 12 were development starts. A turn is a separate Astra 6.3
medium session. Tokens include cached input. The trials are matched on
inputs and report their actual costs. Larger portfolios use more compute.

| Model task | Strict wins | Mean saved | Reserved | Tokens for 29 turns |
|---|---:|---:|---:|---:|
| Ordinary editing | 16 | 46.10% | 44.41% | 534,826 |
| Width rule of thumb | 13 | 38.50% | 24.65% | 538,926 |
| Loaded rail report | 14 | 42.26% | 30.92% | 537,613 |
| Stroke report, original cut | 15 | 43.63% | 34.66% | 552,918 |
| Width experiments, original cut | 17 | 45.62% | 38.28% | 561,566 |
| Stroke report, corrected flux | 12 | 35.22% | 24.35% | 558,017 |
| Experiments, corrected flux | 15 | 41.45% | 41.98% | 562,499 |
| Choose a program edit | 29 | 52.63% | 47.88% | 357,154 |
| Choose or draw a custom edit | 17 | 44.76% | 34.20% | 556,786 |
| Retry with native feedback | 20 | 60.70% | 56.12% | +558,321 |
| Retry with experiments | 15 | 44.79% | 45.36% | +590,425 |

The retries used an additional turn. The earlier current cut could give
misleading values near rotations and dead ends. Its rows describe what
the model saw at the time. Use the corrected cut for new work. The model
also interpreted all 29 paired decision briefs correctly on the four
tested fields, using 77,242 fewer reported tokens than the longer record.
The full [study design](R8.md) covers the other turns and their purpose.

### What if the program just widens tracks?

On these same 29 starts a centered width request capped at eight times
the original width averaged 40.21% savings after geometric checks. The
distributed proposal reached 66.64%. The two automatic proposals used
by the short card reached 72.33%. This compares requested strategies.
The actual widths depend on local space and protected nets.

| Recorded strategy | Editor failures | Strict wins | Mean saved | Median editor seconds per start |
|---|---:|---:|---:|---:|
| Earlier centered requests, scale 8 (`width8`) | 21 | 8 | 13.53% | 5.41 |
| Revised centered, scale 2 (`center2`) | 0 | 26 | 25.25% | 7.34 |
| Revised centered, scale 4 (`center4`) | 0 | 26 | 35.89% | 6.88 |
| Revised centered, scale 8 (`center8`) | 0 | 26 | 40.21% | 6.70 |
| Distributed copper (`v2distribution`) | 0 | 27 | 66.64% | 23.75 |
| First automatic (`driver1`) | 0 | 28 | 72.33% | 24.15 |
| Two automatic (`driver2`) | 0 | 28 | 72.33% | 47.79 |
| Six automatic (`program6`) | 0 | 28 | 72.33% | 135.33 |

These medians use recorded editor work for each strategy's attempts,
including reused requests. They exclude private grading and model calls.
Runs happened under different contention. For end-to-end time use the
[installed driver measurements](driver8-results.md#public-command-costs).
One blocked automatic case incurred no editor failure and scored zero.
The second choice protected a different trade-off even when it never
improved DC savings on this panel.

### What changed when the program handled the edits?

These are **reconstructed strategies** using the frozen editor proposals,
a common earlier selection rule and independent grades. Attempts count
requested edits across the 29 starts, including failed and duplicate
requests. They are neither distinct layouts nor wall time. Composite
strategies reuse the original responses. The underlying study includes
87 strategies × 29 inputs, or 2,523 rows, from 483 model sessions in all.
Strategies overlap. The table is a subset.

| Candidate set | Attempts | Strict wins | Mean saved | Reserved | Reused model tokens |
|---|---:|---:|---:|---:|---:|
| Protect the ordinary edit | 29 | 27 | 64.75% | 65.19% | 534,826 |
| Fit the ordinary idea to local space | 29 | 26 | 61.96% | 60.43% | 534,826 |
| First automatic | 28 | 28 | 72.33% | 68.23% | 0 |
| Two automatic | 56 | 28 | 72.33% | 68.23% | 0 |
| Six automatic | 173 | 28 | 72.33% | 68.23% | 0 |
| Fitted and automatic | 58 | 28 | 74.81% | 71.91% | 534,826 |
| Original, fitted and redistributed | 87 | 27 | 76.26% | 71.77% | 534,826 |
| Those three plus automatic | 116 | 28 | 78.18% | 74.50% | 534,826 |
| Add balanced copper | 144 | 28 | 78.18% | 74.50% | 534,826 |
| Original, fitted and six automatic | 231 | 28 | 78.18% | 74.50% | 534,826 |
| Large development pool including retries | 502 | 27 | 81.43% | 76.98% | 2,804,088 |

Re-ranking the four-, five- and eight-option sets with via-land spreading
gave 78.17% each. The larger development pool gave 81.42%. Its higher
mean came with one fewer strict win. Two automatic choices had an equal
family-weighted advantage of 20.64 percentage points over ordinary editing.
Resampling the 11 family differences 5,000 times gave an illustrative
95% interval of −5.00 to +39.50 points. This panel cannot establish
universal superiority. More candidates can also hide a useful trade-off.

## What the installed workflow selected

The host ran the actual two-choice card in 0.5.7 and compared those edits
with the supplied model board in 0.5.9. The [peer audit](peer_check8-results.md)
covers all 98 eligible copies, ten native rejections, three protected-route
failures, one missing candidate and one missing-fill block. The latter
counts as zero improvement for both workflows. The comparison used
separate electrical results after selection. Reapplying the current
host eligibility test to the ordinary submissions alone leaves 14 of 29
and 40.13% mean savings. The original 46.10% used the earlier eligibility
test. Neither reconstruction supplies extra attempts to the actual host.

| Circuit | Starts | Model chosen | Ordinary saved, original | Hybrid saved | Both lower vs human | Any rail worse vs human |
|---|---:|---:|---:|---:|---:|---:|
| LM397 comparator | 3 | 2 | 80.95% | 81.11% | 3/3 | 0 |
| TL074 audio | 3 | 2 | 56.62% | 85.84% | 3/3 | 0 |
| TPS5430 buck | 3 | 2 | 50.77% | 71.13% | 3/3 | 2 |
| TPS565201 buck | 3 | 1 | 26.73% | 64.32% | — | — |
| LM2596 buck | 3 | 0 | 57.92% | 89.16% | 3/3 | 3 |
| L7812 regulator | 3 | 0 | 32.06% | 83.72% | 2/3 | 1 |
| IR2101 motor | 1 | 0 | 0.00% | 42.63% | — | — |
| TP4056 charger | 1 | 0 | 83.24% | 0.00% | — | — |
| MC34063 boost | 3 | 0 | 29.94% | 83.92% | 3/3 | 3 |
| MT3608 boost | 3 | 1 | 29.05% | 86.98% | 3/3 | 0 |
| ATtiny85 USB | 3 | 2 | 53.82% | 76.29% | 3/3 | 0 |
| All starts | 29 | 10 | 46.10% | 76.21% | 23/24 | 9 |

The hybrid saved 71.26% on the 17 reserved starts. Its average over the
28 measured selections was 78.93%. Relative to the installed automatic
workflow, it gained 3.89 points over all 29. Giving each family equal
weight yields +3.41 points, with a descriptive 95% resampling interval
of +1.31 to +5.66 points. This was a retrospective comparison.

* Of ten model selections, nine beat the automatic choice on both probes.
  Five of those gains were below 5 µW. On `usb1-211`, loss ranges overlapped,
  fine loss was 8.41 nW higher and worst drop increased by 7.48 µV.
  Reuse an existing idea before spending a model turn seeking another.
* Against the input, two selections worsened a rail. Compared with human
  layouts, nine did. The 24 observations reuse eight human boards. The
  L7812 case `linear-569` lost on both aggregate measures.
* Of 11 comparable switching cases, the hybrid raised the modeled switch
  charging term in all 11. Loop AC loss fell in ten with one overlap.
  Peak pickup fell in eight, rose in two, overlapped in four and lacked
  comparison in fourteen. Against the human, the switch term was lower
  in eight and higher in one of nine. Do not infer regulator efficiency
  from a sum of DC diagnostics.

### What can safely be pruned?

The sampled front requires separated ranges for dominance on the available
axes. The fine front uses point values. A member is counted within a single
input's menu. Only the first two rows use the host's default menu. The last
two are reconstructed strategies counting distinct realized boards per
start, including retained parents. Extra checks have a real cost.

| Menu | Independently sampled members visible | With up to one extra per start | With up to two |
|---|---:|---:|---:|
| Actual automatic | 73/74 | 74/74 | 74/74 |
| Actual hybrid | 84/85 | 85/85 | 85/85 |
| Eight-option replay | 190/195 | 193/195 | 195/195 |
| Development pool | 357/382 | 363/382 | 368/382 |

The two actual menus missed `analog2-211` trial 02 on the extended sampled
front. The proposed extra check recovered it. All 63 and 75 fine members
were visible. In the eight-option replay 18 extra checks sufficed. In the
large development pool 25 extra checks still missed 14 members and all 84
extra checks recovered them. Archive every layout and the omissions in
its measurement record. Verify against actual priorities before pruning.

## What the released measurements reproduce

The [native default check](driver8-results.md) and [independent finite
volume comparison](fv8-results.md) explain the two DC contact laws and
where they differ. The reference reloaded the physical layouts separately.
It shares the DC sheet method with the small program, so its agreement
alone cannot certify a continuum solution. The independent Cartesian
comparison used a subset.

* All 70 eligible hybrid edits agreed with the frozen reference on the
  direction of loss and worst drop, including unresolved changes. Median
  absolute relative differences were 1.95% and 0.047%, with maxima of
  8.34% and 9.55% rounded up. Via-land spreading in the client and
  equipotential lands in the frozen backend are different assumptions.
* In the [fresh placement sweep](switch_corners8-results.md), 21 parents
  and 78 edits passed native copy checks. Across 12 switch cases, all
  180 aggregate edit-to-input directions in switch surface, overlap and
  plate estimate agreed with both polygon tolerances. At 0.1 µm the
  maximum absolute differences were 0.001107 mm², 0.000958 mm² and
  0.0000253 pF. Only 18 of the 72 compact layouts specified the dielectric.
  Matching plate arithmetic cannot establish fringing or package coupling.
* Substituting each set of native drilled areas, overlaps and plate values
  into the archived independent samples left all 92 sampled and 85 fine
  members unchanged and visible. The middle proposal retained a median
  96.5% of the full DC saving for 34.68% of its added switch area. Each
  fraction uses the corresponding parent. This check kept electrical
  readings fixed. The saved electrostatic results contain no iterative
  residual history, so solver convergence remains unverified.
* Version 0.5.11 remeasured 86 saved portfolios across the two default
  cohorts, additional local cases and the fresh and width panels. All
  311 rows covered 277 distinct board files by hash. Every selected
  choice, alternative, frontier and unresolved set was unchanged.
  The masks changed some displayed geometry. Version 0.5.12 adds bypass
  area beside resistance in the summary. All 310 available loop readings
  reproduced to the displayed precision and the other summary fields
  matched exactly.

### Portable checks

A clean Python 3.12 environment installed the 390,682-byte 0.5.12 wheel
with NumPy, SciPy and Shapely from a local cache. The 452,738-byte kit
contains the wheel, skill, examples, source comparison and optional host.
The numerical dependencies and KiCad are separate. Smoke, eight source
and 22 host tests passed with an empty executable search path. The broader
suite passed 528 tests with one optional KiCad-source vocabulary check
skipped. The campaign suite including the portable audit passed 156 tests
and 27 subtests.

| 0.5.12 file | SHA-256 |
|---|---|
| Haslam-Review-0.5.12.zip | `f00635308a43f0367cc08444406d7075d350795ee9339826a634281d139cc7b1` |
| haslam_review-0.5.12-py3-none-any.whl | `0edf6f419eef96c6843afb62593e3878ddba56a11b4ef1622a258442b7a46587` |

The final archive differs from the reader trial only in two Markdown
guides and their checksums. The wheel and host are byte-identical.

Each of these archives has an index, hashed files, per-case loads, check
definitions, compact decisions and measured boards. Counts include the
human references and can overlap between archives. The installed 0.5.12
client reproduced every saved `next.json` from portable inputs without
KiCad or a model service.

| Archive | Board files | Verified decisions |
|---|---:|---:|
| R8-checked | 92 | 28 |
| R8-hybrid | 106 | 28 |
| R8-sweep | 105 | 21 |
| R8-widths | 31 | 7 |

These are 84 portable decisions. Two local portfolios were checked in
place and excluded from public examples. Proposal identifiers are bound
to their originating request. Use IDs from the current run when staging
edits. See [reproduction steps](R8.md) for the evidence chain.

The portable verifier's `--audit` recomputes both sample totals from
the rail values. It checks the actual card against the recorded decision
and recomputes the extended fronts on the archived comparable axes.

| Archive | Both DC measures lower vs input | Both lower vs human | Visible fine | Visible sampled | Other independent members |
|---|---:|---:|---:|---:|---|
| R8-checked | 28/28 | 23/24 | 63/63 | 73/74 | One sampled in `check_next` |
| R8-hybrid | 28/28 | 23/24 | 75/75 | 84/85 | One sampled in `check_next` |
| R8-sweep | 21/21 | 18/18 | 85/85 | 92/92 | None |
| R8-widths | 7/7 | 6/6 | 19/20 | 21/22 | Same unresolved trial at both levels |

On `analog1-347` in R8-widths, trial 01 passed native refill and DRC,
but one front-layer ground zone had no saved fill polygons. The offline
reader cannot establish that the void is intentional. It listed this
trial under `unresolved` with a missing ground and bypass measurement.
The independent extraction measured 0.3344 µW and 21.16 µV on the
fine sample versus 0.3299 µW and 18.86 µV for the selected trial 02.
Trial 01 had lower modeled peak pickup at both field pitches. Preserve
this branch for a native geometry and receiver check. Counting it as
either dominated or ready to accept would discard important information.

For a separate cross-check we joined all 378 indexed comparisons and
references, including repetitions, to the original independent refilled
files. The native reports had no opens or errors, all tested rails used
two distinct DC meshes, and the sums of net losses and maximum drops
matched the distributed measurements. The largest relative difference
between the recorded source and dissipated power across 2,486 rail
samples was below 1.98 × 10⁻⁷. This is a conservation check. The
[Cartesian study](fv8-results.md) separately measures discretization error.

### Blind operation of the finished kit

Two first-time agents used the installed client and optional host on
clean copies without seeing grades or the implementation. These were
repeatability and usability checks on familiar inputs. They are separate
from the 483 response sessions. Each used a fresh 0.5 mm refined request.

* On `buck5-569` the supplied route beat the best automatic layout by
  0.488 mW on the released solver. The reader flagged C3 pad imbalance
  and the larger bypass loop relative to the input. The reference uses
  the other via contact assumption and found a 0.458 mW difference.
* On `down1-569` the host preferred the full edit for DC. The agent
  favored the intermediate bridge for a compact switch node. It retained
  95.5% of the DC saving with 21.3% of the added switch copper. It also
  produced the largest bypass loop in this three-trial run, 89.54 mm²,
  and a new L1 soldering warning. The larger five-trial study adds the
  follow alternative discussed in the [switch analysis](switch_corners8-results.md).

The agents needed the whole table to see these trade-offs. The skill now
directs the reader there after adding a third candidate and explains why
a saved-fill caveat can remain after native verification.

The inputs stayed byte-identical. The five generated edits matched their
prior edit payloads after independent verification of version-specific IDs.
All eight copies, including the two parents and the supplied route, matched
the archived routed objects, filled edges, normalized text, locks, rules
and native outcomes. Both runs had zero opens and errors. Each TPS5430
copy retained 26 warnings and each LM2596 copy 54. Five ignored checks
and a missing API schema notice remained in the native environment.
There were no changes in 114 directions. Three of 248 sample values
differed by at most 1.29 × 10⁻¹⁴ V or 7.95 × 10⁻¹⁵ W. Native driver
times were about 11.4 and 9.9 s, excluding the assist and model turns.
These two cases are for illustration. Use the larger panel for timing.
