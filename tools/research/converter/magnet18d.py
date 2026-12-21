# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Coilcraft document 1628. Pin-resolved series windings on both sides."""
import numpy as np
from assembly18c import ports,reduce_bank,extract,require
from fly18d import LT,TI,parts_for,population
from bank18b import tuning
from flyback18 import point
from collections import Counter

# L open (uH), leakage max (uH), primary and secondary max DCR, ratio
ZA = {'ZA9672-BED':(7,.10,.035,.048,1),'ZA9671-BED':(9,.25,.047,.0145,3),
      'ZA9670-BED':(9,.40,.047,.011,4)}


def winding(name,q,core):
    l,lk,rp,rs,n = ZA[name]
    return dict(construction=name,ratio=n,series=q,L_H=q*(l-lk)*1e-6,leak_H=q*lk*1e-6,
                C_F=q*22e-12,rp=q*rp,rs=q*rs,flux_T_A=core['B_limit_T']/5.,isat_A=5.)


def variants(cfg,group,q):
    jobs,choices,rejected = {},{},Counter()
    s = cfg['job']['request']
    vo = s['vout_V']
    for part in group:
        j = jobs[part] = population(cfg,part)
        m = j['model']
        core = m['core']
        m['core'] = dict(core,loss_W_at_100kHz_100mT=q*core['loss_W_at_100kHz_100mT'])
        for name in ZA:
            w = winding(name,q,core)
            for z in m['clamps_V']:
                d = dict(winding=w,clock_Hz=m['clock_kHz'][0]*1000,clamp_V=z,cap=m['capacitors'])
                try:
                    require(z>w['ratio']*(vo+.4),'clamp below reflected voltage')
                    for v in [*s['vin_V'],sum(s['vin_V'])/2]:
                        for a in s['profile']:
                            r = point(m,d,v,vo,a['power_W'])
                            require(r['frequency_Hz']<=300000,'magnetic frequency')
                            require(r['peak_A']<=limit(part),'minimum current limit')
                except ValueError as e:
                    rejected[part+' '+str(e)] += 1
                    continue
                for n in (2,3,4):
                    cap = dict(m['capacitors'],output_uF=n*100*(.35 if vo>8 else .65),output_esr_ohm=.008/n)
                    case = dict(d,cap=cap,units=n)
                    try:
                        case['control'] = tuning(j,case)
                    except ValueError as e:
                        rejected[part+' '+str(e)] += 1
                        continue
                    tag = f'{part}:{name}/{n}:{z}'
                    choices[tag] = dict(part=part,design=case)
    return dict(jobs=jobs,choices=choices,rejected=rejected)


def limit(part):
    from supply18c import card
    return card(part)['params']['current_limit_A'].get('min',3.6)


def pattern(q):
    lands,pins = [],{}
    for j in range(q):
        primary = ['VIN' if not j else f'P{j}','DRAIN' if j==q-1 else f'P{j+1}']
        secondary = ['SGND' if not j else f'S{j}','SEC' if j==q-1 else f'S{j+1}']
        for i in range(8):
            k = i+1+j*8
            x = -5.715 if i<4 else 5.715
            y = 11.5*(j-(q-1)/2)+2.5*((i if i<4 else 7-i)-1.5)
            lands.append([k,x,y,2.03,1.27])
            pins[str(k)] = (primary+secondary)[i//2]
    return lands,pins


def validate_windings(p):
    t = p['T1']
    q = len(t['lands'])//8
    require(1<=q<=3 and t['package']==f'EPQ7x{q}','unqualified transformer')
    lands,pins = pattern(q)
    require(t['lands']==lands and t['pins']==pins,'winding or polarity mismatch')


def parts(d,vo,part):
    p = parts_for(d,vo,part)
    w = d['winding']
    q = w['series']
    lands,pins = pattern(q)
    p['T1'] = dict(package=f'EPQ7x{q}',value=f"{q}x"+w['construction'],body=[13.6,11.5*q],
                   lands=lands,pins=pins)
    p['R1']['value'] = f"{10000*w['ratio']*(vo+.4):g}"
    validate_windings(p)
    return p


def drives(n,ti,q,side):
    # 1/2 and 5/6 are the dotted ends. Primary starts at VIN and
    # secondary starts at return. Both series strings carry full current.
    def pin(j,k):
        return 'T1.'+str(j*8+k+side)
    remap = {'T1.1':pin(0,1),'T1.2':pin(q-1,3),'T1.3':pin(q-1,7),'T1.4':pin(0,5),
             'U1.5':'U1.1' if ti else 'U1.5'}
    groups = [[tuple(remap.get(t,t) for t in edge) for edge in group] for group in ports(n)]
    for j in range(q-1):
        for i in (0,1):
            groups[i].append((pin(j,3),pin(j+1,1)))
        groups[2].append((pin(j,7),pin(j+1,5)))
    return groups


def field(path,model,n,ti,q,direct):
    contacts = dict(model['contact_K_W'])
    contacts.pop('U2')
    for i in range(3,n+2):
        contacts[f'C{i}'] = contacts['C2']
    a,b = [drives(n,ti,q,i) for i in (0,1)]
    f = extract(path,dict(kind='flyback'),direct,1.6,port_drives=a+[b[0],b[2]],thermal_contacts=contacts)
    # b[1] - a[1] equals b[0] - a[0]. Keeping both makes the
    # resistance and inductance matrices singular before projection.
    shift = np.eye(len(a)+2,len(a))
    shift[0,:2] -= .5
    shift[-2,:2] = .5
    shift[2,2] = shift[-1,2] = .5
    return reduce_bank(dict(f,R=shift.T@f['R']@shift,L=shift.T@f['L']@shift,
                            heat=shift.T@f['heat']@shift),n,direct)
