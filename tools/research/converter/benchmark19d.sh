#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
# Run from a fresh Linux synthesis workspace with M19c dependencies.
set -eu
C=$(cd "$(dirname "$0")" && pwd)
S="$C/../llm-design/synth/scripts"
export PYTHONPATH="$C:$C/../buck:${PYTHONPATH:-}"
export HASLAM_WORKERS=1 HASLAM_BUDGET=work PYTHONHASHSEED=0
B=$(realpath -m "$1")
mkdir -p "$B" designs
: "${HASLAM_KICAD_PYTHON:?set KiCad Python}"
for h in east north fork;do
 p=designs/$h
 mkdir "$p"
 cp "$C/fixture19d.py" "$p/design.py"
 cp "$C/industrial19c.json" "$p/"
 python "$p/design.py"
 haslamsynth build "$p/design.py" -v > "$B/$h.log" 2>&1
 "$HASLAM_KICAD_PYTHON" "$S/sch_to_board.py" "$p/out" "$p/board.json"
done
for h in east north fork;do p=designs/$h; python - "$p/out/$h.kicad_pcb" <<'PY'
from score19c import *
from haslam.circuit.brief import build
board = Path(sys.argv[1])
intent = board.with_suffix('.haslam_intent.json')
doc = json.loads(intent.read_text())
cells = doc['facts']['cells']
for short in list(cells):
    key, = [s['id'] for s in build(load(board),facts=False)['structures']
            if s['id']==short or s['id'].startswith(short+':')]
    if key!=short:
        cells[key] = cells.pop(short)
intent.write_text(json.dumps(doc,indent=1))
PY

done
export PYTHONHASHSEED=0
run_case(){
 h=$1; arm=$2;input=$3;menu=$4;d="$B/$h-$arm"
 mkdir -p "$d"
 for ext in kicad_pro kicad_dru haslam_intent.json; do cp "designs/$h/out/$h.$ext" "$d/";done
 cp "designs/$h/out/"*.kicad_sch "$d/"
 sed "s|\${KIPRJMOD}|$PWD/designs/$h/out|g" "designs/$h/out/fp-lib-table" > "$d/fp-lib-table"
 unset HASLAM_SET
 if [ -n "$menu" ];then export HASLAM_SET="{\"stages.stage_modules\":\"$menu\"}";fi
 /usr/bin/time -o "$d/time" -f '%e %U %S %M' python -m haslam.joint.cli run "$input" "$d/$h.kicad_pcb" --seed 191 --time 90 --max-iters 0 --no-modules --report "$d/joint.json" > "$d/joint.log" 2>&1 || test -s "$d/$h.kicad_pcb"
 if [ -s "$d/$h.kicad_pcb" ];then kicad-cli pcb drc --refill-zones --schematic-parity --format json -o "$d/drc.json" "$d/$h.kicad_pcb" > "$d/drc.log" 2>&1;fi
 tail -3 "$d/joint.log"|cut -c1-100
}
verify(){
d=$1
/usr/bin/time -o "$d/$4.time" -f '%e %U %S %M' python $C/field19d.py "$d" "$2" "$3" "$4" >"$d/$4.log" 2>&1
tail -3 "$d/$4.log"
}
trial(){
h=$1
arm=$2
p=$B/$h-${arm}0
/usr/bin/time -o "$p.time" -f '%e %U %S %M' python "$C/trial19d.py" "designs/$h/out/$h.kicad_pcb" "$p" "$arm" || return 1
run_case "$h" "$arm" "$p/$h.kicad_pcb" "$p/menu"
ln -s "$p/menu" "$d/agreement"
verify "$d" .5 3 score
}
quote(){
d=$1
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 python - "$d" <<'PY'
from score19b import *
import sys
folder=Path(sys.argv[1])
path=folder/(folder.name.split('-')[0]+'.kicad_pcb')
r=quote_cells(path,pitch=.25,intent=json.loads(path.with_suffix(".haslam_intent.json").read_text())['facts'],fills=fills_of(path),log=lambda *a:None)
(folder/'loop.json').write_text(json.dumps(r))
print(folder.name,[(x['state'],x.get('L_nH')) for x in r])
PY
}
check(){
d=$1
if python - "$d" <<'PY'
import sys,json,pathlib
d=pathlib.Path(sys.argv[1])
sys.exit(int(not json.loads((d/'score.json').read_text()).get('solves')))
PY
then
verify "$d" .28 7 fine
quote "$d"
OPENBLAS_NUM_THREADS=1 python "$C/coupling19d.py" "$d"
fi
}

for h in east north fork;do
 run_case "$h" ordinary "designs/$h/out/$h.kicad_pcb" ""
 verify "$d" .5 3 score
 for method in c d;do
   while true;do
     arm=$(python "$C/schedule19d.py" "$B" "$h" "$method" 720)
     if [[ -z $arm ]];then break;fi
     trial "$h" "$arm"
   done
 done
 # Blind refinement and loop extraction stay outside either search budget.
 for a in ordinary c d c2 d2 c3 d3;do
   d=$B/$h-$a
   if [[ -s $d/score.json ]];then check "$d";fi
 done
done
python "$C/report19d.py" "$B" "$B/report"
