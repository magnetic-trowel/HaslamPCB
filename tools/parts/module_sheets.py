# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Declared sheets of complete DC-DC and AC-DC power modules for partgen_module.py."""
import re

SHEETS = {}
END = r'(?![A-Z\d]|[-/][A-MO-Z])'      # partgen_module.END
NON_ISOLATED = 'The sheet states no isolation: input and output share the ground pin.'
PINS3 = {'1':'VIN','2':'GND','3':'VOUT'}
AC = 'AC input'


def row(key,page,values,factor,place,cond,proof):
    """One line of a sheet; `values` is min/typ/max as printed, a number without a slash is refused."""
    return f'\n{key} | {page} | {values} | {factor} | {place} | {cond} | {proof}'


def typ(value):
    """A number of the typical (or nominal) column; one that already names its columns stays."""
    return value if '/' in str(value) else f'/{value}/'


def vin(page,lo,hi,proof,place='Models'):
    return row('vin_min_V',page,f'{lo}//',1,place,'input voltage range',proof)+row('vin_max_V',page,f'//{hi}',1,place,'input voltage range',proof)


def ambient(page,limit,proof,place,cond='operating ambient range from -40 C, with derating'):
    return row('ambient_max_C',page,f'//{limit}',1,place,cond,proof)


def case(page,limit,proof,place):
    return row('case_max_C',page,f'//{limit}',1,place,'largest case temperature',proof)


# --- RECOM -------------------------------------------------------------------------------------------------------------------------
BASIC = 'Basic Characteristics'
RECOM_ROW = '{mpn} {vl} - {vh} {vo} {a} {effl} {effh}'
NO_CLOAD = 'The sheet states no largest capacitive load.'
RUN = '-40°C to +85°C'


def recom(name,rev,series,volts,summary,table,rows,size,body,suffix='',own=None,gaps=None,**more):
    """A series of RECOM; `volts` as in the part numbers, `suffix` what follows, `own` rows by output voltage."""
    code,match = f'R-({series.split("-")[1]})(.*?)(?:[.]0)?({re.escape(suffix)})',r'(?i)R-?{0}{1}(\.0)?{2}L?(?![A-Z\d])'      # boards write R-78E5.0-0.5, R-78E5-0.5 and R78E5.0-0.5
    SHEETS[name] = dict(maker='RECOM',docs=[(name,rev)],series=f'RECOM {series}',summary=summary,table=table,rows=rows,code=code,match=match,
        parts={f'{series.removesuffix(suffix)}{v}{suffix}':(own(v) if own else '') for v in volts},
        package=(f'SIP3 {"x".join(f"{x:g}" for x in size)}mm',size,PINS3,*body),gaps={'isolation_kV':NON_ISOLATED,**(gaps or {})},**more)


def clock(page,values,cond='',proof=None,place=BASIC):
    v = [x for x in values.split('/') if x]
    return row('clock_kHz',page,values,1,place,'internal operating frequency'+(', '+cond if cond else ''),proof or 'Internal Operating Frequency '+' '.join(f'{x}kHz' for x in v))


def ripple(page,typ,mx,cond,proof):
    return row('ripple_mV',page,f'/{typ}/{mx}',1,BASIC,'peak to peak, 20 MHz bandwidth, '+cond,proof)


def small(v,limit):
    return float(v)<=limit


recom('r78e05','REV.: 9/2025','R-78E-0.5',('3.3','5.0','9.0','12','15'),'non-isolated step-down module, 0.5 A, pins of a 78xx',[(1,'Selection Guide',RECOM_ROW+' {cout}')],
    row('quiescent_uA',1,'/1.5/',1e3,BASIC,'no load','Quiescent Current 1.5mA')+clock(1,'/570/')+ambient(2,85,'natural convection and with derating (see graph) '+RUN,'Environmental')+
    case(2,100,'Maximum Case Temperature 100°C','Environmental'),[11.6,8.5,10.4],(3,'Dimension and Physical Characteristics','Package Dimension (LxWxH) 11.6 x 8.5 x 10.4mm'),'-0.5',
    lambda v:ripple(1,*(('50','','24 V input','3.3, 5, 9Vout 50mVp-p') if small(v,9) else ('70','','24 V input','12, 15Vout 70mVp-p'))))
recom('r78e10','REV.: 9/2024','R-78E-1.0',('3.3','5.0'),'non-isolated step-down module, 1 A, pins of a 78xx',[(1,'Selection Guide',RECOM_ROW+' {cout}')],
    row('quiescent_uA',1,'/1.5/',1e3,BASIC,'no load','Quiescent Current 1.5mA')+clock(1,'/330/','',"3.3 & 5Vout 330kHz")+ripple(1,'','120','24 V input','20MHz BW 120mVp-p')+
    ambient(3,85,'natural convection and with derating (see graph) '+RUN,'Environmental'),[11.6,8.5,10.4],(4,'Dimension and Physical Characteristics','Package Dimension (LxWxH) 11.6 x 8.5 x 10.4mm'),'-1.0')
recom('r78c10','REV.: 3/2019','R-78C-1.0',('1.8','3.3','5.0','9.0','12','15'),'non-isolated step-down module, 1 A, 42 V input, pins of a 78xx',[(1,'Selection Guide',RECOM_ROW)],
    row('quiescent_uA',1,'/1/',1e3,BASIC,'no load','Quiescent Current 1mA')+clock(1,'280/350/420')+ripple(1,'75','120','24 V input, least load','Vin= 24VDC Vout=1.8-15 75mVp-p 120mVp-p')+
    row('cout_max_uF',1,'//470',1,BASIC,'normal start-up time, no external components','with normal start-up time, no external components 470uF')+
    ambient(2,85,'with derating (see graph) '+RUN,'Environmental')+case(2,100,'Max. Case Temperature +100°C','Environmental'),
    [11.6,8.5,10.4],(3,'Dimension and Physical Characteristics','Package Dimension (LxWxH) 11.6 x 8.5 x 10.4mm'),'-1.0')
recom('r78b20','REV.: 5/2021','R-78B-2.0',('1.2','1.8','2.5','3.3','5.0','9.0','12','15'),'non-isolated step-down module, 2 A, 32 V input, pins of a 78xx',
    [(1,'Selection Guide','{mpn} {vl} - {vh} {vo} {ma} {effl} {effh} {cout}')],
    row('quiescent_uA',2,'/2/',1e3,BASIC,'no load, 24 V input','Quiescent Current nom. Vin= 24VDC 2mA')+clock(2,'/460/','24 V input','Internal Operating Frequency nom. Vin= 24VDC 460kHz')+
    ambient(3,70,'without derating (see graph) -40°C to +70°C','Environmental','operating ambient range from -40 C, without derating')+case(3,105,'Maximum Case Temperature +105°C','Environmental'),
    [11.5,8.5,17.5],(5,'Dimension Drawing','11.5 8.5 && 17.5'),'-2.0',
    lambda v:ripple(2,*(('50','','full load','Vout ≤3.3VDC 50mVp-p') if small(v,3.3) else ('75','','full load','Vout ≥5VDC 75mVp-p'))))
recom('r78b10','REV.: 4/2019','R-78B-1.0',('1.5','1.8','2.5','3.3','5.0','6.5','9.0','12','15'),'non-isolated step-down module, 1 A, pins of a 78xx',
    [(1,'Selection Guide','{mpn} (1) {vl} - {vh} {vo} {a} {effl} {effh}')],
    row('quiescent_uA',1,'/5/7',1e3,BASIC,'no load, 24 V input','Quiescent Current nom. Vin= 24VDC 5mA 7mA')+clock(1,'280/330/380','24 V input','Internal Operating Frequency nom. Vin= 24VDC 280kHz 330kHz 380kHz')+
    row('cout_max_uF',1,'//470',1,BASIC,'1 s start, no external components','1 second start up, no external components 470uF')+
    ambient(3,85,'with derating (see graph) '+RUN,'Environmental')+case(3,100,'Maximum Case Temperature +100°C','Environmental'),
    [11.5,8.5,17.5],(5,'Dimension and Physical Characteristics','Package Dimension (LxWxH) 11.5 x 8.5 x 17.5mm'),'-1.0',
    lambda v:ripple(1,*(('15','20','10 to 100 % load','1.5Vout to 6.5Vout 15mVp-p 20mVp-p') if small(v,6.5) else ('25','35','10 to 100 % load','9Vout to 15Vout 25mVp-p 35mVp-p'))))
SHEETS['r7805'] = dict(maker='RECOM',docs=[('r7805','REV.: 6/2023')],series='RECOM R-78-0.5',summary='non-isolated step-down module, 0.5 A, pins of a 78xx',
    table=[(1,'Selection Guide','{mpn} {vl}{any} - {vh} {vo} {a} {effl} {effh}')],
    rows=row('quiescent_uA',2,'/5/7',1e3,BASIC,'no load, 24 V input','Quiescent Current nom. Vin= 24VDC 5mA 7mA')+clock(2,'280/330/380')+
         row('cout_max_uF',2,'//220',1,BASIC,'1 s start, no external components','1 second start up, no external components 220uF')+
         ambient(4,85,'with derating (see graph) '+RUN,'Environmental')+case(4,100,'Maximum Case Temperature +100°C','Environmental'),
    parts={f'R-78{v}-0.5':ripple(2,'20','30','no output capacitor','1.5 - 6.5VDC 20mVp-p 30mVp-p') if small(v,6.5) else ripple(2,'30','40','no output capacitor','9 - 15.5VDC 30mVp-p 40mVp-p')
           for v in ('1.8','2.5','3.3','5.0','6.5','9.0','12','15')},
    package=('SIP3 11.5x7.55x10.2mm',[11.5,7.55,10.2],PINS3,5,'Dimension and Physical Characteristics','Package Dimension (LxWxH) 11.5 x 7.55 x 10.2mm'),gaps={'isolation_kV':NON_ISOLATED})
K_ROW = '{mpn} {vl}-{vh} {vo} {ma} {effl} {effh}'
K_IQ = row('quiescent_uA',2,'//1',1e3,BASIC,'no load','Quiescent Current 1mA')
RK05 = lambda v:('1.5','30') if small(v,1.8) else ('2.5','60') if small(v,3.3) else ('5','85') if small(v,6.5) else ('9','100')
recom('r78k05','Rev. 5-2025','R-78K-0.5',('1.8','3.3','5.0','6.5','9.0','12','15'),'non-isolated step-down module, 0.5 A, pins of a 78xx',[(1,'Selection Guide',K_ROW)],
    K_IQ+clock(2,'600/700/800')+ambient(6,90,'refer to “Derating Graph” -40°C to +90°C','Environmental')+case(6,115,'Maximum Case Temperature +115°C','Environmental'),
    [11.5,7.55,10.2],(8,'Dimension and Physical Characteristics','11.5 x 7.55 x 10.2mm'),'-0.5',
    lambda v:(lambda f,r:ripple(2,r,'','full load',{'30':'R-78K1.5-0.5 - R-78K1.8-0.5 30mVp-p','60':'R-78K2.5-0.5 - R-78K3.3-0.5 60mVp-p',
              '85':'R-78K5-0.5 - R-78K6.5-0.5 85mVp-p','100':'R-78K9-0.5 - R-78K15-0.5 100mVp-p'}[r]))(*RK05(v)),{'cout_max_uF':NO_CLOAD})
recom('r78k10','Rev. 6-2025','R-78K-1.0',('1.8','2.5','3.3','5.0','9.0','12','15'),'non-isolated step-down module, 1 A, pins of a 78xx',[(1,'Selection Guide',K_ROW)],
    K_IQ+clock(2,'/400/')+ambient(5,100,'refer to „Derating Graph“ -40°C to +100°C','Environmental')+case(5,110,'Maximum Case Temperature +110°C','Environmental'),
    [11.5,7.55,10.2],(1,'Dimensions','11.5 x 7.55 x 10.2mm'),'-1.0',
    lambda v:ripple(2,*(('50','','full load','R-78K1.8-1.0 - R-78K5.0-1.0 50mVp-p') if small(v,5) else
                        ({'9.0':'60','12':'75','15':'100'}[v],'','full load',f'R-78K{v}-1.0 {({"9.0":"60","12":"75","15":"100"})[v]}mVp-p'))),{'cout_max_uF':NO_CLOAD})
recom('r78k20','Rev. 2-2026','R-78K-2.0',('1.8','2.5','3.3','5.0','9.0','12','15'),'non-isolated step-down module, 2 A, pins of a 78xx',
    [(1,'Selection Guide','{mpn} (1) {vl} - {vh} {vo} {ma} {effl} {effh}')],
    K_IQ+clock(2,'/400/')+ambient(5,100,'refer to „Derating Graph“ -40°C to +100°C','Environmental')+case(5,110,'+110°C','Environmental'),
    [11.5,8.5,17.5],(1,'Dimensions','11.5 x 8.5 x 17.5mm'),'-2.0',
    lambda v:ripple(2,*(('100','120','full load','others 100mVp-p 120mVp-p') if small(v,9) else ('170','200','full load','R-78K12-2.0 170mVp-p 200mVp-p') if v=='12' else
                        ('200','250','full load','R-78K15-2.0 200mVp-p 250mVp-p'))),{'cout_max_uF':NO_CLOAD})
recom('r78hb05','REV.: 5/2019','R-78HB-0.5',('3.3','5.0','6.5','9.0','12','15'),'non-isolated step-down module, 0.5 A, 72 V input, pins of a 78xx',[(1,'Selection Guide',RECOM_ROW)],
    row('quiescent_uA',1,'/1/5',1e3,BASIC,'no load, 48 V input','Quiescent Current nom. Vin= 48VDC 1mA 5mA')+
    clock(2,'120//800','48 V input, falls with the load','Internal Operating Frequency nom. Vin= 48VDC 120kHz 800kHz')+
    ripple(2,'20','60','10 to 100 % load','20MHz BW (10 - 100% load) 20mVp-p 60mVp-p')+row('cout_max_uF',2,'//100',1,BASIC,'1 s start, no external components','1 second start up, no external components 100uF')+
    ambient(4,85,'with derating (see graph) '+RUN,'Environmental')+case(4,100,'Maximum Case Temperature +100°C','Environmental'),
    [11.5,8.5,17.5],(5,'Dimension and Physical Characteristics','Package Dimension (LxWxH) 11.5 x 8.5 x 17.5mm'),'-0.5')


# --- Traco Power -------------------------------------------------------------------------------------------------------------------
TRACO = 'October 8, 2026'
IN,OUT,GEN = 'Input Specifications','Output Specifications','General Specifications'


def traco(name,series,summary,models,rows,own,package,rev=TRACO,**more):
    """models: {MPN: arguments of `own`}."""
    SHEETS[name] = dict(maker='Traco Power',docs=[(name,rev)],series=f'Traco {series}',summary=summary,rows=rows,parts={m:own(m,*v) for m,v in models.items()},package=package,**more)


def tsr(name,series,summary,models,package,amps,iq,rows,cload,ripples,clocks,eff=' %'):
    """models: {MPN: (lowest and highest input, text of the range, output, efficiency)}; the other tables name the output voltage."""
    def own(m,lo,hi,rng,vo,pct):
        return (vin(1,lo,hi,f'{lo} - {hi} VDC {rng}')+row('vout_V',1,typ(vo),1,'Models','nominal output',f'{vo} VDC {pct} %')+
                row('efficiency_vin_min_pct' if 'min' in eff else 'efficiency_full_load_pct',1,typ(pct),1,'Models','full load, '+('lowest' if 'min' in eff else 'nominal')+' input voltage',f'{vo} VDC {pct}{eff}')+
                iq(m,vo,rng)+cload(m,vo,rng)+ripples(m,vo,rng)+clocks(m,vo,rng))
    traco(name,series,summary,models,row('iout_max_A',1,f'//{amps[0]}',1e-3,'Models','rated output current',amps[1])+rows,own,package,gaps={'isolation_kV':NON_ISOLATED})


def nominal(rng):
    return rng.split()[0][1:]


tsr('tsr1','TSR 1','non-isolated step-down module, 1 A, pins of a 78xx',{
    'TSR 1-2412':('4.6','36','(9 VDC nom.)','1.2','74'),'TSR 1-2418':('4.6','36','(9 VDC nom.)','1.8','82'),'TSR 1-2425':('4.6','36','(9 VDC nom.)','2.5','87'),
    'TSR 1-2433':('4.75','36','(9 VDC nom.)','3.3','91'),'TSR 1-2450':('6.5','36','(12 VDC nom.)','5','94'),'TSR 1-2465':('9','36','(12 VDC nom.)','6.5','93'),
    'TSR 1-2490':('12','36','(24 VDC nom.)','9','95'),'TSR 1-24120':('15','36','(24 VDC nom.)','12','95'),'TSR 1-24150':('18','36','(24 VDC nom.)','15','96')},
    ('SIP3 11.7x7.5x10.1mm',[11.7,7.5,10.1],PINS3,4,'Outline Dimensions','11.7 (0.46) && 7.5 && 10.1 (0.40)'),('1000',"1'000 mA"),
    lambda m,vo,rng:row('quiescent_uA',2,'/1/',1e3,IN,'no load, nominal input',f'{nominal(rng)} Vin models: 1 mA typ.'),
    row('cout_max_uF',2,'//470',1,OUT,'largest capacitive load','Capacitive Load 470 uF max.')+ambient(2,85,'Operating Temperature -40°C to +85°C',GEN)+
    row('cin_uF',1,'/22/',1,'Models, note','external input capacitor, 50 V, required for an input above 32 V','For input voltage higher than 32 VDC an external input capacitor 22 uF / 50 V is required'),
    lambda *a:'',lambda m,vo,rng:row('ripple_mV',2,typ('75' if '24' in rng else '50'),1,OUT,'peak to peak, 20 MHz bandwidth',f'{nominal(rng)} Vin models: {"75" if "24" in rng else "50"} mVp-p typ.'),
    lambda *a:row('clock_kHz',3,'400/500/600',1,GEN,'pulse width modulation','Switching Frequency 400 - 600 kHz (PWM) 500 kHz typ. (PWM)'),' % (at Vin min.)')
CL2 = {'1.2':"2'500",'1.5':"2'000",'1.8':"1'600",'2.5':"1'200",'3.3':'900','5':'600','6.5':'470','9':'330','12':'270','15':'200'}
CLN = {'1.2':"2'200",'1.5':"2'200",'1.8':"1'500",'2.5':"1'500",'3.3':"1'200",'5':'820','6.5':'620','9':'620','12':'470','15':'470'}


def cload_of(table):
    return lambda m,vo,rng:row('cout_max_uF',2,f"""//{table[vo].replace("'","")}""",1,OUT,'largest capacitive load',f'{vo} Vout models: {table[vo]} uF max.')


tsr('tsr2','TSR 2','non-isolated step-down module, 2 A, pins of a 78xx',{
    'TSR 2-0512':('3','5.5','(5 VDC nom.)','1.2','90'),'TSR 2-0518':('3','5.5','(5 VDC nom.)','1.8','92'),'TSR 2-0525':('3.8','5.5','(5 VDC nom.)','2.5','95'),
    'TSR 2-2433':('4.75','36','(12 VDC nom.)','3.3','91'),'TSR 2-2450':('6.5','36','(12 VDC nom.)','5','94'),'TSR 2-2465':('9','36','(12 VDC nom.)','6.5','94'),
    'TSR 2-2490':('12','36','(24 VDC nom.)','9','95'),'TSR 2-24120':('15','36','(24 VDC nom.)','12','95'),'TSR 2-24150':('18','36','(24 VDC nom.)','15','96')},
    ('SIP3 14x7.5x10.1mm',[14.0,7.5,10.1],PINS3,4,'Outline Dimensions','14.0 (0.55) && 7.50 && 10.1 (0.40)'),('2000',"2'000 mA"),
    lambda m,vo,rng:row('quiescent_uA',2,'/1/',1e3,IN,'no load, nominal input',f'{nominal(rng)} Vin models: 1 mA typ.'),
    ambient(2,85,'Operating Temperature -40°C to +85°C',GEN)+case(2,105,'Case Temperature +105°C max.',GEN),cload_of(CL2),
    lambda m,vo,rng:row('ripple_mV',2,typ('75' if '24' in rng else '50'),1,OUT,'peak to peak, 20 MHz bandwidth',f'{nominal(rng)} Vin models: {"75" if "24" in rng else "50"} mVp-p typ.'),
    lambda m,vo,rng:row('clock_kHz',3,typ('1200' if '(5' in rng else '410'),1,GEN,'pulse width modulation','1200 kHz typ. (PWM) (5 Vin models)' if '(5' in rng else '410 kHz typ. (PWM) (other models)'))
for _n,_s,_a,_eff,_c in (('tsr2n','TSR 2N','2',{'1.2':'85','1.8':'88','2.5':'90','3.3':'91','5':'93','6.5':'94','9':'93','12':'94','15':'95'},110),
                         ('tsr3n','TSR 3N','3',{'1.2':'83','1.8':'86','2.5':'89','3.3':'90','5':'92','6.5':'93','9':'93','12':'94','15':'94'},110)):
    _r = {'1.2':('4.6','28',12),'1.8':('4.6','36',12),'2.5':('4.6','36',12),'3.3':('4.6','36',12),'5':('6.5','36',12),'6.5':('9','36',12),'9':('11','36',24),'12':('15','36',24),'15':('18','36',24)}
    tsr(_n,_s,f'non-isolated step-down module, {_a} A, pins of a 78xx',{f'TSR {_a}-24{f"{float(v)*10:.0f}"}N':(*_r[v][:2],f'({_r[v][2]} VDC nom.)',v,_eff[v]) for v in _r},
        ('SIP3 14x7.6x10.2mm',[14,7.6,10.2],PINS3,1,'product features','14 x 7.6 x 10.2 mm'),(f'{_a}000',f"{_a}'000 mA"),
        lambda m,vo,rng:row('quiescent_uA',2,'/1/',1e3,IN,'no load, nominal input',f'{nominal(rng)} Vin models: 1 mA typ.'),
        ambient(3,90,'Operating Temperature -40°C to +90°C',GEN)+case(3,_c,f'Case Temperature +{_c}°C max.',GEN),cload_of(CLN),
        lambda m,vo,rng:row('ripple_mV',2,typ('75' if '24' in rng or vo=='6.5' else '50'),1,OUT,'peak to peak, 20 MHz bandwidth, 10 uF at the output',
                            '24 Vin models: 75 mVp-p typ. (w/ 10 uF)' if '24' in rng else f'{vo} Vout models: {"75" if vo=="6.5" else "50"} mVp-p typ. (w/ 10 uF)'),
        lambda m,vo,rng:row('clock_kHz',3,*(('/380/',1,GEN,'pulse width modulation','380 kHz typ. (PWM) (1.2-2.5 Vout models)') if small(vo,2.5) else
                            ('/850/',1,GEN,'pulse width modulation','850 kHz typ. (PWM) (3.3-6.5 Vout models)') if small(vo,6.5) else
                            ('/1000/',1,GEN,'pulse width modulation','1000 kHz typ. (PWM) (9-15 Vout models)'))))
SHEETS['tsr1']['ambiguities'] = SHEETS['tsr2']['ambiguities'] = [dict(kind='document',keys=['quiescent_uA'],says='The text of page 1 names a standby current of 2 mA, the table on page 2 1 mA typical.',used='The table.')]
SHEETS['tsr2n']['ambiguities'] = [dict(kind='document',keys=['ambient_max_C'],says='Page 1 names an operating range up to +95 C, the table on page 3 up to +90 C.',used='The table.')]
tsr('tsr1e','TSR 1E','non-isolated step-down module, 1 A, pins of a 78xx',{'TSR 1-2433E':('6','36','(24 VDC nom.)','3.3','88'),'TSR 1-2450E':('7','36','(24 VDC nom.)','5','92')},
    ('SIP3 11.6x7.5x10.2mm',[11.6,7.5,10.2],PINS3,3,'Outline Dimensions','11.6 && 7.5 && 10.2'),('1000',"1'000 mA"),lambda *a:'',
    row('cout_max_uF',2,'//1000',1,OUT,'largest capacitive load',"Capacitive Load 1'000 uF max.")+ambient(2,85,'Operating Temperature -40°C to +85°C',GEN)+case(2,105,'Case Temperature +105°C max.',GEN)+
    row('ripple_mV',2,'/80/',1,OUT,'peak to peak, 20 MHz bandwidth','20 MHz Bandwidth 80 mVp-p typ.')+row('clock_kHz',2,'/520/',1,GEN,'pulse width modulation','Switching Frequency 520 kHz typ. (PWM)'),
    *[lambda *a:'']*3)
SHEETS['tsr1e']['gaps']['quiescent_uA'] = 'The sheet states no input current without load.'


# --- RECOM, isolated ---------------------------------------------------------------------------------------------------------------
def pct_range(page,pct,place,cond,proof):
    """Efficiency printed as one figure or as a range over the input voltages of the series."""
    lo,_,hi = pct.partition('-')
    return row('efficiency_full_load_pct',page,typ(f'{lo}//{hi}' if hi else lo),1,place,cond+(', range over the input voltages of the series' if hi else ''),proof)


def tolerance(page,v,pct,proof,place,nominal_page=1,nominal_proof=None):
    """Input range printed as nominal voltage and tolerance: the ends are the product, said so in the condition."""
    nominal_proof = nominal_proof or proof
    return (row('vin_nominal_V',nominal_page,typ(v),1,'selection table','nominal input',nominal_proof)+row('vin_tolerance_pct',page,f'//{pct}',1,place,'input voltage range about the nominal voltage',proof)+
            row('vin_min_V',nominal_page,f'{v}//',f'{1-float(pct)/100:g}','selection table',f'{v} V nominal less {pct} %',nominal_proof)+
            row('vin_max_V',nominal_page,f'//{v}',f'{1+float(pct)/100:g}','selection table',f'{v} V nominal plus {pct} %',nominal_proof))


UNREG = 'The output is not regulated: it follows the input voltage and falls with the load.'
NO_IQ = 'The sheet states no input current without load.'
ISO1 = row('isolation_kV',4,'1//',1,'Regulations and Protections','DC, input to output, tested 1 s; 2 kV with suffix /H','tested for 1 second 1kVDC')
RO_LIST = '3.3, 5,12, 15, 24'
SHEETS['ro'] = dict(maker='RECOM',docs=[('ro','REV.: 4/2020')],series='RECOM RO',summary='isolated unregulated DC-DC module, 1 W, SIP4',code='(.*)',match='(?i){0}'+END,
    rows=clock(2,'50/100/105')+row('ripple_mV',2,'//100',1,BASIC,'peak to peak, 20 MHz bandwidth','Output Ripple and Noise 20MHz BW 100mVp-p')+ISO1+
         row('isolation_capacitance_pF',4,'20//75',1,'Regulations and Protections','input to output','Isolation Capacitance 20pF min. / 75pF max.')+
         ambient(4,85,'full load (see graph) -40°C to +85°C','Environmental','operating ambient range from -40 C, full load')+case(4,110,'Maximum Case Temperature +110°C','Environmental'),
    parts={f'RO-{i}{o}S':tolerance(2,v,10,'Input Voltage Range ±10%',BASIC,1,p)+row('vout_V',1,typ(vo),1,'Selection Guide','nominal output, not regulated',p)+
           row('iout_max_A',1,f'//{ma}',1e-3,'Selection Guide','rated output current',p)+pct_range(1,eff,'Selection Guide','full load, nominal input',p)+
           row('cout_max_uF',1,f'//{c}',1,'Selection Guide','largest capacitive load, start within 1 s',p)
           for o,vo,ma,eff,c,g in (('3.3','3.3','303','75','2200',' (3,4)'),('05','5','200','78-80','1000',' (3,4)'),('12','12','83','80-84','470',' (3,4)'),('24','24','42','78-85','220',' (3,4)'))
           for i,v in (('05','5'),('12','12'),('24','24')) for p in (f'RO-xx{o}S{g} {RO_LIST} {vo} {ma} {eff} {c}',)},
    package=('SIP4 11.5x6x10mm',[11.5,6.0,10.0],{'1':'VIN-','2':'VIN+','3':'VOUT-','4':'VOUT+'},5,'Dimension and Physical Characteristics','Dimension (LxWxH) 11.5 x 6.0 x 10.0mm'),
    gaps={'quiescent_uA':NO_IQ},notes=[UNREG])
SIP4 = {'1':'VIN-','2':'VIN+','3':'VOUT-','4':'VOUT+'}
ISO_ROW = '{mpn} {vn} {vo} {ma} {eff.typ} {cout}'
SHEETS['roe'] = dict(maker='RECOM',docs=[('roe','REV.: 5/2019')],series='RECOM ROE',summary='isolated unregulated DC-DC module, 1 W, SIP4',table=[(1,'Selection Guide',ISO_ROW)],
    rows=clock(2,'50/80/105','','Operating Frequency Range 50kHz 80kHz 105kHz')+ripple(2,'50','100','nominal input','Output Ripple and Noise (2) 20MHz BW 50mVp-p 100mVp-p')+
         row('isolation_kV',3,'1//',1,'Regulations and Protections','DC, input to output, tested 1 s','tested for 1 second 1kVDC')+
         row('isolation_capacitance_pF',3,'//75',1,'Regulations and Protections','input to output','Isolation Capacitance 75pF max.')+
         ambient(3,85,'(see graph) -40°C to +85°C','Environmental','operating ambient range from -40 C, full load'),
    parts={f'ROE-{n}S':tolerance(2,v,10,'Input Voltage Range ±10%',BASIC,1,f'ROE-{n}S {v} ') for n,v in (('0505','5'),('0512','5'),('0515','5'),('1205','12'),('1505','15'),('2405','24'))},
    package=('SIP4 11.5x6x10mm',[11.5,6.0,10.0],SIP4,4,'Dimension and Physical Characteristics','Dimension (LxWxH) 11.5 x 6.0 x 10.0mm'),gaps={'quiescent_uA':NO_IQ},notes=[UNREG])
SHEETS['rfm'] = dict(maker='RECOM',docs=[('rfm','REV.: 0/2018')],series='RECOM RFM',summary='isolated unregulated DC-DC module, 1 W, SIP4',table=[(1,'Selection Guide',ISO_ROW)],
    rows=clock(1,'50/80/100')+ripple(1,'50','100','nominal input','Output Ripple and Noise (4) 20MHz BW 50mVp-p 100mVp-p')+row('quiescent_uA',1,'/25/30',1e3,BASIC,'no load, 5 V input','Quiescient Current nom. Vin = 5VDC 25mA 30mA')+
         row('input_full_load_A',1,'/250/',1e-3,BASIC,'full load','Input Current max. load 250mA')+
         row('isolation_kV',2,'1//',1,'Regulations and Protections','DC, input to output, tested 1 s','tested for 1 second 1kVDC')+
         row('isolation_capacitance_pF',2,'//75',1,'Regulations and Protections','input to output','Isolation Capacitance 75pF max.')+
         ambient(3,85,'without derating -40°C to +85°C','Environmental','operating ambient range from -40 C, full load')+case(3,105,'Maximum Case Temperature +105°C','Environmental'),
    parts={'RFM-0505S':tolerance(1,'5',10,'Input Voltage Range ±10%',BASIC,1,'RFM-0505S 5 5')},
    package=('SIP4 11.5x6x10mm',[11.5,6.0,10.0],SIP4,4,'Dimension and Physical Characteristics','Package Dimension (LxWxH) 11.5 x 6.0 x 10.0mm'),notes=[UNREG])
SHEETS['rb'] = dict(maker='RECOM',docs=[('rb','REV.: 1/2019')],series='RECOM RB',summary='isolated unregulated DC-DC module, two outputs, 1 W, SIP7',
    rows=clock(2,'50/100/105')+row('ripple_mV',2,'//75',1,BASIC,'peak to peak, 20 MHz bandwidth, each output','Dual output ±75mVp-p')+
         row('isolation_kV',5,'1//',1,'Regulations and Protections','DC, input to output, tested 1 s; 2 kV with suffix /H','tested for 1 second 1kVDC')+
         row('isolation_capacitance_pF',5,'20//75',1,'Regulations and Protections','input to output','Isolation Capacitance 20pF min. / 75pF max.')+
         ambient(5,85,'refer to “Derating Graph” -40°C to +85°C','Environmental','operating ambient range from -40 C, full load')+case(5,105,'Maximum Case Temperature +105°C','Environmental'),
    parts={f'RB-{i}{o}D':tolerance(2,v,10,'Input Voltage Range ±10%',BASIC,1,p)+row('vout_V',1,typ(o.lstrip('0')),1,'Selection Guide','each of two outputs of opposite sign, not regulated',p)+
           row('iout_max_A',1,f'//{ma}',1e-3,'Selection Guide','rated current of each output',p)+pct_range(1,eff,'Selection Guide','full load, nominal input',p)+
           row('cout_max_uF',1,f'//{c}',1,'Selection Guide','largest capacitive load of each output',p)
           for o,ma,eff,c,g in (('05','100','70-78','1000',' (3,4)'),('09','56','76-79','470',' (3,4)'),('12','42','78-82','220',' (3,4)'),('15','33','80-84','220',' (3,4)'))
           for i,v in (('05','5'),('12','12'),('24','24')) if o!='09' or i=='05' for p in (f"RB-xx{o}D{g} 3.3, 5, 12, 15, 24 ±{o.lstrip('0')} ±{ma} {eff} ±{c}",)},
    package=('SIP7 19.6x6x10.2mm',[19.6,6.0,10.2],{'1':'VIN+','2':'VIN-','4':'VOUT-','5':'COM','6':'VOUT+'},7,'Dimension and Physical Characteristics','Dimension (LxWxH) 19.6 x 6.0 x 10.2mm'),
    gaps={'quiescent_uA':NO_IQ},notes=[UNREG])
RS3_IN = {'05':('5','4.5','9','35'),'12':('12','9','18','25'),'24':('24','18','36','20'),'48':('48','36','72','10')}


def rs3(i,o,vo,ma,low,high,c):
    v,lo,hi,iq = RS3_IN[i]
    eff = low if i in ('05','12') else high
    p = f'4.5-9, 9-18 {low} RS3-xx{o}S {vo} {ma} {c}'
    return (row('vin_nominal_V',2,typ(v),1,BASIC,'nominal input',f'{v}VDC')+vin(2,lo,hi,f'{v}VDC {lo}VDC ... {hi}VDC' if i=='05' else f'{lo}VDC && {hi}VDC',BASIC)+
            row('quiescent_uA',2,typ(iq),1e3,BASIC,'no load, nominal input',f'{v}VDC {iq}mA' if i in ('05','12','48') else 'nom. Vin= 24VDC 20mA')+
            row('vout_V',1,typ(vo),1,'Selection Guide','nominal output',p)+row('iout_max_A',1,f'//{ma}',1e-3,'Selection Guide','rated output current',p)+
            row('cout_max_uF',1,f'//{c}',1,'Selection Guide','largest capacitive load, start within 1 s',p)+
            pct_range(1,eff,'Selection Guide','full load, nominal input',p+f' ... 18-36, 36-72 {high}'))


SHEETS['rs3'] = dict(maker='RECOM',docs=[('rs3','REV.: 4/2024')],series='RECOM RS3',summary='isolated regulated DC-DC module, 3 W, SIP8',
    rows=clock(2,'/200/','20 to 100 % load','Internal Operating Frequency 20% to 100% full load 200kHz')+row('ripple_mV',2,'//50',1,BASIC,'peak to peak, 20 MHz bandwidth','Output Ripple and Noise 20MHz BW 50mVp-p')+
         row('isolation_kV',3,'1//',1,'Regulations and Protections','DC, input to output, tested 1 s; versions of 2 kV and 3 kV with suffix /H2, /H3','tested for 1 second 1kVDC')+
         row('isolation_capacitance_pF',3,'//200',1,'Regulations and Protections','input to output; 30 pF with suffix /H2, /H3','standard version without suffix 200pF max.')+
         ambient(4,71,'refer to „Derating Graph“ -40°C to +71°C','Environmental','operating ambient range from -40 C, full load'),
    parts={f'RS3-{i}{o}S':rs3(i,o,vo,ma,low,high,c) for o,vo,ma,low,high,c in (('3.3','3.3','600','73-75','77-78','4700'),('05','5','600','76-79','80-81','4700'),('12','12','250','80-81','83','2200'))
           for i in RS3_IN},
    package=('SIP8 21.8x9.2x11.1mm',[21.8,9.2,11.1],{'1':'VIN-','2':'VIN+','3':'CTRL','5':'NC','6':'VOUT+','7':'VOUT-','8':'NC'},5,'Dimension and Physical Characteristics','Dimension (LxWxH) 21.8 x 9.2 x 11.1mm'))

# --- RECOM, AC-DC ------------------------------------------------------------------------------------------------------------------
NO_IQ_AC = 'The sheet states the power without load, not a current.'
SHEETS['rac01gb'] = dict(maker='RECOM',docs=[('rac01gb','REV.: 3/2023')],series='RECOM RAC01-GB',summary='isolated AC-DC module, 1 W',table=[(1,'Selection Guide','{mpn} {acl}-{ach} {vo} {ma} {eff.typ} {cout}')],
    rows=clock(2,'/65/','full load','Internal Operating Frequency 100% load at nominal Vin 65kHz')+row('no_load_W',2,'/180/250',1e-3,BASIC,'no load','No load Power Consumption 180mW 250mW')+
         row('inrush_A',2,'//40',1,BASIC,'cold start at 25 C, 230 V AC','230VAC 40A')+row('input_full_load_A',2,'/18/20',1e-3,BASIC,'full load, 230 V AC','230VAC 18mA 20mA')+
         row('isolation_kV',3,'3//',1,'Regulations and Protections','AC, input to output, 1 minute','I/P to O/P rated for 1 minute 3kVAC')+row('isolation_capacitance_pF',3,'/1?/',1e3,'Regulations and Protections','input to output','Isolation Capacitance 1nF')+
         ambient(4,80,'refer to “Derating Graph” -25°C to +80°C','Environmental','operating ambient range from -25 C, with derating')+case(4,120,'Maximum Case Temperature +120°C','Environmental'),
    parts={f'RAC01-{n}SGB':row('ripple_mV',2,f'//{r}',1,BASIC,'peak to peak, 20 MHz bandwidth, 0 to 80 C',p) for n,r,p in (('3.3','100','3.3Vout 100mVp-p'),('05','100','5Vout 100mVp-p'),('12','200','12Vout 200mVp-p'),('24','240','24Vout 240mVp-p'))},
    package=('Module 33.7x22.2x19mm',[33.7,22.2,19.0],{'1':'L','2':'N','3':'VOUT-','4':'VOUT+'},5,'Dimension and Physical Characteristics','Dimension (LxWxH) 33.7 x 22.2 x 19.0mm'),gaps={'quiescent_uA':NO_IQ_AC})
SHEETS['rac04gb'] = dict(maker='RECOM',docs=[('rac04gb','REV.: 8/2023')],series='RECOM RAC04-GB',summary='isolated AC-DC module, 4 W',table=[(1,'Selection Guide','{mpn} {acl}-{ach} {vo} {ma} {eff.typ} {cout}')],
    rows=clock(2,'/65/','full load','Internal Operating Frequency 100% load at nominal Vin 65kHz')+row('no_load_W',2,'//75',1e-3,BASIC,'no load','No load Power Consumption 75mW')+
         row('inrush_A',2,'//20',1,BASIC,'cold start at 25 C, 230 V AC','cold start at 25°C 230VAC 20A')+row('input_full_load_A',2,'/55/',1e-3,BASIC,'full load, 230 V AC','230VAC 55mA')+
         row('isolation_kV',3,'3//',1,'Regulations and Protections','AC, input to output, 1 minute','I/P to O/P rated for 1 minute 3kVAC')+
         row('isolation_capacitance_pF',3,'800//1200',1,'Regulations and Protections','input to output','Isolation Capacitance 800pF min. / 1200pF max.')+
         ambient(4,85,'refer to “Derating Graph” -40°C to + 85°C','Environmental')+case(4,100,'Maximum Case Temperature +100°C','Environmental'),
    parts={f'RAC04-{n}SGB':row('ripple_mV',2,f'//{r}',1,BASIC,'peak to peak, 20 MHz bandwidth, 0 to 85 C',f'{n.lstrip("0")}Vout {r}mVp-p') for n,r in (('3.3','100'),('05','100'),('09','120'),('12','150'),('15','200'),('24','240'))},
    package=('Module 37x24x15mm',[37.0,24.0,15.0],{'1':'L','2':'N','3':'NC','4':'VOUT-','5':'VOUT+'},5,'Dimension and Physical Characteristics','Dimension (LxWxH) 37.0 x 24.0 x 15.0mm'),gaps={'quiescent_uA':NO_IQ_AC})

# --- RECOM, surface mount ----------------------------------------------------------------------------------------------------------
LGA_PINS = {'A1':'VIN','A2':'VIN','A5':'VOUT','B5':'VOUT','C1':'CTRL','C5':'SENSE','D1':'PGOOD','E1':'SEQ','E2':'NC','E5':'TRIM',
            **dict.fromkeys('A3 A4 B1 B2 B3 B4 C2 C3 C4 D2 D3 D4 D5 E3 E4'.split(),'GND')}
LGA = ('LGA 12.19x12.19x3.75mm',[12.19,12.19,3.75],LGA_PINS)
for _f,_a,_iin,_t,_vm in (('rpm33-1','1',{'3.3':'0.3','5.0':'0.45'},105,{'3.3':'3.35','5.0':'5.05'}),('rpm33-3','3.0',{'3.3':'1.0','5.0':'1.4'},100,{'3.3':'3.45','5.0':'5.15'})):
    _m = 'RPM{}-'+('1.0' if _a=='1' else '3.0')
    SHEETS[_f] = dict(maker='RECOM',docs=[(_f,'REV.: 8/2021')],series=f'RECOM {_m.format("")}',summary='non-isolated step-down module, surface mount',code='(.*)',match='(?i){0}'+END,
        table=[(1,'Selection Guide','{mpn} {any}{vl} - {vh} {vo} {any} - 6.0 {a} {effmin} - {effmx} {cout}')],
        rows=row('quiescent_uA',1,'/30/',1,BASIC,'no load, 12 V input','Quiescent Current 30uA')+row('clock_kHz',2,'/1.25/',1e3,BASIC,'internal operating frequency','Internal Operating Frequency 1.25MHz')+
             row('ripple_mV',2,'/60/',1,BASIC,'peak to peak, 20 MHz bandwidth, ferrite bead of 80 ohm at 100 MHz','60mVp-p')+
             ambient(6,_t,f'(refer to derating graph) -40°C to +{_t}°C','Environmental')+case(6,110,'(see dimension drawing) +110°C','Environmental'),
        parts={_m.format(v):row('input_full_load_A',1,typ(_iin[v]),1,BASIC,'full load, 12 V input',f'{v.replace(".0","")}Vout {_iin[v]}A') for v in ('3.3','5.0')},
        package=(*LGA,7,'Dimension and Physical Characteristics','Dimension (LxWxH) 12.19 x 12.19 x 3.75mm'),gaps={'isolation_kV':NON_ISOLATED},
        notes=['Below about the output voltage plus the drop the module passes the input through at 100 % duty cycle.'])
SHEETS['rpmb'] = dict(maker='RECOM',docs=[('rpmb','REV.: 1/2020')],series='RECOM RPMB-3.0',summary='non-isolated step-down module, 3 A, 36 V input, surface mount',code='(.*)',match='(?i){0}'+END,
    table=[(1,'Selection Guide','{mpn} {vl}-{vh} {vo} {any}-{x} {a} {eff.typ} {cout}')],
    rows=row('clock_kHz',2,'/1.4/',1e3,BASIC,'internal operating frequency','Internal Operating Frequency for all types 1.4MHz')+row('cin_uF',1,'/4.7/',1,'Specifications, note 3','required input capacitor, 50 V X7R','4.7uF/50V/X7R input cap required')+
         case(4,105,'(refer to “Dimension Drawing“) +105°C','Environmental')+ambient(4,100,'(refer to “Derating Graph“) -40°C to +100°C','Environmental'),
    parts={f'RPMB{v}-3.0':row('quiescent_uA',2,typ(q),1,BASIC,'no load, 24 V input',f'{o}Vout {q}uA')+ripple(2,t,m,'24 V input',f'{o}Vout {t}mVp-p {m}mVp-p')
           for v,o,q,t,m in (('3.3','3.3','30','20','50'),('5.0','5.0','36','25','60'),('12','12','70','40','90'),('15','15','140','50','100'))},
    package=(*LGA[:2],{**LGA_PINS,'E1':'NC'},6,'Dimension and Physical Characteristics','Dimension (LxWxH) 12.19 x 12.19 x 3.75mm'),gaps={'isolation_kV':NON_ISOLATED})


# --- Traco Power, isolated ---------------------------------------------------------------------------------------------------------
CODES = {'10':'3.3','11':'5','12':'12','13':'15','15':'24','19':'9','21':'±5','22':'±12','23':'±15'}
SPAN = r'\d[\d.]* - \d[\d.]* VDC|\((?:nominal )?[\d.]+ VDC(?: nom\.| nominal)?\)|\b3W\b'
SINGLE,DUAL,DUAL_PM = '{mpn} {vo} VDC {ma} mA {eff.typ} %','{mpn} +{vo} VDC {ma} mA -{vneg} VDC {x} mA {eff.typ} %','{mpn} ±{vo} VDC ±{ma} mA {eff.typ} %'
RANGES = {'05':('4.5','9'),'12':('9','18'),'24':('18','36'),'48':('36','75')}
NARROW = {'03':('2.97','3.63'),'05':('4.5','5.5'),'12':('10.8','13.2'),'24':('21.6','26.4')}
S_PLUS = {'1':'VIN+','2':'VIN-','4':'VOUT-','6':'VOUT+'}
S_MINUS = {'1':'VIN-','2':'VIN+','4':'VOUT+','6':'VOUT-'}
P4 = {'1':'VIN-','2':'VIN+','3':'VOUT-','4':'VOUT+'}
DIP24 = {'2':'VIN-','3':'VIN-','14':'VOUT+','16':'VOUT-','22':'VIN+','23':'VIN+','11':'NC'}
DIP24D = {'2':'VIN-','3':'VIN-','9':'COM','11':'VOUT-','14':'VOUT+','16':'COM','22':'VIN+','23':'VIN+'}


def codes(prefix,inputs,outputs,suffix=''):
    return {f'{prefix}{i}{o}{suffix}':(i,CODES.get(o) or ('±'*o.endswith('D')+o[:2].lstrip('0'))) for i in inputs for o in outputs}


def iso(name,series,summary,models,ranges,rows,own,pins,dual_pins,body,dual=DUAL,rev=TRACO,at=lambda i:1,**more):
    """models: {MPN: (input group, output voltage, ± for two outputs)}; own(input, output, dual) gives the rows that depend on them; at(input group) is the page of its models."""
    parts = {}
    for m,(i,v) in models.items():
        lo,hi = ranges[i]
        volts = v.strip('±')
        parts[m] = vin(at(i),lo,hi,f'{lo} - {hi} VDC')+own({'03':'3.3'}.get(i,i.lstrip('0')),volts,'±' in v)
    size,page,proof = body
    def package(m):
        s = size(*models[m]) if callable(size) else size
        return (f'{more.get("case_name","SIP7")} {"x".join(f"{x:g}" for x in s)}mm',s,dual_pins if '±' in models[m][1] else pins,page,'Outline Dimensions',proof(*models[m]) if callable(proof) else proof)
    SHEETS[name] = dict(maker='Traco Power',docs=[(name,rev)],series=f'Traco {series}',summary=summary,rows=rows,parts=parts,package=package,drop=SPAN,
                        table=lambda m:[(at(models[m][0]),'Models',dual if '±' in models[m][1] else SINGLE)],**{k:v for k,v in more.items() if k!='case_name'})


def iq(page,i,ma,proof=None):
    return row('quiescent_uA',page,typ(ma),1e3,IN,'no load, nominal input',proof or f'{i} Vin models: {ma} mA typ.')


def cload(page,v,d,table):
    c = table[('±' if d else '')+v]
    n = c.replace("'",'')
    return row('cout_max_uF',page,f'//{n}',1,OUT,'largest capacitive load'+(' of each output' if d else ''),f'{v} / -{v} Vout models: {c} / {c} uF max.' if d else f'{v} Vout models: {c} uF max.')


def withstand(page,volts,cap,limit):
    n = volts.replace("'",'')
    return (row('isolation_kV',page,f'{n}//',1e-3,GEN,'DC, input to output, tested 60 s',f'Input to Output, 60 s {volts} VDC')+
            row('isolation_capacitance_pF',page,typ(f'//{cap}' if limit=='max' else cap),1,GEN,'input to output, 100 kHz',f'Input to Output, 100 kHz, 1 V {cap} pF {limit}.'))


def temps(page,amb,cas,low='-40'):
    return ambient(page,amb,f'Operating Temperature {low}°C to +{amb}°C',GEN,f'operating ambient range from {low} C, with derating')+(case(page,cas,f'Case Temperature +{cas}°C max.',GEN) if cas else '')


def noise(page,typ,mx,proof):
    return row('ripple_mV',page,f'/{typ}/{mx}',1,OUT,'peak to peak, 20 MHz bandwidth',proof)


NO_IQ_TRACO = 'The sheet states no input current without load.'
iso('tma','TMA','isolated unregulated DC-DC module, 1 W, SIP7',codes('TMA ',('05','12','24'),('05S','12S','05D','12D','15D')),NARROW,
    noise(2,'50','75','20 MHz Bandwidth 75 mVp-p max. 50 mVp-p typ.')+row('clock_kHz',3,'70/100/120',1,GEN,'pulse frequency modulation','Switching Frequency 70 - 120 kHz (PFM) 100 kHz typ. (PFM)')+
    row('isolation_kV',3,'1000//',1e-3,GEN,'DC, input to output, tested 60 s',"Input to Output, 60 s 1'000 VDC")+row('isolation_capacitance_pF',3,'/60/100',1,GEN,'input to output, 100 kHz','60 pF typ. 100 pF max.')+temps(2,85,105),
    lambda i,v,d:iq(2,i,{'5':'30','12':'12','24':'7'}[i])+cload(2,v,d,{'5':'220','12':'220','15':'220','±5':'100','±12':'100','±15':'100'}),
    S_PLUS,{**S_PLUS,'5':'COM'},(lambda i,v:[19.5,7.1 if i=='24' else 6.1,10.2],4,'19.5 (0.77) && 7.1 (0.28) && 6.1 (0.24) && 10.2 (0.4)'),notes=[UNREG])
iso('tmr1','TMR 1','isolated regulated DC-DC module, 1 W, SIP6',codes('TMR 1-',('05','12','24'),('11','12','22')),RANGES,
    noise(2,'','110','20 MHz Bandwidth 110 mVp-p max.')+row('clock_kHz',3,'/220/',1,GEN,'pulse frequency modulation','Switching Frequency 220 kHz typ. (PFM)')+withstand(3,"1'500",'50','max')+temps(3,95,105),
    lambda i,v,d:iq(2,i,{'5':'40','12':'20','24':'10','48':'7'}[i])+cload(2,v,d,{'5':"1'680",'12':'820','24':'470','±12':'470'}),
    S_MINUS,{**S_MINUS,'5':'COM'},([17.0,7.62,11.0],4,'17.0 (0.67) && 7.62 (0.300) && 11.0 (0.43)'),case_name='SIP6')
TMR_P = {'1':'VIN-','2':'VIN+','3':'CTRL','6':'VOUT+','7':'VOUT-'}
TMR3_IQ = {'5':{'3.3':'45','5':'45','12':'55','±5':'55','±12':'60','±15':'60'},'12':{'3.3':'25','5':'25','12':'30','±5':'30','±12':'30','±15':'30'},
           '24':{'3.3':'16','5':'16','12':'18','±5':'17','±12':'18','±15':'18'},'48':{'3.3':'10','5':'10','12':'12','±5':'12','±12':'12','±15':'12'}}


def by_output(table,lead):
    """An input current that the sheet lists by input and, below it, by output: the proof starts at the line of the input."""
    def own(i,v,d):
        ma = table[i][('±' if d else '')+v]
        first = next(iter(table[i].values()))
        end = f'{ma} mA typ. ({v} / -{v} Vout model)' if d else f'{ma} mA typ. ({v} Vout model)'
        return row('quiescent_uA',2,typ(ma),1e3,IN,'no load, nominal input',f'{i} Vin models: {first} mA typ. ({lead} Vout model)'+(f' ... {end}' if v!=lead or d else ''))
    return own


iso('tmr3','TMR 3','isolated regulated DC-DC module, 3 W, SIP8',codes('TMR 3-',('05','12','24','48'),('11','12','22'))|codes('TMR 3-',('24',),('10','23')),RANGES,
    noise(2,'','50','20 MHz Bandwidth 50 mVp-p max.')+row('clock_kHz',3,'100//',1,GEN,'ringing choke converter, least value; the sheet states no upper end','Switching Frequency 100 kHz min. (RCC)')+
    withstand(4,"1'600",'200','max')+temps(3,85,100),
    lambda i,v,d:by_output(TMR3_IQ,'3.3')(i,v,d)+cload(3,v,d,{'3.3':"3'300",'5':"1'680",'12':'820','±5':"1'000",'±12':'470','±15':'330'}),
    {**TMR_P,'5':'NC','8':'NC'},{**TMR_P,'5':'NC','7':'COM','8':'VOUT-'},([21.8,9.1,11.2],5,'21.8 (0.86) && 9.1 (0.36) && 11.2 (0.44)'),case_name='SIP8')
iso('tmr9','TMR 9','isolated regulated DC-DC module, 9 W, SIP8',codes('TMR 9-',('12','24','48'),('11','12','22'))|codes('TMR 9-',('12','24'),('10','23')),RANGES,
    withstand(3,"1'600",'50','max')+temps(3,85,100),
    lambda i,v,d:iq(2,i,{'12':'11','24':'7','48':'3'}[i])+cload(2,v,d,{'3.3':"2'600",'5':"1'300",'12':'560','24':'200','±5':'800','±12':'390','±15':'200'})+
        row('ripple_mV',2,typ('50' if small(v,5) else '75'),1,OUT,'peak to peak, 20 MHz bandwidth, 1 uF X7R at the output'+(', each output' if d else ''),
            (f'{v} / -{v} Vout models: {{0}} / {{0}} mVp-p typ.' if d else f'{v} Vout models: {{0}} mVp-p typ.').format('50' if small(v,5) else '75'))+
        row('clock_kHz',3,typ('500' if d else '400'),1,GEN,'pulse width modulation',f'{"500" if d else "400"} kHz typ. (PWM) ({"dual" if d else "single"} output models)'),
    {**TMR_P,'8':'NC'},{**TMR_P,'7':'COM','8':'VOUT-'},([21.8,9.6,11.2],4,'21.8 (0.86) && 9.6 (0.38) && 11.2 (0.44)'),case_name='SIP8',
    notes=['Metal package; its pins 9 and 12 are the case and must not be connected to a circuit. The plastic package is an option.'])
iso('tba1','TBA 1','isolated unregulated DC-DC module, 1 W, SIP4',codes('TBA 1-',('03',),('10','11'))|codes('TBA 1-',('05','12','24'),('11','12'))|codes('TBA 1-',('05',),('10',)),NARROW,
    noise(2,'65','200','20 MHz Bandwidth 200 mVp-p max. 65 mVp-p typ.')+row('clock_kHz',2,'50//200',1,GEN,'pulse width modulation','Switching Frequency 50 - 200 kHz (PWM)')+withstand(2,"1'500",'30','typ')+temps(2,95,105),
    lambda i,v,d:cload(2,v,d,{'3.3':"3'300",'5':"2'200",'12':'470'}),P4,P4,([11.68,6.0,9.65],4,'11.68 (0.460) && 6.0 && 9.65 (0.380)'),case_name='SIP4',gaps={'quiescent_uA':NO_IQ_TRACO},notes=[UNREG])
iso('tba2','TBA 2','isolated unregulated DC-DC module, 2 W, SIP7',codes('TBA 2-',('05','12','24'),('11','12','22')),NARROW,
    noise(2,'120','250','20 MHz Bandwidth 250 mVp-p max. 120 mVp-p typ.')+row('clock_kHz',2,'30//200',1,GEN,'pulse width modulation','Switching Frequency 30 - 200 kHz (PWM)')+withstand(2,"1'500",'20','typ')+temps(2,90,95)+
    row('cin_uF',2,'/22/',1,IN,'additional external input capacitor, low ESR','add. external 22 uF'),
    lambda i,v,d:cload(2,v,d,{'5':'470','12':'470','±5':'220','±12':'220','±15':'220'}),S_PLUS,{**S_PLUS,'5':'COM'},([19.55,7.6,9.7],3,'19.55 (0.770) && 7.60 && 9.70 (0.382)'),gaps={'quiescent_uA':NO_IQ_TRACO},notes=[UNREG])
iso('tea1','TEA 1','isolated unregulated DC-DC module, 1 W, SIP4',{'TEA 1-0505':('05','5')},NARROW,
    noise(2,'50','100','20 MHz Bandwidth 100 mVp-p max. 50 mVp-p typ.')+row('clock_kHz',2,'/80/150',1,GEN,'self-oscillating (Royer)','Switching Frequency 150 kHz max. (Royer) 80 kHz typ. (Royer)')+withstand(2,"1'500",'30','typ')+temps(2,95,105)+
    row('cout_max_uF',2,'//2200',1,OUT,'largest capacitive load',"Capacitive Load 2'200 uF max."),lambda *a:'',P4,P4,([11.68,6.0,9.65],3,'11.68 (0.459) && 6.0 && 9.65'),case_name='SIP4',gaps={'quiescent_uA':NO_IQ_TRACO},notes=[UNREG])
iso('tme','TME','isolated unregulated DC-DC module, 1 W, SIP4',codes('TME ',('03',),('03S','05S'))|codes('TME ',('05','12','24'),('05S','12S')),NARROW,
    noise(2,'100','150','20 MHz Bandwidth 150 mVp-p max. 100 mVp-p typ.')+row('clock_kHz',3,'50/90/110',1,GEN,'pulse frequency modulation','Switching Frequency 50 - 110 kHz (PFM) 90 kHz typ. (PFM)')+withstand(3,"1'000",'60','typ')+row('isolation_capacitance_pF',3,'/60/100',1,GEN,'input to output, 100 kHz','Input to Output, 100 kHz, 1 V 60 pF typ. 100 pF max.')+temps(2,85,105)+
    row('cout_max_uF',2,'//33',1,OUT,'largest capacitive load','Capacitive Load 33 uF max.'),lambda i,v,d:iq(2,i,{'3.3':'35','5':'30','12':'13','24':'7'}[i]),P4,P4,
    (lambda i,v:[11.5,7.1 if i=='24' else 6.1,10.2],4,'11.5 (0.45) && 10.2 (0.40) && 6.1 (0.24) for 3.3Vin & 5Vin & 12Vin Models && 7.1 (0.28) for 24Vin Models'),case_name='SIP4',notes=[UNREG])
OLD = 'Rev. July 1, 2026'
iso('ten3','TEN 3','isolated regulated DC-DC module, 3 W, DIP24',codes('TEN 3-',('12','24','48'),('11','12','22')),RANGES,
    noise(2,'','60','Ripple and noise (20 MHz Bandwidth) 60 mVpk-pk max')+row('clock_kHz',2,'/300/',1,GEN,'pulse frequency modulation','Switching frequency 300 kHz typ.')+
    row('isolation_kV',2,'1500//',1e-3,GEN,'DC, input to output, tested 60 s','Input/Output 1’500 VDC')+row('isolation_capacitance_pF',2,'/65/',1,GEN,'input to output','Input/Output 65 pF typ')+
    ambient(2,85,'Operating -40°C to +85°C',GEN)+case(2,100,'Case temperature +100°C max.',GEN),
    lambda i,v,d:row('quiescent_uA',2,f'/{({"12":"20","24":"5","48":"3"})[i]}!/',1e3,IN,'no load, nominal input',f'{i} Vin models {({"12":"20","24":"5","48":"3"})[i]} mA /')+
        row('cout_max_uF',2,typ('//1000' if d else '//4000'),1,OUT,'largest capacitive load'+(' of each output' if d else ''),'dual output models 1000 uF max. (each output)' if d else 'single output models 4000 uF max.'),
    DIP24,DIP24D,([31.8,20.3,10.2],3,'31.8 (1.25) && 20.3 (0.80) && 10.2'),DUAL_PM,OLD,case_name='DIP24')
iso('ten5','TEN 5','isolated regulated DC-DC module, 6 W, DIP24',codes('TEN 5-',('12','24','48'),('11','12','22')),RANGES,
    noise(2,'50','75','Ripple and noise (20 MHz Bandwidth) 50 mVpk-pk typ., 75 mVpk-pk max.')+row('clock_kHz',2,'/300/',1,GEN,'pulse frequency modulation','Switching frequency 300 kHz typ.')+
    row('isolation_kV',2,'1500//',1e-3,GEN,'DC, input to output, tested 60 s','Input/Output 1’500 VDC')+row('isolation_capacitance_pF',2,'/380/',1,GEN,'input to output','Input/Output 380 pF typ')+
    ambient(2,85,'Operating -40°C to +85°C',GEN)+case(2,90,'Case temperature +90°C max.',GEN),
    lambda i,v,d:iq(2,i,{'12':'30','24':'15','48':'8'}[i])+
        row('cout_max_uF',2,typ('//1000' if d else '//6800'),1,OUT,'largest capacitive load'+(' of each output' if d else ''),'dual output models: 1000 uF max. (each output)' if d else 'single output models: 6800 uF max.'),
    DIP24,DIP24D,([31.8,20.3,10.2],3,'31.8 (1.25) && 20.3 && 10.2'),DUAL_PM,OLD,case_name='DIP24')
WIN_IQ = {'24':{'3.3':'50','5':'65','12':'22','±5':'55','±12':'30','±15':'30'},'48':{'3.3':'35','5':'35','12':'15','±5':'35','±12':'17','±15':'17'}}
iso('ten20win','TEN 20WIN','isolated regulated DC-DC module, 20 W, 4:1 input, 2 x 1 inch',codes('TEN 20-',('24','48'),('10','11','12','21','22','23'),'WIN'),{'24':('9','36'),'48':('18','75')},
    row('clock_kHz',4,'360/400/440',1,GEN,'pulse width modulation','Switching Frequency 360 - 440 kHz (PWM) 400 kHz typ. (PWM)')+withstand(4,"1'600","1'500",'max').replace("//1'500","//1500")+temps(3,85,105),
    lambda i,v,d:by_output(WIN_IQ,'3.3')(i,v,d)+cload(2,v,d,{'3.3':"18'000",'5':"9'600",'12':"1'650",'±5':"4'800",'±12':'825','±15':'525'})+
        row('ripple_mV',2,typ('100' if d else '60' if v=='3.3' else '75'),1,OUT,'peak to peak, 20 MHz bandwidth, 0.1 uF at the output'+(', each output' if d else ''),
            f'{v} / -{v} Vout models: 100 / 100 mVp-p typ.' if d else f'{v} Vout models: {"60" if v=="3.3" else "75"} mVp-p typ.'),
    {'1':'VIN+','2':'VIN-','3':'VOUT+','4':'TRIM','5':'VOUT-','6':'CTRL'},{'1':'VIN+','2':'VIN-','3':'VOUT+','4':'COM','5':'VOUT-','6':'CTRL'},([50.8,25.4,10.2],5,'50.8 && 25.4 && 10.2'),case_name='DIP6 (2 x 1 inch)')

# --- Traco Power, AC-DC ------------------------------------------------------------------------------------------------------------
SHEETS['tmps03'] = dict(maker='Traco Power',docs=[('tmps03',TRACO)],series='Traco TMPS 03',summary='isolated AC-DC module, 3 W',drop=SPAN,table=[(1,'Models','{mpn} {vo} VDC {ma} mA {x} mA {eff.typ} %')],
    rows=row('vin_ac_min_V',2,'85//',1,IN,'input voltage range, RMS','85 - 264 VAC')+row('vin_ac_max_V',2,'//264',1,IN,'input voltage range, RMS','85 - 264 VAC')+
         row('no_load_W',2,'//450',1e-3,IN,'no load, 230 V AC','No load & Vin = 230 VAC 450 mW max.')+row('inrush_A',2,'//25',1,IN,'230 V AC','At 230 VAC 25 A max.')+noise(2,'','70','Ripple and Noise 70 mVp-p max.')+
         row('clock_kHz',3,'49/65/81',1,GEN,'pulse width modulation','Switching Frequency 49 - 81 kHz (PWM) 65 kHz typ. (PWM)')+
         row('isolation_kV',3,'3000//',1e-3,GEN,'AC, input to output, tested 60 s',"Input to Output, 60 s 3'000 VAC")+temps(3,70,None,'-25'),
    parts={f'TMPS 03-1{n}':row('cout_max_uF',2,f"//{c.replace(chr(39),'')}",1,OUT,'largest capacitive load',f'{v} VDC model: {c} uF max.') for n,v,c in
           (('03','3.3',"1'200"),('05','5','820'),('09','9','470'),('12','12','330'),('15','15','270'),('24','24','180'))},
    package=('Module 25.4x25.4x16.3mm',[25.4,25.4,16.3],{'1':'N','2':'L','3':'NC','4':'VOUT-','5':'VOUT+'},4,'Outline Dimensions','25.4 (1.00) && 16.3 (0.64)'),gaps={'quiescent_uA':NO_IQ_AC})
TMLM = {'04':(27.0,36.5,17.1,'25','70','27.0 (1.06) && 36.5 && 17.1'),'05':(25.4,50.8,15.16,'20','70','25.4 (1.00) && 50.8 && 15.16'),'10':(27.2,52.4,23.5,'20','150','27.2 (1.07) && 52.4 && 23.5')}
TMLM_C = {'04':{'3.3':'14‘000','5':'8‘000','12':'1‘000','24':'220'},'05':{'3.3':'13‘800','5':'6‘000','12':'1‘400','24':'170'},'10':{'3.3':'75‘000','5':'40‘000','12':'8‘500','24':'1‘200'}}


def tmlm(s,n):
    v = {'03':'3.3','05':'5','12':'12','24':'24'}[n]
    at = f'TMLM {s} models: '
    mv = {'04':{'3.3':'250','5':'200'}.get(v,'100'),'05':{'12':'210','24':'280'}.get(v,'130'),'10':{'12':'210','24':'280'}.get(v,'130')}[s]
    return (row('inrush_A',2,f'//{TMLM[s][3]}',1,IN,'230 V AC, shorter than 2 ms',at+'15 A max / 25 A max.' if s=='04' else 'TMLM 05 & TMLM 10 models: 10 A max / 20 A max.')+
            row('input_full_load_A',2,typ(TMLM[s][4]),1e-3,IN,'full load, 230 V AC',f'{at}{"220" if s=="10" else "110"} mA / {TMLM[s][4]} mA typ.')+
            row('ripple_mV',2,f'//{mv}',1,OUT,'20 MHz bandwidth, 0.1 uF and 47 uF at the output',(f'TMLM 04; {v+".0" if v=="5" else v} VDC models: <{mv} mV' if v in ('3.3','5') else 'TMLM 04; other models: <100 mV') if s=='04' else
                f'TMLM 05 & TMLM 10; {"24" if v=="24" else "12 & 15" if v=="12" else "3.3 & 5.0"} VDC models: <{mv} mV')+
            row('cout_max_uF',3,f'//{TMLM_C[s][v].replace("‘","")}',1,'Max. capacitive load','largest capacitive load',' '.join([f'{v+".0" if v=="5" else v} VDC']+[TMLM_C[x][v] for x in ('04','05','10')]).replace('5.0 VDC 8‘000','5.0 VDC 8‘000')))


SHEETS['tmlm'] = dict(maker='Traco Power',docs=[('tmlm','TMLM Series')],series='Traco TMLM',summary='isolated AC-DC module',
    table=lambda m:[(1,'Models','{mpn} '+('** ' if m[5:7]!='04' else '')+'{w} Watt {vo} VDC / {ma} mA {eff.open} %')],
    rows=row('vin_ac_min_V',2,'90//',1,IN,'input voltage range, RMS','Range 90 - 264 VAC')+row('vin_ac_max_V',2,'//264',1,IN,'input voltage range, RMS','Range 90 - 264 VAC')+
         row('clock_kHz',3,'/132?/',1,GEN,'tolerance 8 kHz','Switching frequency 132 ±8 kHz')+row('isolation_kV',3,'3000//',1e-3,GEN,'AC, input to output, 60 s','Input / Output 3‘000 VAC')+
         ambient(3,60,'Operating -25°C to +60°C',GEN,'operating ambient range from -25 C, with derating'),
    parts={f'TMLM {s}1{n}':tmlm(s,n) for s in TMLM for n in ('03','05','12')},
    package=lambda m:(lambda b:(f'Module {b[1]:g}x{b[0]:g}x{b[2]:g}mm',[b[1],b[0],b[2]],{'1':'NC','2':'VOUT+','3':'VOUT-','4':'NC','5':'L','6':'N','7':'NC'} if m[5:7]=='04' else
                                {'L':'L','N':'N','+VOUT':'VOUT+','-VOUT':'VOUT-'},4,'Outline Dimensions',b[5]))(TMLM[m[5:7]]),gaps={'quiescent_uA':NO_IQ_AC},
    notes=['The series 05 and 10 are marked end of life; their drawing names the pins without numbers.'])


# --- CUI ---------------------------------------------------------------------------------------------------------------------------
CUI_ENV = 'Environmental'


def model(proof,lo,hi,vo,ma,eff,at='lowest',rip=None,note=''):
    """The line of one model on page 1."""
    return (row('vin_min_V',1,f'{lo}//',1,'Model','input voltage range',proof)+row('vin_max_V',1,f'//{hi}',1,'Model','input voltage range',proof)+row('vout_V',1,typ(vo),1,'Model','nominal output',proof)+
            row('iout_max_A',1,f'//{ma}',1e-3,'Model','rated output current',proof)+
            row('efficiency_vin_min_pct' if at=='lowest' else 'efficiency_full_load_pct',1,typ(eff),1,'Model',f'full load, {at} input voltage',proof)+
            (row('ripple_mV',1,f'//{rip}',1,'Model','peak to peak, 20 MHz bandwidth'+note,proof) if rip else ''))


CUI_OUT = ', nominal input, 10 uF electrolytic and 1 uF ceramic capacitor at the output'


def vx(name,series,rev,lines,iq_of,clock_of,size,body):
    """Line: MPN: (lowest input, output, power, ripple, efficiency)."""
    amps = series.split('-')[1]
    SHEETS[name] = dict(maker='CUI Inc',docs=[(name,rev)],series=f'CUI {series}',summary=f'non-isolated step-down module, {float(amps)/1000:g} A, 36 V input, pins of a 78xx',
        rows=row('cout_max_uF',2,'//680',1,'Output','positive output','for positive output applications 680 uF')+ambient(3,85,'see derating curve -40 85 °C',CUI_ENV)+
             row('cin_uF',1,'/22/',1,'Model, note 1','input capacitor, 50 V, required for an input above 30 V','For input voltages higher than 30 Vdc, a 22 uF / 50 V input capacitor is required'),
        parts={m:model(f'24 {lo}~36 {vo} {amps} {w} {rip} {eff}',lo,'36',vo,amps,eff,rip=rip,note=CUI_OUT)+iq_of(vo)+clock_of(vo) for m,(lo,vo,w,rip,eff) in lines.items()},
        package=(f'SIP3 {"x".join(f"{x:g}" for x in size)}mm',size,PINS3,3,'Mechanical',body),gaps={'isolation_kV':NON_ISOLATED},
        notes=['The module can also be wired for a negative output, with less current: page 1 of the sheet.'])


def iq500(high):
    return lambda vo:row('quiescent_uA',2,*(('/5.0/8.0',1e3,'Input','no load, positive output','output models 5.0 8.0 mA' if high==('5','15') else 'output model 5.0 8.0 mA') if vo in high else
                                            ('/0.2/1.5',1e3,'Input','no load, positive output','0.2 1.5 mA')))


def clk500(high):
    return lambda vo:row('clock_kHz',2,*(('750//1250',1,'Output','nominal input, full load',('5 & 15 Vdc output models' if '15' in high else '5 Vdc output model')+' 750 1,250 kHz') if vo in high else
                                         ('550//850',1,'Output','nominal input, full load','550 850 kHz')))


IQ1000 = lambda vo:row('quiescent_uA',2,'/0.1/1',1e3,'Input','no load, positive output','no-load input current positive outputs 0.1 1 mA')
CLK1000 = lambda vo:row('clock_kHz',2,*(('420/520/620',1,'Output','nominal input, full load','3.3/5 Vdc output models 420 520 620 kHz') if small(vo,5) else
                                        ('580/680/780',1,'Output','nominal input, full load','all other models 580 680 780 kHz')))
vx('VX78-500','VX78-500','05/23/2023',{'VX7803-500':('4.75','3.3','1.65','75','86'),'VX7805-500':('6.5','5','2.5','100','90'),'VX78012-500':('15','12','6','75','94'),'VX7815-500':('19','15','7.5','100','95')},
   iq500(('5','15')),clk500(('5','15')),[11.6,7.55,10.16],'dimensions 11.60 x 7.55 x 10.16')
vx('VXO78-500','VXO78-500','05/23/2023',{'VXO7803-500':('4.75','3.3','1.65','75','86'),'VXO7805-500':('6.5','5','2.5','100','90'),'VXO78012-500':('15','12','6','75','94'),'VXO78015-500':('19','15','7.5','75','95')},
   iq500(('5',)),clk500(('5',)),[10.0,7.2,11.0],'dimensions 10.00 x 7.20 x 11.00')
for _n,_l,_b,_p in (('VX78-1000',('VX7803-1000','VX7805-1000','VX78012-1000','VX7815-1000'),[11.5,9.0,17.5],'dimensions 11.50 x 9.00 x 17.50'),
                    ('VXO78-1000',('VXO7803-1000','VXO7805-1000','VXO78012-1000','VXO78015-1000'),[11.5,7.5,17.5],'dimensions 11.50 x 7.50 x 17.50')):
    vx(_n,_n,'03/30/2023',dict(zip(_l,(('6','3.3','3.3','75','90'),('8','5','5','75','93'),('16','12','12','75','96'),('20','15','15','75','96')),strict=True)),IQ1000,CLK1000,_b,_p)
P78_IN = {'3.3':('6','6.6','89','1800','3.3 Vdc output model'),'5':('8','10','92','1000','5 & 6.5 Vdc output models'),'12':('16','24','96','470','12 & 15 Vdc output models')}
SHEETS['P78-2000-S'] = dict(maker='CUI Inc',docs=[('P78-2000-S','09/22/2023')],series='CUI P78-2000-S',summary='non-isolated step-down module, 2 A, 36 V input, pins of a 78xx',
    rows=row('quiescent_uA',2,'/0.1/1',1e3,'Input','no load, nominal input, positive output','all other outputs 0.1 1 mA')+ambient(3,85,'see derating curve -40 85 °C',CUI_ENV),
    parts={m:model(f'24 {P78_IN[v][0]}~36 {v} 2000 {P78_IN[v][1]} 75 {P78_IN[v][2]}',P78_IN[v][0],'36',v,'2000',P78_IN[v][2],'nominal','75',CUI_OUT.replace('10 uF electrolytic and 1 uF ceramic','1 uF ceramic and 10 uF electrolytic'))+
             row('cout_max_uF',2,f'//{P78_IN[v][3]}',1,'Output','largest capacitive load',f'{P78_IN[v][4]} {P78_IN[v][3]} uF')+row('clock_kHz',2,typ(c),1,'Output','full load, input voltage range',p)
           for m,v,c,p in (('P7803-2000-S','3.3','400','all other models 400 kHz'),('P7805-2000-S','5','200','5 Vdc output model 200 kHz'),('P7812-2000-S','12','270','12 Vdc output model 270 kHz'))},
    package=('SIP3 11.5x9x17.5mm',[11.5,9.0,17.5],PINS3,3,'Mechanical','dimensions 11.50 x 9.00 x 17.50'),gaps={'isolation_kV':NON_ISOLATED})
OLD_CUI = 'The maker marks the part discontinued.'
NO_IQ_CUI = 'The sheet states no input current without load.'


def v78(name,series,rev,clk,size,body,parts,rows='',gaps=None,ambiguities=()):
    SHEETS[name] = dict(maker='CUI Inc',docs=[(name,rev)],series=f'CUI {series}',summary='non-isolated step-down module, pins of a 78xx',
        rows=row('clock_kHz',2,typ(clk),1,'Output','full load, input voltage range',f'100% load, input voltage range {clk.replace("/"," ").replace("!","")} kHz')+ambient(2,85,'-40 85 °C',CUI_ENV)+
             row('case_max_C',2,'//100',1,CUI_ENV,'largest case temperature','case temperature 100 °C')+rows,parts=parts,
        package=(f'SIP3 {"x".join(f"{x:g}" for x in size)}mm',size,PINS3,3,'Mechanical',body),gaps={'isolation_kV':NON_ISOLATED,'quiescent_uA':NO_IQ_CUI,**(gaps or {})},notes=[OLD_CUI],ambiguities=list(ambiguities))


def two_eff(lo,hi,proof):
    return row('efficiency_vin_min_pct',1,typ(lo),1,'Model','full load, lowest input voltage',proof)+row('efficiency_vin_max_pct',1,typ(hi),1,'Model','full load, highest input voltage',proof)


def v78_line(lo,hi,vo,ma,lo_eff,hi_eff,rip,proof):
    return vin(1,lo,hi,proof,'Model')+row('vout_V',1,typ(vo),1,'Model','nominal output',proof)+row('iout_max_A',1,f'//{ma}',1e-3,'Model','rated output current',proof)+two_eff(lo_eff,hi_eff,proof)+\
           row('ripple_mV',1,f'//{rip}',1,'Model','peak to peak, 20 MHz bandwidth',proof)


v78('V78-500','V78-500','04/09/2024','280/330!/450',[11.6,7.55,10.16],'(11.6 x 7.55 x 10.16 mm)',
    {f'V78{n}-500':v78_line(lo,hi,v,'500',a,b,'35',f'V78{n}-500* 24 {lo}~{hi} {v} 500 {w} 35 {a} {b}') for n,lo,hi,v,w,a,b in
     (('03','4.75','28','3.3','1.65','80','90'),('05','6.5','32','5.0','2.5','84','93'),('12','15','32','12','6','92','95'))},gaps={'cout_max_uF':NO_CLOAD},
    ambiguities=[dict(kind='document',keys=['efficiency_vin_min_pct','efficiency_vin_max_pct'],used='The columns as printed.',
                      says='The table gives the higher efficiency at the highest input, the tables of V78-1000 and V78-2000 at the lowest, as a step-down converter behaves: the two headings may be exchanged.')])
B3 = 'V7803-10004 V7805-1000 V7806-1000* ... 4.75~28 6.5~32 9~32 ... 3.3 5 6.5 (mA) 1,000 1,000 1,000 (mVp-p) 35 35 35 (%) 90 93 94 (%) 83 88 90'
v78('V78-1000','V78-1000','01/12/2024','280/330!/450',[11.5,9.0,17.5],'dimensions 11.50 x 9.00 x 17.50',
    {'V7803-1000':v78_line('4.75','28','3.3','1000','90','83','35',B3),'V7805-1000':v78_line('6.5','32','5','1000','93','88','35',B3),
     'V7812-1000':v78_line('16','32','12','1000','96','94','35','V7812-10004 24 16~32 12 1,000 35 96 94')},row('cout_max_uF',2,'//1000',1,'Output','largest capacitive load','load capacitance 1,000'))
B2 = 'V7802-2000* V7803-2000* V7805-20003 (Vdc) 12 12 12 (Vdc) 4.75~18 4.75~18 6.5~18 ... (Vdc) 2.5 3.3 5 (mA) 2,000 2,000 2,000 (W) 5 6.6 10 (mVp-p) 45 45 45 (%) 85 87 91 (%) 83 86 88'
v78('V78-2000','V78-2000','01/12/2024','300/340!/380',[11.5,9.0,17.5],'(11.50 x 9.00 x 17.50 mm)',{'V7805-2000':v78_line('6.5','18','5','2000','91','88','45',B2)},gaps={'cout_max_uF':NO_CLOAD},
    ambiguities=[dict(kind='document',keys=['vin_min_V'],says='The model table starts the input range at 6.5 V, the input table on page 2 at 7 V.',used='The model table.')])

CUI_ISO = '{mpn}{note}{vn} {vl}~{vh} {vo} {mamin} {ma} {x} {rip.typ} {eff.typ}'
CUI_ISO_D = '{mpn}{note}{vn} {vl}~{vh} ±{vo} ±{mamin} ±{ma} {x} {rip.typ} {eff.typ}'
CUI_COND = {'rip':'peak to peak, 20 MHz bandwidth, 1 uF ceramic and 10 uF electrolytic capacitor at the output'}
TANTALUM = ', 10 uF tantalum and 1 uF ceramic capacitor at the output'
CUI_MAX = {'PDSE1-S':'peak to peak, nominal input, 20 MHz bandwidth'+TANTALUM,'PDQE30-D':'peak to peak, nominal input, 5 to 100 % load, 20 MHz bandwidth',
           'PYBE30':'peak to peak, nominal input, 5 to 100 % load, 20 MHz bandwidth'+TANTALUM}      # sheets whose ripple column is a maximum
P8 = {'1':'VIN-','2':'VIN+','4':'VOUT-','5':'VOUT+','8':'NC'}


def cui_iso(name,rev,series,summary,parts,rows,package,dual=(),own=lambda m:'',**more):
    def table(m):
        line = CUI_ISO if '-D' not in m[4:] or series=='PDQE30-D' else CUI_ISO_D.replace('±{mamin}','{mamin}') if series=='PYBE30' else CUI_ISO_D
        return [(1,'Model',line.replace('{rip.typ}','{rip.max}'),{'rip':CUI_MAX[series]}) if series in CUI_MAX else (1,'Model',line,CUI_COND)]
    SHEETS[name] = dict(maker='CUI Inc',docs=[(name,rev)],series=f'CUI {series}',summary=summary,table=table,rows=rows,
                        parts={m:own(m) for m in parts},package=package,**more)


ISO_CUI = row('isolation_kV',3,'1500//',1e-3,'Safety and Compliance','DC, input to output, 1 minute','input to output for 1 minute at 1 mA max. 1,500 Vdc')
cui_iso('PDS1-M','06/18/2025','PDS1-M','isolated unregulated DC-DC module, 1 W, surface mount',('PDS1-S3-S5-M','PDS1-S5-S3-M','PDS1-S5-S5-M','PDS1-S5-S12-M','PDS1-S5-D5-M','PDS1-S5-D12-M','PDS1-S12-S5-M','PDS1-S12-S12-M'),
    row('clock_kHz',2,'/100/',1,'Output','full load, nominal input','switching frequency 100% load, nominal input voltage 100 kHz')+ISO_CUI+row('isolation_capacitance_pF',3,'/20/',1,'Safety and Compliance','input to output, 100 kHz','20 pF')+
    ambient(3,105,'see derating curve -40 105 °C',CUI_ENV),
    lambda m:('SMD-7 15.24x8.3x7.25mm',[15.24,8.3,7.25],{'1':'VIN-','2':'VIN+','4':'COM','5':'VOUT-','7':'VOUT+','10':'NC'},4,'Mechanical','dual output models: 15.24 x 8.30 x 7.25') if '-D' in m[4:] else
             ('SMD-5 12.7x8.3x7.25mm',[12.7,8.3,7.25],P8,4,'Mechanical','single output models: 12.7 x 8.30 x 7.25'),
    gaps={'quiescent_uA':NO_IQ_CUI,'cout_max_uF':'The sheet names largest output capacitors only in its application circuit.'},notes=[UNREG,'The outline with the pins is 11.2 mm wide.'])
cui_iso('PDS2-M','04/05/2024','PDS2-M','isolated unregulated DC-DC module, 2 W, surface mount',('PDS2-S5-S3-M','PDS2-S5-S5-M','PDS2-S5-S12-M','PDS2-S12-S5-M','PDS2-S24-S5-M'),
    row('clock_kHz',2,'/100/',1,'Output','full load, nominal input','switching frequency 100% load, nominal input voltage 100 kHz')+
    row('isolation_kV',2,'1500//',1e-3,'Safety and Compliance','DC, input to output, 1 minute','input to output for 1 minute at 1 mA max. 1,500 Vdc')+ambient(3,105,'see derating curve -40 105 °C',CUI_ENV),
    ('SMD-5 12.7x11.2x7.25mm',[12.7,11.2,7.25],P8,4,'Mechanical','dimensions 12.70 x 11.20 x 7.25'),
    gaps={'quiescent_uA':NO_IQ_CUI,'cout_max_uF':'The sheet names largest output capacitors only in its application circuit.'},notes=[UNREG,'The body width of 11.2 mm includes the pins; the drawing shows the case 8.3 mm wide.'])


PDSE_IN = {'PDSE1-S3-S5-S':('389','all other output models 389 mA'),'PDSE1-S5-S3-S':('286','3.3, 5 Vdc output models 286 mA'),'PDSE1-S5-S5-S':('286','3.3, 5 Vdc output models 286 mA'),
           'PDSE1-S5-S12-S':('254','5 Vdc input models 9, 12 Vdc output models 254 mA'),'PDSE1-S12-S5-S':('110','12 Vdc input models 5, 9, 12 Vdc output models 110 mA'),
           'PDSE1-S12-S12-S':('110','12 Vdc input models 5, 9, 12 Vdc output models 110 mA'),'PDSE1-S24-S5-S':('58','5 Vdc output models 58 mA')}


def pdse(m):
    v = m.split('-')[2][1:]
    c,p = {'3':('2400','3.3, 5 Vdc output models 2,400 uF'),'5':('2400','3.3, 5 Vdc output models 2,400 uF'),'12':('560','12, 15 Vdc output models 560 uF')}[v]
    return (row('clock_kHz',3,*(('/220/',1,'Output','full load, nominal input','3.3 Vdc input models 220 kHz') if '-S3-S' in m[:9] else ('/270/',1,'Output','full load, nominal input','all other input models 270 kHz')))+
            row('cout_max_uF',3,f'//{c}',1,'Output','largest capacitive load',p)+row('input_full_load_A',2,f'//{PDSE_IN[m][0]}',1e-3,'Input','full load',PDSE_IN[m][1]))


cui_iso('PDSE1-S','03/08/2024','PDSE1-S','isolated unregulated DC-DC module, 1 W, SIP4',('PDSE1-S3-S5-S','PDSE1-S5-S3-S','PDSE1-S5-S5-S','PDSE1-S5-S12-S','PDSE1-S12-S5-S','PDSE1-S12-S12-S','PDSE1-S24-S5-S'),
    row('isolation_kV',3,'1500//',1e-3,'Safety and Compliance','DC, input to output, 1 minute','input to output for 1 minute at 1 mA 1,500 Vdc')+row('isolation_capacitance_pF',3,'/20/',1,'Safety and Compliance','input to output, 100 kHz','20 pF')+
    ambient(3,105,'see derating curves -40 105 °C',CUI_ENV),('SIP4 11.6x6x10.16mm',[11.6,6.0,10.16],P4,7,'Mechanical','dimensions 11.60 x 6.00 x 10.16'),own=pdse,gaps={'quiescent_uA':'Only the best of the series is printed: "no load input current as low as 5 mA" on page 1.'},notes=[UNREG])
cui_iso('PDQE30-D','11/13/2024','PDQE30-D','isolated regulated DC-DC module, 30 W, 4:1 input, 1 x 1 inch',('PDQE30-Q48-S5-D','PDQE30-Q48-S12-D','PDQE30-Q48-S15-D','PDQE30-Q48-S24-D'),
    row('quiescent_uA',2,'/8/15',1e3,'Input','no load, nominal input','current nominal input voltage (full load/no load) 710/8 735/15 mA')+row('clock_kHz',2,'/270/',1,'Output','pulse width modulation','switching frequency PWM mode 270 kHz')+
    row('isolation_kV',3,'1500//',1e-3,'Safety and Compliance','DC, input to output, 1 minute','input-output electric strength test for 1 minute 1500 Vdc')+row('isolation_capacitance_pF',3,'/2000/',1,'Safety and Compliance','input to output, 100 kHz','2000 pF')+
    ambient(3,85,'-40 85 °C',CUI_ENV),('DIP6 (1 x 1 inch) 25.4x25.4x11.7mm',[25.4,25.4,11.7],{'1':'CTRL','2':'VIN-','3':'VIN+','4':'VOUT+','5':'TRIM','6':'VOUT-'},5,'Mechanical','dimensions 25.40 × 25.40 × 11.70 mm'),
    gaps={'cout_max_uF':NO_CLOAD})
PYBE_C = {'S5':('10000','3.3, 5 Vdc output models 10,000 uF'),'S12':('2700','12 Vdc output models 2,700 uF'),'S24':('680','24, ±15 Vdc output models 680 uF'),'D12':('1250','±12 Vdc output models 1,250 uF'),
          'D15':('680','24, ±15 Vdc output models 680 uF')}


def pybe(m):
    _,q,o = m.split('-')
    ma,p = {'Q24':{'S5':('100','5 Vdc output models 1488/100 mA')},'Q48':{'S5':('35','5 Vdc output models 735/35 mA')}}[q].get(o) or {'Q24':('16','all other models 1488/16 MA'),'Q48':('10','all other models 744/10 mA')}[q]
    return row('quiescent_uA',2,f'//{ma}',1e3,'Input','no load, nominal input',p)+row('cout_max_uF',2,f'//{PYBE_C[o][0]}',1,'Output','largest capacitive load'+(' of each output' if o[0]=='D' else ''),PYBE_C[o][1])


cui_iso('PYBE30','11/10/2023','PYBE30','isolated regulated DC-DC module, 30 W, 4:1 input, 2 x 1 inch',[f'PYBE30-{q}-{o}' for q in ('Q24','Q48') for o in ('S5','S12','S24','D12','D15')],
    row('clock_kHz',3,'/300/',1,'Output','full load; falls below half load','PWM mode 300 kHz')+row('isolation_kV',3,'1500//',1e-3,'Safety and Compliance','DC, input to output, 1 minute','input to output for 1 minute at 1 mA 1,500 Vdc')+
    row('isolation_capacitance_pF',3,'/2000/',1,'Safety and Compliance','input to output, 100 kHz','2,000 pF')+ambient(4,80,'see derating curves -40 80 °C',CUI_ENV),
    lambda m:('DIP6 (2 x 1 inch) 50.8x25.4x11.8mm',[50.8,25.4,11.8],{'1':'VIN+','2':'VIN-','3':'CTRL','4':'VOUT-','5':'COM','6':'VOUT+'} if '-D' in m else {'1':'VIN+','2':'VIN-','3':'CTRL','4':'TRIM','5':'VOUT-','6':'VOUT+'},
              5,'Mechanical','board mount: 50.80 x 25.40 x 11.80'),own=pybe)
CAPS = {'PBO-3C':{'3':'820','5':'680','12':'470','24':'200'},'PBO-5C':{'3':'2,200','5':'1,500','12':'470','24':'100'}}
for _n,_rev,_w,_i,_k,_b,_t in (('PBO-3C','04/04/2024','3 W','23','3000',[26.4,12.58,11.0],'26.40 x 12.58 x 11.00'),('PBO-5C','02/23/2023','5 W','40','3600',[26.4,14.73,11.0],'26.40 x 14.73 x 11.00')):
    SHEETS[_n] = dict(maker='CUI Inc',docs=[(_n,_rev)],series=f'CUI {_n}',summary=f'isolated AC-DC module, {_w}, open frame',table=[(1,'Model','{mpn} {vo} {x} {a} {x} {rip.typ} {eff.typ}',{'rip':'peak to peak, full load, nominal input, 20 MHz bandwidth, in the application circuit of the sheet'})],
        rows=row('vin_ac_min_V',2,'85//',1,'Input','input voltage range, RMS','ac input 85 305 Vac')+row('vin_ac_max_V',2,'//305',1,'Input','input voltage range, RMS','ac input 85 305 Vac')+
             row('inrush_A',2,typ(_i),1,'Input','230 V AC',f'at 230 Vac {_i} A')+row('no_load_W',2,'//0.15',1,'Input','no load, 230 V AC','no load power consumption at 230 Vac 0.15 W')+
             row('isolation_kV',2,f'{_k}//',1e-3,'Safety and Compliance','AC, input to output, 1 minute',f'{int(_k):,} Vac')+ambient(3,85,'-40 85 °C',CUI_ENV),
        parts={f'{_n}-{v}':row('cout_max_uF',2,f'//{c.replace(",","")}',1,'Output','largest capacitive load',f'{"3.3" if v=="3" else v} Vdc output models {c} uF') for v,c in CAPS[_n].items()},
        package=(f'SIP6 {"x".join(f"{x:g}" for x in _b)}mm',_b,{'1':'L','2':'N','3':'BULK+','4':'BULK-','5':'VOUT-','6':'VOUT+'},4,'Mechanical',_t),
        gaps={'quiescent_uA':NO_IQ_AC,'clock_kHz':'The sheet states no switching frequency.'},notes=['Needs an external high-voltage bulk capacitor between pins 3 and 4.'])
SHEETS['PSK-S20C'] = dict(maker='CUI Inc',docs=[('PSK-S20C','06/30/2023')],series='CUI PSK-S20C',summary='isolated AC-DC module, 20 W',table=[(1,'Model','{mpn} {vo} {x} {a} {w} {rip.max} {eff.typ}',{'eff':'full load, 230 V AC','rip':'peak to peak, full load, nominal input, 20 MHz bandwidth, 1 uF ceramic and 10 uF electrolytic capacitor at the output'})],
    rows=row('vin_ac_min_V',2,'85//',1,'Input','input voltage range, RMS','85 264 Vac')+row('vin_ac_max_V',2,'//264',1,'Input','input voltage range, RMS','85 264 Vac')+row('inrush_A',2,'/36!/',1,'Input','230 V AC','at 230 Vac 36 A')+
         row('input_full_load_A',2,'//260',1e-3,'Input','full load, 230 V AC','at 230 Vac 260 mA')+row('no_load_W',2,'//0.5',1,'Input','no load','no load power consumption 0.5 W')+
         row('clock_kHz',2,'/100!/',1,'Output','switching frequency','100 kHz')+row('isolation_kV',2,'4000//',1e-3,'Safety and Compliance','AC, input to output, 1 minute','input to output for 1 minute, 5 mA 4,000 Vac')+
         ambient(3,70,'-40 70',CUI_ENV),
    parts={f'PSK-S20C-{v}':row('cout_max_uF',2,f'//{c.replace(",","")}',1,'Output','largest capacitive load',p) for v,c,p in (('12','3,000','12 Vdc output models 3,000 uF'),('24','800','24 Vdc output models 800 uF'))},
    package=('Module 53.8x28.8x23.5mm',[53.8,28.8,23.5],{'1':'N','2':'L','3':'VOUT-','4':'VOUT+'},5,'Mechanical','board mount: 53.80 x 28.80 x 23.50'),
    gaps={'quiescent_uA':NO_IQ_AC},notes=[OLD_CUI])

# --- series that boards name with one or two parts -----------------------------------------------------------------------------------
TDN_P = {'1':'VIN+','2':'VIN-','4':'CTRL','5':'NC','6':'VOUT-','7':'VOUT+'}
iso('tdn5wi','TDN 5WI','isolated regulated DC-DC module, 5 W, 4:1 input, DIP8',codes('TDN 5-',('09','24','48'),('10','11','12','13','15','22','23'),'WI'),
    {'09':('4.5','13.2'),'24':('9','36'),'48':('18','75')},
    noise(2,'75','','20 MHz Bandwidth 75 mVp-p typ.')+row('clock_kHz',3,'100//',1,GEN,'pulse frequency modulation, least value; the sheet states no upper end','Switching Frequency 100 kHz min. (PFM)')+
    withstand(3,"1'600",'50','max')+temps(3,75,105),
    lambda i,v,d:iq(2,i,{'9':'80','24':'30','48':'15'}[i])+cload(2,v,d,{'3.3':"4'400",'5':"2'200",'12':"1'220",'15':"1'000",'24':'470','±12':'680','±15':'440'}),
    TDN_P,{**TDN_P,'5':'VOUT-','6':'COM'},([13.2,9.1,10.2],4,'13.2 (0.52) && 9.1 (0.36) && 10.2 (0.40)'),case_name='DIP8',code='TDN 5-(.*)',match='(?i)TDN.?5.?{0}'+END)
THM_P = {'1':'VIN+','23':'VIN-','24':'VIN-'}
iso('thm10','THM 10','isolated regulated DC-DC module, 10 W, reinforced insulation, DIP24',codes('THM 10-',('05','12','24','48'),('10','11','12','15','22')),RANGES,
    row('clock_kHz',4,'270/300/330',1,GEN,'pulse width modulation','Switching Frequency 270 - 330 kHz (PWM) 300 kHz typ. (PWM)')+row('isolation_kV',4,'5000//',1e-3,GEN,'AC, input to output, tested 60 s',"Input to Output, 60 s 5'000 VAC")+
    row('isolation_capacitance_pF',4,'/12/17',1,GEN,'input to output, 100 kHz','12 pF typ. 17 pF max.')+temps(4,90,105),
    lambda i,v,d:iq(2,i,{'5':'20','12':'10','24':'6','48':'4'}[i])+cload(3,v,d,{'3.3':"3'000",'5':"2'500",'12':'430','24':'125','±12':'250'})+
        row('ripple_mV',3,typ({'3.3':'30','5':'30','12':'40','24':'50'}[v]),1,OUT,f'peak to peak, 20 MHz bandwidth, {"4.7" if v=="24" else "10"} uF X7R at the output'+(', each output' if d else ''),
            f'{v} / -{v} Vout models: 40 / 40 mVp-p typ.' if d else f'{v} Vout models: {({"3.3":"30","5":"30","12":"40","24":"50"})[v]} mVp-p typ.'),
    {**THM_P,'12':'VOUT-','13':'VOUT+'},{**THM_P,'11':'COM','13':'VOUT-','15':'VOUT+'},([31.8,20.3,10.5],6,'31.8 (1.25) && 20.3 (0.80) && 10.5 (0.41)'),rev='October 28, 2026',at=lambda i:2 if i=='48' else 1,case_name='DIP24',
    code='THM 10-(.*)',match='(?i)THM.?10.?{0}'+END,notes=['Pins of the standard version. The optional versions with remote control or an adjustable output have other pins.'])
TMR2_IQ = {'5':{'3.3':'35','5':'35','12':'40','±5':'40','±12':'40','±15':'40'},'12':{'3.3':'20','5':'20','12':'20','±5':'30','±12':'30','±15':'30'}}
iso('tmr2','TMR 2','isolated regulated DC-DC module, 2 W, SIP8',codes('TMR ',('05','12','24','48'),('10','11','12','22')),RANGES,
    noise(2,'50','','20 MHz Bandwidth 50 mVp-p typ.')+row('clock_kHz',3,'100//650',1,GEN,'ringing choke converter','Switching Frequency 100 - 650 kHz (RCC)')+withstand(3,"1'600",'200','max')+temps(3,92,100),
    lambda i,v,d:(by_output(TMR2_IQ,'3.3')(i,v,d) if i in TMR2_IQ else iq(2,i,{'24':'15','48':'8'}[i]))+cload(2,v,d,{'3.3':"2'200",'5':"1'000",'12':'170','±12':'100'})+
        row('input_full_load_A',2,f'//{({"5":"645","12":"242","24":"117","48":"62"})[i]}',1e-3,IN,'full load, nominal input, largest of the models',f'{i} Vin models: {({"5":"645","12":"242","24":"117","48":"62"})[i]} mA max.'),
    {**TMR_P,'5':'NC','8':'NC'},{**TMR_P,'5':'NC','7':'COM','8':'VOUT-'},([21.8,9.1,11.2],5,'21.8 (0.86) && 9.1 (0.36) && 11.2 (0.44)'),case_name='SIP8')
iso('tmr6','TMR 6','isolated regulated DC-DC module, 6 W, SIP8',codes('TMR 6-',('05','12','24','48'),('10','11','12','15','22')),RANGES,
    noise(2,'50','','20 MHz Bandwidth 50 mVp-p typ.')+row('clock_kHz',3,'100//',1,GEN,'ringing choke converter, least value; the sheet states no upper end','Switching Frequency 100 kHz min. (RCC)')+
    withstand(3,"1'600",'50','max')+temps(3,78,105),
    lambda i,v,d:iq(2,i,{'5':'105','12':'55','24':'28','48':'14'}[i])+cload(2,v,d,{'3.3':"6'600",'5':"3'300",'12':"1'600",'24':'680','±12':'900'}),
    {**TMR_P,'5':'NC','8':'NC'},{**TMR_P,'5':'NC','7':'COM','8':'VOUT-'},([21.8,9.1,11.2],4,'21.8 (0.86) && 9.1 (0.36) && 11.2 (0.44)'),case_name='SIP8')
TEP_IN = {'24':('9','36','25',{'12':"10'000",'24':"2'500"}),'48':('18','75','20',{'12':"10'800",'24':"2'700"})}
iso('tep160wir','TEP 160WIR','isolated regulated DC-DC module, 160 W, 4:1 input, half brick',codes('TEP 160-',('24','48'),('12','15'),'WIR'),{k:v[:2] for k,v in TEP_IN.items()},
    row('clock_kHz',4,'225/250/275',1,GEN,'pulse width modulation','Switching Frequency 225 - 275 kHz (PWM) 250 kHz typ. (PWM)')+row('isolation_kV',5,'3000//',1e-3,GEN,'AC, input to output, tested 60 s',"Input to Output, 60 s 3'000 VAC")+
    row('isolation_capacitance_pF',5,'//2500',1,GEN,'input to output, 100 kHz',"Input to Output, 100 kHz, 1 V 2'500 pF max.")+temps(4,75,115),
    lambda i,v,d:iq(2,i,TEP_IN[i][2])+row('cout_max_uF',3,'//'+TEP_IN[i][3][v].replace("'",''),1,OUT,'largest capacitive load',f'{i} Vin input 3.3 Vout models: ... {v} Vout models: {TEP_IN[i][3][v]} uF max.')+
        row('ripple_mV',2,typ('//200' if v=='24' else '//100'),1,OUT,'peak to peak, 20 MHz bandwidth, '+('4.7 uF X7R' if v=='24' else '1 uF X7R and 25 uF polymer')+' at the output',f'{v} Vout models: {"200" if v=="24" else "100"} mVp-p max.'),
    {'1':'VIN-','2':'CASE','3':'CTRL','4':'VIN+','5':'VOUT-','6':'SENSE-','7':'TRIM','8':'SENSE','9':'VOUT+','10':'SYNC'},{},([61.0,57.9,12.7],6,'61.0 (2.4) && 57.9 (2.28) && 12.7'),case_name='Half brick',
    notes=['Pin 10 (synchronisation) is fitted on demand only.'])
SHEETS['tep160wir']['table'] = [(1,'Models','{mpn} {vo} VDC ({any}) {ma} mA {eff.typ} %')]
SHEETS['ri'] = dict(maker='RECOM',docs=[('ri','REV.: 2/2024')],series='RECOM RI',summary='isolated unregulated DC-DC module, 2 W, SIP4',code='(.*)',match='(?i){0}'+END,
    rows=clock(2,'20/50/85')+row('ripple_mV',2,'//200',1,BASIC,'peak to peak, 20 MHz bandwidth','Output Ripple and Noise 20MHz BW 200mVp-p')+
         row('isolation_kV',3,'1//',1,'Protections','DC, input to output, tested 1 s','tested for 1 second 1kVDC')+
         row('isolation_capacitance_pF',3,'30//85',1,'Protections','input to output','Isolation Capacitance 30pF min./ 85pF max.')+
         ambient(4,85,'(see graph) -40°C to +85°C','Environmental','operating ambient range from -40 C, full load'),
    parts={f'RI-{i}{o}S':tolerance(2,v,10,'Input Voltage Range ±10%',BASIC,1,p)+row('vout_V',1,typ(o.lstrip('0')),1,'Selection Guide','nominal output, not regulated',p)+
           row('iout_max_A',1,f'//{ma}',1e-3,'Selection Guide','rated output current',p)+pct_range(1,eff,'Selection Guide','full load, nominal input',p)+
           row('cout_max_uF',1,f'//{c}',1,'Selection Guide','largest capacitive load, start within 1 s',p)
           for o,ma,eff,c in (('05','400','78-83','1200'),('12','167','80-85','680'),('15','133','80-85','680')) for i,v in (('05','5'),('12','12'),('24','24'))
           for p in (f'RI-xx{o}S (3) 5, 12, 15, 24 {o.lstrip("0")} {ma} {eff} {c}',)},
    package=('SIP4 11.5x7.6x10.2mm',[11.5,7.6,10.2],SIP4,4,'Dimension and Physical Characteristics','Dimension (LxWxH) 11.5 x 7.6 x 10.2mm'),gaps={'quiescent_uA':NO_IQ},notes=[UNREG])
RAC_RIPPLE = 'The sheet states only a share: 1 % of the nominal output voltage.'
RAC_ROW = '{mpn} {acl}-{ach} {vo} {ma} {eff.typ} {cout}'
SHEETS['rac04k'] = dict(maker='RECOM',docs=[('rac04k','REV.: 3/2021')],series='RECOM RAC04-K/277',summary='isolated AC-DC module, 4 W',table=[(1,'Selection Guide',RAC_ROW)],code='(.*)/277',match='(?i){0}.?277'+END,
    rows=clock(2,'/130/','full load','Internal Operating Frequency full load 130kHz')+row('no_load_W',1,'/100/150',1e-3,BASIC,'no load','No load Power Consumption 80-305VAC, 50/60Hz 100mW 150mW')+
         row('inrush_A',1,'//20',1,BASIC,'cold start at 25 C, 230 V AC','230VAC 20A')+row('input_full_load_A',1,'//100',1e-3,BASIC,'full load, 230 V AC','230VAC 100mA')+
         row('isolation_kV',4,'4//',1,'Protections','AC, input to output, 1 minute','4kVAC')+row('isolation_capacitance_pF',4,'//100',1,'Protections','input to output, 100 kHz','100kHz, 0.1V 100pF max.')+
         ambient(5,90,'refer to “Derating Graph“ -40°C to +90°C','Environmental')+case(5,100,'Maximum Case Temperature +100°C','Environmental'),
    parts={f'RAC04-{v}SK/277':'' for v in ('3.3','05','12','15','24')},
    package=('Module 36.7x27.2x17.4mm',[36.7,27.2,17.4],{'1':'NC','2':'N','3':'L','4':'NC','5':'VOUT-','6':'VOUT+'},7,'Dimension and Physical Characteristics','Dimension (LxWxH) 36.7 x 27.2 x 17.4mm'),
    gaps={'quiescent_uA':NO_IQ_AC,'ripple_mV':RAC_RIPPLE})
SHEETS['rac10k'] = dict(maker='RECOM',docs=[('rac10k','REV.: 9/2023')],series='RECOM RAC10-K/277',summary='isolated AC-DC module, 10 W',code='(.*)/277',match='(?i){0}.?277'+END,
    table=lambda m:[(1,'Selection Guide','{mpn} {acl}-{ach} ±{vo} ±{ma} {eff.typ} ±{cout}' if 'DK' in m else RAC_ROW,{'cout':'largest capacitive load of each output','ma':'rated current of each output','vo':'each of two outputs of opposite sign'} if 'DK' in m else {})],
    rows=row('clock_kHz',2,'//100',1,BASIC,'internal operating frequency','Internal Operating Frequency 100kHz')+row('no_load_W',2,'/150/250',1e-3,BASIC,'no load','No load Power Consumption 150mW 250mW')+
         row('inrush_A',2,'//30',1,BASIC,'230 V AC','230VAC 30A')+row('input_full_load_A',2,'//210',1e-3,BASIC,'full load, 230 V AC','230VAC 210mA')+
         row('isolation_kV',5,'4//',1,'Protections','AC, input to output, 1 minute','Isolation Voltage tested for 1 minute 4kVAC')+row('isolation_capacitance_pF',5,'//100',1,'Protections','input to output, 100 kHz','100kHz/0.1V 100pF max.')+
         ambient(5,80,'refer to line derating -40°C to +80°C','Environmental')+case(5,100,'Maximum Case Temperature +100°C','Environmental'),
    parts={f'RAC10-{v}K/277':row('ripple_mV',2,'/60/',1,BASIC,'peak to peak, 20 MHz bandwidth, 0.1 uF and 10 uF at the output','3.3Vout, 5Vout 60mVp-p') if v in ('3.3S','05S') else '' for v in ('3.3S','05S','12S','15S','18S','24S','12D','15D')},
    package=lambda m:('Module 52.5x27.4x23mm',[52.5,27.4,23.0],{'1':'N','2':'L',**({'3':'VOUT-','4':'COM'} if 'DK' in m else {'4':'VOUT-'}),'5':'VOUT+'},6,'Dimension and Physical Characteristics (pins: p. 7)','Dimension (LxWxH) 52.5 x 27.4 x 23.0mm'),
    gaps={'quiescent_uA':NO_IQ_AC,'ripple_mV':RAC_RIPPLE})
