<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# R10 · Hybrid PCB layout experiments

The deliverable is a [small review skill](../../../plugins/haslam/skills/review-pcb/SKILL.md) an agent can use on another schematic. Improvements have to survive a stronger opponent than a single unguided attempt. [R9](review-r9.md) was strong on already routed converters against the preceding reviewer. It lost the median nominal board-loss comparison with four unaided edit attempts. Treat those cases as training examples here.

## Decisions we can test

| Question | Test | Evidence that changes what we ship |
| --- | --- | --- |
| Can a model see the right neighborhood but miss clearances? | From a genuinely blank layout compare its poses, another model try with native diagnostics, a legal fit, a search with no model seed and a search using the sketch. | Count usable routings per schematic. Inspect where translating a group or changing a rotation lost a deliberate relationship. |
| Does electrical context help *before* routing? | Hold the schematic, router seed, envelopes, connector anchors and sides fixed. Compare geometry-only corrections with physical path and return costs. | Measure filled, routed loops and losses. A shorter air line does not count as a field improvement. |
| What should a model propose after the first native check? | From one common filled board compare free edits, a short list of actual bottlenecks, and requests projected into available space. Give the unaided model full native error locations and repeated attempts. | Distinguish harmful advice, unbuildable ideas, partial saves, and missed opportunities. Recheck each saved board. |
| When can deterministic edits beat either adviser? | Compare width changes, local pours, additional connections and combined edits under the same native-trial budget. Include the first model proposal and deterministic controls in the candidate ledger. | Check whether new copper actually carries useful current, the return was pinched, or extra switched area and sensitive-node exposure cost more. |
| Is it the options or the decision? | Replay decisions on identical alternatives, with native evidence alone, with a compact physics comparison, and by the software. Also report the best achievable result after independent grading, clearly labeled hindsight. | Keep the original and preserve physical alternatives. Test whether the model can spot trade-offs and missing evidence without seeing the judge. |
| Can another agent use it? | Give a clean agent the packaged skill and realistic local inputs. Test isolated installation, no KiCad, and a second run with independent native CAD. | Missing context must become an explicit request or a bounded result. Test the installed package, including optional branches. |

## Controls and accounting

* Separate **development**, **freeze** and **confirmation**. Pilot on previously released designs. Hold back topology-disjoint cases, including non-switchers. Do not expose source layouts, prior positions, judge scores or project metadata. Freeze model instructions, eligibility, code, opportunity budgets and case identities before grading. If a frozen run exposes a bug, publish its failures and name any rerun.
* Pair on circuit, rules, terminals, loads, outline, layer stack, fixed components, allowed actions and router seed. A seed identifies a routing run. It does not make a model deterministic. Measure each session, including formatting failures, and distinguish cached tokens. Tabulate wall time, local compute, peak process memory and optional host costs. Repeated seeds do not create additional independent circuits.
* Use a strong unaided editor. The common router, CAD, netlist and operating data are available to both. Native-only means the model sees its own requests and actual error feedback. It cannot ask the evaluator for a score. Count all attempted geometries, including rejected ones. Compare equal opportunity budgets separately from token and elapsed costs. Report cheaper prefixes when possible.
* Evaluate blank placement and shared-draft editing separately before chaining them. Common-router results measure placement and editing under that router. They do not measure a model manually drawing the entire board. Label earlier attempts reused in replay. Report independent human boards only when overall constraints and source geometry are comparable.
* Separate authoring, admission and scoring. Record prompt and input hashes. Verify the requested changes against the saved copy, including sidecars, terminal identity, holds, missing geometry and native refill. A valid parent retained after a failed edit contributes no new win. A proposal without a saved board cannot count as routed.
* Lock picks before independent grading. Check submitted and refilled copper, all intentional nets, physical overlaps, access, shorts, sidecars, and original-rule native DRC. Distinguish missing evidence, invalid sources, warnings and failures. Keep failures in the denominator. Compare independent route yield first. Compare physics on pairs that pass.
* Report nominal loss contributions, worst drop, hot-loop inductance, current concentration and return restrictions. Where supported include alternative contact and excitation assumptions, frequency response, near-field coupling to victims, exposed fields, and temperatures under declared power and boundary conditions. Net currents come from the circuit. Never quietly infer operating limits from trace width. Missing or unresolved measurements remain unknown.
* Show per-axis directions, a non-dominated set and reversals from refinement or contact assumptions. Preserve uncertainties, component limits and user priorities. Do not invent pass marks for ripple, pickup or temperatures. Surface explicit circuit constraints, rather than selecting new ones from the results. Leakage and coupling indicators cannot establish radiated compliance or stability. Hardware remains necessary for sign-off.
* Publish a small rerunnable package with no campaign fixtures, source PCBs, personal paths, session transcripts or native CAD runtime. Keep the optional host verification route separate.

## Decision checkpoints

During active work, check the goal at 45-minute intervals and after substantive milestones. Record the biggest remaining gap, measured evidence and the next discriminating test. Prefer changes with a mechanism that transfers to a new circuit. Archive revisions that fail the experiment. No case-specific coordinate patches.

The early panels used released schematics. After freezing the interface and native rules, we ran separate public and direct drawing tests. When a panel becomes development data, report only its first locked outcome as prospective.

## What actually held up

### Drawing from a blank board

The [direct drawing protocol](../../../tools/review/campaign/r10/DRAW10.md) compares Astra 6.3 with itself. Eight new schematics, two starts per circuit and four drawing opportunities per side. They include five switching and three measurement or distribution circuits. Each pair begins with the same model output. Both use the same anchor language, project files, native refill, opens and rule checks. The literal side sees the native errors. The treatment fits illegal positions and solids and sees electrical feedback on eligible copies. The model can draw again and selects from its own saved options. No shared autorouter fills in missing routes.

| Eligible by attempt | Literal | Assisted |
| --- | ---: | ---: |
| First | 4/16 | 11/16 |
| Second | 15/16 | 16/16 |
| Third | 16/16 | 16/16 |
| Fourth | 16/16 | 16/16 |

Across all 64 drawings per arm, 45 literal and 55 assisted passed the initial gates. The 19 literal misses were 18 native failures and one invalid attempt. The nine assisted misses were seven native failures and two invalid attempts. The four first drawings accepted on both sides were physically identical. The benefit at this step was rescuing invalid geometry. Later drawings differed. All 100 eligible file hashes passed a separate native review. They represent 95 distinct sets of placements and routes after removing serialization differences. All 16 final pairs were distinct.

The [paired results](../../../tools/review/campaign/r10/confirm12.json) include the locked choices, paired directions and per-start DC intervals. Generate this small public extract with [publish10.py](../../../tools/review/campaign/r10/publish10.py) from the independent endpoint packet and matching timing ledger. Submissions were locked before inspecting the judge. Positive and negative currents retain their declared reference. Use the magnitude and the sign separately. In the table, lower and higher compare the assisted choice to the selected literal board. Intersecting numerical ranges are inconclusive.

| Independent measurement | Lower | Higher | Overlap | Other |
| --- | ---: | ---: | ---: | --- |
| DC copper loss | 10 | 4 | 2 | |
| Worst loaded voltage span | 9 | 4 | 3 | |
| Current concentration | 6 | 2 | 8 | |
| Loop area | 11 | 2 | 3 | |
| Loop inductance | 2 | 0 | 14 | |
| Mutual inductance magnitude | 1 | 1 | 14 | |
| Shared transfer resistance | 1 | 2 | 11 | 2 equal |
| Thermal rise | 3 | 3 | 10 | |
| Named voltage measurements | 3 | 16 | 25 | 2 polarity reversals |
| Additional pulse loss | 1 | 1 | 8 | |
| Fixed-victim displacement current | 0 | 4 | 4 | |

Median paired DC loss changed by −9.59% in the independent PEEC model and −9.55% and −9.56% under the finite-volume land and barrel-wall contacts. Removing each schematic with both of its starts in turn gave PEEC medians from −10.10% to −5.95%. Both starts improved on four schematics and both worsened on two. These are predictions for the declared terminal loads. Agreement in a relative change is compatible with larger differences in absolute watts. The ranges are numerical sensitivity tests. Two starts per schematic do not make 16 independent circuits.

In the ten switched cases the fixed scenario subtotal fell in seven and overlapped in three. The pulse term alone improved in one and worsened in one. Total converter efficiency, temperature limits, stability, external EMI and RF compliance cannot be inferred from those numbers. Thirteen of the 16 worsened voltage readings were measured between two loaded pads, including six simple end-to-end paths. The larger pickup estimates were concentrated in four feedback comparisons. Twelve pairs had physical trade-offs and four remained unresolved. There was no overall dominance.

| Mean per start, except memory | Literal | Assisted |
| --- | ---: | ---: |
| Input tokens including cached | 81,195 | 89,223 |
| Cached input tokens | 41,112 | 42,512 |
| Output tokens including reasoning | 7,727 | 8,315 |
| Serialized model seconds | 208.0 | 218.0 |
| Serialized local seconds | 49.6 | 120.6 |
| Largest recorded worker MiB | 437 | 623 |

The shared initial turn is charged to both policies. Independent referee time and installation are excluded. Solving and repeated full-board messages are substantial costs. Replaying a native-only choice over exactly the assisted geometry menu changed eight choices. Its median DC advantage over the literal control was 4.21%. Of the eight decisions changed by measurement, three had lower loss, three higher and two overlapped. Use a compact readout and retain choices where area, pickup or thermal behavior differs. Giving the model more numbers did not reliably resolve every trade.

### Failure-driven changes

* The first public test with a common router reached 16/16 eligible starts on both sides after a retry. The assisted first-pass count was 14 versus 11. With human designs retained for the external check, only six of 16 conditional DC comparisons favored the assisted selection, nine favored the human board and one overlapped. The human comparison has coverage gaps and different design intent. It does not support a general claim of superiority over engineers.
* Review of the actual filled motor outputs found four compact conductors dissipating roughly 4.4 mW. A literal width edit reduced that contribution to about 0.85 mW but required another 34–36 mm² of switched copper. The assisted alternatives left the filled area unchanged. The new optional `compact_widths` experiment preserves explicit roles and produces both centerline-only and combined edit trials. The portfolio now compares added and removed area separately. A width or polygon proposal alone is insufficient evidence.
* Kelvin readings can be deceptively good with ideal contacts. On a released two-ampere sensor, changing the assumed linear pad contact to half the land dimensions moved a predicted zero to about 29 µV. A broad, lower-loss alternative moved it to about 63 µV. Use explicit contact assumptions, inspect force and sense contacts and compare mesh resolutions. Keep both options where the contact is uncertain.
* The [public end-to-end test](../../../tools/review/campaign/r10/END17.md) uses a separate 12-circuit panel and two starts on each, including four internal-layer boards. An artwork identifier collision was fixed before any model responses. All twelve original fixture digests and the two-arm policy remained identical. This is a separate common-router experiment.

### Editing and selecting on released boards

We deliberately let an unaided model revise its copper up to four times with native error feedback. The editor test starts from the same physically routed draft. On eight previously released public circuits at two starts each, the model's first idea also seeded a separate four-candidate menu created by the skill. Both sides kept the input as an option. That gives a comparison of equal CAD opportunity counts. It does not equalize token or CPU costs. Across the three related menus and control, 109 distinct saved copies passed independent native checks. The starts are repeated measures.

The model selecting from the four software candidates **lost the DC comparison** to the unaided editor more often than it won. The independent screen found three lower, nine higher, two overlapping, one identical and one unsupported result. The median relative difference on matched cases was +22.74% with the partial-element solver and +18.82% and +18.57% in the two independent finite-volume scenarios. On the same menu, selecting by the software's power recommendation gave seven lower and six higher loss comparisons. But the model chose a smaller drive-loop area than the software on eight starts and a larger one on none. Neither policy serves all goals.

We then replayed the released skill's short comparison on those same sealed alternatives. Count an opportunity once per start and named physical quantity when **some** option, including an unchanged draft, improves on that start's unaided choice according to the independent solver. Check whether at least one of the options shown contains the improvement. The software ranks before seeing these independent outcomes. These are correlated opportunities, not independent designs, simultaneous wins or aggregate efficiency.

| Menu on the same draft | Opportunities | Model choice | Power recommendation | Both of those | First two from skill | First three | Full shortlist | Full measured frontier |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Four software candidates | 62 | 39 | 46 | 53 | 59 | 61 | 62 | 62 |
| One authored and three software | 60 | 40 | 43 | 50 | 55 | 58 | 59 | 60 |
| Two authored and two software | 60 | 35 | 41 | 49 | 51 | 59 | 59 | 60 |

The first menu offered 80 labels including incumbents. The full shortlist showed 52. It preserved all seven individual loss, eleven drive-area and eight absolute voltage-probe opportunities. The other two shortlists each missed a mutual-coupling opportunity, so keep access to the full comparison. See the [aggregate evidence](../../../tools/review/campaign/r10/public-retention.json) and [replay](../../../tools/review/campaign/r10/retain10.py). Menus share saved copies. Do not total their opportunities as extra cases.

### Release checks

* A portfolio of edits keeps its explicit incumbent. In a portfolio of independent drawings, bind each one to a separate, unrouted `blank` file. Compare outline, electrical design, rules, protected geometry and locked poses. The first measurement column is only a reference. On 55 saved alternatives in 16 released menus, this raised the number eligible for measurement from 32 to 37 and the number of menus with a recommendation from nine to twelve. Five additional alternatives became comparable without allowing a single missing fill, incompatible footprint or uncertain polarity to win. These are replays, not revised campaign results.
* A polarity reversal on the receiver can block the decision even when loss and heat in a prescribed drive remain measurable. Recompute those quantities independently of receiver polarity. Keep both signed samples visible. The decision remains blocked. A stalled mesh still withholds the drive estimate. The two affected menus now show the separate physical costs. No new switching efficiency or emissions claim follows.
* The installed RC20 wheel was 682,261 bytes, with a 774,875-byte share archive excluding Python and third-party dependencies. The offline smoke run used an isolated Python environment and an empty executable search path. The installed host and input tests passed 33 checks. The combined review and copper suite passed 785 tests and four subtests. Native CAD remains a separate verification step.

### What the independent simulation covered

The offline reviewer suggests changes and reports their estimated costs. A [separate evaluator](../../../tools/review/campaign/r10/referee/run10.py) blocks imports of that reviewer. It checks native reload and refill, uses the saved copper with the [full HaslamPCB field solver](../../../tools/review/campaign/r10/referee/fields10.py) and cross-checks DC with [finite volumes](../../../tools/review/campaign/r10/referee/dc10.py). It checks current balance, port power, reciprocity and support across different grids. Model messages and candidate selection never receive these reference scores. Repeated labels for a single saved project and electrical case count once.

| Frozen test | Distinct copies | Native clean | Two PEEC meshes | DC cross-check | Heat | Sense voltage | Magnetic and shared transfer | Pulse and charging loss |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Direct drawing | 100 | 100 | 100 | 100 | 100 | 100 | 100 | 60 |
| Public shared drafts | 109 | 109 | 109 | 106 | 81 | 71 | 109 | 0 |
| Development shared drafts | 125 | 125 | 125 | 125 | 125 | 100 | 100 | 25 |

See the [coverage ledger](../../../tools/review/campaign/r10/solver-coverage.json) and its [counter](../../../tools/review/campaign/r10/referee/coverage10.py). The electrical probes, loads and thermal assumptions differ across circuits. All 109 public drafts requested heat. The original evaluator withheld 28 temperatures because some power landed in a cell whose center was outside the laminate. Three ground-return contacts had incomplete finite-volume support. No public draft specified switching edges. Those tests cannot substantiate switching efficiency. The direct drawings used imposed waveforms on 60 copies and measured capacitive injection on 47. Neither field moments nor injection measurements certify emissions, noise margin or control stability.

On the separate [development replay](../../../tools/review/campaign/r10/development-retention.json), the four-candidate portfolio's power recommendation retained 65 of 81 available individual improvements. Its first two choices retained 74, the shortlist 79 and the complete measured frontier 81. Both missed improvements concerned magnetic transfer. For any sensitivity-critical receiver, preserve the full comparison and check the assumed component paths. The raw board-only partial inductance and the inductance of a closed path including package links describe different current distributions.

### Additional boundary checks on the same saved copper

These reruns keep all primary scores and selections frozen. The three unresolved finite-volume contacts belonged to one circuit family. When the four nearest grid centers all miss a bore, shrinking only the finest grid leaves the original failure in place. The [supplement](../../../tools/review/campaign/r10/referee/contact_grid10.py) uses an inscribed disk for each contact. The farthest point from a square lattice site is the pitch divided by √2. Select a common coarse pitch strictly below the smallest supported limit, subject to the cell budget. This addresses sampling alone. Keep the topology and energy checks.

All 15 copies from both starts resolved at 0.212018 and 0.144 mm using both phases and both contact treatments. The old coarse pitch was 0.221538 mm. Peak relative current and energy residuals were below 6 × 10⁻¹¹. On previously complete copies the largest change in a median finite-volume loss was 0.27%. The [recheck](../../../tools/review/campaign/r10/recheck-fv.json) took 1,576 accumulated worker seconds.

This uncovered a loss for the assisted editor. Both assisted choices had higher DC loss in both methods. On seed 3479 the fine-grid field result was 2.537 mW versus 0.980 mW unaided. The 12 V feed alone contributed 2.234 versus 0.702 mW. The software's power recommendation brought the total to 1.387 mW, still above the unaided result. Keep the unaided editor's materially different copper alternatives available for the same analysis.

The original temperature hold was conservative. The production thermal path had a related bug that could silently omit edge-cell heating. [The fix](https://github.com/magnetic-trowel/HaslamPCB/commit/36f381951f09a9a600c0bd953b15731fc243b625) clips heat-transfer faces to real board material, including nonplated holes. It checks physical copper support and refuses unresolved heat sources, contacts or sustained loads.

The [separate thermal rerun](../../../tools/review/campaign/r10/referee/edge_heat10.py) bound the original native saves, terminal excitations and electrical meshes. Only the three declared thermal backend files changed. The electrical loss matched exactly in all 218 grid solves. All 28 formerly withheld layouts now balanced on both meshes, including 13 lighting and 15 motor layouts. The largest relative convection balance error was 9.43 × 10⁻¹². The largest change to an existing temperature was 0.245 K. The [ledger](../../../tools/review/campaign/r10/recheck-thermal.json) records a median two-grid spread of 0.077 K and a maximum of 2.831 K. A small energy residual says nothing about the accuracy of assumed component losses, convection or contact resistance. Treat close temperature comparisons as unresolved.

### Separating the board from the component closure

A magnetic comparison must excite the same paths. The original screen joins ideal pad electrodes to common points and closes the loop across parts. The reference partial-element calculation integrates sheet and barrel filaments on the board. The [reviewer](../../../haslam/src/haslam/review/loops.py) now keeps both quantities and their signs. It reuses the same sheet currents, with a separate compression and summation over just the physical filaments. An ambiguous partial term cannot establish Pareto dominance. Keep it separate from measured shared impedance and from the induced voltage estimate of the closed model. Never add the two magnetic values.

After exploring this distinction on released editor runs, we [replayed](../../../tools/review/campaign/r10/referee/magnetic_replay10.py) a different set of 100 previously graded direct drawings. The screen saw only the boards saved after native refill and the declared loop terminals. The [separate comparison](../../../tools/review/campaign/r10/referee/magnetic_check10.py) used sealed reference results. Of 100 saved copies, 77 had both numerical estimates. The remaining 23 had an absent back-layer ground zone and were withheld. No automatic assumption that a missing pour is empty.

| Compared to full board-only partial inductance | Including assumed package paths | Conductors alone |
| --- | ---: | ---: |
| Median absolute error in signed transfer | 188.74 pH | 33.60 pH |
| Median absolute error in magnitude | 134.31 pH | 29.08 pH |
| Matching polarity / reversed / uncertain | 50 / 10 / 17 | 60 / 7 / 10 |
| Correct / reversed order when both methods separate with stable signs | 19 / 4 | 20 / 0 |
| Predicted separation with overlapping field ranges | 37 | 18 |

[All classifications](../../../tools/review/campaign/r10/magnetic-direct.json) include missing comparisons, sign changes and overlaps. Pairs within a circuit are correlated. The accepted subsets differ between columns. Even a correct conductor-only estimate cannot predict package cancellation, receiver noise, immunity or radiated emissions by itself. These are retrospective diagnostics. No new result changed the frozen editing policy.

The [editor-attested rerun](../../../tools/review/campaign/r10/magnetic-empty.json) restored all 23 holds. The native editor's saved-zone inventory independently confirmed zero filled polygons for each specific layer. A DRC report by itself cannot supply this information. The original 77 results stayed identical. Across all 100 the median absolute signed error against the conductor-only field reference was 27.72 pH for board currents and 81.10 pH when package connections were included. The conductor-only screen gave 23 correct and zero reversed orders among separated pairs with stable signs. It predicted separation on 20 pairs where the two full grids overlapped, and eight individual polarity predictions contradicted the full solver. These data support a diagnostic and further refinement. They do not justify claiming cancellation.

## End-to-end checkpoint, 29 December 2026

The [sealed transfer test](../../../tools/review/campaign/r10/END17.md) uses 12 unseen circuit graphs, each with two starts, including four boards with internal layers. The literal and assisted Astra 6.3 arms share their first placement, seeded router and opportunity limits. The placement and editor builds were frozen before independent grading. Changes made during the audit have no retrospective credit. The independent replay matched 128 decisions and 664 model and tool labels.

| Outcome over all 24 starts | Literal | Assisted |
| --- | ---: | ---: |
| First placement produced a routed candidate | 14 | 22 |
| Candidate after retries | 20 | 22 |
| Selected final board passed independent native checks | 16 | 18 |
| Charged model calls | 159 | 114 |
| Model tokens including input | 3,201,323 | 2,299,717 |
| Summed serial seconds, model and engineering stages | 8,214 | 10,058 |
| Peak engineering memory, MiB | 335.4 | 1,057.9 |

All 16 qualifying literal starts also qualified with assistance. The two additional passes were Pulse 4513 and Differential 8753. Both arms retained four holds from two source boards. The reset removed three locked tracks on Optical and fixed courtyard overlaps on Precision needed review. Neither receives credit. Acoustic failed to supply a qualifying candidate in either arm. The 24 starts are repeated observations on 12 boards. Two additional passes are encouraging but insufficient to establish consistent superiority. The assisted arm used 28.2% fewer tokens and took 22.4% more summed serial time. These are opportunity-matched results, with actual cost charged, including failures.

The strict human comparison remains sparse. All 12 sources had zero opens, but 11 changed physical copper on refill. Preserve those holds. The independent DC, field and thermal batch is incomplete at this checkpoint. No electrical ranking or Pareto claim is assigned to this cohort. A separate blind layer trial is excluded. The next analysis is to finish the sealed grading, report contact and mesh uncertainty, then test reset preflight on a new cohort. Never count a held board as a clean success.

## Circuit verification and its limits

The lightweight [skill](../../../plugins/haslam/skills/review-pcb/references/simulation.md) can import saved HaslamPCB circuit reports without running external decks. Board hashes and matching test setups matter. Full simulation uses the separate HaslamPCB environment with ngspice. The [independent circuit runner](../../../tools/review/campaign/r10/referee/sim10.py) holds missing excitations and compares prescribed-current loss against the independently extracted conductor solver. A successful numerical run alone cannot establish layout quality.

| Earlier sealed sample | Distinct layouts | Median absolute relative DC error vs PEEC | Same direction / reversed on separated pairs |
| --- | ---: | ---: | ---: |
| Public shared drafts | 31 | 14.29% | 11 / 2 |
| Development fixtures | 32 | 68.05% | 10 / 4 |

The simplified circuit extraction can miss spreading and return losses. On one panel example the routed switch-cell loss fell by about 235 µW while the modeled board resistors dissipated an additional 22.4 µW. Device dissipation changed more than the copper term. Keep field-derived copper loss and whole-cell loss separate.

On 20 development layouts with switching facts, the earlier batch completed six cells. The single-waveform KLU experiment completed all 20 at the nominal step. This combines a solver change and removal of a duplicate transient. On the first 19 completed half-step comparisons the median absolute routed loss difference was 0.274% and the maximum 5.10%, relative to the finer result. One quarter-step run already failed the log check. A generated cell now requires a complete waveform and all requested probes. This checks a switching surrogate, with no claim of controller stability, hardware calibration or measured EMI. The [refinement probe](../../../tools/review/campaign/r10/referee/switch_probe10.py) can repeat both old and single-transient benches.

The portable candidate passed 823 source tests and 33 installed tests. The updated simulator and report checks passed 52 tests, and the independent circuit harness passed four. Some suites overlap.
