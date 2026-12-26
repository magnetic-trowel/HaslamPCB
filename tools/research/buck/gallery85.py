# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Side-by-side objective selection and paired routing inspection."""
import json
from pathlib import Path
from gallery84 import template
from audit85 import records,metrics,oracle


def write(root,*,rows=None,version='M8b.5'):
    if rows is None:
        rows = records(root)
    y = metrics(rows,'fine','cold')
    fronts = [oracle(y),oracle(y[:,:4]),oracle(y[:,4:])]
    boards = []
    for i,r in enumerate(rows):
        b = {k:r[k] for k in ('id','sites','traces','widths','vias','kind','zone','fills','added')}
        boards.append(dict(b,front=i in fronts[0],sets=[i in f for f in fronts],
                           metric=(y[i]*[1000,1e9,1000,1,1000,1000,1]).tolist()))
    page = template().replace('M8b.4',version).replace('six width edits','routing edit')
    page = page.replace('How placement changes the field','Buck routing trade-offs')
    page = page.replace('mm²)\'];',"mm²)','Loss (mW)','Ripple (mV pp)','Max temp (°C)'];")
    page = page.replace('all four objectives','the selected objective group, independently of the plotted axes')
    page = page.replace('Overlapping markers can hide designs.',
                        'This comparison includes designs violating converter limits. '
                        'A point on the frontier can still fail the ripple or current checks.')
    page = page.replace('<nav><label>X','''<nav><label>Frontier <select id="group">
<option>All seven</option><option>R, L, pickup, area</option><option>Loss, ripple, temperature</option>
</select></label></nav><nav><label>X''')
    page = page.replace("$('y').value=3;", """$('x').value=4;$('y').value=5;
$('group').onchange=()=>{
 for(const b of boards)b.front=b.sets[$('group').selectedIndex];
 count();select(current);
};
function count(){""").replace("frontier';\nfunction artwork","frontier';}count();\nfunction artwork")
    page = page.replace('Numerical controls only. Values use','''Numerical controls only.
Loss includes onboard components and copper. Ripple is peak to peak at the output.
Maximum temperature includes components and board. These switching results use 13 V in,
3.32 V out, 5 W and 25 °C ambient. The passive metrics use''')
    page = page.replace('Each metric shows','Each passive electrical metric shows')
    start = page.index(' let j=b.widths')
    stop = page.index(' Array.from',start)
    page = page[:start]+"""
 const edit={angle:'Cut another corner',pour:'Shrink pour',parallel:'Add parallel path'}[b.kind];
 const label=current%2?edit:'Baseline';
 $('change').innerHTML='<p>'+label+' · '+b.vias.length+' vias · '+b.added.toFixed(2)+' mm² added by pour</p>'
  +'<p>'+(b.metric[5]>14.95?'Above':'Within')+' the 14.95 mV ripple guard at 13 V. Other limits unchecked.</p>'
  +'<button onclick="select(current^1)">'+(current%2?'Show baseline':edit)+'</button>';
"""+page[stop:]
    if 'Max temp' not in page or 'count();\nfunction artwork' not in page:
        raise ValueError('gallery template changed')
    (root/'layouts.html').write_text(page.replace('DATASET',json.dumps(boards)),encoding='utf-8')


if __name__=='__main__':
    import sys
    write(Path(sys.argv[1]))
