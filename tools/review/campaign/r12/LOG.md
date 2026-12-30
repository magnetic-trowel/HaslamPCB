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

## 09:18 UTC, goal check

**Goal.** The same model should deliver better working copper. The risk
is spending a model call to fix a local problem that a deterministic
proposal can already solve, or dropping a better board when presenting
the options. Neither an interesting proposal nor a lower isolated trace
resistance establishes that a complete design wins.

**Operational update.** All 80 initial and 80 non-model trials and the
40 native retries have receipts. All 28 final freehand revisions have
service replies. Sixteen common parents have been released in order, with
the rest pending. The first 14 locked submissions yielded 6 initial,
8 plain-editor, 10 guided-editor, 14 automatic, 13 connected-width and
13 hybrid passes in the respective proposal checks. Those are interim
proposal counts on the same drafts. They are not independent scores,
nominations or evidence that one method wins. Keep the authoring and
selection rules unchanged. A native-clean thermal trial with an invalid
polygon has no usable physics score. Its oversized request failed before
the editor ran. Record both transport attempts and verify the unchanged
input through a file. Do not retry application errors.

**Fresh consumer test.** A different agent received only the portable
skill, a numerical Python interpreter and two older development boards.
The tie declaration and the split pins could only be understood by
opening the large report. The expanded handoff now identifies both
separate pins and the external ground contact extending 0.111699 mm²
outside the member pad in the example. No permission to join, erase or
edit that metal follows from the flag. On the second board the original
assisted command ran for 110 s and stalled on repeated sampling. A new
optional geometry-based first pair, 0.534 and 0.267 mm in this case,
needed 46.6 s and had distinct grids on every driven net. Last samples
changed by 0.57% for loss and 3.27% for partial mutual coupling compared
with the previous finer request. The mutual value was outside the range
of the two new samples. **Two readings are not an error bound.**
Use the same settings across candidates and recheck close decisions.

Reading two saved reports with the standalone script took 4.54 and 3.46 s
before separating presentation from the geometry imports, then 1.11 and
0.67 s with only Python and the supplied archive. Median of three calls
per case during concurrent local trials. The corresponding installed
command went from 2.04 and 1.57 s to 0.43 and 0.22 s. Responses were
identical before adding the new hold details.

**Next.** Compare the released application with the fixed 0.50/0.25 mm
setting against all eligible blank artifacts. Measure the optional
automatic pair separately on the same artifacts if time allows. Match
the extended choices to the examiner and publish the lost, withheld and
incomplete cases. Keep shared-draft and freehand outcomes separate.
The ranking experiment remains on its original wheel. There is no
held-out claim for changes made in the consumer tests.

## 10:03 UTC, goal check

**Question.** Where does help change the result for the same author?
Treat routing, editor decisions, assembly and physical directions
separately. Hand-editing a particular board cannot answer that question.

**Evidence so far.** 305 of 320 placement opportunities have receipts.
The second independent timing pass covers 136 archived routes at each
of two review settings. The direct drawing panel has 112 opportunities,
136 actual model sessions including 38 choices, 4,292,528 gross tokens
including 1,011,840 cached inputs, 10,046 s of summed service time,
2,477 s local elapsed time with two workers and 770 MiB largest recorded
child. The independent record covers 104 distinct submitted jobs under
170 labels. Keep the entire trial ledger, including uncompiled starts.
Seventeen shared-draft parents have been released, with one circuit
still pending. No independent outcomes have been opened to tune a
selector. The fixed, automatic and conditional policies retain their
earlier definitions.

**Where the editor needs help.** The [independent development
retest](DEVELOPMENT.md) identified two genuine electrical opens. It also
predicted a 0.41424 µW saving on a single 8 mA path. Independent
matched finite-volume savings span 0.41294 to 0.41892 µW. The PEEC mean
saving is 0.41460 µW. Both field models show about 3% more coupling to
the receiver. The absolute change is about 0.054 fF. A local reflow
advisory was missing at projection time. Verify the same precise edit
for opposing effects before copying it. Do not treat an assembly
warning as a proven manufacturing failure.

**Allocation.** A separate agent is working on local exposure of
changed metal. Reuse the overlay for solder balance. The independent
examiner is checking inherited padless mechanical obstacles as a
supplement, leaving the original gates untouched. The lead owns
caching, integration, the retry lock, missing-data accounting and
paired comparisons. On the development case, 20 copper overlays had
identical entry measurements in four runs. The two cached runs reused
713 of 960 samples each and took 10.88 and 15.25 CPU seconds. Without
reuse the same work took 16.45 and 16.80 CPU seconds. This is a local
kernel test under concurrent load.

**Next test.** Lock the remaining proposals before opening the examiner.
Break down added and lost clean routes, actual choices and retained
alternatives by size. Examine how often a proposed gain disappears
when other conductors, contacts and assembly are counted. Keep new
diagnostics out of the frozen policy comparison.

## 10:21 UTC, final lock before independent results

All routing opportunities are closed. Both authorship starts, every
alternative, the chosen layouts and the costs of the secondary retry
policy have been recorded. The 18 shared parents match the six early
releases exactly. The other two circuits remain in the placement
denominator. The 14 direct-drawing starts remain a separate experiment.
No tuning on the submitted drawings, verification outcomes or observed
frontiers is allowed to affect any of these nominations.

Private receipts, SHA-256

| Ledger | Digest |
|---|---|
| All placement artifacts | `ea200c39de576bc142300f48fe089d490ce12a8819c32d97610e12de17e94272` |
| Candidates and nominees | `82c347ad0f7f72fbbb2562109973667c46a28a32140bd399d1d7a1869034aa1a` |
| Shared parents | `26d6de87f5bad4219bc91d34d42bfcaedd2c9a8b738252ee01f4f5fa2b8bba85` |
| Placement lock | `719bd87b8f5cda832dc1bc91e560a1bd903929cb2065f00dcb72d267d30156be` |
| Primary costs | `7ffed6be716717e403123b5001b4007bfce68edfa747d81c612ad0adefd37d81` |
| Conditional policies and costs | `1a65a3073f6246ac28fce44ae050825180b38d158528c6d49777f9b9b1136f01` |
| Direct-drawing ballots | `bf2298b632a0bf3b7ffe52343ac4e61a6162af180149b1ae917ed70ae50938a9` |
| Direct-drawing costs | `e4251948da615cd3ba293de80fc5879f0df49885fe28b9f3e7882fc06c656b7e` |
| Shared editor, six groups | `5fdb2aea249289521f4b401c8057fc64d966a73ef24b417c8cec743229f793fd` |
| Editor closure | `31acbb934bf4fb7e4b05862b63a15292b2361b6d4283e37bd1c734d92a7cdcbe` |
| Editor costs | `2a8c781946d8d4fa8efde41445076a2cbe8e52558a625380306ceb091be89c5d` |

## 10:48 UTC, goal check

Help the same designer ship a better, buildable layout. Local gains count
only with a clean saved board and independent evidence. Of 40 paired
placement starts, the hybrid has a clean choice in 27 and submits one in
23, compared to 22 and 22 unaided. Four individual starts improve and
three regress. In the disjoint 14-start freehand panel, submissions pass
10 times assisted and 9 times unaided. A one-start lead in either panel
does not establish repeatable superiority. The two highest part counts
remain out of reach. There are 342 model calls on record across authoring,
choice and edit experiments, with shared calls counted just once.

**Largest gap and allocation.** Keep independent workers on full fields
and paired supports. Free editor and direct-drawing capacity for grading.
Move integration effort to two failure sources. Distinct electrical pitches
can request identical capped heat grids. Replaying with a separate thermal
pair recovered two fitted proposals. A copper jumper needs a joined-domain
solution. Preserve both other holds and distinguish intended bridges from
a real short. In both replays the choices in the locked ledgers stand.

**Next test.** Compare timed placement on identical inputs with ordered
bulk geometry and staged exact key evaluation. Require equal output bytes.
Then measure whether assisted selection improves any whole-board objective
on the pairs that actually pass, including the user cost of those gains.
Check the alternative parents, holds and human reference under their
original gates. Keep the thermal support investigation and diagnostics
separate from the preregistered results.

## 11:33 UTC, goal check

The task is to help the same LLM produce better real layouts. A clean
drawing or a faster suggestion alone is insufficient. The shared
experiments retained clean fallback copies at the same rate in all four
arms. Six of seven changed deterministic edits with independent matched
finite-volume evidence reduce copper loss. The seventh overlaps. This is
useful assistance, though few edits clear the full set of field checks.

**Most important missing decision.** A small latch is a useful counterexample
to optimization on one axis. An independent first-time user of the skill
reported 1.871 to 0.546 mW, a 7.9% increase in gate coupling and two
new land warnings. The independent field solver also finds lower loss and
higher gate charge. The reader used 14 tool invocations including a failed
attempt to read a simple before-and-after report as a portfolio. Model
billing for that user is unavailable. This is a workflow probe on known
data, outside the scored trial.

**Allocation and evidence.** Keep the field examiner running, especially
on large boards, unresolved contacts and human references. Split off an
adversarial numerical review and a first-use test. The numerical reviewer
constructed a spurious improvement by rigidly translating three electrodes.
Only a ground tile had split. The correction requires panel growth on
every named electrode on both copies. It passes the translation, distant
electrode and stale-pour regressions. Replay the 45 distinct comparisons
on the original and corrected releases separately.

**Next test.** Make the paired command present the matched physical ranges,
charge, land changes, conditions and holds together with no default
recommendation. Test a fresh offline reader without telling them the
expected direction. Check the cost and whether they preserve the competing
choices. Continue the fixed evaluation, keeping all new findings out of
its saved decisions.

## 12:18 UTC, goal check

**Goal.** Improve the same model's odds of a better verified layout across
sizes. Avoid optimizing an attractive number on one drawing. Keep the
user's priorities outside the measurement procedure.

**Evidence.** The second independent offline reader got the loss reduction,
increase in pickup and two land warnings in one invocation. The first
reader needed 14 calls. This is an observation from two readers, not a
controlled efficiency estimate. The condensed native reader preserved
the reported open counts and error categories in 445 available records.
Its local clearance does not imply that the complete gate passed.

**Gap.** On the six shared starts with at least two comparable primary
layouts, all five uniquely lowest copper losses were available in the
deterministic pool. Only two were selected there. The competing menus
had none of those five. Adding three electrical exposure axes on the
same support changed five dominance decisions into conflicts. The gap is
both the set of choices offered and how losses are weighed against risk.
The independent team stays on the blank, freehand and shared evaluations.

**Next test, exploratory after seeing the held cases.** Preserve one
independent software proposal even when the first model edit exists.
Replay the 18 shared starts with the locked input, first model proposal
(`origin`, if any) and `automatic`. Admit only independently clean
copies and deduplicate by submitted board digest. Missing edits remain
missing. Do not promote a later critique into the first slot. Before any
field grades enter the replay, record every offer and its hash. Use a
0.5 mm first grid and the existing loads, checks and named charge probes.
Report holds and runtime. Then compare primary and expanded frontier
coverage and the presence of uniquely best alternatives with the original
menus. Keep this distinct from an actual new model trial. The next
prospective experiment needs fresh circuits and matched total cost.

## 12:38 UTC, exploratory follow-up

The two-offer replay has twelve screens, four holds and two ineligible
parents. After observing the reasons, test exactly those four holds on
one new initial pair at half the original spacing. Freeze the exact
portfolio, command and source hashes before this rerun. Retain every
earlier sign change and failure. A successful finer screen cannot
erase a conflict across supports. Do not change a selection or count a
new board. Bound the process address space to 2 GiB while larger field
jobs share the machine. This is a resource limit, not an engineering
rule. Report memory failures and do not increase the allowance selectively.

## 13:03 UTC, goal check

The goal remains helping the same author across circuits, with explicit
failures, independent physics and no imposed ranking. The largest
practical obstacle on the big designs is still route completion. Copper
loss improved across six matched freehand starts, but the exact assisted
submissions also increased receiver capacitance in six of eight comparable
probes. Four of those six starts lack primary heat coverage. A prettier
or less resistive layout can be less suitable for a sensitive design.

The two-offer experiment in [the shared-input study](SHARED.md) covered
more distinct nominal loss and loop leaders than guiding a second author.
It still missed a current-concentration leader. Only a prospective trial
can establish whether showing those alternatives changes the author's
final choice.

Next tests on known failures, kept outside the frozen study

* Count repeated net and pin names in native open witnesses on identical
  placements at two times. Compare terminal recurrence across placements
  against a simple uniform model, then condition on the same nets and
  separately on the same components. Do not infer causation from the
  endpoints KiCad picks. Future interventions should target shared escape
  capacity and transfer across circuits.
* Three electric comparisons exhausted the panel budget in the portable
  reader. Test bounded interaction blocks and a positive-definite
  factorization retaining one original triangle for residual verification.
  Keep the old and expanded comparisons and contradictory evidence.
  Check geometry breaks, charge reciprocity, condition and residual,
  independent agreement, CPU and memory. No additional author calls.
* Keep the independent team on placement, thermal and solver controls.
  The field contact gap and the human memory failure stay in the primary
  ledger. A successful numerical sensitivity only supplements it.

## 13:48 UTC, goal check

* The target remains more usable layouts from the same designer. One
  extra strict start per blank panel falls short of consistent improvement.
  Dense boards still fail on shared exits. Increasing router time alone
  left all four long runs open. Recover independently clean options before
  asking the author to spend more tokens.
* Keep the model and deterministic alternatives independent. Of 27
  measurable thermal offers on 12 shared starts, 15 raised a receiver
  sensitivity. Do not proxy exposure by loss or total copper area.
  A wider current path deserves a competing return-aware option.
* Expanded portable checks completed all three previously oversized
  comparisons with no changes to the other 42 outputs. All 37 campaign
  tests and 22 independent referee tests passed in separate processes.
  Preserve the import boundary between review and grading.
* Freeze authoring work. The independent team is finishing placement,
  matched heat checks and the gallery. There are 357 probe receipts so
  far. Next compare the portable directions with common reference
  supports, report missing evidence and measure whether the strict
  options reached the visible frontier. The next blind intervention
  belongs on a fresh panel.

## 14:33 UTC, goal check

* [Published results](RESULTS.md) include the full independent grading
  and the failed cases. Freehand copper editing is the most promising
  use. Placement on the shared router often increased self inductance.
  Among 13 distinct matched nominated comparisons it rose on ten and
  fell on one. Only one of six distinct primary inductance leaders was
  generated by R12. That one did not reach its shortlist.
* Keep the independent grade immutable. Reallocate the remaining work
  to measurement on the saved inputs. Area and signed mutual cannot
  stand in for the driven circuit's own inductance. The portable screen
  had no estimate of that quantity. Compare a current-patch calculation
  against a version with finite parallel barrel sections. A single
  point carrying current through the entire board would have energy
  growing inversely with patch width. This rules out that version as
  a production model even if coarse measurements occasionally agree.
* The finite-section calculation passed subdivision, strip integral,
  uncertainty, real via and handoff tests. The review suite passed
  994 tests and four subtests in a local source mirror. Installed
  source and trial checks passed 33 tests separately. The redundant
  cross-mount test collection stalled before running any tests.
  There are 100 patch and 64 finite-section receipts so far. Report
  field error and direction including every unresolved case. The
  applications remain retrospective and the previous authoring scores
  cannot be credited to this change.

## 14:54 UTC, inductance transfer check

The finite-via estimate has 14.71% median absolute relative error on
42 primary placement comparisons by solver job. The point version
had 33.06% and a nonconvergent via term. On this same development
set a first-order zero-pitch estimate from the two existing solves
reduced the median to 5.2%. Compare the finite version on the separate
drawing circuits, which have known independent grades but have not
informed this estimator. Include all candidates with eligible saved
copper. Freeze the treatment now. The additional sensitivity is twice
the finer value less the coarse one, only on actual positive, distinct
resolutions. Keep the span of both raw samples and the estimate for
cautious comparison. Report both raw and extended decisions. A failed
projection must never supply a decision. These are retrospective
calibration checks. No changes to past contests. No new authoring.

## 15:18 UTC, goal check

* The new closed-drive check improves the information available before
  keeping a placement. On the nominal placement grids the projection
  cut median error from 14.71% to 5.18%. All observed levels remain in
  the sensitivity span. That makes fewer predictions. Of ten higher
  drive inductances found on matched submitted placement comparisons,
  it flagged five and was unresolved on five.
* Against the separate drawing set the median fell from 6.7% to 2.9%
  on twelve primary jobs. The primary determinations did not reverse
  a separated reference. One exposure leader is still lost by a
  selection rule that omits the charge comparison.
* Investigating the eighteen held offline checks found conditional
  pad rings and net joins. On 49 saved drawings the layer correction
  removed 48 false contacts while preserving all 36 declared-join
  contacts. Compare the final wheel with earlier observations, finish
  the privacy and distribution checks, and close the campaign. The
  next authoring intervention is the independent proposal and early
  exit-capacity test on new circuits. No new author calls here.

## 15:30 UTC, release evidence

* Replayed the installed 0.10.15 wheel on all 177 saved jobs. All
  measurement records, hold decisions and aggregate comparisons
  reproduced the previous version. Eighteen jobs remain held. See
  [calibration](CALIBRATION.md) for native layer checks, coverage and
  costs, and [package tests](PACKAGE.md) for offline installation.
* Keep the model's own drawing alongside independent proposals. The
  strongest direct loss result still came with receiver exposure.
  The next blind comparison should test pin exit capacity and return
  continuity before placement freezes, including both simple and
  crowded boards. Separate submission quality from the quality of
  the available alternatives. No later replay changes the frozen
  authoring results.
