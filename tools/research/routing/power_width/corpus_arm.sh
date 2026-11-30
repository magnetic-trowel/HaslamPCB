#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
# corpus_arm.sh REPO TASK OUTDIR SEED TIME [route options...]: route the testbed task's input, DRC, then measure.
# The router's scratch (OUTDIR/work, ~95% of a run's bytes) is removed afterwards; PW_KEEP_WORK=1 keeps it.
set -uo pipefail
REPO=$1 TASK=$2 OUTD=$3 SEED=$4 T=$5; shift 5
X=$(dirname "$0")
"$X/route_arm.sh" "$REPO" "$TASK/in" board "$OUTD" "$SEED" "$T" "$@"
[ -f "$OUTD/board.kicad_pcb" ] && "$X/measure.sh" "$REPO" "$TASK" "$OUTD/board.kicad_pcb" "$OUTD/measure.json" \
  > "$OUTD/measure.log" 2>&1
[ "${PW_KEEP_WORK:-0}" = 1 ] || rm -rf "$OUTD/work"
exit 0
