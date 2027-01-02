# R21 independent enrollment and grading

Eight author sessions cover four previously unused boards, each with seeds 41843 and 79357. Every source uses four copper layers. All arms start from the same drawing and coordinate system within a case. The second-stage model arms get the very same fit draft. One sees ordinary feedback, the other also gets the structured coach. Hybrid is the deterministic evolution control.

| Case | Source prefix | Movable / fixed | Terminals | Outline mm² | Netted pads/cm² | Human vias |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Socket | 673d3bd1 | 8 / 10 | 119 | 3244.78 | 3.70 | 82 |
| Edge | 36533460 | 13 / 5 | 163 | 2205.89 | 7.39 | 92 |
| Camera | aa46f001 | 24 / 3 | 140 | 1700.92 | 8.23 | 107 |
| Video | 801b9148 | 46 / 2 | 138 | 912.22 | 15.46 | 128 |

The physical terminal map counts each assigned terminal once. Density includes multiple lands with the same terminal. Placement counts exclude padless artwork. The outline area is the union of the imported polygons. The pinned upstream revisions are Socket `668f7afe57aec65bc47b40a1730b83ad41207bad` (MIT), Edge `11844f18ce14393043affde9e7aa8d51c0cd3ba7` (Apache-2.0), Camera `6b6bd0af5aafe13c02377d534a23a6373922f350` (Apache-2.0) and Video `e40e76ac9fefc5821d9be046c94c1b8111ea6c4c` (MIT).

`enroll21.py` verifies the frozen pin ledger, neutral reset, source bytes, terminal identity against 172 earlier experimental identities, held geometry and all current walks. Earlier identities come from R9 history and fixture directories through R20. Model training exposure is unknown. Native format, detached-route parity, physical pin identity, agreement with exported XML and enough mechanical freedom to reset restricted eligibility. No circuit was substituted in response to layout failures.

## What the probes measure

- Socket applies 90 mA through the supply header and regulator input, with a receiver on RX.
- Edge applies 40 mA on the 12 V bypass path, with an auxiliary 3.3 V bypass loop and power-good pickup. The extra power header is DNP.
- Camera applies 80 mA to one camera connector from the interposer. The neighboring control line is the capacitive victim.
- Video applies 85 mA on the converter input path and separately excites the switching loop. SDA is the capacitive victim.

The loads and pulses in [terminals21.json](terminals21.json) are comparison stimuli. [sources21.json](sources21.json) identifies susceptible nets. Sheet DC, PEEC, quasi-static charge and thermal models cannot establish link margins, RF performance, switching stability, operating junction temperatures or emissions compliance.

## Frozen and additional checks

The original plan digest `3abcb44fe0de09dc69fc93ddb56a8a897fcf7371a4d2a3c1a7440d516cd3385e` binds the full registration. Header `6e4bfc95431deae1f8842224a5088d822c9d4d27fa702eedfe257bf0b7d68fb2` identifies the parsed referee configuration. [grade21.py](grade21.py) checks these values, controls the native and numerical study, and locks the three different planner and editor wheels. Existing R12 gates cover submitted and refilled KiCad checks, exact terminal, artwork, route and geometric coverage. Every held measurement stays held. The human as-submitted track is distinct from strict generated acceptance.

- The original Edge contains an excluded GND via clearance at the outline. KiCad's ordinary report and the referee's exclusion-aware evidence give different answers. The latter retains the hold.
- The primary reset missed four unconnected Camera mounting holes due to punctuation in their footprint names. [grade_anchors.py](grade_anchors.py) binds every submitted file to the native job and checks placement, drill and pad identity of declared and newly recognized anchors. A moved anchor vetoes a result even on a native pass. The Camera original has a body model extending past the edge at the holes, with all associated copper inside. [mount21.py](mount21.py) fixes all four for a separate Camera replay. That leaves 20 movable packages and 7 anchors. The original registration remains unchanged.
- Video raw 41843 has an out-of-outline body proxy on JP1 despite all its lands lying inside. The assessment keeps that hold. A missing supplemental reference-plane input in the primary host mirror also changes the Video pre-route choice on In2. A separate host replay tests the sensitivity to that file without changing the primary submissions.

## Resolution checks

The original coarse finite-volume (FV) pitch misses contacts on three human boards. [grade_contacts.py](grade_contacts.py) records a second comparison at one smaller coarse pitch per circuit, chosen before inspecting its numerical deltas. Coarse values in mm are Camera 0.175, Edge 0.20, Socket 0.28 and Video 0.14. It reuses the original fine samples by exact signed packet identity. All phases, contacts, barrel models, overlays, active cell limits and solver criteria stay fixed. `grade_replay.py` recomputes both grids from scratch on the eligible originals and checks identical per-phase evidence digests and all axes. `grade_audit.py` exports both assays, including failed samples and absent coverage. Alternate packet seconds refer to the additional solve alone. These supplemental FV results do not repair missing PEEC, thermal or native evidence.

The Video original has no topology-valid grid in the registered ladder. [grade_phase.py](grade_phase.py) checks a geometry-only 4 × 4 phase sweep at the three finest registered pitches. It keeps the aperture size and changes only its origin. At zero shift the diagnostic must match the registered net, pad, split and region indices, ignoring order-dependent via enumeration while retaining via multiplicity. The sweep cannot promote a board to primary status.

## Reading the exports

- `primary-gates.csv` contains all 48 registration slots. `anchors.csv` identifies the physical witnesses for original boards and each of the 41 submitted artifacts. Of 29 automatic slots passing the frozen native checks, nine moved Camera mounting holes. Apply the downstream veto before tallying or displaying winners.
- `host-gates.csv` checks the corrected Camera and Video host controls and the independent post-fit trials. Reprojecting a pose on a changed fixture tests sensitivity to the host definition. Those are separate from the primary count. `mount-contact.csv`, `host-contact.csv` and `refit-contact.csv` give contact sensitivities for those studies.
- `contact-audit.csv` distinguishes the registered and supplemental FV grids. Compare the same circuit, loads, assay, pitches and contact method. An unchanged rail can share land and wall results. A repeated overlay with unchanged geometry is not a new observation.
- `contact-intervals.csv` verifies the original signed judgment, applies the same scorer to the alternate FV study and keeps the selected PEEC meshes fixed. `scope=all` denotes a same-grid comparison among generated designs only, when paired field support including the human was unavailable. In particular, Video's human row has no such PEEC evidence. The methods `steady`, `area` and `area-split` refer to different thermal assumptions. A valid interval is not a complete-layout pass or a guarantee of converter performance.
- `grade_matched.py` selects the largest common two-pitch support with the human using strictly geometry, admissibility and the original pitch order. Corrected Camera has a 0.2/0.1625 mm intersection for nine generated labels, including all four literal and coached revisions. Camera's original mechanical hold still applies. `grade_slices.py` partitions Socket by this same principle, retaining two generated designs each at 0.25/0.225 and 0.25/0.2125 mm. Never compare different pairs as if their discretization were identical. A geometric pass is only permission to solve, with the same electrical and numerical checks as elsewhere.

## Common-support checks for edits

The original human Video failed the topology check at every registered pitch and all 48 alternate phase and pitch combinations. Keep its FV estimates separate. The generated Video primary comparison used 0.1125 and 0.14375 mm. The 15 generated Video edit labels, including the exact input to each edit, shared 0.1875 and 0.1125 mm. Compare parent and child inside that study only. All 15 have area-based heat sensitivity. The standard heat estimates remain unavailable.

Socket has no two-grid PEEC intersection across its whole roster. Contact-refined FV covers all 30 generated labels and both repeats of the human. The registered FV covered 15 of those 32 slots. [grade_confirm.py](grade_confirm.py) separately verifies the combined edit and original parent on the two geometry-compatible supports from the primary study. Group 1 contains seed 79357 literal revision and human on 0.25 and 0.225 mm. Group 2 contains seed 41843 coached and deterministic revisions and human on 0.25 and 0.2125 mm. Each group's unchanged controls must have byte-identical signed probes at both pitches before publication. These targeted comparisons were requested after inspecting the original study. They cannot establish a success rate for other edits.

The resulting tables are in `contact-intervals.csv` under `independent-combined1-socket` and `independent-combined2-socket`. The corrected Camera study uses a different plan. Its results are in `mount-intervals.csv` and compute evidence in `mount-coverage.csv`. Its comparison sheets show the area-based rise consistently for the human and generated layouts.

The 17 joins in `grade-joins.csv` verify that submitted parent files and artifacts match across primary and edit cohorts. No whole cohort had a common two-pitch comparison including the human. The flag `same_electric` requires a shared grid before it tests equality, so a false flag on these rows indicates missing support. It does not signal numerical disagreement.

## Compute and ordering experiment

Independent grading has different costs from the portable reviewer. Primary jobs retain the frozen grid selector. Secondary studies can use R14's exact, source-pinned single-cell specialization and emit a separate acceleration receipt. `grade_dc_prefill.py` overlaps the frozen FV work for new child artifacts with primary solves. `grade_novel.py` does the same for distinct field probes. Any cache hit must match the frozen input and program hashes. Prefill costs are separate from the later cache verification. The observed high-water marks are per worker.

The 24 new Socket FV receipts cost 19,720 CPU s in `prefill-timing.csv`. [grade_preprobe_audit.py](grade_preprobe_audit.py) checks the precomputed child meshes, pitch, window, probe and roster against the final grade in `preprobe-timing.csv`. This covers 32 Video probes and five additional Socket probes, costing 4,403 and 1,350 CPU s respectively. The wall clock value repeats once per batch and should not be summed across rows. In `grade-coverage.csv` the Video row already includes its precomputed work. The second targeted Socket field stage found every requested probe in cache, so the five precomputed child measurements there must be counted separately. The largest reported absolute KCL and energy residuals across the 13 coverage records were 8.62e-13 and 8.88e-13 or less. Small algebraic residuals alone do not establish geometric convergence.

The first newly computed Socket edit was profiled with cProfile. Of 1,550 s end to end, 1,450 s were inside the sparse direct solver and 89 s in sheet assembly. In an isolated diagnostic, [grade_order.py](grade_order.py) replaced only MMD_AT_PLUS_A with COLAMD. Sparse solve time fell to 29.47 s over the same 32 linear systems. Total FV time fell from 1,546.91 to 112.53 s. Across 24 phase/contact samples there were the same four held samples, identical graph sizes, maximum scaled change 4.73e-12 for loss, drop and sense voltage, and maximum residual 3.03e-12. `order.csv` binds this test to the source. The baseline was profiled and both runs shared a loaded machine. This single example motivates testing ordering on more fixtures. No official interval or outcome relies on this change.

