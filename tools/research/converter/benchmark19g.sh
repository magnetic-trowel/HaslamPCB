#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
# Linux, KiCad 10 and a prepared M19f placement archive next to the new root.
set -euo pipefail
C=$(cd "$(dirname "$0")" && pwd)
export PYTHONPATH="$C:$C/../buck:$PWD/haslam/src:${PYTHONPATH:-}"
export HASLAM_WORKERS=1 HASLAM_BUDGET=work OPENBLAS_NUM_THREADS=1
: "${HASLAM_KICAD_PYTHON:?set the pcbnew interpreter}"
root=${1:-../m19g}
mkdir "$root"
python "$C/fresh19g.py" "$root" 30 350 9 | tee "$root/routes"
python "$C/trial19g.py" "$root" 30 350 8
python "$C/repair19g.py" "$root" 3 320
python "$C/families19g.py" "$root/newhosts"
python "$C/audit19g.py" "$root" final 4
python "$C/report19g.py" "$root" "$root/report"
