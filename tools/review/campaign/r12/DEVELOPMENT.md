<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Portable review 0.10.4 on two development fixtures

These two previously seen designs tested whether an editor could use the
portable ZIP, resolve a hold and verify a single width change. They have no
competitive weight. Keep both preamp revisions. The wider feed saved about
**0.414 µW** under the imposed 8 mA probe. Both independent electric-field
models found higher capacitive coupling to the receiver, and the saved
board gained an assembly advisory. Overall preference remains unresolved.

## What the editor saw

* **Storm.** The review and handoff both exited 1. The handoff named U1.7
  on Vdd and U1.15 on AD0 as isolated, and showed the declared JP1 bridge
  touching saved ground fill over 0.111699 mm² outside its member pad.
  Native checks before and after refill found exactly those two opens.
  KiCad reported no separate short. The bridge requires a joined-conductor
  model. Its presence alone does not establish an accidental short.
* **Preamp.** Auto chose 0.533939 and 0.266970 mm. Actual meshes differed
  on four loaded rails, six individual loop legs, the sense path and heat.
  Ground nodes rose from 8,213 to 19,067 and heat nodes from 34,664 to
  79,108. The first handoff supplied a local edit and 17 trials without
  a hold. The pitch plan appears under `coverage` on this card and at the
  top level on the held card. In the earlier 0.10.2 trial the default
  0.125 and 0.0625 mm requests reused the same ground and thermal meshes
  and the handoff held the design after a 109.73 s solve. These were
  individual runs with different settings. The faster screen does not
  establish convergence or a general speed ratio.

The width experiment chose one 5.728 mm front-layer supply stroke at
0.20 → 0.40 mm. The program projected it unchanged. The resulting staged
PCB matched the earlier trial byte for byte. KiCad 10.0.9 refilled and
saved separate copies of both designs. The control retained its exact
bytes. Only one width line differed in the edited PCB. Both retained the
original project bytes. An independent native edit reproduced the same
PCB bytes but its helper expanded the scratch project defaults. All paired
measurements use the CLI-preserved projects.

Both preamp copies had zero opens, errors and exclusions. The 67 identical
warnings comprised 46 library checks unavailable in the local configuration,
12 silk-over-copper warnings and nine silk overlaps. Both passed the
independent geometry and edit checks with no changed fill. The staged
receipt matched the verified revision. Schematic parity was not tested.

## Matched measurements

| Quantity | Control | One wider stroke | Interpretation |
|---|---:|---:|---|
| Portable DC loss, finer grid | 4.48500 µW | 4.07076 µW | 9.24% less modeled copper loss |
| Portable worst drop, finer grid | 457.64 µV | 405.86 µV | 51.78 µV less |
| Independent finite volume, wall contact | 4.50030 µW | 4.08496 µW | 0.41534 µW mean saving |
| Independent partial element equivalent circuit (PEEC) | 4.70338 µW | 4.28879 µW | 0.41460 µW mean saving |
| Portable signed reference offset | 17.29–17.40 µV | 17.29–17.40 µV | Same at each grid |
| Independent peak board temperature | 31.36–32.04 °C | 31.36–32.04 °C | Ranges overlap |
| Supply to receiver, coverage model | 1.7624 fF | 1.8160 fF | +0.0536 fF |
| Supply to receiver, panel model | 1.8399 fF | 1.8946 fF | +0.0547 fF |

The portable width test predicted 0.414791 and 0.414239 µW saved. The
refilled portfolio reproduced both to the shown precision. This checks
edit fidelity within the same model. Independently, finite volume at
0.163077 and 0.106 mm with two grid shifts gave 0.41294–0.41892 µW
in paired savings. All land, wall and overlay comparisons favored the
edit. PEEC at 0.30 and 0.20 mm gave a conservative 0.39808–0.43111 µW
saving interval and 51.47–52.18 µV less drop. The finer portable saving
was 0.086% below the PEEC mean, despite the difference in absolute losses.
The nominal and supplemental comparisons used the same two supports.
These ranges describe numerical and model variation, without independent
statistical replication.

Offset, shared return, copper mutual inductance and peak board rise were
unresolved by the independent comparison. The thermal difference interval
spanned roughly ±0.685 K. Compare copper-only mutual terms across solvers.
The portable closed-loop estimate also contains assumed component links
and is sensitive to closure. Each electric model showed about 3% greater
supply-to-receiver capacitance, with changes of +0.0511 to +0.0561 fF
and +0.0452 to +0.0642 fF respectively. Receiver voltage needs the actual
waveform and impedance. The imposed probes, assumed 35 µm copper, package
links and heat sources cannot establish RF performance, junction temperature
or a system efficiency rating.

**Assembly.** Preflight had zero conflicts or advisories. The exact
projected variant omitted `estimated_reflow` even though several other
variants supplied it. Comparing saved copies raised a geometric flag at
R13, a front-layer 0603. At 0.01 mm from the land, pad 1 copper exit grew
from 0.619 to 0.875 mm while pad 2 stayed at 0.200 mm. The nominal pad
width was 0.8 mm. The separate entry reflow estimate still passed
(0.595 → 0.787 against 0.883). Surface the imbalance as an advisory
during projection. Verify actual paste and assembly conditions separately.

## Single-worker cost

Ubuntu under WSL, one pinned CPU, niceness 18, BLAS and OpenMP limited to
one thread. Python 3.12.3, NumPy 2.5.5, SciPy 1.18.1 and Shapely 2.2.0.
Each row gives elapsed time and peak resident memory for that operation.

| Operation | Seconds | Peak KiB |
|---|---:|---:|
| Storm assist and refinement | 5.71 | 83,012 |
| Storm saved handoff | 0.44 | 25,056 |
| Preamp assist and refinement | 44.74 | 430,428 |
| Preamp saved handoff | 1.05 | 30,336 |
| Single-width experiment | 20.75 | 431,296 |
| Assist with exact edit | 46.62 | 429,952 |
| Stage single copy | 2.56 | 55,696 |
| Edited copy refill, save and DRC | 5.39 | 232,444 |
| Matched portable portfolio | 36.23 | 462,592 |
| Independent development stages combined | 399.13 | 517,312 |

Independent stage times were 60.25 s native, 140.96 s finite volume,
21.55 s support selection, 174.48 s fields and 1.89 s reporting.
The wrapper stalled during shutdown after writing the verified two-record
report and report history. It was interrupted at 633.10 s total (exit 130).
The table excludes startup and shutdown from the summed stage times.

## SHA-256 anchors

| Artifact | Digest |
|---|---|
| Portable ZIP | `983d19a067d7cd2d5b5b5015416b3b94ba2736ff89e7018276a815cc3b8ca507` |
| Preamp PCB | `01bea98e84b5c86e7ae85906704524d359a1e8456ea7646458191bd44284c95b` |
| Preamp project | `be4a37e8b75e6113ffe9e035c31c3305aaa3fad91c8ec17c4c8ff2fa988e9113` |
| Preamp loads | `f0edbec67385da0a7dc3bfef706ddde22329c681ca5fa3bcbe34a80b02ea9c49` |
| Preamp checks | `a1bd29fbc4e4597a989556dad3ff8696424884334390a486db087c358e5039ea` |
| Storm PCB | `15c312a4dc60d3866d987d5777add8183c0b0957dd19309696f2ebde3d437a02` |
| Storm project | `2aba6efbf81c14d2601ea6c2c503fb22d00a521a62be6d9e7d7b316484f19d74` |
| Storm loads | `b0dd7632080b4a50c7ea981de51fecc26eb7ed2131c9f15202d15d11f1cd0fe7` |
| Storm checks | `3495c222d99ab1f71a05094abc91d9f4c556d10ef9886d86db73fcfcb9d1280c` |
| Staged preamp | `b4d855e69976225f049b2d1f12f832d6a66e36c66099536a8b9913659a73dcac` |
| Refilled preamp | `9dacbd942ac3fedd602afdd528765b0a3588f59aa901457113c636333fd6d80c` |
| Development referee program | `f38f4e8949d8a9868b1eb2aa253c058d98a95ec2ab9c28ff2b36d1d11bcd1395` |

## Replay with existing development inputs

Use Bash and a fresh empty scratch directory. Set `ARCHIVE` to the verified
ZIP, `FROZEN` to the matching two-case fixture with `a` for Preamp, `b`
for Storm and `inputs.sha256`, `PY` to the numerical Python executable,
`CPU` to one available CPU and `CAD` to the KiCad CLI. Use absolute
environment values so changing directories preserves their meaning.
Run the blocks in order. The source boards remain untouched.

```bash
set -eu
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
export NUMEXPR_NUM_THREADS=1 BLIS_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
work=$PWD
printf '%s  %s\n' 983d19a067d7cd2d5b5b5015416b3b94ba2736ff89e7018276a815cc3b8ca507 "$ARCHIVE" | sha256sum -c -
(cd "$FROZEN" && sha256sum -c inputs.sha256)
cp -R "$FROZEN/a" "$FROZEN/b" .
"$PY" -I -m zipfile -e "$ARCHIVE" .
(cd review-pcb && sha256sum -c SHA256SUMS)
run() { env time -f '%e s %M KiB' nice -n 18 taskset -c "$CPU" "$@"; }
review() { run "$PY" -I "$work/review-pcb/scripts/haslam-review.pyz" "$@"; }
state() { review board.kicad_pcb --loads loads.json --checks checks.json "$@"; }
drc() {
  output=$1
  shift
  run "$CAD" pcb drc --format json --all-track-errors --severity-all \
    --units mm --output "$output" "$@" board.kicad_pcb
}
for c in b a; do
  cd "$work/$c"
  review board.kicad_pcb --netlist > netlist.json
  expected=0
  if [ "$c" = b ]; then expected=1; fi
  actual=0
  state --assist --pitch auto --refine > auto.json || actual=$?
  test "$actual" = "$expected"
  actual=0
  review --report auto.json --handoff > handoff.json || actual=$?
  test "$actual" = "$expected"
done
(cd "$work/b" && drc initial.json && drc refill.json --refill-zones)
cd "$work/a"
state --pitch auto --guide experiments --limit 1 --refine > guide.json
review --report guide.json --handoff > guide_card.json
"$PY" -I - <<'PY'
import json
d = json.load(open("guide_card.json"))
s = d["largest_exclusive_stroke"]
assert not d.get("held") and s["direction"] == "lower_on_both_meshes"
json.dump({"tracks": {s["uuid"]: s["tried_mm"]}}, open("idea.json", "x"))
PY
state --edit idea.json --preflight > preflight.json
state --assist --edit idea.json --pitch auto --refine > proposed.json
review --report proposed.json --handoff --priorities loss,sensing,pickup,thermal > proposal_card.json
variant=$("$PY" -I - <<'PY'
import json, re
load = lambda name: json.load(open(name + ".json"))
p = load("preflight")
assert not p["conflict_count"] and not p["blocked_by"] and not any(p["unresolved_fill"].values())
assert not load("proposal_card").get("held")
v, = [v for v in load("proposed")["assist"]["variants"] if v["edit"] == load("idea")]
assert re.fullmatch("[a-f0-9]{16}", v["id"])
print(v["id"])
PY
)
review board.kicad_pcb --report proposed.json --variant "$variant" --stage trial > staged.json
mkdir -p native/control native/single
cp board.kicad_pcb board.kicad_pro native/control/
cp trial/board.kicad_pcb trial/board.kicad_pro native/single/
(cd native/control && drc initial.json)
for role in control single; do
  (cd "native/$role" && drc refill.json --refill-zones --save-board && drc saved.json)
  cmp board.kicad_pro "native/$role/board.kicad_pro"
done
sha256sum trial/board.kicad_pcb native/*/board.kicad_pcb
review native/single/board.kicad_pcb --before native/control/board.kicad_pcb --preflight > netcheck.json
review native/single/board.kicad_pcb --lands > lands.json
"$PY" -I - <<'PY'
import json
from pathlib import Path
load = lambda name: json.loads(Path(name + ".json").read_text())
key = lambda d: sorted(json.dumps(v, sort_keys=True) for v in d["violations"])
initial = load("native/control/initial")
for role in ("control", "single"):
    for step in ("refill", "saved"):
        d = load(f"native/{role}/{step}")
        assert not d["unconnected_items"] and key(d) == key(initial)
        assert all(v["severity"] == "warning" for v in d["violations"])
assert load("netcheck")["count"] == 0
pair = dict(baseline="control", prefer="probe_W", loads=load("loads"),
            boards={r: f"native/{r}/board.kicad_pcb" for r in ("control", "single")},
            checks=load("checks"), pitch_mm=load("auto")["pitch_plan"]["first_mm"],
            routes={"single": load("staged")})
Path("pair.json").write_text(json.dumps(pair, indent=2))
PY
review --portfolio pair.json > comparison.json
review --report comparison.json --handoff > pair_card.json
review --report comparison.json --tradeoffs > table.json
```

For an independent native replay, set `CAD_PY` to the KiCad Python
executable and `CAD_HELPER` to the existing frozen development CAD writer.
It accepts unique eight-character track prefixes. Keep the full UUID
request for the independent measurement.

```bash
mkdir native/replay
cp board.kicad_pro native/replay/
"$PY" -I - <<'PY'
import json
tracks = json.load(open("idea.json"))["tracks"]
assert len(tracks) == 1
request = {"tracks": {k[:8]: v for k, v in tracks.items()},
           "preserve_nets": json.load(open("checks.json"))["preserve_nets"]}
json.dump(request, open("native/replay.json", "x"))
PY
(cd native/replay && run "$CAD_PY" "$CAD_HELPER" "$work/a/board.kicad_pcb" \
  "$PWD/board.kicad_pcb" "$(cat ../replay.json)" && \
  drc saved.json && drc refill.json --refill-zones)
cmp native/replay/board.kicad_pcb native/single/board.kicad_pcb
```

For the independent solver, set `DEV_DATA` to the existing frozen R11
Preamp data directory, `ENGINE` to the prepared engine working directory
and `DEV_MEASURE` to the development-only `devmeasure12.sh` launcher.
This separate harness provides its own worker and CPU controls. The
portable ZIP requires none of these to run the initial screen.

```bash
"$PY" -I - "$DEV_DATA" <<'PY'
from pathlib import Path
import hashlib, json, sys
data = Path(sys.argv[1]).resolve()
read = lambda p: json.loads(Path(p).read_text())
pair = read("pair.json")
assert read(data / "loads.json") == pair["loads"]
assert read(data / "thermal.json") == pair["checks"]["heat"]
assert all(pair["checks"][k] == v for k, v in read(data / "checks.json").items())
rows = []
for name, arm, stage in (("control", "baseline", "layout"), ("single", "practice", "edit")):
    board = Path(pair["boards"][name]).resolve()
    row = dict(board="preamp", seed=11317, arm=arm, id=name, chosen=True,
               stage=stage, data=str(data), file=str(board),
               pcb_sha256=hashlib.sha256(board.read_bytes()).hexdigest())
    if stage == "edit":
        row.update(before=rows[0]["file"], edit=str(Path("idea.json").resolve()), assisted=True)
    rows.append(row)
Path("devrows.json").write_text(json.dumps(rows, indent=2))
PY
rows=$PWD/devrows.json
digest=$(sha256sum "$rows" | cut -d' ' -f1)
(cd "$ENGINE" && bash "$DEV_MEASURE" "$rows" "$digest" "$work/a/independent")
```

Check the two strict records, `nominal` comparison and report history.
The frozen runner reports control minus edit. Positive DC and drop deltas
denote savings, while negative receiver-capacitance deltas denote an
increase on the edited board. A process exit alone cannot verify this
comparison. Recheck the original fixture digests after the run.
