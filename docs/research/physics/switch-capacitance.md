# Switch-node extraction and grid sensitivity

The rail30 archive contains four promoted layouts and the incumbent. All five
failed the original overshoot holdout. The archived check did **not** monitor
switch-node charging loss. Its independent pitch samples still expose a large
change at 0.14 mm. The probes below used an isolated copy of final-p0 with
KiCad-refilled copper, two layers, a 1.51 mm dielectric and relative
permittivity 4.5. They do not constitute a new frontier comparison.

## Geometry ordering

At 0.32 mm the same set of polygons gave 4.301149, 4.370883, 4.421155 or
4.490851 µW depending on the order of the four net entries in the refill
dictionary. Disjoint pieces can each cover the same fraction of one raster
cell. The last piece painted owns that cell. The archived run and the first
independent replay happened to choose different winners.

BoardMesh now orders refill groups by layer and normalized polygon geometry
before adding tracks, pads and vias. The net name breaks exact geometry ties.
All 24 permutations of the real refill now produce identical net indices,
labels and coverage, with 587.336 fF and 4.370883 µW. This resolves the
reproducibility problem. Refinement is still needed to resolve a gap narrower
than one cell. The synthetic regression also reverses polygon winding, changes
island order and renames nets.

## Electrostatics

The legacy operator spreads a panel's charge over a full square even on a
partly covered edge cell. For a panel of pitch p and recorded fraction f,
the optional model uses the singular self potential of a square of side
p√f. Its change to the elastance matrix is a nonnegative diagonal term
P_self × (1/√f − 1), preserving symmetry and positive energy. Mutual terms
and smooth dielectric image terms retain their original resolution. A forced
cell with no recorded area keeps its base panel and is counted. Centerline
traces marked as full cells still need separate width-aware treatment.

The same board window and two through-thickness subdivisions were used for
each pitch. The shifted sample translates both horizontal coordinates of the
window by half a cell. Values are full Maxwell diagonals in fF.

| Pitch in mm | Full panels | Area correction |
|---|---:|---:|
| 0.32 | 587.336 | 498.859 |
| 0.24 | 590.519 | 517.865 |
| 0.18 | 571.069 | 513.980 |
| 0.14 | 512.825 | 492.288 |
| 0.14 shifted | 541.174 | 502.806 |
| 0.11 | 537.280 | 510.952 |
| 0.09 | 533.112 | 508.372 |

The four original pitch samples span 77.694 fF with full panels and 25.577 fF
with the correction. Shifting the finest original grid changes the result by
28.349 and 10.518 fF respectively. The corrected 0.14 mm sample still falls
below all three coarser values. The two finer meshes do not establish an
absolute reference for this PCB. The corrected solver checked the actual
relative potential residual after convergence, at most 9.59 × 10⁻⁷ here.
This controls the linear solve only.

For an independent check, a thin isolated disk in air has C = 8 ε₀ R. At
R = 2 mm, worst absolute errors over four diagonal phases at pitches 0.5,
0.25, 0.125 and 0.0625 mm were respectively 3.83%, 3.35%, 1.29%, 0.63%
for full panels and 2.99%, 0.97%, 0.43%, 0.13% with the correction. Some
individual coarse phases still favor full panels.

Use `capacitive.couplings(..., area_panels=True, report=receipt)` and the same
option for `capacitive.world`. The new mode is opt-in. The full charging
capacitance is `receipt["self_F"][net]`. The sparse circuit list leaves out
mutual terms ≤10 fF. Summing that list with the world row sum undercounts
charging on other boards even though all three mutual terms exceeded 10 fF
here. The historical objective uses ½ C V² f with 3.15 V and 1.5 MHz here.
This is a per-cycle charging proxy. Recoverable edge energy and waveform
dependence require a switching model.

## Why overshoot moved

The independent host replay exposed two inductances for the same loop.
The archived overshoot used stored energy on the global raster. Its edge
term L I_off / t_i supplied 99.4% of the typical peak at each pitch. The
separate hot-loop objective used a local window at half pitch, plus a
coarse board-minus-window truncation correction. No injected current was
dropped in the four local solves.

| Global pitch in mm | Global L in nH | Local raw L in nH | Correction in nH | Corrected L in nH | Global peak in mV | Local peak in mV |
|---|---:|---:|---:|---:|---:|---:|
| 0.32 | 1.3226 | 1.3590 | −0.0225 | 1.3364 | 13.636 | 13.8 |
| 0.24 | 1.3082 | 1.3148 | −0.0869 | 1.2279 | 13.488 | 12.7 |
| 0.18 | 1.3414 | 1.2990 | +0.0040 | 1.3030 | 13.831 | 13.4 |
| 0.14 | 1.4095 | 1.2865 | −0.0014 | 1.2852 | 14.533 | 13.3 |

The recorded local peaks were rounded to 0.1 mV. The two inductances explain
the apparent disagreement between loop and overshoot trends. A phase offset
between global and cropped grids can enter the truncation correction. Use
the same grid origin when comparing equal-pitch domains, carry the unrounded
local peak with its extraction evidence, and retain the global result for
comparison. A class prior for switching time remains a separate uncertainty.

## Coarse-window alignment experiment

For a board grid with origin o and pitch p, take the floor of (a − o)/p for
the lower crop edge and the ceiling of (b − o)/p for its upper edge. Clip
the resulting grid lines to the board window. The hot-loop correction now
uses these covering cells for the coarse solve, reported as
`window.coarse_box`. The original placement-defined fine window, skin
calculation, open-loop checks and rules for growing the window remain in
force. The correction remains signed. A small result is plausible when
little current leaves the window, but zero is not an objective.

The paired probes below changed only the coarse crop. Each entry is the
whole-board inductance minus the cropped inductance in nH at the same pitch.
The rail30 calculations used the archived global values rounded to four
decimals. The up3 boost used a fresh whole-board solve with the same two
bands as its crop.

| Pitch in mm | rail30 original | rail30 aligned | up3 original | up3 aligned |
|---|---:|---:|---:|---:|
| 0.32 | −0.02251 | −0.00050 | +0.12596 | +0.09206 |
| 0.24 | −0.08688 | −0.00478 | −0.00824 | −0.00045 |
| 0.18 | +0.00403 | −0.00511 | +0.03908 | −0.00044 |
| 0.14 | −0.00139 | −0.00540 | −0.00891 | −0.00041 |

The aligned rail30 estimate progressed through 1.3585, 1.3100, 1.2939 and
1.2811 nH. Its changes shrank with pitch. The 0.32 mm up3 result remains
an outlier and needs a finer mesh. Comparing labels against the corresponding
global raster slice gave an exact match at all four pitches for rail30 and
at the three finer pitches for up3. At 0.32 mm the up3 crop contained 23
extra GND cells, including 16 in its interior, each covered by 1/16 to 3/16
copper. These differences persisted with topology repair disabled. The
connectivity rescue in `Mesh.paint_connected` can include lightly covered
cells when clipping a pour splits its raster. Phase alignment alone cannot
ensure identical connectivity. A future direct crop of the global cell
labels should retain explicit boundary and connectivity checks.

Separate paired calls through `cell_rows` at 0.24 mm reproduced the original
fine window, cell count, raw L and R on both boards. No injected current was
dropped. In the table, L is in nH and R in mΩ.

| Board | Fine cells | Raw L / R | Old corrected L / R | Aligned corrected L / R |
|---|---:|---:|---:|---:|
| rail30 final-p0 | 20,680 | 1.3148 / 4.2693 | 1.2279 / 4.1486 | 1.3100 / 4.2536 |
| up3 | 29,694 | 2.5659 / 9.4333 | 2.5577 / 9.5312 | 2.5654 / 9.4293 |

For rail30 a separate full-board skin-on solve at 0.12 mm gave 1.32637 nH
and 4.33380 mΩ. At this one pitch the inductance discrepancy fell from 7.4%
to 1.2% and the resistance discrepancy from 4.3% to 1.9%. Matching the fine
window phase as well gave 1.32635 nH and 4.33367 mΩ in a diagnostic run.
That comparison shares the reference grid's raster bias. At 0.16 mm the
full-board reference was 1.37068 nH and 4.57976 mΩ. The coarse-only fix
improved L but worsened R there, from 4.4438 to 4.2190 mΩ. A full-domain
solve on one phase checks truncation, not physical accuracy.

Run the focused checks from the engine directory with
`pytest haslam/tests/test_em_fill_order.py haslam/tests/test_excite_cap_panels.py haslam/tests/test_excite_hotloop_phase.py`.
