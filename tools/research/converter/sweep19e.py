# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Paired host offer experiment, independent of expensive KiCad completion.

Only rank connector and cell access on this screen. No inferred DRC yield,
temperature, switching noise or efficiency. Full trials use benchmark19e.sh.
"""
from copy import deepcopy
from functools import lru_cache
import random
from time import process_time
import sys,json,math
from multiprocessing import Pool
from pathlib import Path
from itertools import product
import shapely as sh
from trial19d import request
from hosts19e import sample
from haslam.stage.negotiate import Exchange
from haslam.stage.bargain import RouteExchange
from haslam.stage.clusters import attach,evolve,discover


@lru_cache(maxsize=1)
def library():
    ex=request(Path('designs/east/out/east.kicad_pcb'))
    grown=RouteExchange(ex.path,ex.board,ex.offer,ex.menu)
    return ex,grown.menu


def scene(config,seed):
    ex,grown=library()
    board=deepcopy(ex.board)
    w,y=config['width'],config['height']
    board.outline=[sh.box(0,0,w,y)]
    pads={}
    for f in board.footprints:
        if f.ref in config['poses']:
            f.x,f.y,f.rot=config['poses'][f.ref]
            for p in f.pads:
                p.x,p.y=f.x+p.lx,f.y+p.ly
                pads[f.ref+'.'+p.number]=[p.x,p.y]
    offer=deepcopy(ex.offer)
    offer['fixture']=config
    rng=random.Random(seed)
    menu,adaptive={},{}
    for i,(k,s) in enumerate(offer['cells'].items()):
        x,z=w*(i+.5)/2,y/2
        s['box']=[x-12,z-12,x+12,z+12]
        for l in s['links']:
            t=l['terminal']
            l['xy']=pads[t]
            j=int(t[1])
            a=config['amps']
            l['A']=.24*((a[0]+.01) if i==0 else sum(a[1:])) if j==1 else a[j-2]+(.01 if j==2 else 0)
            side=x+(12 if l['xy'][0]>x else -12)
            l['access']=[[side,z-6],[side,z+6]]
        ids=[0,rng.randrange(1,len(ex.menu[k]))]
        menu[k]=[ex.menu[k][j] for j in ids]
        adaptive[k]=[grown[k][j] for j in ids]
    return board,offer,menu,adaptive


def audit(ex,row,layout):
    """Common access metric. Count pad-to-pad resistive squares including
    switched drains without credit for ideal planes. Ignore unplaced controls.
    """
    from haslam.board.transform import to_board
    fp={f.ref:f for f in ex.board.footprints}
    rho=1.724e-5/ex.board.stackup.cu_thickness[0]
    ch={c.connector:c for c in discover(ex.board)}
    def pos(ref,net):
        pad=next(p for p in fp[ref].pads if p.net==net)
        return to_board(pad.lx,pad.ly,*layout[ref],'F')
    loss=0.
    for b in row['bids']:
        for link,(_,line,width,_,_) in zip(ex.offer['cells'][b.cell]['links'],b.feeds):
            c=ch.get(link['terminal'].split('.')[0])
            length=line.length
            if c and link['role']=='gnd':
                length=math.dist(line.coords[0],pos(c.switch,c.return_net))
                length+=math.dist(link['xy'],pos(c.switch,c.drain))
            loss+=rho*link['A']**2*length/width
    return loss


def case(args):
    index,seed=args
    config=sample('east',713,index)
    board,offer,menu,adaptive=scene(config,seed)
    src=library()[0].path
    channels=discover(board)
    result=dict(index=index,seed=seed,fixture=config,policies={})
    for policy in 'cde':
        start=process_time()
        if policy=='c':
            ex=Exchange(src,board,offer,menu)
        else:
            ex=RouteExchange(src,board,offer,adaptive,evolve=False)
        outcome={}
        try:
            row=ex.search(rounds=1,count=6,limit=16 if policy=='e' else 36)
            if policy=='e':
                row,poses=evolve(ex,seed,generations=2,beam=4)
            else:
                cluster=attach(ex,row,channels,0)
                poses=cluster[0] if cluster else {}
            if len(poses)==4*len(channels):
                outcome['access_W']=audit(ex,row,poses)
                outcome['choice']=ex.describe(row)
        except ValueError as error:
            if 'no feasible reply' not in str(error):
                raise
        outcome['cpu_s']=process_time()-start
        result['policies'][policy]=outcome
    return result


if __name__=='__main__':
    out=Path(sys.argv[1])
    with Pool(int(sys.argv[3])) as workers, out.open('x') as f:
        for row in workers.imap_unordered(case,product(range(5,int(sys.argv[2])+5),(307,541))):
            print(json.dumps(row),file=f,flush=True)
