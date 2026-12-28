# Standalone DC review

From the repository root in an environment with Python 3.11+, NumPy, SciPy and
Shapely 2.1+, run the following commands. No editor, router or online access
is required. With the standalone wheel installed, replace `python -m haslam.review`
with `haslam-review`.

```sh
export PYTHONPATH=haslam/src
python -m haslam.review board.kicad_pcb --two-pad > connectivity.json
python -m haslam.review board.kicad_pcb --loads loads.json --field > current.json
python -m haslam.review board.kicad_pcb --loads loads.json --tracks > loss.json
python -m haslam.review board.kicad_pcb --loads loads.json --film film.json --refine > heat.json
python -m haslam.review board.kicad_pcb --loads loads.json --probe-width-mm .5 --probe-width-mm .8 --refine > trials.json
python -m haslam.review new.kicad_pcb --before old.kicad_pcb --loads loads.json --refine > delta.json
python -m haslam.review --report delta.json --summary
python -m haslam.review --report delta.json --summary --limit 0
python -m haslam.review --report delta.json --evidence FINDING_ID
```

On PowerShell set `$env:PYTHONPATH = 'haslam/src'`. Use a new output filename
for each report. Board and load inputs are read only.

Add `--summary` directly to a solve for a quick view or replay a full report
as above. Replay requires no board or additional solve. Five rows are displayed
by default. The ordering prioritizes connectivity and coverage, then unresolved
changes and regressions. Loaded nets are ordered by loss within each tier and
two-pad results by resistance. These are presentation choices, never pass/fail
criteria. The summary retains counts of omitted rows and warnings. Inspect
the full report for the complete warnings and coordinate arrays. Evidence
identifiers are based on finding type and net or contact key. Use board and
load hashes and the solver version to distinguish runs. An ID alone does not
establish that two layouts are comparable.

The first command reports pad groups by net, possible cross-net contacts, fill
coverage, and resistance on uniquely identifiable two-pad nets. Omit
`--two-pad` for connectivity alone. Use terminal names from the report for
loads. Positive values inject current into the board, negative withdraw it.
Include each return net explicitly. An illustrative 2 A case follows.

```json
{
  "VOUT": {"L1.2": 2, "J1.1": -1.5, "J2.1": -0.5},
  "GND": {"J1.2": 1.5, "J2.2": 0.5, "U1.4": -2}
}
```

The DC sheet solve returns worst source-to-sink voltage drop, pad potentials
relative to the reported pad, signed barrel currents toward the deeper layer,
barrel loss, total and per-layer sheet loss and peak mesh current density.
`--field` adds aligned triangle centers in mm, (x,y) density vectors in A/mm²
and integrated watts by layer. Mesh peaks depend on discretization and ideal
contact corners. They are not sustained-current limits. `--refine` repeats
loaded nets at half requested pitch and reports differences and change sign
reversals. The solver may cap grid density, so check node counts. Two solves
are a sensitivity check, not proof of convergence.

Use `--tracks` to locate dissipation on loaded nets. Each solved layer lists
tracks by exclusive loss with board coordinates, width, arc midpoint, UUID
and lock state. Power is integrated by clipping the linear finite elements
to each track's exclusive area. Pours, copper graphics and regions covered
by multiple strokes remain in a separate `shared_or_pour_W` total. Via
barrels are listed separately. An individual track can therefore have zero
exclusive loss while carrying substantial current through shared copper.
This attribution measures where power is dissipated, not how much could be
saved by changing a track. Verify the rerouted design with `--before`.
Attribution applies to the requested mesh, even with `--refine`.

## Width experiments

For each loaded net and requested width the reviewer considers unlocked
strokes in descending exclusive loss order. It tries the first eligible
stroke, leaving its centerline fixed. The experiment solves the whole net
again. Trial deltas are new minus baseline. Different widths can select
different strokes. The summary shows one example. Full evidence retains
every trial and counts of skipped candidates. Never sum these isolated gains.

The geometry screen covers saved foreign copper, board and netclass clearances,
nonplated holes, edge clearance where outlines are available, and track
keepouts. Custom rules, pad-specific constraints and impedance require
independent checks. The solver holds all other metal fixed. Use the editor to
refill zones, verify DRC and compare actual performance before accepting an
edit. The reviewer never edits the board or infers permission to change an
impedance-controlled line.

At fixed DC pad injections, adding conducting area without displacing copper
cannot increase total resistive loss. Positive loss deltas are numerical
warnings. This test does not apply to individual sink voltages. Refined
experiments also flag overlapping sampled ranges and sign reversals. These
are sensitivity checks, not certified bounds. Use `--refine` before choosing.

### Paired width experiment on the 16-board set

Four example target widths (0.3, 0.5, 0.8 and 1.2 mm) gave 260 measured
experiments on 12 boards. No eligible change was found on the other four.
242 had lower, non-overlapping loss ranges on the two meshes, 12 had
overlapping ranges and 6 violated monotonicity. All used synthetic 1 A
terminal pairs from the DC benchmark. These are geometry comparisons only.

For independent replay use a fresh output directory and the full development
environment with HASLAM_KICAD_PYTHON and HASLAM_KICAD_CLI set.

```sh
python tools/research/physics/review_width.py native reference edited-checks --widths .3 .5 .8 1.2
```

KiCad edited copies for each board's largest predicted reduction and the
four mesh sign reversals. After native refill and full extraction, all 12
selected reductions retained their direction. Median absolute relative error
in predicted savings was 0.00071% and maximum 0.237%. The two integrations
share a field kernel. No new DRC errors or opens were observed for the 12
edits. Several original boards already had violations. The four near-zero
reversals remain inconclusive. This sample does not establish routing yield
or performance on arbitrary layouts.

Inspect the returned warnings, error entries and coverage even on exit 0.
Exit 1 signals an unresolved requested load. No pass/fail threshold is implied
by the numerical results. A missing or unusable fill on a loaded net, detected
foreign copper, unsupported padstack, disconnected path or ambiguous terminal
can prevent a solve. A missing fill can legitimately mean an empty zone.
Saved fills may be stale. Refill in the editor before relying on a comparison.
With `--before`, the reviewer flags unchanged islands on layers with changed
fill inputs, even on another net. It withholds the affected resistance and
loaded results as `refill_required`. Connectivity still describes the stored
polygons. This conservative test can also flag a legitimate refill whose
islands did not move. Single-layer stroke edits are localized, while footprint,
via and project rule edits can affect all layers. Changed polygons alone do
not prove freshness.
This version cannot prove fill freshness, check schematic correspondence,
resolve text glyphs or replace DRC. Pad groups ignore floating islands without
terminals. Some intentional net ties and jumper bridges require human review.
The conductor model assumes 20 °C DC, ideal pad contacts including plated pad
barrels, the recorded or inferred stackup and the reported via plating.

## Verification on 16 library designs

Used routed source layouts from both panel74 cohorts. Prepared disposable
KiCad 10 copies with refilled zones saved to disk before either run. Tested
the same board bytes with the full PowerCopper path (native DSN export,
zone refill and coupled electrical/thermal sheet solver) and with the direct
reader (electrical sheet solver). The script blocks subprocess and network
calls and disables pcbnew, OR-Tools, Numba and Optuna imports in standalone
mode. It selects the most separated pair on each eligible net with at least
two unambiguous pad identifiers. Stimulus is 1 A for comparison, not a claim
about the actual circuit load. Each trial ran in a fresh process with one
OpenBLAS thread. The reference uses the same finite-element kernel. This
validates the geometry and standalone integration. It is not independent
hardware correlation.

```sh
bench=tools/research/physics/review_dc.py
python "$bench" reference reference --pitch .125 native/*.kicad_pcb
python "$bench" reference finer --pitch .0625 native/*.kicad_pcb
python "$bench" standalone standalone --reference reference --pitch .125 native/*.kicad_pcb
python "$bench" compare standalone --reference reference
python "$bench" compare standalone --reference finer
```

The reference requires the full development environment. Table times are
single-run extraction plus test solves in ms, excluding process startup.
The error column is the maximum absolute relative drop difference versus
the finer reference on paired solutions.

| Board | Paired / tested | Review ms | Full ms | Max vs finer |
|---|---:|---:|---:|---:|
| boost1 | 8/8 | 1067 | 2198 | 0.171% |
| boost3 | 11/11 | 164 | 812 | 1.854% |
| charge1 | 5/5 | 115 | 472 | 0.997% |
| down1 | 7/7 | 823 | 1760 | 0.183% |
| down3 | 14/15 | 1451 | 3963 | 0.228% |
| down4 | 14/15 | 629 | 2334 | 0.725% |
| drive1 | 2/2 | 104 | 713 | 0.104% |
| linear | 6/6 | 575 | 1403 | 0.120% |
| motor | 21/21 | 3926 | 5979 | 0.446% |
| solar1 | 11/11 | 1423 | 1741 | 0.975% |
| solar2 | 24/24 | 1823 | 2527 | 2.829% |
| supply2 | 2/2 | 203 | 719 | 0.067% |
| up1 | 10/10 | 543 | 1886 | 0.308% |
| up2 | 11/11 | 837 | 1529 | 0.129% |
| up3 | 5/5 | 274 | 798 | 0.201% |
| up4 | 2/3 | 125 | 729 | 0.731% |

Wall times including startup were 14.67 vs 30.60 seconds. Peak RSS reported
by GNU time was 188604 vs 238460 KiB. These are single-run measurements on a
shared machine. Preparation of saved boards was excluded. Reading and geometry
accounted for 2.45 vs 18.78 seconds, solving 11.63 vs 10.78 seconds. The
standalone solver includes spatial outputs. The speed gain came from avoiding
native export and refill. Computational work differs on two withheld cases.

At matched pitch, relative drop and loss differences were 0.020% median,
0.261% p95, 0.713% maximum. Against half pitch they were 0.075%, 0.758% and
2.829%. Drop and watts are correlated by construction for these 1 A pairs.
For 195 barrel sections the maximum absolute current difference was 0.087 mA
at matched pitch and 0.433 mA against half pitch. Maximum relative discrepancy
between integrated losses and terminal power was 1.8e-8. On solar2 C6 pad 2
the largest relative outlier moved from 1.310 to 1.348 mV with refinement,
agreeing with the finer reference.

Independent KiCad DRC flagged opens on charge1 and down4 and copper shorts
on down4 and up4. The reviewer identified both sets at board level with an
extra netless-copper contact on up4. It groups by layer and net pair, not DRC
marker count. Both solvers found the down4 injected path disconnected. Review
also withheld down3 PGND for missing fill coverage and up4 JP1 pad 2 for a
foreign copper contact. Analytical tests separately check resistivity and
direction, a parallel 2:1 conductance split, multiple loads, via current
continuity, power balance and changed or missing terminals.

## Conditional copper self-heating

Supply a JSON object mapping every copper layer name to its positive effective
heat transfer coefficient in W/(m² K). Obtain these from a thermal model or
measurements for this stack and environment. An inner layer needs an effective
path through the board. Ambient convection alone cannot describe that path.
Omit --film when these inputs are unknown. Nothing is assumed by default.

The steady solve distributes sheet and barrel I²R heating, conducts along
copper and through vias, and rejects heat locally to a fixed reference.
Each net is isolated thermally. Resistivity stays fixed at 20 °C. This omits
component heat, mutual heating, airflow prediction and substrate spreading
beyond the supplied coefficients. Do not infer absolute board temperature.
The nodal maximum rise_K can exceed the hottest triangle mean reported in
layer_hotspots or --field. rejected_W checks energy balance. Width probes
report delta_K and --before reports the change in peak rise_K. Compare both
meshes and vary uncertain boundary conditions separately.

### Paired validation of 0.1.4

Run tools/research/physics/review_dc.py as for DC with a fresh reference
and add --thermal to standalone. The reference exports its effective film
for a matched comparison. The 16-board 0.125 mm replay compared 153 of 156
unit-current paths. The remaining cases had unsupported fill, disconnection
or a foreign contact. Median, 95th percentile and maximum relative deviations
were 0.065%, 0.528% and 1.956% for peak rise and 0.020%, 0.261% and 0.713%
for drop and loss. Maximum relative heat imbalance was 1.80e-8.
Median read plus solve took 0.98 s per board versus 1.82 s with native
refill, faster on 14 boards. Aggregate solve alone took 17.28 s versus
12.62 s. The reviewer also extracts distributed fields and diagnostics.
These timings exclude process startup. The two paths share a sheet kernel.
An independent uniform-fin solution with finite pad cooling checks peak
rise at 1 A and 2 A within 0.02%. Neither test validates real cooling.
