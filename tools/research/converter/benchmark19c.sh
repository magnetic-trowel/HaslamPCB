#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
# Run in a fresh Linux layout workspace with the main pipeline installed.
set -eu
C=$(cd "$(dirname "$0")" && pwd)
S="$C/../llm-design/synth/scripts"
export PYTHONPATH="$C:$C/../buck:${PYTHONPATH:-}"
export HASLAM_WORKERS=1 HASLAM_BUDGET=work
: "${HASLAM_KICAD_PYTHON:?set KiCad Python}"
B=$(realpath -m "$1")
mkdir -p "$B" designs
for h in edge split watt dual;do
 p=designs/$h
 if [[ ! -d $p ]];then
   case $h in
    edge|split) python -c 'import sys,benchmark19b as m;m.prepare(m.Path(sys.argv[1]).resolve())' "$p";;
    *) mkdir "$p";cp "$C/fixture19c.py" "$p/design.py";cp "$C/industrial19c.json" "$p/"
       python "$p/design.py"
       haslamsynth build "$p/design.py" -v
       "$HASLAM_KICAD_PYTHON" "$S/sch_to_board.py" "$p/out" "$p/board.json";;
   esac
 fi
 python - "$p/out/$h.kicad_pcb" <<'PY'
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
measure(){
 local step=$1
 shift
 /usr/bin/time -a -o "$d/usage.tsv" -f "$step %e %U %S %M" "$@"
}
run_case(){
 h=$1; arm=$2;input=$3;menu=$4;d="$B/$h-$arm"
 mkdir -p "$d"
 for ext in kicad_pro kicad_dru haslam_intent.json; do cp "designs/$h/out/$h.$ext" "$d/";done
 cp "designs/$h/out/"*.kicad_sch "$d/"
 sed "s|\${KIPRJMOD}|$PWD/designs/$h/out|g" "designs/$h/out/fp-lib-table" > "$d/fp-lib-table"
 unset HASLAM_SET
 if [ -n "$menu" ];then export HASLAM_SET="{\"stages.stage_modules\":\"$menu\"}";fi
 measure layout python -m haslam.joint.cli run "$input" "$d/$h.kicad_pcb" --seed 191 --time 90 --max-iters 0 --no-modules --report "$d/joint.json" > "$d/joint.log" 2>&1 || { test -s "$d/$h.kicad_pcb" || return 1; }
 if [ -s "$d/$h.kicad_pcb" ];then kicad-cli pcb drc --refill-zones --schematic-parity --format json -o "$d/drc.json" "$d/$h.kicad_pcb" > "$d/drc.log" 2>&1;fi
 tail -3 "$d/joint.log"|cut -c1-100
}
fine(){
python - "$1" <<'PY'
from score19c import *
p=Path(sys.argv[1])
d=score(p,(.16,))
(p/'fine.json').write_text(json.dumps(d))
print(p.name,[(r['total_W'],r['peak_C']) for r in d.get('solves',[])])
PY
}

for arm in ordinary rigid ports v1 v4 v3;do
 for h in edge split watt dual;do
    d="$B/$h-$arm"
    mkdir "$d"
    src="designs/$h/out/$h.kicad_pcb"
    p="$B/$h-$arm-offer"
    menu=""
    if [[ $arm != ordinary ]];then
      case $arm in
       v1) mode=full;;
       v4) mode=feedback;;
       v3) mode=planes;;
       *) mode=$arm;;
      esac
      if [[ $arm == v4 || $arm == v3 ]];then
        if ! python - "$B/$h-v1/score.json" <<'PY'
import json,sys
r=json.load(open(sys.argv[1]))
sys.exit(int(bool(r.get("rejected") or not r.get("solves"))))
PY
        then echo "No verified feedback for $h"; continue; fi
      fi
      measure screen python "$C/offer19c.py" "$src" "$p" "$mode"
      src="$p/$h.kicad_pcb"
      menu="$p/menu"
    fi
    run_case "$h" "$arm" "$src" "$menu"
    if [[ -n $menu ]];then ln -s "$menu" "$d/agreement";fi
    measure direct python "$C/score19c.py" "$d"
    case $h-$arm in watt-ordinary|dual-ordinary|watt-v1|dual-v1|watt-v4) fine "$d";; esac
 done
done
python "$C/report19c.py" "$B" "$B/report"
