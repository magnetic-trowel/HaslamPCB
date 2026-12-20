#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
# Run from a fresh scratch copy of this directory. See README.md.
set -eu
cd "$(dirname "$0")"
test ! -d runs
: "${HASLAM_KICAD_PYTHON:?Set the KiCad Python wrapper first}"
: "${HASLAM_BRIDGE_FREEROUTING:?Set the Freerouting fork first}"
command -v rsvg-convert >/dev/null
export HASLAM_WORKERS=1 HASLAM_FR_XMX=768m HASLAM_PY="$(command -v python)"
export JAVA_TOOL_OPTIONS="-XX:TieredStopAtLevel=1 -Xms16m" OPENBLAS_NUM_THREADS=1 NUMBA_NUM_THREADS=2 PYTHONHASHSEED=0 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
unset HASLAM_STEP_CACHE HASLAM_BUDGET HASLAM_STAGE_SRC HASLAM_SET HASLAM_POWER_NETLIST HASLAM_WIDTH_INJECTIONS
for v in base new;do
    test ! -e "$v/haslam/src/sitecustomize.py"
    test ! -e "$v/tools/research/llm-design/synth/.venv"
    cp hooks.py "$v/haslam/src/sitecustomize.py"
done
python -u driver.py
python -u rest.py prep:base:converter prep:new:converter converter:base:normal converter:new:normal converter:new:elastic converter:base:elastic obd_end:base obd_end:new prep:base:obd prep:new:obd normal:base normal:new
python -u paths.py
python summarize.py
