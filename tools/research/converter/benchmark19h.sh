#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
# M19g Linux environment, with ../m19f placements beside the new output.
set -euo pipefail
C=$(cd "$(dirname "$0")" && pwd)
export PYTHONPATH="$C:$C/../buck:$PWD/haslam/src:${PYTHONPATH:-}"
export HASLAM_WORKERS=1 HASLAM_BUDGET=work OPENBLAS_NUM_THREADS=1
: "${HASLAM_KICAD_PYTHON:?set the pcbnew interpreter}"
root=${1:-../m19h}
mkdir "$root"
python "$C/trial19h.py" "$root" route 9 409 641
python "$C/trial19h.py" "$root" g 6 409 641
# Reproduce the measured campaign with the pad-edge guard introduced
# on the second move. Normal optimization enables it on every move.
HASLAM_19H_REPLAY=1 python "$C/trial19h.py" "$root" h 6 409 641 1
python "$C/feedback19h.py" "$root" 6
for n in 1 2;do python "$C/restart19h.py" "$root" 6 "$n";done
python "$C/audit19h.py" "$root" 4
python "$C/report19h.py" "$root" "$root/report"
python "$C/compare19h.py" "$root" "$root/report"
