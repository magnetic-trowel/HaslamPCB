# R19 fixture enrollment and independent replay

Each board has a single terminal graph and two author sessions (29021 and 65413). A session starts with the native outline, original connector, control and mounting holds and the same unplaced electrical parts. Candidate comparators share each initial author drawing. The second stage uses the same fit draft where available and records unavailable branches. Repeated labels and repeated human controls do not create independent boards.

| Case | Source PCB SHA prefix | Copper layers | Movable | Held | Electrical terminals | Imposed stress |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| Sensors | bde8389c | 4 | 2 | 3 | 24 | 8 and 13 mA sensor loads with common supply and bus receiver |
| PFET | c360666c | 2 | 3 | 1 | 11 | 800 mA load switch with a gate pickup probe |
| Dimmer | fe02eaa5 | 2 | 11 | 7 | 36 | 1.15 A switched LED and 8 mA control with a timing node probe |
| Bridge | 52597c1f | 2 | 24 | 9 | 75 | Stereo amplifier output and input coupling |

Sources follow the R10 project intake. PFET is from commit `2d3464dfc3a82812ee71977ded5b2f2b0b79fe4d` and Sensors from `14af5b75837098e354e8bdefc155ad3ae372ecad` (CERN-OHL-P-2.0). Bridge and Dimmer share the Apache-2.0 project at `6fdb99bbd0880ef738fe7e34f485d813dcd7a0c9`. Circuit identities were checked against 163 previous identities through R18. This excludes repeated pinned topologies. It cannot exclude model pretraining exposure. Two circuits sharing one project and repeated seeds limit inference about a new project.

## Intake and normalization

1. Run the R10 intake and physical terminal builder with [terminal walks](terminals19.json), then the R14 held assembly screen and R12 source seal. Resolve mechanical holds by the geometry engine's identity keys, including isolated hardware with a repeated printed reference. A connector or component with a connected pad cannot receive this treatment.
2. Before any author prompts, run `aliases19.py enroll release`. The previous planner requires unique pad-bearing names. Only held, isolated, duplicate hardware receives an H name from its UUID on all human, reference and blank files. Record and reverse the byte edits and verify that the contact fingerprint is unchanged. This prevents hardware from becoming an extra movable component. The initial preflight and its human jobs are outside the benchmark.
3. Validate via `enroll19.py release audit-dir prior-data-dir ...` in the full campaign environment. This checks all digests, recovers the unmodified source, reconstructs current balance and contact layers, checks [charge proxies](sources19.json) and replays the frozen holds. The final release pins SHA-256 is `ceae49f7a8586ebd2681c02277c92e43b1c7003a2f8ae3fe00c00863a4a65740`. Alias ledger SHA-256 is `7d1faeaaa109bd360fafd14b7393f2897534b68a5d3bacb7b561edf106d9d9ad`.
4. Use the R12 referee with the R14 gate wrapper. The plan file SHA-256 is `7c3835d237acc9101bd21d33a1b6c3ed1253f2ec2360f7b2b32aeed27482f92b`. The pinned header digest is `da6dd6c0facf031f6ef52d5a6fee9632a670978c8a22779dc36dfa37eefca622`. Every primary, copper and matched grid study binds both. The campaign lives under `clean/`, separate from the preflight folder.

## Evidence and limitations

- `grade19.py primary` uses the R15 monitor with exact R17 and R18 release digests. Unsubmitted designs remain in the opportunity denominator. Independent checks cover opens, native DRC as saved and after refill, identity and 2D assembly feasibility. The human Bridge C6/R7 and Dimmer U1/C4 overlap under that last model despite clean electrical DRC. Keep their diagnostic physics and do not infer a physical collision from a small polygon overlap alone.
- `grade_copper.py` accepts only a sealed edit registration and checks the parent PCB and project rules. All edits and their parents share support within each circuit. A missing seed's signed human is still present. No generated point is fabricated. `grade_join.py` checks file, artifact, case and measurement overlap against primary grades. `grade_pool.py` is available for a distinct union study if pitches differ. Recovery diagnostics are separate from both studies.
- `grade_stack.py release runner/runs stacks.csv` uses native KiCad Python to inventory layer, zone, trace and via assignments. In particular the four-layer Sensors original uses /GND and VCC on the two internal layers. The blank retains /GND on the first inner layer. The initial authored placements with shared routing use /GND on both. Human differences can reflect this stack use as well as placement or wiring.
- All currents, slopes, dissipations and static receiver assumptions are controlled stimuli. These estimates do not establish hardware limits, emissions compliance or a complete circuit response. Return and sense faces matter. Keep missing axes explicit, compare same support, and separate area-balanced thermal sensitivity from primary thermal grades.

## Independent readback

| Circuit | Primary submissions passing all native gates, out of 12 | Distinct passing layouts | Matched PEEC pitches (mm) | Post-route labels assessed, including parents |
| --- | ---: | ---: | --- | ---: |
| Sensors | 10 | 6 | 0.300 and 0.250 | 18 |
| PFET | 9 | 5 | 0.300 and 0.175 | 15 |
| Dimmer | 3 | 3 | 0.300 and 0.200 | 6 |
| Bridge | 11 | 7 | 0.175 and 0.225 | 21 |

Every one of the 33 primary submissions passed, and all 21 distinct candidates have complete paired electrical and thermal results. The 15 other scheduled slots have no submitted board. All 60 registered post-route labels passed and had complete FV results. For seven PFET labels the primary thermal mask missed heat on the 0.300 mm mesh. Preserve those missing axes. The separate area-balanced calculation included all 45 PFET field packets, with maximum relative heat imbalance below 1.3 × 10⁻¹¹. The two contact allocations and the two pitches provide a sensitivity interval, not a temperature guarantee.

The frozen primary and post-route studies agree exactly for all 28 shared labels (eight human seed controls and twenty generated drafts) on grids, common intervals and electric evidence. Thus no additional union mesh was required. Five separately recovered Dimmer submissions and fifteen corresponding post-route labels passed with complete paired results. They do not count toward the original 48 opportunities.

The eleven independent cohorts including the human and recovery studies used 275 measured field packets and 29 verified replays. Peak recorded RSS for a measured field worker was 942,900 KiB. This excludes aggregate concurrency and model cost. Maximum reported absolute KCL and energy residuals were 1.61 × 10⁻¹² and 2.35 × 10⁻¹² respectively. These verify equation balance only. Use the paired grid envelopes when interpreting physical changes.
