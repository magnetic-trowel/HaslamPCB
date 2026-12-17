#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
# S7+S8 of docs/topics/workflow/brief-to-board.md for any design: place, route and score one board with haslam's
# default recipe (restart.py completion-first, haslam.joint.cli), counted-work budgets, power copper and board
# finishing, then KiCad DRC on the re-opened board, the width and tombstone gates and the physics of the intent file.
#   layout.sh BOARD.kicad_pcb OUTDIR [SEED]          (minutes to hours: through haslamq on a shared host)
# BOARD's .kicad_pro, .kicad_dru, .haslam_intent.json (and the folder's fp-lib-table) sit beside it. Writes
# OUTDIR/<stem>.kicad_pcb, OUTDIR/eval/{drc.json,width.json,excite.json,status.json,settings.json,timing.tsv,...}
# and OUTDIR/RESULT, one line:
#   OK <board> drc_errors=N unconnected=M ...      exit 0
#   FAILED layout: ...                             exit 1 (no board written)
#   FAILED eval: ...                               exit 3 (board written; DRC, excite or status crashed)
# Environment:
#   HASLAM_LAYOUT_PRIMARY=elastic  primary attempts with haslam.elastic (converter stages synthesized as rigid modules,
#                         --stages auto) instead of the default haslam.joint.cli (--max-iters 0 --no-modules); opt-in
#                         until an A/B decides. The first attempts get at least elastic's planned total (its stage
#                         synthesis need included: python -m haslam.elastic --print-plan), and HASLAM_TIME at least that
#   HASLAM_TIME=S         budget in counted seconds (default 8000 x sqrt(footprints/40) x 9/40). A script smoke on a
#                         ~90-part board needs ~600: at 60 every attempt is killed before it writes a board (exit 1)
#   EVAL_ONLY=1           no layout: score the board already at OUTDIR/<stem>.kicad_pcb (e.g. under a new intent)
#   HASLAM_PY             a haslam venv's python (default <repo>/haslam/.venv/bin/python)
#   HASLAM_NO_INTENT=1    lay out without the intent file (an A0 arm); it still scores with it
#   HASLAM_EVAL_INTENT=F  score under intent file F (one file for every arm of an A/B), not the board's own
#   EVAL=0                place and route only (with power copper and finishing; no DRC, gates or physics)
#   HASLAM_EVAL=0         DRC and the gates but no physics evaluation (size_search.py and pipeline.py's layout stage)
#   HASLAM_LAYOUT_SET, HASLAM_POWER_COPPER(_ARGS), HASLAM_FINISH_BOARD, HASLAM_SILK_REF/_VALUE, HASLAM_REVIEW,
#   HASLAM_CELL_PITCH, HASLAM_LAYOUT_FREEZE: see the stage they belong to below.
# KiCad comes from $HASLAM_HOME/env.sh (HASLAM_KICAD_WRAP, or HASLAM_KICAD_PYTHON/HASLAM_KICAD_CLI for a native KiCad).
# The run executes a frozen copy of its code (OUTDIR/frozen: this script, the scripts it calls, restart.py,
# haslam/src and tools/research/{elastic,power}, which an elastic primary's stage synthesis runs), so editing the
# checkout while a run is going cannot change it: bash reads a script by byte offset as it runs, and later commands
# import haslam afresh (obd-solar FRICTION.md #69-70). HASLAM_LAYOUT_FREEZE=0 runs from the checkout instead
# (development). The haslam venv itself is not copied.
set -euo pipefail
[ $# -ge 2 ] || { sed -n '4,34p' "$0" >&2; exit 2; }
# the checkout this script lives in (a frozen copy is told where it came from)
REPO=${HASLAM_LAYOUT_REPO:-$(cd "$(dirname "$(realpath "$0")")/../../../../.." && pwd)}
if [ -z "${HASLAM_LAYOUT_FROZEN:-}" ] && [ "${HASLAM_LAYOUT_FREEZE:-1}" = 1 ]; then
  FZ=$(realpath -m "$2")/frozen
  rm -rf "$FZ" && mkdir -p "$FZ/haslam" "$FZ/tools/haslamres" "$FZ/tools/research/llm-design/synth"
  tar -C "$REPO/haslam" --exclude=__pycache__ -cf - src | tar -C "$FZ/haslam" -xf -
  # an elastic primary's stage synthesis (HASLAM_LAYOUT_PRIMARY=elastic) runs these beside the frozen haslam/src
  tar -C "$REPO/tools/research" --exclude=__pycache__ -cf - elastic power | tar -C "$FZ/tools/research" -xf -
  cp "$REPO/tools/haslamres/restart.py" "$FZ/tools/haslamres/"
  cp -r "$(dirname "$(realpath "$0")")" "$FZ/tools/research/llm-design/synth/scripts"
  rm -rf "$FZ/tools/research/llm-design/synth/scripts/__pycache__"
  (cd "$REPO" && git rev-parse HEAD 2>/dev/null && git status --porcelain -- haslam/src tools/research/elastic tools/research/power tools/haslamres/restart.py \
     tools/research/llm-design/synth/scripts 2>/dev/null) > "$FZ/checkout.txt" || true
  exec env HASLAM_LAYOUT_FROZEN="$FZ" HASLAM_LAYOUT_REPO="$REPO" \
    bash "$FZ/tools/research/llm-design/synth/scripts/layout.sh" "$@"
fi
IN=$(realpath "$1") OUTD=$(realpath -m "$2") SEED=${3:-1}
STEM=$(basename "$IN" .kicad_pcb)
SRC=${HASLAM_LAYOUT_FROZEN:-$REPO}                 # the code this run executes (frozen copy, or the checkout)
SCRIPTS=$SRC/tools/research/llm-design/synth/scripts
HASLAM_HOME=${HASLAM_HOME:-$HOME/.cache/haslambench}
PY=${HASLAM_PY:-$REPO/haslam/.venv/bin/python}
mkdir -p "$OUTD/work" "$OUTD/eval"
RESULT=$OUTD/RESULT
fail() {   # fail CODE MESSAGE: one FAILED line in RESULT and on stderr, non-zero exit
  echo "FAILED $2" | tee "$RESULT" >&2
  exit "$1"
}
[ -x "$PY" ] || fail 1 "layout: no haslam python at $PY (set HASLAM_PY to a haslam venv's python)"
FORK=${HASLAM_FORK:-$(cat "$HASLAM_HOME/haslam-freerouting.pin" 2>/dev/null || true)}
[ -n "$FORK" ] || fail 1 "layout: no Freerouting pinned ($HASLAM_HOME/haslam-freerouting.pin; bench/scripts/setup.sh pins it)"
if [ -f "$HASLAM_HOME/env.sh" ]; then source "$HASLAM_HOME/env.sh"; fi
HASLAM_KICAD_WRAP=${HASLAM_KICAD_WRAP:-}           # empty with a native KiCad (apt); set -u would abort the DRC
export APPTAINER_BIND=${APPTAINER_BIND:-/var/tmp/${USER:-$(id -un)}}
read -r -a CLI <<< "${HASLAM_KICAD_CLI:-$HASLAM_KICAD_WRAP kicad-cli}"
read -r -a KPY <<< "${HASLAM_KICAD_PYTHON:-$HASLAM_KICAD_WRAP python3}"
rm -f "$RESULT"
exts=(kicad_pro kicad_dru)
[ "${HASLAM_NO_INTENT:-0}" = 1 ] || exts+=(haslam_intent.json)
for e in "${exts[@]}"; do
  if [ -f "${IN%.kicad_pcb}.$e" ]; then cp "${IN%.kicad_pcb}.$e" "$OUTD/$STEM.$e"; fi
done
# the footprint library table too, with the project-relative custom library made absolute: without it KiCad's DRC
# reports every footprint as lib_footprint_issues (its library is not configured) and cannot compare footprints
# with their libraries (obd-solar FRICTION.md #48)
if [ -f "$(dirname "$IN")/fp-lib-table" ] && [ "$(dirname "$IN")" != "$OUTD" ]; then
  sed "s|\${KIPRJMOD}|$(dirname "$IN")|g" "$(dirname "$IN")/fp-lib-table" > "$OUTD/fp-lib-table"
fi
OUT=$OUTD/$STEM.kicad_pcb
# haslam's default budget: 8000 s x sqrt(footprints / 40) of counted work, of which restart.py gets 9/40
NFP=$(grep -c '^\s*(footprint ' "$IN")
T=${HASLAM_TIME:-$(python3 -c "import math; print(int(8000 * math.sqrt(max($NFP, 1) / 40) * 9 / 40))")}
# progress: every stage prints "[layout] +Ns STAGE" and appends to eval/timing.tsv (stage, start s), so a long run
# shows where it is and what each stage cost (FRICTION.md #33)
T0=$(date +%s); : > "$OUTD/eval/timing.tsv"
stage() { local n=$(( $(date +%s) - T0 )); echo "[layout] +${n}s $1"; printf '%s\t%s\n' "$1" "$n" >> "$OUTD/eval/timing.tsv"; }
echo "[layout] $STEM, $NFP footprints, seed $SEED; place-and-route budget ${T} s of counted work (restart.py, 4 attempts in parallel) -> $OUT"
E="env HASLAM_BUDGET=work PYTHONHASHSEED=0 HASLAM_WORKERS=1 OMP_NUM_THREADS=1 HASLAM_BRIDGE_FREEROUTING=$FORK PYTHONPATH=$SRC/haslam/src NUMBA_CACHE_DIR=$OUTD/numba $PY"
# HASLAM_LAYOUT_SET="k=v k=v": settings for every haslam command this script runs (e.g. bridge.neckdown=1 for a recipe
# variant), so a variant needs no edit of this script: checked once by haslam.settings and exported as HASLAM_SET, which
# every command and its children read (the joint runs, the resumed route attempts, restart.py's --final last mile, the
# diagnosis). Before, each command got a hand-picked subset: the resumed attempts ran with Freerouting's
# automatic_neckdown off (FRICTION.md #72), and no route.cli command got the placement and routing limits.
if [ -n "${HASLAM_LAYOUT_SET:-}" ]; then
  # shellcheck disable=SC2086 # one KEY=VALUE per word
  HASLAM_SET=$(PYTHONPATH=$SRC/haslam/src "$PY" -m haslam.settings $HASLAM_LAYOUT_SET) || fail 1 "layout: HASLAM_LAYOUT_SET: see above"
  export HASLAM_SET
fi
python3 -c 'import json, sys; print(json.dumps(dict(HASLAM_LAYOUT_SET=sys.argv[1], HASLAM_SET=json.loads(sys.argv[2] or "{}")), indent=1))' \
  "${HASLAM_LAYOUT_SET:-}" "${HASLAM_SET:-}" > "$OUTD/eval/layout_set.json"
RES="if [ \"\$HASLAM_RESUME\" = 1 ]; then $E -m haslam.route.cli route @BEST@ @OUT@ --seed @SEED@ --time @TIME@; else"
INP=$IN
if [ "${HASLAM_NO_INTENT:-0}" = 1 ]; then   # the input without its intent file beside it
  mkdir -p "$OUTD/in"
  cp "$IN" "$OUTD/in/$STEM.kicad_pcb"
  for e in kicad_pro kicad_dru; do if [ -f "${IN%.kicad_pcb}.$e" ]; then cp "${IN%.kicad_pcb}.$e" "$OUTD/in/$STEM.$e"; fi; done
  INP=$OUTD/in/$STEM.kicad_pcb
fi
if [ "${EVAL_ONLY:-0}" != 1 ]; then
# each Freerouting run's log and result file (with its settings snapshot) for layout_settings.py: restart.py points
# this at each attempt's own folder, so this one catches the rest (open-alt phase, resumes); logging only
export HASLAM_FR_RAW_DIR=$OUTD/work/fr-raw
stage place_route
PRIMARY="$E -m haslam.joint.cli run @IN@ @OUT@ --seed @SEED@ --time @TIME@ --max-iters 0 --no-modules"
FIRST_S=300
case "${HASLAM_LAYOUT_PRIMARY:-joint}" in
  joint) ;;
  elastic)
    # restart.py gives each attempt its own cwd: fresh attempts synthesize the stages into their own cache (never
    # share mutable stage files across attempts); resumes keep copper from the winning board
    export HASLAM_STAGE_SRC="$SRC" HASLAM_STAGE_CACHE=stage-cache
    PRIMARY="$E -m haslam.elastic @IN@ @OUT@ --seed @SEED@ --time @TIME@ --outline fixed --report stage-report.json"
    # elastic's planned total (stage synthesis need + placement and routing needs): an attempt given less is killed
    # by restart.py (its wall limit is a multiple of the attempt's budget) while the synthesis still runs
    PLAN=$($E -m haslam.elastic "$INP" "$OUTD/work/plan.kicad_pcb" --print-plan --outline fixed) \
      || fail 1 "layout: haslam.elastic --print-plan failed (see above)"
    PLAN_S=$(python3 -c 'import json, math, sys; print(math.ceil(json.loads(sys.argv[1])["total_s"]))' "$PLAN")
    FIRST_S=$(( PLAN_S > FIRST_S ? PLAN_S : FIRST_S ))
    T=$(( PLAN_S > T ? PLAN_S : T ))
    echo "[layout] elastic primary: planned total ${PLAN_S} s per attempt ($PLAN); first attempts ${FIRST_S} s, budget ${T} s"
    ;;
  *) fail 1 "layout: HASLAM_LAYOUT_PRIMARY=${HASLAM_LAYOUT_PRIMARY} (joint or elastic)" ;;
esac
rc=0
# --rank-score: attempts of equal KiCad rank go to the routed physics (worst rail mOhm, then the hot-loop quote);
# plx sprint-quality, 80 boards: worst rail -10.3 mOhm, physics_total -0.16, routing unchanged, CPU +12 %; that arm
# also let running attempts finish after the first clean board (--rank-wait), so there is something to rank
(cd "$OUTD/work" && env HASLAM_BUDGET=work "$PY" "$SRC/tools/haslamres/restart.py" --input "$INP" --output "$OUT" \
  --time "$T" --seed "$SEED" --parallel 4 --first-s "$FIRST_S" --scale-first --slack 1.15 --resume 0.5 --check-placement \
  --rank-score "$E -m haslam.excite.rankscore @BOARD@ --score-out @OUT@" --rank-wait \
  --final "$E -m haslam.route.cli lastmile @IN@ @BEST@ @OUT@ --seed @SEED@ --time @TIME@" \
  --alt "$RES $E -m haslam.joint.cli run @IN@ @OUT@ --seed @SEED@ --time @TIME@ --max-iters 0; fi" \
  --open-alt "$E -m haslam.joint.cli run @IN@ @OUT@ --start @BEST@ --seed @SEED@ --time @TIME@ --no-modules --report @REPORT@" \
  -- "$RES $PRIMARY; fi") || rc=$?
[ -s "$OUT" ] || fail 1 "layout: restart.py exit $rc wrote no board (see $OUTD/work/restarts/)"
[ "$rc" = 0 ] || echo "layout.sh: restart.py exit $rc, but it wrote a board: scoring it" >&2
# the board as scored: the input's rules beside it, not what a method left there
for e in kicad_pro kicad_dru; do if [ -f "${IN%.kicad_pcb}.$e" ]; then cp "${IN%.kicad_pcb}.$e" "$OUTD/$STEM.$e"; fi; done
stage settings
# which Freerouting settings each stage actually ran with (eval/settings.json, .txt)
python3 "$SCRIPTS/layout_settings.py" "$OUTD" > "$OUTD/eval/settings.txt" 2>&1 || true
# widen power copper into the space the routing left (haslam.route.power_copper, DRC-gated): Freerouting necks whole
# power nets to the board minimum (start_necked, FRICTION.md #59); on obd-solar this took VBAT's 0.127 mm length
# from 179 to 104 mm with DRC unchanged. HASLAM_POWER_COPPER=0 skips it. The output keeps the board's stem so the
# post-pass reads the same project rules.
stage power_copper
if [ "${HASLAM_POWER_COPPER:-1}" = 1 ] && [ -f "$OUT" ]; then
  PC=$OUTD/work/power_copper; mkdir -p "$PC"
  for e in kicad_pro kicad_dru haslam_intent.json; do if [ -f "$OUTD/$STEM.$e" ]; then cp "$OUTD/$STEM.$e" "$PC/$STEM.$e"; fi; done
  # default: vector copper written as zones, necked at a small land only where the tombstone judge flags the pair
  # (--neck selective). corpus-combo (147 boards, tools/haslamres/experiments/corpus-combo): share_x -0.137 against
  # --neck all's -0.133 and none's -0.140, tombstone warnings below --neck all's (ratio 1,424 vs 1,606, physics
  # 3,242 vs 4,353, no board worse), cp1/cpk/completion/DRC equal. Before that (--neck all): on control-w48's
  # stored outputs (147 boards) it cut the narrow power length share_x by 0.13 at no DRC or completion cost and with
  # no tombstone increase; pouring into the pads too (--no-neck, the former default) reached the same width but added
  # 1,624 tombstone warnings (width-beyond-class VERDICT, tools/haslamres/experiments/width-beyond-class). Route tasks
  # may add zones since score v10. HASLAM_POWER_COPPER_ARGS="" gives the widening pass instead.
  if $E -m haslam.route.power_copper "$OUT" "$PC/$STEM.kicad_pcb" ${HASLAM_POWER_COPPER_ARGS---mode vector --vector-out zones --neck selective} \
       --report "$OUTD/eval/power_copper.json" \
       > "$OUTD/eval/power_copper.log" 2>&1 && [ -f "$PC/$STEM.kicad_pcb" ]; then
    cp "$OUT" "$OUTD/work/$STEM.before_power_copper.kicad_pcb" && cp "$PC/$STEM.kicad_pcb" "$OUT"
  fi
fi
# board finishing (finish_board.py, KiCad's Python): delete the tracks and vias KiCad flags as dangling (router stubs)
# unless that splits a net, and move flagged silkscreen references clear of pads, silk and the edge, else to Fab; OUT
# is kept only when KiCad's DRC is no worse (FRICTION.md #49). HASLAM_FINISH_BOARD=0 skips it; HASLAM_SILK_REF
# (place|fab|hide|keep) and HASLAM_SILK_VALUE (keep|fab|hide) choose the silkscreen policy.
stage finish
if [ "${HASLAM_FINISH_BOARD:-1}" = 1 ] && [ -f "$OUT" ]; then
  FB=$OUTD/work/finish; mkdir -p "$FB"
  for e in kicad_pro kicad_dru; do if [ -f "$OUTD/$STEM.$e" ]; then cp "$OUTD/$STEM.$e" "$FB/$STEM.$e"; fi; done
  if [ -f "$OUTD/fp-lib-table" ]; then cp "$OUTD/fp-lib-table" "$FB/"; fi
  if "${KPY[@]}" "$SCRIPTS/finish_board.py" "$OUT" "$FB/$STEM.kicad_pcb" --silk-ref "${HASLAM_SILK_REF:-place}" \
       --silk-value "${HASLAM_SILK_VALUE:-keep}" --report "$OUTD/eval/finish.json" > "$OUTD/eval/finish.log" 2>&1 \
       && [ -f "$FB/$STEM.kicad_pcb" ]; then
    cp "$OUT" "$OUTD/work/$STEM.before_finish.kicad_pcb" && cp "$FB/$STEM.kicad_pcb" "$OUT"
  fi
fi
[ "${EVAL:-1}" = 1 ] || { stage done; echo "OK $OUT (not scored: EVAL=0)" | tee "$RESULT"; exit 0; }
fi
[ -s "$OUT" ] || fail 1 "layout: no board at $OUT to score"

# S8: KiCad on the re-opened board (a router's log is not a score), then the gates and the physics under one intent
stage drc
( ulimit -v 40000000; "${CLI[@]}" pcb drc --format json --severity-all --schematic-parity --refill-zones \
    -o "$OUTD/eval/drc.json" "$OUT" ) > "$OUTD/eval/drc.log" 2>&1 || true
[ -s "$OUTD/eval/drc.json" ] || fail 3 "eval: KiCad DRC wrote no report (see $OUTD/eval/drc.log)"
stage review
# review images of every routed board (eval/review-top.png, review-bottom.png: pads, tracks, courtyards, references,
# pours outlined; FRICTION.md #51); HASLAM_REVIEW=0 skips them
if [ "${HASLAM_REVIEW:-1}" = 1 ]; then
  python3 "$SCRIPTS/review_render.py" "$OUT" "$OUTD/eval" > "$OUTD/eval/review.log" 2>&1 || true
fi
stage gates
# fills in the file for the width gate (routers and power_copper leave zones unfilled)
"${KPY[@]}" "$SCRIPTS/refill.py" "$OUT" > /dev/null 2>&1 || true
# small two-terminal parts with asymmetric pad copper (solid pour on one pad only: tombstoning in reflow, FRICTION.md
# #68); pipeline.py's warnings gate and fab_outputs.py read eval/tombstone.json
"${KPY[@]}" "$SCRIPTS/tombstone_check.py" "$OUT" --json "$OUTD/eval/tombstone.json" \
  > "$OUTD/eval/tombstone.txt" 2>&1 || true
# copper actually drawn vs each net's current (a net-class width is not a rule: FRICTION.md #31); needs netlist.json
NL=$(dirname "$IN")/netlist.json
# judged by each segment's branch current (haslam venv); a design's width_injections.json (beside out/, or in it)
# supplies current paths the evaluator's DC plan does not model (FRICTION.md #65-66)
WI=; for f in "$(dirname "$IN")/width_injections.json" "$(dirname "$IN")/../width_injections.json"; do
  if [ -f "$f" ]; then WI=$f; break; fi
done
if [ -f "$NL" ]; then
  PYTHONPATH=$SRC/haslam/src "$PY" "$SCRIPTS/width_check.py" "$OUT" "$NL" \
    ${WI:+--injections "$WI"} --json "$OUTD/eval/width.json" > "$OUTD/eval/width.txt" 2>&1 || true
fi
export PYTHONPATH=$SRC/haslam/src
# HASLAM_EVAL=0 skips the physics evaluation (tens of minutes): size_search.py judges each size on DRC and width
# first and scores physics once, at the chosen size
INT=${HASLAM_EVAL_INTENT:-${IN%.kicad_pcb}.haslam_intent.json}
[ -f "$INT" ] || INT=
if [ "${HASLAM_EVAL:-1}" = 1 ]; then
stage physics
# cell windows at 0.125 mm (HASLAM_CELL_PITCH): the default 0.0625 mm window of a spread-out cell needed > 8.5 GB and
# the OOM killer ended the obd-solar evaluation; 0.125 mm took 84 s and 3 GB on the same window (FRICTION.md #52)
"$PY" -u -W ignore -m haslam.excite.evaluate "$OUT" ${INT:+--intent "$INT"} --cell-pitch "${HASLAM_CELL_PITCH:-0.125}" \
    -o "$OUTD/eval/excite.json" > "$OUTD/eval/excite.txt" 2> "$OUTD/eval/excite.log" \
  || fail 3 "eval: haslam.excite.evaluate exit $? ($(tail -1 "$OUTD/eval/excite.log")); board $OUT"
"$PY" -u -W ignore -m haslam.intent status "$OUTD/eval/excite.json" ${INT:+--intent "$INT"} --detailed \
    -o "$OUTD/eval/status.json" > "$OUTD/eval/status.txt" 2>&1 \
  || fail 3 "eval: haslam.intent status exit $? ($(tail -1 "$OUTD/eval/status.txt")); board $OUT"
# Post-route diagnostics run on the finished board, never during size search.
stage operating_limits
LIMIT_ARGS=()
if [ -n "$INT" ]; then LIMIT_ARGS+=(--intent "$INT"); fi
if [ -n "${HASLAM_OPERATING_REQUEST:-}" ]; then LIMIT_ARGS+=(--request "$HASLAM_OPERATING_REQUEST"); fi
"$PY" -m haslam.stage.operating_limits "$OUT" "${LIMIT_ARGS[@]}" -o "$OUTD/eval/operating_limits.json" \
  > "$OUTD/eval/operating_limits.log" 2>&1 || printf '%s\n' '{"state":"unknown","verified":false,"missing":["analysis failed, inspect operating_limits.log"]}' > "$OUTD/eval/operating_limits.json"
fi
SUMMARY=$(python3 - "$OUTD/eval/drc.json" "$OUTD/eval/status.json" <<'EOF'
import json, os, sys
d = json.load(open(sys.argv[1]))
errs = [v for v in d.get("violations") or [] if v.get("severity") == "error"]
by = {}
for v in errs:
    by[v["type"]] = by.get(v["type"], 0) + 1
line = (f"drc_errors={len(errs)} unconnected={len(d.get('unconnected_items') or [])} "
        f"parity={len(d.get('schematic_parity') or [])} by_type={json.dumps(by, separators=(',', ':'))}")
if os.path.exists(sys.argv[2]) and os.environ.get("HASLAM_EVAL", "1") == "1":
    s = json.load(open(sys.argv[2]))
    st = {k: s[k] for k in ("complete", "why_incomplete", "tiers") if k in s}
    line += f" intent={json.dumps(st, separators=(',', ':'))}"
else:
    line += " intent=not-scored(HASLAM_EVAL=0)"
if os.environ.get("HASLAM_EVAL", "1") == "1":
    report = json.load(open(os.path.join(os.path.dirname(sys.argv[1]), "operating_limits.json")))
    line += " operating_limits=" + json.dumps(report.get("summary", {"state": report["state"]}), separators=(",", ":"))
print(line)
EOF
) || fail 3 "eval: reports unreadable ($OUTD/eval)"
stage done
echo "OK $OUT $SUMMARY" | tee "$RESULT"
