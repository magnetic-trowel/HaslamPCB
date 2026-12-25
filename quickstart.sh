#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
# See haslam work on a small board: the 10-part USB LED example, from circuit code to a placed and routed KiCad board.
#   ./quickstart.sh [OUTDIR]        (default haslam-work/quickstart)
# Needs bench/scripts/setup.sh --all first. Writes OUTDIR/routed/usb-led.kicad_pcb (open it in KiCad) and
# OUTDIR/pictures/*.png. Exits 0 only when KiCad's own DRC finds no error and no unconnected item.
# This is a demonstration: the full pipeline (size search, several seeds, physics, review, fabrication files) is in
# docs/agents/design-a-board.md.
set -euo pipefail
REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
OUT=$(realpath -m "${1:-$REPO/haslam-work/quickstart}")
SYNTH=$REPO/tools/research/llm-design/synth
ENV_FILE=${HASLAM_HOME:-$HOME/.cache/haslambench}/env.sh
[ -f "$ENV_FILE" ] && [ -x "$SYNTH/.venv/bin/haslamsynth" ] && [ -x "$REPO/haslam/.venv/bin/python" ] || {
  echo "Not set up yet. Run this first:  bench/scripts/setup.sh --all" >&2; exit 2; }
. "$ENV_FILE"
if [ -n "${HASLAM_KICAD_PYTHON:-}" ]; then KPY=($HASLAM_KICAD_PYTHON); else KPY=(${HASLAM_KICAD_WRAP:-} python3); fi
export APPTAINER_BIND="$REPO,$OUT${APPTAINER_BIND:+,$APPTAINER_BIND}"

rm -rf "$OUT/design" "$OUT/routed" "$OUT/pictures"
mkdir -p "$OUT/design/usb-led"
step() { printf '\n== %s\n' "$*"; }
run() { "$@" > "$OUT/log.txt" 2>&1 || { tail -30 "$OUT/log.txt" >&2; echo "FAILED: $1 (log: $OUT/log.txt)" >&2; exit 1; }; }

step "1/4 Circuit code -> checked KiCad schematic"
cp "$SYNTH/examples/usb-led/design.py" "$OUT/design/usb-led/"
run "$SYNTH/.venv/bin/haslamsynth" build "$OUT/design/usb-led/design.py" -v
B=$OUT/design/usb-led/out
echo "   $B/usb-led.kicad_sch"

step "2/4 Schematic -> board with unplaced parts"
run "${KPY[@]}" "$SYNTH/scripts/sch_to_board.py" "$B" "$B/board.json"

step "3/4 Place and route (a few minutes)"
rc=0
HASLAM_EVAL=0 bash "$SYNTH/scripts/layout.sh" "$B/usb-led.kicad_pcb" "$OUT/routed" 1 > "$OUT/log.txt" 2>&1 || rc=$?
cat "$OUT/routed/RESULT" 2>/dev/null || true
if [ "$rc" != 0 ]; then tail -30 "$OUT/log.txt" >&2; echo "FAILED: layout (log: $OUT/log.txt)" >&2; exit 1; fi

step "4/4 Pictures"
bash "$SYNTH/scripts/render.sh" "$OUT/routed/usb-led.kicad_pcb" "$OUT/pictures" || echo "   (no pictures; the board is fine)"

"$REPO/haslam/.venv/bin/python" - "$OUT/routed/eval/drc.json" <<'PY'
import json, sys
d = json.load(open(sys.argv[1]))
err = sum(v.get("severity") == "error" for v in d.get("violations", []))
opens = len(d.get("unconnected_items", []))
print(f"\nKiCad DRC: {err} errors, {opens} unconnected")
sys.exit(1 if err or opens else 0)
PY
echo "Open in KiCad: $OUT/routed/usb-led.kicad_pcb"
