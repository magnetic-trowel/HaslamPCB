#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
# route_arm.sh REPO INDIR STEM OUTDIR SEED TIME [route options...]: route INDIR/STEM.kicad_pcb (a placed board, project
# files beside it) with haslam.route.cli route, then KiCad DRC on the re-opened board. Run from anywhere (haslamq).
set -uo pipefail
REPO=$1 IND=$2 STEM=$3 OUTD=$4 SEED=$5 T=$6; shift 6
PY=${HASLAM_PY:-python3}
source "$HOME/.cache/haslambench/env.sh"
FORK=${HASLAM_FORK:-$(cat "$HOME/.cache/haslambench/haslam-freerouting.pin")}
mkdir -p "$OUTD/work"
for e in kicad_pro kicad_dru haslam_intent.json; do [ -f "$IND/$STEM.$e" ] && cp "$IND/$STEM.$e" "$OUTD/"; done
[ -f "$IND/fp-lib-table" ] && cp "$IND/fp-lib-table" "$OUTD/"
export PYTHONPATH=$REPO/haslam/src PYTHONHASHSEED=0 HASLAM_BUDGET=work HASLAM_WORKERS=1 OMP_NUM_THREADS=1 \
  NUMBA_NUM_THREADS=1 HASLAM_BRIDGE_FREEROUTING=$FORK APPTAINER_BIND=${APPTAINER_BIND:-/var/tmp}
# at most PW_SEM (10) of this experiment's routes at once: the host has ~23 Freerouting slots shared by every session,
# and a route that waits for one inside its budget loses its repair rounds (a starved run). Wait here, before the budget.
SEMD=/var/tmp/$USER/pw-sem; mkdir -p "$SEMD"; exec 9>/dev/null; got=
while [ -z "$got" ]; do
  for i in $(seq 1 "${PW_SEM:-10}"); do exec 9>"$SEMD/$i"; if flock -n 9; then got=$i; break; fi; done
  [ -n "$got" ] || sleep 15
done
echo "pw-sem slot $got waited $SECONDS s" > "$OUTD/sem.log"
t0=$(date +%s)
( cd "$OUTD/work" && /usr/bin/time -v "$PY" -m haslam.route.cli route "$IND/$STEM.kicad_pcb" "$OUTD/$STEM.kicad_pcb" \
    --seed "$SEED" --time "$T" --workdir "$OUTD/work/wd" --report "$OUTD/route.json" "$@" ) > "$OUTD/route.log" 2>&1
echo "route_rc=$? wall=$(( $(date +%s) - t0 ))" >> "$OUTD/route.log"
[ -f "$OUTD/$STEM.kicad_pcb" ] || { echo "no board" >> "$OUTD/route.log"; exit 1; }
for e in kicad_pro kicad_dru; do [ -f "$IND/$STEM.$e" ] && cp "$IND/$STEM.$e" "$OUTD/"; done
( ulimit -v 40000000; ${HASLAM_KICAD_WRAP:-} kicad-cli pcb drc --format json --severity-all --refill-zones \
    -o "$OUTD/drc.json" "$OUTD/$STEM.kicad_pcb" ) > "$OUTD/drc.log" 2>&1
echo "done" >> "$OUTD/route.log"
