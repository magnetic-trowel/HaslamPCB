# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Offline research viewer. Reads only the verified experiment records."""
import json
from layout83 import family
from bench83 import records,frontier

def write(root):
    rows = records(root)
    values = [[*r['fine'],r['area']] for r in rows]
    front = frontier(values)
    boards = []
    for i,row in enumerate(rows):
        b = family(row['seed'])[row['index']]
        v = values[i]
        boards.append(dict(id=row['id'],seed=row['seed'],sites=b.sites,traces=b.traces,
                           widths=b.widths,front=i in front,
                           metric=[v[0]*1000,v[1]*1e9,v[2]*1000,v[3]]))
    (root.parent/'layouts.html').write_text(HTML.replace('DATASET',json.dumps(boards)),encoding='utf-8')


HTML = """<!doctype html>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>HaslamPCB · M8b.3</title>
<style>
*{box-sizing:border-box}body{background:#f3f5f2;color:#15302e;font:15px/1.45 system-ui;margin:0 auto;max-width:1420px;padding:28px}
header,nav,.metrics,.row{display:flex;gap:14px;align-items:center;flex-wrap:wrap}
header{justify-content:space-between;margin-bottom:24px}h1{margin:4px 0;font-size:30px;letter-spacing:-1px}
small{color:#44716a;font-weight:600;letter-spacing:.06em}p{margin:6px 0 14px;color:#52635e}
button,select{border:1px solid #c2d0cb;border-radius:8px;background:white;padding:8px 12px;font:inherit;color:inherit;cursor:pointer}
button:hover{border-color:#057970}main{display:grid;grid-template-columns:1.25fr 1fr;gap:20px}
section{background:#fff;border-radius:16px;border:1px solid #d7dfd9;padding:20px;min-width:0}
h2{margin:0;font-size:19px}.metrics{justify-content:space-between;margin:14px 0}
.metrics strong{display:block;font-size:21px;font-variant-numeric:tabular-nums}
svg{width:100%;display:block}#board{background:#102c2b;border-radius:10px;margin-top:16px}
#plot circle{cursor:pointer}#plot circle:hover{stroke:#0f3231;stroke-width:2}
#strip{display:grid;grid-template-columns:repeat(auto-fit,minmax(144px,1fr));gap:9px}
#strip button{padding:5px}#strip svg{background:#102c2b;border-radius:5px}
#strip .current{box-shadow:0 0 0 3px #177969}footer{margin:18px 0;color:#566960}
@media(max-width:850px){main{grid-template-columns:1fr}body{padding:12px}}
</style>
<header><div><small>HASLAMPCB &nbsp; / &nbsp; M8b.3</small><h1>How placement changes the field</h1>
<div id="stats"></div></div><nav><button id="prev">← Previous</button><select id="pick"></select><button id="next">Next →</button></nav></header>
<main><section><div class="row"><h2 id="name"></h2><small id="badge"></small></div>
<svg id="board" viewBox="-3 -4 18 16"></svg>
<div class="metrics" id="metrics"></div><div id="change"></div>
<p>Top view · 18 × 16 mm · front copper in gold · control footprints in mint</p></section>
<section><h2>Trade-offs across all boards</h2><p>Click a point to inspect its routing. Lower values are preferred.</p>
<nav><label>X <select id="x"></select></label><label>Y <select id="y"></select></label></nav>
<svg id="plot" viewBox="0 0 480 405"></svg>
<div><b style="color:#008575">● Fine-mesh frontier</b> &nbsp; ● Other boards &nbsp; <b style="color:#d46d19">● Selected</b></div>
<p>Frontier membership uses all four objectives. Overlapping markers can hide designs.</p></section></main>
<h3>Placement families</h3><p>Choose a starting arrangement below. The selector above includes the six width edits in each family.</p>
<div id="strip"></div><footer>Numerical controls only. Values use the finer mesh at 100, 250 and 400 MHz and two separate 1 A drives. R sums both drives' copper losses. L and pickup use the larger response. Each metric shows its maximum over frequency. These boards are not qualified for fabrication.</footer>
<script>
const boards=DATASET,$=s=>document.getElementById(s),names=['R (mΩ)','L (nH)','Pickup (mV)','Copper (mm²)'];
const opt=(label,i)=>new Option(label,i);
boards.forEach((b,i)=>$('pick').add(opt(b.id,i)));
for(const id of ['x','y'])names.forEach((n,i)=>$(id).add(opt(n,i)));
$('y').value=3;
$('stats').textContent=boards.length+' boards · '+boards.length/7+' placements · '+boards.filter(b=>b.front).length+' on the fine-mesh frontier';
function artwork(b,labels){
 let s='';
 b.traces.forEach(([[a,c],[x,y]],i)=>s+='<line stroke="#ffbe6d" stroke-linecap="round" stroke-width="'+b.widths[i]+'" x1="'+a+'" y1="'+c+'" x2="'+x+'" y2="'+y+'"/>');
 for(let [ref,[x,y,u,v]] of Object.entries(b.sites)){
  const n=ref=='U1'?2:1;
  s+='<rect x="'+(x+Math.min(0,n*u)-.43)+'" y="'+(y+Math.min(0,n*v)-.43)+'" width="'+(Math.abs(n*u)+.86)+'" height="'+(Math.abs(n*v)+.86)+'" fill="#84ddc6" rx=".09"/>';
  if(labels)s+='<text x="'+(x+n*u/2)+'" y="'+(y+n*v/2+.11)+'" font-size=".33" text-anchor="middle" font-weight="bold" fill="#0d2b2a">'+ref+'</text>';
 }return s
}
boards.forEach((b,i)=>{if(i%7)return;const a=document.createElement('button');a.innerHTML='<svg viewBox="-3 -4 18 16">'+artwork(b,false)+'</svg>'+b.id;a.onclick=()=>select(i);$('strip').appendChild(a)});
let current=0;
function select(i){
 current=(i+boards.length)%boards.length;
 let b=boards[current],base=boards[current-current%7];
 $('pick').value=current;$('name').textContent=b.id;$('badge').textContent=b.front?'ON FRONTIER':'DOMINATED';
 $('board').innerHTML=artwork(b,true);
 $('metrics').innerHTML=names.map((s,j)=>'<div>'+s+'<strong>'+b.metric[j].toFixed(2)+'</strong></div>').join('');
 let j=b.widths.findIndex((w,j)=>w!=base.widths[j]);
 $('change').textContent=j<0?'Baseline · widths '+[...new Set(b.widths)].sort().join(', ')+' mm':'Segment '+(j+1)+' · '+base.widths[j]+' → '+b.widths[j]+' mm · '+JSON.stringify(b.traces[j].slice(0,2));
 Array.from($('strip').children).forEach((a,i)=>a.classList.toggle('current',i==Math.floor(current/7)));
 plot()
}
function plot(){
 const a=+$('x').value,b=+$('y').value;
 function scale(j){let v=boards.map(t=>t.metric[j]),l=Math.min(...v),r=Math.max(...v);return [l,r-l]}
 let [x,w]=scale(a),[y,h]=scale(b),s='';
 for(let j=0;j<=4;j++){
  let u=60+j*99,v=365-j*84;
  s+='<path stroke="#dde7e4" d="M60 '+v+'h396M'+u+' 29v336"/><g fill="#556b67" font-size="12"><text x="52" y="'+(v+4)+'" text-anchor="end">'+(y+j*h/4).toFixed(1)+'</text><text x="'+u+'" y="388" text-anchor="middle">'+(x+j*w/4).toFixed(1)+'</text></g>';
 }
 let order=boards.map((t,i)=>i).sort((i,j)=>Number(boards[i].front)-Number(boards[j].front));order.push(current);
 for(let i of order){let t=boards[i],u=60+396*(t.metric[a]-x)/w,v=365-336*(t.metric[b]-y)/h;
 s+='<circle onclick="select('+i+')" cx="'+u+'" cy="'+v+'" r="'+(i==current?6:3)+'" fill="'+(i==current?'#d46d19':t.front?'#008575':'#b9c8c6')+'"><title>'+t.id+'</title></circle>'}
 $('plot').innerHTML=s
}
$('pick').onchange=e=>select(+e.target.value);$('prev').onclick=()=>select(current-1);$('next').onclick=()=>select(current+1);$('x').onchange=$('y').onchange=plot;select(0);
</script>"""


if __name__=='__main__':
    import argparse
    from pathlib import Path
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('boards',type=Path)
    write(parser.parse_args().boards)
