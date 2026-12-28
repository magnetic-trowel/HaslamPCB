# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Declared sheets of programmable logic for partgen_module.py.

The data sheets print only the current of a blank, idle device; what a design draws comes from the maker's estimator tool. Recorded is a
part with a published figure of running designs: the maker's own range, the typical range a board maker prints for the core rail, or the
rating of the core supply on the maker's board. Families without one are listed in docs/topics/data/parts-library.md.
cpld_sheets.py holds the CPLDs, whose sheets print the current of a running test design."""
RANGE = 'range over designs'
IDLE = 'typical, blank configured device, no output loads, all I/O floating, {} C junction, nominal voltage'
CORE = 'The current of the rail that feeds the core alone; auxiliary and I/O rails are not included.'
SHEETS = {}


def digilent(mpn,match,series,summary,doc,rows,rail,shared=''):
    """An FPGA with the core rail of a board; rows of the maker's own sheet first."""
    maker,file,rev = doc[:3]
    page,place,lo,hi,proof,which = rail
    SHEETS[mpn] = dict(maker=maker,kind='ic',docs=[(file,rev),(*doc[3:],'other')],series=series,summary=summary,match=match,
        parts={mpn:f'supply_A | 2:{page} | {lo}//{hi} | 1 | {place} | core rail of the {which}, typical range printed by the board maker for medium size and speed designs | {proof} | {RANGE}\n{rows}'},
        ambiguities=[dict(kind='condition',keys=['supply_A'],used=CORE,
                          says=f'The range is that of one board ({which}), not a limit of the part: its maker states that the current depends strongly on the configuration.{shared}')])


def artix(mpn,match,doc,static,start,rail):
    core,vcco,aux,bram = static
    core0,aux0,bram0 = start
    def row(key,page,v,table):
        return f'{key} | {page} | /{v}/ | 1e-3 | {table}, speed grades -2 and -1 | {IDLE.format(85)} | {mpn} {v} {v} {v} {v}\n'
    def on(key,v,name,before):
        return f'{key} | 8 | {v}// | 1e-3 | Table 6, {name}MIN | the supply must deliver this above the quiescent current at power-on | {mpn} {before}{name}Q + {v}\n'
    digilent(mpn,match,'AMD Artix-7','FPGA, 1.0 V core, 1.8 V auxiliary',('AMD (Xilinx)','amd-ds181','DS181 (v1.27) February 10, 2022',*doc),
        row('supply_vccint_static_A',5,core,'Table 5, ICCINTQ')+row('supply_vcco_static_A',5,vcco,'Table 5, ICCOQ')+
        row('supply_vccaux_static_A',6,aux,'Table 5, ICCAUXQ')+row('supply_vccbram_static_A',7,bram,'Table 5, ICCBRAMQ')+
        on('supply_vccint_start_A',core0,'ICCINT','')+on('supply_vccaux_start_A',aux0,'ICCAUX',f'ICCINTQ + {core0} ')+
        on('supply_vccbram_start_A',bram0,'ICCBRAM',f'ICCINTQ + {core0} ICCAUXQ + {aux0} ICCOQ + 40 mA per bank '),rail)


artix('XC7A35T',r'X[CA]7A35T',('digilent-basys3','Revised March 23, 2017'),(95,1,22,2),(120,40,60),
      (3,'Table 2','0.2','1.3','1.0V FPGA Core IC10: LTC3633 2A/ 0.2 to 1.3A','Digilent Basys 3 (XC7A35T)'))
artix('XC7A50T',r'X[CA]7A50T',('digilent-nexysa7','12/25/2018 Nexys A7 Reference Manual'),(95,1,22,2),(120,40,60),
      (7,'Table 1.1','0.2','1.3','1.0V FPGA Core IC22: ADP2118 3A/ 0.2 to 1.3A','Digilent Nexys A7, one table for its XC7A50T and XC7A100T variants'))
artix('XC7A100T',r'X[CA]7A100T',('digilent-nexys4ddr','Revised September 11, 2014'),(155,4,36,4),(170,40,60),
      (4,'Table 1','0.2','1.3','1.0V FPGA Core IC22: ADP2118 3A/ 0.2 to 1.3A','Digilent Nexys4 DDR (XC7A100T)'))
artix('XC7A200T',r'X[CA]7A200T',('digilent-nexysvideo','Revised September 1, 2020'),(328,5,73,11),(340,50,80),
      (6,'power supply table','0.2','2','1.0 V FPGA Core IC26: ADP5052 4A / 0.2 to 2A','Digilent Nexys Video (XC7A200T)'))

# no typical range is printed for the board with the smallest part, only the rating of its core supply
artix('XC7A15T',r'X[CA]7A15T',('digilent-cmoda7','Revised June 24, 2016'),(95,1,22,2),(120,40,60),
      (3,'Table 1.1','','1.2','VCC1V0 VU IC10 0.95V/1.00V/1.05V 1.2A','Digilent Cmod A7, sold with XC7A15T and XC7A35T'))
SHEETS['XC7A15T']['parts']['XC7A15T'] = SHEETS['XC7A15T']['parts']['XC7A15T'].replace('typical range printed by the board maker for medium size and speed designs',
    'maximum current of its core and block RAM supply; a rating, not a measured current').replace('supply_vccint_static_A','supply_min_A')
SHEETS['XC7A15T']['ambiguities'] = [dict(kind='condition',keys=['supply_A','supply_min_A'],used=CORE+' From the static core current to the rating of the core supply on the board.',
    says='No current of a running design was found for this part; the maker refers to its power estimator.')]

SPARTAN = ('AMD (Xilinx)','amd-ds162','DS162 (v1.1) August 26, 2009')


def spartan(mpn,match,doc,static,rail,shared=''):
    core,vcco,aux = static
    digilent(mpn,match,'AMD Spartan-6','FPGA, 1.2 V core, 2.5 or 3.3 V auxiliary',(*SPARTAN,*doc),''.join(
        f'supply_{r}_static_A | {p} | /{v}/ | 1e-3 | Table 4, {n}, speed grade -2 | {IDLE.format(25)} | {mpn} {v} {v}\n'
        for r,p,v,n in (('vccint',3,core,'ICCINTQ'),('vcco',4,vcco,'ICCOQ'),('vccaux',4,aux,'ICCAUXQ'))),rail,shared)


spartan('XC6SLX16',r'X[CA]6SLX16(?!\d)',('digilent-nexys3','Revision: April 10, 2013'),('6.0','2.0','3.0'),
        (8,'power supply table','0.2','1.0','1.2V FPGA Core IC13: LTC3633 3A / 0.2 to 1.0A','Digilent Nexys3 (XC6SLX16)'))
spartan('XC6SLX45',r'X[CA]6SLX45(?![T\d])',('digilent-atlys','Revision: October 28, 2010'),('18.0','3.0','5.0'),
        (7,'power supply table','0.8','1.8','1.2V FPGA Core, Ethernet PHY core IC15: LTC3546 3A / 0.8 - 1.8A','Digilent Atlys (XC6SLX45)'),
        ' The rail also feeds the core of the Ethernet PHY.')

# (rail, page, current of XC7Z010, of XC7Z020 in mA, symbol)
SPLIT = (('vccpint',5,122,122,'ICCPINTQ, PS VCCPINT'),('vccpaux',5,13,13,'ICCPAUXQ, PS VCCPAUX'),('vcco_ddr',6,4,4,'ICCDDRQ, PS VCCO_DDR'),('vccint',6,34,78,'ICCINTQ, PL VCCINT'),
         ('vccaux',6,18,38,'ICCAUXQ, PL VCCAUX'),('vcco',6,3,3,'ICCOQ, PL VCCO'),('vccbram',7,3,6,'ICCBRAMQ, PL VCCBRAM'))
for part,doc,rail in ((0,('digilent-zybo','Revised February 27, 2017'),(5,'Table 2','0.2','2.1','1.0V FPGA, Ethernet Core IC26#2: ADP5052 2.5A/0.2A to 2.1A','Digilent ZYBO (XC7Z010)')),
                      (1,('digilent-artyz7','7/31/2019 Arty Z7 Reference Manual'),(5,'Table 1.1','0.2','2.1','1.0V FPGA, Ethernet Core 2.6A/0.2A to 2.1A','Digilent Arty Z7, one table for its XC7Z010 and XC7Z020 variants'))):
    zynq = ('XC7Z010','XC7Z020')[part]
    digilent(zynq,zynq.replace('XC','X[CA]')+r'(?!\d)','AMD Zynq-7000','SoC: two Cortex-A9 and programmable logic, 1.0 V core, 1.8 V auxiliary',('AMD (Xilinx)','amd-ds187','DS187 (v1.21) December 1, 2020',*doc),
        ''.join(f'supply_{r}_static_A | {p} | /{v[part]}/ | 1e-3 | Table 5, {n}, speed grades -2 and -1 | {IDLE.format(85)} | {zynq} {v[part]} {v[part]} {v[part]}\n' for r,p,*v,n in SPLIT),
        rail,' The rail feeds the processor and the logic cores and the core of the Ethernet PHY.')

ICE = 'Applies to typical low-power applications in the maker\'s own words; a design that clocks most of the logic fast can draw more. The estimator of the maker gives the current of one design.'


def ice(mpn,match,page,summary,docs,rows,at,series):
    SHEETS[mpn] = dict(maker='Lattice Semiconductor',kind='ic',docs=docs,series=series,summary=summary,match=match,parts={mpn:rows+f'''
supply_A | {at} | 1//10 | 1e-3 | product page, features | active current "for most applications", as the maker states it for the family | {page} | {RANGE}'''},
        ambiguities=[dict(kind='condition',keys=['supply_A'],says='The product page names neither the supply rail, the clock nor the design of the range.',used=ICE)])


ice('iCE40UP5K',r'(?i)ICE40.?UP5K','static current as low as 75 uA and 1-10 mA active current for most applications','FPGA, 1.2 V core, 5280 LUT, 1 Mbit single-port RAM',
    [('lattice-ice40up','FPGA-DS-02008-2.4'),('lattice-ice40up-page.html','iCE40 UltraPlus')],'''
supply_vcc_static_A | 32 | /75/ | 1e-6 | Table 4.6, ICCSTDBY | typical, blank pattern, 0 MHz, 25 C junction, nominal voltage, PLL off | Core Power Supply Static Current 75
supply_vpp_static_A | 32 | /0.55/ | 1e-6 | Table 4.6, IPP2V5STDBY | typical, blank pattern, 0 MHz, 25 C junction, nominal voltage, PLL off | VPP_2V5 Power Supply Static Current 0.55
supply_spi_vccio1_static_A | 32 | /0.5/ | 1e-6 | Table 4.6, ISPI_VCCIO1STDBY | typical, blank pattern, 0 MHz, 25 C junction, nominal voltage, PLL off | SPI_VCCIO1 Power Supply Static Current 0.5
supply_vccio_static_A | 32 | /0.5/ | 1e-6 | Table 4.6, ICCIOSTDBY | typical, blank pattern, 0 MHz, 25 C junction, nominal voltage, PLL off | VCCIO Power Supply Static Current 0.5
supply_vcc_start_A | 32 | /12/ | 1e-3 | Table 4.6, ICCPEAK | typical peak at start, blank pattern, master SPI configuration | Core Power Supply Startup Peak Current 12
supply_vpp_start_A | 32 | /2.5/ | 1e-3 | Table 4.6, IPP_2V5PEAK | typical peak at start, blank pattern, master SPI configuration | VPP_2V5 Power Supply Startup Peak Current 2.5
supply_spi_vccio1_start_A | 32 | /9.0/ | 1e-3 | Table 4.6, ISPI_VCCIO1PEAK | typical peak at start, blank pattern, master SPI configuration | SPI_VCCIO1 Power Supply Startup Peak Current 9.0
supply_vccio_start_A | 32 | /2.0/ | 1e-3 | Table 4.6, ICCIOPEAK | typical peak at start, blank pattern, master SPI configuration | VCCIO Power Supply Startup Peak Current 2.0''','2:1','Lattice iCE40 UltraPlus')
ice('iCE5LP4K',r'(?i)ICE5LP[124]K','sleep current as low as 35uA and 1-10 mA active current for most applications','FPGA, 1.2 V core, hard I2C, SPI and LED drivers',
    [('lattice-ice40ultra-page.html','iCE40 Ultra')],'','1','Lattice iCE40 Ultra')

SHEETS['CCGM1A1'] = dict(maker='Cologne Chip',kind='ic',docs=[('colognechip-ds1001','November 2026')],series='Cologne Chip GateMate',summary='FPGA, 0.9 to 1.1 V core, 20480 logic elements',match=r'CCGM1A1(?!\d)',parts={'CCGM1A1':f'''
supply_min_A | 158 | /12/ | 1e-3 | Table 4.2, Ileak economy | core leakage, economy mode, 1.0 V, +20 C | mA at +20 °C ... CCGM1A1 leakage current in economy mode ... 12 mA at +20 °C
supply_leakage_hot_A | 158 | /130/ | 1e-3 | Table 4.2, Ileak economy | core leakage, economy mode, 1.0 V, +85 C | CCGM1A1 leakage current in economy mode ... 130 mA at +85 °C
supply_A | 160 | //~1.72+-0.02 | 1 | Figure 4.2 | the maker's stress test of the largest load (shift registers in 100 % of the logic, 150 MHz): total power 1.72 W at 1.0 V core voltage, taken as 1.72 A of the core | CCGM1A1 total power consumption based on Galois-LFSR | {RANGE}'''},
    ambiguities=[dict(kind='condition',keys=['supply_A','supply_min_A'],says='The figure gives the total power of the chip, at 100 % use 0.58 W (50 MHz), 1.09 W (100 MHz) and 1.72 W (150 MHz) at 1.0 V, at 50 % use 0.35 W to 0.9 W; ordinary designs toggle less.',
                      used='From the core leakage at room temperature to the largest power at 1.0 V, all of it counted as core current.')])

for size,match,core,aux,devices in (('ECP5-BGA256',r'(?i)ECP5(U.\d\d.|.)(CA)?BGA',77,16,'LFE5U-12F/LFE5U-25F/LFE5UM-25F'),
                                    ('LFE5U-25F',r'(?i)LFE5UM?.?(12|25)F',77,16,'LFE5U-12F/LFE5U-25F/LFE5UM-25F'),('LFE5U-45F',r'(?i)LFE5UM?.?45F',116,17,'LFE5U-45F/LFE5UM-45F'),
                                    ('LFE5U-85F',r'(?i)LFE5UM?.?85F',212,26,'LFE5U-85F/LFE5UM-85F')):
    SHEETS[size] = dict(maker='Lattice Semiconductor',kind='ic',docs=[('lattice-ecp5','FPGA-DS-02012-3.4'),('lattice-ecp5-versa','FPGA-EB-02021','other')],series='Lattice ECP5',
        summary='FPGA, 1.1 V core, 2.5 V auxiliary',match=match,parts={size:f'''
supply_min_A             | 54 | /{core}/ | 1e-3 | Table 3.8, ICC | core rail, static: test bitstream of least static power, 0 Hz, outputs three-stated, 85 C junction, nominal voltage | {devices} {core} mA
supply_vccaux_static_A   | 54 | /{aux}/  | 1e-3 | Table 3.8, ICCAUX | as ICC, auxiliary rail | {'LFE5U-12F/LFE5U-25F/LFE5UM-25F/ 16 mA' if aux==16 else devices+f"/LFE5UM5G-{size[-3:]} {aux} mA"}
supply_vccio_static_A    | 54 | /0.5/    | 1e-3 | Table 3.8, ICCIO | as ICC, each I/O bank | {'LFE5U-12F/LFE5U-25F/LFE5UM-25F/ 0.5 mA' if aux==16 else devices+f"/LFE5UM5G-{size[-3:]} 0.5 mA"}
supply_A                 | 2:3 | //1.35 | 1 | Figure 2, VCC Core | rating of the core supply on the maker's Versa board, which takes every ECP5 in 381-ball caBGA; not a measured current | VCC Core: 1.1 V, 1.35 A | {RANGE}
'''},ambiguities=[dict(kind='condition',keys=['supply_A','supply_min_A'],used=CORE+' From the static current to the rating of the supply on the maker\'s board.',
                       says='The maker prints no current of a running design; it refers to its Power Calculator tool.')]+
        [dict(kind='variant',keys=['supply_min_A'],says='The board names the family alone; static core current is 77 mA (12F, 25F), 116 mA (45F) or 212 mA (85F).',used='The smallest density.')]*(size=='ECP5-BGA256'))
