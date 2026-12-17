# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Extra discrete width generation, separate from the frozen paired control."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import re
from audit10 import population,audit_one
from evolve10 import Choice,build,inspect,score,digest,write


def resize(job):
    out,item,width,net = job
    base = item['rows'][int(bool(net))]
    d = Choice(**item['choice'])
    name = base['id']+'-w'+str(round(100*width))+net
    src = (out/(base['id']+'.kicad_pcb')).read_text()
    dst = out/(name+'.kicad_pcb')
    copper = re.sub(r'(\(segment .*?\(width )([\d.]+)(\))',
                    lambda m:m[1]+str(min(float(m[2]),width))+m[3],src)
    if net:
        number = re.search(r'\(net (\d+) "'+net+r'"\)',src)[1]
        copper = ''.join(old if '(net '+number+'))' in old else new
                         for old,new in zip(src.splitlines(True),copper.splitlines(True),strict=True))
    if src==copper:
        raise ValueError('no width change')
    dst.write_text(copper)
    inspect(dst,build(d),item['stack'])
    row = dict(id=name,parent=base['id'],width=width,wide_net=net,sha256=digest(dst))
    try:
        row['screen'] = score(dst,d,True)
    except (ValueError,RuntimeError,ArithmeticError) as e:
        row['error'] = str(e)
    row['reference_error'] = audit_one(out,d,row)
    return row


def size(out,mixed=False):
    options = [i for i in population(out) if i['choice']['stage']=='discrete' and
               set(i['rows'][0]['screen']['reasons']) <= {'filtered ripple'}]
    best = sorted(options,key=lambda i:i['rows'][0]['screen']['filtered_V'])[:6]
    jobs = ([(out,i,w,n) for i in best[:3] for w in (.32,.44) for n in ('VIN','OUT','GND','SW')]
            if mixed else [(out,i,w,'') for i in best for w in (.24,.30)])
    with ProcessPoolExecutor(3) as pool:
        rows = list(pool.map(resize,jobs))
    write(out/('mixed.json' if mixed else 'sizing.json'),rows)


if __name__=='__main__':
    import sys
    size(Path(sys.argv[1]),'--mixed' in sys.argv)
