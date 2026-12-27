# M19n.27 frozen acceptance panel

## Second reservation, before fetching

Use `--followup` with the commands below for the separate post-development
panel. The application snapshot is 1e805d93. The acceptance harness pins
twelve additional routed projects in FOLLOWUP, excluding the original and
M19n.4 repositories. Metadata filters were 6 to 100 footprints, KiCad
2021 or later, schematic path present, and two or four layers. Within
each file-path stratum and layer count take the smallest eligible footprint
count, breaking ties by board digest and excluding already selected projects.
The strata in order were buck and boost (two two-layer boards and one
four-layer board each), solar or MPPT or charger (one per layer count),
motor or H-bridge and linear or LDO (one two-layer each), then converter,
DC-DC, power or supply (one per layer count). These labels are hints.
Keep every failure and do not substitute any board.

Run eight proposals per detected module. The predeclared full host set
is buck1, boost1, buck3 and boost3 at seed 2713 with 300 counted work
seconds, including unsupported cases. Keep source and blank checks,
independent terminal matches, actual module retention, resource use,
reloaded layout gates and electrical coverage separate. Keep first-exposure
results separate from subsequent repairs.

## Reservation before running the panel

These twelve distinct public project repositories were selected from the routed KiCad entries in `bench/manifests/wide.jsonl` before opening their layouts, reading schematics, running recognition, estimating performance or checking eligibility. Selection uses project file names, footprint counts and layer counts. It excludes the M19n.4 repositories and M19n.20 derivatives. The same library has served other general HaslamPCB tasks. This separation applies to the specialist campaign and cannot establish the history of every other subsystem.

Use the SHA-256 prefixes below only as short labels. `tools/research/converter/accept19n27.py` contains the full board digests. The benchmark manifest fixes repository commits and paths. Record downloaded schematic digests and keep them fixed for repeat runs. Do not substitute another project on any failure.

| Label | Board digest prefix | Manifest hint |
| --- | --- | --- |
| down1 | a6d083b937a0 | Buck |
| down2 | 70f852996d6f | Buck |
| down3 | 5c58ad16480f | Buck |
| down4 | b82521b3bb0a | TPS5430 |
| up1 | 5031e0e87958 | Boost |
| up2 | 3aef0b3e95fc | Boost |
| up3 | 2900a867d944 | 3 to 5 V |
| up4 | 48a3ecc56ed2 | TPS613222A |
| solar1 | 53ee8724136c | Solar charger |
| solar2 | dd5163ee9cee | Four-layer solar charger |
| motor | eb47b27d8419 | Motor driver |
| linear | 848576c49949 | Linear regulator |

Treat the labels as strata only. An unused or unqualified circuit must stay visible in the denominator. The independent reference checks schematic symbols and PCB pad connectivity separately from automatic recognition. Inspect routed sources with a fresh zone refill and record immutable errors separately. Run specialist dispatch on stripped geometry, keeping the normal interface lock policy. The preselected smallest buck and boost hosts (down2 and up3) exercise the real layout entry point at seed 2713. Report any additional attempts separately. Do not promote an unsupported, missing, failed or incomplete gate to successful delivery. Never use a human route as the automatic answer. Final performance claims require complete routed host checks, model coverage and independent electrical replay.

## Observations on first exposure and follow-up

The wide manifest SHA-256 was `346e0bccfae37db013d0714bc66fbb5f365eb2dc87493133b8cbf5cd361e656b`. Eleven board and schematic pairs were retrieved. The pinned down2 board returned HTTP 404 on two attempts. The table retains all twelve slots. Error counts are from fresh KiCad zone refill using the board and default project rules in this harness. Upstream project rules and exclusions were not imported. These numbers describe the benchmark setup and cannot establish that the author's own project failed DRC.

| Case | Human opens / errors | Cold dispatch result | Specialist offers from 8 trials |
| --- | ---: | --- | ---: |
| down1 | 0 / 0 | LM2596T-5 missed on first exposure, recognized after role fix | 0 → 8 |
| down2 | unavailable | Missing input | — |
| down3 | 0 / 16 | MIC2103 buck recognized, local routing failed | 0 |
| down4 | 2 / 49 | TPS5430 buck, originally blocked by duplicate mechanical references | blocked → 3 |
| up1 | 0 / 0 | MC34063 boost recognized, local routing failed | 0 |
| up2 | 0 / 21 | No integrated switch and winding pair identified | 0 |
| up3 | 0 / 0 | MT3608 boost | 8 |
| up4 | 0 / 15 | TPS613222A boost | 8 |
| solar1 | 0 / 25 | SPV1050 winding from L_HV to IN_LV, unqualified | 0 |
| solar2 | 0 / 23 | TPS61085 boost within a larger power system | 8 |
| motor | 0 / 0 | Half bridge recognized, no qualified converter adapter | blocked → 0 |
| linear | 0 / 0 | No switching dispatch on L7812 | blocked → 0 |

The first reset reached 8/11 available inputs. Repeated unconnected, nonplated mounting holes shared reference text. Keying those locks by footprint UUID restored all three blocked boards. All 61 locked poses, including 10 such holes, survived a fresh reset of the eleven boards. Duplicate populated electrical references still block the reset.

Separate symbol-pin and PCB-pad joins found eight candidate winding connections. The raw S-expression reader is shared, but this check does not call the circuit classifier. An OUT or L_HV pin sharing a winding is a candidate for inspection, insufficient by itself to establish a converter topology. After the mechanical fix six pairs matched and four hosts generated 27 specialist offers. The LM2596 follow-up recovered one additional pair and eight offers. This is a regression corpus now. The revised results are in-sample and cannot estimate unseen-board yield. The remaining costliest gaps are local routing failures on MIC2103 and MC34063, incomplete energy-harvester recognition and absence of application-specific current evidence.

## Preselected full host

The down2 input remained unavailable. The first up3 launch failed before placement because a checkout path with spaces reached the restart command without freezing. A retry with a frozen source copy and two parallel attempts per phase completed in 574 wall seconds, with 300 counted placement and routing seconds at seed 2713. Both policy phases reached zero errors and opens. The second delivered the MT3608 board with SHA-256 `dffbd97ef5299020e75ef8924786c28e264e64544fccf83c217fa3bcd290947f`.

The host selected `stage-0-2.module.json`. The independent post-finish readback matched all seven members, 57 trace envelopes, **two specialist vias** and five zone outlines. The finished board contained **six vias in total**, including four outside that offer. Spatial alternatives were generated, but the final pose did not match a new spatial proposal. The refinement evaluated six operator families and retained the routed host. The host and human layouts passed the separate fixed-interface, 2D overlap, refill, connectivity and model-coverage checks at 0.32 mm board pitch and 0.16 mm cell pitch.

| Matched model metric | Human | HaslamPCB |
| --- | ---: | ---: |
| Loop inductance (nH) | 8.313 | 2.736 |
| Loop resistance (mΩ) | 15.181 | 7.525 |
| Copper loss (mW) | 8.605 | 4.800 |
| Trace length (mm) | 71.46 | 119.95 |
| Board vias | 5 | 6 |
| Opens / errors | 0 / 0 | 0 / 0 |

**Application acceptance remains blocked.** The separate branch-current width check failed GND on heating at an estimated 1.338 A. It reported a 9.81 °C rise against a 10 °C limit with a 0.90 margin. BAT+ had a width warning. R1 and R2 had tombstoning warnings. The matched comparison and branch-current gate use different excitations. Neither represents a measured operating point. Intent scoring was disabled and no physical correlation, mesh-convergence guarantee or production approval follows from this run.

## Correction after current-plan audit

The first electrical comparison above is superseded. The inferred boost source had been placed at the inductor. Both winding terminals injected current into copper. The corrected nominal feed uses the unique grounded input connector. See [checkpoint 3](autonomous-progress.md) for the separate current assumptions and results. For this reserved assembly only, run `boost_currents19n27.py BOARD --load-a 0.535056932711949 --pitch-mm 0.16` on each filled board. The two-state replay still favors the automatic board on total copper loss, while its ground loss is 3.09 times the human board's. The width gate remains failed under the revised inferred current.

## Return-path experiment on up3

This is a development replay after the reserved result. The fixed board
was already known to have a weak ground return. The algorithm identifies
the relevant terminals by circuit membership and connectivity. It attempts
to join the same connected copper region with direct, parallel or offset
contacts. When a pad is crowded, it follows existing copper to an accessible
location. Unrelated nets and protected holes remain obstacles. Every proposed
layout must survive refill, specialist retention and KiCad checks.

At seed 2713 the main pipeline's layout gate retried the original failed
board in an isolated directory. Six additional vias and seven additional
zones survived finishing. Two separate trials produced matching sampled
losses. The files had different hashes, so this establishes numerical
repeatability on one design. It provides no population-wide yield estimate.

| Geometry | Total copper mW at 0.24 mm | At 0.16 mm | At 0.11 mm | Return mW at 0.11 mm |
| --- | ---: | ---: | ---: | ---: |
| Human | 15.128 | 15.185 | 15.207 | 2.349 |
| Original automatic | 9.195 | 9.265 | 9.275 | 7.268 |
| Finished alternative | 4.583 | 4.618 | 4.626 | 2.619 |

The table uses the independent fixture's ideal 3 V to 5 V conversion and
535.057 mA load. The general model returned 4.625 mW at 0.11 mm. It omits
the fixture's divider current. Both use the same copper sheet backend.
At the separate class-prior width excitation, peak ground rise fell from
13.02 K to 5.33 K. The finished layouts passed the width, connectivity,
specialist and DRC checks. The two tombstoning warnings remain. Neither
operating point is experimentally verified and the exercise does not
qualify the complete application for manufacturing.

Use `return19n27.py SOURCE LAYOUT DECK WORK --seed 2713 --count 3`
for local diagnostic evolution. The deck format is documented in the
[pipeline guide](../../../tools/research/llm-design/synth/README.md).
For normal delivery use the pipeline layout stage and examine
`eval/return-trial.json` on the original seed. The diagnostic runner
does not perform final host finishing.

## Reproduction

Use a fresh private artifact directory on the KiCad-enabled bench host. Set `HASLAM_HOME` and `HASLAM_PY` to the installed bench and its Python interpreter. Add `haslam/src` to `PYTHONPATH`. Use `python tools/research/converter/accept19n27.py ARTIFACT_DIR` with each option in the order below. Missing inputs cause a nonzero exit after recording the remaining cases.

1. `--fetch` retrieves the committed board and schematic pins.
2. `--inspect` runs source DRC, strips human routing, dispatches and records local receipts.
3. `--regression` reopens those receipts, checks pose preservation and artifact digests, and rejects lost detections, disappearance of all previously successful offers, or false switching recognition on the linear control.
4. `--host` launches the two preselected cases from fresh blank boards with estimated net currents.
5. `--replay` reads the layout gates, checks specialist retention, and runs a fresh routed comparison against the original. A successful replay means evidence was recorded. The application fields and individual checks determine the outcome.

Use the same `--run N` throughout a retry to keep old launch and probe artifacts intact.

## Second panel results through import and dispatch

All twelve source pairs matched the frozen hashes. The KiCad metadata
described the bench representation. Seven upstream pairs were EAGLE XML.
At first exposure the original reader failed on those seven, inspected
four native boards and rejected one repeated plated mechanical reference.
None of the four exposed a direct switch-to-winding pair. Retain these
failures when comparing versions. The path strata are weak labels.

On replay, import XML with the bench converter. Bind a physical pad to
a logical device pin through the package, gate and pin mapping only
when schematic and board net names agree. Verify against converted pad
nets and preserve a separate conversion digest. Repeated unconnected
plated mounts on drive1 now use independent locked footprint identities.
The twelve saved dispatch receipts reopened successfully across the
original and repaired runs, including five fixed anchors on drive1.

| Case | Independently exposed switch pair | Routed local offers |
| --- | --- | ---: |
| buck1 | LM3671MF-3.3 U1 and L1 | 8 |
| buck2 | LM2675M-ADJ IC1 and L2 | 8 |
| buck3 | AL8860 U1 and L1 | 8 |
| boost2 | TPS61040 U1 and L1 | 8 |

All four pairs matched. The other eight had no such directly exposed
pair. This test cannot certify hidden switches or establish a full
confusion matrix. The AL8860 is an LED driver. Finding its loop gives
no assurance about output regulation. The initial buck2 import produced
zero offers. After retaining IC1.2 and IC1.3 as unassigned obstacles,
all eight offers listed both pads and their pour roles were confined
to VIN, VOUT, GND and SW. Unassigned pads still need electrical review.
Regression now rejects a lost exposed XML pair or zero offers on such
a board. These counts describe local proposals before host assembly.

The preselected boost1 host had no specialist detection. Its attempted
delivery reported a 10.854 mm² inferred back-side overlap of U1 with
SW2. The human board also has inferred overlaps of the carrier with
the connectors. Missing body outlines and possible vertical stacking
make physical feasibility uncertain. Keep the failure in the results.

### Follow-up host audit on frozen runs

Run `python tools/research/converter/accept19n27.py CASE/runN --diagnose`
with the original manifest bytes, source files, conversion receipt for XML,
and offer artifacts accessible. This reads the existing layout and runs
fresh KiCad refill and DRC on temporary copies of each board under the
delivered project rules. It does not rerun placement or optimize copper.
An exit code of zero means diagnosis completed. Check `drc`,
`edge_pose_review`, `reported_used` and `application` separately. Error
attribution matches severity error, type, full rule description and
the multiset of item UUIDs, allowing a violating footprint to move.
Only one delivered error can match each original. No errors are waived.
This compares against the imported source under common rules, without
assuming the designer's original project constraints.

| Frozen case | DRC errors, source → host | Opens | Trace mm | Vias | Host CPU s | Wall s | Peak process KiB |
|---|---:|---:|---:|---:|---:|---:|---:|
| boost3 run1 | 91 → 2 | 0 → 0 | 45.63 → 183.63 | 304 → 48 | 997.13 | 660.28 | 945808 |
| buck1 run2 | 14 → 4 | 0 → 0 | 32.23 → 92.58 | 11 → 12 | 1183.85 | 906.90 | 1019652 |

These are the original GNU time measurements for layout at seed 2713,
work setting 300. RSS is a process peak. Neither host delivered a
specialist module. Both returned zero and had complete optional-module
receipts. Both fail DRC. All six remaining errors also occur on the
sources. Neither run established application performance.

- **boost3** is an RF amplifier with a TQP3M9036 and RF input and output.
  No exposed converter pair was expected from its pins. J2 pad 1 retains
  0.300 mm to edge versus 0.500 required and D4 pads retain 0.120 mm
  clearance versus 0.200 required. The source body estimates show
  0.0046 mm² each for C3 with U1 and Z15 and report J1 outside.
  The host clears this screen by moving ANT_IN J1 from the exact left
  edge to 16.25 mm inside the board, shifting it 3.35 mm in Y.
  J2 uses the same connector footprint but was the only inferred lock.
  This likely compromises access and the lost stitching requires RF
  review. The apparent 2D improvement is unreliable. GND current was
  inferred from copper width, with no verified RF excitation.
- **buck1** retains the two JP1 pad edge violations (pads 1 and 4,
  0.4318 mm versus 0.500 required), a U$9 keepout conflict and an
  unresolved REV text variable. The original starved thermal disappears.
  Both 2D checks clear and FID1, JP1 and U$9 stay fixed. Eight specialist
  offers matched the U1/L1 switch pair. Both restart logs record six
  nondominated options from three variants, then a stage hold timeout
  and ordinary fallback. The N$1 width check reports 25.56 °C rise
  against 10 °C and 288.4 A/mm² against 279.7 under a low-confidence
  1.08 A estimate. The warning needs actual load and switching-current
  evidence before electrical judgment.

The independent edge check compares all padded footprint origins on the
source outline to delivered poses, regardless of inferred roles. It
flags changes for review and cannot detect every inset mating surface.
The full replay withholds comparative scores when either board fails
geometry, DRC or electrical verification or the edge check raises a flag.

### Topology and clearance replay

The earlier switch-pair check missed a wrong topology. In buck3 the
switched end of the inductor connects to the anode of the catch diode.
The other end goes to OUT−. The cathode goes to the input bus. A sensed
high-side resistor feeds OUT+, with a capacitor and load across OUT+
and OUT−. The recognizer now follows that entire path. It identifies
a floating-output buck with a low-side switch. Its commutation loop
contains C2, D1 and U1. R2, C1 and L1 carry the differential load path.
JP2 and CH1 are connector ports. SJ2 is normally open. An unmarked
jumper still requires assembly confirmation.

The module receipt lists the differential voltage terminals and asks
for one active load where ports compete. A synthetic 24 V to 9 V,
0.8 A, 90% efficiency excitation with CH1 selected exercised the DC
plan. Switch and diode averages were 0.3 A and 0.5 A, with 0.8 A in
the winding and shunt. Supply current was 1/3 A. This is a numerical
test of terminal bookkeeping. The board's actual operating point is
unknown. All seven XML imports were checked for topology changes.
Only buck3 matched the new configuration. The source also has six
unpaired outline endpoints and KiCad reports three malformed edges.
No board boundary was invented.

The buck1 retry reached a legal hold but lost to ordinary routing after
a pad clearance error. The frozen U1 EN to C2 GND gap of 0.15 mm was
below the 0.20 mm rule. The new pre-route check tests actual layer pad
shapes between footprints and replans conflicting placements. Replaying
eight offers on each of buck1 and buck3 recovered both affected seeds.
The minimum independent different-net, different-footprint pad gaps
over those offers were 0.275 and 0.265 mm respectively. Full host DRC
remains necessary.

## Follow-up production checks on the first panel

Down1 at 3c15668c used the pinned LM2596T-5 board, seed 2713, two lanes and 300 nominal work seconds. Warm-up moved compilation outside the route deadline. The entire run took 1,133.31 wall seconds and 1,452.84 CPU seconds, with 844,364 KiB peak process RSS. Both policy phases reached zero errors and opens. The finished board SHA-256 was `817db4c16c9f859a60f3da479abcc801772fa16098a238f212508bd7c6a296fb`. Independent inspection confirmed all 63 specialist trace envelopes and seven zone outlines from stage-0-2. The offer had no vias. The board had six. Both host and human layouts passed the same refill, fixed-interface and 2D mechanical checks.

| Metric at 0.32 mm board pitch and 0.16 mm cell pitch | Human | Host |
| --- | ---: | ---: |
| Loop inductance, nH | 10.137 | 5.923 |
| Loop resistance, mΩ | 9.649 | 6.280 |
| Copper loss, mW | 2.884 | 4.350 |
| Peak pickup, V | 0.319 | 0.221 |
| Peak overshoot, V | 2.058 | 1.219 |
| Estimated junction temperature, °C | 53.44 | 49.47 |
| Trace length, mm | 176.59 | 303.89 |

The fresh comparison used 84ce37d1 on isolated copies. The modeled loop improved while whole-board copper loss rose. The host width check reported no warnings or failures. Intent scoring was disabled. These estimates use inferred operating assumptions. They establish neither mesh convergence nor production readiness.

### Down1 power path audit

The initial DC model treated the controller's grounded ON/OFF input as a
second power return. It split an equivalent 21.59 mA of converter losses
equally between pins 3 and 5. The [TI LM2596 data sheet, revision G](https://www.ti.com/lit/ds/symlink/lm2596.pdf)
identifies pin 3 as ground and pin 5 as a logic input on page 4. Page 7
specifies at most 5 µA on the latter at 0.5 V. This discrepancy concerns
the physical current path even though the original net currents balanced.

The paired replay isolated the DC terminal changes from a0cc00bc on
84ce37d1, using the same host and human board bytes as above. HaslamPCB now
uses pin functions and electrical types to identify parallel power contacts.
It routes the equivalent loss current to U1.3 and measures the output path
from the actual delivery contact L1.2 and U1.3 to both output connector
pins. Previously the rail-drop observer found no source because the buck's
freewheel diode does not connect to the output rail.

At the matched nominal excitation the 68 µH winding carries 466.33 mA.
The ideal 5/12 duty split gives 194.30 mA through the high side and
272.03 mA through the catch diode. At an assumed 90% conversion efficiency,
input current is 215.89 mA. The difference from high-side current is a
power-balance approximation. It does not measure the IC's quiescent current.
The load is inferred from package and winding estimates. The DC plan does
not separately excite the unknown LED and trim loads.

Fresh `compare19n6.verify` runs used isolated project copies, independent
KiCad refill and DRC, two through-thickness subdivisions and a half-pitch
cell mesh. Both pairs passed 2D checks, had matching operating ledgers and
reported zero opens and zero errors. Times include refill and checking.

| Typical quantity | Human 0.32 mm | Host 0.32 mm | Human 0.24 mm | Host 0.24 mm |
| --- | ---: | ---: | ---: | ---: |
| Cell inductance, nH | 10.1373 | 5.9225 | 10.0328 | 5.8706 |
| Cell resistance at 150 kHz, mΩ | 9.6492 | 6.2796 | 9.5310 | 6.1975 |
| Commutation current copper loss, mW | 0.5783 | 0.3835 | 0.5712 | 0.3778 |
| Inductor ripple copper loss, mW | 0.0285 | 0.1264 | 0.0273 | 0.1226 |
| Whole-board DC copper loss at temperature, mW | 2.8841 | 4.3483 | 2.8027 | 4.2722 |
| Output and return drop, mV | 4.3263 | 7.0965 | 4.2510 | 6.9838 |
| Verification time, s | 78.5 | 58.3 | 135.9 | 97.3 |

At 0.24 mm the corrected terminals moved the host's DC loss by only
−0.00143 mW. The host still loses 52.4% more DC power while its commutation
inductance is 41.5% lower. The following DC breakdown uses branch
dissipation **before** temperature scaling. Its residual includes barrels,
bridges and other links that cannot be assigned to an in-plane filament.

| DC copper at 0.24 mm, mW | Human | Host |
| --- | ---: | ---: |
| Output | 1.690 | 2.304 |
| Ground | 0.164 | 0.700 |
| Switch | 0.420 | 0.519 |
| Input | 0.322 | 0.113 |
| Other links | <0.001 | 0.324 |

Both pitches favor the human output and return path. L1.2 to the load
connector spans 18.95 mm on the human board and 26.50 mm on the host.
C2.1 stays about 4 mm from L1.2 on both boards, but C2.2 to the catch
diode anode grows from 6.12 to 24.13 mm and the cathode to L1.1 from
6.19 to 12.69 mm. These are pin separations. The entire ripple circuit's
effective copper resistance at 150 kHz rises from 4.02 to 18.03 mΩ.
During placement, score the current-weighted output path to the load,
its return and the full ripple circuit alongside the commutation loop.
Use branch dissipation on the actual refilled layout to select which paths
to widen or relocate. A proximity score between L1 and C2 alone misses
the expensive part of the loop.

**Operating limits.** The connector names suggest 12 V in and 5 V out.
The fixed-output LM2596T-5 symbol has a 1 kΩ upper feedback resistor and a
3 kΩ lower resistor in series with an unspecified trimmer. Confirm the
installed part and feedback network before relying on that setpoint.
The source leaves both polarized capacitors unvalued. The solver assumed
100 nF each, with class estimates of 150 and 300 mΩ ESR respectively.
For scale, integrating 0.286 A peak-to-peak triangular ripple at 150 kHz
into 100 nF gives about 2.38 V peak-to-peak even before ESR. This is a
consistency warning. The same data sheet gives fixed-output examples and
capacitor guidance on pages 23–25, including much larger electrolytics.
The paired measurements assess layout sensitivity under identical inputs.
They cannot qualify actual regulation, efficiency, ripple or stability.

### Host restart failure analysis

Solar v9 initially held both converter modules. The initial router exhausted its time at 92 opens. An open-window continuation finished the host at 15 opens and 14 errors and lost specialist copper. It released the stage locks during the first pass, lost 43 track envelopes in the next, then omitted all 16 owned pours when writing the result. The placement decision also disappeared because the second phase never placed anything. These are separate failures. A clean process exit cannot establish success.

At 72d3680b the continuation retains the original locked routing and carries only the verified resumed zone identities into final output. The reader checks the exact parent board before reusing the placement decision and still measures the final geometry. A replay from the saved first bridge output retained all 248 locked items and both stage geometries. Rewriting the already damaged later intermediates restored only their zones. Full fresh routing remains the decisive check.

On buck65 the continuation closed EN by drilling at two pad centres. The independent assembly audit and the new host policy both found U1.3 and R1.2. On a matched local reroute, the default warning policy closed both EN connections. Forbidding those vias left one open. The earlier placement trial moved a neighbouring resistor by 0.199 mm, opening a route corridor without adding KiCad errors. That result only establishes local access.

## Cold panel replay after enforcing physical lands and signal access

Archive d2c6aa80, seed family 0–7. Both source lists are unchanged. The
original manifest was read with its pinned CRLF bytes, the follow-up with
its pinned LF bytes. The reopened cold artifacts passed regression for
11/12 original and 12/12 follow-up slots. The missing down2 still counts.
These are development replays on previously exposed boards.

| Board | Recognized topology | Seeds with copper | Offers including derived alternatives |
| --- | --- | ---: | ---: |
| down1 | buck | 8 | 8 |
| down3 | buck | 3 | 9 |
| down4 | buck | 3 | 3 |
| up1 | boost | 8 | 8 |
| up3 | boost | 8 | 8 |
| up4 | boost | 8 | 8 |
| solar2 | boost | 8 | 14 |
| buck1 | buck | 8 | 8 |
| buck2 | buck | 8 | 12 |
| buck3 | floating buck | 8 | 13 |
| boost2 | boost | 8 | 14 |

All 11 recognized converter pairs now have a routed proposal. Derived
offers share a placement seed. The standalone motor half-bridge was
recognized without a converter offer. The other 11 available inputs
produced no converter offers. Cold checks cover empty host routing,
reference links, anchor retention, offer identities, winding membership
and presence of copper. They do not establish host fit or connectivity.

**Discrete gate escape.** On down3, shrinking wire and gap to 0.16 mm
produced a route that violated the benchmark’s 0.2 mm rules. It was
discarded. The previous route order could keep a failed gate-drive link
behind every power trunk no matter how often it failed. The first four
attempts keep their order. On retry, failed connections can go first.
Seeds 0, 4 and 5 succeeded on attempt five at 0.2 mm with no in-pad
escape assumption. All nine local offers passed the internal fixed-copper
check with no unmatched slots.

**Alternate plated holes.** The up1 host at 1892a11a retained all 85
specialist tracks and seven zone outlines but had one VCC open and zero
DRC errors. Two C1 holes on one logical pin touched along a rounded
pad boundary. The host join test treated them as connected. KiCad
reported separate clusters. The independent repair replay after 227dba0f
added two 0.2 mm segments and no vias, giving zero opens and zero errors
on each restart result and the final file. This is a saved-output replay.
The local switch router also now connects each physical land explicitly
and screens four possible C5 lead assignments without shorting the holes.
It uses the highest local sheet loss as a routing estimate. The actual
installed pitch is unknown.

## Independent copper check on 105 offers

Run `offer_audit.py PANEL FRESH_OUTPUT --run 82 --jobs 2` against the
two archived cold lists. For each offer apply it to a blank coupon
with its physical footprints, then independently match transformed
land positions, segments, widths, vias and zone outlines. Refill with
KiCad, enumerate track violations and check pad connectivity by UUID.
Use `--reuse` only to re-evaluate archived results. That mode does
not generate new KiCad evidence.

| Topology | Reproduced | Zero opens | Zero DRC errors |
| --- | ---: | ---: | ---: |
| Buck | 40/40 | 40/40 | 31/40 |
| Floating buck | 13/13 | 13/13 | 13/13 |
| Boost | 52/52 | 52/52 | 52/52 |

All 2,147 physical pads were accounted for, including 358 drilled lands.
No pad net was split. No local overlap or via-in-pad contact was found.
The nine failing down3 alternatives each had the same 16 U1 pad spacing
errors. Those pairs measured 0.1905 mm against the 0.2 mm default and
matched source violations by UUID and description. No exception was made.
Every offer had warnings. Twenty-two dangling vias on 19 fanout offers need
host connections. All these probes lacked source project sidecars, so
project-specific fabrication limits are unknown. These are 105 related
alternatives across 11 boards. They do not measure complete board yield,
electrical performance or assembly readiness.

## Second complete return trial on up3

After first exposure, the b3db919d host run at seed 2713 again passed
connectivity but failed GND width. The main pipeline's return challenge
on this saved seed produced a new passing board. Both the input and
output of the challenge were kept. A separate check reopened the latter,
matched the module audit digest and confirmed 57 tracks, two vias and
five zones retained. Both connector anchors stayed fixed. Fresh matched
KiCad checks found zero errors and opens on both the final and human
boards. The automatic board used 12 vias versus five. No via touched a
surface pad in the envelope check. R1 and R2 still have assembly warnings
for unequal thermal connections. Neither a production release nor a
measurement of converter efficiency is implied.

Cycle-averaged copper loss in mW, using the independent two-state contact
currents in boost_currents19n27.py at the same ideal 3 V to 5 V, 0.535057 A
operating point. This uses the shared sheet solver. It checks current
accounting separately and does not independently validate the field solver.

| Board | 0.16 mm | 0.12 mm | GND at 0.12 mm |
| --- | ---: | ---: | ---: |
| Human | 15.185 | 15.199 | 2.349 |
| Automatic before challenge | 8.875 | 8.884 | 6.905 |
| Finished automatic | 4.611 | 4.617 | 2.618 |

The return accounts for virtually the entire improvement. BAT+ rose from
0.450 to 0.469 mW. VBUS and the switch node stayed within 0.001 mW of
their starting losses. Human GND still has the lowest ground loss. The
two pitches sample numerical sensitivity on this one board.

A fresh full-board refill and evaluation also passed at 0.32 and 0.24 mm
with matching parameter ledgers. At the finer setting the production
model reported 4.947 versus 16.564 mW DC copper, 2.561 versus 8.262 nH
loop inductance and 12.2 versus 66.1 mV peak pickup. The direction held
at both pitches on all seven modeled electrical and thermal metrics.
It took 118.76 versus 71.46 mm total trace. The production model and
two-state calculation above use different excitations. Keep their loss
estimates separate. The [LM2596 comparison](host-replay-down1.md)
illustrates a case where improving loss came at a substantial pickup cost.

## Rechecking actual use after interruptions

The 3f956d40 down3 run had 0 opens. Its 16 U1 clearance errors
matched the source under the same 0.2 mm rule by description and item
UUIDs. The 12 member slots, 188 specialist traces, 19 vias and 11 zone
outlines survived. The selected phase had no via in pad. PGND and VOUT
failed the width screen even after correcting power terminal ownership.
The first width report also failed AGND. The old model fed a discrete
converter through its controller's switch pin and incorrectly returned
power through logic ground. With the corrected nominal 1.4 A operating
assumption Q1 conducts 0.778 A and Q2 conducts 0.622 A on average.
Actual device currents have not been measured.

Two distinct reporting failures would have made the result misleading.

- The unplaced input alone had 499 clearances. Subtracting counts by
  category could conceal every delivered clearance. From f5990fe9,
  layout.sh requests absolute ranking for synthesis across initial
  attempts, alternatives and restarts. The legacy benchmark retains
  its incremental scoring option. Report inherited defects separately.
- Both second-phase attempts were killed before their final log report.
  An absent report incorrectly attributed held copper to ordinary routing.
  From 9673f436, a fresh joint attempt checkpoints the selection against
  its actual board digest before expensive comparisons. The selected
  ancestor and final copper are independently checked. Unattributed
  specialist pours invalidate an audit. The old down3 layout fails
  closed when reopened and must not be retroactively promoted.

## Thermal reservations and closure on the solar host

Start from the same placed board, held copper and rule files. In the
first comparison each bridge trial received 125 counted seconds and
seed 2. The final row uses prior failure locations so its cost excludes
the baseline needed to discover them.

| Initial corridor policy | Opens | Thermal errors |
| --- | ---: | ---: |
| Original | 14 | 8 |
| All zone lands | 19 | 3 |
| Contested, attainable lands | 11 | 2 |
| Previously starved, still attainable | 11 | 4 |

The selected rule protects a land when at least one possible direction
is obstructed but enough spokes remain achievable. The router can still
give way to a neighbouring pin's only escape. The unchanged first layout
competes with this policy during the resumed joint route. In the resumed
trial 29 pad IDs resulted in 31 corridors. Nonfixed copper crossed none
of them versus 14 affected pads in the earlier layout. The prediction
caught 8/8 actual thermal failures in the original board with two false
alarms. It caught 18/20 in three related ablations. Only the refilled
KiCad check judges a thermal connection.

At the same 300 second configured joint phase, the original finished
with 13 opens and eight thermal errors, the new trial with eight and
two. Actual counted work was 370.32 vs 535.71 seconds. This is not a
matched-cost performance result. The new trial took 509 wall seconds
and 695 CPU seconds with a peak process footprint of 881,324 KiB.

Running the revised host closure command separately on the saved new
output closed all eight opens. It tried low terminal counts first,
prioritized existing escapes on ties, and fixed all existing copper.
Independent KiCad refill and a second connectivity check agreed. All
955 prior tracks, 101 vias, 45 zones, placements and project rules
survived. The result has 1,000 tracks, 118 vias and 45 zones. J401.5 and
U401.5 still violate thermal relief requirements. This is a matched
geometry control, not an end-to-end clean result. The 17 extra vias
also need assembly and loss review.

## Independent host and module controls, 2026-12-25

The two cold dispatch panels at 43f13e08 exposed 11 converter boards
in 23 available cases. The independent offer archive reproduced 131
distinct isolated proposals (68 boost, 50 buck, 13 floating buck).
Across 2,695 pad instances, 9,952 tracks, 694 vias and 899 zones,
all passed mechanical and connectivity checks including pad coverage.
125 cleared KiCad errors, up from 96/105 in verify88. The six failures
each reproduce the 16 down3 package errors. All have warnings, including
32 dangling-via warnings across 27 proposals (previously 22 across 19).
KiCad 10.0.9 default rules applied to these isolated files without
project sidecars. Counts describe offers, not independent routed hosts.

The fresh down124 production run at 72e3b7b5 verified a digest-bound
specialist delivery. Reconstruction found U1 at 180°, 12/12 slots,
172/172 tracks, 16/16 vias and 13/13 zone outlines within 3 nm.
Independent checks found no opens and exactly the human's 16 U1
clearance errors on the same UUID pairs (0.1905 vs 0.2000 mm).
These still block full module verification. Earlier down97 retained
geometry but lacked a verifiable delivery receipt.

| Same DC stress screen | Human | down97 | down124 |
|---|---:|---:|---:|
| Four solved nets, mW | 72.80 | 605.05 | 255.24 |
| PGND, mW | — | 450.63 | 85.44 |
| VIN, mW | — | 11.33 | 32.52 |
| VOUT, mW | — | 71.27 | 72.14 |
| /SW, mW | — | 71.81 | 65.14 |

Class priors with a threefold stress multiplier. AGND has no solved
path and is excluded. /SW rise increased from 11.51 to 12.15 K.
Down124 had no width failures and two low-confidence warnings.
These figures cannot establish actual converter efficiency.

The solar run118 replay through host_close (unit120/close127) at the
aecd59f6 implementation now resolves both starved thermals. A second
KiCad refill and connectivity inspection found zero errors and zero
opens with 184 unchanged library and silkscreen warnings. The two
0.5 mm spokes and 0.6/0.3 mm stitch preserve all 1,118 previous
conductors by geometry, 45 zone contours and 246 specialist locks.
All 18 extra drills since run118 cleared pad polygons by at least
0.17067 mm. Review actual current in the new narrow ground and VBUS
segments. This reuses a routed checkpoint. Fresh production acceptance
and electrical qualification remain separate gates.

## Per-layer return allocation challenge

Run `python -m haslam.stage.return_trial BOARD NETLIST NEW_FOLDER`
on a routed project with existing soft feed pours. Each layer is a
separate trial against the original. Read trial.json, the KiCad reports
and the width and assembly comparisons. No candidate replaces the
delivery. A passing relative comparison can still have inherited errors.

Changing both faces at once perturbed a held VOUT fill even when a
0.5–4 mm region around the stage was frozen. Moving the boundary to
only one layer solved that issue on B.Cu. An earlier trial added two
isolated ground islands. Requiring routed access on new disconnected
pieces removed both. At the final geometry in part134 and part135,
neither B.Cu proposal increased DRC warning counts or error items.
Both F.Cu proposals failed the held fill check. Neither board is clean.

| Four-net stress subtotal | Original | B.Cu proposal | New assembly warning |
|---|---:|---:|---|
| down97 | 605.05 mW | 208.32 mW | R8, R9 resolved |
| down124 | 255.24 mW | 199.45 mW | R9 |

The human layout still leads at 72.80 mW. On down124, PGND and VOUT
improved by 50.53 and 33.49 mW while VIN worsened by 28.23 mW. The
22 measured two-land components show why aggregate warning counts
alone are insufficient. Compare the actual references. This screen
does not resolve the AGND fallback, switching pickup, assembly or
full thermal performance. Keep the alternatives for investigation.
