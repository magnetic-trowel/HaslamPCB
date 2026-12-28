# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Declarations of the power inductor data sheets that partgen_inductor_table.py reads (see there). Bodies and land patterns were read from the rendered drawing pages."""
import re

# Parts kept whatever the thinning says: those that published board designs name, and any that a design needs (add a name here to bring a part back).
NAMED = set('''
    13R223C 5252-RC ASPI-0628-3R9M-T1 B82464P4105M000 CBC3225T100KR CBC3225T220KR CD54NP-180MC CDRH4D28NP-2R2NC DO1813H-332MLD ECS-MPI4040R3-3R3-R
    ECS-MPI4040R4-6R8-R ECS-MPIP0420-3R3MC ECS-MPIP0420-6R8MC ETQP3M1R5KVP ETQP3M2R2HFP ETQP4M100KFM ETQP4M150KFN ETQP4M2R2KVC SDR0403-4R7ML SDR0503-103JL
    SRN3015-100M SRN8040-100M SRN8040-3R6Y SRP1265A-150M SRP1265A-6R8M SRP1770TA-220M SRR1208-330YL SRR6038-100Y SRR6038-5R0Y TYS5020100M-10 TYS5040470M-10
    TYS50406R8M-10
'''.split())

SHEETS = []


def _sumida(kind,cols,body,lands,current,freq,temps=None,dcr='ohm',amp=1.,box='[CB]?',of='initial',max_mm=None,shape='smd',names=None,stamp=True,ta=20,**extra):
    """One Sumida type sheet. current: ('rated', drop %, rise K) or ('two', drop %, rise K); lands: (overall, gap, width across) or the reason why none are given;
    temps: the hot temperature of the second saturation column. The page's own temperature range, weight and shielding are read from its text."""
    def read(text,plain):
        first = plain[0]
        near = lambda what:re.search(what+r':?-?([\d]+)℃?[～~]℃?\+(\d+)',first)
        op,st = near(r'[Oo]peratingtemperaturerange:?-?') ,near(r'[Ss]toragetemperaturerange:?-?')
        kind_of = re.search(r'Magnetically(un)?shielded',first)
        mass = re.search(r'[Pp]roductweight:?([\d.]+)(mg|g)\(Ref',first)
        if not (op and st and kind_of):
            raise ValueError(f'{kind}: page 1 lacks its temperature ranges or the shielding')
        facts = dict(temperature_min_C=(dict(min=-float(op[1])),'p. 1, Operating temperature range',"including the coil's own temperature rise"),
                     temperature_max_C=(dict(max=float(op[2])),'p. 1, Operating temperature range',"including the coil's own temperature rise"),
                     storage_temperature_C=(dict(min=-float(st[1]),max=float(st[2])),'p. 1, Storage temperature range','storage'))
        if mass:
            facts['mass_g'] = (dict(typ=float(f"{float(mass[1])*(1e-3 if mass[2]=='mg' else 1):.6g}")),'p. 1, Product weight','reference value')
        drum = 'ferrite drum core ' if 'Ferritedrumcoreconstruction' in first else ''
        tech = f"magnetically {'un' if kind_of[1] else ''}shielded {drum}{'radial leaded ' if shape!='smd' else ''}power inductor"
        whole = ''.join(plain)
        drop,rise = current[1:]
        want = {10:r'(decreases(to)?90%|decreasesto90%)',20:'decreasesto80%',25:'25%lower|decreasesto75%',30:'over30%|over70%',35:'decreasesto65%'}[drop if not callable(drop) else 35]
        if not re.search(want,whole) or not re.search(rf'[△ΔT][tT][=＝]?{rise}℃|{rise}℃,whicheveris',whole):
            raise ValueError(f'{kind}: the notes do not define the current as declared')
        if (of=='nominal')!=('nominal' in whole):
            raise ValueError(f'{kind}: nominal or initial inductance')
        series = names or kind
        dated = {re.sub(' ','',v) for page in text for v in re.findall(r'(?:Ver\.|Revised:) ?([-\w]+)',page)}
        if len(dated)>1:
            raise ValueError(f'{kind}: several revisions {dated}')
        return dict(facts=facts,tech=tech,revision=f'Sumida {kind} type data sheet, '+(f'revision date {dated.pop()}' if dated else 'no revision printed'),family=f"Sumida {series}, {tech} ({kind} data sheet)")
    lands_ok = isinstance(lands,tuple)
    way,drop,rise = current
    size = f'body {body[0]:g} × {body[1]:g} mm nominal, height {body[2]:g} mm max' if shape=='smd' else shape
    left = 'initial' if of=='initial' else 'nominal'
    base = lambda g:f'{100-(drop(g) if callable(drop) else drop)} % of its {left} value'
    s = dict(id=f'sumida-{kind}',file=f'ind/sumida-{kind}.pdf',maker='Sumida',series=names or kind,read=read,
             name=rf"(?P<series>{(names or kind)}(?:NP|HF)?)-(?P<code>\d+R\d|\d{{3}}|R\d\d)(?P<tol>[KLMN]){box}\S*",
             cols=(['skip'] if stamp else [])+['L','tol']+cols,unit=dict(dcr=1000. if dcr=='ohm' else 1.,amp=amp),freq=freq,freqcol='note 1 (measuring frequency)',of=of,ta=ta,dcr_ta=ta,figures=True,quiet=r'\d+\. ?[A-Z\d]+NP|1\.? ?104|\d+\. 104',
             package=(f"{re.sub('^[A-Z-]+','',kind)} ({body[0]:g} x {body[1]:g} mm, {kind})" if shape=='smd' else f'radial ({body[0]:g} mm body, {kind})'),
             body=body,lands=lands if lands_ok else None,nolands='' if lands_ok else lands,
             dim=f"p. 1 Dimensions: {size} (body_mm: length and width nominal, height maximum)"+(' and Land Pattern (the terminal axis is put on x)' if lands_ok else ''),
             
             heads=dict(L='Inductance',dcr_mohm='D.C.R.',isat_A='Saturation current (note 2)',isat_rated_A='Saturation current (note 2)',**{f'isat_{r}{temps}C_A':f'Saturation current at {temps} °C (note 2)' for r in ('','rated_') if temps},irms_A='Temperature rise current (note 3)',irms_rated_A='Temperature rise current (note 3)',rated_current_A='Rated current (note 2)'))
    if way=='rated':
        s.update(rated=f'DC current at which the inductance falls to {base(None)} or the temperature rise is {rise} °C, whichever is lower; Ta = {ta} °C (note 2)',rated_drop=drop,rated_rise=rise,why=f'the lower of {drop} % inductance drop and {rise} °C rise')
    else:
        s.update(drop=drop,rise=rise)
    if temps:
        paired = any(c.startswith('isat_rated') for c in cols)          # only the paired columns are headed Max. and Typ.
        s['conds'] = {k:lambda g,typ=paired and 'typ' in c:f'DC current at which the inductance falls to {base(g)}, at {temps} °C'+('; typical' if typ else '; column not marked typ or max' if not paired else '')
                      for c in cols for k in [c.split('.')[0]] if re.fullmatch(r'isat_(rated_)?\d+C_A',k)}
    s.update(extra)
    SHEETS.append(s)


# rated current: the lower of the saturation and the heating current
ONE,MT = ['dcr.max'],['dcr.max','dcr.typ']
MHZ = ((99,2520),(1e5,1))
MHZ2 = ((9.9,7960),(99,2520),(1e5,1))
for kind,body,lands,cols,unit,freq in (
        ('CD43',(4.5,4.0,3.5),(5.0,1.5,4.5),ONE,'mohm',MHZ2),
        ('CD54',(5.8,5.2,4.85),(6.0,1.7,5.5),ONE,'ohm',MHZ),
        ('CD73',(7.8,7.0,4.0),(8.0,2.0,7.5),MT,'mohm',MHZ),
        ('CD75',(7.8,7.0,5.5),(8.0,2.0,7.5),ONE,'ohm',MHZ),
        ('CR43',(4.5,4.0,3.5),(5.0,1.5,4.5),ONE,'ohm',MHZ2),
        ('CR54',(5.8,5.2,4.85),(6.0,1.7,5.5),ONE,'ohm',MHZ2),
        ('CR75',(7.8,7.0,5.5),(8.0,2.0,5.5),ONE,'ohm',MHZ2),
        ('CR105',(10.0,9.0,5.8),(10.0,2.5,9.5),ONE,'ohm',MHZ2)):
    _sumida(kind,cols+['rated.max'],body,lands,('rated',10,40),freq,dcr=unit)
_sumida('CD105',['dcr.max','rated.max'],(10.0,9.0,5.8),(10.0,2.5,9.5),('rated',10,40),MHZ,stamp=False)
_sumida('CD104',MT+['rated.max','srf.typ'],(10.0,9.0,4.5),(10.0,2.5,9.5),('rated',10,40),MHZ,dcr='mohm',figures=False,srf_typ=True)
_sumida('CDC5D23B',MT+['rated.max'],(5.8,5.8,2.5),'The sheet draws no land pattern.',('rated',10,40),100,dcr='mohm')
_sumida('CR32',ONE+['rated.max'],(3.8,3.5,3.0),(3.3,1.8,4.0),('rated',10,40),((9.9,7960),(1e4,100)),dcr='mohm',amp=1e-3)
_sumida('RCH114',MT+['rated.max'],(10.0,10.0,14.4),'Leaded part: the sheet gives the leads, no land pattern.',('rated',10,40),((9.9,7960),(1e5,1)),shape='radial leaded, body φ10.0 ±0.5 mm, height 14.4 mm max, two leads φ0.7 mm at 5.0 mm pitch')
_sumida('RCR875D',ONE+['rated.max'],(7.8,7.8,7.5),'Leaded part: the sheet gives the leads, no land pattern.',('rated',10,40),MHZ,amp=1e-3,box='',shape='radial leaded, body φ7.8 ±0.5 mm, height 7.5 mm max, two leads at 5.0 mm pitch')
_sumida('CDRH3D16',MT+['rated.max'],(3.8,3.8,1.8),'The land pattern is drawn at 45° to the body; records hold axis-aligned rectangles only.',('rated',35,30),100,dcr='mohm',of='nominal')
_sumida('CDRH4D18',MT+['rated.max'],(4.7,4.7,2.0),(5.3,1.5,5.3),('rated',35,40),((9.9,7960),(1e4,100)),of='nominal')
_sumida('CDRH4D28',MT+['rated.max'],(4.7,4.7,3.0),(5.3,1.5,5.3),('rated',35,40),100,of='nominal')
_sumida('CDRH5D18',MT+['rated.max'],(5.7,5.7,2.0),(6.3,2.0,6.3),('rated',35,30),10,of='nominal')
_sumida('CDRH5D28',MT+['rated.max'],(5.7,5.7,3.0),(6.3,2.0,6.3),('rated',35,30),100,of='nominal')
_sumida('CDRH6D28',MT+['rated.max'],(6.7,6.7,3.0),(7.3,2.0,7.3),('rated',35,30),100,of='nominal')
_sumida('CDRH6D38',MT+['rated.max'],(6.7,6.7,4.0),(7.3,2.0,7.3),('rated',35,30),100,of='nominal')
_sumida('CDRH73',MT+['rated.max'],(7.3,7.3,3.4),(8.0,4.8,2.2),('rated',25,40),1,of='nominal')
_sumida('CDRH74',MT+['rated.max'],(7.3,7.3,4.5),(8.0,4.8,2.2),('rated',25,40),1,of='nominal')

# saturation and heating current apart
TWO = ['isat_rated.max','isat.typ','irms.typ']
SLIT = 'The land pattern has four pads, each terminal split in two 2.45 mm wide lands by a 0.5 mm slit.'
_sumida('CDRH103R',MT+['isat.typ','irms.typ'],(10.2,10.0,3.1),(10.5,7.3,3.2),('two',35,40),100,dcr='mohm',of='nominal')
_sumida('CDRH105R',MT+TWO,(10.2,10.0,5.1),(10.5,7.3,3.2),('two',35,40),100,dcr='mohm',of='nominal')
_sumida('CDRH8D28',MT+['isat.typ','irms.typ'],(8.0,8.0,3.0),(10.1,6.1,2.8),('two',35,40),100,dcr='mohm',of='nominal')
_sumida('CDRH8D38',MT+['isat.typ','isat_105C_A.typ','irms.typ'],(8.0,8.0,4.0),(10.1,6.1,2.8),('two',35,40),100,temps=105,dcr='mohm',of='nominal')
_sumida('CDPH4D19F',MT+['isat.typ','irms.typ'],(4.9,4.9,2.0),'The land pattern is drawn at 45° to the body; records hold axis-aligned rectangles only.',('two',35,40),100,dcr='mohm',of='nominal')
_sumida('CDRH124',MT+TWO,(12.0,12.0,4.5),SLIT,('two',25,40),100,dcr='mohm')
_sumida('CDRH125',MT+TWO,(12.0,12.0,6.0),(12.6,7.0,5.4),('two',25,40),1)
_sumida('CDRH127',MT+TWO,(12.0,12.0,8.0),(12.8,7.0,5.4),('two',25,40),((9,100),(1e4,1)))
HOT = lambda t:MT+['isat_rated.max','isat.typ',f'isat_rated_{t}C_A.max',f'isat_{t}C_A.typ']
_sumida('CDRH129',HOT(125)+['irms_rated.max','irms.typ'],(12.0,12.0,10.0),(12.8,7.0,5.4),('two',10,40),((10,100),(1e4,1)),temps=125,level=1.)
_sumida('CDRR105',HOT(125)+['irms_rated.max','irms.typ'],(10.4,10.4,4.8),(10.6,5.6,3.2),('two',10,40),1,temps=125,of='nominal')
_sumida('RCR1010',HOT(105)+['irms.typ'],(10.0,10.0,10.5),'Leaded part: the sheet gives the leads, no land pattern.',('two',20,40),100,temps=105,dcr='mohm',of='nominal',box='',shape='radial leaded, body φ10.0 ±0.5 mm, height 10.0 ±0.5 mm, two leads offset by 4.0 mm and 5.0 mm')
_sumida('RCP1317',MT+['isat.typ','isat_100C_A.typ','irms.typ'],(13.5,13.5,17.5),'Leaded part: the sheet gives the leads, no land pattern.',('two',35,40),1,temps=100,box='',of='nominal',shape='radial leaded, body φ13.5 mm max, height 17.5 mm max, two leads at 5.0 mm pitch')
_sumida('RCH-855',ONE+['isat.typ','irms.typ'],(7.8,7.8,5.5),'Leaded part: the sheet gives the leads, no land pattern.',('two',10,20),MHZ2,box='',names='RCH855',shape='radial leaded, body φ7.8 ±0.5 mm, height 5.5 mm max, two leads at 5.0 mm pitch')
_sumida('104CDMCCDS',MT+TWO,(11.5,10.0,4.0),(13.6,5.4,4.1),('two',30,40),100,dcr='mohm',level=1.,ta=25,typical=True)
THREE = 'The land pattern has three pads (pin 3 is a dummy) that the sheet draws without a full set of positions.'
BYTOL = lambda g:35 if g['tol']==30 else 25
for kind,body in (('CDEP105',(10.0,10.0,5.6)),('CDEP134',(13.5,13.5,4.9)),('CEP125',(12.5,12.5,5.6))):
    _sumida(kind,MT+['isat.typ','isat_100C_A.typ','irms.typ'],body,THREE,('two',BYTOL,40),100,temps=100,dcr='mohm',of='nominal',box=r'[CB]?(?P<kind>-\w+)?',group=lambda m:m['kind'] or '')


# dimension texts of the drawing that the page's text layer puts between the columns of a row
STRAY = ((r'(?<=\w)-\s+(?=\d{3}[A-Z])','-'),(r'[\d.]+\s+±0%\s+\.\d+',' '),(r'\([.\d][^)]*\)',' '),(r'\s(?:TYP\.|VER|Ro|CO|6R8)(?=\s)',' '))


def _bourns(kind,cols,body,lands,drop,rise,freq,level,dim,shield,unit,srf_typ=False,core='ferrite drum',noloss=None,crop=(0,150,392,640),notes=(),**extra):
    """One Bourns series sheet: the table left, the general specifications right. cols: after the L and tolerance columns;"""
    def read(text,plain):
        side = squeeze(right(f'ind/bourns-{kind.lower()}.pdf'))
        op = re.search(r'OperatingTemp(?:erature|\.)\.*-(\d+)°?Cto\+(\d+)°?C\(Temperatureriseincluded\)',side)
        st = re.search(r'StorageTemperature(?:\(Component\))?\.*-(\d+)°?Cto\+(\d+)°?C',side)
        said_drop = re.search(r'(?:Ind\.[\d.()]*drop(?:of)?|Inductance[dD]rops?\.*)(\d+)%(?:typ\.)?atIsat',side)
        said_rise = re.search(rf'Temp(?:erature|\.)Rise[^°]*?\.({rise})[\d.()]*°C(typ\.|max\.)?atratedIrms',side)
        if not (op and st and said_drop and said_rise):
            raise ValueError(f'{kind}: general specifications not read: {op} {st} {said_drop} {said_rise}')
        if (int(said_drop[1]),int(said_rise[1]))!=(drop,rise):
            raise ValueError(f'{kind}: sheet says {said_drop[0]}, {said_rise[0]}')
        rev = {r for page in text for r in re.findall(r'REV\. ?(\d+/\d+)',page)}
        where = 'p. 1 General Specifications, '
        return dict(revision=f'Bourns {kind} series data sheet, REV. {rev.pop()}' if len(rev)==1 else f'Bourns {kind} series data sheet',
                    facts=dict(temperature_min_C=(dict(min=-float(op[1])),where+'Operating Temperature','temperature rise included'),
                               temperature_max_C=(dict(max=float(op[2])),where+'Operating Temperature','temperature rise included'),
                               storage_temperature_C=(dict(min=-float(st[1]),max=float(st[2])),where+'Storage Temperature','storage')))
    from functools import partial
    squeeze,right = _squeeze,partial(_side,box=(392,150,220,640))
    tech = f'{shield} {core} power inductor'
    SHEETS.append(dict(dict(id=f'bourns-{kind}',file=f'ind/bourns-{kind.lower()}.pdf',maker='Bourns',series=kind,read=read,crop=crop,pages=(1,),name=rf'(?P<series>{kind})-(?P<code>\d+R\d|\d{{3}}|R\d\d)(?P<tol>[JKLMY])L?(?=\s)',
        cols=['L','tol']+cols,unit=dict(dcr=1000. if unit=='ohm' else 1.,fq=1000.),freq=freq,level=level,freqcol='table header and General Specifications',ta=25,drop=drop,rise=rise,srf_typ=srf_typ,typical=kind not in ('SRR0735A','SRR1210A','SRR4028','SRR6038','SRN3015','SRN4026','SRN8040'),
        fix=extra.pop('fix',())+STRAY,qcond='test frequency not stated',package=f'{re.sub("^[A-Z]+","",kind)} ({body[0]:g} x {body[1]:g} mm, {kind})',body=body,lands=lands if isinstance(lands,tuple) else None,nolands='' if isinstance(lands,tuple) else lands,
        dim=f'p. 1 Product Dimensions: {dim} (body_mm: height maximum)'+(' and Recommended Layout (the terminal axis is put on x)' if isinstance(lands,tuple) else ''),table='Electrical Specifications @ 25 °C table',
        tech=tech,family=f'Bourns {kind}, {tech}',
        noloss=noloss or 'The data sheet gives no core-loss or AC-resistance data and no model.',notes=list(notes),
        heads=dict(L='Inductance',dcr_mohm='RDC / DCR',isat_A='I sat',irms_A='I rms',srf_MHz='SRF',q_ratio='Q',q_test_frequency_kHz='Test Frequency',core_flux_k_factor_G_per_uH_A='K-Factor')),**extra))


def _squeeze(text):
    return re.sub(r'\s+','',text)


def _side(file,box):
    """Text of a part of page 1 of a cached sheet (the cache directory is the program's first argument)."""
    import subprocess
    import sys
    from pathlib import Path
    x,y,w,h = map(str,box)
    return subprocess.run(['pdftotext','-layout','-f','1','-l','1','-x',x,'-y',y,'-W',w,'-H',h,str(Path(sys.argv[1])/file),'-'],check=True,capture_output=True).stdout.decode('utf-8','replace').replace('−','-').replace('–','-').translate({c:'.' for c in (0xfffd,*range(1,9),*range(14,32),*range(127,160))})


Q5 = ['q.typ','fq.typ','srf.min','dcr.max','irms.max','isat.typ']
DR = 'unshielded'
_bourns('SDR0302',Q5,(3.0,2.8,2.8),(3.6,0.8,3.0),10,40,100,0.1,'φ3.0 ±0.3 × 2.8 ±0.3 mm, height 2.5 ±0.3 mm',DR,'ohm')
_bourns('SDR0403',Q5,(4.5,4.0,3.5),(5.1,1.5,4.5),10,40,1,1.,'4.5 ±0.3 × 4.0 ±0.3 mm, height 3.2 ±0.3 mm',DR,'ohm')
_bourns('SDR0503',Q5,(5.0,4.8,3.3),(5.5,1.9,5.0),10,40,1,1.,'5.0 ±0.3 × 4.8 ±0.3 mm, height 3.0 ±0.3 mm',DR,'ohm')
_bourns('SDR0603',Q5,(5.8,5.8,3.9),(6.0,1.7,5.8),10,40,1,1.,'5.8 mm max diameter, height 3.9 mm max',DR,'ohm')
_bourns('SDR0604',Q5,(5.8,5.8,4.8),(6.0,1.8,5.8),10,40,1,1.,'5.8 mm max diameter, height 4.8 mm max',DR,'ohm')
_bourns('SDR0703',Q5,(6.5,4.5,2.9),(7.0,4.0,3.2),10,20,100,0.1,'6.5 ±0.3 × 4.5 ±0.2 mm, height 2.7 ±0.2 mm',DR,'ohm')
_bourns('SDR0805',Q5,(7.8,7.8,5.3),(7.8,2.4,8.0),10,40,1,1.,'7.8 mm max diameter, height 5.3 mm max',DR,'ohm')
_bourns('SDR0906',Q5,(12.5,10.5,6.3),'The layout has eight pads, four a side, with the winding on pins 1 and 4; the drawing was not turned into rectangles.',10,40,1,1.,'12.5 ±0.5 mm over the terminals × 10.5 mm, height 6.3 mm max',DR,'ohm')
_bourns('SDR1005',Q5,(12.7,10.0,5.3),(13.3,7.3,2.8),10,15,1,0.1,'12.7 ±0.2 × 10.0 ±0.2 mm, height 5.0 ±0.3 mm',DR,'ohm',notes=['Inductance test: the table header says 1 kHz, the General Specifications 0.1 V at 100 kHz. inductance_test_frequency_kHz holds the header.'])
_bourns('SDR1006',Q5[:4]+['irms.typ','isat.typ'],(9.8,9.8,5.8),(10.0,2.8,10.0),10,40,1,1.,'9.8 mm max diameter, height 5.8 mm max',DR,'ohm')
_bourns('SDR1105',Q5[3:],(11.1,10.0,5.0),(11.6,6.8,2.4),10,40,1,1.,'11.1 ±0.2 × 10.0 mm max, height 4.8 ±0.2 mm',DR,'ohm')
_bourns('SDR1307',Q5,(13.0,13.0,7.3),(14.0,4.5,14.0),10,40,100,0.1,'φ13.0 ±0.5 mm, height 7.0 ±0.3 mm',DR,'mohm')
_bourns('SDR1806',Q5[:2]+['srf.typ']+Q5[3:],(18.3,14.0,6.9),(19.1,12.7,2.9),10,40,100,0.1,'18.3 ±0.3 × 14.0 ±0.3 mm, height 6.6 ±0.3 mm',DR,'mohm',srf_typ=True)
_bourns('SDR2207',Q5[:2]+['srf.typ']+Q5[3:],(22.0,15.0,7.4),(21.5,13.5,9.0),10,40,100,0.1,'22.0 ±0.3 × 15.0 ±0.3 mm, height 7.0 ±0.4 mm',DR,'mohm',srf_typ=True)
_bourns('SDR7030',Q5,(7.0,7.0,3.3),(7.8,4.2,2.4),10,30,100,0.1,'7.0 ±0.3 × 7.0 ±0.3 mm, height 3.0 ±0.3 mm',DR,'ohm')

KLOSS = 'The sheet has a core loss against flux density figure and a K-factor per part (core_flux_k_factor_G_per_uH_A); the figure was not digitized. No AC-resistance data and no model.'
SH = 'shielded'
_bourns('SRR0604',Q5+['k.typ'],(6.5,6.5,4.9),(6.9,3.6,2.5),10,40,1,1.,'6.50 ±0.3 × 6.50 ±0.3 mm, height 4.60 ±0.3 mm',SH,'ohm',noloss=KLOSS)
_bourns('SRR0735A',['dcr.max','irms.typ','isat.typ'],(7.3,7.3,3.7),(7.8,4.8,2.4),25,40,1,1.,'7.30 ±0.2 × 7.30 ±0.2 mm, height 3.50 ±0.2 mm',SH,'ohm',notes=['The sheet says the series is not recommended for new designs and names SRR0735HA as the replacement.'])
_bourns('SRR1005',Q5[:4]+['irms.typ','isat.typ','k.typ'],(12.7,10.0,5.2),(13.3,7.3,2.8),10,40,1,1.,'12.7 ±0.3 × 10.0 ±0.2 mm, height 5.2 mm max',SH,'ohm',noloss=KLOSS,fix=((r'(\d)M(?=\s+\d)',r'\1'),(r'^(\s*SRR1005-\d+R?\d*) ',r'\1M ')))
_bourns('SRR1208',Q5,(12.7,12.7,8.5),(14.0,6.0,7.0),10,40,1,1.,'12.7 ±0.3 × 12.7 ±0.3 mm, height 8.5 mm max',SH,'ohm')
_bourns('SRR1210A',Q5[:2]+['srf.typ','dcr.max','irms.typ','isat.typ','k.typ'],(12.0,12.0,10.0),(12.9,7.3,5.3),20,40,1,None,'12.0 ±0.5 × 12.0 ±0.5 mm, height 10.0 mm max',SH,'ohm',noloss=KLOSS)
_bourns('SRR1240',Q5[:2]+['srf.typ','dcr.max','irms.max','isat.typ','k.typ'],(12.5,12.5,4.5),(12.6,6.8,5.4),25,40,100,0.1,'12.5 ±0.3 × 12.5 ±0.3 mm, height 4.0 ±0.5 mm',SH,'mohm',srf_typ=True,noloss=KLOSS)
_bourns('SRR1280',Q5[:2]+['srf.typ','dcr.max','irms.max','isat.typ','k.typ'],(12.5,12.5,8.0),(12.6,6.8,5.4),25,40,((9.9,100),(1e4,1)),1.,'12.5 ±0.3 × 12.5 ±0.3 mm, height 7.5 ±0.5 mm',SH,'mohm',srf_typ=True,noloss=KLOSS)
_bourns('SRR1806',Q5[:2]+['srf.typ','dcr.typ','irms.max','isat.typ'],(18.2,14.0,7.1),(18.7,12.7,2.9),10,40,100,0.1,'18.2 ±0.5 × 14.0 ±0.5 mm, height 6.8 ±0.3 mm',SH,'ohm',srf_typ=True,notes=['The sheet prints the DC resistance with a tolerance of ±20 %, no maximum.'])
ROUND = 'The recommended layout has two pads with a circular cut; records hold axis-aligned rectangles only.'
_bourns('SRR4028',Q5[:2]+['srf.typ','dcr.max','irms.typ','isat.typ'],(4.8,4.8,3.0),ROUND,35,30,100,0.1,'4.80 ±0.20 × 4.80 ±0.20 mm, height 2.80 ±0.20 mm',SH,'mohm',srf_typ=True)
_bourns('SRR6038',Q5[:2]+['srf.typ','dcr.max','irms.typ','isat.typ'],(6.8,6.8,4.0),ROUND,35,30,100,0.1,'6.80 ±0.20 × 6.80 ±0.20 mm, height 3.80 ±0.20 mm',SH,'mohm',srf_typ=True)
SEMI = 'semi-shielded'
_bourns('SRN3015',['q.typ','fq.typ','dcr.max','srf.typ','irms.typ','isat.typ'],(3.0,3.0,1.5),(3.2,1.2,2.7),30,40,1000,0.1,'3.0 ±0.1 × 3.0 ±0.1 mm, height 1.5 mm max',SEMI,'ohm',srf_typ=True,core='ferrite, magnetic epoxy coated,')
_bourns('SRN4026',Q5[:2]+['srf.typ','dcr.max','irms.typ','isat.typ'],(4.0,4.0,2.5),(4.55,1.55,3.6),30,40,100,1.,'4.0 ±0.2 × 4.0 ±0.2 mm, height 2.5 mm max',SEMI,'ohm',srf_typ=True,core='ferrite, magnetic epoxy coated,')
_bourns('SRN8040',Q5[:2]+['srf.typ','dcr.max','irms.typ','isat.typ'],(8.15,7.9,4.0),(8.2,3.0,8.2),30,40,100,1.,'8.15 ±0.2 × 7.9 ±0.2 mm, height 4.0 mm max',SEMI,'ohm',srf_typ=True,core='ferrite, magnetic epoxy coated,')


def _leaded(id,kind,file,cols,body,dim,facts,**extra):
    """A sheet of leaded chokes: no land pattern; facts: (min, max) operating and storage temperature with their place."""
    op,st,where = facts
    F = dict(temperature_min_C=(dict(min=op[0]),where,'operating temperature'),temperature_max_C=(dict(max=op[1]),where,'operating temperature'))
    if st:
        F['storage_temperature_C'] = (dict(min=st[0],max=st[1]),where,'storage')
    SHEETS.append(dict(dict(id=id,file=file,series=kind,maker='Bourns',cols=cols,unit=dict(dcr=1000.),body=body,dim=dim if callable(dim) or 'body_mm' in dim else dim+' (body_mm: length and width or diameter twice, height maximum)',facts=F,lands=None,
        nolands='Leaded part: the sheet gives the leads, no land pattern.'),**extra))


INCH = 'dimensions printed in inches, turned to mm here'
AXIAL = lambda l,d:f'p. 1 drawing: axial leaded, body {l} in long max, {d} in diameter max, leads 1.12 ±0.12 in; {INCH}'
BHEAD = dict(L='L (µH)',dcr_mohm='DCR max',isat_A='I sat',irms_A='I rated',srf_MHz='SRF',rated_current_A='rated current')
for kind,cols,l,d,level,extra in (('5800',['L','dcr.max','isat.max','irms.max'],.70,.275,None,{}),('5900',['L','dcr.max','srf.typ','isat.max','irms.max'],.90,.453,.25,dict(srf_typ=True))):
    _leaded(f'bourns-{kind}',kind,f'ind/bourns-{kind}_series.pdf',cols,(round(l*25.4,2),round(d*25.4,2),round(d*25.4,2)),AXIAL(l,d),((-40.,125.),None,'p. 1 Special Features'),crop=(285,60,327,700),pages=(1,),
        name=kind+r'-(?P<code>\d+R\d|\d{3})-RC(?=\s)',tol=10,freq=1,level=level,drop=10,rise=35,revision=f'Bourns {kind} series data sheet, REV. 09/17',heads=BHEAD,
        says=((1,r'Saturationcurrenttocause10%max\.'),(1,r'Ratedcurrenttocause35°Cmax'),(1,r'REV\.09/17'),(1,r'Operatingtemperature-40to\+125°C')),
        package=f'axial ({l*25.4:.1f} x {d*25.4:.1f} mm body, {kind})',tech='unshielded ferrite bobbin core axial leaded power inductor',family=f'Bourns {kind} (former J. W. Miller), high current choke, ferrite bobbin core, axial leads')
RATED5 = 'DC current that causes at most 50 °C temperature rise and at most 5 % inductance drop'
_leaded('bourns-1120','1120','ind/bourns-1120_series.pdf',['L','dcr.max','rated.max','skip','skip'],(20.57,20.57,21.34),f'p. 1 drawing: radial, self-leaded, diameter 0.81 in max, height 0.84 in max, lead spacing in column C of the table; {INCH}',((-55.,105.),None,'p. 1 Special Features'),
    crop=(285,60,327,700),pages=(1,),name=r'1120-(?P<code>\d+R\d|\d{3})(?P<tol>[KM])-RC(?=\s)',tol=dict(K=10,M=20),freq=1,revision='Bourns 1120 series data sheet, REV. 12/16',rated=RATED5,rated_drop=5,rated_rise=50,why='50 °C rise and 5 % drop together',heads=BHEAD,
    says=((1,r'Ratedcurrenttocause50°Cmax\.temperature'),(1,r'5%max\.inductancedrop'),(1,r'REV\.12/16'),(1,r'Operatingtemperature-55to\+105°C')),package='radial (20.6 mm diameter, 1120)',tech='unshielded ferrite bobbin core self-leaded power inductor',
    family='Bourns 1120 (former J. W. Miller), high current choke, ferrite bobbin core, self-leaded')
_leaded('bourns-1140','1140','ind/bourns-1140_series.pdf',['L','dcr.max','irms.max','isat.max','skip','skip'],(38.1,38.1,26.2),'p. 1 drawing: radial, self-leaded, diameter 38.1 mm max, height 26.2 mm max, lead spacing in column C of the table',((-55.,105.),None,'p. 1 Special Features'),
    crop=(285,60,327,700),pages=(1,),name=r'1140-(?P<code>\d+R\d|\d{3})(?P<tol>[KM])-RC(?=\s)',tol=dict(K=10,M=20),freq=1,revision='Bourns 1140 series data sheet',drop=5,rise=50,heads=dict(BHEAD,isat_A='Isat',irms_A='Irms'),
    says=((1,r'Ratedcurrenttocause50°Cmax\.temperature'),(1,r'5%max\.inductancedrop'),(1,r'Operatingtemperature-55to\+105°C')),package='radial (38.1 mm diameter, 1140)',tech='unshielded ferrite bobbin core self-leaded power inductor',
    family='Bourns 1140 (former J. W. Miller), high current choke, epoxy coated ferrite bobbin core, self-leaded')
for kind,d,h in (('2100',.86,.45),('2300',1.28,.65)):
    _leaded(f'bourns-{kind}',kind,f'ind/bourns-{kind}_series.pdf',['L','irms.max','Lbias.typ','dcr.max','skip','skip','skip'],(round(d*25.4,2),round(h*25.4,2),round(d*25.4,2)),f'p. 1 drawing, vertical mount: toroid {d} in diameter max, {h} in thick max, two leads 0.5 in long; {INCH}',((-55.,105.),None,'p. 1 Special Features'),
        crop=(285,60,327,500),pages=(1,),name=kind[:2]+r'(?P<n>\d\d)-RC(?=\s)',tol=15,freq=1,revision=f'Bourns {kind} series data sheet, REV. 07/09',rise=30,bias='irms_A',biastol='the biased value is ±15 % too',heads=dict(BHEAD,irms_A='Idc'),near=kind[:2]+r'\d\d-\w',
        says=((1,r'Currenttocause30°Cmax\.temperaturerise'),(1,r'REV\.07/09'),(1,r'Operatingtemperature-55to\+105°C'),(1,'±15%')),package=f'toroid ({d*25.4:.1f} x {h*25.4:.1f} mm, {kind})',tech='toroid power inductor',family=f'Bourns {kind} (former J. W. Miller), high current toroid inductor',
        variants=lambda m:[m[0].replace('-RC','-H-RC')+' (horizontal mount)',m[0].replace('-RC','-V-RC')+' (vertical mount)'],
        absent=dict(isat_A='The sheet gives no saturation current; it gives the inductance at the rated current (inductance_vs_current).'),jump=.9)

# RLB: radial leaded drum cores, seven sizes in one sheet
RLB = 'ind/bournsrlbiz-105750_1876.pdf'
F1 = ((r'(?<=\d)\s+([MK])(?=\s)',r'\1'),)
for kind,cols,dia,h,pitch,unit,two,freq,note in (
        ('RLB0608',['q.typ','fq.typ','srf.min','dcr.max','irms.max'],5.0,7.5,2.0,dict(fq=1e3,amp=1e-3),0,'q',()),
        ('RLB0812',['q.typ','fq.typ','srf.min','dcr.max','irms.max'],6.7,11.0,3.0,dict(fq=1e3,amp=1e-3),0,'q',()),
        ('RLB1014',['q.typ','fq.typ','srf.min','dcr.max','irms.typ','isat.typ'],8.7,13.0,5.0,dict(fq=1.),1,'q',('The table heads the test frequency in MHz but prints 796.0, 252.0 and 79.6: taken as kHz, the values the other sizes of the sheet use.',)),
        ('RLB0712',['q.typ','ft.typ','fq.typ','srf.min','dcr.max','irms.max'],6.7,11.0,3.0,dict(fq=1e-3,ft=1e-3,amp=1e-3),0,None,()),
        ('RLB0912',['q.typ','ft.typ','fq.typ','srf.min','dcr.max','irms.typ','isat.typ'],8.7,11.0,5.0,dict(fq=1e-3,ft=1e-3),1,None,()),
        ('RLB0914',['q.typ','fq.typ','srf.min','dcr.max','irms.typ','isat.typ'],8.7,13.0,5.0,dict(fq=1e3),1,'q',()),
        ('RLB1314',['q.typ','ft.typ','fq.typ','srf.min','dcr.max','irms.max'],11.7,13.0,None,dict(fq=1e-3,ft=1e-3),0,None,())):
    _leaded(f'bourns-{kind}',kind,RLB,['L','tol']+cols,(dia,dia,h),(lambda m,g,kind=kind,dia=dia,h=h,pitch=pitch:f"p. 1 Product Dimensions, {kind}: radial leaded, diameter {dia} mm nominal, height {h} mm max, lead pitch {pitch or (9.0 if g['L']<50 else 7.0)} mm (body_mm: diameter twice, height maximum)") ,
        ((-40.,105.),(-40.,105.),'p. 1 General Specifications'),name=kind+r'-(?P<code>\d+R\d|\d{3})(?P<tol>[KM])L(?=\s)',near=kind+r'-\w+\s+[\d.]+\s*±',unit=dict(dict(dcr=1e3),**unit),fix=F1,freq=freq,drop=10 if two else None,rise=40 if two else 20,typical=True,
        revision='Bourns RLB series data sheet, REV. 08/17, distributor copy',says=((1,r'OperatingTemperature\.*-40°Cto\+105°C'),(1,r'StorageTemperature\.*-40°Cto\+105°C')),
        heads=dict(L='Inductance',dcr_mohm='RDC max',irms_A='Irms' if two else 'IDC',isat_A='Isat',srf_MHz='SRF min',q_ratio='Q',q_test_frequency_kHz='Test Freq.',inductance_test_frequency_kHz='Test Freq. L'),notes=list(note),
        absent=dict(isat_A='The sheet gives one rated current for this size, defined by 20 °C temperature rise, and no saturation current.'),package=f'radial ({dia:g} mm diameter, {kind})',tech='unshielded ferrite drum core radial leaded inductor',family=f'Bourns {kind}, RLB series radial lead inductors, ferrite drum core with shrink tube')
_leaded('bourns-RLB9012','RLB9012','ind/bourns-rlb9012.pdf',['L','tol','q.typ','fq.typ','srf.min','dcr.max','isat.max'],(9.0,9.0,12.2),'p. 1 Product Dimensions: radial leaded, diameter 9.0 mm max, height 12.2 mm max, lead pitch 5.0 ±0.8 mm',((-55.,125.),(-55.,105.),'p. 1 General Specifications'),
    name=r'RLB9012-(?P<code>\d+R\d|\d{3})(?P<tol>[KM])L(?=\s)',unit=dict(dcr=1e3,fq=1e3),freq=1,drop=5,revision='Bourns RLB9012 data sheet',says=((1,r'InductanceDropatRatedCurrent\(IDC\)\.*5%'),(1,r'-55°Cto\+125°C')),
    heads=dict(L='Inductance @ 1 kHz',dcr_mohm='RDC max',isat_A='IDC max',srf_MHz='SRF min',q_ratio='Q ref.',q_test_frequency_kHz='Q Test freq.'),absent=dict(irms_A='The sheet gives one rated current, defined by 5 % inductance drop, and no heating current.'),package='radial (9 mm diameter, RLB9012)',
    tech='unshielded ferrite drum core radial leaded inductor',family='Bourns RLB9012, radial lead inductor, ferrite drum core with shrink tube')


# Laird TYS: G across, H between and T along the terminal axis of the land pattern on page 2
for kind,side,h,(g,b,t),level,first in (('TYS3010',3.0,1.2,(2.7,1.5,0.8),.25,'100 kHz, 1.0 Vrms'),('TYS3015',3.0,1.7,(2.7,1.2,0.9),1.,None),('TYS4012',4.0,1.4,(3.7,1.9,1.1),1.,'1 MHz'),('TYS4018',4.0,2.0,(3.7,1.9,1.1),1.,'1 MHz'),
        ('TYS5020',5.0,2.2,(4.2,2.3,1.4),1.,'1 MHz'),('TYS5040',5.0,4.2,(4.2,2.3,1.4),1.,'1 MHz'),('TYS6020',6.0,2.2,(5.7,2.8,1.7),1.,'1 MHz'),('TYS6028',6.0,3.0,(5.7,2.6,1.8),1.,'1 MHz'),('TYS6045',6.0,4.7,(5.7,2.5,1.8),1.,'1 MHz'),('TYS8040',8.0,4.2,(7.5,3.8,2.2),1.,'1 MHz')):
    SHEETS.append(dict(id=f'laird-{kind}',file=f'ind/laird-{kind.lower()}.pdf',maker='Laird',series=kind,name=rf'{kind}(?P<code>\d+R\d|\d{{3}}|R\d\d)(?P<tol>[MN])-10(?=\s)',tol=dict(M=20,N=30),cols=['L','irms.typ','isat.typ','dcr.typ','dcr.max','srf.typ'],quiet=rf'{kind}\S+\s+{kind}|^\s*{kind}\S+\s*$',
        freq=100,level=level,rms='rms',freqcol='General Specification below the table',ta=25,drop=30,rise=40,board='typical PCB in still air',typical=True,figures=True,legend=dict(blue=0,red='T'),revision=f'Laird {kind} series data sheet, Rev: A',
        says=((1,r'dropsoffapproximately30%fromitsvaluewithoutcurrent'),(1,r'temperatureriseapproximate40°C'),(1,r'-40°C[~～]\+125°C\(includingself-heating'),(3,r'Inductancetestedat100[kK]Hz,'+('0\\.25' if level<1 else '1\\.0')+'Vrms')) if kind!='TYS3015' else ((1,r'testedat100KHz,1\.0Vrms'),),
        facts=dict(temperature_min_C=(dict(min=-40.),'p. 1 Electrical Specifications','including self-heating'),temperature_max_C=(dict(max=125.),'p. 1 Electrical Specifications','including self-heating')),
        package=f'{kind[3:]} ({side:g} x {side:g} mm, {kind})',body=(side,side,h),lands=(round(b+2*t,2),b,g),dim=f'p. 2 Mechanical & Dimensions: {side:g} × {side:g} mm nominal, height {h:g} mm max (body_mm: height maximum) and land pattern G, H, T (the terminal axis is put on x)',
        tech='magnetically shielded ferrite wire wound power inductor',family=f'Laird {kind}, low profile SMT power inductor, magnetic shielded, ferrite core',
        notes=[f'Inductance test: page 1 says {first}, the specification below the table 100 kHz, {level:g} Vrms; the latter is used.'] if first else [],
        heads=dict(L='INDUCTANCE (uH)',isat_A='Isat(A) Typ.',irms_A='Irms(A) Typ.',dcr_mohm='DCR(mΩ) TYP and Max',srf_MHz='SRF MHz')))


PICTURE = 'The sheet prints the L against current panel of this part as a picture; it was not read.'
PICTURE_HEAT = 'The sheet prints the temperature rise panel of this part as a picture; it was not read.'
_sheet = lambda id_:next(s for s in SHEETS if s['id']==id_)
_sheet('laird-TYS6020')['figname'] = lambda n:n.replace('6R8N','6R8M')          # the panel says M, the table N; one 6.8 µH part
_sheet('sumida-CEP125')['nopanel'] = {'CEP125NP-5R6MC-H':PICTURE}
_sheet('sumida-CEP125')['nopanel_heat'] = {'CEP125NP-5R6MC-H':PICTURE_HEAT}
for key in ('nopanel','nopanel_heat'):
    _sheet('laird-TYS6028')[key] = {'TYS60284R7N-10':"The panel under this part's name (p. 4) is empty."}
_sheet('laird-TYS4018')['nopanel_heat'] = {'TYS4018151M-10':'No panel carries the name of this part; the second panel titled TYS4018101M-10 (p. 6), probably this one, was not used.'}
_sheet('laird-TYS4018')['nopanel'] = {'TYS4018151M-10':'No panel carries the name of this part. A second panel titled TYS4018101M-10 (p. 6) starts near 150 µH and is probably this one, but the title is not corrected here.'}


# Murata Power Solutions, formerly C&D Technologies: one rated current, the smaller of a drop and a heating limit; series the maker marks for discontinuation are left out
def _murata(kind,name,cols,drop,rise,temp,store,where,body,dim,rev,**extra):
    """One sheet of the KMP group; where: page of the temperature table."""
    file = {'13R':'1300R','22R':'2200R'}.get(kind,kind)
    page = f'p. {where}, temperature ratings'
    SHEETS.append(dict(dict(id=f'murata-{file}',file=f'ind/murata-{file}.pdf',maker='Murata',series=f'{file} series',name=name,near=rf'(?<!\d){kind[:2]}[R\d]?\d{{3,5}}C\s.*\d',cols=cols,pages=(1,),level=.1,
        ta=25,rated=f'maximum DC current: the inductance falls to {100-drop} % of its nominal value or the temperature rises by {rise} °C, whichever is sooner, at 25 °C',rated_drop=drop,rated_rise=rise,why=f'{drop} % drop or {rise} °C rise, whichever comes first',
        body=body,dim=dim,revision=f'Murata {file} series data sheet, {rev}',lands=None,nolands='Leaded part: the sheet gives holes, no land pattern.',says=((None,rf'fallsto{100-drop}%ofits'),(None,rf'reaches{rise}°C|{rise}°C,whicheverissooner')),
        facts=dict(temperature_min_C=(dict(min=temp[0]),page,'operating free air temperature' if temp[1]<100 else 'operating temperature'),temperature_max_C=(dict(max=temp[1]),page,'operating free air temperature' if temp[1]<100 else 'operating temperature'),
            storage_temperature_C=(dict(min=store[0],max=store[1]),page,'storage')),
        
        heads=dict(L='Inductance',rated_current_A='DC Current Max.',dcr_mohm='DC Resistance Max.',srf_MHz='SRF',q_ratio='Q',q_test_frequency_kHz='f')),**extra))


TOL20 = lambda g:30 if g['L']<=6.8 else 20
for kind,body,rev,h in (('4500',(7.3,7.3,3.55),'KMP_4500C_D01',3),('4600',(7.3,7.3,4.55),'KMP_4600C_C01',1)):
    _murata(kind,kind[:2]+r'(?P<code>\d{3})C(?=\s)',['L','tol','rated.max','dcr.max'],25,40,(-40.,125.),(-40.,150.),1,body,f'p. {h} Mechanical Dimensions: 7.3 ±0.2 mm square, height {body[2]} mm max (body_mm: height maximum) and recommended footprint',rev,
        codeunit=1e-3,freq=10,lands=(8.5,3.5,3.25),fix=((r'(C\s+[\d.]+)\s{2,}(?=\d)',r'\1 ±20%  '),),package=f'7.3x7.3 ({body[2]} mm high, {kind[:2]}xxxC)',tech='shielded ferrite drum core power inductor',family=f'Murata {kind} series, shielded surface mount power inductors, bobbin wound with integral shield')
_murata('2900',r'29(?P<code>\d{3})C(?=\s)',['L','skip','skip','skip','rated.max','dcr.max'],25,40,(-40.,85.),(-40.,125.),1,(7.2,7.2,4.0),'p. 1 Mechanical Dimensions: 7.2 mm max square, height 4.0 mm max (body_mm: all maximum) and recommended footprint','KMP_2900C_D01',
    codeunit=1e-3,freq=10,tol=TOL20,fix=((r'(?<=\d)mA','m'),),tolcol='Inductance Min. - Max.',lands=(7.2,2.0,7.2),package='7.2x7.2 (4 mm high, 29xxxC)',tech='shielded ferrite drum core power inductor',family='Murata 2900 series, shielded surface mount inductors, bobbin wound with integral shield')
_murata('3200',r'32(?P<code>\d{3})C(?=\s)',['L','rated.max','dcr.max','q.typ','fq.typ','srf.typ','mass_g.typ'],25,40,(-40.,125.),(-40.,125.),1,(21.5,10.0,24.0),'p. 1 Mechanical Dimensions: toroid on a base, vertical, 21.5 mm max wide, base 18.0 × 10.0 mm, height 24.0 mm max over the seating plane, pins 1 and 3 used, pin grid 12.7 × 5.08 mm (body_mm: length and height maximum)','KMP_3200C_B01',
    level=None,tol=15,unit=dict(fq=1e3),srf_typ=True,conds=dict(mass_g='typical'),package='toroid vertical (21.5 x 10 mm, 32xxxC)',tech='toroid power inductor',family='Murata 3200 series, vertical mount toroidal inductors on a base, through hole')
_murata('13R',r'13R(?P<code>\d{3})C(?=\s)',['L','tol','rated.max','dcr.max'],10,30,(-40.,85.),(-40.,125.),1,(9.5,9.5,13.5),'p. 4 Mechanical Dimensions: radial leaded, diameter 9.50 mm max, height 13.5 mm max, lead pitch 5.0 mm (body_mm: diameter twice, all maximum)','KMP_1300RC_C01',
    codeunit=1e-3,freq=1,unit=dict(dcr=1e3),fix=((r'(C\s+[\d.]+(?:mH)?)\s{2,}(?=\d)',r'\1 ±10%  '),),package='radial (9.5 mm diameter, 13RxxxC)',tech='unshielded ferrite bobbin core radial leaded inductor',family='Murata 1300R series, radial lead inductors, ferrite bobbin core')
_murata('22R',r'22R(?P<code>\d{3})C(?=\s)',['L','rated.max','dcr.max','q.typ','fq.typ','srf.typ'],10,30,(-25.,70.),(-40.,125.),1,(6.5,6.5,10.5),'p. 2 Mechanical Dimensions: radial leaded, diameter 6.50 ±0.5 mm, height 10.50 mm max, lead pitch 3.00 mm (body_mm: diameter twice, height maximum)','KMP_2200RC_D02',
    codeunit=1e-3,freq=1,tol=10,unit=dict(dcr=1e3),srf_typ=True,package='radial (6.5 mm diameter, 22RxxxC)',tech='unshielded ferrite bobbin core radial leaded inductor',family='Murata 2200R series, radial lead inductors, ferrite bobbin core')
_murata('1400',r'14(?P<n>\d{5})C(?=\s)',['L','tol','rated.max','dcr.max','q.typ','fq.typ','srf.typ','#a','#b','#c','#d','#e','#f','#g'],40,50,(-40.,85.),(-55.,125.),3,lambda m,g:(g['dim']['a'],g['dim']['b'],round(g['dim']['c']+1.5,2)),
    lambda m,g:f"p. 3 Mechanical Dimensions with the row's a, b, c: bobbin {g['dim']['b']} mm diameter, {g['dim']['a']} mm over the leads, height {g['dim']['c']} ±1.5 mm, lead spacing {g['dim']['f']} mm (body_mm: height maximum)",'KMP_1400C_E01',freq=1,unit=dict(dcr=1e3),
    fix=((r'(C\s+[\d.]+(?:mH)?)\s{2,}(?=\d)',r'\1 ±10%  '),),srf_typ=True,group=lambda m:'',jump=1.2,package=lambda m:'radial bobbin (1400 series)',tech='unshielded ferrite bobbin core high-current leaded inductor',family='Murata 1400 series, bobbin type inductors, high current')


# TDK Electronics (EPCOS) B8246x and B8247x: the ordering code ends the row and counts in nH; the series the maker withdraws are left out
for kind,cols,body,lands,shield,size,extra in (
        ('B82462A4',['L','skip','isat.typ','isat.min','irms.typ','dcr.max','dcr.typ'],(6.0,6.0,3.0),(7.0,4.0,2.4),0,'6 ±0.2 × 6 mm max, height 3 mm max',{}),
        ('B82462G4',['L','skip','isat.typ','isat.min','irms.typ','dcr.max','dcr.typ'],(6.3,6.3,3.0),(7.0,4.0,2.4),1,'6.3 mm max square, height 3 mm max',{}),
        ('B82464P4',['L','skip','irms.max','isat.max','dcr.max'],(10.4,10.4,4.8),(11.0,5.6,3.6),1,'10.4 mm max square, height 4.8 mm max',{}),
        ('B82472G4',['L','skip','irms.max','isat.max','dcr.max'],(7.3,7.3,3.5),(7.9,4.9,2.2),1,'7.3 ±0.2 mm square, height 3.3 ±0.2 mm',{}),
        ('B82472G6',['L','skip','irms.max','isat.max','dcr.max'],(7.3,7.3,4.5),(7.9,4.9,2.2),1,'7.3 ±0.2 mm square, height 4.5 mm max',{}),
        ('B82472P6',['L','skip','irms.max','isat.max','dcr.max'],(7.3,7.3,4.5),(7.9,4.9,2.2),1,'7.3 ±0.2 mm square, height 4.5 mm max',{}),
        ('B82477G2',['L','skip','irms.max','dcr.max'],(12.3,12.3,6.0),(12.6,7.0,5.4),1,'12.3 mm max square, height 6 mm max',dict(freq=1,drop=None,noloss='The data sheet gives no core-loss or AC-resistance data and no model.',absent=dict(isat_A='The sheet gives one rated current, defined by the temperature rise, and no saturation current.'))),
        ('B82477G4',['L','skip','irms.max','isat.max','dcr.max'],(12.8,12.8,8.0),(13.2,7.0,5.6),1,'12.8 mm max square, height 8 mm max',{}),
        ('B82477P4',['L','skip','irms.max','isat.min','isat.typ','dcr.max','dcr.typ'],(12.5,12.5,8.5),(13.2,7.0,5.6),1,'12.5 mm max square, height 8.5 mm max',dict(rise_amb='ambient temperature not stated; measured to IEC 62024-2',dcr_ta='at room temperature',typical=False))):
    hot = 125 if kind in ('B82472G4','B82472G6','B82477G2','B82477G4') else 150
    SHEETS.append(dict(dict(id=f'epcos-{kind}',file=f'ind/epcos-{kind.lower()}.pdf',maker='TDK Electronics (EPCOS)',series=kind,name=kind+r'(?P<code>\d{3})(?P<tol>[MK])000',near=kind+r'\d+',codeunit=1e-3,tol=dict(M=20,K=10),cols=cols,unit=dict(dcr=1e3),
        fix=((r'\s*±\d+%\s*\S?\s*[MK](?=\s)','  '),(r'^(.*\S)\s+(B82\w+)\s*$',r'\2  \1')),freq=100,level=.1,rms='rms not stated',freqcol='fL and the measuring conditions on p. 4',tolcol='Tolerance and ordering code',dcr_ta=20,drop=10,rise=40,rise_amb='at 85 °C',typical='irms.typ' in cols,
        revision=f'TDK Electronics {kind} data sheet, June 2026',body=body,lands=lands,dim=f'p. 3 Dimensional drawing and layout recommendation: {size} (body_mm: height maximum)',package=f'{body[0]:g}x{body[1]:g} ({body[2]:g} mm high, {kind})',
        tech=('shielded' if shield else 'unshielded')+' ferrite drum core power inductor',family=f'TDK Electronics (EPCOS) {kind}, SMT power inductor, ferrite core',
        says=((4,r'temperatureincreaseof[≤d]40K'),(4,r'0\.1V,(\+20°C|roomtemperature)'),(4,rf'\+{hot}°C'),(1,'June2026')),
        facts=dict(temperature_min_C=(dict(min=-55.),'p. 4 Storage conditions (mounted) and Climatic category','lower category temperature'),temperature_max_C=(dict(max=float(hot)),'p. 4 Climatic category and p. 2 Features','upper category temperature, above 85 °C with derated current')),
        heads=dict(L='LR',dcr_mohm='Rmax'+', Rtyp'*('dcr.typ' in cols),isat_A='Isat',irms_A='Itemp' if len(cols)==7 else 'IR'),
        noloss='The data sheet gives no core-loss or AC-resistance data; it draws |Z| against frequency for a few values of the series.'),**extra))


# KEMET SBCP: radial drum cores; three currents per row
for size,cols,dia,h,pitch,drawn in (('47HY',['rated.max','irms.typ','irms_40K_rise_A.typ','isat.typ'],5.0,7.5,2.5,2),('87HY',['irms.max','irms_40K_rise_A.typ','isat.typ'],9.5,8.5,5.0,2),('80HY',['irms.max','irms_40K_rise_A.typ','isat.typ'],9.5,11.0,5.0,3),
        ('11HY',['irms.max','irms_40K_rise_A.typ','isat.typ'],12.5,12.0,5.0,3),('14HY',['irms.max','irms_40K_rise_A.typ','isat.typ'],12.0,15.0,5.0,3)):
    small = size=='47HY'
    _leaded(f'kemet-SBCP-{size}',f'SBCP-{size}','ind/kemet-KEM_L9008_SBCP.pdf',['L','tol','dcr.max']+cols+['mass_g.typ'],(dia,dia,h),f'p. {drawn} Dimensions, SBCP-{size}: radial leaded, diameter {dia:g} mm max, height {h:g} mm max, lead pitch {pitch:g} ±0.5 mm (body_mm: diameter twice, all maximum)',((-20.,105.),None,'p. 4 Performance Characteristics, including self-temperature rise'),
        maker='KEMET',name=rf'SBCP-{size}(?P<code>\d+R\d|\d{{3}})(?P<tail>H?B?)(?=\s)',near=rf'SBCP-{size}\w+\s+[\d.]+\s.*±',unit=dict(dcr=1e3),freq=10,current='1 mA',ta=85 if small else None,rise_amb='ambient temperature not stated',drop=10,rise=20,revision='KEMET L9008_SBCP, 3/12/2025',pages=(5,6,7),
        rated='rated current column of the table, its definition not stated',why='definition not stated',conds=dict(irms_40K_rise_A='DC current for a temperature rise of 40 °C, ambient temperature not stated; reference value',mass_g='column not marked typ or max'),
        heads=dict(L='Inductance at 10 kHz, 1 mA',dcr_mohm='DC Resistance Maximum',rated_current_A='Rated Current',irms_A='Rated Current ΔT = 20 °C' if not small else 'Current (Reference Value) ΔT = 20 °C',irms_40K_rise_A='Current (Reference Value) ΔT = 40 °C',isat_A='L - 10% (85 °C)' if small else 'L Change Rate -10%',mass_g='Weight'),
        says=((1,'Nickel-zinc'),(1,'Magneticnon-shieldtype'),(4,r'-20°Cto\+105°C\(includingself-temperaturerise\)')),nocurve='The sheet draws L against current for a few values of the 47HY and 14HY sizes only; it was not read.',
        package=f'radial ({dia:g} mm diameter, SBCP-{size})',tech='unshielded NiZn ferrite drum core radial leaded inductor',family=f'KEMET SBCP-{size}, SBCP coils, through-hole inductors, nickel-zinc ferrite drum core')
# KEMET SBC: soft leads (the winding wire) up to a value, hard leads in a phenolic base above; `edge` is the first value with hard leads
for size,dia,(soft,softp),(hard,hardp),edge,drawn,spec in (('1',5.5,(8.5,3.0),(10.5,2.5),47,2,6),('2',7.0,(8.0,4.0),(10.5,4.0),100,2,6),('3',9.0,(9.0,5.5),(11.5,5.0),220,3,6),('4',9.0,(12.0,5.5),(14.5,5.0),220,3,6),
        ('6',12.0,(15.0,8.5),(18.5,7.5),680,4,7),('7',15.0,(14.0,10.0),(17.5,10.0),1000,4,7),('8',15.0,(19.0,10.0),(22.5,10.0),1500,5,7),('9',12.0,(12.0,8.5),(15.5,7.5),470,5,7)):
    _leaded(f'kemet-SBC{size}-',f'SBC{size}','ind/kemet-KEM_L9007_SBC.pdf',['L','tol','dcr.max','irms.max','irms_40K_rise_A.typ','isat.typ','skip','mass_g.typ'],lambda m,g,dia=dia,s=soft,h=hard,e=edge:(dia,dia,h if g['L']>=e else s),
        lambda m,g,size=size,dia=dia,s=(soft,softp),h=(hard,hardp),e=edge,drawn=drawn:f"p. {drawn} Dimensions, SBC{size}: radial leaded, {'hard leads with phenolic resin base' if g['L']>=e else 'soft leads'}, diameter {dia:g} mm max, height {(h if g['L']>=e else s)[0]:g} mm max, lead pitch {f'{h[1]:g} ±0.5' if g['L']>=e else f'{s[1]:g} (reference)'} mm (body_mm: diameter twice, all maximum)",
        ((-20.,105.),None,f'p. {spec} Performance Characteristics, including self-temperature rise'),maker='KEMET',leave={'SBC1-151-431':'the row repeats the currents and resistance of SBC1-101-571, and the name says 430 mA'} if size=='1' else {},name=rf'SBC{size}-(?P<code>\d+R\d|\d{{3}})-(?P<mA>\d{{3}})(?=\s)',near=rf'SBC{size}-\w+\s+[\d.]+\s.*±',unit=dict(dcr=1e3),freq=10,current='1 mA',drop=10,rise=20,revision='KEMET L9007_SBC, 3/12/2025',pages=(8,9,10,11),
        conds=dict(irms_40K_rise_A='DC current for a temperature rise of 40 °C, ambient temperature not stated; reference value',mass_g='column not marked typ or max'),
        heads=dict(L='Inductance at 10 kHz, 1 mA',dcr_mohm='DC Resistance Maximum',irms_A='Rated Current ΔT = 20 °C',irms_40K_rise_A='Current (Reference Value) ΔT = 40 °C',isat_A='L Change Rate -10%',mass_g='Weight'),
        says=((1,'Nickel-zinc'),(1,'Magneticnon-shieldtype'),(spec,r'-20°Cto\+105°C\(includingself-temperaturerise\)')),
        package=f'radial ({dia:g} mm diameter, SBC{size})',tech='unshielded NiZn ferrite drum core radial leaded inductor',family=f'KEMET SBC{size}, SBC coils, through-hole inductors, nickel-zinc ferrite drum core')


# Coilcraft DO: unshielded drum cores on a base. The part number leaves tolerance and packaging open; the 20 % part on the full reel is recorded
for kind,cols,width,level,drop,rise,body,(pitch,pad,across),size,part,rev,reel,extra in (
        ('DO1608C',['L','tol','dcr.max','srf.typ','isat.typ','irms_20K_rise_A.typ','irms.typ'],313,.1,10,40,(6.6,4.45,2.92),(5.46,1.40,3.56),'6.60 mm max × 4.45 mm max, height 2.92 mm max',125,'Document 177-1 and -2, Revised 04/04/23','C',{}),
        ('DO1813H',['skip','L','dcr.max','srf.typ','isat.typ','irms.typ'],270,.25,30,40,(8.89,6.1,5.0),(6.98,1.91,4.06),'8.89 mm max × 6.10 mm max, height 5.0 mm max',125,'Document 207-1 and -2, Revised 08/05/15','D',
            dict(name=r'DO1813H-(?P<n>\d{3})M?L_',mark='n',tol=20,notes=['The part number carries the rounded reference inductance (L ref); inductance_uH is the table\'s typical value.'])),
        ('DO3316P',['L','tol','dcr.max','srf.typ','isat.typ','rated.max'],270,.1,10,None,(12.95,9.4,5.21),(10.29,2.92,2.79),'12.95 mm max × 9.40 mm max, height 5.21 mm max',125,'Document 179-1 and -2, Revised 02/26/19','D',
            dict(rated="Irms: current that causes 'the specified temperature rise' from 25 °C ambient; the sheet does not say which rise; the column is not marked typ or max",why='Irms, its temperature rise not stated',rated_drop=0,rated_rise=0,
                absent=dict(irms_A="The sheet's Irms has no stated temperature rise; it is recorded as rated_current_A."))),
        ('DO3340P',['L','dcr.max','srf.typ','isat.typ','irms.typ'],275,.1,10,20,(12.95,9.4,11.43),(10.29,2.92,2.79),'12.95 mm max × 9.40 mm max, height 11.43 mm max',105,'Document 171-1 and -2, Revised 01/12/11','D',dict(tol=20)),
        ('DO5022P',['L','tol','dcr.max','srf.typ','isat.typ','isat_20pct_A.typ','irms.typ'],320,.1,10,40,(18.03,15.24,7.11),(15.37,2.92,2.79),'18.03 ±0.51 mm × 15.24 mm max, height 7.11 mm max',125,'Document 172-1 and -2, Revised 11/09/17','D',{})):
    SHEETS.append(dict(dict(id=f'coilcraft-{kind}',file=f'coilcraft/{kind.lower()}.pdf',maker='Coilcraft',series=kind,name=kind+r'-(?P<code>\d{3})[M_]L_',mpn=lambda m,kind=kind,reel=reel:f"{kind}-{m.groupdict().get('code') or m['n']}ML{reel}",near=kind+r'-\d+\w*\s+[\d.]+\s',cols=cols,
        crop=(35,370,width,340),pages=(1,),codeunit=1e-3,fix=((r'20\s*,\s*10(?=\s)','20'),(r'_L_\s*(?=\d)','_L_ ')),unit=dict(dcr=1e3),freq=100,level=level,rms='rms',freqcol='note 2',ta=25,dcr_ta=25,drop=drop,rise=rise,typical=True,srf_typ=True,
        conds=dict(irms_20K_rise_A='DC current for a temperature rise of 20 °C, at 25 °C; reference only',isat_20pct_A='DC current at which the inductance falls 20 % from its value without current, at 25 °C'),
        says=((1,r'-40°Cto\+85°C'),(1,rf'\+{part}°C\(ambient\+temprise\)'),(1,'0'+r'\.1Vrms' if level==.1 else r'0\.25Vrms,100kHz')),body=body,lands=(round(pitch+pad,2),round(pitch-pad,2),across),dim=f'p. 2 drawing and Recommended Land Pattern: {size} (body_mm: height maximum)',
        facts=dict(ambient_temperature_C=(dict(min=-40.,max=85.),'p. 1 Ambient temperature','with Irms current'),temperature_max_C=(dict(max=float(part)),'p. 1 Maximum part temperature','part temperature = ambient + self-heating')),
        package=f'{kind[2:6]} ({body[0]:g} x {body[1]:g} mm, {kind})',tech='unshielded ferrite drum core power inductor',family=f'Coilcraft {kind}, SMT power inductor, ferrite drum core on a base',revision=f'Coilcraft {rev}',
        variants=lambda m,kind=kind,cols=cols:[f"{kind}-{m['code']}KL_ (10 % tolerance)"] if '_L_' in m[0] and 'tol' in cols else None,
        noloss='The data sheet gives no core-loss or AC-resistance data; it draws L against frequency for a few values.',
        heads=dict(L='L',dcr_mohm='DCR max',isat_A='Isat',irms_A='Irms',srf_MHz='SRF typ',rated_current_A='Irms')),**extra))


# Charts that hold the L against current curves of a whole series (seriesfig.py): page, the inductances printed at the curves, a point inside the frame, axes as read off the
# rendered page. keep=False: a part that the thinning leaves out stays out although its curve is drawn.
def _charts(prefix,*charts):
    for s in SHEETS:
        if s['id']==prefix:
            s['charts'] = s.get('charts',())+charts
            return
    raise ValueError(prefix)


DECADES = (1,10,100,1000)
WARM = dict(heat=True,cond='DC; ambient and test board of the figure not stated; the sheet does not mark the curves typical')
PLAIN = 'temperature not stated in the figure; the sheet does not mark the curves typical'
LOG4 = ('log',.1,1e4)
for kind,page,xaxis,yaxis in (('B82462A4',6,(.01,10),LOG4),('B82462G4',6,(.01,10),LOG4),('B82472G4',6,(.01,10),LOG4),('B82472G6',6,(.01,100),('log',.1,1e3)),('B82472P6',5,(.01,100),('log',.1,1e3)),('B82477G4',6,(.1,100),('log',.1,1e3)),('B82477P4',6,(.01,100),('log',.1,1e3))):
    _charts('epcos-'+kind,dict(page=page,labels=DECADES,at=(420,240),x=('log',*xaxis),y=yaxis,title='Inductance L versus DC load current',cond='20 °C; typical values'))
for kind,labels,at,xaxis,yaxis in (('DO1608C',DECADES,(446,216),(.01,10),LOG4),('DO1813H',(1.2,10,47),(446,216),(.01,10),('log',.1,1e3)),('DO3316P',DECADES,(446,216),(.1,100),LOG4),('DO3340P',(10,100,1000),(446,216),(.1,100),('log',1,1e4)),('DO5022P',DECADES,(187,216),(.1,100),LOG4)):
    _charts('coilcraft-'+kind,dict(page=2,labels=labels,at=at,x=('log',*xaxis),y=yaxis,title='Typical L vs Current',cond='typical; temperature not stated in the figure'))
SHEETS.append(dict(id='tdk-SLF7045T',file='lcsc/C136201.pdf',maker='TDK',series='SLF7045T',name=r'SLF7045T-(?P<code>\d+R\d|\d{3})M\w{3}-PF',cols=['L','tol','ft.typ','dcr.typ','isat.max','irms.max'],unit=dict(dcr=1e3),fix=((r'^(.*\S)\s+(SLF7045T-\S+)\s*$',r'\2  \1'),),freq=100,drop=10,rise=20,
    revision='TDK SLF7045 type data sheet, 20190820, distributor copy',says=((1,r'10%belowtheinitialvalue'),(1,r'temperatureincreaseof20°C'),(1,r'-40to\+105°C\(includingself-temperaturerise'),(1,r'±20%')),body=(7.0,7.0,4.8),lands=(7.8,4.8,2.2),
    dim='p. 4 Shape & dimensions and Recommended land pattern: 7 ±0.2 mm square, height 4.5 ±0.3 mm (body_mm: height maximum)',facts=dict(temperature_min_C=(dict(min=-40.),'p. 4 Temperature range','operating, including self-temperature rise'),temperature_max_C=(dict(max=105.),'p. 4 Temperature range','operating, including self-temperature rise'),
        dcr_tolerance_pct=(dict(min=-20.,max=20.),'p. 1 table head, DC resistance','about the table value')),package='7045 (7 x 7 mm, SLF7045)',tech='magnetically shielded ferrite wound power inductor',family='TDK SLF7045, SLF series, wound ferrite inductor for power circuits, magnetic shield type',
    heads=dict(L='L',dcr_mohm='DC resistance (Ω) ±20 %',isat_A='Rated current Isat max.',irms_A='Rated current Itemp max.',inductance_test_frequency_kHz='L measuring frequency'),noloss='The data sheet gives no core-loss or AC-resistance data; it draws L against frequency.',
    notes=['The sheet is of 2019; TDK has since announced the end of the sister types SLF10145 and SLF12575 (last shipment December 2026). Check the status of this one.'],charts=(dict(page=3,labels=(3.3,4.7,6.8,10,15,22,33,47,68,100,150,220,330,470,680,1000),at=(303,370),x=('lin',0,3),y=('log',1,1e4),title='Inductance vs. DC bias characteristics',cond=PLAIN),)))
_charts('murata-4500',dict(page=2,labels=DECADES,at=(300,191),x=('log',.001,10),y=LOG4,title='Inductance vs current',cond=PLAIN),
    dict(WARM,page=2,labels=DECADES,at=(330, 430),x=('lin',0,10),y=('lin',0,60),title='Temperature vs current'))
_charts('murata-4600',dict(page=2,labels=DECADES,at=(300,191),x=('log',.001,100),y=LOG4,title='Inductance vs current',cond=PLAIN),
    dict(WARM,page=2,labels=DECADES,at=(330, 430),x=('lin',0,10),y=('lin',0,60),title='Temperature vs current'))
# the L panel of this sheet has no labels; the impedance panel above it names the same four values
_charts('epcos-B82464P4',dict(page=5,labels=(.82,10,100,1000),called='curves without labels, the values named in the impedance figure of the page',at=(180,630),x=('log',.01,100),y=('log',.1,1e3),title='Inductance derating versus load current',cond='typical; temperature not stated in the figure'))
_charts('murata-3200',dict(page=2,labels=(10,100,1000),at=(300,191),x=('log',.001,100),y=('log',1,1e4),title='Inductance vs current',cond=PLAIN),
    dict(WARM,page=2,labels=(10,100,1000),at=(330, 430),x=('lin',0,10),y=('lin',0,60),title='Temperature vs current'))
_charts('murata-2900',dict(page=2,labels=DECADES,at=(300,191),x=('log',.001,10),y=LOG4,title='Inductance vs current',cond=PLAIN),
    dict(WARM,page=2,labels=DECADES,at=(330, 430),x=('lin',0,9),y=('lin',0,50),title='Temperature vs current'))
_charts('murata-1300R',dict(page=2,labels=(1.5,15,150,1500,15000,68000),at=(300,330),x=('log',.001,100),y=('log',.1,1e5),title='Inductance vs current',cond=PLAIN),
    dict(WARM,page=3,labels=(1.5,15,150),at=(295, 221),x=('lin',0,12),y=('lin',0,60),title='Temperature vs current'),
    dict(WARM,page=3,labels=(1500,15000,68000),at=(295,400),x=('lin',0,.5),y=('lin',0,60),title='Temperature vs current, second panel'))
_charts('kemet-SBCP-47HY',dict(page=8,labels=(10,22,33,47,68,100),at=(223,216),x=('lin',0,2.5),y=('lin',0,110),title='DC-Superposed Characteristics, SBCP-47HY',cond='10 kHz, 1 mA, 25 °C; the sheet does not mark the curves typical',differs='The table gives that current for 85 °C, the figure is measured at 25 °C.'))
LOW = 'it lies two or three line widths high on an axis from 0 to 50 µH'
_charts('kemet-SBCP-14HY',*(dict(page=8,labels=labels,at=at,x=('lin',0,x),y=('lin',0,y),title='DC-Superposed Characteristics, SBCP-14HY',skip={1.2:LOW,3.3:LOW},cond='10 kHz, 1 mA; '+PLAIN)
    for at,x,y,labels in (((180,443),22,50,(1.2,3.3,10,33)),((454,443),4,550,(100,150,330,390,470)),((180,630),1.2,12000,(1000,2200,3300,4700,6800,10000)))))
RFB = 'ind/cc-aee5a84a-474c-4ccb-9d99-e17757a0098a/rfb.pdf'
for kind,page,cols,dia,h,pitch in (('RFB0807',2,['L','tol','dcr.max','srf.typ','isat.typ','irms_20K_rise_A.typ','irms.typ'],8.8,7.5,5.0),('RFB0810',3,['L','dcr.max','srf.typ','isat.typ','irms_20K_rise_A.typ','irms.typ'],9.5,11.5,5.0),('RFB1010',4,['L','dcr.max','srf.typ','isat.typ','irms_20K_rise_A.typ','irms.typ'],11.0,11.5,6.0)):
    _leaded(f'coilcraft-{kind}',kind,RFB,cols,(dia,dia,h),f'p. 1 drawing, {kind}: radial leaded, diameter {dia:g} mm max, height {h:g} mm max, lead pitch {pitch:g} ±0.5 mm (body_mm: diameter twice, all maximum)',((-40.,125.),(-40.,125.),'p. 1 Ambient temperature (above 85 °C with derated current)'),
        maker='Coilcraft',name=kind+r'-(?P<code>\d+R\d|\d{3})L(?=\s)',near=kind+r'-\w+\s+[\d.]+\s',pages=(page,),crop=(45,85,300,520),tol=10,unit=dict(dcr=1e3),freq=100,level=.1,rms='rms',freqcol='note 2',ta=25,dcr_ta=25,drop=10,rise=40,typical=True,srf_typ=True,
        revision='Coilcraft Document 277A, Revised 07/03/25',says=((page,'100kHz,0'+r'\.1Vrms'),(page,r'inductancedrops10%\(typ\)'),(page,r'from25°Cambient')),conds=dict(irms_20K_rise_A='DC current for a temperature rise of 20 °C, at 25 °C'),heads=dict(L='Inductance',dcr_mohm='DCR max',srf_MHz='SRF typ',isat_A='Isat',irms_A='Irms 40 °C rise',irms_20K_rise_A='Irms 20 °C rise'),
        noloss='The data sheet gives no core-loss or AC-resistance data; it draws L against frequency for a few values.',package=f'radial ({dia:g} mm diameter, {kind})',tech='unshielded ferrite drum core radial leaded power inductor',family=f'Coilcraft {kind}, RFB series radial leaded power inductor, ferrite drum core')
    _charts(f'coilcraft-{kind}',dict(page=page,labels=(10,100,1000,10000),at=(446,220),x=('log',.01,10),y=('log',1,1e5),title='Typical L vs Current',cond='typical; temperature not stated in the figure'))
SHEETS.append(dict(id='coilcraft-DS3316P',file='ind/cc-58ee10f7-cd89-4924-8fda-0914a63add9d/ds3316p.pdf',maker='Coilcraft',series='DS3316P',name=r'DS3316P-(?P<code>\d{3})ML_',mpn=lambda m:f"DS3316P-{m['code']}MLD",near=r'DS3316P-\d+\w*\s+[\d.]+\s',cols=['L','dcr.max','srf.typ','isat.typ','irms.typ'],crop=(35,370,275,340),pages=(1,),codeunit=1e-3,
    unit=dict(dcr=1e3),tol=20,freq=100,level=.1,rms='rms',freqcol='note 2',ta=25,dcr_ta=25,drop=10,rise=40,typical=True,srf_typ=True,says=((1,r'0\.1Vrms,100kHz'),(1,r'inductancedropof10%\(typ\)'),(1,r'40°Ctemperaturerisefrom25°C')),body=(12.95,9.4,5.08),lands=(13.21,7.37,2.79),
    dim='p. 2 drawing and Recommended Land Pattern: 12.95 mm max × 9.40 mm max, height 5.08 mm max (body_mm: all maximum)',facts=dict(ambient_temperature_C=(dict(min=-40.,max=85.),'p. 1 Ambient temperature','with Irms current'),temperature_max_C=(dict(max=125.),'p. 1 Maximum part temperature','part temperature = ambient + self-heating')),
    package='3316 (12.95 x 9.4 mm, DS3316P)',tech='shielded ferrite power inductor',family='Coilcraft DS3316P, shielded SMT power inductor, ferrite core',revision='Coilcraft Document 187-1 and -2, Revised 06/04/16',notes=['The sheet recommends the MSS1038 for new designs; the maker continues the DS3316P.'],
    noloss='The data sheet gives no core-loss or AC-resistance data; it draws L against frequency for a few values.',heads=dict(L='L',dcr_mohm='DCR max',isat_A='Isat',irms_A='Irms',srf_MHz='SRF typ')))
_charts('coilcraft-DS3316P',dict(page=2,labels=(1,10,47),at=(530,220),x=('log',.1,100),y=('log',.1,1e3),title='Typical L vs Current',cond='typical; temperature not stated in the figure'))


# Unshielded drum cores of the CD sizes and shielded types of further makers. Many print the same table under another name; one maker is taken for each table.
def _cd(maker,size,file,name,cols,body,lands,rev,where,quote,**extra):
    """One size of a sheet of SMD drum cores: body (length over the terminals, width, nominal height) with ±0.3 mm on the height unless said otherwise."""
    l,w,h,hmax = body
    SHEETS.append(dict(dict(id=f'{maker.split()[0].lower()}-{size}',file=file,maker=maker,series=size,name=name,cols=cols,near=rf'{size}\s*-?\s*\d\w+\s+[\d.]+\s',body=(l,w,hmax),lands=lands,
        dim=f'{where}, {size}: {l:g} × {w:g} mm, height {h} (body_mm: height maximum)',revision=rev,says=quote,package=f'{re.sub("[^0-9]","",size)} ({l:g} x {w:g} mm, {size})',tech='unshielded ferrite drum core power inductor',family=f'{maker} {size}, unshielded SMD power inductor, ferrite drum core',
        heads=dict(L='L',dcr_mohm='DCR max',isat_A='Isat',irms_A='Irms',rated_current_A='rated current',inductance_test_frequency_kHz='Test Freq.')),**extra))


TOL = dict(M=20,K=10,N=30,Y=30)
for size,(a,b,c),(g,h,i) in (('PIO31',(3.5,3.0,1.6),(3.5,1.6,.8)),('PIO43',(4.5,4.0,3.2),(4.5,1.75,1.5)),('PIO54',(5.8,5.2,4.5),(5.5,2.15,1.7)),('PIO75',(7.8,7.0,5.0),(7.5,3.0,2.0)),('PIO104',(10.,9.,4.0),(9.5,3.75,2.5)),('PIO105',(10.,9.,5.4),(9.5,3.75,2.5))):
    _cd('Fenghua (FH)',size,'lcsc/C316438.pdf',size+r'-(?P<code>\d+R\d|\d{3})(?P<tol>[MK])T(?=\s)',['L','tol','ft.typ','dcr.max','isat.typ'],(a,b,f'{c} ±0.3 mm',round(c+.3,2)),(round(2*h+i,2),i,g),'Fenghua PIO series, distributor copy, undated','Shape and dimensions table, PIO series',
        ((None,r'inductancebecomes10%lowerthanitsinitialvalue'),),unit=dict(dcr=1e3),fix=((r'(\d) +([kK])?H[zZ]',r'\1\2Hz'),(r'(?<=\s)1kHz','1'),(r'(?<=\s)100kHz','100')),drop=10,
        absent=dict(irms_A='The sheet gives the saturation current only, no heating current.'))
SHEETS.append(dict(id='fenghua-MS127',file='lcsc/C143229.pdf',maker='Fenghua (FH)',series='MS127',name=r'MS127-(?P<code>\d+R\d|\d{3})(?P<tol>[MN])T(?=\s)',cols=['L','tol','dcr.max','rated.max','skip'],unit=dict(dcr=1e3),fix=((r'(?<=\d)\s*Max(?=\s)',''),),freq=((9.99,100),(1e6,1)),level=.5,rms='rms not stated',
    drop=None,rise=None,rated='DC current at which the inductance falls 20 % or the surface temperature rises 40 °C, whichever is smaller; ambient 20 °C; the column is not marked typ or max',rated_drop=20,rated_rise=40,why='20 % drop or 40 °C rise, whichever is smaller',says=((None,'20%'),(None,'40'),(None,r'500mV')),revision='Fenghua MS127 data sheet, version 22.01, 2022-01-28, distributor copy',
    body=(12.2,12.2,7.8),lands=(12.6,7.0,5.4),dim='Shape and dimensions, MS127: 12.2 ±0.4 mm square, height 7.5 ±0.3 mm (body_mm: height maximum)',facts=dict(temperature_min_C=(dict(min=-40.),'operating temperature','including self-heating'),temperature_max_C=(dict(max=85.),'operating temperature','including self-heating')),
    package='127 (12.2 x 12.2 mm, MS127)',tech='shielded ferrite drum core power inductor',family='Fenghua MS127, shielded SMD power inductor, NiZn ferrite drum and ring core',heads=dict(L='L',dcr_mohm='DCR',rated_current_A='IDC')))
for size,(a,b,c),(e,f,g) in (('CD43',(4.5,4.0,3.2),(4.5,1.8,1.5)),('CD75',(7.8,7.0,5.0),(7.5,3.0,2.0)),('CD104F',(10.,9.,4.0),(9.5,3.75,2.5))):
    _cd('Me-TECH',size,'lcsc/C501729.pdf',size+r'-(?P<code>\d+R\d|\d{3})(?P<tol>[MK])T(?=\s)',['L','ft.typ','dcr.max','rated.max'],(a,b,f'{c} ±0.3 mm',round(c+.3,2)),(round(2*f+g,2),g,e),'Me-TECH CD series, Rev.01, distributor copy','Dimensions table, CD series',((None,r'10%typ'),(None,'40')),
        unit=dict(dcr=1e3),tol=TOL,rated="rated current of the table; the sheet's note: inductance drop 10 % typ. at rated Isat and temperature rise 40 °C typ. at Irms, without saying which of the two the column is; it is not marked typ or max",rated_drop=10,rated_rise=40,why='10 % drop or 40 °C rise, not said which')
_cd('3L Electronic','SMTDR107','lcsc/C326249.pdf',r'SMTDR107-(?P<code>\d{3})(?P<tol>[MK])(?=\s)',['L','ft.typ','dcr.max','isat.max','irms.max'],(10.,9.,'7.5 mm max',7.5),(10.,2.5,9.5),'3L Electronic SMTDR series, catalogue pages 9.1 to 9.4, distributor copy','p. 1 Shape and Dimensions',((1,r'△T=40℃\(Ta=20℃\)'),(1,r'10%'),(1,r'-30℃to105℃')),
    tol=TOL,unit=dict(ft=1.),fix=((r'2\.52 ?MHz','2520'),(r'1 KHz','1')),drop=10,rise=40,ta=20,facts=dict(temperature_min_C=(dict(min=-30.),'p. 1 Characteristics','operating'),temperature_max_C=(dict(max=105.),'p. 1 Characteristics','operating')),
    level=.25,rms='rms not stated',notes=['The table heads the resistance column (Ω) but prints 34 for 10 µH; the other sizes of the sheet show that these are mΩ.','The sheet defines one rated current as the smaller of 10 % inductance drop and 40 °C rise; the two columns of this size are taken as those two currents.'])
_cd('SHOU HAN','CY75','lcsc/C2929444.pdf',r'CY75-(?P<code>\d+R\d|\d{3})(?P<tol>[NMK])(?=\s)',['L','ft.typ','dcr.max','rated.max'],(7.8,7.0,'5.0 ±0.5 mm',5.5),(8.0,2.0,7.5),'SHOU HAN CY75 specification for approval, distributor copy, undated','p. 2 Dimensions',((None,r'ΔTof40°C'),(None,r'todropapproximately30%'),(None,r'-55°Cto\+125°C')),
    tol=TOL,unit=dict(dcr=1e3),fix=((r'100/0\.25','100'),(r'\s1/0\.25',' 1')),level=.25,rms='rms not stated',ta=25,rated='IDC column of the table; the notes define an Irms (40 °C rise) and an Isat (30 % drop) at 25 °C without saying which of the two the column is',rated_drop=30,rated_rise=40,why='30 % drop or 40 °C rise, not said which',
    facts=dict(temperature_min_C=(dict(min=-55.),'Notes 2','operating'),temperature_max_C=(dict(max=125.),'Notes 2 and 5','operating; ambient plus temperature rise')),notes=['The feature list of the sheet speaks of a metal dust core; the drawing shows an open ferrite-style drum. The core material is not stated.'],
    tech='unshielded drum core power inductor',family='SHOU HAN CY75, unshielded SMD power inductor, drum core')
_cd('SOREDE','SCD.5835','lcsc/C5374357.pdf',r'SCD\.5835\.DYF(?P<code>\d+R\d|\d{3})(?P<tol>[MK])T00(?=\s)',['L','ft.typ','dcr.max','isat.typ'],(5.8,5.2,'3.5 ±0.3 mm',3.8),(6.0,1.6,5.8),'SOREDE SRD-WI-3655, SCD.5835.DYF series, version B, 2024-09-21, distributor copy','p. 3 Dimension',((None,r'10%Maxinductancereduction'),(None,r'-40℃to\+105℃')),
    near=r'5835\.DYF\w+\s+[\d.]+\s',tol=TOL,unit=dict(dcr=1e3),fix=((r'100 / 0\.25','100'),),level=.25,rms='rms not stated',drop=10,absent=dict(irms_A='The sheet gives the saturation current only, no heating current.'),
    facts=dict(temperature_min_C=(dict(min=-40.),'note below the table','operating, including self-heating'),temperature_max_C=(dict(max=105.),'note below the table','operating, including self-heating'),storage_temperature_C=(dict(min=-40.,max=125.),'note below the table','storage')))
ABR = dict(unit=dict(dcr=1e3),tol=TOL)
SHEETS += [dict(ABR,id='abracon-ASPI-0428S',file='lcsc/C187292.pdf',maker='Abracon',series='ASPI-0428S',name=r'ASPI-0428S-(?P<code>\d+R\d|\d{3})(?=\s)',mpn=lambda m:f"ASPI-0428S-{m['code']}M-T",cols=['L','tol','dcr.max','rated.max'],fix=((r'(0428S) *- *(\w)(R| \d|\d)? ?(R|\d+) ?(\d)?(?=  )',lambda m:f"{m[1]}-"+''.join(x or '' for x in m.groups()[1:]).replace(' ','')),(r'(\.\d{3}) (\d)(?=\s)',r'\1\2'),(r'  M  ','  20  ')),
        freq=100,drop=None,rise=None,rated='IDC max. of the table, its definition not stated',why='definition not stated',rated_drop=0,rated_rise=0,says=((1,r'TestFrequencyis100KHz'),(1,r'M=±20%'),(1,r'-40ºCto\+85ºC')),revision='Abracon ASPI-0428S data sheet, revised 01.11.11, distributor copy',body=(4.7,4.7,3.0),lands=(5.3,1.5,5.3),
        dim='p. 3 Outline drawing: 4.7 ±0.3 mm square, height 3.0 mm max (body_mm: height maximum)',facts=dict(temperature_min_C=(dict(min=-40.),'p. 1 Operating temperature','operating'),temperature_max_C=(dict(max=85.),'p. 1 Operating temperature','operating'),storage_temperature_C=(dict(min=-40.,max=85.),'p. 1 Storage temperature','storage')),
        package='0428 (4.7 x 4.7 mm, ASPI-0428S)',tech='shielded ferrite power inductor',family='Abracon ASPI-0428S, SMD shielded power inductor',heads=dict(L='Inductance',dcr_mohm='RDC max.',rated_current_A='IDC max.'),nocurve='The sheet draws L against current for five values of the series, without scales that can be read safely; it was not read.'),
    dict(ABR,id='abracon-ASPI-0804T',file='lcsc/C187394.pdf',maker='Abracon',series='ASPI-0804T',name=r'ASPI-0804T-(?P<code>\d+R\d|\d{3})(?=\s)',mpn=lambda m:f"ASPI-0804T-{m['code']}M-T",cols=['L','tol','dcr.max','isat.max'],fix=((r'  M  ','  20  '),),freq=100,drop=10,says=((1,r'Inductance:100kHz'),(1,r'-10%'),(1,r'-40˚Cto\+85˚C')),
        revision='Abracon ASPI-0804T data sheet, revised 10.21.11, distributor copy',body=(13.5,9.5,5.5),lands=(13.21,7.37,2.79),dim='p. 2 Outline dimensions and Recommended Land Pattern: 13.5 mm max × 9.5 mm max, height 5.5 mm max (body_mm: all maximum)',absent=dict(irms_A='The sheet gives one current, IDC, defined by the inductance drop, and no heating current.'),
        facts=dict(temperature_min_C=(dict(min=-40.),'p. 1 Operating Temperature','operating'),temperature_max_C=(dict(max=85.),'p. 1 Operating Temperature','operating')),package='3316 (13.5 x 9.5 mm, ASPI-0804T)',tech='unshielded drum core power inductor',family='Abracon ASPI-0804T, SMD power inductor, drum core on a base',heads=dict(L='INDUCTANCE',dcr_mohm='DCR max',isat_A='IDC max')),
    dict(ABR,id='abracon-ASPI-6045S',file='lcsc/C187458.pdf',maker='Abracon',series='ASPI-6045S',name=r'ASPI-6045S-(?P<code>\d+R\d|\d{3}|R\d\d)(?=\s)',mpn=lambda m:f"ASPI-6045S-{m['code']}{'M' if 'R' not in m['code'] or float(m['code'].replace('R','.'))>4 else 'N'}-T",cols=['L','tol','dcr.typ','isat.typ','irms.typ','srf.min','skip'],fix=((r'  M  ','  20  '),(r'  N  ','  30  ')),freq=None,drop=30,rise=40,
        says=((2,r'-30%'),(2,r'40oCTYP'),(1,r'±30%'),(1,r'-40ºCto\+125ºC')),revision='Abracon ASPI-6045S data sheet, revised 06/22/2016, distributor copy',body=(6.0,6.0,4.5),lands=(6.2,2.8,5.7),dim='p. 3 Outline dimensions and Recommended Land Pattern: 6.0 ±0.3 mm square, height 4.5 mm max (body_mm: height maximum)',rise_amb='test conditions 20 ±15 °C',
        facts=dict(temperature_min_C=(dict(min=-40.),'p. 1 Operating Temperature','operating'),temperature_max_C=(dict(max=125.),'p. 1 Operating Temperature','operating'),dcr_tolerance_pct=(dict(min=-30.,max=30.),'p. 1 table head, DC Resistance','about the table value')),package='6045 (6 x 6 mm, ASPI-6045S)',tech='magnetically shielded wire wound power inductor',
        family='Abracon ASPI-6045S, wire wound magnetically shielded SMD power inductor',heads=dict(L='Inductance',dcr_mohm='DC Resistance (±30%)',isat_A='Saturation Current',irms_A='Temperature Rise Current',srf_MHz='Min. Self resonant frequency'))]
IDC25 = 'DC current at which the inductance falls 25 % or the temperature rises 40 °C, whichever is smaller; ambient 25 °C'
for kind,(a,h),freq in (('SLH0703S',(7.3,3.5),1),('SLH0704S',(7.3,4.5),1),('SLH1205S',(12.0,6.0),1)):
    SHEETS.append(dict(id=f'sunltech-{kind}',file='lcsc/C181847.pdf',maker='Sunltech',series=kind,name=kind+r'(?P<code>\d+R\d|R\d\d|\d{3})(?P<tol>[MY])TT(?=\s)',cols=['L','tol','dcr.max','rated.max'],fix=((r'\s1KHz/1V\s|\s1V/1K\s','  '),),near=kind+r'\w+\s+[\d.]+\s*±',freq=freq,level=1.,rms='rms not stated',drop=None,rise=None,ta=25,
        rated=IDC25,rated_drop=25,rated_rise=40,why='25 % drop or 40 °C rise, whichever is smaller',says=((None,'25%'),(None,'40')),revision='Sunltech SLH series, Rev.02, distributor copy',body=(a,a,h),lands=None,nolands='The sheet gives the size of the bottom terminals, no land pattern.',
        dim=f'p. 1 Dimensions, {kind}: {a:g} ±0.3 mm square, height {h:g} mm max (body_mm: height maximum)',package=f'{re.sub("[^0-9]","",kind)} ({a:g} x {a:g} mm, {kind})',tech='shielded ferrite drum core power inductor',family=f'Sunltech {kind}, SLH series shielded high current SMD power inductor',
        heads=dict(L='Inductance',dcr_mohm='DCR max.',rated_current_A='IDC max.')))
for kind,s,h,(a,b,c) in (('SLW4030S',4.0,3.0,(1.9,1.1,3.7)),('SLW5040S',5.0,4.0,(2.1,1.5,4.4)),('SLW8040S',8.0,4.2,(3.8,2.2,7.5))):
    SHEETS.append(dict(id=f'sunltech-{kind}',file='lcsc/C206393.pdf',maker='Sunltech',series=kind,name=kind+r'(?P<code>\d+R\d|R\d\d|\d{3})(?P<tol>[MN])ST(?=\s)',cols=['L','tol','dcr.typ','srf.min','isat.typ','irms.typ'],near=kind+r'\w+\s+[\d.]+\s*±',unit=dict(dcr=1e3),freq=100,level=1.,rms='rms not stated',freqcol='table head',ta=20,drop=30,rise=40,
        says=((None,r'dropsapproximate30%'),(None,r'=40°C\)from20°C')),revision='Sunltech SLW-S series, Rev.01, distributor copy',body=(s,s,h),lands=(round(a+2*b,2),a,c),dim=f'p. 2 Dimensions, {kind[:-1]}: {s:g} mm square, height {h:g} mm max (body_mm: height maximum); a, b, c of the table',
        facts=dict(dcr_tolerance_pct=(dict(min=-30.,max=30.),'table head, DC Resistance','about the table value')),package=f'{kind[3:7]} ({s:g} x {s:g} mm, {kind})',tech='magnetic-resin shielded wire wound power inductor',family=f'Sunltech {kind}, SLW-S series SMD power inductor',
        heads=dict(L='Inductance',dcr_mohm='DC Resistance ±30%',srf_MHz='Min. Self-resonant Frequency',isat_A='Saturation Current Isat',irms_A='Heat Rating Current Irms')))
# CENKER CKL: axial, coated; the name carries the inductance with its unit and the tolerance
for kind,(d,l),(q,sat),said in (('CKL0307',(3.2,7.0),(1,0),'3.0 or 3.2'),('CKL0410',(4.0,10.5),(1,0),'4.0'),('CKL0412',(5.0,12.7),(0,1),'4.5 or 5.0'),('CKL0510',(5.0,11.0),(1,0),'5.0'),('CKL0514',(5.5,15.0),(1,1),'5.0 or 5.5')):
    _leaded(f'cenker-{kind}',kind,'lcsc/C354661.pdf',['L','tol']+['q.min']*q+['fq.typ' if q else 'ft.typ','dcr.max','srf.min' if not sat else 'srf.typ']+(['isat.max','irms.max'] if sat else ['rated.max']),(l,d,d),f'p. 2 Appearance Dimensions, {kind}: axial leaded, body {l:g} mm long max, diameter {said} mm max',((-25.,85.),None,'p. 4 Electrical Characteristics (4)'),
        maker='CENKER',name=kind+r'[-*](?P<n>[\d.]+[um]H)/[KM](?=\s)',mpn=lambda m,kind=kind:m[0].replace('*','-'),near=kind+r'[-*][\d.]+[um]H/',unit=dict(dcr=1e3,amp=1e-3,fq=1e3,ft=1e3),fix=((r'\s1k/',' '),(r'\s1kHz\s','  0.001  '),(r'\s79\.6k(Hz)?\s','  0.0796  '),(r'(0\.\d+|\d\.\d+)M(?=\s)',r'\1')),freq=None,ta=25,drop=10,rise=40,typical=False,srf_typ='reference value',
        rated='DC current at which the inductance falls 10 % or the temperature rises 40 °C, whichever is lower; ambient 25 °C',rated_drop=10,rated_rise=40,why='10 % drop or 40 °C rise, whichever is lower',says=((4,'10%'),(4,r'△T≤40°C\)from25°C'),(4,'-25～85℃|-25~85℃')),revision='CENKER CKL series, distributor copy, undated',
        heads=dict(L='Inductance',dcr_mohm='DCR (Max)',srf_MHz='SRF (Ref.)' if sat else 'SRF (Min)',q_ratio='Q (Min)',q_test_frequency_kHz='Frequency',isat_A='Isat. (Max)',irms_A='Irms. (Max)',rated_current_A='Rated Current (Max)'),jump=.7,
        package=f'axial ({l:g} x {d:g} mm body, {kind})',tech='unshielded ferrite core axial leaded inductor, epoxy coated',family=f'CENKER {kind}, CKL series axial fixed inductor, epoxy coated')
# Shunxiangnuo (SXN) PK: radial drum cores, a watermark across the pages
SXNW = (0,0,600,900,'[ＳＸＮ诺翔－顺]+')
QF = ['q.min','fq.typ','?srf.min','dcr.max']
SA = ['isat.max','irms.max']
for kind,cols,d,h,pitch in (('PK0406',QF+['rated.max'],5.5,8.0,2.0),('PK0608',QF+['rated.max'],7.5,11.0,2.5),('PK0707',QF+SA,8.5,9.5,5.0),('PK0810',QF+['rated.max'],10.0,13.0,5.0),('PK0912',['dcr.max','rated.max'],12.0,15.0,5.0),('PK1010',QF+SA,12.0,13.0,5.0),('PK1018',['dcr.max']+SA,12.0,21.0,6.0),('PK1213',['dcr.max']+SA,14.0,16.0,7.5)):
    amps = kind=='PK0912'
    _leaded(f'sxn-{kind}',kind,'lcsc/C400315.pdf',['L','skip']+cols,(d,d,h),f'p. 2 dimension table, {kind}: radial leaded, diameter {d:g} mm max, height {h:g} mm max, lead pitch {pitch:g} ±0.5 mm (body_mm: diameter twice, all maximum)',((-40.,125.),None,'p. 1 Operating Temperature, including self-heating'),
        maker='Shunxiangnuo (SXN)',crop=SXNW,name=kind+r'-(?P<code>\d+R\d|\d{3})(?P<tol>[MK])(?=\s)',near=kind+r'-\d+\w*\s',tol=TOL,unit=dict(dcr=1e3,amp=1. if amps else 1e-3),freq=1,ta=25,drop=10,rise=40,jump=.6,
        fix=((r'(?<=\d[MK])-\s*□*',' '),(r'(?<=\s)([\d.]+)MH[zZ]',lambda m:f'{float(m[1])*1e3:g}'),(r'KH[zZ]',''),(r'(K\s+\d+\s+(?:252|79\.6|25\.2))(\s+\d+\.\d\d\s+\d+)$',r'\1  -\2'))+(() if amps else ((r'\s(\d\.\d{3})$',r'  \1?'),)),
        rated='DC current at which the inductance falls 10 % or the temperature rises 40 °C, whichever is smaller; ambient 25 °C',rated_drop=10,rated_rise=40,why='10 % drop or 40 °C rise, whichever is smaller',says=((None,r'temperatureriseisΔT40℃\(Ta=25℃\)'),(None,'10%')),revision='Shunxiangnuo (SXN) PK series unshielded DIP power inductors, distributor copy, undated',
        heads=dict(L='Inductance @1 kHz',dcr_mohm='DCR Max',srf_MHz='SRF Min',q_ratio='Q Min',q_test_frequency_kHz='Q Test Freq.',isat_A='Saturation Current Max',irms_A='Temperature Rise Current Max',rated_current_A='Rated Current Max'),
        notes=['The table heads the two current columns with (A) but prints 6600 for small values: taken as mA, the unit the other sizes of the sheet are headed with.'] if 'isat.max' in cols else [],package=f'radial ({d:g} mm diameter, {kind})',tech='unshielded ferrite drum core radial leaded power inductor',family=f'Shunxiangnuo (SXN) {kind}, PK series unshielded DIP power inductor')


# Panasonic PCC (automotive power choke coils, metal composite): three catalogues; two heating currents per part, for two test boards
def _pcc(type_,name,file,body,lands,rth,line,revision,tmin,tmax,size=None,**extra):
    four,multi = '4-layer FR4 board, 1.6 mm (condition A)','multilayer board with high heat dissipation (condition B)'
    l,w,h = body
    SHEETS.append(dict(dict(id=f'panasonic-{type_}',file=f'ind/pana-{file}.pdf',maker='Panasonic',series=f'PCC-{type_}',name=name,codenear=.08,cols=['L','dcr.typ','dcr.max','irms_40K_rise_multilayer_board_A.typ','irms.typ','isat.typ'],near=name.replace(r'(?P<code>','(?:')+r'\s+[\d.]+\s',quiet=r'ETQ\w+\s+ETQ|^\s*ETQ\w+\s*$|reference',
        fix=((r'[()\[\]]',' '),(r'±\s*\d+(\.\d+)?%?',' '),(r'^.*?(ETQP\w+(?:\s+[\d.]+){6})\b.*$',r'\1')),tol=20,freq=100,freqcol='note *1',dcr_ta=20,drop=30,rise=40,rise_amb='ambient temperature not stated',typical=True,board=four+', note *3',
        conds=dict(irms_40K_rise_multilayer_board_A=f'DC current for a temperature rise of 40 °C, ambient temperature not stated; typical; {multi}, note *2'),nopanel=PICTURE,nopanel_heat=PICTURE_HEAT,figures={'suffix2':'_multilayer_board','irms2':'irms_40K_rise_multilayer_board_A','board':'DC; '+four+'; ambient not stated; for reference','board_multilayer_board':'DC; '+multi+'; ambient not stated; for reference'},
        body=size or body,lands=lands,dim=f'Dimensions page, PCC-{type_}: {l:g} × {w:g} mm, height {h:g} mm max (body_mm: height maximum); Recommended land pattern page',revision=revision,says=((None,rf'Tc:-{-tmin}(°C|℃)(to|~)\+{tmax}(°C|℃)'),(None,'100kHz'),(None,rf'{rth}K/W')),
        facts=dict(temperature_min_C=(dict(min=float(tmin)),'p. 1 Temperature rating','case temperature, including self-temperature rise'),temperature_max_C=(dict(max=float(tmax)),'p. 1 Temperature rating','case temperature, including self-temperature rise'),
            thermal_resistance_K_W=(dict(typ=float(rth)),'note *2 below the table','approximate; '+multi)),
        package=f'{type_[1:5]} ({l:g} x {w:g} mm, PCC-{type_})',tech='magnetically shielded metal composite power choke coil, automotive grade',family=f'Panasonic PCC-{type_}, {line}, power choke coil (automotive grade), metal composite core',
        noloss='The catalogue gives no core-loss or AC-resistance data.',heads=dict(L='Inductance L0',dcr_mohm='DCR Typ. (max.)',irms_A='Rated current △T = 40 K, in brackets',irms_40K_rise_multilayer_board_A='Rated current △T = 40 K',isat_A='Rated current △L = -30 %',),
        notes=["The code in the part number is rounded; inductance_uH is the table's L0."]),**extra))


CODE = r'(?P<code>\d+R\d|R\d\d|\d{3})'
for type_,name,body,lands,rth in (('M0530M','ETQP3M'+CODE+'YFP',(5.5,5.0,3.0),(7.2,2.2,3.6),52),('M0540M','ETQP4M'+CODE+'YFP',(5.5,5.0,4.0),(7.2,2.2,3.6),48),('M0630M','ETQP3M'+CODE+'YFN',(6.5,6.0,3.0),(8.8,2.8,3.6),44),('M0645M','ETQP4M'+CODE+'YFN',(6.5,6.0,4.5),(8.8,2.8,3.6),37),
        ('M0754M','ETQP5M'+CODE+'YFM',(7.5,7.0,5.4),(10.0,2.8,3.6),31),('M0750M','ETQP5M'+CODE+'YGM',(7.5,7.0,5.0),(10.0,2.8,3.6),29),('M0854M','ETQP5M'+CODE+'(?:YF|GA)K',(8.5,8.0,5.4),(12.4,3.8,4.0),27),('M0850M','ETQP5M'+CODE+'YGK',(8.5,8.0,5.0),(12.4,3.8,4.0),29),
        ('M1054M','ETQP5M'+CODE+'YFC',(10.7,10.0,5.4),(13.7,6.1,4.8),23),('M1050M','ETQP5M'+CODE+'YGC',(10.7,10.0,5.0),(13.7,6.1,4.8),26),('M1040ML','ETQP4M'+CODE+'KLC',(10.9,10.0,4.0),(12.7,5.8,5.0),27),('M1050ML','ETQP5M'+CODE+'YLC',(10.9,10.0,5.0),(13.9,6.5,7.9),23),
        ('M1060ML','ETQP6M'+CODE+'(?:YL|KL|GA)C',(10.9,10.0,6.0),(13.9,6.5,7.9),23)):
    _pcc(type_,name,'AGL0000C59',body,lands,rth,'high saturation M series','Panasonic AGL0000C59, 6-Nov-26',-40,170,alias={'ETQ5M470YFK':'ETQP5M470YFK'},**(dict(size=lambda m,g:(11.1 if m[0]=='ETQP4MR19KLC' else 10.9,10.0,4.0)) if type_=='M1040ML' else {}))
for type_,name,body,lands,rth in (('M0530M-LP','ETQP3M'+CODE+'KVP',(5.5,5.0,3.0),(6.756,2.946,2.79),51),('M0630M-LP','ETQP3M'+CODE+'KVN',(6.4,6.0,3.0),(8.255,3.429,3.429),44),('M0840M-LP','ETQP4M'+CODE+'KVK',(8.5,8.0,4.0),(9.652,4.826,5.334),36),
        ('M1040M-LP','ETQP4M'+CODE+'KVC',(10.7,10.0,4.0),lambda m,g:(12.192,5.842,4.953) if m['code']=='1R0' else (12.065,5.187,3.251),27)):
    _pcc(type_,name,'AGL0000C63',body,lands,rth,'low profile LP series','Panasonic AGL0000C63, 1-Jul-26',-55,170)
for type_,name,body,rth in (('M1280MF','ETQP8M'+CODE+'JFA',(13.2,12.6,8.0),20),('M15A0MF','ETQPAM'+CODE+'JFW',(17.2,15.6,10.5),13.8)):
    _pcc(type_,name,'AGL0000C62',body,None,rth,'large current MF series','Panasonic AGL0000C62 (Japanese), 2025/7/10',-40,160,nolands='Four pads, two per terminal, whose sizes the sheet draws for each value; not turned into rectangles.',tol=20)
# panel titles that are misprinted, or garbled in the text layer: the part of the table that each stands for
COL30_TITLES = {'ETQP3M2208/208/208/20HFN':'ETQP3M220HFN','ETQP4M2R2FN':'ETQP4M2R2KFN','▲ETQP4M330KFN':'ETQP4M330KFN','ETQP5M2R2YTC':'ETQP5M2R5YTC'}
for type_,name,body,lands,rth,line,rev,tmin,tmax,extra in (('M0754MS','ETQP5M'+CODE+'TTM',(7.5,7.0,5.4),(10.0,2.8,3.6),31,'MS',"1-Jul-26",-40,170,{}),('M0854MS','ETQP5M'+CODE+'YSK',(8.5,8.0,5.4),(10.5,4.826,6.0),27,'MS',"1-Jul-26",-40,170,{}),
        ('M1054MS','ETQP5M'+CODE+'YTC',(10.9,10.0,5.4),(13.7,6.1,4.8),23,'MS',"1-Jul-26",-40,170,{}),('M105xMS','ETQP5M'+CODE+'YSC',(10.9,10.0,5.6),(13.9,6.5,7.9),23,'MS',"1-Jul-26",-40,170,dict(size=lambda m,g:(10.9,10.0,{.68:5.0,1.9:5.0,20.:5.6,44.:5.4}[g['L']]))),
        ('M1060MS','ETQP6M'+CODE+'YSC',(10.9,10.0,6.0),(13.9,6.5,7.9),23,'MS',"1-Jul-26",-40,170,{}),('M0648M-LE','ETQP4M'+CODE+'KFN',(6.4,6.0,4.8),(7.4,2.0,2.2),36,'LE',"1-Jul-26",-40,170,{}),('M0748M-LE','ETQP4M'+CODE+'KFM',(7.4,7.0,4.8),(8.4,3.0,2.2),31,'LE',"1-Jul-26",-40,170,{}),
        ('M0750M-LL','ETQP5M'+CODE+'CVM',(7.9,7.0,5.0),(8.4,3.0,3.38),29,'LL',"10-Jul-25",-55,155,{}),('M0530M-H','ETQP3M'+CODE+'HFP',(5.5,5.0,3.0),(7.2,2.2,3.6),20,'H',"6-Aug-21",-40,150,{}),('M0630M-H','ETQP3M'+CODE+'HFN',(6.5,6.0,3.0),(8.8,2.8,3.6),20,'H',"6-Aug-21",-40,150,{})):
    _pcc(type_,name,'AGL0000COL30',body,lands,rth,dict(MS='high vibration resistant MS series',LE='low DCR LE series',LL='low DCR LL series',H='high frequency, low loss H series')[line],f'Panasonic AGL0000COL30, 2026.11, page dated {rev}',tmin,tmax,**dict(dict(codenear=.1) if line=='MS' else {},alias=COL30_TITLES,**extra))


# Eaton (Coiltronics) sheets kept by a distributor; the table's OCL is the inductance, the code in the name the rated value
EATON = dict(maker='Eaton',unit=dict(dcr=1e3),tol=20,freq=100,level=.25,rms='rms',rise=40,ta=20,dcr_ta=20,rise_amb='ambient temperature not stated')
SHEETS += [dict(EATON,id='eaton-MP2A',file='lcsc/C2455898.pdf',series='MP2A',name=r'MP2A-(?P<code>\d+R\d|R\d\d|\d{3})-R(?=\s)',codenear=.25,cols=['skip','L','dcr.typ','irms.typ','isat.typ','volt_time_10pct_core_loss_V_us.typ'],freqcol='note 1',drop=30,typical=True,pages=(2,),revision='Eaton Technical Data 4112, July 2017, distributor copy',
        conds=dict(volt_time_10pct_core_loss_V_us='volt-time product at 300 kHz that gives a core loss of 10 % of the total losses for 40 °C temperature rise'),says=((2,r'100kHz,\.25Vrms'),(2,r'30%rolloffat\+20°C'),(2,r'∆Tof40°Cwithoutcoreloss'),(1,r'-40°Cto\+125°C')),body=(7.5,5.2,1.8),lands=(7.5,5.4,2.0),
        dim='p. 2 Dimensions and PCB pad layout: 7.5 mm max over the terminals × 5.2 mm max, height 1.8 mm max (body_mm: all maximum)',facts=dict(temperature_min_C=(dict(min=-40.),'p. 1 Environmental data','ambient plus self-temperature rise'),temperature_max_C=(dict(max=125.),'p. 1 Environmental data','ambient plus self-temperature rise')),
        package='MP2A (7.5 x 5.2 mm)',tech='shielded MPP toroid power inductor',family='Eaton MP2A, MICRO-PAC PLUS low profile toroid power inductor, molybdenum permalloy core',nocurve='The sheet draws a common per-cent curve of inductance against per cent of Isat; it was not read.',noloss='The sheet gives a volt-time limit per part and a derating figure; no loss figures in watts, no AC-resistance data.',
        heads=dict(L='OCL ±20 %',dcr_mohm='DCR typ.',irms_A='I RMS',isat_A='I SAT',volt_time_10pct_core_loss_V_us='Volt µsec'),notes=['The part number carries the rated inductance; inductance_uH is the open circuit inductance of the table, which stands up to 21 % off it.']),
    dict(EATON,id='eaton-HCMA1707',file='lcsc/C445486.pdf',series='HCMA1707',name=r'HCMA1707-(?P<code>\d+R\d|\d{3})-R(?=\s)',unit=dict(dcr=1.),cols=['L','inductance_at_isat_uH.min','irms.typ','isat.typ','dcr.typ','dcr.max','k.typ'],freqcol='note 1',ta=25,drop=20,typical=True,pages=(2,),revision='Eaton Technical Data 10296, August 2014, distributor copy',
        conds=dict(inductance_at_isat_uH='full load inductance: 100 kHz, 0.25 Vrms, at Isat, 25 °C'),says=((2,r'100kHz,0\.25Vrms'),(2,r'20%rolloffat\+25°C'),(2,r'riseof40°Cwithoutcore'),(1,r'-55°Cto\+125°C')),body=(17.2,16.85,7.0),lands=(18.2,11.2,12.8),dim='p. 2 Dimensions: 17.20 ±0.30 × 16.85 ±0.30 mm, height 7.0 mm max (body_mm: height maximum)',
        facts=dict(temperature_min_C=(dict(min=-55.),'p. 1 Environmental data','ambient plus self-temperature rise'),temperature_max_C=(dict(max=125.),'p. 1 Environmental data','ambient plus self-temperature rise')),package='1707 (17.2 x 16.9 mm, HCMA1707)',tech='magnetically shielded powder iron high current power inductor, automotive grade',
        family='Eaton HCMA1707, Coiltronics high current power inductor, automotive grade, powder iron core',nocurve='The sheet draws a common per-cent curve of inductance against per cent of Isat; it was not read.',noloss='The sheet has a core loss against flux density figure and a K-factor per part (core_flux_k_factor_G_per_uH_A); the figure was not digitized. No AC-resistance data and no model.',
        heads=dict(L='OCL ±20 %',inductance_at_isat_uH='FLL min.',irms_A='Irms',isat_A='Isat',dcr_mohm='DCR @ 20 °C (typical, maximum)',core_flux_k_factor_G_per_uH_A='K-factor')),
    dict(ABR,id='abracon-ASPI-0403S',file='lcsc/C187230.pdf',maker='Abracon',series='ASPI-0403S',name=r'ASPI-0403S-(?P<code>\d+R\d|\d{3})M(?=\s)',mpn=lambda m:m[0]+'-T',cols=['L','tol','dcr.max','rated.max'],fix=((r'(?<=\S) (?=\S)',''),(r'\sM\s',' 20 ')),freq=100,drop=None,rise=None,rated='IDC max. of the table, its definition not stated',why='definition not stated',rated_drop=0,rated_rise=0,
        says=((1,r'TestFrequencyis100KHz'),(1,r'M=±20%'),(1,r'-40°Cto\+85°C')),revision='Abracon ASPI-0403S data sheet, revised 07.08.14, distributor copy',body=(6.6,4.45,2.92),lands=(6.86,4.06,3.56),dim='p. 4 Outline dimension and Recommended land patterns: 6.60 mm max × 4.45 mm max, height 2.92 mm max (body_mm: all maximum)',
        facts=dict(temperature_min_C=(dict(min=-40.),'p. 1 Operating temperature','operating'),temperature_max_C=(dict(max=85.),'p. 1 Operating temperature','operating')),package='1608 (6.6 x 4.45 mm, ASPI-0403S)',tech='shielded ferrite power inductor',family='Abracon ASPI-0403S, SMD shielded inductor',
        nocurve='The sheet draws L against current as small pictures for some values of the series; they were not read.',heads=dict(L='Inductance',dcr_mohm='RDC max.',rated_current_A='IDC max.')),
    dict(ABR,id='abracon-ASPI-0628',file='lcsc/C1332251.pdf',maker='Abracon',series='ASPI-0628',name=r'ASPI-0628-(?P<code>\d+R\d|\d{3})(?=\s)',mpn=lambda m:f"ASPI-0628-{m['code']}{'N' if m['code'] in ('0R9','1R5','2R2','3R0') else 'M'}-T1",unit=dict(dcr=1.),cols=['L','tol','dcr.typ','isat.typ','irms.typ'],fix=((r'±20%?',''),(r'\sM\s',' 20 '),(r'\sN\s',' 30 ')),freq=100,level=1.,rms='rms',freqcol='note 5',drop=30,rise=40,
        says=((1,r'100KHz,1Vrms'),(1,r'-30%'),(1,r'40oCTYP'),(1,r'-25˚Cto\+120˚C')),revision='Abracon ASPI-0628 data sheet, revised 03.16.12, distributor copy',body=(6.0,6.0,2.8),lands=(6.3,3.1,5.7),dim='p. 2 Outline drawing and Recommended Land Pattern: 6.0 ±0.2 mm square, height 2.8 mm max (body_mm: height maximum)',
        facts=dict(temperature_min_C=(dict(min=-25.),'p. 1 Operating Temperature','including self generated heat'),temperature_max_C=(dict(max=120.),'p. 1 Operating Temperature','including self generated heat')),package='0628 (6 x 6 mm, ASPI-0628)',tech='magnetic powder shielded ferrite power inductor',family='Abracon ASPI-0628, low profile shielded SMD power inductor',
        heads=dict(L='Inductance',dcr_mohm='DCR',isat_A='Saturation Current',irms_A='Temperature Rise Current'),notes=['The sheet gives a tolerance of the DC resistance (±30 % for small values, ±20 % for large ones) without a clear limit between them.'])]
_leaded('bourns-5700','5700','ind/bourns-5700_series.pdf',['L','rated.max','Lbias.typ','dcr.max','#a','#b','skip','skip'],lambda m,g:(round(g['dim']['a']*25.4,2),round(g['dim']['b']*25.4,2),round(g['dim']['a']*25.4,2)),lambda m,g:f"p. 1 drawing, vertical mount: toroid {g['dim']['a']} in diameter max, {g['dim']['b']} in thick max; {INCH} (body_mm: diameter, thickness, height, all maximum)",
    ((-55.,105.),None,'p. 1 Features'),name=r'(?<=\s)57(?P<n>\d\d)-RC(?=\s)',near=r'57\d\d-RC\s+[\d.]+\s',tol=15,freq=1,drop=None,revision='Bourns 5700 series data sheet, REV. 07/16',heads=dict(BHEAD),package=lambda m:'toroid (5700 series)',tech='toroid power inductor',family='Bourns 5700 (former J. W. Miller), high current toroid inductor',jump=9,says=((1,r'-55to105°C'),(1,r'REV07/16|REV\.07/16')),
    rated='I max. of the table; the sheet does not say what limits it',why='limit not stated',rated_drop=0,rated_rise=0,bias='rated_current_A',biastol="the biased value is the sheet's minimum")


# Fastron pluggable (radial leaded) ferrite chokes: one sheet per type, common definitions on page 1
FAST = ((1,r'causesa40°Ccomponenttemperaturerisefrom25°C'),(1,r'inductivitydrop10%\(typ\.\)'),(1,r'-55°Cto\+125°C\(includingcomponentself-heating\)'),(1,r'-55°Cto\+150°C\(includingcomponentself-heating\)'),(1,'DCR(max|\\(max\\))Measuredat25°Cambient'))
YY = (r'^(\S+?-\d+R?\d*)X-YY',r'\1J-YY')
for kind,file,cols,d,h,hot,unit,xy,note,rev in (
        ('11P','059/DOC027059874',['L','ft.typ','skip','q.min','fq.typ','srf.min','dcr.max','isat.typ','irms.max'],10.5,15.0,125.,dict(L=1e3,ft=1e3,fq=1e3,dcr=1e3),((.01,10),(10,1e6),(131,589)),'','12 Aug 2022'),
        ('07P','059/DOC027059919',['L','ft.typ','skip','q.min','fq.typ','srf.min','dcr.max','irms.max'],7.2,11.0,125.,dict(ft=1e3,fq=1e3,dcr=1e3,amp=1e-3),((.001,1),(100,1e4),(131,608)),'loose version -50; the taped version -51 is 12.5 mm high with 5.0 mm pitch','29 Jul 2022'),
        ('11PHC','059/DOC027059960',['L','ft.typ','skip','dcr.max','isat.typ','irms.max'],10.5,15.0,125.,dict(L=1e3,ft=1e3,dcr=1e3),((.1,100),(1,1e5),(140,622)),'','29 Aug 2022'),
        ('07HVP','862/DOC027862737',['L','ft.typ','skip','srf.typ','dcr.max','irms.max','isat.typ'],8.3,10.0,150.,dict(dcr=1e3),((.1,10),(10,1e4),(137,759)),'version without tube; 07HVP/T with tube is 9.2 mm in diameter and 10.5 mm high','25 Aug 2022')):
    hv = kind=='07HVP'
    _leaded(f'fastron-{kind}',kind,f'ind/fastron-{file}.pdf',cols,(d,d,h),f'p. 4 drawing: radial leaded, diameter {d:g} mm max, height {h:g} mm max, lead pitch {3.5 if kind=="07P" else 5.0} mm{"; "+note if note else ""} (body_mm: diameter twice, all maximum)',((-55.,hot),None,'p. 1 Operating Temperature, including component self-heating'),
        maker='Fastron',crop=(230,270,370,400),pages=(4,),name=kind+r'-'+(r'(?!152)' if kind=='11PHC' else '')+r'(?P<code>\d{3})(?P<tol>[JK])-(?:YY|51)',mpn=lambda m:m[0].replace('YY','50'),near=kind+r'-\d{3}\w-\S+\s',tol=dict(J=5,K=10),unit=unit,ta=25,dcr_ta=25,drop=10,rise=40,typical=True,srf_typ=hv,
        fix=((r'1\s*@\s*0\.25\s*V','1'),)+((YY,) if kind=='07P' else ((r'^(\S+?-\d+)X-YY',r'\1K-YY'),)),level=.25 if hv else None,jump=.6,says=FAST+((4,rev.replace(' ','')),),revision=f'Fastron {kind} data sheet, revision date {rev}, distributor copy',
        heads=dict(L='L',dcr_mohm='DCR max',srf_MHz='SRF typ' if hv else 'SRF min',q_ratio='Q min',q_test_frequency_kHz='fQ',inductance_test_frequency_kHz='fL',isat_A='Isat typ' if kind!='11PHC' else 'Isat',irms_A='Rated DC Current' if kind=='07P' else 'Imax'),
        absent=dict(isat_A='The table gives one rated DC current, which page 1 defines by a 40 °C rise; no saturation current.') if kind=='07P' else {},
        noloss='The data sheet gives no core-loss or AC-resistance data; it draws impedance and L against frequency for a few values.',package=f'radial ({d:g} mm diameter, {kind})',tech='ferrite drum core radial leaded power inductor',family=f'Fastron {kind}, pluggable (pin type) inductor, ferrite drum core'+(', for voltages up to 400 V DC' if hv else ''))
    if hv:
        SHEETS[-1]['facts']['voltage_max_V'] = (dict(max=400.),'p. 4 title','DC; "For High Voltages up to 400V DC"')
    _charts(f'fastron-{kind}',dict(page=4,labels={'11P':(100,470,10000,18000,100000),'07P':(200,1000,1800,8200),'11PHC':(10,100,1000,10000),'07HVP':(100,680,1000)}[kind],at=xy[2],x=('log',*xy[0]),y=('log',*xy[1]),title='Typical Ls vs Current',cond='typical; temperature not stated in the figure'))


# APV TNR: one catalogue, a table per size; only the values from 10 µH on (three-digit codes) are taken
for size,s,h,b,(gap,pad,across) in (('3010',3.0,1.0,.2,(1.5,.8,2.7)),('3012',3.0,1.2,.2,(1.5,.8,2.7)),('3015',3.0,1.5,.2,(1.5,.8,2.7)),('4012',4.0,1.2,.2,(1.9,1.1,3.7)),('4018',4.0,1.8,.2,(1.9,1.1,3.7)),('4020',4.0,2.0,.2,(1.9,1.1,3.7)),('4026',4.0,2.6,.2,(1.9,1.1,3.7)),('4030',4.0,3.0,.2,(1.9,1.1,3.7)),
        ('5012',5.0,1.2,.2,(2.3,1.4,4.2)),('5020',5.0,2.0,.2,(2.3,1.4,4.2)),('5040',5.0,4.0,.2,(2.3,1.4,4.2)),('5045',5.0,4.5,.2,(2.3,1.4,4.2)),('6020',6.0,2.0,.3,(2.8,1.7,5.7)),('6028',6.0,2.8,.3,(2.8,1.7,5.7)),('6045',6.0,4.5,.3,(2.8,1.7,5.7)),('8040',8.0,4.2,.3,(3.8,2.2,7.5)),('8065',8.0,6.5,.3,(3.8,2.2,7.5))):
    SHEETS.append(dict(id=f'apv-TNR{size}',file='lcsc/C42380139.pdf',maker='APV',series=f'TNR{size}',name=f'TNR{size}'+r'S-(?P<code>\d{3})(?P<tol>[MK])TF(?=\s)',near=f'TNR{size}'+r'S-\d{3}\S*\s+[\d.]+\s',cols=['L','skip','dcr.max','srf.min','irms_rated.max','irms.typ','isat_rated.max','isat.typ'],unit=dict(dcr=1e3),tol=TOL,freq=100,level=1,ta=20,dcr_ta=20,drop=30,rise=40,jump=.6,
        body=(s,s,h),lands=(gap+2*pad,gap,across),dim=f'p. 2 Dimensions & recommended land pattern, row TNR{size}: {s:g} ±{b} mm square, height {h:g} mm max (body_mm: height maximum); lands: gap {gap}, pad {pad}, {across} mm across',revision='APV TNR series catalogue, revised 2026-06-18, distributor copy',
        says=((None,'dropsapproximate30%'),(None,'=40°C\\)from20°Cambient'),(1,'-45℃~\\+125℃\\(Includingselfheating'),(None,'referencedto20°Cambient')),facts=dict(temperature_min_C=(dict(min=-45.),'p. 1 Features','operating, including self-heating'),temperature_max_C=(dict(max=125.),'p. 1 Features','operating, including self-heating')),
        heads=dict(L='Inductance @100 kHz, 1 V',dcr_mohm='DC Resistance Max.',srf_MHz='Self-resonant Frequency Min.',irms_A='Heat Rating Current Irms Typ.',isat_A='Saturation Current Isat Typ.',irms_rated_A='Heat Rating Current Irms Max.',isat_rated_A='Saturation Current Isat Max.'),package=f'{size} ({s:g} x {s:g} mm, TNR{size})',tech='magnetic-resin shielded ferrite core wound power inductor',family=f'APV TNR{size}, TNR series wire wound SMD power inductor, magnetic-resin shielded',
        notes=['The sheet gives each rated current twice, as Max. and Typ.; the values under Max. are the lower ones and stand in isat_rated_A and irms_rated_A; the sheet does not explain the two columns further.'],nocurve='The sheet draws L against current for three values of the size only, as a picture; it was not read.'))


# Taiyo Yuden CB: wound chip inductors 1608 to 3225, one catalogue chapter (pages 68 to 70 of the 2017 general catalogue)
for kind,(l,w,h),dt,(pad,gap,across),what in (('CBMF1608',(1.6,.8,1.0),.2,(.55,.7,1.0),'low loss'),('CB2012',(2.0,1.25,1.45),.2,(.6,1.0,1.45),'standard'),('CBC2012',(2.0,1.25,1.45),.2,(.6,1.0,1.45),'high current'),('CBL2012',(2.0,1.25,1.0),.1,(.6,1.0,1.45),'low profile'),('CB2016',(2.0,1.6,1.8),.2,(.6,1.0,1.8),'standard'),('CBC2016',(2.0,1.6,1.8),.2,(.6,1.0,1.8),'high current'),
        ('CB2518',(2.5,1.8,2.0),.2,(.6,1.5,2.0),'standard'),('CBC2518',(2.5,1.8,2.0),.2,(.6,1.5,2.0),'high current'),('CBC3225',(3.2,2.5,2.7),.2,(.85,1.7,2.7),'high current')):
    series = kind[:-4]
    SHEETS.append(dict(id=f'taiyo-{kind}',file='lcsc/C90321.pdf',url='https://datasheet.lcsc.com/datasheet/pdf/40bc80736bec9547589b582c08612b7f.pdf?productCode=C90321',maker='Taiyo Yuden',series=kind,name=(r'CB\s*'+series[2:]+kind[-4:]+r'T(?P<code>\d+R\d|\d{3})(?P<tol>[MK])R?(?=\s)'),mpn=lambda m:re.sub(r'\s','',m[0]),near=r'CB\s*'+series[2:]+kind[-4:]+r'T\S+\s+RoHS',cols=['skip','L','srf.min','dcr.typ','isat.typ','irms.typ','ft.typ'],
        fix=((r'\[\]R?(?=\s)',lambda m:'K' if 'R' not in m[0] else 'KR'),(r'±\s*\d+\s*[%％](\s*[,，]\s*±\s*\d+\s*[%％])?',''),(r'(?<=\d),(?=\d{3}\b)','')),unit=dict(dcr=1e3,amp=1e-3,ft=1e3),tol=TOL,ta=20,drop=30,rise=40,jump=.6,body=(l,w,h),lands=(gap+2*pad,gap,across),
        dim=f'p. 2 dimension table, {kind}: {l:g} × {w:g} mm, height {h-dt:g} ±{dt:g} mm (body_mm: height maximum); p. 2 recommended land pattern: gap {gap}, pads {pad}, {across} mm across',revision='Taiyo Yuden 2017 general catalogue, wound chip power inductors (CB series), i_wound_CB_e-E05R01, distributor copy',
        says=((None,r'inductancedecreasedownto30%|30％以内'),(None,r'increaseby40℃'),(2,r'-40～\+105℃|-40~\+105℃')),facts=dict(temperature_min_C=(dict(min=-40.),'p. 2 Operating temperature','including self-generated heat'),temperature_max_C=(dict(max=105.),'p. 2 Operating temperature','including self-generated heat'),dcr_tolerance_pct=(dict(min=-30.,max=30.),'table head, DC Resistance','about the table value')),
        heads=dict(L='Nominal inductance',dcr_mohm='DC Resistance (±30 %)',srf_MHz='Self-resonant frequency (min.)',isat_A='Saturation current Idc1',irms_A='Temperature rise current Idc2',inductance_test_frequency_kHz='Measuring frequency'),package=f'{kind[-4:]} ({l:g} x {w:g} mm, {kind})',tech='ferrite wound chip power inductor',family=f'Taiyo Yuden {kind}, CB series wound chip power inductor, {what} type',
        notes=['The catalogue is the edition of 2017 and lists representative values only; check the present status of the part.'],nocurve='The catalogue gives no L against current figure and refers to the maker for the characteristics.'))


# Talema DP: toroids, one table per rated current; the part number carries current and loaded inductance, L here is the no-load value
for amps in ('0.5','1.0','2.0','3.0','5.0','7.5','10','15'):
    a = re.escape(amps)
    _leaded(f'talema-DP-{amps}',f'DPO-{amps}','lcsc/C17651067.pdf',['rated.max','Lbias.typ','L','dcr.max','skip','skip','#a','#b'],lambda m,g:(g['dim']['a'],g['dim']['b'],g['dim']['a']),lambda m,g:f"specification table, Coil Size, and p. 4 Type O open mount: toroid {g['dim']['a']:g} mm in diameter, {g['dim']['b']:g} mm thick, standing on two leads 9.5 to 11.0 mm long; nominal, no tolerance given (body_mm: diameter, thickness, diameter)",((-40.,125.),None,'p. 1 Electrical Specifications, operating temperature'),
        maker='Talema',name=rf'DPO-{a}-(?P<n>[\d.]+)(?=\s)',near=rf'DPO-{a}-[\d.]+\s',tol=15,unit=dict(dcr=1e3),freq=10,level=.1,rms='rms',ta=25,dcr_ta=25,drop=None,jump=9,revision='Talema Group DP series data sheet, 07/18, distributor copy',
        fix=((r'(?<=\d),(?=\d{3}\b)',''),(r'(\d)\s*x\s*(\d+)(\s+(--|\d+)){4}\s*$',r'\1  \2'),(rf'^\s*DP_+-+({a})-([\d.]+)\s+'+(rf'(?:{a}\s+)?' if '.' in amps else '')+r'(.*)$',r'DPO-\1-\2  \1  \3')),
        rated='IDC of the table, to which the loaded inductance belongs; the sheet does not say what limits it; the column is not marked typ or max',why='limit not stated',rated_drop=0,rated_rise=0,bias='rated_current_A',biastol='typical; measured at 10 kHz, 0.25 V rms',says=((1,r'@10KHz/0\.10Vrms'),(1,r'-40°Cto\+125°C'),(3,r'@10KHz/0\.25VrmswithDCCurrent')),
        heads=dict(L='LO, no load, ±15 %',dcr_mohm='DCR max.',rated_current_A='IDC'),variants=lambda m:['DP'+s+m[0][3:]+f' ({t}, not made for every coil size)' for s,t in (('C','clip mount'),('B','base mount'),('V','vertical encapsulated'),('F','flat encapsulated'))],
        notes=['The value in the part number is the typical inductance at the rated current; inductance_uH is the no-load value.'],package=lambda m:'toroid, open mount (DPO)',tech='toroid power inductor',family=f'Talema DP series, {amps} A types, low cost toroid power inductor')
# Bourns 5200: axial hash chokes; the diameters stand off their rows, so they are declared from the table
D5200 = {'5218':(15.24,31.75),'5219':(15.24,31.75),'5230':(9.65,22.23),'5240':(7.87,31.75),'5248':(14.22,31.75),'5250':(9.65,31.75),'5252':(12.70,31.75),'5254':(11.18,31.75),'5256':(14.22,31.75),'5258':(12.70,31.75)}
_leaded('bourns-5200','5200','ind/bourns-5200_series.pdf',['L','skip','ft.typ','dcr.max','rated.max','skip'],lambda m,g:(D5200[m['n']][1],D5200[m['n']][0],D5200[m['n']][0]),lambda m,g:f"p. 1 table and figure: axial leaded, body {D5200[m['n']][1]} mm long (no tolerance), diameter {D5200[m['n']][0]} mm max (body_mm: length nominal, diameter twice, maximum)",((-55.,105.),(-55.,105.),'p. 1 General Specifications'),
    pages=(1,),crop=(40,220,340,215),name=r'(?P<n>52\d\d)-RC(?=\s)',near=r'52\d\d-RC\s+[\d.]+\s',tol=20,fix=((r'±\s*20\s*%',''),(r'7\.96\s*MHz','20  7960'),(r'1\.0\s*KHz','20  1'),(r'\s+[A-E]\b.*$','')),revision='Bourns 5200 series data sheet',rated='DC current with 10 % inductance drop or 35 °C temperature rise',rated_drop=10,rated_rise=35,why='10 % drop or 35 °C rise, limit not said',
    heads=dict(L='Inductance',dcr_mohm='DCR Max.',rated_current_A='I dc',inductance_test_frequency_kHz='Test Freq.'),jump=9,says=((1,r'Inductancedrop10%'),(1,r'or35°Ctemperaturerise'),(1,r'-55°Cto\+105°C'),(1,'±20%')),package=lambda m:f"axial ({D5200[m['n']][1]:g} x {D5200[m['n']][0]:g} mm body, 5200)",tech='open core axial leaded hash choke',
    family='Bourns 5200 (former J. W. Miller) hash choke, axial leads',notes=['Core: iron for 5218 and 5219, ferrite for the others (p. 1 Materials).'])
_murata('6000B',r'60B(?P<code>\d{3})C(?=\s)',['L','rated.max','srf.typ','dcr.max'],25,40,(-40.,85.),(-40.,125.),1,(27.0,23.5,20.0),'p. 1 Mechanical Dimensions: 27.0 mm max long, 23.5 mm max over the terminals, height 20.0 mm max (body_mm: all maximum) and Recommended Pad Layout (pad centres 20.8, pads 3 × 14 mm)','KMP_6000B_B01',
    codeunit=1e-3,freq=100,tol=15,unit=dict(dcr=1.),srf_typ=True,lands=(23.8,17.8,14.0),near=r'60B\d{3}C\s+\d',nocurve='The sheet draws L against frequency and temperature against current (p. 2), not L against current.',package='27x23.5 (20 mm high, 60BxxxC)',tech='ferrite core surface mount power inductor',family='Murata 6000B series, high current surface mount power inductors')
_charts('murata-6000B',dict(WARM,page=2,labels=(47,220,680),at=(288,213),x=('lin',0,14),y=('lin',0,50),title='Temperature vs current'))
_murata('8400',r'84(?P<code>\d{3})C(?=\s)',['L','tol','rated.max','dcr.max'],25,40,(-40.,125.),(-40.,150.),1,(4.5,3.3,2.9),'p. 1 Mechanical Dimensions: 4.5 ±0.3 × 3.3 ±0.3 mm, height 2.6 ±0.3 mm (body_mm: height maximum) and Recommended Footprint Details (pads 2.0 × 3.5 mm, 1.2 mm apart)','KMP_8400C_B01',
    codeunit=1e-3,freq=None,level=None,unit=dict(dcr=1e3),lands=(5.2,1.2,3.5),fix=((r'(\d)±',r'\1 ±'),(r'(C\s+[\d.]+)\s{2,}(?=\d)',r'\1 ±10%  ')),package='4532 (4.5 x 3.3 mm, 84xxxC)',tech='unshielded ferrite I-core power inductor',family='Murata 8400 series, miniature surface mount power inductors, I-core')
_charts('murata-8400',dict(page=2,labels=(1,22,220,2200),at=(300,191),x=('log',.001,10),y=LOG4,title='Inductance vs current',cond=PLAIN),
    dict(WARM,page=2,labels=(1,22,220,2200),at=(330, 430),x=('lin',0,4.5),y=('lin',0,70),title='Temperature vs current'))


# TDK Electronics (EPCOS) SIMID: moulded SMT inductors with an upright drum core, 1210 to 2220, up to 10 mH; the ordering code ends the row, one frequency column serves L and Q
_simid = lambda kind,cols,body,lands,size,rev,page,xaxis,yaxis,terms,ratio,level,swap,amb,extra: SHEETS.append(dict(dict(id=f'epcos-{kind}',file=f'ind/epcos-{kind.lower()}.pdf',maker='TDK Electronics (EPCOS)',series=f'{kind} (SIMID)',name=kind+r'1(?P<code>\d{3})(?P<tol>K)000',near=kind+r'1\d+',codeunit=1e-3,tol=TOL,cols=cols,unit=dict(dcr=1e3,amp=1e-3,ft=1e3,fq=1e3),
    fix=((r'\+000','K000'),(r'[±r]\s*\d+\s*%',' '),(r'\s\S?\s*[JK](?=\s)','  '),(r'^(.*\S)\s+(B82\w+)\s*$',r'\2  \1'),swap),level=level,freqcol='fL; fQ',tolcol='Tolerance and ordering code',ta=amb,dcr_ta=amb,typical=False,
    revision=f'TDK Electronics {kind} data sheet, {rev}',body=body,lands=lands,dim=f'p. 3 Dimensional drawing and layout recommendation: {size} (body_mm: length and width nominal, height maximum)',package=f'{ratio} ({body[0]:g} x {body[1]:g} mm, {kind})',
    tech='unshielded ferrite drum core inductor, moulded',family=f'TDK Electronics (EPCOS) {kind}, SIMID {ratio} series SMT inductor, ferrite drum core, laser-welded winding, flame-retardant moulding',says=terms+((4,'55/150/56'),(1,rev.replace(' ',''))),
    facts=dict(temperature_min_C=(dict(min=-55.),'p. 4 Climatic category 55/150/56','lower category temperature'),temperature_max_C=(dict(max=150.),'p. 4 Climatic category 55/150/56 and p. 2 Features','upper category temperature; derated current above the rated temperature')),
    heads=dict(L='LR',dcr_mohm='Rmax',srf_MHz='fres,min',q_ratio='Qmin',q_test_frequency_kHz='fL; fQ',inductance_test_frequency_kHz='fL; fQ',rated_current_A='IR',isat_A='Isat',isat_30pct_A='Isat,typ',irms_A='IR' if kind=='B82422H' else 'Itemp'),noloss='The data sheet gives no core-loss or AC-resistance data; it draws |Z| and Q against frequency for a few values of the series.',jump=.6,
    charts=(dict(page=page,labels={'B82432T':DECADES,'B82422H':(1,10,100,680)}.get(kind,(1,10,100,1000,10000)),at=(419,281),x=('log',*xaxis),y=('log',*yaxis),title='Inductance L versus DC load current',cond='20 °C; typical values'),)),**extra))
QFQ = (r'^(\S+\s+[\d.]+\s+\d+\s+)([\d.]+)(\s.*)$',r'\1\2  \2\3')
BOTH = 'maximum permissible DC with an inductance decrease of at most 10 % and a temperature increase of at most 40 K, at 85 °C'
BOTH = dict(rated=BOTH,rated_drop=10,rated_rise=40,why='10 % drop and 40 K rise at 85 °C together')
_simid('B82432T',['L','q.min','ft.typ','fq.typ','rated.max','dcr.max','srf.min'],(4.5,3.2,3.4),(5.8,3.2,3.6),'4.5 ±0.2 × 3.2 ±0.2 mm, height 3.2 ±0.2 mm','June 2026',6,(.01,10),(.1,1e4),((4,'10%andtemperatureincrease'),(4,'40Kat'),(4,r'0\.1V,\+20°C')),'1812-T',.1,QFQ,20,BOTH)
_simid('B82442H',['L','q.min','ft.typ','fq.typ','rated.max','dcr.max','srf.min'],(5.6,5.0,5.3),(8.0,4.0,4.5),'5.6 +0.3 × 5 +0.3 mm, height 5 +0.3 mm','October 2012',7,(.01,10),(.1,1e5),((4,'10%andtemperatureincrease'),(4,'40Kat'),(4,r'0\.1V,\+20°C')),'2220-H',.1,QFQ,20,BOTH)
_simid('B82442T',['L','q.min','ft.typ','fq.typ','isat_30pct_A.typ','isat.min','irms.max','dcr.max','srf.min'],(5.6,5.0,5.3),(7.6,3.6,4.5),'5.6 +0.3 × 5 +0.3 mm, height 5 +0.3 mm','June 2026',7,(.01,10),(.1,1e5),((4,r'≤65Kat\+85°C'),(4,r'≤10%,at\+23'),(4,r'≤30%,at\+23'),(4,r'0\.5V,\+23')),'2220-T',.5,QFQ,23,
    dict(drop=10,rise=65,rise_amb='at 85 °C',conds=dict(isat_30pct_A='DC current at which the inductance falls 30 % from its initial (0 A) value, at 23 °C; typical')))
_simid('B82422H',['L','ft.typ','fq.typ','q.min','isat.typ','isat.min','irms.max','dcr.max','srf.min'],(3.2,2.5,2.4),(4.4,2.1,2.7),'3.2 ±0.2 × 2.5 ±0.2 mm, height 2.2 ±0.2 mm','June 2026',6,(.001,10),(.1,1e3),((4,'45Kat'),(4,r'30%at\+\(?23'),(4,r'RatedtemperatureTR\+105°C'),(4,r'RMSvoltage0\.1V')),'1210-H',.1,(r'^(\S+\s+[\d.]+\s+)([\d.]+)(\s.*)$',r'\1\2  \2\3'),23,
    dict(drop=30,rise=45,rise_amb='at 105 °C',rms='rms'))


# Bourns SRP with a panel per part (L and temperature rise against DC current): large high current types
for kind,body,lands,drop,dim,h,core,extra in (('SRP1238A',(13.5,12.5,3.5),(14.2,8.0,5.0),20,'13.5 ±0.5 × 12.5 ±0.3 mm','3.3 ±0.2','carbonyl powder',{}),('SRP1245A',(13.5,12.5,5.0),(14.2,8.0,5.0),20,'13.5 ±0.5 × 12.5 ±0.3 mm','4.8 ±0.2','carbonyl powder',{}),('SRP1265A',(13.5,12.5,6.5),(14.2,8.0,5.0),20,'13.5 ±0.5 × 12.5 ±0.3 mm','6.2 ±0.3','carbonyl powder',{}),
        ('SRP1770TA',(17.6,16.9,7.0),(18.5,12.2,12.5),20,'17.6 ±0.4 × 16.9 ±0.3 mm','6.7 ±0.3','carbonyl powder',dict(conds=dict(isat_30pct_A='DC current at which the inductance falls 30 % from its initial (0 A) value, at 25 °C'))),('SRP2313AA',(23.5,22.0,13.0),(24.0,12.5,19.6),30,'23.5 ±0.5 × 22.0 ±0.3 mm','12.6 ±0.4','metal alloy powder',dict(crop=(0,150,392,240)))):
    _bourns(kind,['q.min','srf.typ','dcr.typ','dcr.max','irms.typ','isat.typ']+['isat_30pct_A.typ']*(kind=='SRP1770TA'),body,lands,drop,40,100,1.,f'{dim}, height {h} mm','shielded','mohm',srf_typ=True,core=core,figures=True,legend=dict(blue=0,red='T'),jump=.6,fix=((r'\s+(Non-|Lead|Frame|Lead Frame)\s*$',''),(r'\s+(?:Non-|Lead|Frame)\s*$','')),
        noloss='The data sheet gives no core-loss or AC-resistance data and no model.',**extra)


# Sumida CDMCC/DS: moulded metal compound; Max.(Typ.) in one cell, the lower saturation current under Max.
_sumida('0420CDMCCDS',MT+TWO,(4.4,4.2,2.0),(5.2,2.2,2.5),('two',30,40),100,dcr='mohm',box='C',ta=25,typical=True,file='lcsc/C2453588.pdf',level=1.,fix=((r'(?<=\d)\s*\(\s*([\d.]+)\s*\)',r'  \1'),),quiet=r'\d+\. ?\d+CDMCCDS',jump=.6,
    notes=['Moulded metal compound construction. Heating current on FR4, 70 µm copper, four-layer board, 1.6 mm.'])
# ECS: moulded metal powder types
for kind,h in (('R1',1.2),('R2',1.5),('R3',1.85),('R4',2.0)):
    SHEETS.append(dict(id=f'ecs-MPI4040{kind}',file='ind/ecs-mpi4040.pdf',maker='ECS',series=f'ECS-MPI4040{kind}',name=rf'ECS-MPI4040{kind}'+r'-(?P<code>\d+R\d|R\d\d|\d{3})-R(?=\s)',near=rf'ECS-MPI4040{kind}-\w+-R\s+[\d.]+',cols=['L','skip','irms.typ','isat.typ','dcr.typ','k.typ'],tol=20,freq=100,level=.1,rms='rms',freqcol='note 1',ta=25,dcr_ta=20,drop=30,rise=40,rise_amb='ambient temperature not stated',board='on a copper trace 19.05 × 6.35 mm, 0.070 mm thick, in still air',typical=True,codenear=.12,
        fix=(('[†]+',' '),),revision='ECS-MPI4040 Technical Data 1704, effective May 2021',says=((None,'100kHz,0.10Vrms'),(None,'approximately30%rolloffat\\+25°C'),(None,'temperatureriseof40°C')),body=(4.45,4.06,h),lands=(4.95,1.65,2.30),dim=f'p. 4 Dimensions: 4.45 ±0.25 × 4.06 ±0.25 mm, height {h} mm max (body_mm: height maximum) and Recommended Pad Layout (the terminal axis is put on x)',
        facts=dict(temperature_min_C=(dict(min=-55.),'p. 1 Environmental data','operating'),temperature_max_C=(dict(max=125.),'p. 1 Environmental data','operating'),storage_temperature_C=(dict(min=-55.,max=165.),'p. 1 Environmental data','component storage'),dcr_tolerance_pct=(dict(min=-20.,max=20.),'table head, DCR','about the table value')),
        heads=dict(L='OCL',dcr_mohm='DCR ±20 % @ 20 °C',isat_A='Isat',irms_A='Irms',core_flux_k_factor_G_per_uH_A='K-factor'),package=f'4040 (4.45 x 4.06 mm, {kind}, {h} mm high)',tech='magnetically shielded moulded power inductor',family=f'ECS-MPI4040{kind}, high current, high frequency miniature power inductor',noloss=KLOSS,nocurve='The sheet draws % of OCL against current for all values of a height in one picture; it was not read.'))
SHEETS.append(dict(id='ecs-MPIP0420',file='ind/ecs-ECS-MPIP0420.pdf',maker='ECS',series='ECS-MPIP0420',name=r'ECS-MPIP0420-(?P<code>\d+R\d|R\d\d|\d{3})(?P<tol>M)C(?=\s)',near=r'ECS-MPIP0420-\w+\s+[\d.]+\s*±',cols=['L','skip','dcr.typ','dcr.max','isat.typ','isat_rated.max','irms.typ','irms_rated.max'],tol=TOL,freq=100,level=1.,rms='rms',freqcol='test condition of the figures, p. 6',ta=25,drop=30,rise=40,typical=False,fix=((r'±\s*20%','20'),(r'\s+\S+\s*$','')),
    revision='ECS-MPIP0420 specification, version A, 12/4/2025',says=((None,'dropsapproximate30%'),(None,'40°C\\)from25°Cambient'),(None,'100kHz,1Vrms'),(None,'-55~\\+150°C\\(Includingself'),(None,'DC75V')),body=(4.4,4.2,2.0),lands=(4.96,2.44,2.5),dim='p. 4 Dimension: 4.4 ±0.4 × 4.2 ±0.2 mm, height 1.8 ±0.2 mm (body_mm: height maximum) and Recommended patterns (pads 1.26 × 2.5 mm, centres 3.7 mm apart)',
    facts=dict(temperature_min_C=(dict(min=-55.),'p. 4 Temperature rating','operating, including self-temperature rise'),temperature_max_C=(dict(max=150.),'p. 4 Temperature rating','operating, including self-temperature rise'),storage_temperature_C=(dict(min=-55.,max=150.),'p. 4 Temperature rating','storage'),voltage_max_V=(dict(max=75.),'p. 5 below the table','absolute maximum voltage, DC')),
    heads=dict(L='Inductance',dcr_mohm='DCR Typ, Max',isat_A='Isat Typ',irms_A='Irms Typ',isat_rated_A='Isat Max',irms_rated_A='Irms Max'),package='0420 (4.4 x 4.2 mm, MPIP0420)',tech='magnetically shielded moulded power inductor',family='ECS-MPIP0420, high current, high frequency miniature power inductor',noloss='The specification has a core loss figure; it was not digitized.',nocurve='The specification draws L against DC bias per part as a picture; it was not read.',
    notes=['The sheet gives each rated current as Typ and Max; the values under Max. are the lower ones and stand in isat_rated_A and irms_rated_A.']))


# Bourns sheets with a panel per value, or one chart, of L and of the temperature rise
LIN = lambda first,last:('lin',first,last)
HOT25 = dict(hot=('red',125),cond='25 °C (legend of the panel); the sheet does not mark the curves typical',keep=False)
RISE25 = dict(WARM,cond='DC; 25 °C (legend of the panel); test board not stated; the sheet does not mark the curve typical',keep=False)
_charts('bourns-SRR0735A',dict(HOT25,page=2,labels=(100,),at=(428,255),x=LIN(0,1.2),y=LIN(0,120),legend=.17,title='L vs. IDC'),dict(page=2,labels=(10,),also=(33,330),at=(177,255),x=LIN(0,3.5),y=LIN(0,12),title='L vs. IDC',cond=HOT25['cond']+'; the panel also draws the curve at 125 °C, not taken because its first dashes are hidden under this one',keep=False),
    *(dict(RISE25,page=2,labels=(L,),also=(33,330),at=at,x=LIN(0,x),y=LIN(0,80),title='Temperature vs. IDC') for L,at,x in ((10,(177,540),3.5),(100,(428,540),1.2))))
_charts('bourns-SRR1210A',*(dict(HOT25,page=2,labels=(L,),at=at,x=LIN(0,x),y=LIN(0,y),title='Inductance vs. IDC') for L,at,x,y in ((4.7,(224,260),10,6),(22,(374,260),6,25),(100,(223,394),3.5,100),(1000,(371,394),1,1200))),
    *(dict(RISE25,page=2,labels=(L,),at=at,x=LIN(0,x),y=LIN(0,y),title='Temperature Rise vs. IDC') for L,at,x,y in ((4.7,(224,540),10,70),(22,(371,540),6,70),(100,(224,674),3.5,70),(1000,(371,674),1,80))))
_charts('bourns-SRR4028',dict(rough=.012,page=2,labels=(1.2,4.7,10,33,150,560),at=(310,330),x=('log',.01,10),y=('log',.7,700),title='Inductance vs. Current',cond=PLAIN,keep=False))
_charts('bourns-SRR6038',*(dict(rough=.012,page=page,labels=(L,),at=at,x=LIN(0,x),y=LIN(0,y),title='Inductance vs. Current',cond=PLAIN,keep=False)
    for L,page,at,x,y in ((3.3,2,(110,225),6,3),(5,2,(172,345),4,5),(10,2,(172,690),3,12),(22,2,(459,505),2,25),(47,3,(201,352),1.5,60),(100,3,(470,425),1,120))))
_charts('bourns-5200',*(dict(page=2,labels=(L,),at=at,x=LIN(0,x),y=LIN(*y),title='L vs I Graphs',cond=PLAIN)
    for L,at,x,y in ((3.35,(157,236),30,(3.25,3.33)),(4.9,(157,332),25,(5.14,5.24)),(4,(156,420),12,(3.45,3.75)),(40,(157,515),6,(35.5,39.5)),(68,(157,605),9,(0,70)),
                     (100,(409,234),4.5,(0,120)),(125,(408,328),5,(0,140)),(250,(408,427),4,(0,300)),(500,(408,521),3,(0,600)),(1000,(409,616),1.6,(0,1400)))))

# Sunltech SLW-S and the Abracon sheet with the same figures: pictures, two panels in one; curves by their ends in pixels
STILL = dict(cond='typical (page title); temperature not stated in the figure',keep=False)
RISES = dict(WARM,cond='DC, typical (page title); ambient and test board of the figure not stated',keep=False)
for sheet,page,number,(frame,x,y,ends),(frame2,x2,ends2) in (
        ('sunltech-SLW4030S',16,4,((606,65,1029,261),(.01,10),(.1,1e3),{100:(909,158),10:((951,188),(973,204)),4.7:((967,188),(988,217))}),((55,67,474,260),3,{100:(131,101),10:(321,99),4.7:(404,101)})),
        ('sunltech-SLW5040S',17,3,((588,55,1019,252),(.01,100),(.1,100),{47:(841,131),10:(886,176),1.5:(924,231)}),((60,55,479,248),5,{47:(161,115),10:(270,136),1.5:(479,132)})),
        ('sunltech-SLW8040S',18,4,((596,61,1028,257),(.1,100),(.1,100),{10:(871,180)}),((63,54,482,248),6,{39:(221,103),10:(378,78),3.0:(482,84)})),
        ('abracon-ASPI-6045S',2,2,((578,51,1056,266),(.1,10),(.1,100),{47:(907,130),10:(984,177),3.6:(1033,198)}),((56,53,513,263),5,{47:(193,90),10:(357,70),3.6:(468,87)}))):
    typical = dict(STILL) if sheet[0]=='s' else dict(STILL,cond=PLAIN)
    _charts(sheet,dict(typical,page=page,labels=tuple(ends),also=(3.0,39) if '8040' in sheet else (),at=None,x=('log',*x),y=('log',*y),picture=(number,frame,ends),title='Inductance vs. DC Current Characteristics'),
        dict(RISES if sheet[0]=='s' else dict(WARM,keep=False),page=page,labels=tuple(ends2),at=None,x=LIN(0,x2),y=LIN(0,80),picture=(number,frame2,ends2),title='Temperature vs. DC Current Characteristics'))

# Sheets looked through page by page: no figure of L against current in them
NOFIGURE = '''
sumida-CD104 bourns-SDR0302 bourns-SDR0403 bourns-SDR0503 bourns-SDR0603 bourns-SDR0604 bourns-SDR0703 bourns-SDR0805 bourns-SDR0906 bourns-SDR1005 bourns-SDR1006
bourns-SDR1105 bourns-SDR1307 bourns-SDR1806 bourns-SDR2207 bourns-SDR7030 bourns-SRR0604 bourns-SRR1005 bourns-SRR1208 bourns-SRR1240 bourns-SRR1280 bourns-SRR1806
bourns-SRN3015 bourns-SRN4026 bourns-SRN8040 bourns-5800 bourns-5900 bourns-1120 bourns-1140 bourns-2100 bourns-2300 bourns-RLB0608 bourns-RLB0812 bourns-RLB1014
bourns-RLB0712 bourns-RLB0912 bourns-RLB0914 bourns-RLB1314 bourns-RLB9012 murata-2200R murata-1400 epcos-B82477G2 kemet-SBC1- kemet-SBC2- kemet-SBC3- kemet-SBC4-
kemet-SBC6- kemet-SBC7- kemet-SBC8- kemet-SBC9- fenghua-PIO31 fenghua-PIO43 fenghua-PIO54 fenghua-PIO75 fenghua-PIO104 fenghua-PIO105 fenghua-MS127 me-tech-CD43
me-tech-CD75 me-tech-CD104F 3l-SMTDR107 shou-CY75 sorede-SCD.5835 abracon-ASPI-0804T sunltech-SLH0703S sunltech-SLH0704S sunltech-SLH1205S cenker-CKL0307 cenker-CKL0410
cenker-CKL0412 cenker-CKL0510 cenker-CKL0514 sxn-PK0406 sxn-PK0608 sxn-PK0707 sxn-PK0810 sxn-PK0912 sxn-PK1010 sxn-PK1018 sxn-PK1213 abracon-ASPI-0628 bourns-5700
talema-DP-0.5 talema-DP-1.0 talema-DP-2.0 talema-DP-3.0 talema-DP-5.0 talema-DP-7.5 talema-DP-10 talema-DP-15'''.split()
for s in SHEETS:
    if s['id'] in NOFIGURE:
        s['nocurve'] = 'The data sheet has no L against current figure.'
    elif not (s.get('nocurve') or s.get('charts') or s.get('figures')):
        raise ValueError(f"{s['id']}: say why its parts have no curve")
