# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Declared sheets of CPLDs and simple programmable logic for partgen_module.py.

Unlike those of FPGAs, these sheets print the supply current of a running test design (a 16-bit counter in each block), of the standing
current of the sense amplifiers, or a formula with its constants. The current grows with the clock; `cond` names the clock of each value."""
from fpga_sheets import RANGE

SHEETS = {}
XILINX,ATMEL,ALTERA,LATTICE = 'AMD (Xilinx)','Microchip (Atmel)','Altera (Intel)','Lattice Semiconductor'


def cpld(mpn,maker,series,summary,match,doc,rows,says,used,keys='supply_A',kind='condition'):
    SHEETS[mpn] = dict(maker=maker,kind='ic',docs=[doc],series=series,summary=summary,match=match,parts={mpn:rows},ambiguities=[dict(kind=kind,keys=keys.split(),says=says,used=used)])


# (part, macrocells, sheet and revision, page of the frequency table, (low, its MHz), typ at 50 MHz, max at 50 MHz, current at the fastest clock, text of the table)
COUNTER = 'typical, 16-bit counter in every function block, 25 C, no output load'
for mpn,size,doc,table,low,mid,top,fast,text in (
        ('XC2C64A',64,('amd-ds311','DS311 (v2.2) March 8, 2007'),2,('1.8',25),'3.7','5','17.77 mA at 240 MHz','Typical ICC (mA) 0.017 1.8 3.7 5.5 7.48 11.0 12.7 14.6 15.3 17.77'),
        ('XC2C128',128,('amd-ds093','DS093 (v3.2) March 8, 2007'),3,('3.97',25),'7.95','10','39.70 mA at 250 MHz','Typical ICC (mA) 0.019 3.97 7.95 11.92 15.89 23.83 27.80 31.93 35.73 39.70'),
        ('XC2C256',256,('amd-ds094','DS094 (v2.6) October 1, 2004'),2,('11.68',30),'19.40','27','88.03 mA at 240 MHz','Typical -6, -7 ICC (mA) 0.021 11.68 19.40 27.01 38.18 45.54 56.32 63.37 70.40 80.90 88.03')):
    cpld(mpn,XILINX,'AMD CoolRunner-II',f'CPLD, {size} macrocells, 1.8 V core',mpn+r'(?!\d)',doc,f'''
supply_A     | {table}  | /{mid}/    | 1e-3 | Table 2 | running at 50 MHz, {COUNTER} | {text}
supply_min_A | {table}  | /{low[0]}/ | 1e-3 | Table 2 | running at {low[1]} MHz, {COUNTER} | {text}
supply_max_A | {table}  | /{fast.split()[0]}/ | 1e-3 | Table 2 | running at {fast.split(' at ')[1]}, the fastest clock of the table, {COUNTER} | {text}''',
         f'The current is proportional to the clock ({fast}) and near zero without one; the clock is not known from the board text.',f'50 MHz as the nominal value, for which the sheet also prints a maximum of {top} mA; the slowest and the fastest printed clock as the two ends.','supply_A supply_min_A supply_max_A')

for mpn,size,doc,low,mid,top,fast,text in (
        ('XCR3064XL',64,('amd-ds017','DS017 (v2.4) September 15, 2008'),'0.24','8.50','15','36.27 mA at 180 MHz','Typical ICC (mA) 0.017 0.24 1.09 2.15 4.28 8.50 12.85 16.80 20.80 25.72 29.89 33.53 36.27'),
        ('XCR3256XL',256,('amd-ds013','DS013 (v2.7) March 31, 2006'),'0.98','38.1','60','123.9 mA at 140 MHz','Typical ICC (mA) 0.018 0.98 9.69 19.3 38.1 56.2 73.7 90.8 107.3 123.9')):
    cpld(mpn,XILINX,'AMD CoolRunner XPLA3',f'CPLD, {size} macrocells, 3.3 V',mpn.removesuffix('XL')+r'(?!\d)',doc,f'''
supply_A     | 1 | /{mid}/ | 1e-3 | Table 1 | running at 40 MHz, 3.3 V, {COUNTER} | {text}
supply_min_A | 1 | /{low}/ | 1e-3 | Table 1 | running at 1 MHz, 3.3 V, {COUNTER} | {text}
supply_max_A | 1 | /{fast.split()[0]}/ | 1e-3 | Table 1 | running at {fast.split(' at ')[1]}, the fastest clock of the table, 3.3 V, {COUNTER} | {text}''',
         f'The current is proportional to the clock ({fast}) and near zero without one; the clock is not known from the board text.',f'40 MHz as the nominal value, near the 50 MHz for which the sheet prints a maximum of {top} mA; the slowest and the fastest printed clock as the two ends.','supply_A supply_min_A supply_max_A')

for mpn,size,volts,match,doc,page,value,text,(fast,clocked,mhz) in (
        ('XC9536XL',36,'3.3 V','XC9536XL',('amd-ds058','DS058 (v1.2) June 25, 2001'),3,'10','VI = GND, No load 10 (Typical) mA',('0.5','0.0045','178')),
        ('XC9536',36,'5 V',r'XC9536(?![X\d])',('amd-xc9536','April, 1997 (Version 1.0)'),4,'30','30 (Typ) (low power mode, active) f = 1.0 MHz',('1.7','0.006','100')),
        ('XC95108',108,'5 V',r'XC95108(?![X\d])',('amd-xc95108','April, 1997 (Version 1.0)'),4,'100','VI = GND, No load 100 (Typ) ma',('1.7','0.006','100'))):
    cpld(mpn,XILINX,'AMD XC9500'+'XL'*mpn.endswith('XL'),f'CPLD, {size} macrocells, {volts}',match,doc,f'''
supply_A     | {page} | /{value}/ | 1e-3 | DC characteristics, ICC | operating supply current, low power mode, 1 MHz, no load | {text}
supply_max_A | 1,2 | /={fast}*{size}+{clocked}*{size}*{mhz}/ | 1e-3 | equation of ICC and Figure 1 | all macrocells in the high-performance mode and in use, counters at {mhz} MHz, the fastest clock of the figure, no load; typical constants of the sheet | ({fast}) && ({clocked} mA/MHz) f && {size} macrocells && {mhz}''',
         'The printed current is at 1 MHz with all macrocells in their low power mode; faster clocks and macrocells in the fast mode add to it by the equation of page 1. The sheet prints no maximum.',
         'The printed operating current as the nominal value, the equation at its fastest clock as the high end.','supply_A supply_max_A')

# Std grades draw the current of their sense amplifiers whether clocked or not; the L grades do so after each input change only
for mpn,size,doc,page,com,ind,low,top,says in (
        ('ATF1502AS',32,('atmel-atf1502as','Atmel-0995L-CPLD-ATF1502AS(L)-Datasheet_032014'),12,'60','75','35',
         '12 | /75/ | 1e-3 | DC characteristics, ICC1 | standard power grade, all macrocells at full power, inputs steady at 0 V or VCC, largest VCC, industrial grade | Ind. 75','a rise of 4 mA up to 100 MHz'),
        ('ATF1504AS',64,('atmel-atf1504as','Atmel-0950P-CPLD-ATF1504AS(L)-Datasheet_032014'),11,'105','130','85',
         '22 | /~172+-4/ | 1e-3 | figure of supply current over frequency, standard power | running at 100 MHz, all macrocells at full power, 25 C | ATF1504AS(L) [DATASHEET]','95 mA without a clock and 172 mA at 100 MHz, and in the reduced-power mode 38 mA without a clock where the table prints 85 mA'),
        ('ATF1508AS',128,('atmel-atf1508as','0784O-PLD-09/02'),14,'160','180','65',
         '16 | /~265+-4/ | 1e-3 | figure of supply current over frequency, standard power | running at 100 MHz, all macrocells at full power, 25 C; the axis of the figure says uA, its values agree with the table in mA | SUPPLY CURRENT VS. FREQUENCY','165 mA without a clock and 265 mA at 100 MHz')):
    cond = 'inputs steady at 0 V or VCC, largest VCC, commercial grade'
    cpld(mpn,ATMEL,'Atmel ATF15xx',f'CPLD, {size} macrocells, 5 V',mpn.removesuffix('AS')+r'(?!ASV|ASL|\d)',doc,f'''
supply_A     | {page} | /{com}/ | 1e-3 | DC characteristics, ICC1 | standard power grade, all macrocells at full power, {cond} | Com. {com} && Ind. {ind}
supply_min_A | {page} | /{low}/ | 1e-3 | DC characteristics, ICC3 | standard power grade, reduced-power mode of the macrocells, {cond} | Com{'' if size==64 else '.'} {low}
supply_max_A | {top}''',
         f'The table prints the standing current without a clock and no maximum; the figures for 25 C show {says}. Industrial parts are listed at {ind} mA. The L grades stand by at 10 uA.',
         'The commercial grade of the table as the nominal value, its reduced-power mode as the low end; the pattern leaves the L and the 3.3 V V grades out.','supply_A supply_min_A supply_max_A')

cpld('ATF750C',ATMEL,'Atmel ATF750','PLD, 20 flip-flops, 24 pins, 5 V',r'ATF750(?!C?L|LVC|\d)',('atmel-atf750c','0776L-PLD-11/08'),'''
supply_A     | 6 | /125/ | 1e-3 | DC characteristics, ICC | grades C-7, C-10 and C-15, commercial, largest VCC, outputs open, not clocked | Com. 125 180 mA
supply_max_A | 6 | //180 | 1e-3 | DC characteristics, ICC | grades C-7, C-10 and C-15, commercial, largest VCC, outputs open, not clocked | Com. 125 180 mA''',
     'Printed as standby current of the full-power grades; industrial parts are listed at 135 mA typical and 190 mA maximum, the L grade at 0.12 mA typical and 1 mA maximum. A clock of 100 MHz adds about 10 mA by the figure on page 15.','The full-power commercial grades; the pattern leaves the L grade out.','supply_A supply_max_A')
cpld('GAL20V8',LATTICE,'Lattice GAL','PLD, 8 outputs, 24 pins, 5 V',r'GAL20V8(?!\d)',('lattice-gal20v8','GAL20V8B'),'''
supply_A     | 12 | /75/   | 1e-3 | DC characteristics, ICC | grades L-15 and L-25, operating, 15 MHz toggle, outputs open | L -15/-25 - 75 90 mA
supply_min_A | 12 | /45/   | 1e-3 | DC characteristics, ICC | quarter-power grades Q-15 and Q-25, operating, 15 MHz toggle, outputs open | Q -15/-25 - 45 55 mA
supply_max_A | 12 | //115  | 1e-3 | DC characteristics, ICC | grades L-7 and L-10, operating, 15 MHz toggle, outputs open | L -7/-10 - 75 115 mA''',
     'The current depends on the speed and power grade, which board texts seldom carry; industrial L grades are listed up to 130 mA.',
     'The slow L grades as the nominal value, the quarter-power grades as the low end, the maximum of the fastest grades as the high end.','supply_A supply_min_A supply_max_A')
cpld('LC4256ZE',LATTICE,'Lattice ispMACH 4000ZE','CPLD, 256 macrocells, 1.8 V core','LC4256ZE',('lattice-ds1022','DS1022_01.7'),'''
supply_A        | 31 | /~14.4+-0.5/ | 1e-3 | Typical ICC vs. Frequency | running at 50 MHz, typical | ispMACH 4000ZE Typical ICC vs. Frequency
supply_min_A    | 20 | /341/ | 1e-6 | supply current table, ispMACH 4256ZE | running at 1 MHz, 16-bit counters, 1.8 V, 25 C, internal oscillator off, no output load | ispMACH 4256ZE Vcc = 1.8V, TA = 25°C - 341
supply_max_A    | 31 | /~57.5+-0.5/ | 1e-3 | Typical ICC vs. Frequency | running at 200 MHz, the end of the line for this part, typical | ispMACH 4000ZE Typical ICC vs. Frequency
supply_static_A | 20 | /13/  | 1e-6 | supply current table, ispMACH 4256ZE | standby, 1.8 V, 25 C | 1.8V, TA = 25°C - 13''',
     'The current is proportional to the clock, which is not known from the board text; the table prints it at 1 MHz only.','50 MHz of the typical figure as the nominal value, the printed 1 MHz as the low end, the fastest clock of the figure as the high end.','supply_A supply_min_A supply_max_A')

# ICC = A x (macrocells at full power) + B x (macrocells at low power) + C x (macrocells in use) x MHz x (share that toggles)
EQUATION = 'supply current by the formula of the sheet and its typical constants, no output load. Low end: all macrocells at low power, no clock. High end: all at full power and in use, the fastest clock, the toggle share that the sheet calls typical (12.5 %)'
for mpn,size,series,summary,match,doc,pages,place,(a,b,c),fast,text in (
        ('EPM3032A',32,'Altera MAX 3000A','3.3 V','EPM3032A',('altera-max3000a','June 2006, ver. 3.5'),'1,39,40','Table 26 and Figure 12',('0.71','0.30','0.014'),'227.3','typically 12.5%'),
        ('EPM3064A',64,'Altera MAX 3000A','3.3 V','EPM3064A',('altera-max3000a','June 2006, ver. 3.5'),'1,39,40','Table 26 and Figure 12',('0.71','0.30','0.014'),'222.2','typically 12.5%'),
        ('EPM3256A',256,'Altera MAX 3000A','3.3 V','EPM3256A',('altera-max3000a','June 2006, ver. 3.5'),'1,39','Tables 1 and 26',('0.71','0.30','0.014'),'126.6','typically 12.5%'),
        ('EPM7032',32,'Altera MAX 7000','5 V',r'EPM7032(?![A-Z]?[ABV]|S|\d)',('altera-max7000','June 2003, ver. 6.6'),'1,53,54','Tables 1 and 39',('1.87','0.52','0.144'),'151.5','typically 0.125'),
        ('EPM7032S',32,'Altera MAX 7000S','5 V','EPM7032S',('altera-max7000','June 2003, ver. 6.6'),'2,53,54','Tables 2 and 39',('0.93','0.40','0.040'),'175.4','typically 0.125'),
        ('EPM7128S',128,'Altera MAX 7000S','5 V',r'EPM7128(?![ABE\d])',('altera-max7000','June 2003, ver. 6.6'),'2,53,54','Tables 2 and 39',('0.93','0.40','0.040'),'147.1','typically 0.125')):
    share = text.split()[1]
    cpld(mpn,ALTERA,series,f'CPLD, {size} macrocells, {summary}',match,doc,
         f'supply_A | {pages} | ={b}*{size}//={a}*{size}+{c}*{size}*{fast}*{share} | 1e-3 | {place} | {EQUATION} | {mpn} {a} {b} {c} && {text} && {size} && {fast} | {RANGE}',
         'The current depends on how many macrocells the design keeps in the fast Turbo mode, how many it uses, and its clock; the sheet gives a formula and no table.','The two ends of the formula.')
