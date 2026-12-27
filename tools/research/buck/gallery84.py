# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Standalone two-layer browser for audited free placements."""
from pathlib import Path
import json
from gallery83 import HTML
from audit84 import records,metrics,oracle


def write(root):
    rows = records(root)
    y = metrics(rows,'fine','cold')
    front = oracle(y)
    boards = [dict(id=r['id'],sites=r['sites'],traces=r['traces'],widths=r['widths'],
                   vias=r['vias'],front=i in front,metric=(y[i]*[1000,1e9,1000,1]).tolist())
              for i,r in enumerate(rows)]
    page = template()
    (root/'layouts.html').write_text(page.replace('DATASET',json.dumps(boards)),encoding='utf-8')


def template():
    page = HTML.replace('M8b.3','M8b.4').replace('six width edits','single width edit')
    page = page.replace('front copper in gold','front copper in gold &middot; back in blue')
    page = page.replace('/7','/2').replace('%7','%2')
    begin = page.index(' b.traces.forEach')
    end = page.index(' for(let [ref',begin)
    page = page[:begin]+"""
 for(const layer of [1,0]){
 if(b.zone && b.zone[1]===layer) for(const rings of b.fills){
  const d=rings.map(r=>'M'+r.map(p=>p.join(' ')).join('L')+'Z').join(' ');
  s+='<path d="'+d+'" fill-rule="evenodd" fill="'+(layer?'#73a3ff':'#ffbe6d')+'" opacity=".7"/>';
 }
 b.traces.forEach(([[a,c],[x,y],net,l],i)=>{
  if(l===layer)s+='<line stroke="'+(l?'#73a3ff':'#ffbe6d')+'" stroke-linecap="round" stroke-width="'+b.widths[i]+'" x1="'+a+'" y1="'+c+'" x2="'+x+'" y2="'+y+'"><title>'+['','VIN','GND','OUT','','SW','P','N'][net]+' '+b.widths[i]+' mm</title></line>';
 });}
 for(const [x,y] of b.vias)s+='<circle cx="'+x+'" cy="'+y+'" r=".225" stroke="#ffbe6d" stroke-width=".15" fill="#102c2b"/>';
"""+page[end:]
    return page


if __name__=='__main__':
    import sys
    write(Path(sys.argv[1]))
