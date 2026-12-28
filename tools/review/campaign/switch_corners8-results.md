# R8 switching costs on the fresh joint routes

The larger proposal put more copper on the switch node. In the ten
matched switching starts its modeled charging cost rose by a median
**7.37 µW** at the typical point. The corresponding median change in
harmonic loop dissipation was **−268.59 µW**. Worst feedback pickup
increased on three starts. Keep the return path, nearby signals and
assembly warnings in view even when the loss and drop estimates improve.

## What can be compared

The same seven boards were each routed with three seeds. Of 21 starts,
12 had a switching cell. Nine analog, linear and USB starts still
contribute to DC checks. On `buck6-211` and `buck6-347` the local loop
windows dropped some injected current. All the matched switching
comparisons below use the other ten starts across four boards.
The windows recorded `dropped_injection` of 0.00006 and 0.00003 for
seed 211, and 0.00002 on both grids for 347, in the input and both
original proposals. [The window calculation](../../../haslam/src/haslam/excite/hotloop.py)
reports the maximum fraction of absolute injected current missing from
its terminals over the bands, rounded to five decimal places. A zero is
therefore a reported zero. The incomplete loops remain outside field
comparisons even when the DC probes are available.

The [readback](switch_corners8.py) checks the saved card, proposal
order, board and rule hashes, the independent match, drive, observer
identities, grids and operating points. It takes **primary** from
`trial-01` and **compact** from the card's `without_compact_additions`
in `trial-02`. Compact may change the rest of the board. These roles
stay fixed even if the displayed alternative is another slot. No cold
observation selects a proposal.

For each start, a direction is strict only if the ranges across both
grids are disjoint. An overlap includes ties. Magnitudes use the finer
grid and subtract the named reference. The board pitches were 0.42 and
0.32 mm, with loop windows at 0.21 and 0.16 mm. The DC probes used 0.50
and 0.25 mm. The seven [field points](../../../haslam/src/haslam/excite/beliefs.py)
are typical at index 0, two Latin hypercube samples at 1 and 2, the low
and high vertices at 3 and 4, and two vertices chosen for the band at
5 and 6. The maximum reported here is the maximum over those seven.
Three route seeds share a circuit. The points and grids repeat a layout.
Counts describe that panel and do not establish a population success rate.

## First two proposals

Each row gives primary minus compact on the original 0.5.7 replay.
The median column uses one typical point per start. The counts cover
all seven pointwise comparisons for each of ten starts.

| Modeled change | Median µW | Lower | Higher | Overlap |
|---|---:|---:|---:|---:|
| Switch-node charge | +7.37 | 0 | 70 | 0 |
| Commutation loop AC copper | −268.59 | 63 | 0 | 7 |
| Loop energy dissipated at turn-off | −108.39 | 63 | 0 | 7 |
| Inductor ripple in copper | −2.08 | 70 | 0 | 0 |
| DC copper at modeled temperature | −5,083.21 | 70 | 0 | 0 |
| Switch charge plus loop AC | −258.12 | 62 | 3 | 5 |
| All four switching terms | −451.35 | 70 | 0 | 0 |
| Four switching terms plus field DC | −6,153.23 | 70 | 0 | 0 |

Three low-current points reverse the first two terms combined.
On `buck6-569` point 5, the difference is +5.06 µW at 0.20 A,
17 V and duty 0.98. On `down1-347` points 3 and 5 the differences
are +3.82 µW each at 0.155 A, 11.4 V and duty 0.377, with 1 ns
and 10 ns commutation times. The additional two switching terms
change the comparison at all three points.

Median switch capacitance changed by +0.117 pF. The refined window
changed by −5.19 mΩ at the fundamental and −1.29 nH. The inductance
used by the turn-off observer changed by −1.17 nH. Keep both inductances
distinct. [The evaluator](../../../haslam/src/haslam/excite/evaluate.py)
uses the board observer's inductance and the current at turn-off for
`loss.loop`. It uses the refined frequency-dependent resistances and
current harmonics for `loss.loop_ac`.

**What can be added.** Each subtotal adds watts at the same point and
mesh before taking any maxima, direction or median. `_dc_harms` uses
that point's cell conditions alongside its own sampled DC loads. The
observations here label `loss.copper` as DC only and use the copper
temperature correction. The [ripple calculation](../../../haslam/src/haslam/excite/ripple.py)
leaves out a cross term where commutation and ripple currents coincide.
These are partial model accounts. They omit device and other losses.
The independent probe sum uses a different drive. Leave that sum,
temperatures, pickup, overshoot and separate maxima outside the subtotals.

## Which capacitance and how many edges

For each switching conductor the [electrostatic model](../../../haslam/src/haslam/excite/capacitive.py)
excites its copper at 1 V with the other copper at 0 V. The archived
loss observer adds the Maxwell row sum to infinity, `world[sw]`, to
the retained outward mutual terms from that conductor. The threshold
is strictly greater than 10 fF. The optional full diagonal `self_F`
is unused in this path. Smaller couplings can therefore be missing.
The device-capacitance prior in the operating ledger is separate.

The model counts one dissipative hard turn-on per period. For a linear
capacitance the stored energy associated with a swing from zero to ΔV
is ½ C ΔV². Assigning one such loss per cycle gives ½ C ΔV² f, using the
point's `V_V` as the swing and `f_sw_Hz` as the repetition rate. This
calculation includes no second dissipative edge. For an ideal constant
capacitance fully charged and discharged through resistance, each hard
edge dissipates ½ C ΔV² and the full cycle dissipates C ΔV². Actual
voltage swing, switching topology, nonlinear capacitance and energy
recovery determine the appropriate treatment in another circuit.

Rebuilding the archived term from stored data agreed exactly for
**60/60 capacitances and 420/420 powers** on the original matched panel.
That is ten starts, three layouts, two meshes and seven power samples
per mesh. All 228 retained outward mutual terms exceeded 10 fF.
This checks arithmetic and scope. The files cannot recover omitted
couplings, validate the edge convention or establish measured efficiency.
Seven starts use assumed stackups, and three use the board file. Load
current and commutation time use priors on all four switching boards.
No external validation measurements accompany this panel.

The original switching rows have no explicit solver failure in their
notes. The recorded iteration counts apply to AC solves. The separate
[electrostatic iteration](../../../haslam/src/haslam/em/static.py)
targets a relative residual of 10⁻⁶ and returns its last iterate at 2,000
steps. This evaluation did not save those iterations or residuals. Its
capacitance convergence therefore cannot be verified from these files.
Two sampled pitches cannot establish spatial convergence either.

## Which public numbers help

The [proxy readback](switch_proxies8.py) compares changes within each
start and ranks those changes across starts using Spearman correlation
with midranks. For primary versus input the public probe loss and worst
drop both declined on 21/21 starts, as did the independent probes. Their
rank correlations were 0.999 and 1.000. Worst field DC loss declined on
19/19 starts where available, with rank correlation 0.853 to probe loss.

For primary versus compact across the ten matched switching starts,
the same-board column compares the order of changes between seeds of
one board. There are nine such pairs from three boards. These pairs
share starts. The single remaining `buck6` route has no partner.

| Public change | Field change | Rank correlation | Same order within board |
|---|---|---:|---:|
| Bypass drive resistance | Fundamental loop resistance | 0.988 | 9/9 |
| Bypass drive resistance | Worst harmonic loop loss | 0.939 | 9/9 |
| Aggregate probe loss | Worst harmonic loop loss | 0.006 | 7/9 |
| Bypass drive area | Refined window inductance | −0.467 | 4/9 |
| Switch area, overlap or plate estimate, each | Switch capacitance | 0.976 | 7/9 |
| Plate estimate | Worst switch charge loss | 0.224 | 7/9 |
| Plate estimate times ½ max(ΔV² f) | Worst switch charge loss | 0.927 | 7/9 |
| Plate estimate | Worst feedback pickup magnitude | −0.067 | 5/9 |

Use the resistance of a matching bypass drive as a loop clue. In the
12 switching starts the saved public comparison contains the resistance
samples for all 12. The original compact primary summaries mention it
on zero. Look for `drive_resistance_ohm/bypass` under each record's
`samples` in `trials/comparison.json`. Read both pitches. The area of
the drive can grow while inductance declines.

Switch copper area describes the footprint of copper. Opposite-layer
overlap only counts the area facing different nets on adjacent layers.
The public plate estimate applies dielectric permittivity and spacing to
that overlap. Drill and pad-envelope conventions can affect the reported
footprint. A correction to that area does not directly rescale the
opposite-layer estimate. The plate change was 39.4% to 78.7% of the
field capacitance change, with median 63.4%. Higher charge-loss rank
agreement after scaling uses the same voltage, frequency and mathematical
convention as the target, information that may be missing in practice.
Even an unchanged plate estimate can accompany greater capacitance, as
on compact versus input for `up3-347`.

The same distinction matters for an individual net. The geometric
plate facing `GND` increased on all ten primary versus compact pairs.
Its retained field mutual was strictly higher on six, overlapped on
two and was lower on two. On `up3-347` and `up3-569` the plate
increased by 48.56 and 50.65 fF, while the finer-grid mutual decreased
by 61.94 and 55.43 fF. A reported face identifies nearby copper. Its
plate estimate cannot establish the direction of coupling to that net.
The readback also tracks entries to and exits from the retained list.
An omitted pair has no recorded mutual value.

## Risks that a loss comparison misses

Worst absolute feedback pickup decreased on four starts, increased on
three and overlapped on three for primary versus compact. The increases
were `buck5-347` (+6.474 mV), `buck5-569` (+0.697 mV) and `down1-569`
(+14.453 mV). All three primaries faced only GND in the opposing-layer
report. [Pickup uses a separate transfer response](../../../haslam/src/haslam/excite/observe.py)
at a victim port. Screen that path separately. Worst common-mode voltage
between connector grounds also increased on `buck5-347` (+0.177 mV)
and `down1-211` (+0.064 mV). These modeled voltages cannot establish
emissions compliance. Of the overlaps, one worst pickup change and
three worst common-mode changes reversed sign between grids.

Worst overshoot decreased on nine and overlapped on one. Both proposals
still carry overshoot warnings on all three `down1` starts based on a
prior 16 V limit. Check the device rating and switching waveform. On
`down1-569`, primary increased the separate GND probe by 53.64 µW and
0.05364 mV versus compact at 0.25 mm despite better aggregate values.
Eight of the ten primaries gained at least one land-warning reference
relative to compact. These flags call for checking the assembly process.

## Switch-pour controls on the same routes

The 0.5.10 sweep repeats these starts. It adds three ways to handle
switch pours on the primary proposal. **Held** omits the new switch
pour. **Follow** and **bridge** use two different intermediate shapes.
Their non-switch editing instructions are fixed, as checked by
[the proposal audit](driver8_switch.py). Native refill can still move
other copper. Compare each against held to estimate the effect of
changing the switch pour on top of the primary's other edits. Compare
held against compact to expose what the two defaults change elsewhere.

The **middle** is the limited proposal named on the card before the
trials. It is bridge on ten starts and follow on `buck6-347` and
`down1-347`. It occupies `trial-03` on all twelve switching starts.
Its observations also appear in the corresponding mode comparison.
The readback counts each physical slot once in the charge check.
It never substitutes the winner or a different alternative for an
unavailable slot. The public recommendation was primary throughout
the switching panel. The displayed alternative was compact eleven
times and held once, on `buck5-347`.

The independent audit matched **99/99 copies**, comprising six slots
on each of twelve switching starts and three slots on each of nine
other starts. The switching input and original two proposals repeated
exactly on 72/72 field grids for the mesh, operating points, capacitance
records and observation values and scopes. All 36 paired worst DC
probe drops repeated at both resolutions. The largest change in their
aggregate probe power was 4.28 × 10⁻¹³ W. The two campaigns therefore
share evidence and must not be pooled as independent boards.

The same two `buck6` starts had incomplete drives on all six slots.
The remaining ten switching starts had six physical copies each. The
one-edge reconstruction matched **120/120 capacitances and 840/840
powers** with 443 retained mutual terms, all above 10 fF. The sweep
has no explicit solver failure notes on the switching rows. Its
electrostatic residuals remain unknown. The per-grid warnings are
preserved, including mesh sensitivity for a connector-ground observation
on `buck6-569` and the finer grid of primary `up3-211`.

### Which costs changed

The middle reduces charging cost versus primary on eight of ten starts
and overlaps on two. At the typical point, the four-term subtotal is
higher on seven and overlaps on three. Each median below is the finer-grid difference at the
typical point, in µW. The final two columns count lower / higher /
overlap across 70 matched operating points, including the typical points.

| Comparison | Charge | Loop AC | Four terms | With DC | Four terms, counts | With DC, counts |
|---|---:|---:|---:|---:|---:|---:|
| Primary − held | +4.18 | −57.84 | −209.39 | −3,460.84 | 52 / 1 / 17 | 70 / 0 / 0 |
| Middle − held | +1.52 | −13.30 | −88.34 | −2,470.68 | 47 / 0 / 23 | 70 / 0 / 0 |
| Middle − primary | −2.83 | +29.44 | +47.61 | +528.83 | 1 / 39 / 30 | 0 / 61 / 9 |
| Held − compact | +1.34 | −220.50 | −307.42 | −3,139.38 | 65 / 0 / 5 | 63 / 0 / 7 |
| Middle − compact | +3.68 | −261.90 | −426.85 | −5,307.96 | 70 / 0 / 0 | 70 / 0 / 0 |
| Bridge − held | +1.40 | −13.30 | −77.44 | −2,181.04 | 45 / 0 / 25 | 70 / 0 / 0 |
| Follow − held | +1.67 | −33.26 | −98.62 | −2,486.66 | 50 / 0 / 20 | 70 / 0 / 0 |
| Bridge − follow | +0.001 | +1.84 | +11.99 | +15.59 | 5 / 19 / 46 | 27 / 15 / 28 |

* The only strict four-term saving for middle versus primary is
  `buck6-569` point 5 at 0.20 A, 17 V, 500 kHz and duty 0.98.
  It saves 4.116 µW there. Primary costs 0.155 µW more than held,
  and middle saves 3.960 µW versus held. Adding the matched field
  DC term makes middle cost 30.259 µW more than primary at that point.
* For just charge plus loop AC, middle is lower than primary on
  `buck6-569` points 0–5 and on `buck5-347` and `down1-347`
  points 3 and 5. Across all points that pair of terms is lower 10
  times, higher 35 and overlapping 25. For middle versus compact it
  is higher only on `down1-347` points 3 and 5, by 1.647 and 1.651 µW.
* The nine overlaps after adding field DC to middle versus primary
  come from all seven `buck5-347` points and `down1-347` points 3 and
  5. A small fine-grid number alone cannot establish a gain. For
  bridge versus follow the sign of the four-term change reverses
  between grids on seven of the 70 points.

### What the other copper contributes

On the twelve starts with switching proposals, held versus compact
kept switch area unchanged twelve times and the plate estimate unchanged
ten times. It lowered the independent probe sum twelve times and worst
drop six times, with six ties or overlaps. It also added land-warning
references on eleven starts. Held already increases the `down1-569`
GND probe by 53.64 µW and 0.05364 mV versus compact. On the ten with
matched fields, **all nine unchanged plate estimates accompany strictly
higher switch capacitance**. The remaining estimate increases and the
field ranges overlap. The four buck comparisons in this group retain
the same set of mutual entries on both grids. Nearby copper matters
even when the switch footprint and opposing plate stay unchanged.

The four comparisons below show changes in worst absolute feedback
pickup in mV. Numbers indicate strict directions. An overlap means
both meshes were included but the ranges did not separate.

| Start | Held − compact | Primary − compact | Middle − compact | Middle − primary |
|---|---:|---:|---:|---:|
| `buck5-347` | +6.535 | +6.474 | +6.578 | Overlap |
| `buck5-569` | +0.732 | +0.697 | +0.655 | Overlap |
| `down1-569` | +29.219 | +14.453 | +14.555 | Overlap |
| `down1-211` | −34.489 | −36.980 | Overlap | +19.714 |

The three regressions versus compact are visible on held before the
extra switch pour. Primary versus held overlaps on all ten, with five
sign reversals between grids. Middle versus held lowers pickup by
14.664 mV on `down1-569` and overlaps on nine. The two ranges for
middle versus primary overlap on nine, including `down1-569`. A
direction measured against one reference need not transfer to another.

Middle versus primary also raises worst modeled overshoot on
`down1-211`, `down1-569` and `up3-569` by 349, 1,367 and 60 mV.
Only four starts have matched supply observers. At `up3-569`, primary
and middle raise worst supply noise by 11.00 and 1.99 mV versus held.
Middle versus primary adds land-warning references on three of twelve
switching starts. Smaller pours alone do not resolve these concerns.

### Using the saved bypass resistance

Check the signed bypass drive, pads, loads and board identity first.
Compare resistance under that same drive. If a proposal's minimum
across the two pitches exceeds the other proposal's maximum,
flag a possible increase in commutation loss. On overlap,
leave the direction open. This comparison needs no new solve.

| Pair, ten starts | Resistance vs worst loop AC, rank correlation | Aggregate probe vs worst loop AC | Strict resistance increases also showing higher worst loop AC |
|---|---:|---:|---:|
| Primary − held | 0.855 | 0.273 | No increases |
| Middle − held | 0.879 | 0.285 | No increases |
| Middle − primary | 0.964 | −0.152 | 5/5 |
| Held − compact | 0.794 | 0.236 | No increases |
| Middle − compact | 0.758 | 0.018 | No increases |
| Bridge − follow | 0.915 | −0.333 | 3/3 |

For bridge versus follow the three strict increases were `buck5-569`,
`down1-211` and `down1-569`. Each had a lower public probe sum.
The resistance ranges overlapped on `up3-569` despite higher worst
loop AC. The lone strict resistance decrease, on `up3-211`, had
overlapping worst loop AC. Use resistance for review triage. Neither
its direction nor its rank establishes an AC limit, an inductance
change or a pickup result.

For example, in the 0.5.10 records on `down1-569` bridge reduced the public probe by 3.528 mW
and worst drop by 3.528 mV versus follow. Its footprint grew by 0.0392 mm²
while opposite-layer overlap fell by 0.0497 mm² and estimated plate fell
by 1.31 fF. Its bypass resistance grew by 5.895 mΩ. The independent
model showed 142 fF more switch capacitance, 339 µW more loop AC loss
and 476 µW more in the five-term subtotal at typical. Worst feedback
pickup decreased by 32.455 mV while overshoot increased by 526 mV.

The 0.5.11 replay subtracted bores after uniting the copper. The bridge
and follow effective areas were 28.901442 and 28.901418 mm². Their
order reversed between two native curve tolerances. No meaningful
surface advantage can be claimed. The bypass areas of 89.54 and
78.31 mm² and resistances of 17.09 and 11.19 mΩ explain why both
layouts deserve review. These are distinct loops despite the nearly
identical switch surfaces. Use `--report comparison.json --summary --limit 0`
in 0.5.12 to see both measurements for every offered choice.

Use **primary** as the first DC candidate when its added switch exposure
and assembly implications are acceptable. Compare **held** to see
whether avoiding the proposed switch pour is enough. Keep **compact**
when the return or other copper on held also affects a sensitive port,
land or protected rail. Consider **middle** when there is a stated
exposure constraint and the saved DC and loop samples support that
compromise. In the 0.5.10 sweep the compact primary output exposed the
resistance on 0/12 starts and the wider decision mentioned it on 5/12.
The later short card shows the resistance when measured. Read the
saved comparison for the complete samples and the
[release checks](release8-results.md) for the drilled-surface audit.

## Reproduce the readback

Run in the archived fresh joint campaign directory with the matching
checker and source tree on the import path. Set `C` to this campaign
script directory. The [independent checks](regrade8.py) and physical
matches must already be complete.

```sh
export PYTHONPATH="$PWD/checker:$C/../../research/converter:$C/../../research/buck:$C/../../../haslam/src:$C:$PYTHONPATH"
python3 -B "$C/switch_corners8.py" --host driver --independent independent --details
python3 -B "$C/switch_corners8.py" --host sweep10 --independent independent10 --details
python3 -B -m pytest -q -p no:cacheprovider "$C/test_switch_corners8.py"
```

The script writes JSON to stdout and performs no new solves. Use
`records` for each point's change, `operating_points` for the matching
cell conditions, `public_pairs` for independent DC and public checks
and `diagnostics` for reported warnings by trial. The 0.5.7 independent
checks SHA-256 is `3c11e9d57ad3ced94f1ece20a9352b3893bdc668fbc08bce29664fdbf6375b98`.
The 0.5.10 checks SHA-256 is
`35aeac7ad79acdc22619b2e33962ad9c580ebbb67a0d21166a5f729629c3b54d`.
