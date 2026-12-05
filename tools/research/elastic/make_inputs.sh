#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Build the unplaced boards of the repo's designs (tools/research/llm-design/designs/*) from their schematics:
# `haslamsynth build` into a work folder (never into the design's own out/, whose report.md is committed),
# then synth/scripts/sch_to_board.py. These are haslam.elastic's test inputs: footprints, nets, outline,
# rules, intent; no placement beyond the design's fixed parts.
#
#   tools/research/elastic/make_inputs.sh [slug ...]       # default: every design with a design.py
#
# Env: ELASTIC_INPUTS (default /var/tmp/$USER/elastic/inputs), HASLAMSYNTH_VENV (a haslamsynth venv; default the
# repo's synth/.venv; any worktree's works: this repo's synth/src and haslam/src go first on PYTHONPATH),
# HASLAM_HOME (env.sh, KiCad wrapper), HASLAM_PY (haslam's venv Python, for the counts), ELASTIC_BUILD_TIMEOUT (s per design and step, default 1800), AUTO_FILL (courtyard share of an auto outline, 0.3).
# Output per design: <slug>/<slug>.kicad_pcb + .kicad_pro + .kicad_dru + .haslam_intent.json, make.log; and
# ELASTIC_INPUTS/summary.tsv (slug, status, parts, pads, nets, copper layers, reason).
set -u
REPO=$(cd "$(dirname "$0")/../../.." && pwd)
SYNTH="$REPO/tools/research/llm-design/synth"
DESIGNS="$REPO/tools/research/llm-design/designs"
OUT=${ELASTIC_INPUTS:-/var/tmp/$USER/elastic/inputs}
VENV=${HASLAMSYNTH_VENV:-$SYNTH/.venv}
TMO=${ELASTIC_BUILD_TIMEOUT:-1800}
HPY=${HASLAM_PY:-$REPO/haslam/.venv/bin/python}     # a Python with shapely + numpy, for the counts
HASLAM_HOME=${HASLAM_HOME:-$HOME/.cache/haslambench}

[ -x "$VENV/bin/python" ] || { echo "no haslamsynth venv at $VENV (bench/scripts/setup.sh --all, or set HASLAMSYNTH_VENV)" >&2; exit 2; }
# shellcheck disable=SC1091
source "$HASLAM_HOME/env.sh"
# the container image carries KiCad's libraries; haslamsynth reads them on the host side
KROOT=$(ls -d "$HASLAM_HOME"/kicad-10* 2>/dev/null | head -1)
export KICAD10_SYMBOL_DIR=${KICAD10_SYMBOL_DIR:-$KROOT/usr/share/kicad/symbols}
export KICAD10_FOOTPRINT_DIR=${KICAD10_FOOTPRINT_DIR:-$KROOT/usr/share/kicad/footprints}
mkdir -p "$OUT"
OUT=$(cd "$OUT" && pwd)
# KiCad runs in a container that sees $HOME and the bound work folder only
export APPTAINER_BIND=${APPTAINER_BIND:-$OUT}
export PYTHONDONTWRITEBYTECODE=1     # importing design.py must not leave caches in the design folders
export PYTHONPATH="$SYNTH/src:$REPO/haslam/src${PYTHONPATH:+:$PYTHONPATH}"
ulimit -v 40000000      # KiCad's DRC once ran away to 100 GB on a shared host

slugs=("$@")
if [ ${#slugs[@]} -eq 0 ]; then
  for d in "$DESIGNS"/*/design.py; do slugs+=("$(basename "$(dirname "$d")")"); done
fi

SUM="$OUT/summary.tsv"
[ -f "$SUM" ] || printf "slug\tstatus\tparts\tpads\tnets\tlayers\treason\n" > "$SUM"

for slug in "${slugs[@]}"; do
  dd="$DESIGNS/$slug"; od="$OUT/$slug"; log="$od/make.log"
  mkdir -p "$od"; : > "$log"
  grep -v "^$slug	" "$SUM" > "$SUM.tmp"; mv "$SUM.tmp" "$SUM"     # a rebuild replaces its row
  echo "== $slug"
  # build exits non-zero on unwaived findings but still writes the KiCad project: go on when it exists
  timeout "$TMO" "$VENV/bin/python" -m haslamsynth.cli build "$dd/design.py" -o "$od" --date 2026-01-01 >> "$log" 2>&1
  brc=$?
  if [ ! -f "$od/$slug.kicad_pro" ]; then
    reason="build rc=$brc, no project: $(grep -v '^\s*$' "$log" | tail -1 | cut -c1-160)"
    printf "%s\tnot built\t\t\t\t\t%s\n" "$slug" "$reason" >> "$SUM"; echo "   $reason"; continue
  fi
  bj="$od/board.json"; [ -f "$bj" ] || bj="$dd/board.json"
  auto=""
  if [ ! -f "$bj" ]; then
    # no d.board: a plain rectangle sized from the parts (courtyard area / AUTO_FILL, aspect 4:3); no holes,
    # no fixed parts, KiCad's default 2 layers. A first board on a generous square measures the parts.
    bj="$od/board.auto.json"
    echo '{"outline": [400, 400]}' > "$bj"
    # shellcheck disable=SC2086
    timeout "$TMO" $HASLAM_KICAD_WRAP python3 "$SYNTH/scripts/sch_to_board.py" "$od" "$bj" >> "$log" 2>&1
    wh=$("$HPY" - "$od/$slug.kicad_pcb" "${AUTO_FILL:-0.3}" 2>>"$log" <<'EOF'
import math, sys
from shapely.ops import unary_union
from haslam.board.kicad_file import load
b = load(sys.argv[1], rules=False)
area = sum(unary_union(f.courtyard or f.body).area for f in b.footprints if f.courtyard or f.body)
side = math.sqrt(area / float(sys.argv[2]))
print(f"{math.ceil(side * 2 / math.sqrt(3))} {math.ceil(side * math.sqrt(3) / 2)}")
EOF
)
    if [ -z "$wh" ]; then
      reason="build rc=$brc; no d.board, sizing board failed: $(grep -v '^\s*$' "$log" | tail -1 | cut -c1-160)"
      printf "%s\tnot built\t\t\t\t\t%s\n" "$slug" "$reason" >> "$SUM"; echo "   $reason"; continue
    fi
    mv -f "${od:?}/${slug:?}.kicad_pcb" "${od:?}/sizing.kicad_pcb.bak"
    echo "{\"outline\": [${wh% *}, ${wh#* }]}" > "$bj"
    auto="; no d.board: auto outline ${wh/ /x} mm, no holes or fixed parts"
  fi
  # shellcheck disable=SC2086
  timeout "$TMO" $HASLAM_KICAD_WRAP python3 "$SYNTH/scripts/sch_to_board.py" "$od" "$bj" >> "$log" 2>&1
  src=$?
  if [ ! -f "$od/$slug.kicad_pcb" ]; then
    reason="build rc=$brc, sch_to_board rc=$src: $(grep -v '^\s*$' "$log" | tail -1 | cut -c1-160)"
    printf "%s\tnot built\t\t\t\t\t%s\n" "$slug" "$reason" >> "$SUM"; echo "   $reason"; continue
  fi
  stats=$("$HPY" - "$od/$slug.kicad_pcb" 2>>"$log" <<'EOF'
import sys
from haslam.board.kicad_file import load
b = load(sys.argv[1], rules=False)
nets = sum(1 for n in b.nets.values() if n.pads)
print(f"{len(b.footprints)}\t{sum(len(f.pads) for f in b.footprints)}\t{nets}\t{len(b.stackup.copper) if b.stackup else 2}")
EOF
)
  note="build rc=$brc"; [ "$brc" = 0 ] || note="$note (unwaived findings; KiCad files written)"
  note="$note$auto"
  printf "%s\tbuilt\t%s\t%s\n" "$slug" "$stats" "$note" >> "$SUM"
  echo "   built: $(echo "$stats" | tr '\t' ' ') ($note)"
done
echo "summary: $SUM"
