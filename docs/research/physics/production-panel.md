<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->

# Switching specialist on the OBD solar host

This panel uses the [OBD solar handoff](../../../tools/research/llm-design/designs/obd-solar/handoff/README.md).
The source is a 94-footprint, 96 × 66 mm board with locked connectors, two copper
layers, a charger and a four-switch converter. Its project, netlist, current
injections and operating intent are preserved. The handoff has been used for
width research before. This is a fresh placement run on a known design.

## Joint four-switch dispatch

The earlier v4 automatic delivery had nine open connections and fourteen
thermal relief errors. Seven non-ground opens touched U301. Recognition
already found both commutation loops, but dispatch expected either loop
to describe a complete converter. The other blocker was the controller's
six paste-only stencil apertures. They do not carry current and stay on
the host footprint. An unassigned copper land or drilled pad still blocks
the adapter.

The dispatch view now groups the two recognized legs by controller and
winding. The physical brief retains both loop IDs. The module owns both
switch nets, both banks, the winding, feedback and bootstrap parts.
It uses separate 1 A charge and discharge layout probes with equal weights.
The normalized copper loss estimates are for comparing layouts. Actual
operation needs control timing, load and duty data. Protection from plane
growth and the switch-node exposure calculation include both nodes.
In the discrete fixture the flow passes through the corresponding two
FETs, current shunt and any identified series conductor at the bank.
The fixture verifies electrical membership and signed probes. A completed
route for the discrete fixture remains to be shown.

The v6 automatic replay prepared seven U201 proposals and one U301
proposal in eight trials per converter. The sole paired layout was trial
index 6. All eight offers passed the independent slot and internal
conflict checks. Greedy placement accepted both rigid groups, including
the 15 moved footprints, 174 tracks, 14 vias and 10 pours of U301.
This is a placement result. The completed routing and electrical gates
still determine acceptance.

## Reproduce

Use a Linux checkout in a path without spaces. Activate the Haslam Python
environment, source the bench environment with KiCad 10 and the pinned
Freerouting fork, and run from the checkout root. The panel used a local
Linux snapshot of the host tools, including the production stage and the fab
profile JSON files. The commands below use the same files from the checkout.

```bash
set -eu
export HASLAM_PY="$(command -v python)"
export PYTHONPATH="$PWD/haslam/src:$PWD/tools/research/llm-design/synth/scripts:${PYTHONPATH:-}"
export HASLAM_WORKERS=1 NUMBA_NUM_THREADS=1 HASLAM_FR_XMX=512m
export HASLAM_LAYOUT_FREEZE=0 HASLAM_REVIEW=0 HASLAM_EVAL=0
unset HASLAM_POWER_MODULES HASLAM_SET HASLAM_LAYOUT_SET HASLAM_MODULE_SPEC
O="$(mktemp -d)"
echo "$O"
S=tools/research/llm-design/synth/scripts
B=tools/research/llm-design/designs/obd-solar
cp -a "$B/handoff/unplaced" "$O/input"
cp "$B/width_injections.json" "$O/input/"
src="$O/input/obd-solar.kicad_pcb"
mkdir -p "$O/ordinary" "$O/specialist/work" "$O/specialist/eval"
cp "$B/handoff/routed-s1/obd-solar.kicad_pcb" "$O/ordinary/"
sha256sum "$src" "$O/ordinary/obd-solar.kicad_pcb"
python "$S/preflight.py" "$src" > "$O/pre.log" 2>&1
python -m haslam.stage.dispatch prepare "$src" "$O/specialist" > "$O/specialist2.log" 2>&1
EVAL_ONLY=1 bash "$S/layout.sh" "$src" "$O/ordinary" 1 > "$O/ordinary.log" 2>&1
```

Use the same seed, input and restart budget for both fresh runs. The control
turns off discovery through the module specification. The rest of the host
pipeline stays enabled. The two arms run sequentially. The 300 seconds
refer to counted placement and routing work, with additional time for
dispatch, finishing and checks. This does not establish equal wall time.

```bash
printf '%s\n' '{"schema":"haslam.modules/1","automatic":false}' > "$O/ordinary.json"
export HASLAM_LAYOUT_PARALLEL=1 HASLAM_TIME=300
for arm in automatic control; do
    if [ "$arm" = control ]; then export HASLAM_MODULE_SPEC="$O/ordinary.json"; fi
    d="$O/$arm/s1"
    mkdir -p "$d"
    rc=0
    bash "$S/layout.sh" "$src" "$d" 1 > "$d/layout.log" 2>&1 || rc=$?
    echo "$rc" > "$d/exit-code"
done
```

## Evidence and scope

| Check | Observed result |
| --- | --- |
| Source SHA-256 | `b4b009324becb9b1b027826777fd6ee31433a6db138ee4227a503e1331468f89` |
| Archived ordinary board SHA-256 before refill | `8a7e09f9d4cd686c355bac7e93fdd688b2f529f123a22c886fe35e1769407614` |
| Static preflight | 9 passes, 1 warning, no failures. The optional placement probe was omitted. |
| Fabrication profile | `jlc-2layer-1oz`, 11 setup limits and 3 rules checked. Both copper layers are 35 µm. |
| Operating intent | 27 applied values, none unmatched. Three cell states have voltage, current and switching frequency. U401 still uses a class estimate for its supply draw. |
| Automatic proposals | 7 offers for charger U201. Both U301 states declined because their terminal nets were ambiguous. |
| Archived ordinary layout | 0 opens, 4 starved thermal errors, 8 nets failing the branch-current width gate. This reference has a different historical routing budget. |

The failing archived nets were `/CHG/CHG_CS`, `/USB/BB_SW1`, `/USB/BB_SW2`,
`CHG_OUT`, `OBD_RAW`, `PV_IN`, `VBAT` and `VBUS`. The project contains
the original rule and intent sidecars. The handoff does not include the
source schematic, so its parity count cannot establish schematic equivalence.

## Initial host results

The initial run used `$HASLAM_HOME/panel21` as `O`. The automatic arm placed
`stage-0-3.module.json` as a rigid macro in the first policy. The log under
`automatic/s1/work/restarts/policy1/restarts/a0/log` reports 84 proposals
from all seven variants and 42 nondominated choices. **The delivered board
retained no specialist.** The first policy failed to write the selected stage,
and the host eventually chose the second policy's ordinary route.

On rechecking a copy at `e9846333`, board SHA-256
`1f1ef7e485587b9d6ec9ce82d67fec3e103dc857d0e0e8d5558f62250530461b`
survived refill unchanged. Pad identity and mechanical checks passed. The
automatic arm had 15 starved thermals, 7 clearances and one open between
two `GND_F` zones. The width gate failed `/USB/BB_SW1`, `/USB/BB_SW2`,
`PV_RAW`, `VBAT` and `VBUS`. The automatic layout took 1,142 wall seconds.
Restart reported 854.9 CPU seconds versus 712.9 for the control. These
figures exclude subsequent finishing. Both arms chose phase two.

The control took 1,338 wall seconds. Its copy reproduced 7 starved thermals,
7 clearances and 5 opens across GND, `/BLK/CMP_INP`, VBAT and `/USB/BB_SW2`.
Its width failures were `/USB/BB_SW1`, `/USB/BB_SW2`, `PV_RAW` and `VBUS`.
Neither board passed the delivery gates. This comparison measures a
fallback path and cannot establish a benefit from retained specialist copper.

The ordinary control finished at 1,338 wall seconds. Its replay recorded
14 errors and five opens. Width failed on both USB switch nodes, PV_RAW
and VBUS. Neither arm produced a passing host. A successful process exit
only means the pipeline wrote a result. These runs used the same counted
budget and different CPU time.

### Why the hold failed

The first policy's `restarts/report.json` records a 241.7 s finish reserve
inside a 408.19 s wall ceiling. At 203.91 wall seconds only 14.17 counted
seconds had accrued. The `place/pcbnew-probe` timeout logged a limit of
0.0 s. Probing in that worker directory with the same configured Python
later succeeded. The old error incorrectly implied a missing KiCad install.

The follow-up in `$HASLAM_HOME/panel21v2` uses the same source SHA-256,
seed, commands and counted budget on `e9846333` with the specialist wall
reservation and runtime diagnostics patch. It resolves KiCad before the
specialist placement, applies the existing placement share to available
wall time after the finish reserve, and releases the remaining time for
writing and routing. Ordinary placement keeps its existing allocation.
The second run started after the prior control finished.

### Follow-up on the internal clearance failure

The revised worker held U201 with three zones and four vias. It rejected
the result for one clearance error. The delivered automatic board again
used ordinary routing. A fresh gate replay at `c7fea426` kept the board
hash unchanged, verified pad identity and mechanics, and found 8 starved
thermals, 13 opens and width failures on `/USB/BB_SW1`, `/USB/BB_SW2`,
`PV_RAW` and `VBUS`.

The second control also passed pin identity and mechanics with an unchanged
board hash on replay. It had 9 starved thermals, 7 clearance errors, 3 opens
and the same four width failures plus `VBAT`. Both arms kept the second
restart policy. Automatic took 678 wall seconds and control took 1,092.
The restart CPU totals were 544.8 and 578.4 seconds respectively. Both
boards still failed the electrical gates. No efficiency or dominance
claim follows from the differing error and open counts.

The worker removed the failed temporary board when selecting its fallback.
An isolated placement replay used the same source, seed 1000, 127 counted
seconds, 30% placement share and 164.944 s initial free wall time. It stopped
at the first legalizer check and saved the copper before removal. The replay
yielded 46 nondominated proposals instead of the original 39 out of 84.
It reproduced a single new clearance error with no additional open nets.
The original coordinates cannot be established from the fallback log.

KiCad identified Q202 pad 1 (`/CHG/DRV`) and a 0.5303 mm segment on
`/CHG/SW_CHG`. Their separation was 0.4613 mm. The host's custom
`IR:functional./CHG/DRV.0.6mm` rule requires 0.6000 mm. Both features
belong to the rigid stage, so moving the entire stage cannot resolve the
error. Removing its copper eliminated the clearance error. The independent
proposal check predicted 0.461331 mm for the same pair.

### Compare old and regenerated copper

Three sets of seven offers were tested at the same U201 anchor pose
(48 mm, 33 mm, 90°). On separate copies, `haslam.stage.integrate.hold`
placed each module on `hold1/it00/placed.kicad_pcb` with overlap allowed.
KiCad then removed all unrelated footprints, leaving U201, Q202, D202,
L201, C201 and C203, the original stackup, pours and rule files.
This isolates internal fixed copper conflicts. Only clearance errors from
KiCad's refilled DRC are counted in the table. The relevant sets are the
original `automatic/s1/work/dispatch-*/offers` in `panel21v2`, the first
revision `pose27/fresh/dispatch-jd48o_n3/offers` and the retry using
pair-specific spacing in `masked27/fresh/dispatch-_whl2xps/offers`.

| Variant | Original errors | First revision | Pair-specific retry |
| --- | ---: | ---: | ---: |
| 0 | 10 | 7 | 0 |
| 2 | 7 | 7 | 0 |
| 3 | 1 | 0 | 0 |
| 4 | 1 | 0 | 0 |
| 5 | 2 | 1 | 0 |
| 6 | 3 | 2 | 0 |
| 7 | 10 | 8 | 0 |
| **Total** | **34** | **25** | **0** |

The proposal check rejected all seven original offers, consistent with
KiCad. Regenerated variant 4 also had zero other DRC errors in isolation.
Regenerated variant 3 had one starved thermal on U201 pad 2 in the
isolated scene. That depends on how the surrounding ground zone fills.
The pair-specific retry cleared every internal clearance failure. The
number of starved thermals in isolation stayed at seven across the seven
offers in all three sets. Reports are under `panel21v2/isolated`,
`panel21v2/isolated27` and `panel21v2/isolatedretry` respectively.

A separate host test used the bare board from the replay's first legalizer
call. Both variant 3 offers were applied to copies at U201's replay pose
(84.251 mm, 42.801 mm, 180°). Only the temporary locks of the six held
footprints were released on the test copies for `haslam.module.apply`.
All 94 poses, including side and rotation, matched the replayed held board
exactly after the operation. Both runs dropped temporary keepouts, kept
the project and rule files, and reran KiCad. The original offer added one
clearance error, the replacement added none. Neither increased the count
of open connections on any net. The bare board already had 10 starved
thermals and 128 opens. Both held boards had 9 starved thermals and 121
opens. These are intermediate, unrouted boards.

To repeat the comparison on the saved artifacts, activate the same bench
environment and run the following from the checkout root.

```bash
V="$HASLAM_HOME/panel21v2"
for name in confirm-hold/bare compare3/old compare3/fresh; do
    "$HASLAM_KICAD_CLI" pcb drc --refill-zones --severity-all --format json \
        -o "$V/$name.recheck.json" "$V/$name.kicad_pcb"
done
python - "$V" <<'PY'
from pathlib import Path
import json, sys
from haslam.stage.legal import compare
root = Path(sys.argv[1])
def load(name):
    return json.loads((root / (name + ".recheck.json")).read_text())
reference = load("confirm-hold/bare")
for name in ("compare3/old", "compare3/fresh"):
    verdict = compare(load(name), reference)
    print(name, verdict["new_errors"], verdict["unconnected_nets"])
PY
```

The second automatic attempt wrote the charger stage at U201 with three
zones and four vias. KiCad found one additional clearance violation, so the
host removed the stage. The next pose exceeded the available time. The
runtime correction worked, while the delivered specialist is still unproven.
Follow-up builds retain the rejected pose, nets, positions and DRC items
in the stage report even if the subsequent hold times out.

### Distinguishing inherited and introduced thermal errors

The third automatic run used a 300 s restart budget. A fresh copy check
found 9 starved thermals, 7 clearances, 3 opens and 5 width failures. The
delivered route retained no specialist. Its first policy had reported one
excess thermal error but listed all eight starved pads in the held board.
It deleted the reference on fallback. This log cannot establish which
part gained a failure. The second hold ran into the wall reservation. Its
budget ledger shows zero seconds for KiCad despite a much larger nominal
timeout in the exception.

The stage gate now matches the zone and pad UUIDs and the affected layer
before attributing a thermal error. It records introduced and resolved
items separately, counts persistent faults and labels missing identities.
The existing per-type and per-net gates still apply. A swap of equally
many faults appears in the evidence even if it does not change those counts.

An isolated replay used the third worker's snapshot, seed 1000, 127 s
counted work and its first two logged placement windows of 49.356 and
8.902 s. It stopped at the first hold, before routing. Variant 3 retained
the same anchor and yielded the same 14 nondominated choices from 24
trials. The surrounding placement differed from the deleted worker.
KiCad found four persistent starved thermals and one newly starved U201
pad 2. The pad required two spokes to `GND_F` and had one. Ground copper
from the stage covered the entire pad at higher priority. Removing the
stage's ground zone alone cleared that new error. Removing the other
zones, the widest ground trace or all nearby ground traces did not.

On that fixed placement only zone priorities changed in the following
experiment. Area is the union of refilled front-layer ground zones, in mm².
All variants retained six members, 62 tracks, four vias and three full zone
outlines and had 121 open connections on this intermediate board.

| Ground priority, module / host | Extra DRC errors over bare | Ground fill | Inside module ground outline |
| --- | --- | ---: | ---: |
| 1 / 0 | One starved thermal | 5195.62306 | 62.11446 |
| 0 / 0 | One intersecting-zone error | 5195.58538 | 62.07673 |
| 0 / 1 | None | 5195.58538 | 62.07673 |

The last case placed the input and switching pours at priority 2 to keep
them above both ground zones. The host took over most of the fill. The
ground zone union lost 0.037739 mm² and gained 0.000054 mm² elsewhere.
Including pad, track and via envelopes, the estimated net reduction was
0.03494 mm². This does not measure loss or impedance.

The new trial runs only for identified thermal regressions involving an
overlapping module pour of the same net. It preserves locks and the order
of other host and module zones on each shared layer. It records priority
changes, hashes, retention, fresh KiCad results and added and removed fill
by net and layer. It requires a fresh comparison against the bare board.
If the host's original priority is zero, the trial must renumber unlocked
zones to place the module below it. An external benchmark that prohibits
any edit to host priorities must treat that case as a changed host.

For the fourth automatic run the restart budget increased to 600 s. Its
live pre-routing DRC reports survived in `$HASLAM_HOME/thermals29`. The
original hold was legal without the new priority trial. Eight starved
thermals and 128 opens became seven starved thermals and 121 opens. The
resolved thermal was U201 pad 2. A later power-copper finishing trial
introduced a starved thermal on R313 pad 2. Neither result proves a clean
final route.

### The return path after routing

In the fourth run's first policy, the bridge repaired 39 opens down to
35 by stitching pours. The first DRC after spreading measured 103 opens.
All 68 additional opens were on ground, which went from 7 to 75. The
ten starved thermals disappeared at the same time. The spread added four
soft zones for two full-width feeds. The requested widths were 12.811 mm
and 67.188 mm, both on front and back. The later last-mile pass reached
60 opens with four errors. The ordinary fallback had 41 opens with 15
errors and won under the current connectivity-first ranking. Policy two
then won the restart with nine opens and 13 errors before postprocessing.

The phase-one router cleaned up its intermediate copper. To isolate the
effect of spreading, the saved third-run replay was tested with its own
feed currents and automatically generated pours, keeping every other
object fixed. The routed host differs from that run. Two independently
generated full proposals raised 121 opens to 148 and 143 respectively.
The trial omitting the largest feed reached 128. All additional opens
were on ground. The software rejected each proposal. These measurements
establish a failure mechanism and do not predict the final routing yield.

The joint stage now tries spreading on private copies of the routed host.
Each trial uses KiCad refill and DRC with the original project rules.
The candidate must preserve the count of opens on every net, and the
count and identities of errors may only improve. A rejected multi-net
proposal permits one trial omitting the largest feed by proposed area,
then only the module's spreading. Any check failure leaves the reference
intact. The stage report's `spread_trials` records attempted feed nets,
faults, connectivity and retention. Predicted feed losses are proposal
estimates, including for rejected copper.

The finish gate also tested the identical full 133-entry change set
seven times during the first policy, including its initial check. A
successful first half followed by the second half can recreate the
original change set at every bisection level. The gate now splits a
previously rejected set directly after two stable reference checks.
It excludes noisy and capped cases, never infers a success and retains
the last KiCad-approved subset if a later check times out. The finish
report counts these skips in `duplicate_rejections`.

### Recheck on copies

Run the following after the selected arm has finished. Use the original
offer directories because the module audit verifies the hashes of those
offers. The audit is invoked explicitly because `EVAL_ONLY=1` skips it.

```bash
recheck_host() {
    old="$1"
    src="$2"
    dest="$3"
    stem=$(basename "$src")
    mkdir -p "$dest/eval" "$dest/work"
    cp "$old/$stem" "$dest/"
    cp "$old/eval/modules.json" "$dest/eval/"
    cp -a "$old/work/restarts" "$dest/work/"
    sha256sum "$dest/$stem" > "$dest/initial.sha256"
    EVAL_ONLY=1 HASLAM_EVAL=0 bash "$S/layout.sh" "$src" "$dest" 1
    sha256sum -c "$dest/initial.sha256"
    python -m haslam.stage.dispatch audit "$src" "$dest" "$dest/$stem"
    python -c 'from pathlib import Path; import sys, size_search; print(size_search.gates(Path(sys.argv[1]), require_modules=True))' "$dest"
}
recheck_host "$O/automatic/s1" "$O/input/obd-solar.kicad_pcb" "$O/check-auto"
```

Check each arm's `s1/layout.log`, `s1/exit-code`
and `s1/RESULT`. Inspect `s1/eval/modules.json` for actual retained use and
study coverage, then `s1/eval/drc.json` and `s1/eval/width.json` for eligibility.
An offer alone does not establish use. A successful shell exit alone does
not establish a passing layout. This run defers full intent scoring until
the mechanical, connectivity and width gates pass. U301 needs a verified
four-switch terminal mapping before this board can demonstrate full specialist
coverage. No controller evidence or converter deck was invented for the panel.

## XT30 delivery replay

Separate from OBD solar, the local `m20-buck6-2309/p0` fixture used
`netlist_with_estimates` on the original route for width currents. Its
production challenge used seed 1, one local round and zero global rerouting
seconds. There was no coupled converter deck. Source SHA-256 was
`a764a7a601cdf9418f8c47e8d07b40ba47d72af881f2c54df11841ddb02ace60`.

Both actual delivered files were reopened on copies at `e9846333`. Both
retained `stage-0-7.module.json` for U7 according to `production.verified`,
passed pin identity and mechanical checks, and had zero DRC errors, opens
and width failures. Neither matched a recorded spatial pose. The measured
intervals below are from the original certification run, which evaluated
four mesh pitches (0.32, 0.24, 0.18, 0.14 mm) and three additional half-cell
offsets at each of the three finer pitches. The gate replay did not repeat
those 13 solves per board.

| Candidate | Copper loss, mW | Loop inductance, nH |
| --- | ---: | ---: |
| Incumbent | 5.718–6.391 | 0.892–1.115 |
| Delivered local child | 5.623–6.361 | 0.914–1.160 |

Both survived the frontier. Their order is unresolved and the balanced
recommendation remained the incumbent. The estimates cannot establish
application-level efficiency without actual operating currents.

```bash
xt="$HASLAM_HOME/production21/buck6"
search="$xt/main/population/s1/tmp5vic7x8c/search"
recheck_host "$xt/s1" "$xt/in.kicad_pcb" "$O/check-xt0"
recheck_host "$search/delivered/s1-p0" "$xt/in.kicad_pcb" "$O/check-xt1"
python - "$xt/in.kicad_pcb" "$O/check-xt0" "$O/check-xt1" <<'PY'
from pathlib import Path
import sys
from haslam.stage import production
source, *boards = map(Path, sys.argv[1:])
for board in boards:
    print(board.name, production.verified(source, board)[1])
PY
```

## Track conflicts and historical counts

Starting with HaslamBench score 18, production DRC, independent benchmark
checks and the restart judge use KiCad's
[`--all-track-errors`](https://docs.kicad.org/10.0/en/cli/cli.html).
Keep scores through version 17 and unmarked DRC receipts separate from
`track_check=all-track-errors/1`. Recheck the same input, reference and
output boards before comparing a historical layout under the new mode.
KiCad still caps the number of reported violations per type.

On the 94-footprint solar host at `72d3680b`, first routing pass, the
original and UUID-canonicalized copies had identical track and via
multisets. KiCad 10.0.9 with zone refill reported 14 and 13 errors
respectively under the previous settings. With all track errors enabled,
both had the same 15 conflicts, including eight clearance violations and
seven starved thermals. Both had 21 opens. The earlier counts describe
the historical runs. This check measures the same saved copper without
re-optimizing it.

For a controlled replay, place the board's project and rules beside each
copy under the same stem and run the following for each copy.

```bash
kicad-cli pcb drc --all-track-errors --refill-zones --format json \
    --severity-all --units mm -o "${board%.kicad_pcb}.all.json" "$board"
```

The step cache includes the full KiCad argument list. A change in track
reporting mode invalidates the DRC entry. The board-step cache also
includes the engine source digest. The benchmark remeasures unmarked
prepared input and human reports when computing a fresh score.

## Signal access and rule transfer

The v10 and v11 solar witnesses both retained the two stages after the
restart fix. V10 ended with 17 opens and v11 with 12. Each had 11
historical errors and 12 with all track conflicts enumerated. Both left
BB_RT, BB_VC and BB_EN open. These are different searches with the same
configured budget. Recorded overruns preclude a matched-compute claim.

**Controlled replay.** At the same two poses, holding the original stage
copper left three of four signal spans blocked by hard fills or spacing.
At 84383bea an additive alternative places short escapes and vias before
host routing. The new U301 stage retained 168 segments, 17 vias and 10
zone outlines. With actual refills and all module copper fixed, the same
last-mile procedure closed four of four spans simultaneously versus one
of four before. Five pre-existing starved thermals remained. This isolates
local accessibility from whole-host performance.

**Production failure.** V12 offered and selected the fanout but refused
the second hold. The source and first placement used 0.15 mm clearance.
Intermediate hold boards had lost the project, so later steps used 0.2 mm
and rejected the 0.15181 and 0.15159 mm gaps. At b7258288 private hold
boards carry the source project and custom rules between applications.
Repeating the same production hold retained both stages exactly. Removing
the sidecars reproduced rejection. Full layout still needs a fresh run.

**Production v14, archived at 5a2719bb.** Both specialist holds passed.
Independent measurement found 239 locked tracks and vias. At phase 1
the bridge nevertheless routed six illegal spacings between CHRG_N and
VG_CHG. The KiCad project requested 0.600 mm while the actual DSN
requested 0.150 mm. The nearest raw separation was 0.1593 mm. Testing
only one item against pair conditions before class grouping hid the
distinction. The representative pair had no such clearance. Phase 1
reported one open and 14 errors. Phase 2 resolved the open but retained
six clearance errors and eight thermal errors. The thermal retry removed
four of the latter. These are intermediate counts.

6b2f59a0 now fingerprints one-sided selectors within pair conditions
before compressing routing classes. On the saved production board,
5,112 explicit pair and layer comparisons against the rule evaluator
and parsed DSN showed 96 underestimates and 16 overestimates before
the fix and zero afterwards. The class count increased from 15 to 33.
Observed plan time increased from 3.53 to 6.90 seconds under load.
Agreement with the shared evaluator does not substitute for actual
KiCad verification of the newly routed host.

**Electrical assumptions on the earlier closed checkpoint.** The six
width failures at threefold stress on close127 did not recur at nominal
currents. At 0.45 and 0.32 mm the typical thermal estimates for Q202
were 103.6 and 109.4 °C, and for U301 100.2 and 104.0 °C. These depend
on assumptions about heat sources, mounting and power paths. A newly
reported inconsistency is the nominal 19.3 mA class estimate on U402's
output, which exceeds the ideal 9.3 mA available through R403 at
12.6 V in and 3.3 V out. This is a reason to verify the assumed loads
and supply path. No inferred load or temperature is a design limit.

## Solar v14 and v15 outcomes

Both automatic runs requested 600 counted seconds at seed 1 with one
worker. The pipeline reached audit in 1,972 and 1,596 wall seconds
respectively. Contention and differing charged work prevent interpreting
the wall times as speedup.

| Final | Opens | Clearance errors | Thermal errors | Warnings |
|---|---:|---:|---:|---:|
| v14 | 0 | 6 | 3 | 265 |
| v15 | 15 | 0 | 7 | 107 |

Independent KiCad and connectivity checks confirmed both failures.
Both held 239 specialist conductors and all required zone outlines.
The actual v15 DSNs now meet all 5,112 tested net-pair/layer requirements
in both phases, including the previously missed 0.600 mm rule.
Rechecking after the identity predicate correction gave identical
class assignments and 528 interclass rows. This resolves the original
clearance discrepancy. The candidate still fails delivery.

Three additional controls identified separate bottlenecks.

1. The initial v15 evaluation had 242.8 s remaining but a final-copper
   reservation of 243.6 s left the DRC subprocess 0.01 s. Replaying
   with scoped reservation reallocation provided 17.61 s. KiCad finished
   in 8.22 s with 20 opens and nine errors on the saved phase-one board.
   The outer ceiling did not change.
2. Holding zone outlines did not preserve fills. V14 lost 14.609 mm²
   by individual zone versus the initial naked hold. Most reappeared
   in other same-net fills. About 0.189 mm² remained absent even after
   accounting for other copper. In a separate controlled comparison
   against the board immediately before power copper, expansion with
   protected fill boundaries preserved all 13 core zones by the grid
   check. It retained 136 widened segments, ten ground vias and 21 new
   zones. Old expansion retained 135, ten and 27 respectively and
   changed eight held fills. Both ended at zero opens and nine errors.
3. The v15 fixed-copper challenge found twelve connections, but a
   thermal regression and a small lost fill invalidated the batch.
   Reverting only conflicting groups recovered ten. Continuing from
   the accepted subset reduced 15 opens to two with nine thermal
   errors. A separate guarded replay prioritized previously blocked
   nets and reserved minimum webs. It reached two opens and eight
   errors. One more negotiated pass reached one open with eight
   errors and no detected core loss. These checkpoints precede final
   expansion. The remaining gate-drive path still requires a solution.

No replay here changes the recorded end-to-end results.

## Solar closure and thermal checks

- On the v15 checkpoint, neighbor147 selected the blocking gate route
  first (nine pieces removed and rerouted), leaving zero opens with
  eight unchanged thermal errors and all held copper preserved. Earlier
  ordering tried 67 PV_IN pieces unsuccessfully first. Fine escape
  raster helped independently. Off-axis launches alone were insufficient.
- Fresh automatic v16 (ac0d29d9, seed 1, 600 counted seconds) reached
  zero opens, two starved front ground thermals (U202.2, J301.A12),
  111 warnings. The audit failed. Wall 876.1 s, total CPU 1275.5 s,
  method CPU 1222.1 s. Both specialist placements remained, with 239
  locked tracks/barrels and 13 protected zones, no via-in-pad. Each
  exported phase matched all 5,112 pair-layer checks. Filled copper
  differed by 0.15626 mm² from the standalone hold, mostly U201 ground.
  No further protected core loss occurred during final power expansion.
- 91960bba replayed v16 using two offset spokes and one stitching via.
  Errors fell 2 → 1 → 0 without new warnings or held loss. At the
  earlier a0 checkpoint both alternative paths independently used three
  legal 0.6/0.3 mm ground stitches where 1.94/0.82 mm could not fit.
  One open closed with five thermal errors unchanged. Three centered
  spokes and the same offset and stitch sequence cleared those errors.
  These are controlled replays. A new end-to-end run is required.

At the declared 3 A DC maximum both BB_SW1 and BB_SW2 fail the
9 K rise screen. The 0.90 margin also sets the effective density
limit at 251.73 A/mm². a5b0b663 exposes both limits and distinguishes
input confidence from numerical evidence. Over 0.25 to 0.0625 mm
pitches rise went from 11.23 to 11.55 K and 11.88 to 12.31 K.
SW1 density crossed the limit once at 0.18 mm. An independent
equipotential-pad finite volume check at 25 and 20 µm gave SW1
12.19/11.91 K, 259.41/256.04 A/mm² and SW2 12.97/12.80 K,
294.55/289.17 A/mm². The production 12k cell cap and peak search
do not establish a rigorous bound. The planned 1.06546 A case
would dissipate much less under square-law scaling. Neither that
estimate nor a clean DRC certifies switched electrothermal behavior.

## Solar v18, intermediate board only

Automatic execution at 583c46a3 offered 22 U201 and 12 U301 variants.
The chosen phase 2 closed all connections. Independent inspection after
host closure and power expansion, before module refinement, found:

- All 94 parts remained. The U201 trial 2 halo and U301 trial 6 egress
  fanout halo matched their offer hashes and delivered all 53/2/3 and
  167/17/10 tracks, vias and zones respectively. Both were original
  variants. The generated switch offsets were available but not selected.
- No moved footprints or lost locked items relative to the input of
  power expansion. Reopening both snapshots **with the same project**
  confirmed 13 held zones without lost fill. Opening the renamed backup
  without its sidecars instead reported a spurious 0.03392 mm² loss.
- Independent KiCad refill with all track errors gave 0 errors, 0 opens
  and 262 warnings before finishing. PCBnew reported 0 opens and one
  pad cluster per watched signal. No final release verdict yet.

In an isolated software ablation, the corresponding U301 challenger
contributed seven widened track envelopes at the retained pose. We held
the original pours fixed as designs and refilled them, excluding the
two changed challenger polygons. The result had zero errors and opens,
but lost 0.02858 mm² of protected VBAT fill and 0.000053 mm² of ground
fill. Reject this overlay. The pre-pour local screen (17.301 → 15.505 mW)
uses a different excitation and scope. At 3 A DC the refilled switch
nodes together saved only
0.317 mW. SW1 fell from 11.23 to 11.01 K rise, 252.4 to 244.8 A/mm².
SW2 was unchanged at 11.88 K and 309.3 A/mm². Both still fail the
thermal screen. This controlled track-only result does not measure
a fresh placement or the complete offset offer.

## Routing demand experiment while v18 refines

The width gate reads explicit i_max from netlist.json. Dispatch was
using a normalized winding probe even to reserve routing space. The
injection file specifies relative currents only. Simply substituting
the design maximum for every layout calculation (study161) routed
0/8 four-switch seeds, versus the original 1/8. The placement model,
switching states and layout probes need different interpretations.

study162 kept placement and scoring fixed, changed occupancy, allowed
18 negotiation rounds and compared grid pitches of 0.125, 0.10 and
0.08 mm with a 3 A demand. Each recovered seeds 0 and 6. The 1 A
control at 0.10 mm also recovered both. Credit for the extra seed
cannot be assigned to current scaling alone. e5cf655e uses 0.10 mm
and the matched winding rating for a separate retry on failed or
trapped layouts. The switch nets must agree on positive finite ratings
and match actual pin sets. Cleared offers keep their normal 1 A probes.
The receipt binds the netlist and records the separate routing demand.

Cold study163 preserved all 34 v18 offer hashes, with 26 additions.
On the original unplaced host the overlays encountered unplaced parts,
so discard those measurements. Reapply the four seed 6 fanout halo
alternatives to the automatically placed but unrouted v18 host. All
retained their intended geometry. There are still 103 host opens,
as expected before routing, and four thermal errors. Both capacity
variants also conflict with neighboring host parts, including C302 and
D301, so require fresh joint placement. With a project refill the
original offset variant screened SW1 at 8.86 K and 207.7 A/mm²,
versus 11.23 K and 252.4 A/mm² in its parent. SW2 still failed at
11.79 K and 309.3 A/mm². This suggests that regenerating the pour
matters. No final board or hardware result follows from this test.

## Solar v18 final and independent replay

The 94-part host completed in 5,525 wall seconds. The 600 counted
seconds cover the restart portfolio only. Refinement took 3,527 s
and final evaluation 866 s. The resulting board is an engineering
candidate and fails electrical requirements.

- Final SHA-256 a1ce19587200f8be85b01506f3979a68b7d3ff188a35ad0549b7b807a7331634.
  Independent KiCad checks with the original sidecars and refill
  found zero errors and zero opens. Of 107 warnings, 94 concern
  footprint libraries, 12 silk and one a copper sliver. Separate
  assembly checks include tombstone warnings. PCBnew found zero opens.
  No component pose changed relative to the pre-expansion checkpoint.
  All 239 locked segments/barrels and 13 protected zone fills survived.
  Both claimed specialist offers were independently reconstructed.
- Three edge loops were computed, including the separate buck and
  boost states of U301. Local 0.125 mm window estimates of loop
  inductance were 2.162 / 1.629 / 1.282 nH versus whole-board
  2.305 / 1.724 / 1.347 nH. These share a solver. The nominal DC
  copper estimate was 49.90 mW. The 3 A switch checks still failed.
  Worst feedback and MPPT pickup estimates were 64.65 and 16.36 mV
  against 12 mV. Worst track rise was 32.98 against 20 K.
  U301 reached a modeled 217.6 °C at corner 20 against a 125 °C
  requirement. This is a warning under assumed component and switching
  parameters, not measured performance. Recheck dissipation provenance
  and whether mutually exclusive states contribute to the same load.
- The old report marked intent complete even though the U201
  overshoot requirement matched no observation. The loop observation
  belongs to external Q202. A controller VCC requirement still needs
  a measurement at its actual terminals. A replay marks T-OS201
  incomplete and preserves all other tier costs.

Independent interval comparison reconstructed both eight-entry
fronts, including the incumbent in each. Reopening the 16 records
yielded only 12 distinct board hashes. In both studies switch_pour
duplicated parallel_pour because the winding had no pair of vias.
Six alternative records displaced protected zone fill by 2.54 to
23.42 mm² per record, including same-net ownership changes. None was
adopted. The retained incumbent passed. These were diagnostic fronts,
not eight independent feasible alternatives per cell.

5599ecb3 clips proposed additions against the actual held refill and
checks zone retention before the expensive electrical solve. Surface
switch proposals now use loss samples when there is no plated switch
pour. The receipt identifies actual refilled nets. In protect171 five
of six rail-only proposals preserved all held fill, one would be
rejected for 0.0000042 mm² remaining loss. Both surface switch
proposals ran out of room. Matching priorities introduced intersecting
zones. Inserting a separate priority below held copper avoided those
errors but still displaced 0.0000062 and 0.0000339 mm² and barely
changed U301 sheet losses. Neither priority experiment was promoted.

## Solar v19, frozen e5cf655e

Automatic selection retained U201 trial 2 halo and chose U301 trial
6 capacity with egress, fanout and halo. The delivered counts were
53/2/3 and 182/15/11 tracks, vias and zones. Independent checks
reopened the project with matching sidecars. The 252 locked routing
items and 14 protected zone fills survived. KiCad and PCBnew found
zero opens. Four starved front ground thermals remained at U202, J301,
R215 and C210. There were 126 warnings including 22 copper slivers.
The study was correctly blocked. This run failed acceptance.

At the declared 3 A DC screen, SW1 went from 27.371 to 22.542 mW
and 11.23 to 8.39 K, with 244.4 A/mm². SW2 went from 27.070 to
27.595 mW and 11.88 to 12.37 K, with 297.5 A/mm². This trades a
7.9% combined loss reduction for worse peak rise. Host placement
and the rest of the routing also changed. Do not infer from the
0.25 mm screen that SW1 has a converged pass, or compare overall
efficiency without full evaluation.

### v19 closure replay

The frozen policy 2 checkpoint ccf8cbef had seven starved thermals.
Centered and offset spokes left four. Repeating the same island
stitch did not improve them. On the two pads without suitable escape
space, the unused through-plane landing must be selected together
with the spoke and the near-face fill. A nearest via alone cleared
one error. Favoring the existing fragment with annulus overlap cleared
both. The last two pads shared a sliver between foreign tracks, with
a 3 mm foreign conductor directly below. Neither had a straight legal
via escape. Shifting a parallel pair of unlocked tracks by 0.5 and
0.625 mm while retaining endpoints and widths gave room to refill one
thermal and add the last spoke. A 0.35 mm shift was insufficient.
The editor reserialized unrelated geometry, so production now replaces
only the selected segment blocks and checks the surviving objects.

042ecd80, tc192: the actual counted-work host_close entry point reduced
7 → 5 → 4 → 2 → 1 → 0. Independent KiCad with original sidecars
and PCBnew on 4d40a60f confirmed no opens or errors. All component
poses, original zones, 252 locked items and 14 protected fills
survived. This pre-finish checkpoint still had 309 warnings, including
four dangling tracks and 22 slivers. This is a closure replay only.
The bundle operator excludes locked tracks, arcs and detected
differential pairs. Changes in impedance, timing and coupling of
otherwise unconstrained host traces need separate checks.

## Solar v19b, frozen 042ecd80

The 600-work-second production portfolio retained seed 2. Layout reached physics at 3547 elapsed seconds. The evaluator reported 823.6 s. The job failed closed on T-OS201. Board SHA-256 prefix 52de26650903 is a diagnostic candidate only.

- Independent KiCad with verified project, design rules and intent returned zero errors and zero opens. PCBnew connectivity agreed. Warnings included 22 copper slivers, 94 library issues, 6 silk edge and 4 silk overlap warnings. All 252 locked copper items and 14 protected zone cores survived. Both specialist signatures matched. No component poses changed from before power copper to final.
- Recomputed interval dominance matched both reported study fronts. All 11 study records retained protected fill, with nine distinct board hashes. These are study-level checks only.
- The production width screen passed SW1 at 22.542 mW and 8.39 K, failed SW2 at 27.595 mW and 12.37 K under 3 A, and failed VBUS at 2 A. Worst track rise in the board evaluation was 40.1 K against 20 K. Worst U301 junction prediction was 220.14 °C against 125 °C. These are simulations under priors.
- At U301 feedback the boost contribution rose from v18’s 13.14 to 255.62 mV typical and 64.65 to 1495.95 mV worst. This is a major regression in predicted pickup. Check the transfer and its mesh dependence before drawing conclusions about absolute magnitude. MPPT pickup improved to 6.12 mV worst.
- The controller's own supply response to its external switch was being skipped as if the two were a single physical part. 574db1d3 preserves this transfer when the source pads identify another device. This is a supply.peak observation. It does not establish absolute VCC stress or satisfy an unmatched overshoot.peak term.

## Solar v19b, unchanged board and intent replays

Both input digests matched. The two runs used 824.52 and 720.87 elapsed seconds and 1,623,404 and 1,601,632 KiB process peak RSS, respectively. These single runs do not establish a speed improvement.

- 29e5c380 and 574db1d3 produced identical vectors for the 54 shared supply and pickup pairs. The latter included a single additional pair. U201 PV_IN relative to local ground from its own converter measured 153.68 mV nominal and 525.59 mV worst in the small-signal model. Other sources peaked separately at 41.73, 4.68 and 1.99 mV. Both runs left T-OS201 unmatched. These are per-source estimates of the copper contribution, not absolute controller supply transients.
- The adverse thermal point uses 85% efficiency on each rail. U301 is charged once for 12 W × (1/0.85 − 1) less 49.23 mW winding credit, leaving 2.0684 W. Q202 receives 8.1 W × (1/0.85 − 1) less 66.35 mW winding and 156.25 mW diode, leaving 1.2068 W. Junction predictions rose from 104.3 and 109.4 °C nominal to 220.1 and 215.9 °C. This traces the heat to assumed aggregate losses and their allocation. It does not validate that allocation.
- Independent arithmetic reconstruction from the archived complex transfer and corner currents attributes 1.48824 of 1.49595 V to the boost edge on v19b versus 58.11 of 64.65 mV on v18. Effective signed transfer inductance at 10 MHz was +0.69245 versus −0.02704 nH on the 0.25 mm mesh. Filtered nominal loop effects were only 0.888 versus 0.349 mV. A filtered effect cannot replace the pin-peak requirement. Shared field solves still need mesh checks.

## Feedback placement experiment

- The specialist held about 12 mm of feedback trace in each design. The host routed 42.39 mm in v18 and 57.42 mm in v19b. The divider pair stayed in the module, but four other passives at the node were host-placed. This suggests a source of variation, not a causal attribution.
- Tested an additional placement term using the mutual inductance of the closed compensation path from feedback through unbranched RC elements to another pin on the same IC. It accounts for both pads of each passive, excluding power rails, sense output and branched intermediate nets. On both boards it recognized C302 and R303. Incremental and full score changes agreed on moving R303. Capacitive pickup remained counted only once.
- This predictor got the direction wrong. The added boost contribution was 270.25 mV on v18 versus 19.29 mV on v19b. Actual routed boost pickup at the same nominal corner was 9.15 versus 242.19 mV at 0.2 mm pitch. The existing placement proxy alone was nearly tied. Do not use this straight-line loop estimate to choose winners. The feedback_returns knob defaults off for that reason. Use actual host paths and their return conductors to test further proposals.

## Whole-board return diagnostics

On the 0.16 mm mesh the v18 feedback peak returned to 62.66 mV from 40.91 mV at 0.20 mm. The v19b prediction fell to 1.381 V from 1.417 V. Net topology checks passed at both pitches. The ranking persists but the near-cancellation in v18 is sensitive to discretization.

On each refilled production board the separate first-order sheet model (sus201) at 0.5 mm patch width predicted 10 MHz magnetic contributions of −0.931 and −0.869 nH real respectively. These were evaluated at fixed circuit currents, with electric coupling omitted to isolate the current paths. Their magnitudes favor the wrong design and their signs disagree with the whole-board transfer for v19b. The quantities differ because the latter includes device redistribution and shared impedance. Do not use the first-order magnetic term alone for selection.

The targeted evaluator option `--transfer-probe` with `--sources` solves reciprocal fields for one named victim, while retaining the source's full observer set for corner direction. It reports signed shared and magnetic work grouped by receiving conductor, keeping redistribution and closure residual separate. This split describes the solution at one layout. It cannot predict a conductor removal in isolation. Diagnostic reports intentionally omit DC, ripple, heat, cell windows and loop losses and cannot satisfy production coverage.

## Matched reciprocal diagnostics

At 0.20 mm the targeted probes matched the original single-source peaks exactly and retained all drive corners. The 0.25 mm targeted peaks differed from the multi-source reports by 1.25 mV (v18) and 0.15 mV (v19b). Input hashes matched. The largest closure residual across the four edge solves was below 0.000004 mΩ.

| Board | Pitch mm | Shared | Magnetic | Ground within magnetic | Redistribution |
| --- | ---: | ---: | ---: | ---: | ---: |
| v18 | 0.25 | +0.0001 | −0.0117 | +0.1528 | −0.0148 |
| v19b | 0.25 | −0.1098 | +0.5440 | +0.5247 | +0.2584 |
| v18 | 0.20 | +0.0013 | +0.0382 | +0.1729 | −0.0554 |
| v19b | 0.20 | −0.1050 | +0.0857 | +0.3866 | +0.6749 |

Values are signed reactive equivalents in nH at 10 MHz. Ground is already included in magnetic. The magnetic and redistribution terms change substantially with mesh, even where their sum is stable. Ground remains a plausible intervention target on both meshes. Attribution alone cannot establish the effect of drilling a via.

The diagnostic solver now reuses the source factorization for reciprocal probes and optionally evaluates the derivative of transfer impedance with respect to a weak shunt between two existing lands. The proposal score differentiates both the fundamental magnitude and the edge peak, retaining the largest slope over tied worst corners and all tested pitches. Unsupported or disconnected lands stay unranked. This approximation excludes finite barrel impedance, drill removal, annular copper, mutual terms from new vertical current and changes to fill. Verify any proposed subset after actual refill.

## Paired return-path comparisons

The 0.125 mm whole-board solves gave 62.73 mV (v18) and 1.37146 V (v19b) for worst boost feedback pickup. Neither had topology flags. Finer pitch preserves the direction. The small change from 0.16 mm does not establish a certified error bound, particularly for v18 which varied nonmonotonically.

On the same pre-finish v19b host, adding the existing operator's 44 ground vias reduced modeled worst boost feedback pickup from 1.49610 to 1.21997 V at 0.25 mm and 1.41669 to 1.20279 V at 0.20 mm. These were targeted solves. The magnetic term attributed to ground increased on both grids even as total pickup fell. An optimizer minimizing that term alone would make the wrong decision.

Both archived studies kept the parent. In each, the only obstacle to separated interval dominance for return_stitches was worst_net_w. On U201 its interval was identical to the parent's, and on U301 both endpoints differed by less than 2e-13 W. Comparing one candidate's hottest mesh to the other's coolest mesh made this effectively unchanged net decisive.

The host adapter now preserves the conservative interval frontier and separately chooses a delivery. It compares each case at matching lead assignment, mesh and temperature from the same Study. Preference requires no increase on any axis in any paired case and a strictly separated gain on at least one axis. The study records qualifying candidates, maximum paired differences and the separated axes. Host physics scores are reused across the sheet meshes, so this selection still needs an independent finer field check. The frozen production replay is pending.
