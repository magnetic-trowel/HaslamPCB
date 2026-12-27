#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
# From the engine root with M19d and M19e runs in adjacent directories.
set -euo pipefail
C=$(cd "$(dirname "$0")" && pwd)
export PYTHONPATH="$C:$C/../buck:$PWD/haslam/src:${PYTHONPATH:-}"
export OPENBLAS_NUM_THREADS=1 HASLAM_WORKERS=1 HASLAM_BUDGET=work
: "${HASLAM_KICAD_PYTHON:?set the pcbnew interpreter}"
root=${1:-../m19f}
mkdir "$root"
python -c 'from trial19f import parents,Path,sys;parents(Path(sys.argv[1]))' "$root"
python "$C/trial19f.py" "$root/run" 10 244 10 617 947 1223
python "$C/trial19f.py" "$root/repeat" 10 22 3 617 947 1223
python "$C/audit19f.py" "$root" recover
python "$C/audit19f.py" "$root" final
python "$C/report19f.py" "$root" "$root/report"
