# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Time-integrated energy at matched process corners. Engineering priors only."""
from math import isclose,isfinite
from itertools import product

# low, central, high. Effective per stage. These are sensitivity scenarios,
# not confidence intervals or part guarantees.
PRIORS = dict(iq_mA=[.035,.5,2.],gate_nJ=[3.,12.,40.],node_pF=[30.,160.,600.],
              core_mW=[.2,4.,20.],edge_scale=[.6,1.,1.4])
AXES = dict(cycle_loss_W='worst time-average loss',cycle_high_W='upper sensitivity loss')


def check(profile,lines,rated):
    def positive(x):
        return type(x) in (int,float) and isfinite(x) and x>0
    if not isinstance(profile,list) or not profile:
        raise ValueError('profile requires weighted states')
    for x in profile:
        if (not isinstance(x,dict) or set(x)-{'vin_V','power_W','fraction','standby_A'} or
                not positive(x.get('fraction')) or not (positive(x.get('power_W')) and 'standby_A' not in x or
                type(x.get('power_W')) in (int,float) and x['power_W']==0 and positive(x.get('standby_A'))) or
                x['power_W']>rated*(1+1e-10) or 'vin_V' in x and
                (not positive(x['vin_V']) or not min(lines)<=x['vin_V']<=max(lines))):
            raise ValueError('invalid profile state or outside rated envelope')
    if not any(x['power_W']>0 for x in profile):
        raise ValueError('profile needs an active output')
    if not isclose(sum(x['fraction'] for x in profile),1.,rel_tol=1e-10):
        raise ValueError('time fractions must sum to one')
    return profile


def calibration(data,mpn,*,buck=False):
    """Optional evidence-qualified research assumptions. No catalog writes."""
    if not isinstance(data,dict):
        raise ValueError('profile_models must be keyed by controller MPN')
    if mpn not in data:
        return {}
    x = data[mpn]
    allowed = {'peak_floor_A','burst_count','wake_nJ'} if buck else {'reverse_limit_A'}
    if (not isinstance(x,dict) or not isinstance(x.get('basis'),str) or not x['basis'].strip()
            or set(x)-allowed-{'basis','loss_model'} or not isinstance(x.get('loss_model',{}),dict)):
        raise ValueError('invalid controller assumptions or missing basis')
    for key in allowed.intersection(x):
        if type(x[key]) not in (float,int) or not isfinite(x[key]) or x[key]<=0:
            raise ValueError('positive finite '+key+' required')
    if type(x.get('burst_count',1))!=int:
        raise ValueError('integer pulse count required')
    losses(0,1,1,1,1,0,x.get('loss_model'))
    return dict(profile_basis=x['basis'],**{k:v for k,v in x.items() if k!='basis'})


def losses(base,vin,fs,swing,delta,edge,model=None):
    priors = {**PRIORS,**(model or {})}
    if set(priors)!=set(PRIORS) or any(not isinstance(x,(list,tuple)) or len(x)!=3 or not all(type(t) in (float,int) and isfinite(t) and t>=0 for t in x)
            or sorted(x)!=list(x) for x in priors.values()):
        raise ValueError('expected ordered nonnegative sensitivity triples')
    def estimate(i):
        iq,drive,c,core,scale = (priors[k][i] for k in PRIORS)
        return (base+(scale-1)*edge+iq*1e-3*vin+fs*(drive*1e-9+c*1e-12*swing**2)
                + core*1e-3*(fs/500000)**1.4*abs(delta)**2.3)
    return [estimate(i) for i in range(3)]


def aggregate(profile,lines,stresses,solve):
    points = []
    out = sum(x['power_W']*x['fraction'] for x in profile)
    for v,s in product(lines if any('vin_V' not in x for x in profile) else [None],stresses):
        states = []
        for x in profile:
            vin = x.get('vin_V',v)
            row = (dict(mode='standby',min_A=0.,bounds_W=[vin*x['standby_A']]*3,frequency_Hz=0.)
                   if 'standby_A' in x else solve(vin,s,x['power_W']))
            states.append(dict(x,**row))
        low,mid,high = [sum(x['fraction']*x['bounds_W'][i] for x in states) for i in range(3)]
        if not 0<=low<=mid<=high or not isfinite(high):
            raise ValueError('invalid profile energy')
        idle,active = min(states,key=lambda x:x['power_W']),max(states,key=lambda x:x['power_W'])
        def eta(x):
            return x['power_W']/(x['power_W']+x['bounds_W'][1])
        points.append(dict(vin_V=v,stress=s,states=states,loss_W=mid,low_W=low,high_W=high,
                           output_W=out,efficiency=out/(out+mid),idle_efficiency=eta(idle),
                           active_efficiency=eta(active),idle_mode=idle['mode'],min_A=idle['min_A']))
    peak = max(x['loss_W'] for x in points)
    return dict(points=points,worst=out/(out+peak),nominal_min=min(x['efficiency'] for x in points if x['stress'] in (1,'nominal')),
                metrics=dict(cycle_loss_W=peak,cycle_high_W=max(x['high_W'] for x in points),
                             cycle_low_W=max(x['low_W'] for x in points),cycle_efficiency=out/(out+peak)))


def evaluate(m,f,rows,samples=None,*,ideal=False,direct=False):
    from broad15b import simulate
    from switch15 import operating
    from duty16aa import supports
    diode = m['kind']=='diode'
    if not diode and not supports(m):
        raise ValueError('unverified PWM mode')
    field = {k:x for k,x in f.items() if not k.startswith('capture') and k not in ('element_peak','hot')}
    table = {(r['vin'],r['stress'],r['current_A']):r for r in rows}
    aux = {} if samples is None else {(r['vin'],r['stress']):x['aux_W']
            for r,x in zip(rows,samples,strict=True) if r['current_A']==m['io']}
    def solve(v,s,p):
        i = p/m['vo']
        if isclose(i,m['io']):
            i = m['io']
        k = v,s,i
        if k not in table:
            a = dict(m,io=i,load_cases=[],lines=[v],forced_pwm_profile=not diode,diode_profile=diode,allow_skip=True)
            table[k] = operating(a,field,v,s,circuit_only=True) if ideal else simulate(
                a,field,[s],direct,retry_transition=True)[0]
        r = table[k]
        if r.get('transition_unresolved') or abs(r.get('residual_W',0))>1e-7:
            raise ValueError('unresolved profile point')
        if r['min_A'] < -min(m['limit'],m.get('reverse_limit_A',m['limit'])):
            raise ValueError('reverse limit')
        base = r['loss_W']+r.get('host_W',0)+aux.get((v,s),0)
        fs = r['frequency_Hz']
        swing = {'buck':v,'crossing':(v*v+m['vo']**2)**.5}.get(r['mode'],m['vo'])
        from light17c import stage
        return dict(mode='skip' if r.get('pulse_skipping') else r['mode'],min_A=r['min_A'],base_W=base,frequency_Hz=fs,
                    bounds_W=losses(base,v,fs,swing,r['peak_A']-r['min_A'],r['edge_W'],stage(m,v)))
    lines = sorted(set(r['vin'] for r in rows if r['current_A']==m['io']))
    return annotated(aggregate(m['profile'],lines,[1.,1.25],solve),m)


def packets(v,vo,L,fs,current,floor=.55,pulses=1):
    """Zero-current turnoff with minimum peak, charge balance and burst spacing."""
    if not (all(isfinite(t) for t in (v,vo,L,fs,current,floor)) and v>vo>0 and
            min(L,fs,current,floor)>0 and type(pulses)==int and pulses>0):
        raise ValueError('invalid pulse settings')
    slope = L*(1/(v-vo)+1/vo)
    delta = 1/(fs*slope)
    if current>=delta/2:
        return dict(mode='CCM',frequency_Hz=fs,min_A=current-delta/2,peak_A=current+delta/2,
                    rms2=current**2+delta**2/12,group_Hz=fs)
    peak = max(floor,(2*current*delta)**.5)
    rate = 2*current/(slope*peak**2)
    mode = 'DCM' if isclose(rate,fs) else 'burst' if pulses>1 else 'skip'
    return dict(mode=mode,frequency_Hz=rate,min_A=0.,peak_A=peak,rms2=2*current*peak/3,
                group_Hz=rate/pulses,quiet_s=max(0.,pulses*(1/rate-peak*slope)))


def buck(model,rows):
    app = model['app']
    vo = app['command_V']
    rated = app['problem']['rated_A']
    coil = app['parts']['L1']
    channel = app['controller']['channels_mohm']
    table = {(r['vin'],r['card']):r for _,r in rows if isclose(r['current_A'],rated)}
    def state(v,s,p):
        row = table[v,s]
        fs = row['frequency_Hz']
        if isclose(p,vo*rated):
            # Rated M11 already includes drive, bias, core and commutation.
            # Apply only the sensitivity offsets around its central value.
            base = row['loss_W']
            z = losses(base,v,fs,v,row['ripple_A'],0.,model.get('loss_model'))
            return dict(mode='CCM',frequency_Hz=fs,min_A=rated-row['ripple_A']/2,
                        bounds_W=[max(0.,base+t-z[1]) for t in z])
        from light17c import adjust
        x,model_losses = adjust(model,v,vo,coil['H'],fs,p/vo)
        duty = vo/v
        path = row['copper_W']/(rated**2+row['ripple_A']**2/12)
        ohm = path+coil['dcr_ohm']+.001*(channel[0]*duty+channel[1]*(1-duty))
        edge = .5*v*x['peak_A']*5e-9*x['frequency_Hz']
        base = ohm*x['rms2']+edge+vo**2/(app['cases'][0].upper_ohm+app['cases'][0].lower_ohm)
        if x['mode']=='burst':
            base += x['group_Hz']*model.get('wake_nJ',0)*1e-9
        return dict(x,bounds_W=losses(base,v,x['frequency_Hz'],v,x['peak_A']-x['min_A'],edge,model_losses))
    result = aggregate(model['profile'],sorted({v for v,s in table}),sorted({s for v,s in table}),state)
    return annotated(result,model)


def annotated(result,m):
    if m.get('light_load')=='M17c':
        result['light_load'] = 'M17c'
    if 'profile_basis' in m:
        result['inputs'] = {k:m[k] for k in ('profile_basis','loss_model','reverse_limit_A',
                            'peak_floor_A','burst_count','wake_nJ') if k in m}
    return result


def describe(duty):
    point = min(duty['points'],key=lambda x:x['efficiency'])
    return dict(worst_point=point,light_load=duty.get('light_load','M17b'),default_priors=PRIORS,overrides=duty.get('inputs',{}),uncertainty='Sensitivity scenarios, not a statistical bound',
                assumptions=['Steady states, transition energy excluded',
                             'Cycle efficiency uses total energy. Thermal, noise, control and ripple axes use the original envelope.',
                             'Buck partial loads use nominal triangular pulses and rated copper scaling.',
                             'Forced PWM uses the forward current limit as a reverse screening proxy unless overridden.',
                             'No hardware calibration or qualification.'])
