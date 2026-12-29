# Assisted copper planning on released R9 starts

See also the [signed harmonic screen measurements](harmonics.md) for the independent field comparison.
The [first-edit continuation experiment](continuation.md) covers model handoff, layer permissions, rejection recovery and the three native pilots.

This is an engineering replay. All six board families and both seeds were visible during development. No new model sessions ran for this comparison. A separate referee can rescore the saved boards using independent meshes and currents.

## Experiment

Start from each released board, check request and explicit set of terminal loads. Generate alternatives entirely in Python with the ordinary reviewer at a 0.5 mm pitch and refinement enabled. The host may optionally take three proposed edits through a separate native check on copies. Keep the original board available on each side. Compare the portfolio recommendation against both the three-slot R9 automatic control and the archived unaided retry selection for that exact input. The latter has its own authoring budget and is not a timing control.

The new option starts with the leading automatic edit. If the designer also supplies an edit, retain that projection separately and try an additional child respecting its pours. The planner can add a free-sided shoulder around a narrow channel, widen toward a plated terminal, or propose a bridge on the other face. Require a landing for each one-ended span. Treat a requested new layer connection as a port on the current-carrying mesh. Compute the interaction between ports and update remaining savings after each insertion. The physical model, footprint permissions and available space determine the candidate locations. A thinner signal route is not automatically eligible for widening.

The fast score assumes frozen current shapes for the pulse scaling and area scaling for hard-edge switching charge. Actual drills, access arms, annuli, pours and disturbed return sheets enter new solves on a clipped preview. Saved fills are predictions after an edit. Recompute on the realized copper before choosing. An exposed, unmodeled return, uncertain custom rules or unresolved switching excitation can prevent a proposal. Inspect the reported reason.

## Results

Numbers are mW at the refined sample. The layout subtotal consists of probe copper loss, incremental switched copper loss and hard-edge charging loss. It excludes component dissipation and converter control losses. The two direction columns use per-net mesh envelopes. Overlap is inconclusive. Contact counts include only the additional contacts proposed by the transfer step. They are a manufacturing trade and exclude pre-existing vias and any vias inherited from the R9 edit.

| Start | R9 | Unaided retry | Augmented | vs R9 | vs retry | Selected | Contacts tried in augmented child |
| --- | ---: | ---: | ---: | --- | --- | --- | ---: |
| lift-9031 | 8.3594 | 11.83 | 8.1826 | overlap | lower | channels | 18 |
| lift-9173 | 20.728 | 16.1 | 17.645 | lower | higher | channels | 15 |
| r9cap-9031 | 2.2869 | 1.9338 | 1.6353 | lower | lower | channels | 3 |
| r9cap-9173 | 2.8402 | 2.5987 | 2.61 | lower | overlap | channels | 10 |
| r9coach-9031 | 0.24816 | 0.24128 | 0.2406 | overlap | overlap | channels | 10 |
| r9coach-9173 | 0.25231 | 0.2978 | 0.20909 | lower | lower | channels | 9 |
| r9desk-9031 | 0.7365 | 0.77093 | 0.7365 | overlap | overlap | control | 22 |
| r9desk-9173 | 0.82067 | 0.83399 | 0.81603 | overlap | overlap | channels | 12 |
| solar-9031 | 0.1093 | 0.13245 | 0.10392 | lower | lower | channels | 4 |
| solar-9173 | 0.15363 | 0.1153 | 0.12602 | lower | higher | channels | 6 |
| led-9031 | 0.031392 | 0.037136 | 0.030146 | overlap | lower | channels | 2 |
| led-9173 | 0.07156 | 0.08909 | 0.066628 | lower | lower | channels | 1 |

The ten primary starts exclude the supplementary LEDs. Compared with R9, nine nominal subtotals decreased, one selected the same edit, and the median paired change was −6.51%. Six mesh envelopes were lower and four overlapped. The original R9 winner remained in the three-slot portfolio on all twelve starts. The Desk 9031 transfer would have made the subtotal worse. Keeping the prior choice mattered.

Against the ten unaided retries the median paired subtotal change was −3.31%. Seven nominal results improved, four envelopes were lower, four overlapped, and two were higher. Median paired changes in probe DC loss, maximum voltage drop and the largest monitored switch-to-victim capacitance were −20.54%, −28.18% and −16.01%. Individual metrics can worsen. A capacitance estimate is not a noise voltage or radiated emissions result. The transfer prediction agreed with the direction of realized change versus its own parent in nine of ten cases. Its median absolute relative subtotal error was 5.35%.

The separate finite-volume DC check on the ten matched pairs found seven lower losses, two higher and one unresolved. The two higher DC results were Lift 9173 (+3.085 mW at the land boundary) and Solar 9173 (+0.0094 mW). Do not interpret this cross-check as a measurement of switching energy or hardware performance.

## What the checks establish

The archived native comparison staged separate copies and checked all tracks with KiCad 10.0.9 after refill and save. The input project, rules, protected assembly, requested net assignments and route inventory were checked after the editor wrote each board. All 36 augmented-menu trials were refilled with zero reported errors and zero opens. The reviewer reported no missing electrical measurements on the declared cases.

Native warnings remained on all boards. Across the 36 trials there were 516 library-footprint warnings, 312 silkscreen overlaps, 204 silkscreen-over-copper warnings, 144 silkscreen edge-clearance warnings and six text-thickness warnings. None of the selected winners changed the native warning count from its parent. In 27 trials a same-net ground contact lay near the geometric resolution limit. Each had another finite path. Ideal point contacts can still understate resistance.

The land-balance screen flagged at least one attachment on every trial. All twelve selected boards had additional attachment flags relative to the unedited input. Compared with the R9 winner, the number went up in three cases, went down in one, and stayed equal in eight. Four winners had one additional ground contact warning compared with the unedited input. Preserve the parent and check specific flags before adopting any alternative.

### Reflow experiment

For the 36 previously checked edits the standalone reviewer applied the same two-terminal attachment model to its clipped preview and the archived realized copper. All 36 sets of flagged references matched. The largest disagreement in modeled worst two-land reflow imbalance was 0.0021 K. This calibrates the geometry preview only on this small development set. It does not validate the oven model or predict assembly yield. Copper plating, package data, paste volume, mask geometry, other heat sinks and the actual reflow profile still matter.

The optional alternative changes only **proposed, non-switching rail pours**. It compares the exits on both sides, reserves an aperture around a more heavily attached side, preserves tracks and drill access, then recalculates both thermal imbalance and the operating loss screen. It never edits the designer's projected request or supersedes the original transfer. The counterpart is linked in the trial table.

Three strategies were tried on the same development starts. Reserving only terminals absent from the explicit drive patterns reduced the estimated electrical cost but found fewer useful alternatives. A larger setback around every flagged land sometimes lost too much active copper. The retained method uses the measured outer contour and board process dimensions, removes ineffective trims and checks for new isolated pour fragments after clipping and printable-width opening. Removing material from a valid single polygon alone did not prevent those fragments.

On the twelve generated transfers the last strategy staged twelve additional offline choices. It changed the predicted flag count from 37 to 17. The median paired reduction in worst modeled reflow imbalance was 2.11 K. The median paired increase in estimated operating subtotal was 0.74%, with a maximum of 4.92%. Median forecast and sibling-generation CPU times were 0.22 s and 1.00 s with the parent sheet solves warm. No additional projected islands were observed. Four transfers already contained an isolated projected piece and need an actual refill to resolve it. These are **preview measurements only**. The extra choices are outside the native three-slot results above.

| Transfer start | Flags before → after | Worst reflow imbalance before → after (K) | Estimated operating subtotal change |
| --- | ---: | ---: | ---: |
| lift-9031 | 1 → 0 | 5.23 → 4.02 | ≈0% |
| lift-9173 | 1 → 0 | 8.06 → 2.98 | +0.01% |
| r9cap-9031 | 4 → 3 | 4.24 → 4.24 | +1.50% |
| r9cap-9173 | 4 → 2 | 4.22 → 3.35 | +4.92% |
| r9coach-9031 | 3 → 2 | 3.50 → 3.50 | +0.95% |
| r9coach-9173 | 3 → 1 | 4.38 → 1.35 | +1.54% |
| r9desk-9031 | 2 → 1 | 5.31 → 3.38 | +0.91% |
| r9desk-9173 | 4 → 2 | 5.69 → 1.92 | +0.42% |
| solar-9031 | 5 → 2 | 5.51 → 1.53 | +0.37% |
| solar-9173 | 3 → 1 | 6.30 → 1.70 | +0.09% |
| led-9031 | 3 → 1 | 4.03 → 1.73 | +0.56% |
| led-9173 | 4 → 2 | 3.49 → 3.49 | +1.05% |

For a transfer inspect `estimated_reflow.available`, `new_flags`, `cleared_flags` and the before and after `nominal_K` and `worst_K` fields. Operating copper rise is separate. `reflow_alternative.id` identifies the optional sibling. Its `layout_change_uW` or `probe_change_uW` is a change against that transfer. An incomplete or mismatched assessment is reported as unavailable.

## Runtime and memory

The pure speed comparison used the integrated planner before and after the reuse changes. Each run started from the same analysis report with the three sheet caches cleared. The benchmark timed proposal generation, excluding board loading, original inspection and the optional external validation. Each measurement ran in a fresh process. Pair order alternated and both sides ran serially on the same CPU. Peak RSS is for that process.

| Twelve starts | Before | With exact reuse |
| --- | ---: | ---: |
| Median CPU time | 17.93 s | 16.27 s |
| Sum of CPU times | 228.29 s | 199.09 s |
| Median wall time | 20.93 s | 18.27 s |
| Median peak RSS | 129.4 MiB | 137.2 MiB |
| Sheet solves | 909 | 877 |
| Mesh assemblies | 656 | 625 |
| Triangulations | 794 | 749 |

The median paired CPU reduction was 10.97%. CPU time fell on all twelve starts. Wall time fell in ten, with a median paired reduction of 15.44%. Peak RSS rose 4.24% on the paired median. Digests of the complete serialized menus matched on every start before adding the new reflow annotations and extra option. A simultaneous paired run on shared workers showed more timing scatter.

The profiler pointed to repeated copper geometry and pulse solves. The speed changes share immutable input RMS drive rows within one request, key bounded geometric operations by ordered operands and precision, and query a conservative obstacle window around each via before applying the original physical checks. An unfed bridge retries before pricing unrelated rails. Child solutions still use the changed copper. Increasing the cross-request field cache sizes alone had little effect and consumed more memory.

For context, before those speed changes the fully integrated command including inspection and refinement took a median 18.87 s on the shared machine. Checking the three alternatives and input through the separate editor host, including electrical comparison, took another 38.80 s. These are separate runs with different concurrent workloads. Do not add them to the isolated measurements above.

## Compact switching and a thermal contrast

A fourth optional trial keeps all three established shortlist entries. The first new experiment holds the switch island, while preserving the candidate supply and return geometry. Other samples reuse the authorized branch width or limit a pour to a current-following corridor inside the existing switch envelope. DC and commutation amplitudes contribute through their separate squared currents. The contrast looks for conductor savings above the chord joining held and full growth. This chooses a place to sample on the trade curve. It does not choose a final design.

With an explicit operating heat scenario, the screen estimates where added sheet conductance can spread heat. For thermal stiffness K, fixed heat vector p and temperature rise T, the directional derivative of pᵀT is −Tᵀ(dK)T. Integrating that sensitivity over the actual new copper measures potential spreading. It can move the sample only when it preserves both the original electrical benefit and the predicted spreading benefit. Then the reviewer recomputes operating heat on the selected clipped geometry. The slope is not a temperature. Assembly reflow and steady board heating remain separate.

On the twelve released R9 starts, substituting the contrast for the old third slot improved projected loss and peak rise in ten cases each, and reduced injection on nine of ten covered victim circuits. The reflow warning count fell from 36 to 22. Other axes got worse on some layouts. The eight-axis nondominated union across the input, first three trials and the contrast contained 56 choices. The original input plus three retained 44. Substitution retained 45, including a 3.79% regression in the best available loss on one start. Appending the option retained all 56. These are point-estimate comparisons of projected copper. Assess final dominance with the actual refill and independent meshes.

A separate check compared the clipping predictions with 24 archived native refills using matched electrical meshes. Median absolute errors were 0.028% for the loss subtotal, 0.053% for peak board rise and 0.024% for carrier area. The largest errors were 0.23%, 0.26% and 0.93% respectively. Victim injection had a 0.068% median error on the 20 covered cases but a 20.1% worst error. This measures how accurately the clipping resembles realized geometry with the same reviewer. It does not validate the field model itself or establish clearance on a new geometry. The operating heat comparison used the declared still-air scenario of 25 °C, two exposed faces at 10 W/(m² K), and copper heating only.

## Replay

The developer helper takes a directory per **released** start with `board.kicad_pcb`, its matching project and custom rule files, `loads.json` and `r9.json`. Supply the installed review wheel in the active Python environment. The reviewer needs no running editor. By default this produces a report, equal-length shortlist IDs and timing, without editing the input or launching the host.

```sh
python -I tools/review/campaign/r10/copper/replay.py \
  /path/to/released/start-a /path/to/released/start-b --out replay-results
```

Each output directory must be new. Change the check filename with `--checks`. The default `--count 3` matches the engineering runs. To avoid duplicate evaluation, the helper obtains the control order by removing transfer proposals from the same menu. The original measurements above used separate R9 and R10 runs.

The optional external validation path is separate from the wheel. Only an explicitly supplied `--kicad-cli` absolute path opts in. The helper then requests the union of unique shortlist IDs once and reports both arms from those measurements. Each arm retains the input, unavailable rows, mesh-aware recommendation and frontier. The nominal minimum is a diagnostic. Inspect the complete comparison, native warning locations, contacts, reflow, receiver coverage, return path and power dissipation before accepting any edit.
