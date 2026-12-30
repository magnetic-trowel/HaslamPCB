#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Run only on trusted research inputs with an existing authorized response queue.
set -euo pipefail
PEN=$(cd "$(dirname "$0")" && pwd)
export PEN_REPO="${PEN_REPO:-$(cd "$PEN/../../../../.." && pwd)}"
: "${PEN_FIXTURES:?Set the absolute sources12 fixture directory}"
: "${PEN_PYTHON:?Set the isolated reviewer interpreter}"
: "${PEN_WHEEL:?Set the absolute path to the installed review wheel}"
: "${HASLAM_KICAD_CLI:?Set the native KiCad CLI path}"
: "${1:?Supply a work directory}"
: "${2:?Supply init or a turn from 1 to 5}"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMBA_NUM_THREADS=1
export HASLAM_LAYOUT_FREEZE=1 HASLAM_LAYOUT_PARALLEL=1 HASLAM_WORKERS=1
export V="$PEN_PYTHON" T="$PEN_FIXTURES"
C="$PEN_REPO/tools/review/campaign"
export PYTHONPATH="$C/r10:$C/r10/layout:$C/r9:$C:$C/r9/corpus:$C/r9/briefs:$PEN_REPO/haslam/src"
if [[ $2 == init ]]; then
    mkdir "$1"
    cd "$1"
    python "$PEN/binds.py"
    exit 0
fi
: "${PEN_SEAL:?Set PEN_SEAL to the digest captured at init}"
cd "$1"
python "$PEN/panel12.py" "$2"
if [[ $2 == 5 ]]; then
    python "$PEN/gatepen.py"
    python "$PEN/direct_cost.py"
    python "$PEN/fees_only.py"
fi
