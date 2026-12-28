# R8 public driver release replay

Recent checks cover the [via model](#057-via-rings), the
[project and rule update](#058-project-and-rule-validation),
[card precision and latency](#059-card-precision-and-latency),
[switch-area options](#0510-switch-area-options) and
[drilled surfaces and neighboring nets](#0511-drilled-surfaces-and-neighboring-nets).

**The 0.5.2 kit preserved all 32 decisions from 0.5.0 while reducing the
combined visible JSON by 37.6%.** The replay used 29 R8 starts and three
local starts. Twenty-nine chose an edit, one kept the input, one required
refill before editing, and one rejected a protected-fill change.

| Check | Result |
|---|---:|
| Same ordered proposals in full reports, including withheld options | 370 / 370 |
| Same trial payloads after verifying the new version-bound IDs | 60 / 60 |
| Same saved routing, fills, project rules and native check results | 60 / 60 |
| Same measured frontier and dominance relationships | 30 / 30 |
| Same direction across common trial-versus-input axes | 814 / 814 |

KiCad 10.0.9 saved 31 input copies and 60 trial copies. Only one trial was
byte-identical across versions. All 60 matched after ignoring UUID lines
and object ordering, and the separate geometric checks agreed. Every copy
preserved the source's locked footprint poses and routed objects, including
30 locked tracks and vias across five starts. The largest absolute total
probe change on matched geometry was 5.16 × 10⁻¹⁶ W or less. Native DRC
warning counts by type held steady even where land-balance warnings changed.

| End-to-end cost | 0.5.0 | 0.5.2 |
|---|---:|---:|
| Visible JSON, initial cards and native host combined | 164,412 B | 102,618 B |
| Native host output alone | 111,120 B | 49,086 B |
| Median visible bytes per start | 5,284 | 3,296 |
| Median wall time | 77.14 s | 65.65 s |
| Median CPU time | 31.64 s | 33.58 s |
| Peak process RSS | 239,832 KiB | 238,552 KiB |

The byte counts exclude full reports saved locally. They measure serialized
size. Actual model token savings depend on tokenizer and context. The runs
used one low-priority worker on a shared machine. CPU time includes children
and peak memory is for the largest process. These timings do not establish
a speedup. The median fresh 0.5.2 review took 9.25 s, the saved card took
0.28 s and the optional native host took 55.66 s.

## What the compact decision shows

Of the 29 selected trials, 24 raised new land warnings or increased
switch-node area or the adjacent-layer plate estimate. The decision showed
a measured alternative in 23 cases. In 22 of those, the alternative avoided
all three kinds of increase. Other trade-offs still require review.

On `buck6-211`, both trials passed the host's native checks with unchanged
warning counts by type. The compact decision gives two distinct trade-offs.

| Trial | DC probe loss saved | New land-screen warnings | Switch-node area increase | Plate estimate increase |
|---|---:|---:|---:|---:|
| 01 | 15.95 mW | 8 | 1.773 mm² | 0.0468 pF |
| 02 | 5.46 mW | 0 | None | None |

The first trial saves more copper loss under the specified pin currents.
The second avoids those eight new assembly concerns and keeps switch-node
exposure down. A land warning calls for checking soldering balance. A plate
estimate screens electric coupling. Neither establishes manufacturing yield
or emissions compliance. The underlying measurements and other trade-offs
remain in the saved comparison.

The saved-board card for `motor-569` showed four pads with teardrops enabled
and zero generated zones. Native refill produced four filled teardrops on
each of the input and both trial copies. Comparing those copies retained
trial 01 without advertising a second improvement. Counts alone cannot
prove that a shape is current. On `power0-347`, 48 absent zone layers
triggered a refill request before any trial or editor invocation.

On `boost5-local` the host withheld the only trial and advised keeping the
original. Native refill changed the protected ground fill on `F.Cu` by
1.108 × 10⁻⁶ mm² of symmetric difference. The ten regions and one hole
were still present. Matching counts alone would have missed that change.

## 0.5.3 saved-report check

The 0.5.3 reader displayed the 32 saved 0.5.2 initial reports and 30
confirmed comparisons without new routing or solves. Every confirmed
comparison referenced the exact saved 0.5.0 native files. The primary
and alternative choices persisted, with all displayed costs and new
land-warning references consistent with the refined samples.

All 31 actionable cards identified the largest exclusive trace loss and
reported sampled currents. The original track identities, widths, lengths
and actual trial widths were checked in KiCad. Six highlighted tracks were
wider than another loaded trace. The first trial widened 26 of 31 highlighted
tracks. Four others belonged to nodes designated to stay compact.

Seven highlighted traces had no centered expansion against the saved ground
fill. Their paired trials could move that fill. In four cases simply widening
against the unchanged fill would have overlapped ground. After native refill,
all seven had zero intersection with the ground fill and passed native checks.
The sampled ground-loss ranges improved on four, overlapped on two and
worsened on one. The last case, `down1-569`, saved 47.51 mW in total probes
while ground loss increased 0.358 mW and the switch plate estimate rose
0.552 pF. The alternative saved 29.64 mW without that plate increase.
Its ground-loss ranges overlapped. The finest requested ground grid repeated
earlier evidence in this example.

The 0.5.3 card identified a costly trace but left the reader to discover
whether the first trial would actually change it.

## 0.5.4 width and opposing-copper checks

The new initial card described the actual first edit on all 31 actionable
starts. KiCad confirmed 26 requested widths and five unchanged tracks.
All seven edits that needed ground to move showed the refill caveat. The
four stale-fill collisions disappeared after refill. A high-loss location
can still help explain a design when the preferred edit is elsewhere.

Compared separately with 0.5.0 and 0.5.2, all 370 ordered proposals, 32
decisions, 60 trial geometries, 30 measured frontiers and 814 common
trial-versus-input directions held. The replay added 50 opposing-net
area comparisons and 50 corresponding plate estimates, with none removed.
The 30 primary and 23 alternative cards named the expected opposing nets.
Sixteen primaries and one alternative showed at least one increase.
Median visible output was 3,626 B, totaling 114,470 B. Median wall and CPU
times were 52.00 s and 29.62 s. Peak process RSS was 238,804 KiB.

### Can small polygon differences change a decision?

A separate two-layer check rebuilt copper with KiCad's integer polygons at
1 µm and 0.1 µm curve tolerances. It cut holes in pads and vias before
union with the saved fills. A [later control](#drilled-copper-control)
checked holes after union. Across 17 starts and 50 saved layouts all 76
source and opposite-net observations agreed on the presence of overlap.
At the finer tolerance the largest absolute differences were 0.001054 mm²
and 0.0000278 pF. Eleven layouts supplied stackups. The other 39 used
the same assumed dielectric as the reviewer. This checks geometry and
plate arithmetic only. Fringing fields and EMI require separate evidence.

Matching the tolerance between each input and trial reproduced 48 of 50
directions at both settings. On `buck6-347` trial 02 the absolute ranges
overlapped, but both paired changes showed a decrease. The other two cases
had increases of 5.86 × 10⁻¹⁰ mm² on `down1-347` and 1.07 × 10⁻¹⁴ mm² on
`motor-569`. Both were exact ties at both KiCad tolerances.

Substituting each native projection and separately forcing the three
ambiguous changes to ties left every primary, second choice, withholding
decision, frontier and dominance relation intact. On `down1-347` trial 02,
the second card lost a ground warning and four increases covering the
pair and total overlap and plate values. It gained three avoided concerns
covering the pair and total plate estimate. On `motor-569` only the full
table lost a ground warning. Its second choice stayed withheld because
the sampled loss ranges overlapped. Treat tiny changes as resolution
sensitive when interpreting a trade-off.

## 0.5.6 contact and trace context

This release preserved the 32 decisions, 370 proposals, 60 saved trial
geometries, 30 frontiers and all 814 common directions from 0.5.0.
All 100 additional opposing-net directions agreed with 0.5.4. The
native sensitivity check gave the same two tied increases and no
change in ranking. All 17 applicable decision cards warned that raw
overlap changes include curve approximation and rounding.

All 31 actionable initial cards gave the correct isolated resistance
per millimetre and the highlighted trace's share of net loss. These
describe an isolated straight section and the loss attributed exclusively
to its copper. They cannot predict the complete savings of a width edit.
Seventeen initial cards identified 90 contact limitations. Every contact
had another path. On `analog1-569` the comparison distinguished three
such contacts on the input from four on each trial.

The extra 8,294 visible bytes over 0.5.4 came from contact information
(5,134 B), trace context (1,984 B), curve warnings (1,054 B) and one
named follow-up check (122 B). The 32 starts used 122,764 B total,
with a median of 4,068.5 B, 56.75 s wall time and 29.71 s CPU time.
Peak process RSS was 239,296 KiB. The median editor-free review took
7.36 s and the saved card took 0.21 s. The optional native host took
49.67 s. These frozen inputs requested no optional sense pairs.

## 0.5.7 via rings

**The same option number selected different copper on 14 of 29 edited
boards.** All 32 workflow outcomes and recommendation labels persisted.
The new model treats the via land as sheet copper out to the drill rim.
It changed which widths, pours and branches the reviewer proposed.

| Comparison against 0.5.6 | Result |
|---|---:|
| Proposals across the complete menus | 370 → 371 |
| Same editor action in the same menu position, ignoring object order and segment direction | 243 |
| Exact trial edits | 34 / 60 |
| Same projected copper and contacts | 38 / 60 |
| Same native checks, project rules and locks | 60 / 60 |
| Same primary copper among the selected edits | 15 / 29 |
| Same copper among the alternatives | 15 / 23 |
| Same measured frontier by option labels | 29 / 30 |
| Same measured frontier by copper identity | 15 / 30 |

Of 26 changed trial edits, 18 changed width assignments, 16 changed
pours and seven changed added tracks. These categories overlap. Both
`analog2-347` trials reversed a segment. Both `analog2-211` trials
changed objects without changing projected net surfaces. The other 22
changed surface coverage by a median 0.235 mm² at 0.1 µm tolerance.
No trial introduced an open, DRC error or higher warning count by type.
The protected-fill change on `boost5-local` remained withheld.

Among the 37 measured trials with matching copper, 579 of 580 directions
agreed and none reversed. On `control1-local` trial 02, bypass resistance
had clearly decreased under the earlier model. The revised input range
of 1.227–1.264 mΩ overlapped the trial's 1.216–1.249 mΩ. That kept the
input on the frontier. Trial 02 still saved DC loss and remained the
recommendation. Rebuilding dominance independently from both versions'
samples reproduced all 30 comparisons in each version.

The initial review returned 105 measured rails. One ground rail on
`power0-347` lacked evidence. All 68 rails without modeled via links
gave unchanged terminal power. The 37 with via links changed by a
median +2.56%, ranging from −0.00287% to +16.13%. The largest change was
ground on `buck5-569`. The maximum absolute discrepancy between terminal
work and recorded sheet plus barrel dissipation was 3.76 × 10⁻¹¹ W
or less. This tests energy accounting. It cannot establish field accuracy.

After refill, 136 of the new per-net estimates correctly predicted a
decrease and two correctly predicted an increase. Six more were unresolved
across sample grids and none reversed. This counts explicit predictions
only. All 29 selected edits had lower aggregate DC probe loss and worst
drop across the sampled ranges. On `buck6-211`, trial 01 now saved
16.29 mW, with seven new land flags. Trial 02 saved 5.60 mW without
those flags or the 0.0468 pF plate increase.

Visible JSON totaled 122,877 B with a median of 4,070 B. Median wall and
CPU times were 58.47 s and 27.38 s. Total CPU time increased from 955.91
to 961.38 s. Peak process RSS was 238,772 KiB. The two low-priority
workers overlapped on a shared machine, limiting timing comparisons.

## 0.5.8 project and rule validation

The fresh 0.5.8 run used the same 32 valid source bundles as 0.5.7.
After verifying and relabeling the release number and 371 trial IDs,
every field of all 32 full requests and 32 initial cards matched.
All 31 native host outputs were byte-identical. The missing-fill card
still prevented the remaining host invocation.

All 60 saved trial geometries, native checks, project rules and locks
matched. Only one trial file was byte-identical. All 30 measured
frontiers, dominance relations and 914 trial-versus-input directions
held. The maximum absolute change across 178 remeasured aggregate
loss samples was 7.95 × 10⁻¹⁵ W or less. Worst drop matched exactly.
These runs check valid-input compatibility. Testing malformed project
or rule files requires separate negative controls.

The median initial review took 6.41 s, the saved card 0.15 s and the
optional native host 35.88 s. Median end-to-end wall and CPU times were
41.03 s and 23.97 s. Peak process RSS was 238,464 KiB. The visible output
remained 122,877 B total and 4,070 B per start at the median. Shared
machine load differed between releases.

## 0.5.9 card precision and latency

There were 53 default sessions across the original, local and joint panels.
Five joint starts repeated an original board, load and check combination.
Their project files differed only in the schematic section. Timing includes
all sessions. Forecast accuracy counts each of the 48 distinct DC inputs once.
No session requested optional sense pairs or supplied a peer candidate.

All full requests and initial cards matched 0.5.8 after verifying and
relabeling the version and 629 IDs. All 52 host outputs were byte-identical.
All 102 saved trial layouts matched on copper, locks, rules and native checks.
The 51 measured frontiers, dominance relations and 1,566 trial-versus-input
directions held. One start needed refill and one trial was withheld.

| Wall time, seconds | Sessions | Mean | Median | p95 | Maximum |
|---|---:|---:|---:|---:|---:|
| Fresh analysis | 53 | 5.664 | 5.050 | 11.378 | 11.980 |
| Saved `--next` | 53 | 0.169 | 0.147 | 0.301 | 0.445 |
| Combined without KiCad | 53 | 5.833 | 5.261 | 11.511 | 12.101 |
| Optional KiCad host alone | 52 | 31.124 | 29.729 | 44.026 | 65.253 |
| Complete session including the host | 52 | 36.848 | 35.254 | 51.393 | 77.265 |

The p95 column uses nearest rank. Each row includes process startup on
a shared machine. Median combined visible output was 4,263 B. The 174
available initial rail refinements all had distinct and denser meshes.
Display rounding changed total measured or predicted loss by less than
0.05 µW. A forecast has much larger uncertainty than its printed precision.

The first option reached all 46 measured frontiers on distinct inputs.
The host picked it on 44, picked the second on one and retained one input.
In 45 cases the first edit lowered both DC probe loss and peak drop over
the sampled ranges. All 129 explicitly predicted net loss decreases and
four increases held. Five further predicted increases remained unresolved.

| First forecast versus the finest post-refill trial sample | Distinct inputs | Median absolute relative error | p95 | Maximum |
|---|---:|---:|---:|---:|
| Aggregate probe loss | 45 | 1.10% | 2.34% | 7.77% |
| Worst voltage drop | 45 | 0.95% | 3.14% | 9.26% |

One measured edit had no full estimate. These are predictions of the same
solver on refilled copper. Physical accuracy requires a separate reference.
On `usb1-569`, the largest relative miss, replacing only the proposed +5 V
front fill with the saved native fill reproduced the native mesh hashes.
At 0.5 mm the rail loss changed from 7.375 to 6.612 µW. The gap persisted
at 0.25 mm (7.516 to 6.750 µW) and 0.125 mm (7.591 to 6.820 µW). The
0.0625 mm request reused the previous mesh. Refining a provisional pour
cannot resolve a disagreement about which metal will survive refill.

### Drilled copper control

**A trace or saved fill can cover a drilled hole in the geometry model.**
Subtracting the hole only from the via or pad still lets that other shape
contribute planar area inside the drill. We repeated the KiCad integer
check on the original and local 0.5.9 comparison copies. This time we
subtracted a combined drill mask on each layer after union, including
slots and each via's actual layer span.

At both curve tolerances this reduced 28 of 52 compact-net area readings
across 50 layouts on 17 starts. At 0.1 µm, `motor-569` trial 01 had the
largest reduction, 2.238 mm². The increase relative to the refilled
input changed from 9.850 to 8.321 mm². On `down1-569` it changed from
22.970 to 22.018 mm². The corrected control did not change the observed
opposing overlaps, plate estimates, directions, choices or frontiers.
The two previously noted roundoff ties remained when also changing the
polygon implementation. Neither control changed any DC samples.

## 0.5.10 switch-area options

The original 29 starts and three local starts retained all 371 earlier
options in order. Sixteen eligible starts added 48 options, three per
start. The new controls hold all other edits fixed and change just the
compact-node pours. None duplicated a prior edit. The 31 default host
outputs remained byte-identical to 0.5.9. All 60 saved trial geometries,
30 measured frontiers and 914 trial-versus-input directions held.

The card highlighted 12 direct bridges and four pours following existing
strokes. All 16 highlights landed between zero and the full outline area
at both KiCad curve tolerances. The largest area discrepancy across the
48 added proposals was 0.00109 mm² at 0.1 µm.

The highlights used a median 31.4% of the added outline area for 85.3%
of the **predicted** loss savings. Each saving is relative to the same
feed and return edits with the switch pours held back. These fractions
are pre-refill estimates. The default two-choice run did not measure the
third option. On the 16 full edits that it did measure, the maximum
absolute error between forecast and reported added area was 1.586 mm².
Using the independent drill mask on those same saved boards reduced that
maximum to 0.0604 mm².

On eligible starts the paired median cost of including the extra choices
was 0.104 s for analysis plus card and 168 visible bytes. The other starts
added no visible bytes. Across the 32 starts, mean editor-free wall time
was 6.38 s versus 6.40 s, p95 was 12.64 s versus 12.01 s, and peak process
RSS was 238,828 versus 245,924 KiB. Shared machine load varied.

## 0.5.11 drilled surfaces and neighboring nets

The default replay on the original and local panels retained all 419
earlier options, 32 decisions, 60 trial geometries, 30 measured frontiers
and 914 directions. Clipping holes after union improved all 28 affected
compact area observations. The other 24 matched 0.5.10. The comparison
below uses the same saved layouts and independent native polygons with
0.1 µm curve tolerance.

| Trial 01 compact area, mm² | 0.5.10 | 0.5.11 | Native control |
|---|---:|---:|---:|
| `motor-569` | 42.99944 | 40.76562 | 40.77784 |
| `down1-569` | 39.51972 | 38.23025 | 38.22937 |
| `up1-211` | 41.48158 | 39.43583 | 39.44112 |

### Combined default replay

The 21 joint starts also retained their previous two-choice outcomes
against 0.5.9. For the joint 0.5.10 comparison we matched just the input
and two default layouts within its larger search. This verifies the same
edits and saved copper without comparing recommendations from different
menus.

Across all 53 sessions, all 713 version-bound options from 0.5.10 matched
after ID verification. The default comparisons preserved 102 trial
geometries, 51 measured frontiers and 1,566 trial-versus-input directions.
The one missing-fill block and one protected-fill rejection remained in
force. All 52 initial cards with valid drives and all 51 measured host
decisions identified a drive without a declared receiver. These labels
signal missing receiver coverage. They cannot establish noise pickup,
safe operating margin or stability.

After counting the five repeated DC inputs once, 79 compact area readings
remained. All 37 changed by the drill mask moved closer to the native
control. Mean absolute error fell from 0.29892 to 0.00199 mm². Maximum
relative error fell from 6.880% to 0.0458% or less. Release-to-release
overlap changes were below 8 × 10⁻¹⁵ mm² and plate changes below
3 × 10⁻¹⁶ pF. These geometry checks cover saved two-layer boards at the
specified polygon tolerances. They do not validate the field assumptions.

The same 48 distinct inputs yielded 46 measured comparisons and 137
eligible layouts. All 957 neighbor face observations matched the native
pair identities. Both native tolerances confirmed 146 of 160 directions
and 100 of 104 shown on primary or secondary cards. All 23 newly facing
pairs were confirmed. The largest disputed direction had a reported
change below 2.78 × 10⁻⁹ mm². On the visible cards two LED-to-ground
changes on `down1-347` reversed at that scale and two on joint
`down1-569` became ties. A tiny signed change can be rounding-sensitive.
The largest absolute delta discrepancy for any comparison was
0.000542 mm² or less.

The short cards displayed 20 of the 23 new pairs. The three-receiver cap
left two new pairs on `analog2-569` trial 01 in the full table. The other
pair belonged to `linear-569` trial 02 outside the joint panel's primary
and secondary choices. Inspect the full comparison before relying on
coverage of a sensitive circuit.

### Public command costs

| 0.5.11 wall time, seconds | Sessions | Mean | Median | p95 | Maximum |
|---|---:|---:|---:|---:|---:|
| Fresh analysis | 53 | 3.549 | 3.177 | 5.929 | 8.957 |
| Saved `--next` | 53 | 0.101 | 0.097 | 0.170 | 0.200 |
| Combined without KiCad | 53 | 3.650 | 3.309 | 6.063 | 9.082 |
| Optional KiCad host alone | 52 | 20.208 | 20.675 | 35.124 | 37.628 |
| Complete session including the host | 52 | 23.839 | 23.584 | 40.643 | 46.710 |

One serial worker ran at priority 17 with single-threaded numerical
libraries on a shared Linux environment. Each command started a new
isolated interpreter. The first two used a nonexistent PATH. Elapsed time
ran from process launch to exit, including solving and JSON output. The
optional host also waited for all editor commands. Times exclude the
separate independent audits and any LLM call. Each stage uses its actual
invocations. The p95 is the nearest rank over complete wall samples.
Host contention changed during the run. These times cannot establish a
release speedup.

The median fresh report was 103,107 B, the initial card 2,224 B and both
visible cards together 4,730 B per start. The paired median visible
increase over 0.5.9 was 438 B. These are serialized sizes. Peak process
RSS was 146,136 KiB without KiCad and 239,392 KiB with the native host.
Memory is the highest individual process value from `wait4` and excludes
simultaneous usage by other processes.

### What a wider power path can change

The separate width pilot compared seven boards before and after widening.
All 98 measured opposing faces were present in KiCad. KiCad
confirmed the directions of all 22 changed areas and all 17 shown changes
at both curve tolerances. The maximum difference in a signed area change
was 0.000400 mm² or less.

On `buck5-347`, the card identified the `VSENSE` connections at R1.2,
R2.1 and U1.4. The new layout put +24 V copper opposite this net and
reduced ground coverage. The measurements differed only slightly.

| VSENSE on F.Cu facing B.Cu | Card change, mm² | Native change, mm² |
|---|---:|---:|
| +24 V | +0.326773 | +0.326924 |
| Ground | −0.780961 | −0.781118 |

This is a reason to check the receiver, return and actual excitation.
Opposing area alone cannot identify a harmful noise source or establish
the resulting voltage. The neighbor evidence adds context to each edit
and carries no automatic cost.

## Reproduction

Use a frozen R8 campaign directory containing `starts.json`, the source
boards, loads and installed checks. Run each cohort in its own directory.
The reference here is the public 0.5.0 two-trial host. It used the same
native command as the new kit, with its default full decision view.
The new kit uses the shorter native `--next` view.

```sh
driver="$root/tools/review/campaign/driver8.py"
nice -n 7 python3 -B "$driver" run "$prior_python" "$HASLAM_KICAD_CLI" host8 \
  --script "$prior_host"
python3 -B "$driver" summary host8
nice -n 7 python3 -B "$driver" run "$new_python" "$HASLAM_KICAD_CLI" host8-052 \
  --script "$kit/tools/review/review_trials.py" --next
python3 -B "$driver" summary host8-052
"$HASLAM_KICAD_PYTHON" -B "$driver" replay host8-052 --before host8 \
  --kit "$kit" --python "$new_python"
```

Each source board gets a fresh `--assist --refine --pitch .5` request with
the original loads and checks, followed by `--report … --next`. Both use the
installed package in isolated processes without tools on PATH. Only a card
offering an edit reaches the optional KiCad 10 host. The host tries up to two
proposals on separate copies, refills the input and trials, then remeasures
eligible copies. Hidden scores play no role. No model is called in this replay.

The two runs must share exact source files, rules, loads and role policy.
The audit reconstructs version-bound IDs before comparing edit payloads.
KiCad independently reloads both saved files and checks routed copper and
filled polygon edges by net and layer, including holes. It checks locked
route geometry and footprint poses against the source. A second comparison
retains the native text except UUID lines and top-level object ordering.
The numerical audit recomputes displayed losses, drops, directions,
trade-offs and land warning changes from the saved samples. This tests
release consistency. See [the independent DC check](fv8-results.md) for
solver accuracy.

The release replay writes `host8-052/replay.json` with package hashes, both
run receipts per start, exact ID pairs, geometry checks, decisions, timing
and numerical drift. `--partial` writes a separate progress report. The
installed package matched all 70 files in the tested wheel.

For later kits replace `host8-052` in the new-run commands with the fresh
directory name and use priority 15. Run the independent projection and
decision sensitivity checks on those same saved copies.

```sh
campaign="$root/tools/review/campaign"
"$HASLAM_KICAD_PYTHON" -B "$campaign/driver8_faces.py" host8-final
"$new_python" -I "$campaign/driver8_face_rank.py" host8-final
```

The 0.5.4 directories use `host8-final/original-replay.json` for the
0.5.0 reference and `host8-final/replay.json` for the 0.5.2 reference.
`native-faces.json` and `native-face-rank.json` hold the independent
measurements and the effect of replacing only the opposing geometry.

For 0.5.6 use `host8-sense` with `--before host8`. For 0.5.7 use
`host8-rings` with priority 17 and `--before host8-sense`. After the
regular release replay run the additional geometry comparison.

```sh
"$HASLAM_KICAD_PYTHON" -B "$campaign/driver8_rings.py" host8-rings --before host8-sense
```

`rings.json` records both choices, exact board and receipt hashes, edit
differences, electrical changes on matched geometry and independent
frontier checks. The audit first compares route objects and filled edges.
For different objects it uses KiCad's integer polygons to compare the
union of copper for each layer and net. Surface matches require zero
symmetric difference at both curve settings and identical footprint
and via signatures. The partial progress file skips the surface check.

For 0.5.8 use `host8-guard` with priority 17 and `--before host8-rings`.
After the regular replay, check the entire public exchange.

```sh
python3 -B "$campaign/driver8_identity.py" host8-guard --before host8-rings
```

`identity.json` records both file hashes and compares every JSON field.
It updates the reference's version and trial IDs only at their defined
locations, after checking both releases' ordered proposals and bindings.
It leaves native decision fields unchanged.

For 0.5.9 the default host used the 0.5.8 script with the new wheel.
The subsequent candidate-capable kit carries the same wheel with a different
host. Use the original host for this identity replay. From each cohort run
the following after the regular replay. Use `--before release` in the joint
cohort.

```sh
python3 -B "$campaign/driver8_precision.py" host8-public059 --before host8-guard \
  --kit "$kit" --python "$new_python"
```

The output is `driver8-audit.json` in each run. Pass a mapping of cohort
names to those paths to `driver8_precision.pooled` in original, local and
joint order. Its distinct sample keeps the first observation per board,
load and checks digest. The pooled result also retains the raw session
counts and source report digests.

For the drilled copper control use the exact installed wheel matching the
saved run. The first command measures polygons in KiCad. The second loads
the archived measurements and changes only the projected area and
opposing-face samples when reranking.

```sh
run=host8-public059
"$HASLAM_KICAD_PYTHON" -B "$campaign/driver8_bores.py" "$run"
"$new_python" -I -B -c \
  'import sys;sys.path.insert(0,sys.argv.pop(1));import driver8_bores;driver8_bores.main()' \
  "$campaign" "$run" --rank
```

The outputs are `driver8-bores.json` and `driver8-bores-rank.json`.

For 0.5.10 use `host8-sweep-default` and `--before host8-public059` on
the original and local cohorts. Keep the host's default two trials. After
the regular replay and drilled copper control, run the intermediate option
audit with KiCad Python.

```sh
"$HASLAM_KICAD_PYTHON" -B "$campaign/driver8_switch.py" host8-sweep-default \
  --before host8-public059
```

The output `driver8-switch.json` records the new estimates separately from
the saved default trials. It reconstructs the entire initial card after
checking the original menu, proposed added options and version binding.
The independent outline check unions each proposed set of polygons and
removes existing metal and drill bores. The default comparison never uses
an intermediate option as though it had been natively refilled.

For 0.5.11 use `host8-bore-default`. The original and local panels use
`--before host8-sweep-default`. The joint panel has 0.5.9 defaults in
`host8-public059` and a wider 0.5.10 search in `sweep10`. Use the default
archive to compare choices, and the wider search only for identical saved
edits. Run the regular replay and drilled copper control before checking
areas against 0.5.10. Use `previous=sweep10` on the joint panel.

```sh
run=host8-bore-default
previous=host8-sweep-default
python3 -B "$campaign/driver8_clipping.py" "$run" --before "$previous"
"$HASLAM_KICAD_PYTHON" -B "$campaign/driver8_neighbors.py" "$run" \
  --out "$run/driver8-neighbors.json"
```

The neighbor check reads the actual contact pads, declared roles and
opposite-layer polygons. It subtracts bores after union. It checks the
full table and the visible list separately, including the signed area
changes shown on each card. For the direct width pilot use its own
campaign directory and the absolute path to the joint panel.

```sh
"$HASLAM_KICAD_PYTHON" -B "$campaign/driver8_neighbors.py" watch11 \
  --parent "$joint" --out "$audit/driver8-width-neighbors.json"
```

| SHA-256 | Digest |
|---|---|
| 0.5.2 wheel | `cb8eb004429a4429f0f7ff16b380ffe1fbcd0b127d7fcad050e554ad91d16675` |
| 0.5.2 host script | `38e7707dba47859f0eeacfb2b777f52a2b558d170cc4fdd9b0ced8a5b560983c` |
| R8 replay report | `c6cbdf1e974f6f49da36922cfb0e265dda39a5eb70d7583ea247501c53bfd056` |
| Local replay report | `21708926df7995ea3245dfd43cb240bede92cb2681dd7241d4d3243d06704d1e` |
| 0.5.4 wheel | `8b24cb500a55f8e4d81d89ff08342cf1c3dade178337123bf9dcf2c8758c6aa8` |
| 0.5.4 reference replay, R8 | `cd1582eac68cc8c2dee84e03d2d262e59595cab90c7fce6c48d419035153f59d` |
| 0.5.4 reference replay, local | `82cbc051ffca37694cf9ed8c12c04e524f008e09060caeb330928d68bd6d00f6` |
| 0.5.6 wheel | `13d2fedab3d8706c2260e4cecef10126198fda1d117381a2b75c4607e67efbac` |
| 0.5.6 reference replay, R8 | `c9fc941608812d989588972bfeb27e27c38b0f7a5663dd9a6b212a462f8be7b4` |
| 0.5.6 reference replay, local | `0c2994dcae02bdd048d49e3ff8451102c6169f50551aefea4f6cda19acc2472a` |
| 0.5.7 wheel | `1478329bb66e49493e177ae0c8b72212e3a2aba5c95c41a90d0d65fe9c77037d` |
| 0.5.7 geometry report, R8 | `1559fbd4ad7c8cf31ca966c3e5dc9db121ec3718d3a659b559032567b7373d82` |
| 0.5.7 geometry report, local | `9b22d1a4790288f3fa0629883735fcab70a41b45d013579559e0b72f81419586` |
| 0.5.8 wheel | `42474c0b6bc6e747c1367dc84b116f072f6edd0c4ddd4ce3e8dc4c40713f79d6` |
| 0.5.8 identity report, R8 | `98fc72a7f5ff270d9a2d4b501e63e6be59db1cc39bc8bf95ed1e3f586455f26c` |
| 0.5.8 identity report, local | `ea29734f100617026281a95af0e6820a760c6572be7e2dc4e36540b92bb94a13` |
| 0.5.9 wheel | `78e63a347c2ecbf80bcbefaa67f70c9805adf076f3b9833c1e0a257d45407e5d` |
| 0.5.9 default host | `72e03c42412209220f832d14c7de06d39db9855f4f6bff64187c00be42d677f4` |
| 0.5.9 pooled audit | `999f4421f84309a92bf3e296784c59c4f18b90d312e4b958e223b9b83b80d776` |
| 0.5.9 drill control and ranking, R8 | `0772c0d2c516856b731089d24dc0c5d11d0d5a6a514a96bd48e96b1b1ee36523` |
| 0.5.9 drill control and ranking, local | `7a300c3db2b6586f5b89cbbdb894b4e18dd6c460cab21d54f030debf3f91b4ae` |
| 0.5.10 wheel | `1802746a8b5232a309e0eb1e6a0ec28c20312722c400a2bda66e8973e747f7cb` |
| 0.5.10 default host | `f29e28f2ab5797201213c18eaf27fe3a7631596fe53d6c0d439b3ecefe0525a2` |
| 0.5.10 pooled audit | `48e380597cc9a538163b8cd23e223400ae396f9923e7e3680e29d3392e709767` |
| 0.5.11 wheel | `86056a00fd5468ffce2480c68b65e77466924e79f5833a23faf651c304cae16d` |
| 0.5.11 host | `9d7afff6f57e36a8394ffdd1fbe19e4a6fde14c7e34fcc33ccaf89087392e046` |
| 0.5.11 combined area audit | `eec53bb8ad2386e54427301c8ae9de852e7b6257fc24f788a5f62503a7d50058` |
| 0.5.11 combined neighbor and width audit | `4afa3b549098e690b9ede7e037ff218f77cb35195cbd1f194431847385142a78` |
