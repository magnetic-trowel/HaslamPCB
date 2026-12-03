#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
# measure.sh REPO TASK BOARD OUT.json [--ref]: refill BOARD's zones (a copy), then pw_measure.py on it.
set -uo pipefail
REPO=$1 TASK=$2 BOARD=$3 OUT=$4; shift 4
source "$HOME/.cache/haslambench/env.sh"
export APPTAINER_BIND=${APPTAINER_BIND:-/var/tmp}
TMP=$(mktemp -d -p /var/tmp/$USER pw-meas.XXXXXX)
STEM=$(basename "$BOARD" .kicad_pcb)
cp "$(realpath "$BOARD")" "$TMP/$STEM.kicad_pcb"
for e in kicad_pro kicad_dru; do
  f="$(dirname "$BOARD")/$STEM.$e"; [ -f "$f" ] && cp "$f" "$TMP/"
  [ -f "$TMP/$STEM.$e" ] || { g="$TASK/in/board.$e"; [ -f "$g" ] && cp "$g" "$TMP/$STEM.$e"; }
done
$HASLAM_KICAD_WRAP python3 "$(dirname "$0")/refill.py" "$TMP/$STEM.kicad_pcb" > "$TMP/refill.log" 2>&1
PYTHONPATH=$REPO/haslam/src PYTHONHASHSEED=0 ${HASLAM_PY:-python3} \
  $(dirname "$0")/pw_measure.py "$TASK" "$TMP/$STEM.kicad_pcb" "$OUT" "$@"
rc=$?
rm -rf "$TMP"
exit $rc
