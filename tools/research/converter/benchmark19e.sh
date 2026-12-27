#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
# M19d Linux prerequisites and prepared designs/{east,north,fork}/out.
set -eu
C=$(cd "$(dirname "$0")" && pwd)
export PYTHONPATH="$C:$C/../buck:${PYTHONPATH:-}"
export HASLAM_WORKERS=1 HASLAM_BUDGET=work PYTHONHASHSEED=0
: "${HASLAM_KICAD_PYTHON:?set KiCad Python}"
ROOT=$(realpath -m "$1")
mkdir -p "$ROOT"
OPENBLAS_NUM_THREADS=1 python "$C/sweep19e.py" "$ROOT/campaign.jsonl" 204 5
python "$C/retry19e.py" "$ROOT/campaign.jsonl" "$ROOT/retry.jsonl"
python "$C/regress19e.py" "$ROOT/retry.jsonl" 4 >"$ROOT/summary.json"
export PYTHONHASHSEED=0
run_case(){
 h=$1; arm=$2;input=$3;menu=$4;d="$B/$h-$arm"
 mkdir "$d"
 for ext in kicad_pro kicad_dru haslam_intent.json; do cp "designs/$h/out/$h.$ext" "$d/";done
 cp "designs/$h/out/"*.kicad_sch "$d/"
 sed "s|\${KIPRJMOD}|$PWD/designs/$h/out|g" "designs/$h/out/fp-lib-table" > "$d/fp-lib-table"
 unset HASLAM_SET
 if [ -n "$menu" ];then export HASLAM_SET="{\"stages.stage_modules\":\"$menu\"}";fi
 /usr/bin/time -o "$d/time" -f '%e %U %S %M' python -m haslam.joint.cli run "$input" "$d/$h.kicad_pcb" --seed "$seed" --time 90 --max-iters 0 --no-modules --report "$d/joint.json" > "$d/joint.log" 2>&1 || test -s "$d/$h.kicad_pcb"
 if [ -s "$d/$h.kicad_pcb" ];then kicad-cli pcb drc --refill-zones --schematic-parity --format json -o "$d/drc.json" "$d/$h.kicad_pcb" > "$d/drc.log" 2>&1;fi
 tail -3 "$d/joint.log"|cut -c1-100
}
verify(){
d=$1
/usr/bin/time -o "$d/$4.time" -f '%e %U %S %M' python "$C/field19d.py" "$d" "$2" "$3" "$4" >"$d/$4.log" 2>&1
tail -3 "$d/$4.log"
}

prepare(){
src=$B/input/$h/out
mkdir -p "$src"
cp designs/$h/industrial19c.json "$src/../"
cp designs/$h/out/{board.json,*.kicad_pro,*.haslam_intent.json,*.kicad_dru} "$src/"
python "$C/hosts19e.py" "$h" "$seed" > "$src/locks.json"
"$HASLAM_KICAD_PYTHON" "$C/move19e.py" "designs/$h/out/$h.kicad_pcb" "$src/locks.json" "$src/$h.kicad_pcb"
}
attempt(){
h=$1;arm=$2;seed=$3;B="$ROOT/$seed";p="$B/$h-${arm}0";src="$B/input/$h/out"
if [ "$arm" = c ]; then prepare;fi
script=trial19d
if [[ "$arm" == e* ]];then script=trial19e;fi
/usr/bin/time -o "$p.time" -f '%e %U %S %M' python "$C/$script.py" "$src/$h.kicad_pcb" "$p" "$arm" || return 1
run_case "$h" "$arm" "$p/$h.kicad_pcb" "$p/menu"
ln -s "$p/menu" "$d/agreement"
verify "$d" .5 3 score
}
finish(){
f="$B/$1/$2-e"
if [ -f "$f/score.json" ] && grep -q '"solves"' "$f/score.json";then /usr/bin/time -f '%e %U %S %M' -o "${f}p.time" python "$C/finish19e.py" "$f" "${f}p";fi
}
recover(){
h=$1;seed=$2;B=$ROOT/$seed;p=$B/$h-r0
/usr/bin/time -o "$p.time" -f '%e %U %S %M' python - "$B/input/$h/out/$h.kicad_pcb" "$p" <<'PY'
from trial19d import *
src=Path(sys.argv[1])
ex=request(src)
best=ex.search('rigid')
materialize(src,Path(sys.argv[2]),ex,best,'rigid')
PY
if [ ! -s "$p/$h.kicad_pcb" ];then return 1;fi
run_case "$h" r "$p/$h.kicad_pcb" "$p/menu"
ln -s "$p/menu" "$d/agreement"
verify "$d" .5 3 score

}

for seed in 307 541;do
 for h in east north fork;do
    for arm in c d e;do
       attempt "$h" "$arm" "$seed"
    done
    B="$ROOT"
    if [[ $(python "$C/dispatch19e.py" "$ROOT/$seed/$h-e" 300) == spread ]];then
       finish "$seed" "$h"
    fi
    # Supplemental recovery is available equally to all arms.
    for a in c d e;do
       if [[ $(python "$C/dispatch19e.py" "$ROOT/$seed/$h-$a" 540) == rigid ]];then
          recover "$h" "$seed"
          break
       fi
    done
    for a in c d e ep r;do
       d="$ROOT/$seed/$h-$a"
       if [[ -f $d/score.json ]] && grep -q '"solves"' "$d/score.json";then
          verify "$d" .28 7 fine
          OPENBLAS_NUM_THREADS=1 python "$C/coupling19d.py" "$d"
       fi
    done
 done
done
python "$C/report19e.py" "$ROOT" "$ROOT/report"
