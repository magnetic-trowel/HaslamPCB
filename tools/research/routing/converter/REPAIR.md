<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# OBD-Solar repair benchmark

The [tracked handoff](../../llm-design/designs/obd-solar/handoff) supplies an unplaced board, intent, project rules, netlist and a separate archived route. The 94 footprints include 86 movable parts and eight fixed parts. Placement sees 72 nets, Elastic sees 271 pads and its physics builder found 28 structures over 64 bodies and two ordering rules. The design exercises solar charging, USB power conversion and dense signal routing. Its voltages, currents and schematic differ from the idealized converter. These results characterize the software only.

## Reproduction

Start with the environment in [PROFILE.md](PROFILE.md) and the pinned fork. Use a new output directory. Set HASLAM_BRIDGE_FREEROUTING to the launcher. The diagnostic script runs modes sequentially. Select modes individually to isolate resource usage.

```bash
p=tools/research/routing/converter
python "$p/profile_repair.py" work/obd normal recovery thermal local unstaged elastic
python "$p/bench_approach.py"
```

The thermal replay copies the existing routed board, derives its constraints, invokes repair.loop and repeats DRC with the zone fills regenerated. It preserves the tracked board. Local power repair also starts from the archived route. Its judge uses the project netlist and intent. The normal mode starts from unplaced and includes separate last-mile and finish runs. Both finish runs start from the same last-mile result. Recovery repeats placement with a longer routing budget and a one-pass setting. Unstaged Elastic isolates routing and negotiation without synthesized converter modules. Elastic requests one synthesis trial per cell. The early checkpoint needs 90 seconds of planning time remaining. The harness also probes a saved placement separately, restoring its actual poses after io.load.

[Measurements](repair-results.csv) are wall seconds, child process CPU seconds and sampled peak process-tree RSS in MiB at 20 ms intervals. Shared pages can count more than once. Several diagnostic runs overlapped on four CPUs, which affected elapsed times and time-limited choices. Use these as stage profiles, not speed rankings. Runs used seed 1, KiCad 10.0.4, the locally compiled fork launcher, a 768 MiB JVM limit and tier 1 JIT. The launcher had no adjacent packaged jar for work-budget detection. The fixture’s separate checks are outside routing time. An exit code of 1 for width indicates failed nets. A successful router exit alone says nothing about board acceptance.

## Normal path

* Initial placement took 119.5 s including 101.5 s in annealing with first-use compilation. A second placement took 35.3 s. Both were legal. Regional floorplanning chose different solutions, so the difference also includes search variation.
* The 120 s route took 102.2 s. Its first pass timed out after 57 s. KiCad reported 36 opens and 16 starved thermals. Diagnosis attributed all 36 to congestion. The default last-mile reserve of 90 s and minimum routed round of 45 s already exceed this budget before initial routing. Finish needed 60 s and had 23 s left.
* A separate last-mile run added eight ground stitching vias, reducing opens from 36 to 32. The next round recorded 23 joins. KiCad found 15 opens and 15 thermal errors, a net reduction of 17 opens after stitching. Always compare the written-board counts.
* The 320 s recovery route started from the warm placement and reached 36 opens and 11 thermal errors. Five stitching vias reduced opens to 33. Two last-mile rounds brought this to 18 and then 16 with 10 thermal errors. The different placements prevent attributing the difference to budget alone.
* The short finish run exhausted the time allowed for DRC. It retained zero edits. Its CLI status was finished with a gate error. Read the gate verdict as well as the exit code.
* The archived board had no opens and four starved thermals. A routed round removed one VBAT item and repaired one thermal. The second round ran out of budget. A fresh check matched the three remaining errors and zero opens. Eight nets still failed the electrical check. DRC and current-carrying capacity are separate gates.

## Geometry and acceptance checks

The approach microbenchmark scores 324 C104 poses on VBAT against 331 stationary obstacles. It measures only the obstacle query and segment calculation after index construction. The previous implementation unioned the stationary geometry with the moving pads at every pose. The indexed calculation clips nearby obstacles and merges covered intervals along the segment. Projecting before merging avoids double counting almost-collinear pieces. Median CPU time over three passes was 0.865 s versus 0.052 s, with maximum absolute cost difference 7.11e-15. The full local search also spends time placing parts, pushing neighbors, ripping copper, rerouting and evaluating each result. No end-to-end speedup is inferred from the query timing.

The search now continues past an ineligible pose because displacement contributes to sort order. Local repair requires a fresh width verdict if configured, rejects new failing nets even if the failure count falls, and reports the candidate failure list. A source and load in different connected components can balance independently to zero in the branch estimate. The widening pass now excludes such unresolved flows from its low-loss shortcut.

The original local search was stopped after 208.9 s without a scored move. An intermediate indexed implementation double counted near-collinear segments. Its move results are excluded. The corrected one-try run took 339.5 s including validation. It rebuilt 31 tracks and six vias around VBAT, but introduced five opens. Haslam rejected the move and retained 347.63 mm of class-width necks. The script defaults to two tries for further exploration.

## Finishing from the same 15-open board

Both longer runs permitted 500 s. The two runs include time for the final journal check and replanning. The earlier run used the original low-loss shortcut. The newer run requires connected current flow. The nominal plan had no aggregate net currents in the finish log. The separate electrical checker uses netlist limits and intent. This tests the automatic path with its actual inputs.

| Measurement | Earlier | Connected-flow check |
|---|---:|---:|
| First-pass proposed widening, mm | 89.75 | 233.15 |
| Journal entries retained, including replan | 222 / 224 | 285 / 304 |
| Tail repair, s | 33.7 | 43.5 |
| Taut routing, s | 39.2 | 59.3 |
| Power, s | 21.0 | 32.6 |
| Trim, s | 1.9 | 1.6 |
| Pad balance, s | 20.8 | 13.7 |
| Return vias, s | 13.6 | 7.0 |
| Gate, s | 43.3 | 26.1 |
| Replan, s | 99.8 | 47.0 |
| Total process wall, s | 288.95 | 242.28 |
| CPU, s | 149.28 | 175.78 |
| Fresh KiCad opens / other errors | 12 / 12 | 13 / 12 |
| CHG_OUT drop, mV | 54.77 | 50.85 |
| Electrical net failures | 6 | 6 |

Both first attempts introduced a clearance violation. The gate removed two edits in the earlier run and 19 in the newer one. Replanning retained additional edits. The time-limited finish and both longer runs are independent branches, not consecutive passes. CPU work rose by 17.8% even as measured wall time fell under varying contention. A 7.2% lower CHG_OUT drop came with an extra open. All six failing nets were the same. VBAT and VBUS were open, PV_IN and PV_RAW failed heat, and both USB switch nodes failed heat and density. No power loss comparison on disconnected nets is valid. The automatic check should prioritize closing required paths before growing copper and compare proposed edits against both connectivity and electrical limits.

## Elastic

The CLI's --time is a minimum. Its default estimate was 9146.9 s. The initial run was stopped during synthesis. The reruns scaled --budget-x to 0.019 before raising the estimated total to 180 s. This does not cap elapsed time. Bridge subprocesses use counted work, seed runs outside the allocation, and individual operations can overrun. CLI help now describes this and fixed-outline runs warn when the estimate exceeds a positive requested minimum.

The unstaged run spent 71.6 s seeding, 36.3 s planning, 83.8 s drawing and 9.9 s negotiating. Negotiation reduced six failed bands out of 121 to five, without new violations. The close bridge held 751 tracks and 98 vias. It reduced five opens to three in 176.4 s. The full reroute took 189.1 s and had 12 opens and five clearance errors. Elastic selected close, despite nine return-path hazards including an 11.67 mm slot on VBAT. Verification found three opens on VBAT, VBUS and /USB/BB_SW1. Two other nets, CHG_OUT and /CHG/CHG_CS, failed heat. Total elapsed time including board handling, audits, judging and metrics was 669.6 s. This single run cannot establish a speed ranking against normal.

The built-in early fanout probe skipped because the plan phase had 26.5 s. The separate placement probe got no route verdict on its first successful CLI exit. A fallback now runs refill DRC on the returned board when neither route counts nor diagnostics exist. A repeat encountered router exit 2 and produced no feedback. A failed probe is recorded separately from a successful probe with no pushes.

## Synthesis profiling

On one trial per cell, U201 reached zero excess DRC in 56.7 s. A 12 s sample of the second group yielded 239 Python stacks. Of these, 95 ended at Dijkstra calls, 28 at sparse coordinate conversion, 23 at index sorting and 17 at transpose conversion. The snapshot concerns the expensive negotiation loop only. The grid stores both directions of every edge, so the search now uses those edges directly and avoids building a redundant transpose. A separate 300 x 450 weighted grid with 130,580 nodes and 1,013,598 directed edges took median CPU times of 36.6 ms before and 26.3 ms after for Dijkstra across eight calls, plus 37.3 ms to build the graph. Distances, predecessors and selected sources matched. This is a kernel measurement. It does not establish full synthesis speedup. The running synthesis process had already imported the original implementation.

U301’s buck trial spent 659.7 s. The cell repair loop widened the GND neck allowance twice, moved VBAT earlier, added a VBAT port, then moved GND earlier. After three rounds the rollback selected round zero. GND and VBAT were still open. The shared buck/boost group failed the single-trial criterion, and Elastic continued with the successful U201 module only. Total synthesis was 757.7 s. This is a search-budget result, not evidence that no feasible arrangement exists.

A standalone checkpoint retry on the actual normal placement completed in 69.0 s and identified congestion on +3V3, /BLK/CMP_INP, /BLK/CMP_OUT and /BLK/CMP_VCC. The probe had 60 opens, 11 thermal errors, zero rule-blocked connections and zero placement pushes. The previous attempt marked second in the CSV failed at the router. The fixture harness restores unlocked footprint coordinates before probing. Calling io.load without restoring them puts every movable body at the center for seeding and invalidates a placement replay.

## Following up the selected close route

A standalone last-mile pass on the unstaged Elastic close result took 26.5 s. It closed /USB/BB_SW1, VBAT and VBUS with three joins and no rip-up. A fresh refill confirmed zero opens and zero errors. There were 262 warnings, including 94 library warnings and 168 silkscreen warnings. Electrical failures remained on five nets. VBAT, VBUS and /USB/BB_SW1 changed from open-circuit failures to excessive heating or density. Large extrapolated temperature rises are overload flags outside the model's reliable range.

The close bridge locked 971 items. The connected board retained 990 locks after last-mile work. The separate test copied that result, matched the full bridge's 393 critical items by geometry and released the 578 additional close-only locks, preserving the 19 other locks. The original input had no routed copper. The harness refuses this experiment on an input with existing routing. This is a fixture experiment, not a production change to user locks.

The two copies used the same 500 s finish budget, including pad tails, taut, power, trim, pad balance and return vias. The locked run proposed widening 22.48 mm and retained all 111 journal entries. Releasing the temporary locks allowed 69.75 mm of proposed widening and all 181 entries passed DRC. The length statistic counts segments proposed for widening, not an electrical acceptance test.

Both finish outputs had zero opens and zero other KiCad errors after refill. Releasing temporary locks increased the finish time from 65.5 to 88.4 s. CHG_OUT improved from 28.58 to 25.41 mV and cleared its heat limit. /CHG/CHG_CS improved from 75.14 to 55.56 mV but still failed. OBD_RAW and PV_RAW became new failures, bringing the total from five to six. VBAT stayed at 211.49 mV and VBUS at 59.88 mV. Reject this change. The stricter net comparison is in local power repair. General finish still needs an electrical gate before accepting its journal.

## Automatic staging and repair

The bounded run in the CSV used automatic synthesis with one trial per cell. Total elapsed time was 1,184.4 s, with 970.7 CPU seconds and 1,511 MiB peak tree RSS. Synthesis consumed 64% of elapsed time. Seeding took 52.4 s, planning 30.1 s, drawing 25.0 s and negotiation 9.6 s. The early probe again lacked budget. The engine had two opens and nine return-path hazards, including a 19.6 mm slot under PV_IN. Close took 98.9 s and still had two opens. Full took 139.5 s and had 12 opens plus seven clearance errors. Elastic kept the engine result.

Separately, last-mile repair on the staged **close candidate** joined both VBUS gaps with no rip-up in 34.2 s. Refilled DRC confirmed zero opens, zero other errors and 232 warnings. Six nets failed electrical checks, including both USB switching nodes. Comparing the two repaired close candidates, staging lowered predicted VBAT drop from 211.50 to 57.42 mV but raised VBUS from 59.88 to 102.91 mV. These are different layouts from single runs. No candidate is electrically qualified.

## Next routing experiments

1. Reserve time for a last-mile trial on a nearly connected candidate before paying for a full reroute. Recheck return paths and electrical limits before deciding whether to stop.
2. Preserve user locks. Track ownership of temporary locks and trial localized changes against the original candidate. Reject new failing nets before applying any cost or loss preference.
3. Feed the worst predicted necks and return-path cuts into placement before locking groups. Record probe skips and synthesis rollbacks as separate outcomes.

Measurements started at 52ff796. Fixes were made during diagnosis. The corrected finish and local trials isolate those later changes. The scripts reproduce the paths with the checked-out implementation. They do not switch revisions, guarantee identical geometry or rerun the old shortcut. The archived replay is separate from the fresh placements. This benchmark begins at the board handoff and excludes schematic generation, sourcing and manufacturing.

## First implementation after a38c9e0

The measurements above are the historical baseline. The following are focused trials. Reuse the routing harness with a fresh directory for end-to-end runs. It sets HASLAM_POWER_NETLIST to the original handoff netlist, including for boards written into new directories.

### Configuration

- Supply a Haslam netlist.json beside the project board, or export HASLAM_POWER_NETLIST as its absolute path when moving between directories. The current field is i_max in amperes. Use a PowerCopper policy to state waveforms, injections, thermal limits, via options and the cost or efficiency objective.
- For normal placement set `export HASLAM_SET=$(python -m haslam.settings power_room=2)` before running place to price escape areas when calculated width exceeds class width. Mode 1 keeps the class-based boxes. Mode 0 remains the default. This is a soft objective.
- Elastic uses declared loads for placement room and an explicit policy where provided. It accounts for the extra width of a future trace in the channels it crosses, splitting demand by mesh capacity share and deduplicating parallel cross sections. Same-body gaps and pad exits do not drive expansion. A batched midpoint sample of the ground field breaks ties after legality, connectivity and congestion. This approximates the return-path cost and can miss localized slots. The audit still examines actual copper.
- In negotiate+bridge mode a clean close candidate with one to four opens can try last-mile repair on a copy. Its budget is the smaller of 90 seconds and a bridge allocation, with the existing minimum round budget plus startup required. This heuristic adds work on failed trials. A fresh KiCad check, plane audit and electrical comparison precede selection. Newly affected return-path nets disqualify the local candidate. More warnings on already affected nets remain visible.
- The normal finish journal, standalone power pass, Elastic bridge and final policy pass compare electrical failures by net identity. The normal journal covers all requested parts and replan together. Missing previous coverage, failed solver processes and unusable verdicts reject the transaction. An unchanged original is measured once per gate. The solver runs only for contenders. The electrical check calls the checkout's width_check.py in a subprocess and needs the research scripts available. Without a netlist or explicit policy, the report marks the check skipped. The result is a regression check. Worsening a quantity on an already failing net can still pass. Additional solves consume time and a rejection can discard beneficial edits along with harmful ones.

### Focused measurements

- OBD-Solar normal placement reserved five pin exits and was legal. With 120 seconds requested for routing, the first round had 42 opens and 19 errors, against the earlier 36 and 16. Planning took 39.4 s during concurrent profiling. This is insufficient evidence to enable the new placement mode by default. A single Elastic plan on the saved placement attached widening demand to 248 portals. It found zero additional shortage in movable gaps on that placement.
- Replaying the saved unstaged engine and close boards with restored poses and a regenerated ground field, the local step took 15.18 s and closed all three opens without rip-up. The bridge replay spent 61.8 s including checks after entering bridge selection, excluding generation of the saved boards and reconstruction of the plan. It skipped the full route that previously took 189.1 s. Zero KiCad errors, five failing electrical nets. The audit counted 12 warning slots after repair versus nine before, affecting the same four nets. The final guard for new return victims was added after the replay and tested separately. No end-to-end speedup is claimed.
- Repeating the six-part unlocked finish accepted 181 edits through DRC. The electrical comparison took 45.04 s of 124.4 s total. It rejected new failures on OBD_RAW and PV_RAW and restored the input byte for byte. On the saved hot converter normal-route pair, the same checker with hot-policy.json found four failures before and none after.
