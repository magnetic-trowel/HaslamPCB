# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Steady electrothermal buck evaluation on one fabricated geometry."""
from dataclasses import dataclass,replace
from time import perf_counter
import numpy as np
from prism import extrude
from thermal46 import prism_sources
from diffusion import cycle_field,reduce
from real8c import simulate,Corner,Compensation,IO,REFS,margins
from verify8c import HIGH,LOW
from catalog9b import build
from clock11 import options


@dataclass(frozen=True)
class PartCase:
    label: str
    corner: Corner
    clock: float             # fraction across the oscillator window
    switch: float             # internal switch multiplier. Discrete uses corner.rds
    esr: float
    mismatch: int = 0        # paired opposite tolerance, starting polarity
    comp: int = 0            # sign of R4 and opposite C10 changes

    def __post_init__(self):
        if (not np.isfinite([self.clock,self.switch,self.esr]).all() or not 0<=self.clock<=1 or
                min(self.switch,self.esr)<=0 or self.comp not in (-1,0,1) or self.mismatch not in (-1,0,1)):
            raise ValueError('invalid component case')

    def parts(self,d):
        if d.choke!='562' or d.clock!=500:
            raise ValueError('study requires 5.6 uH and 500 kHz nominal')
        c = self.corner
        fs = 400e3+200e3*self.clock
        c = replace(c,fs=fs,nominal_uH=5.6,dcr=c.dcr*(.0347/.0315 if c.dcr==HIGH.dcr else .0315/.0285))
        scales = {}
        if self.mismatch:
            if c.c_in!=1 or c.c_out!=1:
                raise ValueError('do not stack mismatch on common C limits')
            for bank,delta in [(d.bank[:d.inputs],.1),(d.bank[d.inputs:],.2)]:
                scales.update({k:1+delta*self.mismatch*(-1)**i for i,k in enumerate(bank)})
        return c,scales,(450e3+100e3*self.clock if d.integrated else None)

    def network(self,d):
        if d.integrated:
            return Compensation(divider_scale=d.scale)
        return Compensation(divider_scale=d.scale,series_R=d.series*(1+.01*self.comp),
                            shunt_C=d.shunt*1e-12*(1-.05*self.comp))


CARDS = (PartCase('nominal',Corner(),.5,1,1),
         PartCase('slow',HIGH,0,1.15,1.2,comp=1),
         PartCase('fast',HIGH,1,1.15,1.2,comp=-1),
         PartCase('low',LOW,1,.85,.8,comp=1),
         PartCase('mixed+',replace(HIGH,c_in=1.,c_out=1.),.75,1.15,1.2,1,-1),
         PartCase('mixed-',replace(LOW,c_in=1.,c_out=1.),.25,.85,.8,-1,1))


class Hot:
    """Uniform copper temperature. Z for scalar rho change a equals a Z(f/a)."""
    def __init__(self,sources,scale):
        self.s = sources
        self.a = scale

    def impedance(self,f):
        return self.a*self.s.model.impedance(f/self.a)

    def joule(self,f,i,dc):
        m = self.s.model
        x = 2j*np.pi*f[:,None]*m.tau/self.a
        ac = np.column_stack((i,(i @ m.g.T)*(x/(1+x))))
        moment = (ac.conj().T @ ac).real
        moment[:len(dc),:len(dc)] += np.outer(dc,dc)
        return self.s.watts(moment)*self.a


class Coupled:
    def __init__(self,domain,thermal,d,assembly,reference=False,order=None,*,sources=None,hot_model=Hot,application=None):
        self.d,self.domain,self.thermal,self.reference = d,domain,thermal,reference
        self.hot_model = hot_model
        self.sources = sources if sources is not None else prism_sources(
            assembly,order or (8 if reference else 4),solver=reduce if reference else cycle_field)
        refs = REFS+d.bank[d.inputs+2:]
        self.size = len(refs)+3
        self.idx = np.array([0,*[2+refs.index(k) for k in d.bank],self.size-1])
        self.parts = application['parts'] if application else build(d)
        self.application = application
        self.controller = application['controller'] if application else None
        self.names = list(domain.contacts)
        self.names_all = list(dict.fromkeys([*self.names,*refs]))
        self.R,self.L = [np.zeros((self.size,self.size)) for _ in range(2)]
        self.R[np.ix_(self.idx,self.idx)] = self.sources.model.R
        self.L[np.ix_(self.idx,self.idx)] = self.sources.model.L

    def point(self,card,vin,ambient=25.,n=128,*,probe=None,initial=None,acceleration=None,operating=None):
        d,p = self.d,self.parts
        c,scales,integrated = card.parts(self.application['basis'] if operating else d)
        current = IO if operating is None else operating.current_A
        if operating is not None:
            if not d.integrated:
                c = replace(c,qrr=min(8.2e-9,c.qrr*current/IO))
            if integrated:
                spec = self.application['magnet']
                c = replace(c,nominal_uH=spec['nominal_uH'],dcr=spec['dcr_mohm'][0]*.001*
                            (c.dcr/.0315))
                low,mid,high = self.controller['clock_kHz']
                integrated = 1000*np.interp(card.clock,[0,.5,1],[low,mid,high])
        fs = integrated or c.fs
        profile = self.controller
        if profile:
            lo,_,hi = profile['clock_kHz']
            if not lo*1000<=fs<=hi*1000:
                raise ValueError('oscillator outside reviewed range')
        if operating is not None:
            # Keep every harmonic inside the extracted quasistatic model.
            n = min(n,int(self.sources.model.band/fs))
        f = np.arange(1,n+1)*fs
        state = np.full(len(self.names)+1,float(ambient))
        if initial is not None:
            if np.shape(initial)!=state.shape or not np.isfinite(initial).all():
                raise ValueError('invalid temperature seed')
            state = np.asarray(initial,float)
        capture = probe
        feedback = (self.application or {}).get('kelvin')
        duty = operating.output_V/vin if feedback is not None else None
        for iteration in range(40):
            count = n if acceleration is None else acceleration.harmonics(n,fs,iteration)
            temps = dict.fromkeys(self.names_all,ambient)
            temps.update(zip(self.names,state[:-1]))
            if not d.integrated:
                temps['U1'] = (temps['Q1']+temps['Q2'])/2
            a = 1+.00393*(state[-1]-20)
            hot = self.hot_model(self.sources,a)
            r = dict(vin=vin,temperature_C=temps,R_ohm=self.R*a,L_H=self.L,
                     routing=(self.idx,hot),cap_scale=scales,esr_scale=card.esr,switch_scale=card.switch,controller=profile,operating=operating)
            probe = {}
            if feedback is not None:
                sensed = feedback(operating,duty,a)
                r['operating'] = replace(operating,output_V=sensed)
            if not d.integrated:
                r['sense_tau_s'] = p['R10']['ohm']*p['C15']['F']
            v = simulate(r,c,count,self.reference,probe,card.network(d),population=d.bank,integrated_hz=integrated)
            if feedback is not None:
                duty = v['duty']
                sense_error = abs(feedback(operating,duty,a)-sensed)
            dc = np.zeros(len(self.idx))
            dc[0],dc[-1] = current*v['duty'],current
            watts = hot.joule(f[:count],probe['amps'][:,self.idx],dc)
            w = v['watts']
            if abs(watts.sum()-w['copper'])>1e-9:
                raise ArithmeticError('electrical heat imbalance')
            w['overlap'] = .5*self.domain.switch_F*vin**2*fs
            w['auxiliary'] = vin**2/(p['R7']['ohm']+p['R8']['ohm'])
            heat = {k:probe['cap_watts'][k] for k in d.bank}
            heat['L1'] = w['core']+w['winding_ac']+w['winding_dc']
            heat['U1'] = w['gate']+w['bias']+w['auxiliary']+w['divider']
            switching = w['transition']+w['commutation']+w['overlap']
            if d.integrated:
                heat['U1'] += w['conduction']+switching+w['diode']
            else:
                heat['Q1'] = w['conduction']*v['duty']+switching
                heat['Q2'] = w['conduction']*(1-v['duty'])+w['diode']
            cells = (self.thermal.transfer @ watts).reshape(self.thermal.shape)
            board,junction = self.thermal.solve_j(cells,np.array([heat[k] for k in self.names]))
            loss = sum(w.values())
            balance = abs(loss-self.thermal.h*(board.sum(0) @ self.thermal.p2))
            if balance>1e-7:
                raise ArithmeticError('thermal imbalance')
            cu = (cells*board).sum()/watts.sum()
            target = np.r_[junction,cu]+ambient
            residual = max(abs(target-state))
            state = target if acceleration is None else acceleration.step(state,target,count==n)
            if count==n and residual<(1e-8 if self.reference else 1e-5) and (feedback is None or sense_error<1e-10):
                state = target
                break
        else:
            raise ArithmeticError('electrothermal iteration failed')
        if capture is not None:
            capture.update(state=state,board=board,watts=watts,parts=np.array([heat[k] for k in self.names]))
        if d.integrated:
            high,low = (profile['high_min_A'],profile['low_min_A']) if profile else (4.2,2.9)
            margin = min(high-v['peak_A'],low-v['peak_A']+v['ripple_A'])
        else:
            margin = (.99*p['R11']['ohm']*9.5e-6-.005)/(c.dcr*(1+.00393*(temps['L1']-25)))-v['sensed_peak_A']
        reasons = []
        if margin<=0:
            reasons.append('current trip')
        if d.integrated:
            min_cap = profile.get('min_effective_uF') if profile else 15
            min_ripple = profile.get('min_nominal_ripple_A') if profile else .3
            if min_cap is not None and v['cout_F']<min_cap*1e-6:
                reasons.append('effective C')
            if min_ripple is not None and card.label=='nominal' and v['ripple_A']<min_ripple:
                reasons.append('minimum current ripple')
            on,off = profile['pulse_ns'] if profile else (70,140)
            if v['duty']/fs<on*1e-9 or (1-v['duty'])/fs<off*1e-9:
                reasons.append('pulse width')
        detail = {}
        if operating is not None:
            detail = dict(harmonics=n,output_V=operating.output_V,current_A=current,frequency_Hz=fs,
                          duty=v['duty'],effective_C_F=v['cout_F'],
                          efficiency=operating.output_V*current/(operating.output_V*current+loss))
        if feedback is not None:
            detail.update(output_V=sensed,efficiency=sensed*current/(sensed*current+loss),
                          sense_residual_V=sense_error,reference_shift_V=sensed-operating.output_V)
        if not d.integrated:
            detail.update(sensed_peak_A=v['sensed_peak_A'],sense_dcr_ohm=v['sense_dcr_ohm'])
        return dict(**detail,loss_W=loss,ripple_V=v['ripple_V'],peak_A=v['peak_A'],headroom_A=margin,
                    ripple_A=v['ripple_A'],
                    max_C=ambient+max(board.max(),junction.max()),copper_W=w['copper'],
                    cu_C=state[-1],balance_W=balance,residual_K=residual,iterations=iteration+1,
                    reasons=reasons,loop_args=probe['loop_args'],hotspot=self.names[np.argmax(junction)]
                    if junction.max()>=board.max() else 'board')


def sweep(solver,cards=CARDS,ambient=25.):
    choices = options(solver.d)
    points = []
    for card in cards:
        for vin in (11,13,15):
            point = solver.point(card,vin,ambient)
            args = point.pop('loop_args')
            loops = {}
            if not solver.d.integrated:
                for q in choices:
                    loops[q.key] = margins(*args,card.network(q))
            points.append(dict(point,loops=loops,vin=vin,card=card.label))
    return points


def compare(domain,model,d,process,mode,cards=CARDS,*,ambient=25.):
    if mode not in ('fast','direct','pair') or not cards or len({c.label for c in cards})!=len(cards):
        raise ValueError('invalid sweep')
    start = perf_counter()
    assembly = extrude(domain.mesh,domain.drives,1,band=78e6,eps_r=process.er,grant=4<<30,assembly=True)
    result = dict(common=perf_counter()-start,switch_F=domain.switch_F,faces=len(domain.mesh.xyz))
    for ref in ([False,True] if mode=='pair' else [mode=='direct']):
        start = perf_counter()
        if ref:
            from thermal86 import Native
            model = Native(domain,model.tri,True,h=model.h)
        solver = Coupled(domain,model,d,assembly,ref)
        setup = perf_counter()-start
        points = sweep(solver,cards,ambient)
        result['direct' if ref else 'fast'] = dict(seconds=perf_counter()-start,setup=setup,points=points)
    return result
