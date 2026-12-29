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
