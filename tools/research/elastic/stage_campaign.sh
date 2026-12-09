#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
# Stage modules A/B for haslam.elastic: --stages none against --stages auto, --ground auto, through haslamq.
#
#   tools/research/elastic/stage_campaign.sh synth RUNS          # 1. synthesize (fills the stage cache)
#   tools/research/elastic/stage_campaign.sh runs RUNS [SEEDS]   # 2. the A/B runs (default seeds 0 1 2)
#   python tools/research/elastic/stage_table.py RUNS            # 3. the table
#
# Env: ELASTIC_INPUTS (default /var/tmp/$USER/elastic/inputs: <slug>/<slug>.kicad_pcb), HASLAM_STAGE_SRC (optional:
# another checkout holding haslam.stage; default: the job's own snapshot), BOARDS (default: obd-solar solar-small bme280-array), ARMS (default: none auto),
# EXTRA (more engine arguments, e.g. a stage file arm).
# Jobs run in the queue's frozen snapshot of this checkout: its root is their cwd (hence `cd haslam`).
set -euo pipefail
what=$1
runs=$2
seeds=${3:-0 1 2}
inputs=${ELASTIC_INPUTS:-/var/tmp/$USER/elastic/inputs}
boards=${BOARDS:-obd-solar solar-small bme280-array}
arms=${ARMS:-none auto}
py=${PYTHON:-python3}
env="export APPTAINER_BIND=/var/tmp/\$USER${HASLAM_STAGE_SRC:+ HASLAM_STAGE_SRC=$HASLAM_STAGE_SRC}"
mkdir -p "$runs"
jobs=$runs/jobs.$what.txt
: > "$jobs"
for b in $boards; do
  in=$inputs/$b/$b.kicad_pcb
  if [ "$what" = synth ]; then
    echo "$env; cd haslam && PYTHONPATH=src $py -c 'from haslam.elastic import stages; stages.synthesize(\"$in\")' > $runs/synth-$b.log 2>&1" >> "$jobs"
    continue
  fi
  for arm in $arms; do
    for s in $seeds; do
      o=$runs/$arm/$b-s$s
      mkdir -p "$o"
      echo "$env; cd haslam && PYTHONPATH=src $py -m haslam.elastic $in $o/board.kicad_pcb --seed $s --ground auto --stages $arm --metrics --report $o/report.json ${EXTRA:-} > $o/log 2>&1" >> "$jobs"
    done
  done
done
echo "$jobs: $(wc -l < "$jobs") jobs"
