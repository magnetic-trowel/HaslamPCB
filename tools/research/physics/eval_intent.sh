#!/bin/bash
# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
# eval_intent.sh BOARD.kicad_pcb OPERATING.json INTENT.json OUTDIR [TAG]
# One board through haslam's physics evaluator under its operating facts, then scored under its intent:
# OUTDIR/TAG.ev.json (observations), OUTDIR/TAG.status.json (haslam.intent status). The board is copied
# with its .kicad_pro/.kicad_dru and upgraded to the current KiCad format first (never edited in place).
set -eo pipefail
board=$1 op=$2 it=$3 out=$4 tag=${5:-board}
source ~/.cache/haslambench/env.sh; export APPTAINER_BIND=${HASLAM_WORK:-/var/tmp/$USER}
REPO=$(cd "$(dirname "$0")/../../.." && pwd)
T=${HASLAMQ_CPUS:-4}; export PYTHONPATH=$REPO/haslam/src NUMBA_THREADING_LAYER=omp HASLAM_EM_THREADS=$T OMP_NUM_THREADS=$T OPENBLAS_NUM_THREADS=$T MKL_NUM_THREADS=$T
PY=${HASLAM_PY:-python3}
# no address-space limit on the evaluator unless HASLAM_EVAL_VMEM_KB sets one: it took cell-window resolution (a 100 GB
# default left solar-small's windows 16 GB at 48 GB RSS), and haslamq's memory leases are the guard; KiCad keeps the
# host's 40 GB limit (a runaway DRC once reached 100 GB)
EVLIM=${HASLAM_EVAL_VMEM_KB:+ulimit -v $HASLAM_EVAL_VMEM_KB;}
mkdir -p "$out"; w=$out/$tag.work; rm -rf "$w"; mkdir -p "$w"
base=${board%.kicad_pcb}
case "$board" in *.gz) zcat "$board" > "$w/board.kicad_pcb"; base=${board%.kicad_pcb.gz};; *) cp "$board" "$w/board.kicad_pcb";; esac
[ -n "$HASLAM_RULES_FROM" ] && base=${HASLAM_RULES_FROM%.kicad_pcb}      # a run's output: the board's own rules
for e in kicad_pro kicad_dru; do [ -f "$base.$e" ] && cp "$base.$e" "$w/board.$e"; done
( ulimit -v 40000000; $HASLAM_KICAD_WRAP kicad-cli pcb upgrade --force "$w/board.kicad_pcb" ) >/dev/null 2>&1 || true
t0=$(date +%s)
( eval "$EVLIM"; exec $PY -u -W ignore -m haslam.excite.evaluate "$w/board.kicad_pcb" --pitch 0.25 --max-cells ${HASLAM_EVAL_MAX_CELLS:-4000000} --intent "$op" -o "$out/$tag.ev.json" ) > "$out/$tag.ev.txt" 2>&1
$PY -u -W ignore -m haslam.intent status "$out/$tag.ev.json" --intent "$it" -o "$out/$tag.status.json" > "$out/$tag.status.txt" 2>&1
echo "eval_s $(( $(date +%s) - t0 ))" >> "$out/$tag.status.txt"
cat "$out/$tag.status.txt" | head -40
