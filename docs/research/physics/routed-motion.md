# M19n.24 moving a routed specialist

The placement operator translates the complete held group and all its
owned copper. It stretches the attached host segments. Source locks,
mechanical interfaces, private switching branches and explicit fixed
agreements constrain the move. The proposed direction comes from the
derivative of incident trace resistance, with branch weights from field
feedback when supplied. The operator tries rotated and shorter steps,
checks the swept clearance and same-net contacts, then writes through
KiCad. The first prototype checked only component clearances. All three
proposed translations failed DRC. Adding actual copper obstacles and
matching zone names and polygons separately from overlapping host feed
pours yielded six DRC-clean moves. The boost case had no eligible move.

The normal member screen still checks mechanical clearance, specialist
retention, refill, connectivity and via-plane contacts. The placement
estimate proposes motion. Electrical acceptance needs the routed board.
The local allocator can request placement, vias, copper or return access,
and records which operator actually produced the candidate. The host
router remains available when given a routing budget.

## Matched local trials

The comparison used one trial of each operator per known host with a
fresh interpreter per trial. The parent and seed were fixed, the arm
order rotated. Each trial includes screening and a second KiCad refill,
DRC, connectivity and specialist geometry check. CPU includes interpreter
startup and completed child processes. Parent re-evaluation was shared.
The saved checkpoints count a trial only if its full cost fits. This
compares first results and does not estimate sustained search throughput.

| Requested edit | Clean edited boards | Completed clean edits by 30 CPU s | Median CPU s per clean edit | Lower DC loss at screen |
| --- | ---: | ---: | ---: | ---: |
| Placement | 6/7 | 5 | 13.58 | 3/6 |
| Via movement | 6/7 | 5 | 16.67 | 2/6 |
| Copper | 7/7 | 5 | 20.37 | 7/7 |
| Return access | 7/7 | 5 | 17.19 | 7/7 |

Every clean edit fit within 60 CPU seconds. The table below shows
`loss.copper` in mW at that cutoff. A dash means no eligible edit. Some
differences are smaller than the rounding precision.

| Parent | Original | Placement | Via | Copper | Return access |
| --- | ---: | ---: | ---: | ---: | ---: |
| boost5 | 0.2307 | — | 0.1890 | 0.1682 | 0.2307 |
| buck5 | 5.4757 | 5.3648 | 5.4757 | 5.3885 | 5.3750 |
| buck6 | 7.3979 | 7.3825 | 7.3979 | 6.8673 | 7.3910 |
| north | 20.3627 | 20.4206 | 20.8043 | 10.4187 | 11.7390 |
| right | 4.0192 | 4.0294 | 4.0192 | 3.8742 | 4.0191 |
| shift | 12.7584 | 12.7734 | 12.7584 | 9.5787 | 9.3997 |
| wide | 20.3300 | 19.9133 | — | 10.2749 | 11.9574 |

All 33 points survived pointwise screening within their respective
boards. This many objectives do little pruning. A trace resistance gain
was particularly weak as a predictor of delivered placement improvement.
Compare refined fields before drawing conclusions about direction or
any gain smaller than the observed grid sensitivity. These are early
screening estimates on related host families. They cannot establish
converter efficiency, manufacturing yield or general Pareto preservation.

On Linux, supply the parent directories containing `member.json`,
`out.kicad_pcb` and the matching offers. The source and dispatch files
must be adjacent to the parent directories.

```sh
python tools/research/converter/motion24.py TRIALS PARENT1 PARENT2 --seed 2309 --seconds 30 60 120
```

Each output directory includes the independent DRC reports, scored
boards, CPU and wall costs, matched deltas and failed proposals.

## Refinement replay and operator value

Use the original trial directory for input. Keep a distinct directory for
matched copies. The read-only mode reports every incomplete host as pending.
A completed host needs a complete promotion receipt, independent DRC results
bound to the same board bytes, the original operator statuses, all verified
outputs and the full per-mesh coverage. The replay maps incumbents by board
digest because parent tags vary. It checks the retained specialist identifiers,
reconstructs numerical envelopes and tests every removal witness independently
of the selection code.

```sh
python tools/research/converter/refine_motion24.py TRIALS MATCHED --out summary.json
python tools/research/converter/refine_motion24.py TRIALS MATCHED --resume --out summary.json
```

The second command runs missing host refinements sequentially on Linux.
It reuses validated completed hosts and will refuse mismatched evidence.
A directory with intact inputs but no promotion receipt restarts the host
solve. An interrupted in-memory matrix solve cannot be resumed. The Linux
writer lock prevents concurrent runs of this tool. A separate guard detects
the original `refine.py` in the same working directory targeting `matched`.
Keep the same frozen model code and environment for a resumed campaign.
A matching board digest cannot establish that the numerical implementation
has stayed the same.

### Interpreting the summary

- Compare the original 0.42 mm board screen against the finest unshifted
  board pitch available for **all** verified layouts of that host. Cell pitch
  is half the board pitch. The paired deltas include each common pitch.
- Agreement and reversal count strictly signed changes from the parent.
  Ties on either side are reported separately. A tiny floating-point
  change can have a sign without establishing a physical improvement.
- An interval win requires the edited upper bound to be below the parent
  lower bound. A stable win additionally requires both layouts to reach
  confirmation without failing the instability check. These are empirical
  discretization checks on the same solver. They cannot bound modeling error.
  New receipts list `monitored_axes`. The replay keeps earlier excursions
  for those axes. Legacy receipts, including the boost5 run below, did so
  only for DC loss, loop inductance and peak pickup.
- Marginal benefit on an axis is the increase in the best nominal value
  if that operator's edit is removed, holding the other choices fixed.
  A positive contribution names a unique minimum. No preferences or trade-off
  weights are assigned. Tiny positive contributions still need interval checks.
  CPU totals include failed proposals and exclude the shared parent evaluation
  and subsequent verification. They describe first attempts only.
- `missed_by_screen` checks the common-pitch point frontier against the original
  point frontier. `lost` checks it against the uncertainty-aware retained set.
  A second, diagnostic projection uses only DC copper loss, loop inductance
  and peak pickup. No production ranking axes are removed.

The 33 original layouts all survived screening on the complete objectives.
The diagnostic three-axis screen kept just 14. These axes are diagnostic only. All six accepted placement proposals
had positive incident-resistance proxy gains. Translation magnitudes were
5.44, 33.17, 92.23, 18.16, 24.81 and 59.39 µm for buck5, buck6, north, right,
shift and wide respectively. Even the largest was smaller than the initial
210 µm local pitch. This motivates checking grid sensitivity instead of
interpreting the sign of a single coarse solve as physical evidence.

### First completed refinement, boost5

The first host took 2,752 wall seconds to refine four boards using 50
coverage receipts across pitches and grid origins. Each had unshifted
0.32, 0.24, 0.18 and 0.14 mm results. The original DC screen had
predicted a 41.71 µW decrease for the via edit. Its nominal decrease
shrunk to 3.54 µW on the 0.14 mm grid. Geometry alone gave no reliable
magnitude estimate.

| Edit | DC improvement at 0.14 mm (µW) | Diagonally shifted improvement (µW) | Empirical interval for improvement (µW) | Screen vs fine signs agreeing / non-tied |
| --- | ---: | ---: | ---: | ---: |
| Copper | 38.63 | 38.12 | 19.43 to 56.10 | 8/12 |
| Via | 3.54 | 3.42 | −12.74 to 18.99 | 10/12 |
| Return access | 0.0084 | 0.0063 | −17.44 to 17.45 | 9/9 |

The incumbent was 212.72 µW on the finest unshifted grid. Removing
copper growth raised the best remaining DC estimate by 35.08 µW.
Via movement uniquely minimized nominal pickup and loop inductance
but their interval comparisons overlapped. Return access had no
unique minimum. Placement had no eligible edit. Across the three
edited boards, 27 of 33 non-tied axis changes agreed in sign, six
reversed and nine additional comparisons had a tie. These counts
describe related observations within one host.

All four candidates survived the full screen, finest point frontier
and independent interval witness check. The three-axis projection
kept copper and via edits at both resolutions. The automatic compromise
was copper. **All four were numerically unstable** under the grid
challenge. The shifted supply peak, AC copper loss and cable common-mode
voltage escaped their previous envelopes on every candidate, as did
rail drop on the via edit. The DC improvement for copper was separated
on that axis alone. The multi-axis result cannot support eliminating
the other candidates. The six other hosts are excluded from these
refined counts until their own receipts exist.

## Completed historical motion cohort

The remaining six hosts have now finished. The independent reanalysis
of final26/matched in completed138.json covers seven hosts, 33 members
and 26 edits. The fine reference here means the 0.14 mm nominal sample.
It is a numerical comparison, without a ground truth measurement.

| Host | Incumbent DC µW | Lowest sampled DC µW | Edit | Unstable / members |
| --- | ---: | ---: | --- | ---: |
| boost5 | 212.7 | 174.1 | copper | 4 / 4 |
| buck5 | 5465.8 | 5286.1 | copper | 5 / 5 |
| buck6 | 6602.3 | 6095.1 | copper | 5 / 5 |
| north | 20621.4 | 9774.8 | copper | 5 / 5 |
| right | 3856.4 | 3750.0 | copper | 5 / 5 |
| shift | 12365.5 | 9288.4 | return access | 1 / 5 |
| wide | 20323.4 | 9182.6 | copper | 4 / 4 |

197 axis changes agreed in direction, 67 reversed and 78 had a tie.
All 33 survived the full screen and point frontier. This is weak
discrimination. A three-axis projection lost four of its own 17 fine
frontier members, including the lowest-loss buck5 copper edit. Never
prune the original archive based on that projection. Copper supplied
a unique minimum on at least one axis in 7/7 attempts, return access
in 6/7, placement in 5/6 and vias in 2/6. Keep all four operators.

### Why the buck5 placement still cannot be ranked

A separate fixed-window U1.4 study held electrical drive constant.
Deltas are placement minus incumbent. The second sample shifts both
axes by half a cell.

| Method | Pickup µV nominal / shifted | DC µW nominal / shifted |
| --- | ---: | ---: |
| 0.14 mm, 4 × 4 | −59.82 / +196.98 | +0.51 / −36.32 |
| 0.10 mm, 4 × 4 | −266.48 / +85.71 | +231.31 / +153.85 |
| 0.14 mm, 8 × 8 | +7.50 / +265.40 | +14.29 / +2.93 |
| 0.14 mm, clipped areas on common cells, frozen labels | −62.90 / +199.30 | +1.87 / −27.09 |
| 0.14 mm, clipped areas including occupancy | −4.97 / +181.49 | +17.75 / +1.87 |

The edge quadrature settings are separate from thickness subdivisions.
All 16 nets remained connected. Logical terminal residual stayed below
1.7e−16 A. The 0.10 mm magnetic contribution changed by −104.61 versus
+43.80 µΩ while the shared term changed by +9.32 versus +7.53 µΩ.
Exact clipping changed hundreds of occupied cells with zero terminal
cell changes. The fixed-label control indicates sensitivity to which
cells are admitted and the resulting discrete construction. Small
algebraic residuals did not bound the error. Keep exact coverage
opt-in and test physical face connectivity before ranking this pair.

## Physical faces, independent single-layer control

fa1ea03a adds an opt-in hybrid finite volume reference with common
conducting faces and small cut-cell merging. Thirteen tests include
rotated 4 × 0.45 and 0.08 mm strips, a 2 µm insulating slit and a
quarter annulus. Worst errors across refinement levels were 1.293%,
0.373% and 0.101% at 0.25, 0.125 and 0.0625 mm pitch with merge
fraction 0.15. The independent cut140 control compared four buck5
single-layer two-terminal nets (LED1, LED2, J3.1, J4.1) with ideal
boundary contacts against triangular FEM. Both nominal and diagonal
grid phases conserved current at each pitch (24/24, versus 23/24
unmerged). At 0.14, 0.10 and 0.07 mm, worst disagreement fell from
2.194% to 1.394% to 0.880%, mean from 1.401% to 0.937% to 0.592%.
Maximum phase spread was 0.418%, 0.414%, 0.264% of reference.
This does not settle multilayer pickup, cancellation or rankings.
The production mesh and uncertainty policy remain unchanged.
