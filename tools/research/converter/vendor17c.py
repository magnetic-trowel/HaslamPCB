# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Fixed 500 kHz TPS62932 vendor holdout using M17b node convention."""
from buck17 import read,save,parameters,Path,sys,replace,vendor,bench,ThreadPoolExecutor,sha256,reviewed
from dataclasses import asdict
from buck16b import restore
from study17c import verify,require


def run(root,lib,*,short=False):
    frozen = verify(root)
    app = restore(root/f"stepdown-{frozen['seeds'][0]}")[1]['compact-0']['app']
    db,_ = reviewed()
    c = db['controllers']['compact']
    blob = lib.read_bytes()
    require(sha256(blob).hexdigest()==c['spice']['sha256'],'incorrect vendor library')
    board = dict(parts=app['parts'],graph=dict(clock_kHz=app['selected']['clock_kHz'],
                 conditions=[asdict(x) for x in app['cases']]))
    def solve(pair):
        x,p = pair
        q = replace(x,current_A=.1/x.output_V)
        text = vendor(q,p,c,board['parts']).replace('.options',f"Cnode sw 0 {frozen['spice_node_pF']}p\n.options")
        dest = root/f'vendor-{x.vin_V}.json'
        if short and x.vin_V==max(frozen['briefs'][0]['scenario']['vin_V']):
            dest = root/'high-line-short.json'
        if dest.exists():
            return read(dest)
        failures = []
        for step,tol in [('5n','.003'),('2.5n','.003'),('5n','.005')]:
            deck = text.replace('320u 0 2.5n','320u 0 '+step+' ').replace('reltol=.003','reltol='+tol)
            if step=='2.5n':
                deck = deck.replace('320u 0 2.5n ','320u 0 2500p')
            try:
                obs = bench(deck,blob,q.vin_V,short=short)
                break
            except ValueError:
                failures.append([step,tol])
        else:
            raise ValueError('vendor failed at '+str(x.vin_V))
        print(x.vin_V,obs,failures,flush=True)
        result = dict(window_us=[120,260] if short else [180,320],step=step,tol=tol,retries=failures,vin=q.vin_V,vo=q.output_V,L=p['L'],fs=p['hz'],current=q.current_A,obs=obs)
        save(dest,result)
        return result
    with ThreadPoolExecutor(3) as pool:
        save(root/('short-control.json' if short else 'vendor.json'),list(pool.map(solve,parameters(board,db,c))))


if __name__=='__main__':
    run(*map(Path,sys.argv[1:3]),short='--short' in sys.argv)
