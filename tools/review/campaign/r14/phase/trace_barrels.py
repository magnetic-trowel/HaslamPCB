# SPDX-License-Identifier: GPL-3.0-or-later
"""Exploratory DC response in the frozen R14 referee environment."""
import argparse,csv,math,resource,hashlib,os,inspect,time
from pathlib import Path
import numpy as np
import gates12 as g
from gates12 import f,l,i,plain

ARMS=("parent","r14-first","r14-forecast")

def material(root,arm):
    row,=[j for j in l.read(root/'audit.json') if j['arm']==arm]
    rec,=[j for j in l.read(root/'manifest.json')['rows'] if j['arm']==arm]
    plan=PLAN
    native,saved=g.entry(root,plan,row,rec)
    assert native["strict"] and saved
    path,board,fills=saved
    cfg=i.inputs(row['data'],board)
    cf=plan["boards"][rec["board"]]["geometry"]
    archive={p:g.readpacket(root/rec['job']/f'probe-{p}.json') for p in (.125,.1625)}
    for sealed in archive.values():
        assert sealed['binding']['job']==rec['job'] and sealed["inputs"]==plain(cfg)
        assert sealed['nsub']==2 and sealed["window_mm"]==cf["window_mm"]
    return path,board,fills,cfg,cf,archive

def schur(bm,cfg,patterns):
    # Assemble the original contacts and Network. Do not construct the unused
    # inductance evaluator: at DC each branch voltage drop is exactly R*I.
    from types import FunctionType,SimpleNamespace
    from scipy.sparse import coo_matrix
    from scipy.sparse.linalg import splu
    ports=FunctionType(f.ports.__code__,dict(vars(f),em=SimpleNamespace(Network=f.em.Network,Operator=lambda n:None)))
    _,branches=ports(bm,cfg,2)
    n=branches.n
    assert np.all(np.isfinite(n.R)) and np.all(n.R>0) and not n.lump
    u,v=n.br_a,n.br_b
    conductance=1/n.R
    K=coo_matrix((np.r_[conductance,conductance,-conductance,-conductance],
             (np.r_[u,v,u,v],np.r_[u,v,v,u])),shape=(n.n_nodes,n.n_nodes)).tocsc()
    K.sum_duplicates()
    rhs=np.zeros((n.n_nodes,len(patterns)))
    for col,pt in enumerate(patterns):
        for t,a in pt.items(): rhs[n.term_node[t],col]+=a
    comp,labels=np.unique(n.comp,return_inverse=True)
    for col in range(rhs.shape[1]):
        assert not np.any(np.bincount(labels,weights=rhs[:,col]))
    keep=np.ones(n.n_nodes,dtype=bool)
    keep[np.unique(n.comp,return_index=True)[1]]=False
    phi=np.zeros_like(rhs)
    phi[keep]=splu(K[keep,:][:,keep],permc_spec="MMD_AT_PLUS_A").solve(rhs[keep])
    sol=[]
    for col in range(rhs.shape[1]):
        potential={t:phi[i,col] for t,i in n.term_node.items()}
        I=(phi[u,col]-phi[v,col])*conductance
        sol.append((potential,dict(I=I,sys=SimpleNamespace(zdiag=n.R),converged=True,unbalanced=False)))
    return branches,n,sol

def observe(run,arm,pitch,sx,sy):
    start=time.perf_counter()
    path,b,fills,cfg,cf,ref=run
    w=[v+pitch*t for v,t in zip(cf["window_mm"],(sx,sy,sx,sy))]
    g.normal(b,dict(cf,window_mm=w))
    out=dict(arm=arm,pitch_mm=pitch,phase_x=sx,phase_y=sy,board_sha=l.sha(path),config_sha=l.digest(plain(cfg)))
    bm,diag=g.mesh(path,b,fills,w,pitch)
    out['mesh_sha']=hashlib.sha256(bm.m.lab.tobytes()+bm.m.cov.tobytes()).hexdigest()
    sealed=ref.get(pitch) if sx==sy==0 else None
    if sealed: assert out['mesh_sha']==sealed["mesh_sha256"]
    if diag:
        return dict(out,status='topology:'+','.join(sorted(diag)))
    assert bm.m.pitch==pitch
    # The same port assembler, injection order, solver and leak as fields10.
    # Stop before L_apply, which is used only for non-DC diagnostics.
    patterns=[{k:a for net in cfg['loads'].values() for k,a in net.items()}]
    assert list(cfg['loops'])==["transient"]
    patterns.extend(f.unit_pattern(cfg['loops']['transient'][k]) for k in ('drive','receiver'))
    with f.em.Operator.temporary_kernels():
        if args.full:
            solve,branches=f.ports(bm,cfg,2)
            n=branches.n
            op=inspect.getclosurevars(solve).nonlocals["op"]
            sol=f.em.potentials_many(bm.m,patterns,0.,net=n,op=op,light=True,tol=f.SOLVE_TOL,leak=1e-12,skip_open=True)
        else: branches,n,sol=schur(bm,cfg,patterns)
        loss=[];kcl=[];balance=[]
        for (v,info),inj in zip(sol,patterns,strict=True):
            assert info["converged"] and not info["unbalanced"]
            I=info["I"];power=np.real(info["sys"].zdiag)*abs(I)**2
            b0=np.zeros(n.n_nodes,dtype=complex)
            np.add.at(b0,n.br_a,I);np.add.at(b0,n.br_b,-I)
            for k,a in inj.items(): b0[n.term_node[k]]-=a
            kcl.append(float(np.linalg.norm(b0)/np.linalg.norm(list(inj.values()))))
            loss.append(float(power.sum()))
            balance.append(abs(loss[-1]-math.fsum(v[t].real*a for t,a in inj.items()))/loss[-1])
        assert max(kcl+balance)<=math.sqrt(f.SOLVE_TOL)
        vd,vr=sol[1][0],sol[2][0]
        fw=math.fsum(vd[t].real*a for t,a in patterns[2].items())
        rev=math.fsum(vr[t].real*a for t,a in patterns[1].items())
        prod=np.real(sol[1][1]["I"]*np.conj(sol[2][1]["I"]))*n.R
        bound=math.sqrt(loss[1]*loss[2])
        assert abs(fw)<=bound and max(abs(fw-rev),abs(fw-prod.sum()))<=f.SOLVE_TOL*bound
        ground=branches.labels==bm.m.nets.index('GND')
        via=np.arange(len(prod))>=n.off['v']
        cross={}
        for k,mask in [('front',ground & ~via & (branches.a[0]==0)),('back',ground & ~via & (branches.a[0]==1)),('via',ground & via),('other',~ground)]:
            cross[k+'_uohm']=float(prod[mask].sum()*1e6)
        if args.barrels:
            # Midpoint assignment uses the original network's exact via axes.
            by_xy={}
            for barrel in bm.m.vias:
                if barrel.net!=bm.m.nets.index("GND"):continue
                key=tuple(round(x,6) for x in (barrel.x,barrel.y))
                landing={l:len(cells) for l,cells in bm.m.via_landing(barrel)}
                by_xy[key]=(barrel.drill,landing.get(0,0),landing.get(1,0))
            with args.barrels.open('a') as trace:
                writer=csv.writer(trace)
                if not trace.tell():
                    writer.writerow("arm pitch_mm phase_x phase_y x_mm y_mm drill_mm front_cells back_cells drive_A receiver_A cross_uohm".split())
                for q in np.flatnonzero(via & ground):
                    xy=tuple(round(float(w),6) for w in branches.mid[q,:2])
                    writer.writerow((arm,pitch,sx,sy,*xy,*by_xy[xy],sol[1][1]['I'][q].real,sol[2][1]['I'][q].real,prod[q]*1e6))
        out.update(status='ok',dc_loss_W=loss[0],signed_uohm=fw*1e6,reverse_uohm=rev*1e6,
            energy_uohm=prod.sum()*1e6,drive_mohm=loss[1]*1000,receiver_mohm=loss[2]*1000,
            kcl=max(kcl),energy_relative=max(balance),branches=n.n_br,**cross)
        if sealed:
            baseline=sealed["terminal"]["loops"]["transient"]["coupling"]["shared_ohm"]
            out.update(sealed_uohm=baseline*1e6,replay_error_uohm=(fw-baseline)*1e6)
            assert math.isclose(fw,baseline,rel_tol=1e-10,abs_tol=1e-16)
            assert math.isclose(loss[0],sealed['terminal']['dc']['loss_W'],rel_tol=1e-10)
    out.update(peak_KiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,wall_s=time.perf_counter()-start)
    return out

if __name__=="__main__":
    a=argparse.ArgumentParser()
    a.add_argument("out",type=Path)
    a.add_argument("pitches",type=float,nargs="+")
    a.add_argument("--grid",type=int,default=1)
    a.add_argument('--full',action="store_true")
    a.add_argument("--barrels",type=Path)
    args=a.parse_args()
    if args.barrels and args.barrels.exists():raise FileExistsError(args.barrels)
    root=Path(os.environ["E"])
    PLAN=g.pin(Path(os.environ["G"])/"plan")
    sources={arm:material(root,arm) for arm in ARMS}
    fields='arm pitch_mm phase_x phase_y status mesh_sha board_sha config_sha dc_loss_W signed_uohm reverse_uohm energy_uohm drive_mohm receiver_mohm front_uohm back_uohm via_uohm other_uohm kcl energy_relative branches sealed_uohm replay_error_uohm peak_KiB wall_s'.split()
    with args.out.open('x') as stream:
        writer=csv.DictWriter(stream,fieldnames=fields)
        writer.writeheader()
        for p in args.pitches:
            for j in range(args.grid):
                for k in range(args.grid):
                    for arm in ARMS:
                        result=observe(sources[arm],arm,p,j/args.grid,k/args.grid)
                        import gc,ctypes
                        gc.collect();ctypes.CDLL(None).malloc_trim(0)
                        writer.writerow(result);stream.flush()
                        print(arm,p,j,k,result['status'],result.get('signed_uohm'),result.get('peak_KiB'),flush=True)
