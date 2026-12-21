# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Independent schematic and pad checks. No imports from the BOM or routing generators."""
from board15 import load
from catalog13 import require

# Net order in manufacturer top views, followed by EP. x, pitch and EP dimensions.
U = {
 'LTC3409EDD#PBF':('FB GND VIN VIN GND SW VIN GND GND',1.475,.65,1.65,2.38),
 'LTC3549EDCB#TRPBF':('VIN GND SW GND VIN FB GND',1.425,.5,1.65,1.35),
 'LT8302ES8E#PBF':('VIN INT VIN PGND DRAIN RFB RREF TC PGND',2.6015,1.27,2.26,2.99),
 'LM25183NGUR':('DRAIN RFB VIN VIN INT TC RREF PGND PGND',1.9,.8,1.98,3.)}
U['LTC3409AEDD#PBF'] = U['LTC3409EDD#PBF']
U['LM25184NGUR'] = U['LM25183NGUR']
for suffix in ('','-1'):
    U['LT8304ES8E'+suffix+'#PBF'] = U['LT8302ES8E#PBF']
RATIO = {'ZA9670-BED':4,'ZA9671-BED':3,'ZA9672-BED':1,
         'YA8779-BLD':1/.330,'YA9034-ALD':1/.666,'YA9035-ALD':1}


def snapshot(path):
    out = {}
    for f in load(path).footprints:
        require(f.ref not in out,'duplicate component')
        pads = sorted(f.pads,key=lambda p:int(p.number))
        require([int(p.number) for p in pads]==list(range(1,len(pads)+1)),'pin numbering')
        out[f.ref] = (f.value,[p.net for p in pads],[(p.lx,p.ly,*p.size) for p in pads])
    return out


def close(actual,expected):
    require(len(actual)==len(expected) and all(abs(x-y)<1e-5 for x,y in zip(actual,expected)),
            'incorrect land geometry')


def transformer(t,w):
    name,q = w['construction'],w['series']
    require(name in RATIO and abs(w['ratio']-RATIO[name])<1e-7,'unreviewed turns ratio')
    _,nets,pads = t
    if name.startswith('YA'):
        require(q==1 and nets==['VIN','','','DRAIN','SGND','SGND','SEC','SEC'],'EP7 polarity')
        for i,y in enumerate([-3.735,-1.245,1.245,3.735]):
            close(pads[i],(-4.05,y,1.90,1.60))
            close(pads[7-i],(4.05,y,1.90,1.60))
    else:
        require(1<=q<=3 and len(nets)==8*q,'series size')
        pri = ['VIN']+['P'+str(i) for i in range(1,q)]+['DRAIN']
        sec = ['SGND']+['S'+str(i) for i in range(1,q)]+['SEC']
        for j in range(q):
            # Both dotted pairs (1,2 and 5,6) face the start of each string.
            for i,net in enumerate((pri[j],pri[j+1],sec[j],sec[j+1])):
                require(nets[j*8+2*i:j*8+2*i+2]==[net,net],'series polarity')
            for i,y in enumerate([-3.75,-1.25,1.25,3.75]):
                cy = y+11.5*(j-(q-1)/2)
                close(pads[j*8+i],(-5.715,cy,2.03,1.27))
                close(pads[j*8+7-i],(5.715,cy,2.03,1.27))


def check(board,part,d,vo,*,final=False):
    require(part in U,'unreviewed controller')
    pins,x,pitch,ew,eh = U[part]
    u,nets,pads = board['U1']
    require(U.get(u)==U[part] and nets==pins.split(),'controller pinout')
    n = len(pads)//2
    for i in range(n):
        y = (i-(n-1)/2)*pitch
        close(pads[i][:2],(-x,y))
        close(pads[2*n-1-i][:2],(x,y))
    close(pads[-1],(0,0,ew,eh))
    values = {'U1':part}
    if 'uH' in d:
        ref = {'LTC3409EDD#PBF':.613,'LTC3409AEDD#PBF':.612,'LTC3549EDCB#TRPBF':.611}[part]
        top = round(180000*(vo/ref-1),-2)
        require(top==d['top_ohm'],'divider mismatch')
        pairs = dict(J1='VIN GND',C1='VIN GND',J2='OUT GND',C2='OUT GND',L1='SW OUT',
                     R1='OUT FB',R2='FB GND',C3='OUT FB')
        values.update(R1=str(top),R2='180k',C1='4u7',C2='10u',C3='22pF' if n==3 else '10pF',
                      L1={2.2:'LPS3015-222MRC',3.3:'LPS3015-332MRC',4.7:'LPS3015-472MRC'}[d['uH']])
    else:
        w = d['winding']
        transformer(board['T1'],w)
        name = w['construction']
        ti = part.startswith('LM')
        pairs = dict(J1='VIN PGND',C1='VIN PGND',J2='OUT SGND',C9='INT PGND',R1='DRAIN RFB',
                     R2='RREF PGND',R3='TC RREF',D1='SEC OUT',D2='VIN CLIP',D3='DRAIN CLIP')
        for i in range(2,2+d['units']):
            pairs['C'+str(i)] = 'OUT SGND'
            values['C'+str(i)] = 'C1210C107M4PACTU'
        values.update(T1=name if name.startswith('YA') else str(w['series'])+'x'+name,
            R1=f'{(vo+.4)*RATIO[name]/.0001:g}',R2='12.1k' if ti else '10k',R3='DNP',
            C9='10nF' if ti else '1uF',D2=str(d['clamp_V'])+'V clamp')
    require(set(board)==set(pairs)|({'U1','T1'} if 'winding' in d else {'U1'}),'unexpected BOM')
    for k,s in pairs.items():
        require(board[k][1]==s.split(),'application wiring '+k)
    for k,value in values.items():
        if final or k not in ('U1','T1','R1','L1','D2'):
            require(board[k][0]==value,'application value '+k)
