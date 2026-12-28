# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The declared rows of partgen_board.py: processors, radio and processor modules, programmable logic."""
ENTRIES = []


def R(name,mpn,maker,kind,match,sheet,revision,rows,says='',used='',notes=()):
    ENTRIES.append((name,mpn,maker,kind,match,sheet,revision,rows,says,used,notes))


CLOCK = ' The current of loads on the I/O pins is not included. A board that runs the core slower draws less; the clock is not known from the board text.'
SLEEP = 'Sleep mode typical as the low end, run mode typical as the nominal value, the run mode maximum of the hottest grade-6 column (85 C) as the high end, all at the highest clock.'
BOTH = 'Peripherals disabled typical as the low end, peripherals enabled typical as the nominal value, the 85 C maximum with peripherals enabled as the high end, all at the highest clock.'
OFF = 'The sheet prints the current with the peripherals disabled only; each enabled one adds to it (their table gives uA/MHz).'


def st(name,mpn,match,sheet,revision,rows,says,used,*notes,kind='mcu'):
    R(name,mpn,'STMicroelectronics',kind,match,sheet,revision,rows,says+CLOCK,used,notes)


st('stm32g431','STM32G431x6/x8/xB','STM32G431','st-stm32g431','DS12589 Rev 2','''
supply_A     | 76 | /25.5/ | 1e-3 | Table 21 | Run mode from Flash, cache on, range 1 boost, 170 MHz, all peripherals disabled | 170 MHz 25.5 26.0 27.0 27.5 29.0 27.0 28.0 29.0 31.0 34.0
supply_min_A | 87 | /7.40/ | 1e-3 | Table 29 | Sleep mode, Flash on, range 1 boost, 170 MHz, all peripherals disabled | 170 MHz 7.40 7.65 8.30 9.10 10.5 7.70
supply_max_A | 76 | //29.0 | 1e-3 | Table 21 | Run mode from Flash, cache on, range 1 boost, 170 MHz, all peripherals disabled, 85 C | 170 MHz 25.5 26.0 27.0 27.5 29.0 27.0 28.0 29.0 31.0 34.0
supply_V     | 71 | 1.71//3.6 | 1 | Table 17 | VDD operating voltage | VDD Standard operating voltage - 1.71(1) 3.6 V
clock_max_kHz| 71 | //170 | 1e3 | Table 17 | core and bus clock fHCLK | fHCLK Internal AHB clock frequency - 0 170
rise_time_ns | 118 | //3.3 | 1 | I/O AC characteristics | output rise and fall time, fastest speed setting (11), 30 pF, VDD 2.7 to 3.6 V | C=30 pF, 2.7 V≤VDD≤3.6 V - 3.3
''','The sheet is an early edition (Rev 2, October 2019); later ones may print other values. The supply current depends on the clock, the voltage range, the enabled peripherals and the temperature; typical 21.0 mA at 150 MHz, 11.5 mA at 80 MHz, 2.05 mA at 16 MHz (range 2). '+OFF,SLEEP)

st('stm32g474','STM32G474xB/xC/xE','STM32G474','st-stm32g474','DS12288 Rev 5','''
supply_A     | 90 | /29.50/ | 1e-3 | Table 21 | Run mode from Flash in single bank, cache on, range 1 boost, 170 MHz, all peripherals disabled | 170 MHz 29.50 29.5 31 32 34.5 31.0 35.0 42.0 48.0 56.0
supply_min_A | 101 | /6.60/ | 1e-3 | Table 28 | Sleep mode, Flash on, range 1 boost, 170 MHz, all peripherals disabled | 170 MHz 6.60 6.95 7.8 8.9 10.5 8.00
supply_max_A | 90 | //42.0 | 1e-3 | Table 21 | Run mode from Flash in single bank, cache on, range 1 boost, 170 MHz, all peripherals disabled, 85 C | 170 MHz 29.50 29.5 31 32 34.5 31.0 35.0 42.0 48.0 56.0
supply_V     | 84 | 1.71//3.6 | 1 | Table 17 | VDD operating voltage | VDD Standard operating voltage - 1.71(1) 3.6 V
clock_max_kHz| 84 | //170 | 1e3 | Table 17 | core and bus clock fHCLK | fHCLK Internal AHB clock frequency - 0 170
rise_time_ns | 132 | //3.3 | 1 | I/O AC characteristics | output rise and fall time, fastest speed setting (11), 30 pF, VDD 2.7 to 3.6 V | C=30 pF, 2.7 V≤VDD≤3.6 V - 3.3
''','The supply current depends on the clock, the voltage range, the enabled peripherals and the temperature. '+OFF,SLEEP)

st('stm32c031','STM32C031x4/x6','STM32C031','st-stm32c031','DS13867 Rev 3','''
supply_A     | 47 | /3.40/ | 1e-3 | Table 28 | Run mode from Flash, HSI48 oscillator, 48 MHz, all peripherals disabled | 48 MHz 3.40 3.50 3.55 3.60 3.90 4.10 4.40 4.90
supply_min_A | 51 | /1.20/ | 1e-3 | Table 31 | Sleep mode, Flash on, HSI48 oscillator, 48 MHz, all peripherals disabled | 48 MHz 1.20 1.20 1.25 1.35 1.50 1.70 2.00 2.50
supply_max_A | 47 | //4.10 | 1e-3 | Table 28 | Run mode from Flash, HSI48 oscillator, 48 MHz, all peripherals disabled, 85 C | 48 MHz 3.40 3.50 3.55 3.60 3.90 4.10 4.40 4.90
supply_V     | 44 | 2.0//3.6 | 1 | Table 21 | VDD operating voltage | Standard operating voltage - 2.0 3.6 V
clock_max_kHz| 44 | //48 | 1e3 | Table 21 | APB clock fPCLK, the same as the highest core clock | fPCLK APB clock frequency - - 48 MHz
rise_time_ns | 70 | //5.50 | 1 | I/O AC characteristics | output rise and fall time, fastest speed setting (11), 30 pF, VDD 2.7 to 3.6 V | C=30 pF, 2.7 V ≤ VDD ≤ 3.6 V - 5.50
''','The sheet is an early edition (Rev 3, December 2022); later ones may print other values. The supply current depends on the clock, the enabled peripherals and the temperature; typical 3.05 mA at 48 MHz from an external clock, 1.25 mA at 16 MHz. '+OFF,SLEEP)

st('stm32h563','STM32H562xx/STM32H563xx','STM32H56[23]','st-stm32h563','DS14258 Rev 5','''
supply_A     | 136 | /86.8/ | 1e-3 | Table 28 | Run mode from Flash, cache on, VOS0, 250 MHz, LDO regulator, all peripherals enabled | 250 86.8 49.8 90 118 140 -
supply_min_A | 136 | /32.1/ | 1e-3 | Table 28 | Run mode from Flash, cache on, VOS0, 250 MHz, LDO regulator, all peripherals disabled | 250 32.1 17.5 37 65 87 -
supply_max_A | 136 | //118 | 1e-3 | Table 28 | Run mode from Flash, cache on, VOS0, 250 MHz, LDO regulator, all peripherals enabled, TJ = 85 C | 250 86.8 49.8 90 118 140 -
''','The supply current depends on the regulator, the voltage scale, the clock and the peripherals: with the SMPS regulator (order codes with Q) 17.5 mA typical with the peripherals disabled and 49.8 mA enabled at 250 MHz.',BOTH+' LDO regulator, as the sheet gives no maximum for the SMPS.',
 'The core supply is made inside, by an LDO or, on order codes with the suffix Q, by a switching regulator with an external inductor on VLXSMPS.')

st('stm32l476','STM32L476xx','STM32L476','st-stm32l476','DocID025976 Rev 5','''
supply_A     | 120 | /10.2/ | 1e-3 | Table 27 | Run mode from Flash, ART accelerator on, range 1, 80 MHz, all peripherals disabled | 80 MHz 10.2 10.3 10.5 10.7 11.1 11.22 11.8 12.1 12.5 13.3
supply_min_A | 131 | /2.96/ | 1e-3 | Table 42 | Sleep mode, Flash on, range 1, 80 MHz, all peripherals disabled | 80 MHz 2.96 3.00 3.13 3.33 3.73 3.26
supply_max_A | 120 | //12.1 | 1e-3 | Table 27 | Run mode from Flash, ART accelerator on, range 1, 80 MHz, all peripherals disabled, 85 C | 80 MHz 10.2 10.3 10.5 10.7 11.1 11.22 11.8 12.1 12.5 13.3
clock_max_kHz| 113 | //80 | 1e3 | Table 22 | core and bus clock fHCLK | fHCLK Internal AHB clock frequency - 0 80
rise_time_ns | 169 | //3.3 | 1 | I/O AC characteristics | output rise and fall time, fastest speed setting (11), 30 pF, VDDIO 2.7 to 3.6 V | C=30 pF, 2.7 V≤VDDIOx≤3.6 V - 3.3
''','The supply current depends on the clock, the voltage range, the enabled peripherals and the temperature; versions with an external SMPS supply for VDD12 draw 3.67 mA typical at 80 MHz. '+OFF,SLEEP)

st('stm32l052','STM32L052x6/x8','STM32L052','st-stm32l052','DocID025936 Rev 8','''
supply_A     | 61 | /6.3/ | 1e-3 | Table 29 | Run mode from Flash, HSI16 with PLL, range 1, 32 MHz, all peripherals disabled | 32 MHz 6.3 6.8
supply_min_A | 64 | /1750/ | 1e-6 | Table 33 | Sleep mode, Flash on, range 1, 32 MHz, all peripherals disabled | 32 MHz 1750 2100
supply_max_A | 61 | //7 | 1e-3 | Table 29 | Run mode from Flash, 32 MHz, all peripherals disabled, the larger of the two clock sources | 32 MHz 6.25 7
supply_V     | 56 | 1.8//3.6 | 1 | General operating conditions | VDD operating voltage, brown-out detector on (1.65 V with it off) | BOR detector enabled, at power-on 1.8 3.6 V
clock_max_kHz| 56 | //32 | 1e3 | General operating conditions | core and bus clock fHCLK | fHCLK Internal AHB clock frequency - 0 32
rise_time_ns | 89 | //6 | 1 | I/O AC characteristics | output rise and fall time, fastest speed setting (11), 30 pF, VDD 2.7 to 3.6 V | CL = 30 pF, VDD = 2.7 V to 3.6 V - 6
''','The supply current depends on the clock, the voltage range, the enabled peripherals and the temperature. '+OFF,'Sleep mode typical as the low end, run mode typical as the nominal value, the largest run mode maximum (up to 125 C) as the high end, all at the highest clock.')

st('stm32f303re','STM32F303xD/xE','STM32F303[RVZ][DE]','st-stm32f303re','DocID026415 Rev 5','''
supply_A     | 75 | /66.4/ | 1e-3 | Table 25 | Run mode from Flash, external clock, 72 MHz, all peripherals enabled, VDD = 3.6 V | 72 MHz 66.4 76.5 76.9 77.4 33.0 37.2 38.1 38.9
supply_min_A | 75 | /33.0/ | 1e-3 | Table 25 | Run mode from Flash, external clock, 72 MHz, all peripherals disabled, VDD = 3.6 V | 72 MHz 66.4 76.5 76.9 77.4 33.0 37.2 38.1 38.9
supply_max_A | 75 | //76.9 | 1e-3 | Table 25 | Run mode from Flash, external clock, 72 MHz, all peripherals enabled, VDD = 3.6 V, 85 C | 72 MHz 66.4 76.5 76.9 77.4 33.0 37.2 38.1 38.9
supply_V     | 72 | 2//3.6 | 1 | General operating conditions | VDD operating voltage | VDD Standard operating voltage - 2 3.6 V
clock_max_kHz| 72 | //72 | 1e3 | General operating conditions | core and bus clock fHCLK | fHCLK Internal AHB clock frequency - 0 72
rise_time_ns | 122 | //5 | 1 | I/O AC characteristics | output rise time, fastest speed setting (11), 30 pF, VDD 2.7 to 3.6 V | CL = 30 pF, VDD = 2.7 V to 3.6 V - 5(3)
''','The supply current depends on the clock, the enabled peripherals and the temperature. The analogue supply adds 0.24 mA; each fast ADC and operational amplifier has its own line in the sheet.',BOTH)

st('stm8s003','STM8S003F3/K3','(?i)STM8S003','st-stm8s003','DocID018576 Rev 9','''
supply_A     | 52 | /3.7/ | 1e-3 | Table 21 | Run mode from Flash, internal 16 MHz oscillator, fCPU = 16 MHz, VDD = 5 V, all peripherals disabled | HSI RC osc.(16 MHz) 3.7 4.5
supply_min_A | 52 | /0.84/ | 1e-3 | Table 21 | Run mode from Flash, fCPU = 2 MHz (the clock after reset), VDD = 5 V, all peripherals disabled | HSI RC osc. (16 MHz/8)(2) 0.84 1.05
supply_max_A | 52 | //4.75 | 1e-3 | Table 21 | Run mode from Flash, external 16 MHz clock, fCPU = 16 MHz, VDD = 5 V, all peripherals disabled | HSE user ext. clock (16 MHz) 4.3 4.75
''','The supply current depends on the clock and its source: at 16 MHz 3.7 mA typical from the internal oscillator, 4.3 mA with an external clock, 4.5 mA with a crystal; at 2 MHz 0.84 mA. The sheet prints it with the peripherals disabled only.',
 'Internal oscillator at 16 MHz as the nominal value, the 2 MHz clock after reset as the low end, the largest maximum as the high end.',
 'An internal regulator makes the core supply; its capacitor is on the VCAP pin (Table 19).')


# NXP. The LPC sheets print typical values alone, of a while(1) loop with the peripherals off: no maximum is recorded.
WHILE1 = 'The sheet prints typical values only, of a while(1) loop with the peripheral clocks off: enabled peripherals and real code add to them.'
COREMARK = 'The sheet prints typical values only, of CoreMark with the peripheral clocks off: enabled peripherals add to them.'
LPC_USED = 'Active mode at the highest clock as the nominal value, sleep mode as the low end; no value of the sheet stands for the busiest state, so none is given.'


def lpc(name,mpn,match,sheet,revision,rows,says='',used=LPC_USED,*notes):
    R(name,mpn,'NXP Semiconductors','mcu',match,sheet,revision,rows,(says+' '+(WHILE1 if 'while(1)' in rows else COREMARK)).strip()+CLOCK,used,notes)


lpc('lpc81x','LPC810/811/812','LPC81[012]M','nxp-lpc81xm','Rev. 4.7 — 19 March 2021','''
supply_A     | 33 | /3.3/ | 1e-3 | static characteristics table, IDD | active mode, while(1) from Flash, 30 MHz, default mode, VDD = 3.3 V | system clock = 30 MHz; default [2][4][5][8] - 3.3 - mA
supply_min_A | 33 | /1.8/ | 1e-3 | static characteristics table, IDD | sleep mode, 30 MHz, default mode, VDD = 3.3 V | system clock = 30 MHz; default [2][4][5][8] - 1.8 - mA
supply_V     | 33 | 1.8/3.3/3.6 | 1 | static characteristics table | VDD supply voltage, core and external rail | VDD supply voltage (core 1.8 3.3 3.6 V
rise_time_ns | 49 | 3.0//5.0 | 1 | I/O pins, dynamic characteristics | output rise time | tr rise time pin configured as output 3.0 - 5.0 ns
''')
lpc('lpc82x','LPC822/LPC824','LPC82[24]M','nxp-lpc82x','Rev. 1.5 — 7 February 2023','''
supply_A     | 34 | /3.95/ | 1e-3 | static characteristics table, IDD | active mode, while(1) from Flash, 30 MHz, default mode, VDD = 3.3 V | system clock = 30 MHz; default [2][3][6] - 3.95 - mA
supply_min_A | 34 | /2.55/ | 1e-3 | static characteristics table, IDD | sleep mode, 30 MHz, default mode, VDD = 3.3 V | system clock = 30 MHz; default [2][3][9] - 2.55 - mA
supply_V     | 33 | 1.8/3.3/3.6 | 1 | static characteristics table | VDD supply voltage, core and external rail | VDD supply voltage (core 1.8 3.3 3.6 V
clock_max_kHz| 33 | //30 | 1e3 | static characteristics table | CPU and system clock | fclk clock frequency internal CPU/system clock - - 30 MHz
rise_time_ns | 54 | 3.0//5.0 | 1 | I/O pins, dynamic characteristics | output rise time | tr rise time pin configured as output 3.0 - 5.0 ns
''')
lpc('lpc111x','LPC1110/11/12/13/14/15','LPC111[0-5](?![0-9])','nxp-lpc111x','Rev. 9.2 — 26 March 2014','''
supply_A     | 61 | /9/ | 1e-3 | Table 16, LPC1100 series (LPC111x/101/201/301) | active mode, while(1) from Flash, 50 MHz, VDD = 3.3 V | system clock = 50 MHz [2][3][5] - 9 - mA
supply_min_A | 65 | /2.2/ | 1e-3 | LPC1100XL series (LPC111x/103/203/303/323/333) in low-current mode | sleep mode, 50 MHz, VDD = 3.3 V | system clock = 50 MHz [3][4][6] - 2.2 - mA
''','The three series under one name draw different currents in active mode at 50 MHz: 9 mA for LPC111x/101/201/301, 7 mA for the L series (/002/102/202/302) and 5.8 mA for the XL series (/103 to /333), the last two in low-current mode.',
 'The largest of the three series, at 50 MHz, as the nominal value and the sleep mode of the XL series as the low end; the text of a board rarely gives the series.')
lpc('lpc11u3x','LPC11U34/35/36/37','LPC11U3[4-7]','nxp-lpc11u3x','Rev. 2.5 — 12 September 2025','''
supply_A     | 35 | /7/ | 1e-3 | Table 5, IDD | active mode, while(1) from Flash, 50 MHz, VDD = 3.3 V | system clock = 50 MHz - 7 - mA
supply_min_A | 35 | /1/ | 1e-3 | Table 5, IDD | sleep mode, 12 MHz, VDD = 3.3 V | Sleep mode; - 1 - mA
supply_V     | 35 | 1.8/3.3/3.6 | 1 | Table 5 | VDD supply voltage, core and external rail | VDD supply voltage (core 1.8 3.3 3.6 V
rise_time_ns | 50 | 3.0//5.0 | 1 | I/O pins, dynamic characteristics | output rise time | tr rise time pin configured as output 3.0 - 5.0 ns
''')
lpc('lpc11u2x','LPC11U22/23/24','LPC11U2[2-4]','nxp-lpc11u2x','Rev. 2.3 — 27 March 2014','''
supply_A     | 30 | /7/ | 1e-3 | Table 5, IDD | active mode, while(1) from Flash, 50 MHz, VDD = 3.3 V | system clock = 50 MHz [4][5][6] - 7 - mA
supply_min_A | 30 | /1/ | 1e-3 | Table 5, IDD | sleep mode, 12 MHz, VDD = 3.3 V | Sleep mode; [3][4][5] - 1 - mA
supply_V     | 30 | 1.8/3.3/3.6 | 1 | Table 5 | VDD supply voltage, core and external rail | VDD supply voltage (core [2] 1.8 3.3 3.6 V
rise_time_ns | 46 | 3.0//5.0 | 1 | I/O pins, dynamic characteristics | output rise time | tr rise time pin configured as output 3.0 - 5.0 ns
''')
lpc('lpc11e3x','LPC11E35/36/37','LPC11E3[567]','nxp-lpc11e3x','Rev. 2.3 — 11 September 2014','''
supply_A     | 33 | /7/ | 1e-3 | static characteristics table, IDD | active mode, while(1) from Flash, 50 MHz, VDD = 3.3 V | system clock = 50 MHz [3][4][5] - 7 - mA
supply_min_A | 33 | /1/ | 1e-3 | static characteristics table, IDD | sleep mode, 12 MHz, VDD = 3.3 V | Sleep mode; [2][3][4] - 1 - mA
supply_V     | 33 | 1.8/3.3/3.6 | 1 | static characteristics table | VDD supply voltage, core and external rail | VDD supply voltage (core 1.8 3.3 3.6 V
rise_time_ns | 48 | 3.0//5.0 | 1 | I/O pins, dynamic characteristics | output rise time | tr rise time pin configured as output 3.0 - 5.0 ns
''')
lpc('lpc13xx','LPC1315/16/17/45/46/47','LPC13([14][567])F','nxp-lpc1315_16_17_45_46_47','Rev. 3 — 20 September 2012','''
supply_A     | 39 | /14/ | 1e-3 | static characteristics table, IDD | active mode, while(1) from Flash, 72 MHz, VDD = 3.3 V | system clock = 72 MHz [5][6][7] - 14 - mA
supply_min_A | 39 | /1/ | 1e-3 | static characteristics table, IDD | sleep mode, 12 MHz, VDD = 3.3 V | Sleep mode; [4][5][6] - 1 - mA
supply_V     | 39 | 2.0/3.3/3.6 | 1 | static characteristics table | VDD supply voltage, core and external rail | VDD supply voltage (core [2] 2.0 3.3 3.6 V
rise_time_ns | 54 | 3.0//5.0 | 1 | I/O pins, dynamic characteristics | output rise time | tr rise time pin configured as output 3.0 - 5.0 ns
''')
lpc('lpc15xx','LPC1517/18/19/47/48/49','LPC15[14][789]','nxp-lpc15xx','Rev. 1.1 — 29 April 2015','''
supply_A     | 55 | /19.3/ | 1e-3 | static characteristics table, IDD | active mode, while(1) from Flash, 72 MHz, default mode | system clock = 72 MHz; default [3][4][7] - 19.3 - mA
supply_min_A | 55 | /8.0/ | 1e-3 | static characteristics table, IDD | sleep mode, 72 MHz, default mode | system clock = 72 MHz; default [3][4][10] - 8.0 - mA
rise_time_ns | 72 | 3.0//5.0 | 1 | I/O pins, dynamic characteristics | output rise time | tr rise time pin configured as output 3.0 - 5.0 ns
''')
RAIL = 'The current of the regulator pins VDD(REG)(3V3), which feed the core through the on-chip regulator; the pins VDD(3V3) supply the I/O rail and are not included.'
lpc('lpc176x','LPC1763/64/65/66/67/68','(?<!mbed )(?<!DIP40-)LPC176[3-8]','nxp-lpc1769_68_67_66_65_64_63','Rev. 9.10 — 8 September 2020','''
supply_A     | 47 | /42/ | 1e-3 | Table 8, IDD(REG)(3V3) | active mode, while(1) from Flash, 100 MHz, PLL on, all peripherals disabled | CCLK = 100 MHz; PLL [6][7] - 42 - mA
supply_min_A | 47 | /2/ | 1e-3 | Table 8, IDD(REG)(3V3) | sleep mode, 12 MHz | sleep mode [6][9] - 2 - mA
supply_V     | 47 | 2.4/3.3/3.6 | 1 | Table 8 | VDD(REG)(3V3) regulator supply voltage | VDD(REG)(3V3) regulator supply voltage 2.4 3.3 3.6 V
rise_time_ns | 57 | 3.0//5.0 | 1 | I/O pins, dynamic characteristics | output rise time | tr rise time pin configured as output 3.0 - 5.0 ns
''','',LPC_USED,RAIL)
lpc('lpc1769','LPC1769','LPC1769','nxp-lpc1769_68_67_66_65_64_63','Rev. 9.10 — 8 September 2020','''
supply_A     | 47 | /67/ | 1e-3 | Table 8, IDD(REG)(3V3) | active mode, while(1) from Flash, 120 MHz, PLL on, all peripherals disabled | CCLK = 120 MHz; PLL [6][8] - 67 - mA
supply_min_A | 47 | /2/ | 1e-3 | Table 8, IDD(REG)(3V3) | sleep mode, 12 MHz | sleep mode [6][9] - 2 - mA
supply_V     | 47 | 2.4/3.3/3.6 | 1 | Table 8 | VDD(REG)(3V3) regulator supply voltage | VDD(REG)(3V3) regulator supply voltage 2.4 3.3 3.6 V
rise_time_ns | 57 | 3.0//5.0 | 1 | I/O pins, dynamic characteristics | output rise time | tr rise time pin configured as output 3.0 - 5.0 ns
''','',LPC_USED,RAIL)
ON = 'Peripherals disabled as the low end, the state with all peripherals enabled as nominal value and as the high end, all typical values at 120 MHz.'
for name,mpn,match,sheet,rev,page,edge,off,on,a,b in (
 ('lpc178x-7x','LPC1774/76/77/78/85/86/87/88','LPC17[78][4-8]','nxp-lpc178x_7x','Rev. 5.5 — 26 April 2016',71,90,'51','100','[5][7] - 51 - mA','[5][7] 100 mA'),
 ('lpc408x-7x','LPC4072/74/76/78/88','LPC40[78][24678]','nxp-lpc408x_7x','Rev. 3 — 11 January 2017',82,0,'56','120','[5][7] - 56 - mA','[5][7] 120 - mA')):
    R(name,mpn,'NXP Semiconductors','mcu',match,sheet,rev,f'''
supply_A     | {page} | /{on}/ | 1e-3 | static characteristics table, IDD(REG)(3V3) | active mode, while(1) from Flash, 120 MHz, PLL on, all peripherals enabled | CCLK = 120 MHz; PLL {b}
supply_min_A | " | /{off}/ | 1e-3 | " | active mode, while(1) from Flash, 120 MHz, PLL on, all peripherals disabled | CCLK = 120 MHz; PLL {a}
supply_max_A | " | /{on}/ | 1e-3 | " | active mode, while(1) from Flash, 120 MHz, PLL on, all peripherals enabled; the sheet prints no maximum | CCLK = 120 MHz; PLL {b}
supply_V     | " | 2.4/3.3/3.6 | 1 | static characteristics table | VDD(REG)(3V3) regulator supply voltage | VDD(REG)(3V3) regulator supply voltage ... 2.4 3.3 3.6 V
''','The supply current depends on the clock and the enabled peripherals; at 12 MHz about a seventh. The sheet prints typical values only.'+CLOCK,ON,(RAIL,))
lpc('lpc43xx','LPC4312/13/15/17/22/23/25/27/33/37/53/57','LPC43([1235][2357]|XX)','nxp-lpc435x_3x_2x_1x','Rev. 5.4 — 10 January 2020','''
supply_A     | 91 | /83/ | 1e-3 | Table 11, IDD(REG)(3V3) | active mode, while(1) from RAM, 204 MHz, Cortex-M0 core in reset, all peripherals disabled | CCLK = 204 MHz [4] - 83 - mA
supply_min_A | 91 | /8.8/ | 1e-3 | Table 11, IDD(REG)(3V3) | sleep mode, all peripherals disabled | sleep mode [4][5] - 8.8 - mA
supply_V     | 91 | 2.4//3.6 | 1 | Table 11 | VDD(REG)(3V3) regulator supply voltage | VDD(REG)(3V3) regulator supply voltage [2] 2.4 - 3.6 V
rise_time_ns | 111 | 1.0//2.5 | 1 | I/O pins, dynamic characteristics | output rise time, fast slew (EHS = 1) | tr rise time pin configured as output; EHS = 1 [2][3] 1.0 - 2.5 ns
''','',LPC_USED,RAIL)
R('lpc214x','LPC2141/42/44/46/48','NXP Semiconductors','mcu','LPC214[12468]','nxp-lpc2141_42_44_46_48','Rev. 5 — 12 August 2011','''
supply_A     | 28 | /57/ | 1e-3 | static characteristics table, IDD(act) | code from Flash, 60 MHz, USB enabled and active, VDD = 3.3 V, 25 C | CCLK = 60 MHz - 57 90 mA
supply_min_A | 28 | /40/ | 1e-3 | static characteristics table, IDD(act) | while(1) from Flash, 60 MHz, no active peripherals, VDD = 3.3 V, 25 C | CCLK = 60 MHz - 40 70 mA
supply_max_A | 28 | //90 | 1e-3 | static characteristics table, IDD(act) | code from Flash, 60 MHz, USB enabled and active, VDD = 3.3 V, 25 C | CCLK = 60 MHz - 57 90 mA
supply_V     | 27 | 3.0/3.3/3.6 | 1 | static characteristics table | VDD supply voltage | VDD supply voltage [2] 3.0 3.3 3.6 V
rise_time_ns | 30 | /10/ | 1 | dynamic characteristics | output rise time | tr(o) output rise time - 10 - ns
''','The supply current depends on the clock and the peripherals: 15 mA typical at 10 MHz without peripherals.'+CLOCK,'60 MHz: no peripherals typical as the low end, USB active typical as the nominal value and its maximum as the high end.')

KIN = 'Peripheral clocks disabled typical as the low end, enabled typical as the nominal value, the maximum at the hottest printed temperature with them enabled as the high end, all at the highest clock and 3.0 V.'


def kinetis(name,mpn,match,sheet,revision,rows,says='',used=KIN,*notes):
    R(name,mpn,'NXP Semiconductors','mcu',match,sheet,revision,rows,('The supply current depends on the clock, the enabled peripherals and the temperature. '+says).strip()+CLOCK,used,notes)


kinetis('mk20dx-72','MK20DX64/128/256VLH7','MK20DX(64|128|256)VLH7','nxp-k20p64m72sf1','Rev. 3, 11/2012','''
supply_A     | 14 | /31/ | 1e-3 | Table 6, IDD_RUN | run mode from Flash, 72 MHz, all peripheral clocks enabled, 3.0 V, 25 C | @ 3.0V • @ 25°C — 31 34 mA
supply_min_A | 14 | /21.5/ | 1e-3 | Table 6, IDD_RUN | run mode from Flash, 72 MHz, all peripheral clocks disabled, 3.0 V | • @ 3.0V — 21.5 30 mA
supply_max_A | 14 | //39 | 1e-3 | Table 6, IDD_RUN | run mode from Flash, 72 MHz, all peripheral clocks enabled, 3.0 V, 125 C | • @ 125°C — 32 39 mA
''')
kinetis('mkl02z','MKL02Z8/16/32','MKL02Z(8|16|32)','nxp-kl02p32m48sf0','Rev. 5 08/2017','''
supply_A     | 10 | /4.8/ | 1e-3 | Table 9, IDD_RUN | run mode from Flash, 48 MHz, all peripheral clocks enabled, 3.0 V, 25 C | at 25 °C 4.8 5 mA
supply_min_A | 10 | /2.3/ | 1e-3 | Table 9, IDD_WAIT | wait mode, 48 MHz system clock, all peripheral clocks disabled, 3.0 V | Wait mode current - core disabled / 48 MHz — 2.3 2.6 mA
supply_max_A | 10 | //5.2 | 1e-3 | Table 9, IDD_RUN | run mode from Flash, 48 MHz, all peripheral clocks enabled, 3.0 V, 125 C | at 125 °C 5 5.2 mA
''','',KIN.replace('Peripheral clocks disabled','Wait mode').replace('enabled typical as the nominal','run mode with peripheral clocks enabled as the nominal'))
kinetis('mk64fn','MK64FN1M0/MK64FX512','MK64F[NX]','nxp-k64p144m120sf5','Rev. 7, 11/2016','''
supply_A     | 11 | /40/ | 1e-3 | Table 6, IDD_RUN | run mode from Flash, 120 MHz, all peripheral clocks enabled, 3.0 V, 25 C | • @ 25°C — 40 41.60 mA
supply_min_A | 11 | /31/ | 1e-3 | Table 6, IDD_RUN | run mode from Flash, 120 MHz, all peripheral clocks disabled, 3.0 V | — 31 36.75 mA • @ 3.0V
supply_max_A | 11 | //51.50 | 1e-3 | Table 6, IDD_RUN | run mode from Flash, 120 MHz, all peripheral clocks enabled, 3.0 V, 105 C | • @ 105°C — 48.33 51.50 mA
supply_V     | 7 | 1.71//3.6 | 1 | voltage and current operating requirements | VDD supply voltage | VDD Supply voltage 1.71 3.6 V
''')
kinetis('mk66fx','MK66FN2M0/MK66FX1M0','MK66F[NX]','nxp-k66p144m180sf5v2','Rev. 4, 04/2017','''
supply_A     | 12 | /50.6/ | 1e-3 | Table 7, IDD_RUN | run mode from Flash, 120 MHz, all peripheral clocks enabled, 3.0 V, 25 C | • @ 3.0V — 50.6 55.95 mA • @ 25°C
supply_min_A | 12 | /32.4/ | 1e-3 | Table 7, IDD_RUN | run mode from Flash, 120 MHz, all peripheral clocks disabled, 3.0 V | — 32.4 71.81 mA • @ 3.0V
supply_max_A | 12 | //115.08 | 1e-3 | Table 7, IDD_HSRUN | high-speed run mode from Flash, 168 MHz, all peripheral clocks enabled, 3.0 V, 105 C | 93.3 115.08 mA
''','High-speed run mode at 168 MHz: 71.5 mA typical at 25 C with the peripheral clocks enabled, 47.3 mA disabled.',
 'Run mode at 120 MHz with the peripheral clocks disabled as the low end and enabled as the nominal value, the 105 C maximum of the high-speed run mode as the high end.')
kinetis('mk22fn512','MK22FN512','MK22FN512V','nxp-k22p121m120sf7','Rev. 8 06/2023','''
supply_A     | 11 | /22.9/ | 1e-3 | Table 6, IDD_RUN | run mode from Flash, 80 MHz, all peripheral clocks enabled, 3.0 V, 25 C | • @ 25°C — 22.9 24.23 mA
supply_min_A | 12 | /9.3/ | 1e-3 | Table 6, IDD_WAIT | wait mode, 80 MHz, all peripheral clocks disabled, 3.0 V | IDD_WAIT Wait mode high frequency current at 3.0 V — all — 9.3 10.63 mA
supply_max_A | 11 | //36.93 | 1e-3 | Table 6, IDD_HSRUN | high-speed run mode from Flash, 120 MHz, all peripheral clocks enabled, 3.0 V | @ 3.0V — 35.6 36.93 mA
''','High-speed run mode at 120 MHz: 35.6 mA typical with the peripheral clocks enabled.','Wait mode as the low end, run mode at 80 MHz with the peripheral clocks enabled as the nominal value, the maximum of the high-speed run mode at 120 MHz as the high end.',
 'The MK22FN128, FN256 and FX512 have their own sheets.')
kinetis('mkl27z','MKL27Z128/Z256','MKL27Z(128|256)V','nxp-kl27p64m48sf6','Rev. 5, 08/2015','''
supply_A     | 11 | /8.08/ | 1e-3 | Table 9, IDD_RUN | run mode, CoreMark from Flash, 48 MHz, all peripheral clocks enabled, 3.0 V, 25 C | • at 25 °C — 8.08 8.72 mA
supply_min_A | 11 | /3.90/ | 1e-3 | Table 9, IDD_RUN | run mode, while(1) from Flash, 48 MHz, all peripheral clocks disabled, 3.0 V, 25 C | • at 25 °C — 3.90 4.54 mA
supply_max_A | 11 | //9.03 | 1e-3 | Table 9, IDD_RUN | run mode, CoreMark from Flash, 48 MHz, all peripheral clocks enabled, 3.0 V, 105 C | • at 105 °C — 8.39 9.03
''')
kinetis('mkl26z','MKL26Z128/Z256 (LH, LL, MC, MP)','MKL26Z(128|256)V(LH|LL|MC|MP)','nxp-kl26p121m48sf4','Rev 5 08/2014','''
supply_A     | 10 | /6.9/ | 1e-3 | Table 9, IDD_RUN | run mode from Flash, 48 MHz, all peripheral clocks enabled, 3.0 V, 25 C | at 25 °C 6.9 7.1 mA
supply_min_A | 10 | /2.9/ | 1e-3 | Table 9, IDD_WAIT | wait mode, 48 MHz system clock, all peripheral clocks disabled, 3.0 V | IDD_WAIT Wait mode current - core disabled / 48 — 2.9 3.5 mA
supply_max_A | 10 | //7.6 | 1e-3 | Table 9, IDD_RUN | run mode from Flash, 48 MHz, all peripheral clocks enabled, 3.0 V, 125 C | at 125 °C 7.3 7.6 mA
''')
kinetis('mkw41z','MKW21Z/31Z/41Z','MKW[234]1Z','nxp-mkw41z512','Rev. 4, 03/2018','''
supply_A     | 36 | /6.9/ | 1e-3 | Table 14, IDD_RUN | run mode from Flash, 48 MHz, all peripheral clocks enabled, 3.0 V, DC-DC converter bypassed, radio off, 25 C | at 25 °C 6.9 7.2 mA
supply_min_A | 36 | /4.2/ | 1e-3 | Table 14, IDD_WAIT | wait mode, 48 MHz system clock, all peripheral clocks disabled, 3.0 V, DC-DC converter bypassed | 24 MHz bus / flash disabled (flash doze enabled), all 4.2 5.05 mA
supply_max_A | 46 | /19.7/ | 1e-3 | Table 18 | run mode and receiver on, DC-DC converter bypassed | RUN Enabled Rx Disabled/Bypass 19.7 mA
''','The converter in buck mode lowers the current from the battery: 9.6 mA from 3.6 V in run mode while transmitting at 0 dBm, against 19.2 mA with the converter bypassed.','DC-DC converter bypassed: wait mode as the low end, run mode without the radio as the nominal value, run mode with the receiver on as the high end.',
 'An on-chip DC-DC converter (buck, boost or bypass) feeds the 1.8 V and 1.5 V rails.')
R('mcf521x','MCF5211/12/13','NXP Semiconductors','mcu','MCF521[123]','nxp-mcf5213ec','MCF5213','''
supply_A     | 28 | /64.09/ | 1e-3 | Table 21 | core and I/O, code from Flash, 80 MHz, 3.3 V, UART and Flash clocks only | 80 MHz core & I/O 49.2 64.09 100.03
supply_min_A | 27 | /33.36/ | 1e-3 | Table 20 | wait mode, 80 MHz, 3.3 V | Wait / Doze 11.12 20.23 30.17 33.36
supply_max_A | 28 | /100.03/ | 1e-3 | Table 21 | peak, 80 MHz, 3.3 V, all modules active, default drive strength with matching load | 80 MHz core & I/O 49.2 64.09 100.03
''','The supply current depends on the clock: 13.37 mA typical from Flash at 8 MHz.'+CLOCK,'80 MHz: wait mode as the low end, code from Flash as the nominal value, the printed peak with all modules active as the high end.')
RT = 'The sheet prints only a maximum per supply pin, not a typical running current. DCDC_IN feeds the on-chip switching converter of the core. VDD_HIGH_IN (analogue, USB and PLL regulators) has its own maximum of {} mA; the I/O rails follow from their load.'
R('mimxrt1011','MIMXRT1011','NXP Semiconductors','mcu','MIMXRT1011','nxp-imxrt1010cec','Rev. 0, 09/2019','''
supply_A     | 19 | //200 | 1e-3 | Table 11 | DCDC_IN, greatest power of the chip at 125 C | DCDC_IN Max power for chip at 125 oC 200 mA
supply_min_A | 20 | /2.09/ | 1e-3 | Table 12 | DCDC_IN at 3.3 V, system idle | DCDC_IN (3.3 V) 2.09 mA
''',RT.format(75),'The DCDC_IN maximum as the high end; system idle as the low end. The maximum is not of running code, so no nominal value is given.',
 ('The core supply is made by the on-chip DC-DC converter with an external inductor on DCDC_LX.',))
for name,mpn,match,sheet,rev,page,table,ma,idlepage,idle,proof,cond in (
 ('mimxrt1021','MIMXRT1021','MIMXRT1021','nxp-imxrt1020cec','Rev. 3.1, 03/2022',23,'Table 13','90',24,'4','DCDC_IN (3.3 V) 4 mA','DCDC_IN Max power for chip at 95 oC with core 90 mA'),
 ('mimxrt105x','MIMXRT1051/MIMXRT1052','MIMXRT105[12]','nxp-imxrt1050cec','Rev. 2, 03/2021',24,'Table 12','105',25,'2.97','DCDC_IN (3.0 V for A0 2.97 mA','DCDC_IN Max power for chip at 95 oC with 105 mA')):
    R(name,mpn,'NXP Semiconductors','mcu',match,sheet,rev,f'''
supply_A     | {page} | //{ma} | 1e-3 | {table} | DCDC_IN, greatest power of the chip at 95 C, CoreMark from FlexRAM | {cond}
supply_min_A | {idlepage} | /{idle}/ | 1e-3 | low power mode supply currents | DCDC_IN at 3.3 V, system idle | {proof}
''',RT.format(50),'The DCDC_IN maximum as the high end; system idle as the low end. The maximum is not of running code, so no nominal value is given.',('The core supply is made by the on-chip DC-DC converter with an external inductor on DCDC_LX.',))
R('mimxrt117x','MIMXRT1171/72/73/75/76','NXP Semiconductors','mcu','MIMXRT117[12356]','nxp-imxrt1170cec','Rev. 5, 01/2024','''
supply_A     | 31 | /132.4/ | 1e-3 | Table 13 | DCDC_IN at 3.3 V, set point 1: Cortex-M7 at 1 GHz, Cortex-M4 at 400 MHz, all peripherals enabled, TJ = 25 C | DCDC_IN 132.4 186.2 mA
supply_max_A | 30 | //1000 | 1e-3 | Table 12 | DCDC_IN, greatest power of the chip at 125 C | DCDC_IN Max current for chip at 125 oC 1000 mA
''','The maximum is a worst case the sheet itself calls of very limited practical use; 186.2 mA is typical of set point 1 at TJ = 95 C. The I/O rails and VDDA_1P8 (100 mA maximum) are not included.','Set point 1 as the nominal value, the largest supply current as the high end.',
 ('The core supply VDD_SOC_IN (850 mA maximum) comes from the on-chip DC-DC converter with an external inductor or from outside.',))


st('stm32f373','STM32F373x8/xB/xC','STM32F373','st-stm32f373','DS9911 Rev 9','''
supply_A     | 63 | /61.2/ | 1e-3 | Table 30 | Run mode from Flash, external clock, 72 MHz, all peripherals enabled, VDD = 3.6 V | 72 MHz 61.2 65.8 67.6 68.5 27.8 30.3 30.7 31.5
supply_min_A | 63 | /27.8/ | 1e-3 | Table 30 | Run mode from Flash, external clock, 72 MHz, all peripherals disabled, VDD = 3.6 V | 72 MHz 61.2 65.8 67.6 68.5 27.8 30.3 30.7 31.5
supply_max_A | 63 | //67.6 | 1e-3 | Table 30 | Run mode from Flash, external clock, 72 MHz, all peripherals enabled, VDD = 3.6 V, 85 C | 72 MHz 61.2 65.8 67.6 68.5 27.8 30.3 30.7 31.5
supply_V     | 59 | 2//3.6 | 1 | General operating conditions | VDD operating voltage | VDD Standard operating voltage - 2 3.6 V
clock_max_kHz| 59 | //72 | 1e3 | General operating conditions | core and bus clock fHCLK | fHCLK Internal AHB clock frequency - 0 72
rise_time_ns | 90 | //5 | 1 | I/O AC characteristics | output rise time, fastest speed setting (11), 30 pF, VDD 2.7 to 3.6 V | CL = 30 pF, VDD = 2.7 V to 3.6 V - 5(3)
''','The supply current depends on the clock, the enabled peripherals and the temperature. The sigma-delta converters and VDDA have their own lines in the sheet.',BOTH)
st('stm32f302x6-x8','STM32F302x6/x8','STM32F302[KCRx][x68]','st-stm32f302k8','DocID025147 Rev 7','''
supply_A     | 62 | /45.7/ | 1e-3 | Table 29 | Run mode from Flash, external clock, 72 MHz, all peripherals enabled, VDD = 3.6 V | 72 MHz 45.7 48.6 50.0 52.0 25.5 27.5 28.1 28.8
supply_min_A | 62 | /25.5/ | 1e-3 | Table 29 | Run mode from Flash, external clock, 72 MHz, all peripherals disabled, VDD = 3.6 V | 72 MHz 45.7 48.6 50.0 52.0 25.5 27.5 28.1 28.8
supply_max_A | 62 | //50.0 | 1e-3 | Table 29 | Run mode from Flash, external clock, 72 MHz, all peripherals enabled, VDD = 3.6 V, 85 C | 72 MHz 45.7 48.6 50.0 52.0 25.5 27.5 28.1 28.8
supply_V     | 58 | 2//3.6 | 1 | General operating conditions | VDD operating voltage | VDD Standard operating voltage - 2 3.6 V
clock_max_kHz| 58 | //72 | 1e3 | General operating conditions | core and bus clock fHCLK | fHCLK Internal AHB clock frequency - 0 72
rise_time_ns | 90 | //5 | 1 | I/O AC characteristics | output rise time, fastest speed setting (11), 30 pF, VDD 2.7 to 3.6 V | CL = 30 pF, VDD = 2.7 V to 3.6 V - 5(3)
''','The supply current depends on the clock, the enabled peripherals and the temperature.',BOTH)
st('stm32f427','STM32F427xx/STM32F429xx','STM32F42[79](?!I-)','st-stm32f427','DocID024030 Rev 4','''
supply_A     | 100 | /98/ | 1e-3 | run mode, table 24 of the Chinese edition | Run mode from Flash, ART accelerator on, 180 MHz, all peripherals enabled | 180 98 104(5) 123(5) 141(5)
supply_min_A | 100 | /44/ | 1e-3 | run mode, table 24 of the Chinese edition | Run mode from Flash, ART accelerator on, 180 MHz, all peripherals disabled | 180 44 47(5) 69(5) 87(5)
supply_max_A | 100 | //123 | 1e-3 | run mode, table 24 of the Chinese edition | Run mode from Flash, ART accelerator on, 180 MHz, all peripherals enabled, 85 C | 180 98 104(5) 123(5) 141(5)
supply_V     | 94 | 1.7//3.6 | 1 | general operating conditions | VDD operating voltage | 1.7(2) - 3.6
rise_time_ns | 135 | //4 | 1 | I/O AC characteristics | output rise and fall time, fastest speed setting (11), 30 pF, VDD 2.7 V or more | CL = 30 pF, VDD ≥ 2.7 V - - 4
''','The supply current depends on the clock, the enabled peripherals and the temperature; typical 89 mA at 168 MHz.',BOTH,
 'The internal regulator of the core supply has its capacitors on the VCAP_1 and VCAP_2 pins.')
st('stm32l011','STM32L011x3/x4','STM32L011','st-stm32l011','DocID027973 Rev 4','''
supply_A     | 53 | /5.3/ | 1e-3 | Table 22 | Run mode from Flash, external clock with PLL, range 1, 32 MHz, all peripherals disabled | 32 MHz 5.3 6.5
supply_min_A | 56 | /1350/ | 1e-6 | Table 26 | Sleep mode, Flash on, range 1, 32 MHz, all peripherals disabled | 32 MHz 1350 1900
supply_max_A | 53 | //6.5 | 1e-3 | Table 22 | Run mode from Flash, external clock with PLL, range 1, 32 MHz, all peripherals disabled, up to 125 C | 32 MHz 5.3 6.5
clock_max_kHz| 48 | //32 | 1e3 | General operating conditions | core and bus clock fHCLK | fHCLK Internal AHB clock frequency - 0 32
rise_time_ns | 78 | //6 | 1 | I/O AC characteristics | output rise and fall time, fastest speed setting (11), 30 pF, VDD 2.7 to 3.6 V | CL = 30 pF, VDD = 2.7 V to 3.6 V - 6
''','The supply current depends on the clock, the voltage range, the enabled peripherals and the temperature. '+OFF,'Sleep mode typical as the low end, run mode typical as the nominal value, the run mode maximum (up to 125 C) as the high end, all at the highest clock.')
st('stm32h503','STM32H503xx','STM32H503','st-stm32h503','DS14053 Rev 3','''
supply_A     | 84 | /43.0/ | 1e-3 | Table 23 | Run mode from Flash, cache on, VOS0, 250 MHz, all peripherals enabled | 250 43.0 45.89 53.12 59.58 -
supply_min_A | 84 | /25.5/ | 1e-3 | Table 23 | Run mode from Flash, cache on, VOS0, 250 MHz, all peripherals disabled | 250 25.5 27.16 34.76 41.26 -
supply_max_A | 84 | //53.12 | 1e-3 | Table 23 | Run mode from Flash, cache on, VOS0, 250 MHz, all peripherals enabled, 85 C | 250 43.0 45.89 53.12 59.58 -
''','The supply current depends on the clock, the voltage scale, the enabled peripherals and the temperature; sleep mode draws 5.1 mA typical at 250 MHz.',BOTH)
st('stm32wb55','STM32WB55xx','STM32WB55[CRV]','st-stm32wb55','DS11929 Rev 11','''
supply_A     | 100 | /8.15/ | 1e-3 | Table 37 | Run mode of the CPU1 from Flash, ART on, range 1, SMPS bypassed, 64 MHz, all peripherals disabled | 64 MHz 8.15 8.25 8.40 8.60 9.30 9.60 10.02
supply_min_A | 104 | /2.65/ | 1e-3 | Table 41 | Sleep mode, Flash on, range 1, SMPS bypassed, 64 MHz, all peripherals disabled | 64 MHz 2.65 2.70 2.80 3.00 3.00 3.33 3.91
supply_max_A | 93 | /12.7/ | 1e-3 | radio power consumption, VDD = 3.3 V | radio transmitting at its maximum power, SMPS bypassed | TX maximum output power consumption (SMPS Bypass) 12.7
+supply_max_A| 100 | /8.15/ | 1e-3 | Table 37 | Run mode of the CPU1 from Flash, ART on, range 1, SMPS bypassed, 64 MHz | 64 MHz 8.15 8.25 8.40 8.60 9.30 9.60 10.02
supply_V     | 87 | 1.71//3.6 | 1 | general operating conditions | VDD operating voltage | VDD Standard operating voltage - 1.71(1)(2) 3.6
clock_max_kHz| 87 | //64 | 1e3 | general operating conditions | core and bus clock fHCLK | fHCLK Internal AHB clock frequency - 0 64
rise_time_ns | 137 | //3.3 | 1 | I/O AC characteristics | output rise and fall time, fastest speed setting (11), 30 pF, VDD 2.7 to 3.6 V | C=30 pF, 2.7 V ≤ VDD ≤ 3.6 V - 3.3
''','The on-chip SMPS lowers the current: 5.00 mA typical in run mode at 64 MHz and 7.8 mA transmitting at the maximum power (VFBSMPS = 1.7 V). The table of the radio currents says that they include the radio subsystem and its digital processing; it does not say that the application processor runs, so its current is added. '+OFF,'SMPS bypassed: sleep mode as the low end, run mode as the nominal value, the transmitter and the run mode together as the high end.',
 'An on-chip switching regulator (SMPS) with an external inductor on VLXSMPS can feed VFBSMPS.',kind='ic')
st('stm32wl5x','STM32WL54xx/STM32WL55xx','STM32WL5[45]','st-stm32wl55','DS13293 Rev 5','''
supply_A     | 82 | /5.55/ | 1e-3 | Table 37 | Run mode of the CPU1 from Flash, LDO, range 1, 48 MHz, all peripherals disabled | 48 5.55 5.65 5.80 5.95 7.40 11.0 14.0
supply_min_A | 89 | /1.70/ | 1e-3 | Table 42 | Sleep mode, Flash on, LDO, 48 MHz, all peripherals disabled | 48 1.70 1.70 1.80 1.90 2.10 2.30 2.70
supply_max_A | 73 | /120/ | 1e-3 | Table 29 | transmitter with the high-power amplifier at +22 dBm, 868 to 915 MHz, VDDRF = 3.3 V | +22 dBm, VDDRF = 3.3 V 120
+supply_max_A| 82 | /5.55/ | 1e-3 | Table 37 | Run mode of the CPU1 from Flash, LDO, range 1, 48 MHz | 48 5.55 5.65 5.80 5.95 7.40 11.0 14.0
supply_V     | 69 | 1.8//3.6 | 1 | general operating conditions | VDD operating voltage | VDD Standard operating voltage - 1.8(1) 3.6
rise_time_ns | 118 | //3.3 | 1 | I/O AC characteristics | output rise and fall time, fastest speed setting (11), 30 pF, VDD 2.7 to 3.6 V | C = 30 pF, 2.7 V ≤ VDD ≤ 3.6 V - 3.3
''','The radio adds 4.82 mA receiving LoRa (SMPS on, 8.90 mA with the LDO) and, transmitting, 23.5 mA at +14 dBm with the low-power amplifier or 120 mA at +22 dBm with the high-power one. '+OFF,'Sleep mode as the low end, run mode with the radio off as the nominal value, transmission at +22 dBm and the run mode together as the high end.',
 'An on-chip switching regulator (SMPS) with an external inductor on VLXSMPS can feed VFBSMPS and the radio.',kind='ic')


def avr(name,mpn,match,sheet,revision,rows,says,used,*notes,kind='mcu'):
    R(name,mpn,'Microchip Technology',kind,match,sheet,revision,rows,says+CLOCK,used,notes)


AVR_TYP = 'The sheet prints typical active currents only, with the peripherals disabled, no maximum.'
AVR_USED = 'Active mode at 20 MHz and 5 V as the nominal value, idle mode as the low end; no value of the sheet stands for the busiest state, so none is given. At 3 V and a lower clock the part draws less.'
avr('attiny80x-160x','ATtiny804/806/807/1604/1606/1607','ATtiny(80|160)[467]','mchp-attiny804','DS40002312A','''
supply_A     | 437 | /7.8/ | 1e-3 | Table 31-4 | active, 20 MHz, VDD = 5 V, peripherals disabled | CLK_CPU = 20 MHz (OSC20M) VDD = 5V 7.8 - mA
supply_min_A | 437 | /2.1/ | 1e-3 | Table 31-4 | idle, 20 MHz, VDD = 5 V, peripherals disabled | CLK_CPU = 20 MHz (OSC20M) VDD = 5V 2.1 6.3(1) mA
supply_V     | 435 | 1.8//5.5 | 1 | Table 31-2 | operating supply voltage | VDD Operating supply voltage 1.8(2) 5.5 V
rise_time_ns | 442 | /2.5/ | 1 | I/O pin characteristics, tRISE | output rise time, VDD = 3.0 V, 20 pF | tRISE Rise time VDD = 3.0V, load = 20 pF - 2.5 - ns
''',AVR_TYP+' At 10 MHz: 4.3 mA at 5 V, 2.4 mA at 3 V.',AVR_USED)
avr('attiny321x','ATtiny3216/3217','ATtiny321[67]','mchp-attiny3216','DS40002205A','''
supply_A     | 507 | /10.0/ | 1e-3 | Table 36-4 | active, 20 MHz, VDD = 5 V, peripherals disabled | CLK_CPU = 20 MHz VDD = 5V 10.0 - mA
supply_min_A | 507 | /2.9/ | 1e-3 | Table 36-4 | idle, 20 MHz, VDD = 5 V, peripherals disabled | CLK_CPU = 20 MHz VDD = 5V 2.9 6.3(1) mA
supply_V     | 505 | 1.8//5.5 | 1 | Table 36-2 | operating supply voltage | VDD Operating supply voltage 1.8(2) 5.5 V
rise_time_ns | 512 | /2.5/ | 1 | I/O pin characteristics, tRISE | output rise time, VDD = 3.0 V, 20 pF | tRISE Rise time VDD = 3.0V, load = 20 pF - 2.5 - ns
''',AVR_TYP+' At 10 MHz: 5.3 mA at 5 V, 3.0 mA at 3 V.',AVR_USED)
avr('attiny42x-82x','ATtiny424/426/427/824/826/827','ATtiny[48]2[467]','mchp-attiny826','DS40002311A','''
supply_A     | 475 | /10.2/ | 1e-3 | Table 33-5 | active, 20 MHz, VDD = 5 V, peripherals disabled | CLK_CPU = 20 MHz VDD = 5V - 10.2 - mA
supply_min_A | 475 | /4.3/ | 1e-3 | Table 33-5 | idle, 20 MHz, VDD = 5 V, peripherals disabled | CLK_CPU = 20 MHz VDD = 5V - 4.3 mA
supply_V     | 473 | 1.8//5.5 | 1 | operating conditions | operating supply voltage | VDD Operating supply voltage Industrial 1.8(1,2) 5.5 V
rise_time_ns | 481 | /2.5/ | 1 | I/O pin characteristics, tRISE | output rise time, VDD = 3.0 V, 20 pF | tRISE Rise time VDD = 3.0V, load = 20 pF - 2.5 - ns
''',AVR_TYP+' At 10 MHz: 5.5 mA at 5 V, 3.1 mA at 3 V. The sheet is a preliminary edition.',AVR_USED)
avr('avr128db','AVR128DB28/32/48/64','AVR128DB','mchp-avr128db','DS40002247A','''
supply_A     | 600 | /4.1/ | 1e-3 | Table 39-5 | active, internal oscillator at 24 MHz, VDD = VDDIO2 = 3 V, peripherals disabled | — 4.1 — mA OSCHF = 24 MHz
supply_min_A | 601 | /1.9/ | 1e-3 | Table 39-5, continued | idle, internal oscillator at 24 MHz, VDD = VDDIO2 = 3 V, peripherals disabled | — 1.9 — mA OSCHF = 24 MHz
''',AVR_TYP+' At 4 MHz it is 1.0 mA. The sheet is a preliminary edition.','Active mode at 24 MHz as the nominal value, idle mode as the low end; no value of the sheet stands for the busiest state, so none is given.','Port C has its own supply pin VDDIO2.')
AVRMAX = 'Active mode at the largest printed clock and 5 V: typical as the nominal value, maximum as the high end; idle mode typical as the low end.'
avr('atmega8u2-32u2','ATmega8U2/16U2/32U2','ATmega(8|16|32)U2','mchp-atmega32u2-full','7799D-AVR-11/10','''
supply_A     | 265 | /13.5/ | 1e-3 | DC characteristics, ICC | active, 16 MHz, VCC = 5 V, USB regulator enabled | Active 16 MHz, VCC = 5V 13.5 21 mA
supply_min_A | 265 | /3.2/ | 1e-3 | DC characteristics, ICC | idle, 16 MHz, VCC = 5 V, USB regulator enabled | Idle 16 MHz, VCC = 5V 3.2 4.0 mA
supply_max_A | 265 | //21 | 1e-3 | DC characteristics, ICC | active, 16 MHz, VCC = 5 V, USB regulator enabled, -40 to 85 C | Active 16 MHz, VCC = 5V 13.5 21 mA
''','At 8 MHz and 3 V with the regulator off: 4 mA typical, 6 mA maximum.',AVRMAX,'An on-chip 3.3 V regulator feeds the USB pads; its capacitor (1 uF) is on UCAP.')
avr('attiny2313','ATtiny2313','ATtiny2313([^A]|$)','mchp-attiny2313','2543M-AVR-10/16','''
supply_A     | 178 | //6 | 1e-3 | DC characteristics, ICC | active, 8 MHz, VCC = 5 V, -40 to 85 C | Active 8MHz, VCC = 5V 6 mA
supply_min_A | 178 | /1.6/ | 1e-3 | DC characteristics, ICC | idle, 8 MHz, VCC = 5 V | Idle 8MHz, VCC = 5V 1.6 3 mA
''','The sheet prints the active current as a maximum without a typical value; 2 mA maximum at 4 MHz and 3 V. The part runs up to 20 MHz, where it draws more than the table prints.','The printed maximum at 8 MHz as the high end; idle mode typical as the low end.')


def xmc(name,mpn,match,sheet,revision,rows,clock):
    R(name,mpn,'Infineon Technologies','mcu',match,sheet,revision,rows,'The supply current is the sum over VDD and VDDP at 5 V and does not include loads on the pins; it depends on the clock and the enabled peripherals.'+CLOCK,
      f'Peripherals disabled as the low end, enabled as the nominal value and its maximum as the high end, all at {clock} from Flash.',())


xmc('xmc1100','XMC1100','XMC1100','infineon-xmc1100','V2.1','''
supply_A     | 31 | /8.4/ | 1e-3 | Table 19, IDDPAE | active mode, fMCLK/fPCLK = 32/64 MHz, peripherals enabled, VDDP = 5 V | Active mode current IDDPAE CC – 8.4 11.0 mA 32/64
supply_min_A | 31 | /4.7/ | 1e-3 | Table 19, IDDPAD | active mode, fMCLK/fPCLK = 32/64 MHz, peripherals disabled, VDDP = 5 V | Active mode current IDDPAD CC – 4.7 – mA 32/64
supply_max_A | 31 | //11.0 | 1e-3 | Table 19, IDDPAE | active mode, fMCLK/fPCLK = 32/64 MHz, peripherals enabled, VDDP = 5 V, maximum | Active mode current IDDPAE CC – 8.4 11.0 mA 32/64
supply_V     | 24 | 1.8//5.5 | 1 | operating conditions, VDDP | digital supply voltage | Digital supply voltage1) VDDP SR 1.8 – 5.5 V
clock_max_kHz| 24 | //33.2 | 1e3 | operating conditions, fMCLK | CPU clock | MCLK Frequency fMCLK CC – – 33.2 MHz CPU clock
rise_time_ns | 26 | //12 | 1 | pad AC characteristics, tR | output rise time of a standard pad, 50 pF, 5 V | tR CC – 12 ns 50 pF @ 5 V
''','32 MHz')
xmc('xmc1300','XMC1301/XMC1302','XMC130[012]','infineon-xmc1300','V2.2','''
supply_A     | 40 | /9.2/ | 1e-3 | Table 21, IDDPAE | active mode, fMCLK/fPCLK = 32/64 MHz, peripherals enabled, VDDP = 5 V | Active mode current IDDPAE CC – 9.2 12 mA 32/64
supply_min_A | 40 | /4.8/ | 1e-3 | Table 21, IDDPAD | active mode, fMCLK/fPCLK = 32/64 MHz, peripherals disabled, VDDP = 5 V | Active mode current IDDPAD CC – 4.8 – mA 32/64
supply_max_A | 40 | //12 | 1e-3 | Table 21, IDDPAE | active mode, fMCLK/fPCLK = 32/64 MHz, peripherals enabled, VDDP = 5 V, maximum | Active mode current IDDPAE CC – 9.2 12 mA 32/64
supply_V     | 31 | 1.8//5.5 | 1 | operating conditions, VDDP | digital supply voltage | Digital supply voltage1) VDDP SR 1.8 – 5.5 V
clock_max_kHz| 31 | //33.2 | 1e3 | operating conditions, fMCLK | CPU clock | MCLK Frequency fMCLK CC – – 33.2 MHz CPU clock
rise_time_ns | 33 | //12 | 1 | pad AC characteristics, tR | output rise time of a standard pad, 50 pF, 5 V | tR CC – 12 ns 50 pF @ 5 V
''','32 MHz')
xmc('xmc1400','XMC1401/XMC1402/XMC1403/XMC1404','XMC140[1234]','infineon-xmc1400','V1.7','''
supply_A     | 63 | /14.1/ | 1e-3 | Table 23, IDDPAE | active mode, fMCLK/fPCLK = 48/96 MHz, peripherals enabled, VDDP = 5 V | Active mode current IDDPAE CC – 14.1 20 mA 48/96
supply_min_A | 63 | /6.2/ | 1e-3 | Table 23, IDDPAD | active mode, fMCLK/fPCLK = 48/96 MHz, peripherals disabled, VDDP = 5 V | Active mode current IDDPAD CC – 6.2 – mA 48/96
supply_max_A | 63 | //20 | 1e-3 | Table 23, IDDPAE | active mode, fMCLK/fPCLK = 48/96 MHz, peripherals enabled, VDDP = 5 V, maximum | Active mode current IDDPAE CC – 14.1 20 mA 48/96
supply_V     | 52 | 1.8//5.5 | 1 | operating conditions, VDDP | digital supply voltage | Digital supply voltage1) VDDP SR 1.8 – 5.5 V
rise_time_ns | 54 | //12 | 1 | pad AC characteristics, tR | output rise and fall time of a standard pad, 50 pF, 5 V | tR, tF CC – 12 ns 50 pF @ 5 V
''','48 MHz')


def gd(name,mpn,match,sheet,revision,rows,says):
    R(name,mpn,'GigaDevice Semiconductor','mcu',match,sheet,revision,rows,'The sheet prints typical values only. '+says+CLOCK,'Peripherals disabled as the low end, all enabled as the nominal value, which the supply reaches only with everything switched on; no larger value is printed.',())


gd('gd32f405','GD32F405xx','GD32F405','gd-gd32f405','1.0 Initial Release Oct. 25, 2016','''
supply_A     | 44 | /99.2/ | 1e-3 | Table 12 | run mode from Flash, 168 MHz, all peripherals enabled, VDD = 3.3 V | VDD=VDDA=3.3V, HXTAL=25MHz, System — 99.2 — mA clock=168MHz, All peripherals enabled
supply_min_A | 44 | /60.1/ | 1e-3 | Table 12 | run mode from Flash, 168 MHz, all peripherals disabled, VDD = 3.3 V | — 60.1 — mA Supply current clock =168MHz, All peripherals disabled
supply_max_A | 44 | /99.2/ | 1e-3 | Table 12 | run mode from Flash, 168 MHz, all peripherals enabled, VDD = 3.3 V | VDD=VDDA=3.3V, HXTAL=25MHz, System — 99.2 — mA clock=168MHz, All peripherals enabled
supply_V     | 43 | 2.6/3.3/3.6 | 1 | DC operating conditions | VDD supply voltage | VDD Supply voltage — 2.6 3.3 3.6 V
''','At 108 MHz: 56.3 mA with the peripherals enabled, 35.2 mA disabled.')
gd('gd32f470','GD32F470xx','GD32F470','gd-gd32f470','GD32F470xx Datasheet','''
supply_A     | 74 | /73.5/ | 1e-3 | Table 4-7 | run mode from Flash, 240 MHz, all peripherals enabled, VDD = 3.3 V | System clock = 240 MHz, All peripherals — 73.5 — mA enabled
supply_min_A | 74 | /44.1/ | 1e-3 | Table 4-7 | run mode from Flash, 240 MHz, all peripherals disabled, VDD = 3.3 V | System clock = 240 MHz, All peripherals — 44.1 — mA disabled
supply_max_A | 74 | /73.5/ | 1e-3 | Table 4-7 | run mode from Flash, 240 MHz, all peripherals enabled, VDD = 3.3 V | System clock = 240 MHz, All peripherals — 73.5 — mA enabled
clock_max_kHz| 73 | //240 | 1e3 | DC operating conditions, fHCLK | AHB clock | fHCLK AHB clock frequency — — 240 MHz
''','At 168 MHz: 52.6 mA with the peripherals enabled, 32.0 mA disabled.')


def wch(name,mpn,match,sheet,revision,rows,says,used,*notes,kind='mcu'):
    R(name,mpn,'WCH (Nanjing Qinheng Microelectronics)',kind,match,sheet,revision,rows,says+CLOCK,used,notes)


WCH = 'Peripherals disabled as the low end, all enabled as the nominal value and as the busiest state, at the highest clock; no larger value is printed.'
wch('ch32v203','CH32V203 (except CH32V203RB)','CH32V203[CFGK]','wch-ch32v203','V2.8','''
supply_A     | 41 | /11.8/ | 1e-3 | Table 4-6 | run mode from Flash, external clock, 144 MHz, all peripherals enabled, VDD = 3.3 V | FHCLK = 144MHz 11.8 7.6
supply_min_A | 41 | /7.6/ | 1e-3 | Table 4-6 | run mode from Flash, external clock, 144 MHz, all peripherals disabled, VDD = 3.3 V | FHCLK = 144MHz 11.8 7.6
supply_max_A | 41 | /11.8/ | 1e-3 | Table 4-6 | run mode from Flash, external clock, 144 MHz, all peripherals enabled, VDD = 3.3 V | FHCLK = 144MHz 11.8 7.6
clock_max_kHz| 39 | //144 | 1e3 | general operating conditions, FHCLK | internal HB clock | FHCLK Internal HB clock frequency 144 MHz
''','The sheet prints typical values only; 6.3 mA at 72 MHz with the peripherals enabled.',WCH)
wch('ch32v30x','CH32V303/305/307','CH32V30[357]','wch-ch32v305','V3.9','''
supply_A     | 55 | /22.4/ | 1e-3 | run mode, table 4-6 of the Chinese edition | run mode from Flash, external clock, 144 MHz, all peripherals enabled, VDD = 3.3 V | FHCLK = 144MHz 22.4 12.4
supply_min_A | 55 | /12.4/ | 1e-3 | run mode, table 4-6 of the Chinese edition | run mode from Flash, external clock, 144 MHz, all peripherals disabled, VDD = 3.3 V | FHCLK = 144MHz 22.4 12.4
supply_max_A | 55 | /22.4/ | 1e-3 | run mode, table 4-6 of the Chinese edition | run mode from Flash, external clock, 144 MHz, all peripherals enabled, VDD = 3.3 V | FHCLK = 144MHz 22.4 12.4
rise_time_ns | 62 | //5 | 1 | I/O AC characteristics, tr(IO)out | output rise time, fastest speed setting (11), 30 pF, 2.7 to 3.6 V | CL=30pF，V*=2.7-3.6V 5 ns
''','The sheet prints typical values only; 11.5 mA at 72 MHz with the peripherals enabled. The high-speed USB and Ethernet transceivers have their own lines.',WCH)
wch('ch32x035','CH32X035/CH32X033','CH32X03[35]','wch-ch32x035','V2.2','''
supply_A     | 25 | /4.2/ | 1e-3 | run mode, table 3-6 of the Chinese edition | run mode from Flash, internal oscillator, 48 MHz, all peripherals enabled, VDD = 3.3 V | FHCLK = 48MHz 4.2 3.0
supply_min_A | 25 | /3.0/ | 1e-3 | run mode, table 3-6 of the Chinese edition | run mode from Flash, internal oscillator, 48 MHz, all peripherals disabled, VDD = 3.3 V | FHCLK = 48MHz 4.2 3.0
supply_max_A | 25 | /4.2/ | 1e-3 | run mode, table 3-6 of the Chinese edition | run mode from Flash, internal oscillator, 48 MHz, all peripherals enabled, VDD = 3.3 V | FHCLK = 48MHz 4.2 3.0
rise_time_ns | 27 | //6 | 1 | I/O AC characteristics, tr(IO)out | output rise time of the PA pins, 50 pF, VDD 4.0 to 5.5 V | CL = 50pF，VDD = 4.0～5.5V 6 ns
''','The sheet prints typical values only.',WCH)
wch('ch552','CH552','(?<!QTPY_)CH552','wch-ch552','V1.1','''
supply_A     | 49 | /8/11 | 1e-3 | electrical parameters at 5 V, ICC24M5 | total supply current, Fsys = 24 MHz, VCC = 5 V | ICC24M5 Fsys=24MHz ... 8 11 mA
supply_min_A | 49 | /2/ | 1e-3 | electrical parameters at 5 V, ICC750K5 | total supply current, Fsys = 750 kHz, VCC = 5 V | ICC750K5 Fsys=750KHz ... 2 3 mA
supply_max_A | 49 | //11 | 1e-3 | electrical parameters at 5 V, ICC24M5 | total supply current, Fsys = 24 MHz, VCC = 5 V, maximum | ICC24M5 Fsys=24MHz ... 8 11 mA
supply_V     | 49 | 3.7/5/5.5 | 1 | electrical parameters at 5 V, VCC5 | VCC, with only a capacitor on V33 | 3.7 5 5.5 V
''','At 3.3 V: 3 mA typical, 5 mA maximum at 12 MHz.','The highest clock at 5 V: typical as the nominal value, maximum as the high end; the lowest printed clock as the low end.','An on-chip regulator feeds the USB pads; its capacitor is on V33.')
wch('ch573','CH573','CH573','wch-ch573','V1.12','''
supply_A     | 112 | /6.3/ | 1e-3 | Table 20-2, ICC48 | running from RAM at 48 MHz, no DC-DC converter, radio off, 3.3 V | ICC48 Add 5mA if running in Flash. Fsys=48M 6.3 mA
supply_min_A | 112 | /1.8/ | 1e-3 | Table 20-2, ICC8 | running from RAM at 8 MHz, no DC-DC converter, radio off, 3.3 V | ICC8 Straight-through static supply Fsys=8M 1.8 mA
supply_max_A | 114 | /12.5/ | 1e-3 | module currents, IDD(BLE) | radio transmitting at +3 dBm, no DC-DC converter | +3dBm Direct power 12.5 mA
+supply_max_A| 112 | /6.3/ | 1e-3 | Table 20-2, ICC48 | processor at 48 MHz, no DC-DC converter | ICC48 Add 5mA if running in Flash. Fsys=48M 6.3 mA
+supply_max_A| 112 | /5/ | 1e-3 | Table 20-2, ICC48 | more with the code in Flash | ICC48 Add 5mA if running in Flash.
''','Code from Flash adds 5 mA at 48 MHz. The radio current adds to that of the processor: 11 mA receiving, 10 mA transmitting at 0 dBm, about half with the DC-DC converter.','Processor at 8 MHz as the low end, at 48 MHz as the nominal value, the radio at its largest power together with the processor at 48 MHz and its code in Flash as the high end.','An on-chip DC-DC converter with an external inductor on VSW can feed VDCID.',kind='ic')


avr('attiny841','ATtiny841','ATtiny841','mchp-attiny841','8495H-AVR-05/2014','''
supply_A     | 247 | /4.2/ | 1e-3 | DC characteristics, ICC | active, 8 MHz, VCC = 5 V | Active 8 MHz, VCC = 5V 4.2 6 mA
supply_min_A | 247 | /0.94/ | 1e-3 | DC characteristics, ICC | idle, 8 MHz, VCC = 5 V | Idle 8 MHz, VCC = 5V 0.94 1.5 mA
supply_max_A | 247 | //6 | 1e-3 | DC characteristics, ICC | active, 8 MHz, VCC = 5 V, -40 to 85 C | Active 8 MHz, VCC = 5V 4.2 6 mA
''','The part runs up to 16 MHz, where it draws more than the table prints.',AVRMAX)
avr('attiny441','ATtiny441','ATtiny441','mchp-attiny841','8495H-AVR-05/2014','''
supply_A     | 237 | /4.2/ | 1e-3 | DC characteristics, ICC | active, 8 MHz, VCC = 5 V | Active 8 MHz, VCC = 5V 4.2 6 mA
supply_min_A | 237 | /0.94/ | 1e-3 | DC characteristics, ICC | idle, 8 MHz, VCC = 5 V | Idle 8 MHz, VCC = 5V 0.94 1.5 mA
supply_max_A | 237 | //6 | 1e-3 | DC characteristics, ICC | active, 8 MHz, VCC = 5 V, -40 to 85 C | Active 8 MHz, VCC = 5V 4.2 6 mA
''','The part runs up to 16 MHz, where it draws more than the table prints.',AVRMAX)


def st72(name,mpn,match,sheet,revision,mhz,typ,peak,rest='',says='',*notes):
    """A line whose sheet prints typical and maximum in separate tables: (page, table, printed row, enabled, disabled[, row of the disabled])."""
    st(name,mpn,match,sheet,revision,f'''
supply_A     | {typ[0]} | /{typ[3]}/ | 1e-3 | {typ[1]} | Run mode from Flash, external clock, {mhz} MHz, all peripherals enabled | {typ[2]}
supply_min_A | {typ[0]} | /{typ[4]}/ | 1e-3 | {typ[1]} | Run mode from Flash, external clock, {mhz} MHz, all peripherals disabled | {typ[-1] if len(typ)>5 else typ[2]}
supply_max_A | {peak[0]} | //{peak[3]} | 1e-3 | {peak[1]} | Run mode from Flash, external clock, {mhz} MHz, all peripherals enabled, 85 C | {peak[2]}
{rest}''','The supply current depends on the clock, the enabled peripherals and the temperature.'+(' '+says if says else ''),BOTH,*notes)


AC30 = '{} | //5 | 1 | I/O AC characteristics | output rise time, fastest speed setting (11), 30 pF, VDD 2.7 to 3.6 V | CL = 30 pF, VDD = 2.7 V to 3.6 V {}5(3)'
st72('stm32f105','STM32F105xx/STM32F107xx','STM32F10[57]','st-stm32f105','DocID15274 Rev 7',72,(43,'Table 17','72 MHz 47.3 28.3','47.3','28.3'),(39,'Table 13','72 MHz 68 68.4','68'),
 'supply_V     | 36 | 2//3.6 | 1 | general operating conditions | VDD operating voltage | VDD Standard operating voltage - 2 3.6 V\nclock_max_kHz| 36 | //72 | 1e3 | general operating conditions | core and bus clock fHCLK | fHCLK Internal AHB clock frequency - 0 72\nrise_time_ns | '+AC30.format(61,'- '),'The USB OTG and Ethernet blocks have their own lines in the sheet.')
st72('stm32f100','STM32F100x4/x6/x8/xB','STM32F100[CRV][468B]','st-stm32f100','Doc ID 16455 Rev 7',24,(42,'Table 16','24 MHz 12.8 9.3','12.8','9.3'),(37,'Table 12','24 MHz 15.4 15.7','15.4'),
 'supply_V     | 33 | 2//3.6 | 1 | general operating conditions | VDD operating voltage | VDD Standard operating voltage 2 3.6 V\nclock_max_kHz| 33 | //24 | 1e3 | general operating conditions | core and bus clock fHCLK | fHCLK Internal AHB clock frequency 0 24\nrise_time_ns | '+AC30.format(60,''))
st72('stm32f051','STM32F051x4/x6/x8','STM32F051','st-stm32f051','DocID022265 Rev 5',48,(52,'Table 25','48 MHz 22.0 22.8 22.8 23.8 11.8 12.7 12.7 13.3','22.0','11.8'),(52,'Table 25','48 MHz 22.0 22.8 22.8 23.8 11.8 12.7 12.7 13.3','22.8'),
 'supply_V     | 48 | 2.0//3.6 | 1 | general operating conditions | VDD operating voltage | VDD Standard operating voltage - 2.0 3.6 V\nclock_max_kHz| 48 | //48 | 1e3 | general operating conditions | core and bus clock fHCLK | fHCLK Internal AHB clock frequency - 0 48')
st72('stm32f301','STM32F301x6/x8','STM32F301','st-stm32f301','DocID025146 Rev 3',72,(60,'run mode, table 29 of the Chinese edition','72 MHz 45.7 48.6 50.0 52.0 25.5 27.5 28.1 28.8','45.7','25.5'),(60,'run mode, table 29 of the Chinese edition','72 MHz 45.7 48.6 50.0 52.0 25.5 27.5 28.1 28.8','50.0'))
st72('stm32f72x','STM32F722xx/STM32F723xx','STM32F72[23]','st-stm32f723','DS11853 Rev 7',216,(114,'Table 25','216 155.3 164 175.8 185','155.3','90','216 90 106 120.4 130'),(114,'Table 25','216 155.3 164 175.8 185','175.8'),
 'supply_V     | 107 | 1.7//3.6 | 1 | general operating conditions | VDD operating voltage | VDD Standard operating voltage - 1.7 - 3.6\nrise_time_ns | 153 | //4 | 1 | I/O AC characteristics | output rise and fall time, fastest speed setting (11), 30 pF, VDD 2.7 V or more | CL = 30 pF, VDD ≥ 2.7 V - - 4',
 'The STM32F723 has an on-chip high-speed USB transceiver with its own supply current.','The internal regulator of the core supply has its capacitors on the VCAP_1 and VCAP_2 pins.')
st('stm32l412','STM32L412xx/STM32L422xx','STM32L4[12]2','st-stm32l412','DS12469 Rev 7','''
supply_A     | 85 | /7.30/ | 1e-3 | Table 25 | Run mode from Flash, ART accelerator on, range 1, 80 MHz, all peripherals disabled | 80 MHz 7.30 7.35 7.40 7.55 7.70 7.75 7.80 7.80 7.90 8.10
supply_min_A | 96 | /1.65/ | 1e-3 | Table 40 | Sleep mode, Flash on, range 1, 80 MHz, all peripherals disabled | 80 MHz 1.65 1.70 1.75 1.85 2.00 1.80 1.80 1.85 1.95 2.25
supply_max_A | 85 | //7.80 | 1e-3 | Table 25 | Run mode from Flash, ART accelerator on, range 1, 80 MHz, all peripherals disabled, 85 C | 80 MHz 7.30 7.35 7.40 7.55 7.70 7.75 7.80 7.80 7.90 8.10
clock_max_kHz| 78 | //80 | 1e3 | general operating conditions | core and bus clock fHCLK | fHCLK Internal AHB clock frequency - 0 80
''','The supply current depends on the clock, the voltage range, the enabled peripherals and the temperature; versions with an external SMPS supply for VDD12 draw 2.62 mA typical at 80 MHz. '+OFF,SLEEP)
avr('attiny4-10','ATtiny4/ATtiny5/ATtiny9/ATtiny10','ATtiny(10|[459])(-|[TM ])','mchp-attiny10','Atmel-8127H','''
supply_A     | 160 | /2.7/ | 1e-3 | DC characteristics, ICC | active, 8 MHz, VCC = 5 V | Active 8MHz, VCC = 5V 2.7 4 mA
supply_min_A | 160 | /0.6/ | 1e-3 | DC characteristics, ICC | idle, 8 MHz, VCC = 5 V | Idle 8MHz, VCC = 5V 0.6 1.5 mA
supply_max_A | 160 | //4 | 1e-3 | DC characteristics, ICC | active, 8 MHz, VCC = 5 V, maximum | Active 8MHz, VCC = 5V 2.7 4 mA
''','At 4 MHz and 3 V: 0.8 mA typical. The part runs up to 12 MHz, where it draws more than the table prints.',AVRMAX)
PIC_USED = 'The highest clock: typical as the nominal value, maximum as the high end; a {} as the low end.'
PIC = 'The enabled peripherals add their own currents, listed in the table of the power-down currents.'
avr('pic16f182x','PIC16F1825/PIC16F1829','PIC16F182[59]','mchp-pic16f1825','DS41440B','''
supply_A     | 355 | /2.8/ | 1e-3 | supply current table, D019 | 32 MHz from the internal oscillator with PLL, VDD = 3.0 V | D019 — 2.8 3.8 mA 3.0 FOSC = 32 MHz
supply_min_A | 355 | /1.49/ | 1e-3 | supply current table, D018 | 16 MHz from the internal oscillator, VDD = 3.0 V | — 1.49 1.9 mA 3.0
supply_max_A | 355 | //4.5 | 1e-3 | supply current table, D019 | 32 MHz from the internal oscillator with PLL, VDD = 5.0 V | 3.0 FOSC = 32 MHz — 3.0 mA 5.0 HFINTOSC mode (Note 3) 4.5
''','The sheet is a preliminary edition (2011). '+PIC,PIC_USED.format('16 MHz clock'))
avr('pic16f1847','PIC16F1847','PIC16F1847','mchp-pic16f1847','DS40001453F','''
supply_A     | 333 | /3.50/ | 1e-3 | supply current table, D019 | 32 MHz from the internal oscillator with PLL, VDD = 3.0 V | D019 — 3.50 3.70 mA 3.0 FOSC = 32 MHz
supply_min_A | 332 | /2.20/ | 1e-3 | supply current table, D018 | 16 MHz from the internal oscillator, VDD = 3.0 V | — 2.20 mA 3.0 HFINTOSC
supply_max_A | 333 | //4.30 | 1e-3 | supply current table, D019 | 32 MHz from the internal oscillator with PLL, VDD = 5.0 V | — 4.20 mA 5.0 HFINTOSC (Note 3) 4.30
''',PIC,PIC_USED.format('16 MHz clock'))
avr('pic16f1832x','PIC16F18326/PIC16F18346','PIC16F183[24]6','mchp-pic16f18326','DS40001839B','''
supply_A     | 415 | /2.3/ | 1e-3 | supply current table 35-2, D102 | 32 MHz from the internal oscillator with PLL, VDD = 3.0 V | D102 IDDHFOPLL HFINTOSC = 32 MHz — 2.3 2.9 mA 3.0V
supply_min_A | 415 | /816/ | 1e-6 | supply current table 35-2, D104 | idle mode, 16 MHz from the internal oscillator, VDD = 3.0 V | D104 IDDIDLE IDLE Mode, HFINTOSC = 16 MHz — 816 1284 uA 3.0V
supply_max_A | 415 | //2.9 | 1e-3 | supply current table 35-2, D102 | 32 MHz from the internal oscillator with PLL, VDD = 3.0 V | D102 IDDHFOPLL HFINTOSC = 32 MHz — 2.3 2.9 mA 3.0V
''','The sheet is a preliminary edition. '+PIC,PIC_USED.format('16 MHz idle mode'))
for name,mpn,match in ('atsamd5x','ATSAMD51','(AT)?SAMD51(?![0-9])'),('atsame5x','ATSAME51/ATSAME53/ATSAME54','ATSAME5[134]'):
    avr(name,mpn,match,'mchp-atsamd51','DS60001507G','''
supply_A     | 1791 | /137/ | 120*1e-6 | Table 54-7 | active, CoreMark from Flash, 120 MHz, LDO regulator, VDD = 3.3 V; 137 uA/MHz x 120 MHz | FDPLL 120 MHz 3.3V 137 164
supply_min_A | 1791 | /23/ | 120*1e-6 | Table 54-7 | idle, 120 MHz, LDO regulator, VDD = 3.3 V; 23 uA/MHz x 120 MHz | FDPLL 120 MHz 3.3V 23 48
supply_max_A | 1791 | //164 | 120*1e-6 | Table 54-7 | active, CoreMark from Flash, 120 MHz, LDO regulator, VDD = 3.3 V, 85 C; 164 uA/MHz x 120 MHz | FDPLL 120 MHz 3.3V 137 164
''','The table is in uA/MHz. With the on-chip buck converter it is 65 uA/MHz typical, 7.8 mA at 120 MHz. The enabled peripherals add to it.','Idle as the low end, active typical as the nominal value, the 85 C maximum as the high end, at 120 MHz with the LDO regulator.',
 'The core supply on VDDCORE comes from the internal LDO or from the on-chip buck converter with an external inductor on VSW.')
R('mimxrt106x','MIMXRT1061/MIMXRT1062','NXP Semiconductors','mcu','MIMXRT106[12]','nxp-imxrt1060-pjrc','Rev. 0.1, 04/2019','''
supply_A     | 25 | //100 | 1e-3 | maximum supply currents | DCDC_IN, greatest power of the chip at 95 C | DCDC_IN Max power for FF chip at 95 oC 100 mA
supply_min_A | 26 | /4.04/ | 1e-3 | low power mode supply currents | DCDC_IN at 3.3 V, system idle | DCDC_IN (3.3 V) 4.04 mA
''','The sheet is an early edition (Rev. 0.1, April 2019); later ones may print other values. '+RT.format(50),'The DCDC_IN maximum as the high end; system idle as the low end. The maximum is not of running code, so no nominal value is given.',('The core supply is made by the on-chip DC-DC converter with an external inductor on DCDC_LX.',))
R('raspberrypi-pico-2','Raspberry Pi Pico 2','Raspberry Pi','module','(?i)Pico[-_ ]?2(?![0-9W]|[-_ ]W| /)','rpi-pico-2','Raspberry Pi Pico 2 Datasheet','''
supply_A     | 14 | /12740/ | 1e-6 | Table 2 | VBUS at 5 V, Hello_usb example, nothing connected to the pins | Hello_usb 12740 63.7
supply_min_A | 14 | /5470/ | 1e-6 | Table 2 | VBUS at 5 V, USB boot mode, idle | USB Boot mode - idle 5470 27.4
supply_max_A | 14 | /14260/ | 1e-6 | Table 2 | VBUS at 5 V, peak during the boot in USB boot mode | USB Boot mode - peak during boot 14260 71.3
''','The sheet prints typical values, no guaranteed maximum; they are of the 5 V supply of the bare module. What the module feeds from its 3.3 V pin (up to 300 mA) adds to them.','USB boot mode idle as the low end, a running USB example as the nominal value, the peak of the boot as the high end.',
 ('An on-board switching converter makes 3.3 V from VSYS (1.8 to 5.5 V).',))
WDC = 'The sheet prints maxima only, per MHz of the PHI2 clock, with the bus loaded by the tester. The current is proportional to the clock: a board that runs the processor at 1 MHz draws a fourteenth.'
for name,mpn,match,sheet,rev,page,ma,proof in (
 ('w65c02s','W65C02S','W?65C02','wdc-w65c02s','April 8, 2022',24,'1.5','Supply Current (with Tester Loading) - 1.5 - 1.0'),
 ('w65c816s','W65C816S','W?65C816','wdc-w65c816s','March 13, 2024',25,'2.0','Supply Current (no load) - 2.0 1.5 1.5 1.0 0.75 mA/')):
    R(name,mpn,'Western Design Center','mcu',match,sheet,rev,f'''
supply_A     | {page} | //{ma} | 14*1e-3 | DC characteristics, Idd | running at 14 MHz, VDD = 5 V; {ma} mA/MHz x 14 MHz | {proof}
''',WDC if name=='w65c02s' else WDC.replace(', with the bus loaded by the tester',', without load'),'The printed maximum per MHz at the highest clock, 14 MHz, as the high end.',
      (f'A text without the W ({mpn[1:-1]}) is taken as this part, the one of the name still made; those of other makers have their own sheets.',))
R('xc9572xl','XC9572XL','AMD (Xilinx)','ic','XC9572XL','amd-xc9572xl','DS057 (v2.0) April 3, 2007','''
supply_A     | 3 | /20/ | 1e-3 | DC characteristics, ICC | operating supply current, low power mode, 1 MHz, no load | ICC Operating supply current VIN = GND, No load; f = 1.0 MHz 20 (Typical) mA
supply_V     | 3 | 3.0//3.6 | 1 | recommended operating conditions | VCCINT, supply of the internal logic | VCCINT Supply voltage for internal logic Commercial TA = 0oC to 70oC 3.0 3.6 V
''','The printed current is at 1 MHz, far below the clock of most boards. The formula on page 1 adds 0.04 x toggling share x macrocells mA per MHz: with all 72 in use and its 12 % toggling 0.35 mA per MHz. The sheet prints no maximum.'+CLOCK,'The printed operating current as the nominal value.')


# Classic AVR: one row of the DC characteristics each for active and idle.
for name,mpn,match,sheet,rev,page,mhz,active,idle,extra in (
 ('attiny24-84','ATtiny24/44/84 (not the A types)','ATtiny[248]4([^0-9A]|AT|$)','mchp-attiny84a-kiel','8006K-AVR-10/10',175,'8MHz',('5','9'),('1.5','3.5'),'The sheet is of the ATtiny24/44/84; the A types have their own sheet with other values.'),
 ('attiny25-45','ATtiny25/45','ATtiny[24]5([^0-9]|$)','mchp-attiny85','2586Q-AVR-08/2013',162,'8 MHz',('5','8'),('1.2','2'),''),
 ('atmega8a','ATmega8A','ATmega8A','mchp-atmega8a-full','8159E-AVR-02/2013',226,'8MHz',('6','15'),('2.2','7'),'The part runs up to 16 MHz, where it draws more than the table prints.'),
 ('atmega48a-88a-168a','ATmega168A','ATmega168A','mchp-ds40002061b','DS40002061B',310,'8MHz',('4.2','12'),('0.9','5.5'),''),
 ('atmega168pa','ATmega168PA','ATmega168PA','mchp-ds40002061b','DS40002061B',311,'8MHz',('4.2','9'),('0.9','2.7'),''),
 ('atmega88a','ATmega88A','ATmega88A','mchp-ds40002061b','DS40002061B',309,'8MHz',('4.1','12'),('0.8','5.5'),''),
 ('atmega88pa','ATmega88PA','ATmega88PA','mchp-ds40002061b','DS40002061B',310,'8MHz',('4.1','9'),('0.8','2.7'),''),
 ('atmega48a','ATmega48A','ATmega48A','mchp-ds40002061b','DS40002061B',308,'8MHz',('4.0','12'),('0.9','5.5'),''),
 ('atmega48pa','ATmega48PA','ATmega48PA','mchp-ds40002061b','DS40002061B',309,'8MHz',('4.0','9'),('0.9','2.7'),'')):
    avr(name if name!='atmega48a-88a-168a' else 'atmega168a',mpn,match,sheet,rev,f'''
supply_A     | {page} | /{active[0]}/ | 1e-3 | DC characteristics, ICC | active, 8 MHz, VCC = 5 V | Active {mhz}, VCC = 5V {' '.join(active)}
supply_min_A | {page} | /{idle[0]}/ | 1e-3 | DC characteristics, ICC | idle, 8 MHz, VCC = 5 V | Idle {mhz}, VCC = 5V {' '.join(idle)}
supply_max_A | {page} | //{active[1]} | 1e-3 | DC characteristics, ICC | active, 8 MHz, VCC = 5 V, maximum | Active {mhz}, VCC = 5V {' '.join(active)}
''',extra or 'The part runs up to 20 MHz, where it draws more than the table prints.',AVRMAX)
avr('attiny13a','ATtiny13A','ATtiny13A','mchp-attiny13a-rs','8126F-Appendix B-AVR-05/12','''
supply_A     | 3 | /3.6/ | 1e-3 | Table 1-1, ICC | active, 8 MHz, VCC = 5 V | f = 8MHz, VCC = 5V 3.6 6 mA
supply_min_A | 3 | /0.7/ | 1e-3 | Table 1-1, ICC | idle, 8 MHz, VCC = 5 V | f = 8MHz, VCC = 5V 0.7 3 mA
supply_max_A | 3 | //6 | 1e-3 | Table 1-1, ICC | active, 8 MHz, VCC = 5 V, up to 125 C | f = 8MHz, VCC = 5V 3.6 6 mA
''','The values are of the sheet\'s appendix for parts specified up to 125 C; it does not print those of the 85 C parts. The part runs up to 20 MHz, where it draws more than the table prints.',AVRMAX)
avr('atmega640-1281','ATmega640/1280/1281/2561','ATmega(640|128[01]|2561)','mchp-ds40002211a','DS40002211A','''
supply_A     | 356 | /10/ | 1e-3 | DC characteristics, ICC | active, 8 MHz, VCC = 5 V | Active 8MHz, VCC = 5V 10 14
supply_min_A | 356 | /2.7/ | 1e-3 | DC characteristics, ICC | idle, 8 MHz, VCC = 5 V | Idle 8MHz, VCC = 5V 2.7 4
supply_max_A | 356 | //14 | 1e-3 | DC characteristics, ICC | active, 8 MHz, VCC = 5 V, -40 to 85 C | Active 8MHz, VCC = 5V 10 14
''','The parts run up to 16 MHz, where they draw more than the table prints.',AVRMAX)
avr('atmega16u4','ATmega16U4','ATmega16U4','mchp-7766j','Atmel-7766J-USB-ATmega16U4/32U4-Datasheet_04/2016','''
supply_A     | 384 | /10/ | 1e-3 | Table 29-1, ICC | active, 8 MHz, VCC = 5 V | Active 8MHz, VCC = 5V 10 15
supply_min_A | 384 | //6 | 1e-3 | Table 29-1, ICC | idle, 8 MHz, VCC = 5 V, -40 to 85 C | Idle 8MHz, VCC = 5V 6 (ATmega16U4/ATmega32U4)
supply_max_A | 384 | //27 | 1e-3 | Table 29-1, ICC | active, 16 MHz, VCC = 5 V, -40 to 85 C | Active 16MHz, VCC = 5V Power Supply Current(6) 27 mA
''','','Active at 8 MHz as the nominal value, the maximum at 16 MHz as the high end, idle at 8 MHz for the low end.','An on-chip 3.3 V regulator feeds the USB pads; its capacitor (1 uF) is on UCAP.')
avr('at90usb64x-128x','AT90USB646/647/1286/1287','AT90USB(64|128)','mchp-at90usb1286b','7593K-AVR-11/09','''
supply_A     | 399 | /19/ | 1e-3 | DC characteristics, ICC | active, 16 MHz, VCC = 5 V | Active 16MHz, VCC = 5V 19 30 mA
supply_min_A | 399 | /5/ | 1e-3 | DC characteristics, ICC | active, 8 MHz, VCC = 3 V | Active 8MHz, VCC = 3V 5 10 mA
supply_max_A | 399 | //30 | 1e-3 | DC characteristics, ICC | active, 16 MHz, VCC = 5 V, -40 to 85 C | Active 16MHz, VCC = 5V 19 30 mA
''','','Active at 16 MHz and 5 V: typical as the nominal value, maximum as the high end; active at 8 MHz and 3 V as the low end.','An on-chip 3.3 V regulator feeds the USB pads; its capacitor is on UCAP.')


def ti(name,mpn,match,sheet,revision,rows,says,used,*notes,kind='mcu'):
    R(name,mpn,'Texas Instruments',kind,match,sheet,revision,rows,says+CLOCK,used,notes)


ti('tm4c123g','TM4C123GH6PM','(?<!EK-)TM4C123G','ti-tm4c123gh6pm','June 12, 2014','''
supply_A     | 1399 | /45.1/ | 1e-3 | Table 24-41, IDD_RUN | run mode from Flash, 80 MHz, all peripherals on, VDD = 3.3 V, 25 C | 45.0 45.1 45.7 46.1 54.9 58.7
supply_min_A | 1399 | /24.7/ | 1e-3 | Table 24-41, IDD_RUN | run mode from Flash, 80 MHz, all peripherals off, VDD = 3.3 V, 25 C | 24.5 24.7 25.2 25.5 31.3 35.0
supply_max_A | 1399 | //54.9 | 1e-3 | Table 24-41, IDD_RUN | run mode from Flash, 80 MHz, all peripherals on, VDD = 3.3 V, 85 C | 45.0 45.1 45.7 46.1 54.9 58.7
''','The supply current depends on the clock, the enabled peripherals and the temperature.','Peripherals off as the low end, on as the nominal value, the 85 C maximum with them on as the high end, all at 80 MHz.','An on-chip regulator makes the 1.2 V core supply; its capacitors are on the VDDC pins.')
ti('msp432e4x1y','MSP432E401Y/MSP432E411Y','MSP432E4[01]1','ti-msp432e401y','SLASEN5','''
supply_A     | 38 | /76.0/ | 1e-3 | supply current table, IDD_RUN | run mode from Flash, 120 MHz, all peripherals on but the Ethernet MAC and PHY, VDD = 3.3 V, 25 C | 120 MHz 68.1 76.0 77.6 78.6 96.6 106.0
supply_min_A | 38 | /39.1/ | 1e-3 | supply current table, IDD_RUN | run mode from Flash, 120 MHz, all peripherals off, VDD = 3.3 V, 25 C | 120 MHz 35.2 39.1 40.4 41.5 55.8 65.3
supply_max_A | 38 | //129.9 | 1e-3 | supply current table, IDD_RUN | run mode from Flash, 120 MHz, all peripherals on with the Ethernet MAC and PHY, VDD = 3.3 V, 85 C | 120 MHz 96.4 105.3 107.2 108.7 129.9 140.0
''','The supply current depends on the clock, the enabled peripherals and the temperature.','Peripherals off as the low end, all but Ethernet on as the nominal value, the 85 C maximum with Ethernet as the high end, all at 120 MHz.')
ti('msp430f552x','MSP430F5513 to F5529','MSP430F55[12][1-9]','ti-msp430f5529','SLAS590P','''
supply_A     | 24 | /10.1/ | 1e-3 | section 8.4, IAM,Flash | active mode from Flash, 25 MHz, core voltage step 3, VCC = 3 V, USB off | 3 0.46 3.10 4.6 7.6 10.1 11.0
supply_min_A | 24 | /2.32/ | 1e-3 | section 8.4, IAM,Flash | active mode from Flash, 8 MHz, core voltage step 0, VCC = 3 V, USB off | 0 0.36 0.47 2.32 2.60
supply_max_A | 24 | //11.0 | 1e-3 | section 8.4, IAM,Flash | active mode from Flash, 25 MHz, core voltage step 3, VCC = 3 V, USB off, maximum | 3 0.46 3.10 4.6 7.6 10.1 11.0
''','The USB transceiver has its own supply current.','Active at 8 MHz as the low end, at 25 MHz as the nominal value and its maximum as the high end.')
ti('msp430f5500-f5510','MSP430F5500 to F5510','MSP430F55(0[0-9]|10)','ti-msp430f5510','SLAS645L','''
supply_A     | 21 | /6.0/ | 1e-3 | section 5.4, IAM,Flash | active mode from Flash, 25 MHz, core voltage step 3, VCC = 3 V, USB off | 3 0.32 2.09 3.10 5.13 6.0 6.5
supply_min_A | 21 | /1.55/ | 1e-3 | section 5.4, IAM,Flash | active mode from Flash, 8 MHz, core voltage step 0, VCC = 3 V, USB off | 0 0.25 0.27 1.55 1.68
supply_max_A | 21 | //6.5 | 1e-3 | section 5.4, IAM,Flash | active mode from Flash, 25 MHz, core voltage step 3, VCC = 3 V, USB off, maximum | 3 0.32 2.09 3.10 5.13 6.0 6.5
''','The USB transceiver has its own supply current.','Active at 8 MHz as the low end, at 25 MHz as the nominal value and its maximum as the high end.')
ti('msp430g2x13-g2x53','MSP430G2x13/MSP430G2x53','MSP430G2[1-5][15]3','ti-msp430g2553','SLAS735J','''
supply_A     | 22 | /330/420 | 1e-6 | active mode supply current, IAM,1MHz | active mode from Flash, 1 MHz, VCC = 3 V | 3V 330 420
supply_max_A | 22 | //420 | 1e-6 | active mode supply current, IAM,1MHz | active mode from Flash, 1 MHz, VCC = 3 V | 3V 330 420
''','The table prints the current at 1 MHz only; the parts run up to 16 MHz, where a curve on the same page shows several mA. The high end is therefore below the current of a board that runs faster than about 3 MHz.','The printed value at 1 MHz as the nominal value; the high end is taken from it.')
ti('msp430i20xx','MSP430I2020/2021/2030/2031/2040/2041','MSP430I20[234][01]','ti-msp430i2020','SLAS887C','''
supply_A     | 14 | /4.5/ | 1e-3 | section 8.4, IAM,16.384MHz | active mode from Flash, 16.384 MHz, VCC = 3 V | 16.384MHz ... 4.5 mA
supply_min_A | 14 | /1.6/ | 1e-3 | section 8.4, IAM,1.024MHz | active mode from Flash, 1.024 MHz, VCC = 3 V | 1.024MHz ... 1.6 mA
''','The sheet prints typical values only.','Active at 1.024 MHz as the low end, at 16.384 MHz as the nominal value; no value of the sheet stands for the busiest state, so none is given.')
ti('msp430fr2433','MSP430FR2433','MSP430FR2433','ti-msp430fr2433','SLASE59F','''
supply_A     | 17 | /3047/ | 1e-6 | section 5.4, IAM,FRAM(0%) | active mode from FRAM, no cache hits, 16 MHz, VCC = 3 V, 25 C | 504 2772 3047 3480
supply_min_A | 17 | /203/ | 1e-6 | section 5.4, IAM,FRAM(100%) | active mode from FRAM, all cache hits, 1 MHz, VCC = 3 V, 25 C | 203 625 1000 1215
supply_max_A | 17 | //3480 | 1e-6 | section 5.4, IAM,FRAM(0%) | active mode from FRAM, no cache hits, 16 MHz, VCC = 3 V, 25 C, maximum | 504 2772 3047 3480
''','','Active at 1 MHz with all cache hits as the low end, at 16 MHz without cache hits as the nominal value and its maximum as the high end.')
ti('msp430fr59x9','MSP430FR5947 to FR5969','MSP430FR59[456][789]','ti-msp430fr5969','SLAS704G','''
supply_A     | 18 | /1845/ | 1e-6 | section 5.4, IAM,FRAM_UNI | active mode from FRAM with unified memory, 16 MHz, VCC = 3 V | 210 640 1220 1475 1845
supply_min_A | 18 | /210/ | 1e-6 | section 5.4, IAM,FRAM_UNI | active mode from FRAM with unified memory, 1 MHz, VCC = 3 V | 210 640 1220 1475 1845
supply_max_A | 18 | /2650/ | 1e-6 | section 5.4, IAM,FRAM(0%) | active mode from FRAM, no cache hits, 16 MHz, VCC = 3 V | 370 1280 2510 2080 2650
''','','Active at 1 MHz as the low end, at 16 MHz as the nominal value, at 16 MHz without cache hits as the high end.')
ti('mspm0g351x','MSPM0G3518/MSPM0G3519','MSPM0G351[89]','ti-mspm0g3518','SLASFA2C','''
supply_A     | 57 | /9.8/ | 1e-3 | section 7.5.1, IDDRUN | run mode, CoreMark from Flash, 80 MHz, all peripherals disabled, VDD = 3.3 V, 25 C | 80MHz 9.7 9.8 10.1 10.4 11.2
supply_min_A | 57 | /3009/ | 1e-6 | section 7.5.1, IDDSLEEP | sleep mode, 80 MHz, all peripherals disabled, VDD = 3.3 V, 25 C | 80MHz 2926 3570 3009 3806 3303 4553
''','CoreMark has typical values only. A while(1) loop from Flash, a lighter load, has maxima too: 71 uA/MHz at 25 C and 80 uA/MHz at 85 C, 6.4 mA at 80 MHz. All with the peripherals disabled; each enabled one adds to it.','Sleep mode as the low end, CoreMark from Flash as the nominal value; no value of the sheet stands for the busiest state, so none is given.')
ti('cc1352p','CC1352P1F3','CC1352P1F3','ti-cc1352p','SWRS192F','''
supply_A     | 14 | /6.9/ | 1e-3 | section 8.6 | radio receiving at 2.44 GHz, VDDS = 3.0 V, DC-DC converter on | VDDS = 3.0 V 6.9 mA
supply_min_A | 13 | /2.89/ | 1e-3 | section 8.5 | processor active, CoreMark at 48 MHz, radio off | Active 2.89 mA
supply_max_A | 14 | /85/ | 1e-3 | section 8.6 | transmitting at +20 dBm with the high-power amplifier, 2440 MHz, VDDS = 3.0 V | 85 mA High-power PA(1) 2440 MHz (BLE), VDDS = 3.0 V
''','Transmitting takes 24.9 mA at +14 dBm at 868 MHz with the sub-1 GHz amplifier.','Processor alone as the low end, receiver on as the nominal value, transmission at +20 dBm as the high end.','An on-chip DC-DC converter with an external inductor on DCDC_SW makes VDDR.',kind='ic')
ti('cc2652r','CC2652R1F','CC2652R1F','ti-cc2652r','SWRS207J','''
supply_A     | 11 | /6.9/ | 1e-3 | section 8.6 | radio receiving at 2440 MHz, DC-DC converter on | Radio receive current 2440 MHz 6.9 mA
supply_min_A | 10 | /3.39/ | 1e-3 | section 8.5 | processor active, CoreMark at 48 MHz, radio off | Active 3.39 mA
supply_max_A | 11 | /9.2/ | 1e-3 | section 8.6 | transmitting at +5 dBm, 2440 MHz | +5 dBm output power setting 9.2 mA
''','','Processor alone as the low end, receiver on as the nominal value, transmission at +5 dBm as the high end.','An on-chip DC-DC converter with an external inductor on DCDC_SW makes VDDR.',kind='ic')
ti('cc2510fx','CC2510F8/F16/F32','CC2510(F|[^0-9]|$)','ti-cc2510','SWRS055G','''
supply_A     | 10 | /22.9/ | 1e-3 | general characteristics, current consumption | active, radio receiving 250 kBaud at the sensitivity limit, system clock 26 MHz | 22.9 mA 250 kBaud, input at sensitivity limit, system clock running at 26 MHz.
supply_min_A | 10 | /4.8/ | 1e-3 | general characteristics, current consumption | active, radio off, system clock 26 MHz | 4.8 mA System clock running at 26 MHz.
supply_max_A | 11 | /26/ | 1e-3 | general characteristics, current consumption | active, transmitting at 0 dBm, system clock 26 MHz | 26 mA 0 dBm output power
''','','Processor alone as the low end, receiver on as the nominal value, transmission at 0 dBm as the high end.',kind='ic')
R('ra4m1','R7FA4M1AB','Renesas','mcu','R7FA4M1A','renesas-ra4m1','Rev.1.10','''
supply_A     | 44 | /18.5/ | 1e-3 | operating and standby current table, ICC | high-speed mode, code from Flash, 48 MHz, all peripheral clocks enabled | ICLK = 48 MHz 18.5 -
supply_min_A | 44 | /8.3/ | 1e-3 | operating and standby current table, ICC | high-speed mode, while (1) from Flash, 48 MHz, all peripheral clocks disabled | ICLK = 48 MHz ICC 8.3 -
supply_max_A | 44 | //50.0 | 1e-3 | operating and standby current table, ICC | high-speed mode, code from SRAM, 48 MHz, all peripheral clocks enabled, maximum | ICLK = 48 MHz - 50.0
''','CoreMark from Flash with the peripheral clocks off draws 16.4 mA.'+CLOCK,'Peripheral clocks off as the low end, on as the nominal value, the printed maximum as the high end, all at 48 MHz.',('An on-chip regulator makes the core supply; its capacitor is on VCL.',))
R('gal22v10','GAL22V10','Lattice Semiconductor','ic','GAL22V10','lattice-gal22v10','GAL22V10','''
supply_A     | 6 | /75/ | 1e-3 | DC characteristics, ICC | operating, 15 MHz toggle, outputs open, grades L-15 and L-25 | L-15/-25 — 75 90 mA
supply_min_A | 6 | /45/ | 1e-3 | DC characteristics, ICC | operating, 15 MHz toggle, outputs open, quarter-power grades Q | Q-10/-15/-25 — 45 55 mA
supply_max_A | 6 | //140 | 1e-3 | DC characteristics, ICC | operating, 15 MHz toggle, outputs open, grades L-4, L-5 and L-7 | L-4/-5/-7 — 90 140 mA
''','The current depends on the speed and power grade, which board texts seldom carry; the values are of commercial parts, and industrial L grades are listed up to 160 mA.','The slow L grades as the nominal value, the typical value of the quarter-power grades as the low end, the maximum of the fastest grades as the high end.')
R('ebyte-e73-2g4m08s1c','E73-2G4M08S1C','Ebyte','module','E73-2G4M08S1C','ebyte-e73+nordic-nrf52840','E73-2G4M08S1C User Manual+4413_417 v1.11','''
supply_A     | 5 | /7.71/ | 1e-3 | section 2.2 | receiver on, 1 Mbps, DC-DC converter on, 3 V | (DC/DC, 3 V) 1 - 7.71 - mA
supply_max_A | 5 | /17.05/ | 1e-3 | section 2.2 | transmitting at +8 dBm, DC-DC converter on, 3 V | (DC/DC, 3 V) PRF = - 17.05 -
+supply_max_A| 2:78 | /3.3/ | 1e-3 | section 5.2.1.3, ICPU0 | processor of the nRF52840 running CoreMark from Flash at 64 MHz, DC-DC converter on | ICPU0 CPU running CoreMark @64 MHz from flash, Clock = HFXO, Regulator = DC/ 3.3 mA
supply_V     | 4 | 1.7/3.3/5.5 | 1 | section 2.2 | operating voltage | 1.7 3.3 5.5 ≥3.3 V
''','The manual gives the radio alone; the current of the processor is from the sheet of the nRF52840 inside. The manual prints typical values only.','Receiver on as the nominal value, transmission at +8 dBm and the running processor together as the high end.',('The module holds an nRF52840 with its crystal and antenna.',))


avr('atsamd10-d11','ATSAMD10/ATSAMD11','(AT)?SAMD1[01][CD]','mchp-atsamd11','Atmel-42363H-SAM-D11-Datasheet_09/2016','''
supply_A     | 864 | /3.95/ | 1e-3 | Table 35-7 | active, CoreMark from Flash, 48 MHz, VDD = 3.3 V, 25 C, most peripheral clocks off | 25°C 3.3V 3.95 4.04 CPU running a CoreMark algorithm
supply_min_A | 864 | /1.28/ | 1e-3 | Table 35-7 | sleep mode IDLE1, 48 MHz, VDD = 3.3 V, 25 C | 25°C 3.3V 1.28 1.36 IDLE1
supply_max_A | 864 | //4.07 | 1e-3 | Table 35-7 | active, CoreMark from Flash, 48 MHz, VDD = 3.3 V, 85 C, most peripheral clocks off | 85°C 3.3V 3.98 4.07
''','The table is of the SAM D11 with nearly all peripheral clocks stopped; each one that runs adds to it. The D10 has the same core and Flash.','IDLE1 as the low end, CoreMark typical as the nominal value and its 85 C maximum as the high end, at 48 MHz.','An on-chip regulator makes the core supply; the parts without a VDDCORE pin need no capacitor for it.')
avr('atsamd20','ATSAMD20','(AT)?SAMD20[EGJ]','mchp-atsamd20','DS60001504B','''
supply_A     | 605 | /5.72/ | 1e-3 | Table 32-8, device variant A | active, CoreMark from Flash, 48 MHz, VDD = 3.3 V, 25 C, most peripheral clocks off | 25°C 5.22 5.72 6.16
supply_min_A | 605 | /1.35/ | 1e-3 | Table 32-8, device variant A | sleep mode IDLE0, 48 MHz, 25 C | IDLE0 25°C 1.24 1.35 1.45 mA
supply_max_A | 605 | //6.37 | 1e-3 | Table 32-8, device variant A | active, CoreMark from Flash, 48 MHz, VDD = 3.3 V, 85 C, most peripheral clocks off | 85°C 5.36 5.89 6.37
''','The table is taken with nearly all peripheral clocks stopped; each one that runs adds to it.','IDLE0 as the low end, CoreMark typical as the nominal value and its 85 C maximum as the high end, at 48 MHz.','An on-chip regulator makes the core supply; its capacitor is on VDDCORE.')
avr('atsaml21','ATSAML21','(AT)?SAML21[EGJ]','mchp-atsaml21','DS60001477C','''
supply_A     | 1043 | /95/ | 48*1e-6 | Table 46-7 | active, CoreMark, LDO regulator, performance level 2, 48 MHz, VDD = 3.3 V, 25 C; 95 uA/MHz x 48 MHz | PL2 DFLL 48MHz 1.8V 93 103 3.3V 95 105
supply_max_A | 1043 | //105 | 48*1e-6 | Table 46-7 | active, CoreMark, LDO regulator, performance level 2, 48 MHz, VDD = 3.3 V, 85 C; 105 uA/MHz x 48 MHz | PL2 DFLL 48MHz 1.8V 93 103 3.3V 95 105
supply_min_A | 1043 | /40/ | 48*1e-6 | Table 46-7 | active, CoreMark, buck regulator, performance level 2, 48 MHz, VDD = 3.3 V, 25 C; 40 uA/MHz x 48 MHz | PL2 DFLL 48MHz 1.8V 67 76 3.3V 40 45
''','The table is in uA/MHz with the peripherals stopped; each one that runs adds to it.','CoreMark at 48 MHz: with the on-chip buck converter as the low end, with the LDO as the nominal value and its 85 C maximum as the high end.','The core supply on VDDCORE comes from the internal LDO or from the on-chip buck converter with an external inductor on VSW.')
avr('pic12f683','PIC12F683','PIC12F683','mchp-pic12f683','DS41211B','''
supply_A     | 114 | /3.7/ | 1e-3 | supply current table, D018 | 20 MHz, HS oscillator, VDD = 5.0 V, industrial | — 3.7 TBD mA 5.0 HS Oscillator mode
supply_min_A | 114 | /340/ | 1e-6 | supply current table, D016 | 4 MHz, internal oscillator, VDD = 2.0 V | D016 — 340 TBD uA 2.0 FOSC = 4 MHz
''','The sheet is a preliminary edition: its maxima are still to be determined.','20 MHz at 5 V as the nominal value, 4 MHz at 2 V as the low end; no maximum is printed.')
avr('pic18f2xk22-4xk22','PIC18F2xK22/PIC18F4xK22','PIC18L?F[24][3-6]K22','mchp-pic18f25k22','DS40001412G','''
supply_A     | 424 | /7.5/ | 1e-3 | section 27.4, D081 | running from the external clock, 64 MHz, VDD = 3.0 V | D081 7.5 10 mA -40°C to +125°C VDD = 3.0V FOSC = 64 MHz
supply_min_A | 423 | /2.5/ | 1e-3 | section 27.3, D068 | idle mode from the internal oscillator, 64 MHz, VDD = 3.0 V | D068 2.5 3.5 mA -40°C to +125°C VDD = 3.0V FOSC = 64 MHz
supply_max_A | 424 | //11.5 | 1e-3 | section 27.4, D082 | running from the external clock, 64 MHz, VDD = 5.0 V, up to 125 C | D082 8.5 11.5 mA -40°C to +125°C VDD = 5.0V
''',PIC,'Idle mode as the low end, running at 64 MHz and 3 V as the nominal value, the maximum at 5 V as the high end.')
st('stm32c071','STM32C071x8/xB','STM32C071','st-stm32c071','DS14693 Rev 2','''
supply_A     | 56 | /3.900/ | 1e-3 | Table 28 | Run mode from Flash, HSIUSB48 oscillator, 48 MHz, all peripherals disabled | 48 MHz 3.900 4.050 4.200 4.400 4.200 4.300 4.600 5.100
supply_min_A | 62 | /0.98/ | 1e-3 | Table 31 | Sleep mode, HSIUSB48 oscillator, 48 MHz, all peripherals disabled | 48MHz 0.98 1.10 1.20 1.40 1.20 1.40 1.70 2.2
supply_max_A | 56 | //4.300 | 1e-3 | Table 28 | Run mode from Flash, HSIUSB48 oscillator, 48 MHz, all peripherals disabled, 85 C | 48 MHz 3.900 4.050 4.200 4.400 4.200 4.300 4.600 5.100
supply_V     | 53 | 2.0//3.6 | 1 | general operating conditions | VDD operating voltage | Standard operating voltage - 2.0 3.6 V
clock_max_kHz| 53 | //48 | 1e3 | general operating conditions | AHB clock fHCLK | fHCLK AHB clock frequency - - 48 MHz
rise_time_ns | 82 | //5.50 | 1 | I/O AC characteristics | output rise and fall time, fastest speed setting (11), 30 pF, VDDIO 2.7 to 3.6 V | C=30 pF, 2.7 V ≤ VDDIOx ≤ 3.6 V - 5.50
''','The supply current depends on the clock, the enabled peripherals and the temperature. '+OFF,SLEEP)
st('stm32h7rx-7sx','STM32H7R3/R7/S3/S7','STM32H7[RS][37]','st-stm32h7r7','DS14360 Rev 2','''
supply_A     | 166 | /175.0/ | 1e-3 | Table 37 | Run mode from internal Flash, cache on, 600 MHz, LDO regulator, all peripherals enabled | 600 175.0 92.5 185.0 285.0 360.0 -
supply_min_A | 166 | /130.0/ | 1e-3 | Table 37 | Run mode from internal Flash, cache on, 600 MHz, LDO regulator, all peripherals disabled | 600 130.0 67.5 140.0 235.0 315.0 -
supply_max_A | 166 | //285.0 | 1e-3 | Table 37 | Run mode from internal Flash, cache on, 600 MHz, LDO regulator, all peripherals enabled, TJ = 85 C | 600 175.0 92.5 185.0 285.0 360.0 -
''','With the on-chip SMPS regulator the typical current is 67.5 mA with the peripherals disabled and 92.5 mA with them enabled.',BOTH+' LDO regulator, as the sheet gives no maximum for the SMPS.','The core supply is made inside, by an LDO or by a switching regulator with an external inductor on VLXSMPS.')
st('stm32mp157','STM32MP157x','STM32MP157','st-stm32mp157','DS12505 Rev 5','''
supply_A     | 137 | /400/ | 1e-3 | Table 21, IDDCORE | VDDCORE rail, both Cortex-A7 cores running at 648 MHz, Cortex-M4 at 209 MHz, all peripherals enabled, TJ = 25 C | 648 209 400 485 675 815 1000 mA
supply_min_A | 137 | /275/ | 1e-3 | Table 21, IDDCORE | VDDCORE rail, both Cortex-A7 cores running at 648 MHz, Cortex-M4 stopped, all peripherals disabled, TJ = 25 C | 648 209 275 345 535 680 880 mA
supply_max_A | 137 | //675 | 1e-3 | Table 21, IDDCORE | VDDCORE rail, both Cortex-A7 cores running at 648 MHz, Cortex-M4 at 209 MHz, all peripherals enabled, TJ = 85 C | 648 209 400 485 675 815 1000 mA
''','The values are of the core rail VDDCORE (about 1.2 V), the largest of the chip; VDD, the DDR and USB rails have their own tables and are not included. The D and F versions run the cores up to 800 MHz and then draw up to 865 mA at TJ = 85 C.','Peripherals disabled and the Cortex-M4 stopped as the low end, everything running as the nominal value, its maximum at TJ = 85 C as the high end.',kind='ic')
R('py32f030','PY32F030','Puya Semiconductor','mcu','PY32F030','puya-py32f030','PY32F030 Datasheet Rev1.3','''
supply_A     | 40 | /2.6/ | 1e-3 | run mode, table 6-7 of the Chinese edition | while (1) from Flash, internal oscillator with PLL, 48 MHz, peripheral clocks on | ON DISABLE 2.6 -
supply_min_A | 40 | /1.7/ | 1e-3 | run mode, table 6-7 of the Chinese edition | while (1) from Flash, internal oscillator with PLL, 48 MHz, peripheral clocks off | OFF DISABLE 1.7 -
''','The sheet prints typical values only, of a while(1) loop.'+CLOCK,'Peripheral clocks off as the low end, on as the nominal value, at 48 MHz; no value of the sheet stands for the busiest state, so none is given.',())
R('n32l40x','N32L402/N32L403/N32L406','Nations Technologies','mcu','N32L40[236]','nations-n32l406','N32L40xx8/xB数据手册','''
supply_A     | 52 | /5.9/ | 1e-3 | run mode, table 4-10 of the Chinese edition | run mode from Flash, 64 MHz, all peripherals enabled, VDD = 3.3 V, 25 C | 64MHz 5.9 3.7
supply_min_A | 52 | /3.7/ | 1e-3 | run mode, table 4-10 of the Chinese edition | run mode from Flash, 64 MHz, all peripherals disabled, VDD = 3.3 V, 25 C | 64MHz 5.9 3.7
supply_max_A | 52 | /6.0/ | 1e-3 | run mode, table 4-8 of the Chinese edition | run mode from Flash, 64 MHz, all peripherals enabled, VDD = 3.3 V, 105 C | 64MHz 6.0
''','The sheet prints typical values only.'+CLOCK,'Peripherals disabled as the low end, enabled as the nominal value, enabled at 105 C as the high end, at 64 MHz.',())
wch('ch569','CH569','CH569','wch-ch569','V1.3','''
supply_A     | 117 | /37/ | 1e-3 | table 19-2 of the Chinese edition, ICC | total supply current while working, Fsys = 80 MHz | 37 mA
supply_min_A | 117 | /26/ | 1e-3 | table 19-2 of the Chinese edition, ISLP | idle mode with all peripheral clocks on, Fsys = 80 MHz | 26 mA
''','The sheet prints one typical running value in its general test condition; the USB 3.0 and Gigabit transceivers take more when they transmit, which it does not list.','Idle mode as the low end, the working current as the nominal value; no value of the sheet stands for the busiest state, so none is given.',kind='ic')
wch('ch32h417','CH32H415/H416/H417','CH32H41[567]','wch-ch32h417','V1.9','''
supply_A     | 85 | /115.5/ | 1e-3 | run mode, table 3-6-3 of the Chinese edition | both cores running from SRAM, 400 MHz and 100 MHz, internal oscillator, all peripherals enabled | 400MHz 100MHz 115.5 87.8
supply_min_A | 85 | /73.6/ | 1e-3 | run mode, table 3-6-1 of the Chinese edition | the large core alone running from SRAM, 400 MHz and 100 MHz, internal oscillator, all peripherals disabled | 400MHz 100MHz 101.6 73.6
supply_max_A | 85 | /143.4/ | 1e-3 | run mode, table 3-6-3 of the Chinese edition | both cores running from SRAM, 480 MHz and 120 MHz, internal oscillator, all peripherals enabled | 480MHz 120MHz 143.4 110.8
''','The sheet prints typical values only.','One core with the peripherals off as the low end, both cores with them on at 400 MHz as the nominal value, at 480 MHz as the high end.')
R('rp2354','RP2354A/RP2354B','Raspberry Pi','mcu','RP2354','rpi-rp2354a','build-date: 2025-02-20','''
supply_A     | 1344 | /14690/ | 1e-6 | typical power use cases, VREG_VIN | input of the core regulator, hello_serial example | hello_serial 14690 216 506 22 1 62 51.1
supply_min_A | 1344 | /11000/ | 1e-6 | typical power use cases, VREG_VIN | input of the core regulator, CoreMark on a single core | CoreMark Single core 11000 212 455 22 1 90 38.7
''','The values are the input of the core regulator alone; VREG_AVDD takes 0.2 mA and IOVDD 0.5 mA more in the same table. The sheet prints typical values only, taken with one core busy.','The CoreMark case as the low end, the serial example as the nominal value, as for the RP2350; no value of the sheet stands for the busiest state, so none is given.',('The RP2354 is an RP2350 with 2 MB of Flash in the package.','The core supply DVDD (1.1 V) comes from an on-chip switching regulator with an external inductor on VREG_LX.'))
st('stm32l433','STM32L433xx/STM32L443xx','STM32L4[34]3','st-stm32l433','DocID028794 Rev 4','''
supply_A     | 101 | /8.53/ | 1e-3 | Table 26 | Run mode from Flash, ART accelerator on, range 1, 80 MHz, all peripherals disabled | 80 MHz 8.53 8.56 8.64 8.74 8.92 9.5 9.6 9.7 9.9 10.3
supply_min_A | 112 | /2.23/ | 1e-3 | Table 41 | Sleep mode, Flash on, range 1, 80 MHz, all peripherals disabled | 80 MHz 2.23 2.25 2.30 2.38 2.54 2.5 2.5 2.6 2.8 3.1
supply_max_A | 101 | //9.7 | 1e-3 | Table 26 | Run mode from Flash, ART accelerator on, range 1, 80 MHz, all peripherals disabled, 85 C | 80 MHz 8.53 8.56 8.64 8.74 8.92 9.5 9.6 9.7 9.9 10.3
clock_max_kHz| 94 | //80 | 1e3 | general operating conditions | core and bus clock fHCLK | fHCLK Internal AHB clock frequency - 0 80
rise_time_ns | 150 | //3.3 | 1 | I/O AC characteristics | output rise and fall time, fastest speed setting (11), 30 pF, VDDIO 2.7 to 3.6 V | C=30 pF, 2.7 V≤VDDIOx≤3.6 V - 3.3
''','The supply current depends on the clock, the voltage range, the enabled peripherals and the temperature; versions with an external SMPS supply for VDD12 draw 3.07 mA typical at 80 MHz. '+OFF,SLEEP)
st('stm32g031','STM32G031x4/x6/x8','STM32G031','st-stm32g031f8','DS12992 Rev 3','''
supply_A     | 50 | /5.2/ | 1e-3 | Table 25 | Run mode from Flash, range 1, 64 MHz, all peripherals disabled | 64 MHz 5.2 5.4 5.6 6.7 6.9 7.6
supply_min_A | 53 | /1.3/ | 1e-3 | Table 27 | Sleep mode, Flash on, range 1, 64 MHz, all peripherals disabled | 64 MHz 1.3 1.4 1.5 1.8 2.0 2.8
supply_max_A | 50 | //6.9 | 1e-3 | Table 25 | Run mode from Flash, range 1, 64 MHz, all peripherals disabled, 85 C | 64 MHz 5.2 5.4 5.6 6.7 6.9 7.6
clock_max_kHz| 46 | //64 | 1e3 | Table 21 | core and bus clock fHCLK | fHCLK Internal AHB clock frequency - 0 64
rise_time_ns | 75 | //5.5 | 1 | I/O AC characteristics | output rise and fall time, fastest speed setting (11), 30 pF, VDDIO1 2.7 to 3.6 V | C=30 pF, 2.7 V ≤ VDDIO1 ≤ 3.6 V - 5.5
''','The supply current depends on the clock, the enabled peripherals and the temperature. '+OFF,SLEEP)
for v,also in ('0',''),('1',' Its page gives the figure of the Teensy 4.0, which has the same processor.'):
    R(f'pjrc-teensy-4{v}',f'Teensy 4.{v}','PJRC','module',f'(?i)Teensy[-_ ]?4[._]?{v}',f'pjrc-teensy4{v}.html',f'Teensy® 4.{v}',"""
supply_A     | 1 | /100/ | 1e-3 | web page, Power Consumption | module with its processor running at 600 MHz | When running at 600 MHz, Teensy 4.0 consumes approximately 100 mA current.
""",'The page prints one approximate value; what the board takes from the 3.3 V pin of the module (250 mA recommended at most), its I/O loads, USB devices and memory cards are not included.'+also,'The value at 600 MHz as the nominal value; neither a low nor a maximum current is given.',('The module makes its own 3.3 V from VIN; the core supply comes from the switching converter in the processor.',))
st('stm32h735','STM32H735xG','STM32H735','st-stm32h735','DS13312 Rev 1',"""
supply_A     | 131 | /220/ | 1e-3 | Table 25 | Run mode from Flash, cache on, VOS0, 550 MHz, LDO regulator, all peripherals enabled | VOS0 550 220 130 250 360 430
supply_min_A | 131 | /145/ | 1e-3 | Table 25 | Run mode from Flash, cache on, VOS0, 550 MHz, LDO regulator, all peripherals disabled | VOS0 550 145 83.5 170 270 330
supply_max_A | 131 | //360 | 1e-3 | Table 25 | Run mode from Flash, cache on, VOS0, 550 MHz, LDO regulator, all peripherals enabled, TJ = 85 C | VOS0 550 220 130 250 360 430
""",'The sheet is an early edition (Rev 1, July 2020); later ones may print other values. With the on-chip SMPS regulator the typical current is 83.5 mA with the peripherals disabled and 130 mA with them enabled.',BOTH+' LDO regulator, as the sheet gives its maxima at this clock for that one only.','The core supply is made inside, by an LDO or by a switching regulator with an external inductor on VLXSMPS.')
st('stm32h747','STM32H747xI/xG','STM32H747','st-stm32h747','DS12930 Rev 2',"""
supply_A     | 116 | /242/ | 1e-3 | Table 34 | Run mode from Flash, both cores running, cache on, Cortex-M7 at 480 MHz, Cortex-M4 at 240 MHz, LDO regulator, all peripherals enabled | 480 240 242 368 459 569
supply_min_A | 116 | /173/ | 1e-3 | Table 34 | Run mode from Flash, both cores running, cache on, Cortex-M7 at 480 MHz, Cortex-M4 at 240 MHz, LDO regulator, all peripherals disabled | 480 240 173 268 385 496
supply_max_A | 116 | //459 | 1e-3 | Table 34 | Run mode from Flash, both cores running, cache on, Cortex-M7 at 480 MHz, Cortex-M4 at 240 MHz, LDO regulator, all peripherals enabled, TJ = 85 C | 480 240 242 368 459 569
""",'The sheet is an early edition (Rev 2, 2019); later ones may print other values. With the on-chip SMPS regulator the current is smaller (tables 33 and 37, up to 400 MHz); one core alone also takes less.',BOTH,'The core supply is made inside, by an LDO or by a switching regulator with an external inductor on VLXSMPS.')
st('stm32u575','STM32U575xx','STM32U575','st-stm32u575','DS13737 Rev 8',"""
supply_A     | 158 | /13.50/ | 1e-3 | Table 37 | Run mode from Flash, instruction cache on, range 1, 160 MHz, LDO regulator, all peripherals disabled | 160 13.50 14.50 16.00 18.50 23.50 17.00 19.00 26.00 37.00 57.00
supply_min_A | 165 | /4.35/ | 1e-3 | Table 44 | Sleep mode, Flash in power down, range 1, 160 MHz, LDO regulator, all peripherals disabled | 160 4.35 4.95 6.65 9.10 13.50 6.10 8.10 15.00 26.00 46.00
supply_max_A | 158 | //26.00 | 1e-3 | Table 37 | Run mode from Flash, instruction cache on, range 1, 160 MHz, LDO regulator, all peripherals disabled, 85 C | 160 13.50 14.50 16.00 18.50 23.50 17.00 19.00 26.00 37.00 57.00
rise_time_ns | 230 | //2.5 | 1 | I/O AC characteristics | output rise and fall time, fastest speed setting (11), 30 pF, VDDIO 2.7 to 3.6 V | CL = 30 pF, 2.7 V ≤ VDDIOx ≤ 3.6 V - 2.5
""",'The supply current depends on the clock, the voltage range, the enabled peripherals and the temperature. With the on-chip SMPS regulator the typical run current is 10.50 mA. '+OFF,SLEEP,'The Q versions have a switching core regulator with an external inductor on VLXSMPS beside the LDO.')
st('stm32f401xd-xe','STM32F401xD/STM32F401xE','STM32F401[CRV][DE]','st-stm32f401re','DocID025644 Rev 3',"""
supply_A     | 67 | /23.4/ | 1e-3 | Table 23 | Run mode from Flash, ART accelerator on, 84 MHz, VDD = 3.3 V, all peripherals enabled | 84 23.4 24.7 25.8 26.8
supply_min_A | 67 | /12.5/ | 1e-3 | Table 23 | Run mode from Flash, ART accelerator on, 84 MHz, VDD = 3.3 V, all peripherals disabled | 84 12.5 13.8 14.9 15.9
supply_max_A | 67 | //25.8 | 1e-3 | Table 23 | Run mode from Flash, ART accelerator on, 84 MHz, VDD = 3.3 V, all peripherals enabled, 85 C | 84 23.4 24.7 25.8 26.8
""",'The supply current depends on the clock, the enabled peripherals and the temperature; the analogue part of the running ADC adds 1.6 mA.',BOTH,'The internal regulator of the core supply has its capacitor on the VCAP_1 pin.')
for v,page,rev in ('nrf52810',(48,44,210),'v1.3'),('nrf52811',(47,43,238),'v1.0'),('nrf52805',(49,47,171),'v1.3'):
    R(v,v.upper().replace('NRF','nRF'),'Nordic Semiconductor','mcu',v.replace('nrf','(?i)nRF')+'(?![0-9]|-ND|_mod)','nordic-'+v,rev,f"""
supply_A     | {page[0]} | /7.6/ | 1e-3 | current consumption, compounded, IS1 | processor running CoreMark from Flash at 64 MHz and radio receiving at 1 Mbps, DC/DC regulator, 3 V | IS1 CPU running CoreMark from flash, Radio receiving @ 1 7.6 mA
supply_min_A | {page[1]} | /2.2/ | 1e-3 | current consumption, CPU running, ICPU0 | processor running CoreMark from Flash at 64 MHz, DC/DC regulator, 3 V | ICPU0 CPU running CoreMark @64 MHz from flash, Clock = HFXO, 2.2 mA
supply_max_A | {page[2]} | /15.4/ | 1e-3 | radio current consumption, ITX,PLUS4dBM | radio alone transmitting at +4 dBm, LDO regulator, 3 V | ITX,PLUS4dBM TX only run current PRF = +4 dBm 15.4 mA
+supply_max_A| {page[1]} | /4.2/ | 1e-3 | current consumption, CPU running, ICPU1 | processor running CoreMark from Flash at 64 MHz, LDO regulator, 3 V | ICPU1 CPU running CoreMark @64 MHz from flash, Clock = HFXO 4.2 mA
""",'The sheet prints typical values only. It prints processor and radio together at 0 dBm (13.8 mA with the LDO) and receiving (14.2 mA), not at +4 dBm. Between radio events the part sleeps at a few uA.','The processor alone with the DC/DC regulator as the low end, processor and receiver with the DC/DC regulator as the nominal value, the transmitter at +4 dBm together with the processor, both with the LDO, as the high end.',('The core supply comes from an on-chip LDO or, with an external inductor at the DCC pin, from the on-chip DC/DC converter.',))
R('cy8c4244-4245','CY8C4244/CY8C4245','Infineon (Cypress)','mcu','CY8C424[45X]','cypress-cy8c4245','001-87197 Rev. *B',"""
supply_A     | 14 | /12.8/ | 1e-3 | DC specifications, IDD14 | active mode from Flash, 48 MHz, VDDD = 3.3 V, 25 C | Execute from Flash; CPU at 48 MHz - 12.8 - mA T = 25 °C
supply_min_A | 14 | /2.2/ | 1e-3 | DC specifications, IDD6 | active mode from Flash, 6 MHz, VDDD = 3.3 V, 25 C | Execute from Flash; CPU at 6 MHz - 2.2 - mA T = 25 °C
supply_max_A | 14 | //13.8 | 1e-3 | DC specifications, IDD15 | active mode from Flash, 48 MHz, maximum over VDDD and temperature | Execute from Flash; CPU at 48 MHz - - 13.8 mA
""",'The analogue blocks (opamps, SAR converter, CapSense) and the digital blocks have their own currents in the sheet.'+CLOCK,'6 MHz as the low end, 48 MHz typical as the nominal value and its maximum as the high end.',('An on-chip regulator makes the core supply; its capacitor is on the VCCD pin.',))
R('xc95144xl','XC95144XL','AMD (Xilinx)','ic','XC95144XL','amd-xc95144xl','DS056 (v2.0) April 3, 2007','''
supply_A     | 5 | /45/ | 1e-3 | DC characteristics, ICC | operating supply current, low power mode, 1 MHz, no load | ICC Operating supply current VIN = GND, No load; f = 1.0 MHz 45 (Typical) mA
''','The printed current is at 1 MHz, far below the clock of most boards. The formula on page 1 adds 0.04 x toggling share x macrocells mA per MHz: with all 144 in use and its 12 % toggling 0.69 mA per MHz. The sheet prints no maximum.'+CLOCK,'The printed operating current as the nominal value.')
for name,mpn,match,table,page,maximum,idle in (('atmega1284p','ATmega1284P','ATmega1284P','Table 28-9',334,'9.0','5.0'),('atmega1284','ATmega1284 (not the P type)','ATmega1284([^0-9P]|$)','Table 28-8',334,'12','5.5'),
                                               ('atmega644pa','ATmega644PA','ATmega644PA','Table 28-7',333,'9.0','4.0')):
    avr(name,mpn,match,'mchp-atmega1284-cornell','8272C-AVR-06/11',f"""
supply_A     | {page} | /5.6/ | 1e-3 | {table}, ICC | active, 8 MHz, VCC = 5 V | Active 8MHz, VCC = 5V 5.6 {maximum} mA
supply_min_A | {page} | /1.1/ | 1e-3 | {table}, ICC | idle, 8 MHz, VCC = 5 V | Idle 8MHz, VCC = 5V 1.1 {idle} mA
supply_max_A | {page} | //{maximum} | 1e-3 | {table}, ICC | active, 8 MHz, VCC = 5 V, -40 to 85 C | Active 8MHz, VCC = 5V 5.6 {maximum} mA
""",'The part runs up to 20 MHz, where it draws more than the table prints.',AVRMAX)
avr('atmega8','ATmega8 (not the A and L types)','ATmega8([^0-9A-Z]|$)','mchp-atmega8-cornell','2486Z–AVR–02/11',"""
supply_A     | 236 | /11/ | 1e-3 | DC characteristics, ICC | active, 8 MHz, VCC = 5 V | Active 8MHz, VCC = 5V 11 15 (ATmega8)
supply_min_A | 236 | /4.5/ | 1e-3 | DC characteristics, ICC | idle, 8 MHz, VCC = 5 V | Idle 8MHz, VCC = 5V 4.5 7 (ATmega8)
supply_max_A | 236 | //15 | 1e-3 | DC characteristics, ICC | active, 8 MHz, VCC = 5 V, -40 to 85 C | Active 8MHz, VCC = 5V 11 15 (ATmega8)
""",'The part runs up to 16 MHz, where it draws more than the table prints.',AVRMAX)
avr('attiny20x-40x','ATtiny202/204/402/404/406','ATtiny(20|40)[246]','mchp-attiny402','DS40002159A',"""
supply_A     | 448 | /7.9/ | 1e-3 | Table 32-4 | active, 16 MHz, VDD = 5 V, peripherals disabled | CLK_CPU = 16 MHz VDD = 5V 7.9 10 mA
supply_min_A | 448 | /3.4/ | 1e-3 | Table 32-4 | idle, 16 MHz, VDD = 5 V, peripherals disabled | CLK_CPU = 16 MHz VDD = 5V 3.4 5 mA
supply_max_A | 448 | //10 | 1e-3 | Table 32-4 | active, 16 MHz, VDD = 5 V, peripherals disabled, maximum | CLK_CPU = 16 MHz VDD = 5V 7.9 10 mA
""",'The sheet is of the automotive versions, which run up to 16 MHz; the others run up to 20 MHz and then draw more. At 8 MHz: 4.0 mA at 5 V, 2.2 mA at 3 V. Enabled peripherals add their own currents.','Idle mode as the low end, active mode at 16 MHz and 5 V as the nominal value, its maximum as the high end.')
R('at32f421','AT32F421','Artery Technology','mcu','AT32F421','artery-at32f421','版本 1.01',"""
supply_A     | 35 | /16.7/ | 1e-3 | run mode, table 14 of the Chinese edition | run mode from Flash, external clock, 120 MHz, all peripherals enabled, VDD = 3.3 V, 25 C | 120 MHz 16.7 11.3
supply_min_A | 35 | /11.3/ | 1e-3 | run mode, table 14 of the Chinese edition | run mode from Flash, external clock, 120 MHz, all peripherals disabled, VDD = 3.3 V, 25 C | 120 MHz 16.7 11.3
supply_max_A | 37 | //18.9 | 1e-3 | run mode, table 16 of the Chinese edition | run mode from Flash, external clock, 120 MHz, all peripherals enabled, 85 C | 120 MHz 18.9 20.7
""",'The supply current depends on the clock, the enabled peripherals and the temperature.'+CLOCK,BOTH)
R('z84c0008','Z84C0008','Zilog','ic','Z84C0008','zilog-z80-databook-1989','Z80 CPU',"""
supply_A     | 24 | //40 | 1e-3 | DC characteristics (Z84C00/CMOS Z80 CPU), ICC1 | power supply current at 8 MHz, VCC = 5 V, outputs floating | 8 MHz 40 mA
""",'The sheet prints a maximum only, for each speed grade at its own clock: 20 mA at 4 MHz, 30 mA at 6 MHz, 50 mA at 10 MHz. A board that clocks the part slower draws less. The older NMOS Z80 takes up to 200 mA.','The maximum at the rated clock as the high end.')
avr('attiny1614-1617','ATtiny1614/ATtiny1617','ATtiny161[47]','mchp-attiny1614','DS40002204A',"""
supply_A     | 508 | /10.2/ | 1e-3 | Table 36-4 | active, 20 MHz, VDD = 5 V, peripherals disabled | CLK_CPU = 20 MHz ... VDD = 5V 10.2 - mA
supply_min_A | 508 | /4.3/ | 1e-3 | Table 36-4 | idle, 20 MHz, VDD = 5 V, peripherals disabled | CLK_CPU = 20 MHz ... VDD = 5V 4.3 6.3(1) mA
""",AVR_TYP+' At 10 MHz and 5 V: 5.5 mA.',AVR_USED)
avr('attiny24a-84a','ATtiny24A/ATtiny44A/ATtiny84A','ATtiny[248]4A(?!TT)','mchp-attiny84a-chipdip','8183H-AVR-10/2013',"""
supply_A     | 4 | /4.4/ | 1e-3 | DC characteristics, supply current, active mode | active, 8 MHz, VCC = 5 V | f = 8MHz, VCC = 5V 4.4 7 mA
supply_min_A | 4 | /1.3/ | 1e-3 | DC characteristics, supply current, idle mode | idle, 8 MHz, VCC = 5 V | f = 8MHz, VCC = 5V 1.3 2 mA
supply_max_A | 4 | //7 | 1e-3 | DC characteristics, supply current, active mode | active, 8 MHz, VCC = 5 V, up to 125 C | f = 8MHz, VCC = 5V 4.4 7 mA
""",'The values are of the sheet\'s appendix for parts specified up to 125 C; it does not print those of the 85 C parts. The part runs up to 20 MHz, where it draws more than the table prints.',AVRMAX)
for name,mpn,match,sheet,rev,page,table,ma,proof,sleep in (
    ('lpc4310-4350','LPC4310/LPC4320/LPC4330/LPC4350','LPC43[1235]0','nxp-lpc4350','Rev. 4.6 — 14 March 2016',88,'static characteristics table','81.5','CCLK = 204 MHz [4] - 81.5 - mA',('5.0','sleep mode [4][5] - 5.0 - mA')),
    ('lpc4370','LPC4370','LPC4370','nxp-lpc4370','Rev. 2.4 — 13 January 2020',88,'Table 10','81.5','CCLK = 204 MHz [4] - 81.5 - mA',('5.0','sleep mode [4][5] - 5.0 - mA'))):
    lpc(name,mpn,match,sheet,rev,f"""
supply_A     | {page} | /{ma}/ | 1e-3 | {table}, IDD(REG)(3V3) | active mode, while(1) from RAM, 204 MHz, PLL on, all peripherals disabled, Cortex-M0 in reset | {proof}
supply_min_A | {page} | /{sleep[0]}/ | 1e-3 | {table}, IDD(REG)(3V3) | sleep mode, Cortex-M0 in reset | {sleep[1]}
""",'',LPC_USED,RAIL)
lpc('lpc84x','LPC844/LPC845','(?<!small_)LPC84[45]','nxp-lpc84x','Rev. 2.1 — 28 October 2020',"""
supply_A     | 48 | /4.0/ | 1e-3 | Table 13, IDD | active mode, while(1) from Flash, 30 MHz, VDD = 3.3 V | system clock = 30 MHz; VDD = 3.3 V; [3][4][5][6] - 4.0 - mA
supply_min_A | 48 | /2.8/ | 1e-3 | Table 13, IDD | sleep mode, 30 MHz, VDD = 3.3 V | system clock = 30 MHz; VDD = 3.3 V [3][4][5][6] - 2.8 - mA
""")
lpc('lpc5410x','LPC54101/LPC54102','LPC5410[12]','nxp-lpc5410x','Rev. 2.12 — 3 September 2020',"""
supply_A     | 44 | /17.0/ | 1e-3 | Table 11, IDD | Cortex-M4 active, CoreMark from Flash, 150 MHz, Cortex-M0+ in sleep mode, all peripherals disabled | CCLK = 150 MHz; 7 system clock [3][4][6] - 17.0 - mA
supply_min_A | 45 | /4.0/ | 1e-3 | Table 11, IDD | both cores in sleep mode, 100 MHz | CCLK = 100 MHz [3][4][7] - 4.0 - mA
""")
kinetis('mk22fn128','MK22FN128','MK22FN128','nxp-k22p120-128','Rev. 7, 08/2016',"""
supply_A     | 11 | /22.9/ | 1e-3 | Table 6, IDD_HSRUN | high speed run mode from Flash, 100 MHz, all peripheral clocks enabled, 3.0 V | @ 3.0V — 22.9 23.63 mA
supply_min_A | 11 | /17.0/ | 1e-3 | Table 6, IDD_HSRUN | high speed run mode from Flash, 100 MHz, all peripheral clocks disabled, 3.0 V | @ 3.0V — 17.0 17.73 mA
supply_max_A | 11 | //23.63 | 1e-3 | Table 6, IDD_HSRUN | high speed run mode from Flash, 100 MHz, all peripheral clocks enabled, 3.0 V, maximum | @ 3.0V — 22.9 23.63 mA
""",'At 72 MHz with the peripheral clocks enabled the part takes 15.6 mA.',KIN)
for name,mpn,match,sheet,rev,page,table,mhz,ma,idle,ip,soc in (
    ('mcimx6g2a','i.MX 6UltraLite MCIMX6G2AVM07','MCIMX6G2AVM07','nxp-imx6ulaec','Rev. 2.2, 05/2017',26,'Table 13','696 MHz ARM','600','7.7',27,'1.275 V'),
    ('mcimx6y','i.MX 6ULL consumer versions (MCIMX6Y0D to MCIMX6Y7D)','MCIMX6Y[0127]D','nxp-imx6ull','Rev. 1.3, 08/2018',27,'maximum supply currents','900 MHz Arm','500','9',30,'1.275 V')):
    R(name,mpn,'NXP Semiconductors','ic',match,sheet,rev,f"""
supply_A     | {page} | //{ma} | 1e-3 | {table} | VDD_SOC_IN, input of the core regulators, {mhz[:7]}, maximum in a Dhrystone test | VDD_SOC_IN {mhz} clock {ma} mA
supply_min_A | {ip} | /{idle}/ | 1e-3 | low power mode supply currents | VDD_SOC_IN at {soc}, system idle | VDD_SOC_IN ({soc}) {idle} mA
""",'The sheet prints only a maximum per supply pin, not a typical running current. VDD_HIGH_IN (analogue, USB and PLL regulators) has its own maximum of 125 mA; the I/O rails follow from their load. VDD_SOC_IN is below 1.5 V, so the converter that makes it draws less from its own input.','The VDD_SOC_IN maximum as the high end; system idle as the low end.',('On-chip LDOs make the ARM and SOC core supplies from VDD_SOC_IN.',))
ti('cc2538','CC2538','(?<!Module_)CC2538(?! RF_M)','ti-cc2538','SWRS096D',"""
supply_A     | 10 | /24/ | 1e-3 | current consumption table, Icore | radio receiving, waiting for a signal, processor idle, 3 V, 25 C | 24 27 mA power (waiting for signal), no peripherals active, CPU idle
supply_min_A | 10 | /13/ | 1e-3 | current consumption table, Icore | processor at 32 MHz from Flash, no radio, 3 V, 25 C | 32-MHz XOSC running. No radio or peripherals active. 13 mA
supply_max_A | 10 | /34/ | 1e-3 | current consumption table, Icore | radio transmitting at 7 dBm, processor idle, 3 V, 25 C | 32-MHz XOSC running, radio in TX mode, 7-dBm output 34 mA
+supply_max_A| 10 | /13/ | 1e-3 | current consumption table, Icore | processor at 32 MHz from Flash | 32-MHz XOSC running. No radio or peripherals active. 13 mA
""",'The radio values are with the processor idle, and the sheet prints no state with both running. The crystal oscillator and the regulator are in both parts of the sum, so it lies a little above the true current. Enabled peripherals add to it.','The processor alone as the low end, the receiver as the nominal value, transmitting at 7 dBm and the running processor together as the high end.')
lpc('lpc55s6x','LPC55S66/LPC55S69','LPC55S6[69]','nxp-lpc55s6x','Rev. 2.5 — 29 August 2024',"""
supply_A     | 76 | /5.9/ | 1e-3 | Table 16, IDD | one Cortex-M33 active, CoreMark from Flash, 150 MHz, the other in sleep mode, 3.0 V | CCLK = 150 MHz, 12 system - 5.9 - mA
supply_min_A | 78 | /2.7/ | 1e-3 | Table 19, IDD | sleep mode, 96 MHz, the other core off | CCLK = 96 MHz, PLL disabled - 2.7 - mA
""",'','Active mode of one core at the highest clock as the nominal value, sleep mode as the low end; no value of the sheet stands for the busiest state, so none is given.','The core supply is made by the on-chip DC-DC converter with an external inductor on LX.')
ti('cc1352p7','CC1352P7','CC1352P7','ti-cc1352p7','SWRS251A',"""
supply_A     | 11 | /7.1/ | 1e-3 | current consumption, radio modes | radio receiving at 2.44 GHz, VDDS = 3.0 V, DC-DC converter on | Radio receive current, 2.44 GHz VDDS = 3.0 V 7.1 mA
supply_min_A | 10 | /2.63/ | 1e-3 | current consumption, power modes | processor active, CoreMark at 48 MHz, radio off | MCU running CoreMark at 48 MHz Active 2.63 mA
supply_max_A | 11 | /101/ | 1e-3 | current consumption, radio modes | transmitting at +20 dBm with the high-power amplifier, 2440 MHz, VDDS = 3.0 V | Transmit (TX), +20 dBm output power setting 101 mA High-power PA(1) 2440 MHz
""",'Transmitting takes 24.9 mA at +14 dBm at 868 MHz with the sub-1 GHz amplifier.','Processor alone as the low end, receiver on as the nominal value, transmission at +20 dBm as the high end.','An on-chip DC-DC converter with an external inductor on DCDC_SW makes VDDR.',kind='ic')
R('gal16v8','GAL16V8','Lattice Semiconductor','ic','(?<!or )GAL16V8','lattice-gal16v8d','August 2000',"""
supply_A     | 10 | /75/ | 1e-3 | DC characteristics, ICC | operating, 15 MHz toggle, outputs open, grades L-15 and L-25 | L-15/-25 — 75 90 mA
supply_min_A | 10 | /45/ | 1e-3 | DC characteristics, ICC | operating, 15 MHz toggle, outputs open, quarter-power grades Q | Q-10/-15/-25 — 45 55 mA
supply_max_A | 10 | //115 | 1e-3 | DC characteristics, ICC | operating, 15 MHz toggle, outputs open, grades L-3 to L-10 | L -3/-5/-7/-10 — 75 115 mA
""",'The current depends on the speed and power grade, which board texts seldom carry; the values are of commercial parts, and industrial L grades are listed up to 130 mA.','The slow L grades as the nominal value, the typical value of the quarter-power grades as the low end, the maximum of the fast grades as the high end.')
R('gal16v8-q','GAL16V8 quarter-power grades (Q)','Lattice Semiconductor','ic','GAL16V8[A-D]-[12][05]Q','lattice-gal16v8d','August 2000',"""
supply_A     | 10 | /45/ | 1e-3 | DC characteristics, ICC | operating, 15 MHz toggle, outputs open, grades Q-10 to Q-25 | Q-10/-15/-25 — 45 55 mA
supply_max_A | 10 | //55 | 1e-3 | DC characteristics, ICC | operating, 15 MHz toggle, outputs open, grades Q-10 to Q-25 | Q-10/-15/-25 — 45 55 mA
""",'The values are of commercial parts; the industrial Q-20 and Q-25 are listed up to 65 mA.','Typical as the nominal value, maximum as the high end.')
R('atf16v8bql','ATF16V8BQL','Microchip (Atmel)','ic','ATF16V8BQL','mchp-atf16v8b-b','0364E-07/98',"""
supply_A     | 3 | /20/ | 1e-3 | DC characteristics, ICC2 | clocked at 15 MHz, outputs open, commercial grades BQL-15 and BQL-25 | Com. 20 35 mA BQL-15, -25
supply_max_A | 3 | //35 | 1e-3 | DC characteristics, ICC2 | clocked at 15 MHz, outputs open, commercial grades BQL-15 and BQL-25 | Com. 20 35 mA BQL-15, -25
""",'The values are of commercial parts; the industrial ones are listed up to 40 mA. With still inputs the part powers down to 5 mA typical.','Typical as the nominal value, maximum as the high end.')
for name,mpn,match,page,table,ma,also in (('atxmega16a4u-32a4u','ATxmega16A4U/ATxmega32A4U','ATxmega(16|32|-)A4U',87,'Table 36-4','9.6','the table of the 32A4U on page 108 prints the same values. '),
                                          ('atxmega128a4u','ATxmega128A4U','ATxmega128A4U',152,'Table 36-100','9.5','')):
    avr(name,mpn,match,'mchp-atxmega32a4u','DS40002166A',f"""
supply_A     | {page} | /{ma}/ | 1e-3 | {table} | active, 32 MHz external clock, VCC = 3.0 V, 25 C, all power reduction bits set | 32MHz, Ext. Clk {ma} 12
supply_min_A | {page} | /3.8/ | 1e-3 | {table} | idle, 32 MHz external clock, VCC = 3.0 V, 25 C, all power reduction bits set | 32MHz, Ext. Clk 3.8 5.5 mA
supply_max_A | {page} | //12 | 1e-3 | {table} | active, 32 MHz external clock, VCC = 3.0 V, maximum, all power reduction bits set | 32MHz, Ext. Clk {ma} 12
""",'Enabled peripherals add their own currents, listed in the table after this one; '+also+'The part runs from 1.6 to 3.6 V.','Idle mode as the low end, active mode at the highest clock as the nominal value, its maximum as the high end.')
wch('ch32v208','CH32V208','CH32V208','wch-ch32v208-ds','V2.6',"""
supply_A     | 29 | /21.37/ | 1e-3 | table 4-6-1 | run mode from Flash, external clock, 144 MHz, all peripherals enabled, VDD = 3.3 V | FHCLK = 144MHz 21.37 16.77
supply_min_A | 29 | /16.77/ | 1e-3 | table 4-6-1 | run mode from Flash, external clock, 144 MHz, all peripherals disabled, VDD = 3.3 V | FHCLK = 144MHz 21.37 16.77
supply_max_A | 29 | /21.37/ | 1e-3 | table 4-6-1 | run mode from Flash, external clock, 144 MHz, all peripherals enabled, VDD = 3.3 V | FHCLK = 144MHz 21.37 16.77
""",'The sheet prints typical values only, and none for the Bluetooth radio, whose bursts come on top.',WCH)
for name,mpn,match,sheet,rev,page,cond,low,typ,top,lowproof,typproof,topproof in (
    ('atf16v8b','ATF16V8B','ATF16V8(B|[^A-Z0-9]|$)','mchp-atf16v8b-b','0364E-07/98',3,('B-15 and B-25','BQL-15 and BQL-25','B-7 and B-10'),'20','55','90','Com. 20 35 mA BQL-15, -25','Com. 55 85 mA','Com. 60 90 mA B-7, -10'),
    ('atf22v10c','ATF22V10C','ATF22V10(C?[^A-Z0-9]|C?$)','mchp-atf22v10c','0735P-PLD-01/02',3,('C-15','CQ-15','C-5, C-7 and C-10'),'40.0','70.0','150.0','CQ-15 Com. 40.0 60.0 mA','C-15 Com. 70.0 90.0 mA','C-5, 7, 10 Com. 150.0 mA')):
    R(name,mpn,'Microchip (Atmel)','ic',match,sheet,rev,f"""
supply_A     | {page} | /{typ}/ | 1e-3 | DC characteristics, ICC2 | clocked at 15 MHz, outputs open, commercial grade {cond[0]} | {typproof}
supply_min_A | {page} | /{low}/ | 1e-3 | DC characteristics, ICC2 | clocked at 15 MHz, outputs open, commercial quarter-power grade {cond[1]} | {lowproof}
supply_max_A | {page} | //{top} | 1e-3 | DC characteristics, ICC2 | clocked at 15 MHz, outputs open, commercial grades {cond[2]} | {topproof}
""",'The current depends on the speed and power grade, which board texts seldom carry; the values are of commercial parts, and the industrial ones are listed up to 10 mA higher.','The slow standard grade as the nominal value, the typical value of the low-power grade as the low end, the maximum of the fast grades as the high end.')
R('arduino-nano','Arduino Nano (A000005)','Arduino','module','(?i)Arduino[-_ ]?Nano([-_ ]v|$)','arduino-nano.html','A000005',"""
supply_A     | 1 | /19/ | 1e-3 | web page, technical specifications, Power Consumption | whole module, processor at 16 MHz | Digital I/O Pins 22 (6 of which are PWM) PWM Output 6 Power Consumption 19 mA
""",'The page prints one value without its operating state; the loads on the pins and on the 5 V and 3.3 V outputs are not included. The Nano 33, Every, ESP32 and other later boards of the name have other processors.','The printed value as the nominal value; neither a low nor a maximum current is given.',('A voltage regulator on the module takes its input voltage, 7 to 12 V.',))


# More ST parts that boards name.
EARLY = 'The sheet is an early edition ({}); later ones may print other values.'
st('stm32f412','STM32F412xE/xG','STM32F412','st-stm32f412','DocID028087 Rev 5','''
supply_A     | 85 | /27.2/ | 1e-3 | Table 24 | Run mode from Flash, ART accelerator on, 100 MHz, VDD = 3.6 V, all peripherals enabled | 100 27.2 28.70(4) 30.14 31.98 33.80
supply_min_A | 85 | /13.0/ | 1e-3 | Table 24 | Run mode from Flash, ART accelerator on, 100 MHz, VDD = 3.6 V, all peripherals disabled | in Run mode 100 13.0 14.06(4) 15.34 17.27 19.20
supply_max_A | 85 | //30.14 | 1e-3 | Table 24 | Run mode from Flash, ART accelerator on, 100 MHz, VDD = 3.6 V, all peripherals enabled, 85 C | 100 27.2 28.70(4) 30.14 31.98 33.80
supply_V     | 76 | 1.7//3.6 | 1 | Table 15 | VDD operating voltage | VDD Standard operating voltage - 1.7(1) - 3.6 V
''','The supply current depends on the clock, the enabled peripherals and the temperature.',BOTH,'An internal regulator makes the core supply; its capacitors are on the VCAP pins.')
st('stm32f031','STM32F031x4/x6','STM32F031','st-stm32f031','DocID025743 Rev 6','''
supply_A     | 44 | /18.4/ | 1e-3 | Table 23 | Run mode from Flash, external clock with PLL, 48 MHz, VDD = 3.6 V, all peripherals enabled | 48 MHz 18.4 20.0 20.1 20.4 11.4 12.5 12.5 12.6
supply_min_A | 44 | /11.4/ | 1e-3 | Table 23 | Run mode from Flash, external clock with PLL, 48 MHz, VDD = 3.6 V, all peripherals disabled | 48 MHz 18.4 20.0 20.1 20.4 11.4 12.5 12.5 12.6
supply_max_A | 44 | //20.1 | 1e-3 | Table 23 | Run mode from Flash, external clock with PLL, 48 MHz, VDD = 3.6 V, all peripherals enabled, 85 C | 48 MHz 18.4 20.0 20.1 20.4 11.4 12.5 12.5 12.6
supply_V     | 41 | 2.0//3.6 | 1 | general operating conditions | VDD operating voltage | VDD Standard operating voltage - 2.0 3.6 V
clock_max_kHz| 41 | //48 | 1e3 | general operating conditions | core and bus clock fHCLK | fHCLK Internal AHB clock frequency - 0 48
rise_time_ns | 68 | //5 | 1 | I/O AC characteristics, tr(IO)out | output rise and fall time, fastest speed setting (11), 30 pF, VDDIOx of 2.7 V or more | CL = 30 pF, VDDIOx ≥ 2.7 V - 5
''','The supply current depends on the clock, the enabled peripherals and the temperature.',BOTH)
st('stm32g491','STM32G491xC/xE','STM32G491','st-stm32g491','DS13122 Rev 3','''
supply_A     | 78 | /26.5/ | 1e-3 | Table 21 | Run mode from Flash, cache on, range 1 boost, 170 MHz, all peripherals disabled | 170 MHz 26.5 27.0 28.0 29.5 31.5 28.0 29.0 33.0 38.0 45.0
supply_min_A | 86 | /6.45/ | 1e-3 | Table 27 | Sleep mode, Flash on, range 1 boost, 170 MHz, all peripherals disabled | 170 MHz 6.45 6.80 7.70 8.95 11.0 7.30 8.70 13.0 17.0 24.0
supply_max_A | 78 | //33.0 | 1e-3 | Table 21 | Run mode from Flash, cache on, range 1 boost, 170 MHz, all peripherals disabled, 85 C | 170 MHz 26.5 27.0 28.0 29.5 31.5 28.0 29.0 33.0 38.0 45.0
supply_V     | 73 | 1.71//3.6 | 1 | general operating conditions | VDD operating voltage | VDD Standard operating voltage - 1.71(1) 3.6 V
clock_max_kHz| 73 | //170 | 1e3 | general operating conditions | core and bus clock fHCLK | fHCLK Internal AHB clock frequency - 0 170
''','The supply current depends on the clock, the voltage range, the enabled peripherals and the temperature. '+OFF,SLEEP)
st('stm32g473','STM32G473xB/xC/xE','STM32G473','st-stm32g473','DS12712 Rev 2','''
supply_A     | 86 | /29.50/ | 1e-3 | Table 21 | Run mode from Flash in single bank, cache on, range 1 boost, 170 MHz, all peripherals disabled | 170 MHz 29.50 29.5 31 32 34.5 30.00 30.00 34.00 36.00 42.00
supply_min_A | 103 | /6.60/ | 1e-3 | Table 31 | Sleep mode, Flash on, range 1 boost, 170 MHz, all peripherals disabled | 170 MHz 6.60 6.95 7.8 8.9 10.5 8.60 8.80 11.00 14.00 19.00
supply_max_A | 86 | //34.00 | 1e-3 | Table 21 | Run mode from Flash in single bank, cache on, range 1 boost, 170 MHz, all peripherals disabled, 85 C | 170 MHz 29.50 29.5 31 32 34.5 30.00 30.00 34.00 36.00 42.00
supply_V     | 80 | 1.71//3.6 | 1 | general operating conditions | VDD operating voltage | VDD Standard operating voltage - 1.71(1) 3.6 V
clock_max_kHz| 80 | //170 | 1e3 | general operating conditions | core and bus clock fHCLK | fHCLK Internal AHB clock frequency - 0 170
rise_time_ns | 134 | //3.3 | 1 | I/O AC characteristics | output rise and fall time, fastest speed setting (11), 30 pF, VDD 2.7 to 3.6 V | C=30 pF, 2.7 V≤VDD≤3.6 V - 3.3
''',EARLY.format('Rev 2')+' The supply current depends on the clock, the voltage range, the enabled peripherals and the temperature. '+OFF,SLEEP)
st('stm32h733','STM32H733xG','STM32H733','st-stm32h733','DS13314 Rev 1','''
supply_A     | 100 | /220/ | 1e-3 | Table 21 | Run mode from Flash, cache on, VOS0, 550 MHz, all peripherals enabled | VOS0 550 220 250 360 430 -
supply_min_A | 100 | /145/ | 1e-3 | Table 21 | Run mode from Flash, cache on, VOS0, 550 MHz, all peripherals disabled | 550 145 170 270 330 -
supply_max_A | 100 | //360 | 1e-3 | Table 21 | Run mode from Flash, cache on, VOS0, 550 MHz, all peripherals enabled, TJ = 85 C | VOS0 550 220 250 360 430 -
''',EARLY.format('Rev 1'),BOTH,'The core supply is made inside by an LDO; its capacitors are on the VCAP pins.')
st('stm32l452','STM32L452xC/xE','STM32L452','st-stm32l452','DS11912 Rev 5','''
supply_A     | 102 | /8.45/ | 1e-3 | Table 27 | Run mode from Flash, cache on, range 1, 80 MHz, all peripherals disabled | 80 MHz 8.45 8.50 8.65 8.90 9.25 9.45 9.50 9.75 10.10 10.75
supply_min_A | 113 | /2.30/ | 1e-3 | Table 42 | Sleep mode, Flash on, range 1, 80 MHz, all peripherals disabled | 80 MHz 2.30 2.35 2.45 2.65 3.05 2.55 2.65 2.85 3.15 3.80
supply_max_A | 102 | //9.75 | 1e-3 | Table 27 | Run mode from Flash, cache on, range 1, 80 MHz, all peripherals disabled, 85 C | 80 MHz 8.45 8.50 8.65 8.90 9.25 9.45 9.50 9.75 10.10 10.75
clock_max_kHz| 95 | //80 | 1e3 | general operating conditions | core and bus clock fHCLK | fHCLK Internal AHB clock frequency - 0 80
''','The supply current depends on the clock, the voltage range, the enabled peripherals and the temperature. '+OFF+' The P types can take the core supply from an external switching converter.',SLEEP)
st('stm32l552','STM32L552xC/xE','STM32L552','st-stm32l552','DS12737 Rev 6','''
supply_A     | 153 | /16.7/ | 1e-3 | Table 33 | Run mode from Flash in single bank, instruction cache on, range 0, 110 MHz, all peripherals disabled | 110 MHz 16.7 17.3 18.7 20.5 23.7 19.07 21.53 31.38 41.23 56.59
supply_max_A | 153 | //31.38 | 1e-3 | Table 33 | Run mode from Flash in single bank, instruction cache on, range 0, 110 MHz, all peripherals disabled, 85 C | 110 MHz 16.7 17.3 18.7 20.5 23.7 19.07 21.53 31.38 41.23 56.59
''','The supply current depends on the clock, the voltage range, the enabled peripherals and the temperature. '+OFF+' With an external switching converter for the core supply it is 11.21 mA typical (Table 36).','Run mode typical as the nominal value, the run mode maximum at 85 C as the high end, both at the highest clock with the peripherals disabled.')
st('stm32f405v-z','STM32F405RG/VG/ZG/OE/OG','(?<!FEATHER_)STM32F405','st-stm32f405','DocID022152 Rev 4','''
supply_A     | 83 | /87/ | 1e-3 | Table 20 | Run mode from Flash, ART accelerator on, 168 MHz, all peripherals enabled | 168 MHz 87 102 109
supply_min_A | 83 | /40/ | 1e-3 | Table 20 | Run mode from Flash, ART accelerator on, 168 MHz, all peripherals disabled | 168 MHz 40 54 61
supply_max_A | 83 | //102 | 1e-3 | Table 20 | Run mode from Flash, ART accelerator on, 168 MHz, all peripherals enabled, 85 C | 168 MHz 87 102 109
supply_V     | 77 | 1.8//3.6 | 1 | general operating conditions | VDD operating voltage (1.7 V with an external supply supervisor and a reduced temperature range) | VDD Standard operating voltage 1.8(2) 3.6 V
tj_limit_C   | 77 | //125 | 1 | Table 13 | maximum junction temperature | TJ Maximum junction temperature 125 °C
theta_ja_K_W | 169 | /46/ | 1 | Table 96 | junction to ambient, the LQFP64 package (R types) only; 38 to 43 K/W in the others | Thermal resistance junction-ambient 46 LQFP64 - 10 × 10 mm / 0.5 mm pitch
''','The supply current depends on the clock, the enabled peripherals and the temperature.',BOTH,'An internal regulator makes the core supply; its capacitors are on the VCAP pins.')
S8='The sheet prints it with the peripherals disabled only.'
S8N='An internal regulator makes the core supply; its capacitor is on the VCAP pin.'
st('stm8s105','STM8S105C4/C6/K4/K6/S4/S6','STM8S105','st-stm8s105','DocID14771 Rev 13','''
supply_A     | 47 | /7.0/ | 1e-3 | Table 21 | Run mode from Flash, internal 16 MHz oscillator, fCPU = 16 MHz, VDD = 5 V, all peripherals disabled | HSI RC osc. 7.0 8.0
supply_min_A | 49 | /1.5/ | 1e-3 | Table 23 | wait mode, internal 16 MHz oscillator, fMASTER = 16 MHz, VDD = 5 V, all peripherals disabled | HSI RC osc. 1.5 1.9
supply_max_A | 47 | //8.0 | 1e-3 | Table 21 | Run mode from Flash, internal 16 MHz oscillator, fCPU = 16 MHz, VDD = 5 V, all peripherals disabled, maximum | HSI RC osc. 7.0 8.0
clock_max_kHz| 45 | //16 | 1e3 | general operating conditions | internal CPU clock fCPU | fCPU Internal CPU clock 0 16 MHz
''','With a 16 MHz crystal 7.7 mA typical. '+S8,'Internal oscillator at 16 MHz: run mode typical as the nominal value, its maximum as the high end, wait mode typical as the low end.',S8N)
st('stm8s001','STM8S001J3','STM8S001','st-stm8s001','DocID030584 Rev 2','''
supply_A     | 44 | /3.7/ | 1e-3 | Table 19 | Run mode from Flash, internal 16 MHz oscillator, fCPU = 16 MHz, VDD = 5 V, all peripherals disabled | HSI RC osc.(16 MHz) 3.7 4.5
supply_min_A | 44 | /0.84/ | 1e-3 | Table 19 | Run mode from Flash, fCPU = 2 MHz (the clock after reset), VDD = 5 V, all peripherals disabled | HSI RC osc. (16 MHz/8)(2) 0.84 1.05
supply_max_A | 44 | //4.75 | 1e-3 | Table 19 | Run mode from Flash, external 16 MHz clock, fCPU = 16 MHz, VDD = 5 V, all peripherals disabled | HSE user ext. clock (16 MHz) 4.3 4.75
supply_V     | 42 | 2.95//5.5 | 1 | general operating conditions | VDD operating voltage | VDD Standard operating voltage - 2.95 5.5 V
clock_max_kHz| 42 | //16 | 1e3 | general operating conditions | internal CPU clock fCPU | fCPU Internal CPU clock frequency - 0 16 MHz
''',S8,'Internal oscillator at 16 MHz as the nominal value, the 2 MHz clock after reset as the low end, the largest maximum as the high end.',S8N)
st('stm32f413','STM32F413xG/xH','STM32F413','st-stm32f413','DocID029162 Rev 6','''
supply_A     | 91 | /30.7/ | 1e-3 | Table 26 | Run mode from Flash, ART accelerator on, 100 MHz, VDD = 3.6 V, all peripherals enabled | 100 30.7 32.85(4) 33.30 35.37 39.08
supply_min_A | 91 | /13.1/ | 1e-3 | Table 26 | Run mode from Flash, ART accelerator on, 100 MHz, VDD = 3.6 V, all peripherals disabled | in Run mode 100 13.1 14.36 15.33 17.25 20.98
supply_max_A | 91 | //33.30 | 1e-3 | Table 26 | Run mode from Flash, ART accelerator on, 100 MHz, VDD = 3.6 V, all peripherals enabled, 85 C | 100 30.7 32.85(4) 33.30 35.37 39.08
supply_V     | 82 | 1.7//3.6 | 1 | general operating conditions | VDD operating voltage | VDD Standard operating voltage - 1.7(1) - 3.6 V
''','The supply current depends on the clock, the enabled peripherals and the temperature.',BOTH,'An internal regulator makes the core supply; its capacitors are on the VCAP pins.')
st('stm32f777','STM32F777xx','STM32F777','st-stm32f777','DocID028294 Rev 6','''
supply_A     | 119 | /190/ | 1e-3 | Table 26 | Run mode from Flash in single bank, ART accelerator on, 216 MHz, all peripherals enabled | 216 190 219 255 -
supply_min_A | 119 | /92/ | 1e-3 | Table 26 | Run mode from Flash in single bank, ART accelerator on, 216 MHz, all peripherals disabled | RUN mode 216 92 104 150 -
supply_max_A | 119 | //255 | 1e-3 | Table 26 | Run mode from Flash in single bank, ART accelerator on, 216 MHz, all peripherals enabled, 85 C | 216 190 219 255 -
''','The supply current depends on the clock, the enabled peripherals and the temperature.',BOTH,'An internal regulator makes the core supply; its capacitors are on the VCAP pins.')
st72('stm32f303x6-x8','STM32F303x6/x8','STM32F303[KCR][68]','st-stm32f303k8','DocID025083 Rev 5',72,(53,'Table 26','72 MHz 71.4 77.9 79.1 80.0 27.1 32.2 32.4 32.4','71.4','27.1'),(53,'Table 26','72 MHz 71.4 77.9 79.1 80.0 27.1 32.2 32.4 32.4','79.1'),
 'clock_max_kHz| 49 | //72 | 1e3 | general operating conditions | core and bus clock fHCLK | fHCLK Internal AHB clock frequency - 0 72','The values are at VDD = 3.6 V.')
st('stm32g081','STM32G081xB','STM32G081','st-stm32g081','DS12231 Rev 3','''
supply_A     | 60 | /6.3/ | 1e-3 | Table 25 | Run mode from Flash, cache on, range 1, 64 MHz, all peripherals disabled | 64 MHz 6.3 6.4 6.8 6.7 7.0 7.7
supply_min_A | 62 | /1.8/ | 1e-3 | Table 27 | Sleep mode, Flash on, range 1, 64 MHz, all peripherals disabled | 64 MHz 1.8 1.9 2.1 1.8 2.1 2.9
supply_max_A | 60 | //7.0 | 1e-3 | Table 25 | Run mode from Flash, cache on, range 1, 64 MHz, all peripherals disabled, 85 C | 64 MHz 6.3 6.4 6.8 6.7 7.0 7.7
supply_V     | 56 | 1.7//3.6 | 1 | general operating conditions | VDD operating voltage | VDD Standard operating voltage - 1.7(1) 3.6 V
clock_max_kHz| 56 | //64 | 1e3 | general operating conditions | core and bus clock fHCLK | fHCLK Internal AHB clock frequency - 0 64
''','The supply current depends on the clock, the voltage range, the enabled peripherals and the temperature. '+OFF,SLEEP)
st('stm32c011','STM32C011x4/x6','STM32C011','st-stm32c011','DS13866 Rev 3','''
supply_A     | 42 | /3.40/ | 1e-3 | Table 27 | Run mode from Flash, internal 48 MHz oscillator, 48 MHz, all peripherals disabled | 48 MHz 3.40 3.50 3.55 3.60 3.90 4.10 4.40 4.90
supply_min_A | 46 | /1.20/ | 1e-3 | Table 30 | Sleep mode, Flash on, internal 48 MHz oscillator, 48 MHz, all peripherals disabled | 48 MHz 1.20 1.20 1.25 1.35 1.50 1.70 2.00 2.50
supply_max_A | 42 | //4.10 | 1e-3 | Table 27 | Run mode from Flash, internal 48 MHz oscillator, 48 MHz, all peripherals disabled, 85 C | 48 MHz 3.40 3.50 3.55 3.60 3.90 4.10 4.40 4.90
supply_V     | 39 | 2.0//3.6 | 1 | general operating conditions | VDD operating voltage | Standard operating voltage - 2.0 3.6 V
''','The supply current depends on the clock, the enabled peripherals and the temperature. '+OFF,SLEEP)
st('stm32l4p5','STM32L4P5xE/xG','STM32L4P5','st-stm32l4p5','DS12903 Rev 3','''
supply_A     | 145 | /17.50/ | 1e-3 | Table 25 | Run mode from Flash in single bank, cache on, range 1 boost, 120 MHz, all peripherals disabled | 120 MHz 17.50 18.00 19.50 21.50 25.00 21 23 26 30 38
supply_min_A | 162 | /4.70/ | 1e-3 | Table 41 | Sleep mode, Flash on, range 1 boost, 120 MHz, all peripherals disabled | 120 MHz 4.70 5.20 6.55 8.50 12.00 4.8 6 8.7 13 21
supply_max_A | 145 | //26 | 1e-3 | Table 25 | Run mode from Flash in single bank, cache on, range 1 boost, 120 MHz, all peripherals disabled, 85 C | 120 MHz 17.50 18.00 19.50 21.50 25.00 21 23 26 30 38
clock_max_kHz| 138 | //120 | 1e3 | general operating conditions | core and bus clock fHCLK | fHCLK Internal AHB clock frequency - 0 120
''','The supply current depends on the clock, the voltage range, the enabled peripherals and the temperature. '+OFF,SLEEP)
st('stm32l010x4','STM32L010F4/K4','STM32L010[FK]4','st-stm32l010','DS12323 Rev 3','''
supply_A     | 43 | /5.3/ | 1e-3 | Table 19 | Run mode from Flash, external clock with PLL, range 1, 32 MHz, all peripherals disabled | 32 5.3 6.5
supply_min_A | 46 | /1350/ | 1e-6 | Table 23 | Sleep mode, Flash off, external clock with PLL, range 1, 32 MHz, all peripherals disabled | 32 1350 1600
supply_max_A | 43 | //6.5 | 1e-3 | Table 19 | Run mode from Flash, external clock with PLL, range 1, 32 MHz, all peripherals disabled, maximum | 32 5.3 6.5
supply_V     | 40 | 1.8//3.6 | 1 | general operating conditions | VDD operating voltage | VDD Standard operating voltage - 1.8 3.6 V
clock_max_kHz| 40 | //32 | 1e3 | general operating conditions | core and bus clock fHCLK | fHCLK Internal AHB clock frequency - 0 32
''','The supply current depends on the clock, the voltage range, the enabled peripherals and the temperature. '+OFF,'Sleep mode typical as the low end, run mode typical as the nominal value, the run mode maximum as the high end, all at the highest clock.')
st('stm8l051','STM8L051F3','STM8L051','st-stm8l051','DocID023465 Rev 2','''
supply_A     | 51 | /3.8/ | 1e-3 | Table 17 | Run mode from Flash, internal 16 MHz oscillator, fCPU = 16 MHz, all peripherals disabled | fCPU = 16 MHz 3.8 4.60 4.75
supply_min_A | 53 | /0.79/ | 1e-3 | Table 18 | wait mode, internal 16 MHz oscillator, fCPU = 16 MHz, all peripherals disabled | fCPU = 16 MHz 0.79 0.84 0.86
supply_max_A | 51 | //4.75 | 1e-3 | Table 17 | Run mode from Flash, internal 16 MHz oscillator, fCPU = 16 MHz, all peripherals disabled, 85 C | fCPU = 16 MHz 3.8 4.60 4.75
''','The current is about 195 uA per MHz plus 440 uA. After reset the core runs at a lower clock and draws less. '+S8,'Internal oscillator at 16 MHz: run mode typical as the nominal value, its 85 C maximum as the high end, wait mode typical as the low end.')
avr('pic18f2455-4550','PIC18F2455/2550/4455/4550','PIC18L?F[24](455|550)','mchp-pic18f4550','DS39632E','''
supply_A     | 375 | /25/ | 1e-3 | supply current table | PRI_RUN, 48 MHz external clock, VDD = 5.0 V, 25 C | 25 50 mA +25°C VDD = 5.0V
supply_min_A | 376 | /10.0/ | 1e-3 | supply current table | PRI_IDLE, 48 MHz external clock, VDD = 5.0 V, 25 C | 10.0 21 mA +25°C VDD = 5.0V
supply_max_A | 375 | //50 | 1e-3 | supply current table | PRI_RUN, 48 MHz external clock, VDD = 5.0 V, 25 C, maximum | 25 50 mA +25°C VDD = 5.0V
''','At 4 MHz 2.6 mA typical, 6 mA maximum. The USB transceiver and its pull-up add to it.',PIC_USED.format('48 MHz idle mode'),'An on-chip 3.3 V regulator feeds the USB transceiver; its capacitor is on VUSB.')
avr('pic16f145x','PIC16F1454/1455/1459','PIC16L?F145[459]','mchp-pic16f1459','DS40001639C','''
supply_A     | 347 | /1700/ | 1e-6 | supply current table, D021 | 20 MHz crystal, VDD = 5.0 V | — 1700 2195
supply_min_A | 346 | /730/ | 1e-6 | supply current table, D017 | 8 MHz from the internal oscillator, VDD = 5.0 V | — 730 1200
supply_max_A | 347 | //2195 | 1e-6 | supply current table, D021 | 20 MHz crystal, VDD = 5.0 V | — 1700 2195
''','The part runs up to 48 MHz (with USB), where it draws more than the table prints. '+PIC,'The highest printed clock, 20 MHz: typical as the nominal value, maximum as the high end; 8 MHz as the low end.','An on-chip 3.3 V regulator feeds the USB transceiver; its capacitor is on VUSB3V3.')
avr('pic16f88x','PIC16F882/883/884/886/887','PIC16F88[23467]','mchp-pic16f886','DS40001291H','''
supply_A     | 242 | /4.0/ | 1e-3 | supply current table, D019 | 20 MHz crystal, VDD = 5.0 V | — 4.0 4.8 mA 5.0
supply_min_A | 242 | /1.13/ | 1e-3 | supply current table, D016 | 4 MHz from the internal oscillator, VDD = 5.0 V | — 1.13 1.6 mA 5.0
supply_max_A | 242 | //4.8 | 1e-3 | supply current table, D019 | 20 MHz crystal, VDD = 5.0 V | — 4.0 4.8 mA 5.0
''',PIC,PIC_USED.format('4 MHz clock'))
for name,mpn,match,sheet,rev,page,cond,active,idle,extra in (
 ('atmega32a','ATmega32A','ATmega32A','mchp-atmega32a-ds40002072a','DS40002072A',287,'8MHz',('7.5','15'),('2.8','8'),'The part runs up to 16 MHz, where it draws more than the table prints.'),):
    avr(name,mpn,match,sheet,rev,f'''
supply_A     | {page} | /{active[0]}/ | 1e-3 | DC characteristics, ICC | active, 8 MHz, VCC = 5 V | Active {cond}, VCC = 5V {' '.join(active)}
supply_min_A | {page} | /{idle[0]}/ | 1e-3 | DC characteristics, ICC | idle, 8 MHz, VCC = 5 V | Idle {cond}, VCC = 5V {' '.join(idle)}
supply_max_A | {page} | //{active[1]} | 1e-3 | DC characteristics, ICC | active, 8 MHz, VCC = 5 V, -40 to 85 C | Active {cond}, VCC = 5V {' '.join(active)}
''',extra,AVRMAX)
avr('pic12f1822-16f1823','PIC12F1822/PIC16F1823','PIC1[26]L?F182[23]','mchp-pic12f1822','DS41413C_CN','''
supply_A     | 347 | /2.3/ | 1e-3 | supply current table, D019 | 32 MHz from the internal oscillator with PLL, VDD = 5.0 V | — 2.3 3.6 mA 5.0
supply_min_A | 347 | /1.5/ | 1e-3 | supply current table, D018 | 16 MHz from the internal oscillator, VDD = 5.0 V | — 1.5 2.0 mA 5.0
supply_max_A | 347 | //3.6 | 1e-3 | supply current table, D019 | 32 MHz from the internal oscillator with PLL, VDD = 5.0 V | — 2.3 3.6 mA 5.0
''','The values are from the Chinese edition of the sheet. '+PIC,PIC_USED.format('16 MHz clock'))
avr('attiny816','ATtiny816','ATtiny816','mchp-attiny816','DS40001913A','''
supply_A     | 421 | /9.6/ | 1e-3 | power consumption for ATtiny816 | active, 20 MHz, VDD = 5 V, peripherals disabled | CLK_CPU=20MHz (OSC20M) VDD=5V 9.6
supply_min_A | 422 | /4.2/ | 1e-3 | power consumption for ATtiny816 | idle, 20 MHz, VDD = 5 V, peripherals disabled | CLK_CPU=20MHz (OSC20M) VDD=5V 4.2
supply_V     | 419 | 1.8//5.5 | 1 | general operating ratings | operating supply voltage | VDD Operating Supply Voltage 1.8(2) 5.5 V
rise_time_ns | 428 | /2.5/ | 1 | I/O pin characteristics, tRISE | output rise time, VDD = 3.0 V | tRISE Rise time VDD=3.0V, - 2.5 - ns
''',AVR_TYP+' At 10 MHz 5.1 mA at 5 V. The sheet is a preliminary edition.',AVR_USED)
avr('pic18f25k80-26k80','PIC18F25K80/26K80/45K80/46K80/65K80/66K80','PIC18L?F[246][56]K80','mchp-pic18f26k80','DS39977C','''
supply_A     | 554 | /8/ | 1e-3 | supply current table | PRI_RUN, 64 MHz with PLL, VDD = 5 V, on-chip regulator on, 25 C | 8 12 mA +25°C VDD = 5V(5) 8 12 mA +60°C
supply_min_A | 554 | /2.2/ | 1e-3 | supply current table | PRI_RUN, 16 MHz with PLL, VDD = 5 V, on-chip regulator on, 25 C | 2.2 6 mA +25°C VDD = 5V(5) 2.2 6 mA +60°C
supply_max_A | 554 | //12 | 1e-3 | supply current table | PRI_RUN, 64 MHz with PLL, VDD = 5 V, on-chip regulator on, 85 C | VDD = 5V(5) 8 12 mA +60°C Regulator Enabled 8 12 mA +85°C
''','The sheet is a preliminary edition (2011). The LF types have no on-chip regulator and take at most 3.6 V: 7 mA typical, 11 mA maximum at 64 MHz. '+PIC,PIC_USED.format('16 MHz clock'),'The core supply of the F types comes from an on-chip regulator; its capacitor is on VDDCORE/VCAP.')
avr('pic16f15354-55','PIC16F15354/PIC16F15355','PIC16L?F1535[45]','mchp-pic16f15355','DS40001853C','''
supply_A     | 475 | /2.7/ | 1e-3 | supply current table, D102 | 32 MHz from the internal oscillator with PLL, VDD = 3.0 V | D102 IDDHFOPLL HFINTOSC = 32 MHz — 2.7 3.7 mA 3.0V
supply_min_A | 475 | /1.5/ | 1e-3 | supply current table, D101 | 16 MHz from the internal oscillator, VDD = 3.0 V | D101 IDDHFO16 HFINTOSC = 16 MHz — 1.5 2.3 mA 3.0V
supply_max_A | 475 | //3.7 | 1e-3 | supply current table, D102 | 32 MHz from the internal oscillator with PLL, VDD = 3.0 V | D102 IDDHFOPLL HFINTOSC = 32 MHz — 2.7 3.7 mA 3.0V
''',PIC,PIC_USED.format('16 MHz clock'))
SAMT='The sheet prints typical values only, with the peripheral clocks off: no maximum is recorded, and each running peripheral adds to them (their table gives uA/MHz).'
SAMU='CoreMark from Flash at the highest clock as the nominal value; a 24 MHz clock as the low end; no value of the sheet stands for the busiest state, so none is given.'
SAMN='The core supply is made by an on-chip regulator (VDDOUT to VDDCORE).'
avr('atsam4s16-s8','ATSAM4S8/ATSAM4S16','(AT)?SAM4S(8|16)','mchp-atsam4s','Atmel-11100K-ATARM-SAM4S-Datasheet_09-Jun-15','''
supply_A     | 1158 | /28.8/ | 1e-3 | Table 44-22 | active, CoreMark from Flash with 128-bit access, 120 MHz, 3.3 V with the internal regulator, total current AMP2 | 120 24.9 28.8 18 21.4 19.6
supply_min_A | 1158 | /7.7/ | 1e-3 | Table 44-22 | active, CoreMark from Flash with 128-bit access, 24 MHz, 3.3 V with the internal regulator, total current AMP2 | 24 6.0 7.7 5.8 7.5 4.1
''',SAMT,SAMU,SAMN)
avr('atsam4s4-s2','ATSAM4S2/ATSAM4S4','(AT)?SAM4S[24][ABC]','mchp-atsam4s','Atmel-11100K-ATARM-SAM4S-Datasheet_09-Jun-15','''
supply_A     | 1158 | /21.2/ | 1e-3 | Table 44-21 | active, CoreMark from Flash with 128-bit access, 120 MHz, 3.3 V with the internal regulator, total current AMP2 | 120 17.7 21.2 12.8 16.4 16.2
supply_min_A | 1158 | /8.3/ | 1e-3 | Table 44-21 | active, CoreMark from Flash with 128-bit access, 24 MHz, 3.3 V with the internal regulator, total current AMP2 | 24 6.0 8.3 5.2 7.4 3.9
''',SAMT,SAMU,SAMN)
avr('atsam4e','ATSAM4E8/ATSAM4E16','(AT)?SAM4E(8|16)','mchp-atsam4e','Atmel-11157H-ATARM-SAM4E16-SAM4E8-Datasheet_31-Mar-16','''
supply_A     | 1366 | /22.6/ | 1e-3 | Table 46-14 | active, CoreMark from Flash with the cache on, 120 MHz, total current with the internal regulator | 120 22.6 22.6 29.2 22.3 19.5
supply_min_A | 1366 | /5.8/ | 1e-3 | Table 46-14 | active, CoreMark from Flash with the cache on, 24 MHz, total current with the internal regulator | 24 5.8 5.8 9.3 9.2 5.2
''',SAMT+' With the cache off it is 29.2 mA at 120 MHz.',SAMU,SAMN)
for name,mpn,match,tab,page in (('atsamv7x','ATSAMV70/ATSAMV71','(AT)?SAMV7[01]','Table 57-17',1788),('atsame70-s70','ATSAME70/ATSAMS70','(AT)?SAM[ES]70','Table 58-17',1835)):
    avr(name,mpn,match,'mchp-atsamv71','DS60001527G',f'''
supply_A     | {page} | /90/ | 1e-3 | {tab} | active, CoreMark from Flash with the cache on, core at 300 MHz and bus at 150 MHz, 3.3 V with the internal regulator, total current AMP2 | 300/150 90 57 83
supply_min_A | {page} | /10/ | 1e-3 | {tab} | active, CoreMark from Flash with the cache on, 24 MHz, 3.3 V with the internal regulator, total current AMP2 | 24/24 10 8 9
''',SAMT,SAMU,SAMN)
R('da14531mod','DA14531MOD','Renesas (Dialog)','module','DA14531-?MOD','dialog-da14531mod','Revision 2.3','''
supply_A     | 11 | /2.3/ | 1e-3 | Table 4, IBAT_RF_RX | whole module, continuous receive, Flash asleep, converter on, VBAT = 3 V | IBAT_RF_RX battery supply current sleep mode; DCDC 2.3 mA
supply_min_A | 10 | /0.4/ | 1e-3 | Table 4, IBAT_ACTIVE | whole module, core running CoreMark from RAM at 16 MHz, radio off, VBAT = 3 V | IBAT_ACTIVE CPU running CoreMark from 0.4 mA
supply_max_A | 11 | /4.3/ | 1e-3 | Table 4, IBAT_RF_TX_+3dBm | whole module, continuous transmit at 2.5 dBm, Flash asleep, converter on, VBAT = 3 V | battery supply current 4.3 mA
''','The sheet is a preliminary edition; it prints typical values only. It does not say whether the core runs in the radio states; running it would add up to 0.4 mA (4.7 mA transmitting).','Core running with the radio off as the low end, the receiver as the nominal value, the transmitter at 2.5 dBm as the high end.')
R('nrf9151','nRF9151','Nordic Semiconductor','module','nRF9151(?!-?DK)','nordic-nrf9151','v1.1','''
supply_A     | 65 | /125/ | 1e-3 | Cat-M1 radio resource control mode, IRMC_23DBM | average with Cat-M1 at 23 dBm, one resource block, the band of the largest value (B20) | Pout 23 dBm, QPSK, 1RB, 5MHz, RMC settings as per 3GPP TS 36.521-1 Annex A.2 115 125 120 120 mA
supply_min_A | 62 | /2.7/ | 1e-3 | CPU current, ICPU0_FLASH | core running CoreMark at 64 MHz from Flash, modem off | CPU running CoreMark @64 MHz from flash, clock = HFINT, cache enabled 2.7 mA
supply_max_A | 65 | /240/ | 1e-3 | Cat-NB1 radio resource control mode, IRMC_23DBM | average with Cat-NB1 at 23 dBm, transmitting 80 % of the time, the band of the largest value (B20) | TX 80% RX 10%, RMC settings as per 3GPP TS 36.101 Annex A.2.4 215 240 235 230 mA
+supply_max_A| 62 | /2.7/ | 1e-3 | CPU current, ICPU0_FLASH | core running CoreMark at 64 MHz from Flash | CPU running CoreMark @64 MHz from flash, clock = HFINT, cache enabled 2.7 mA
''','The modem values are typical averages over the radio frame; the bursts of one transmission are higher, and the sheet prints none for LTE. They hold the application core idle.','Core running with the modem off as the low end, Cat-M1 at full power as the nominal value, Cat-NB1 at full power and 80 % transmission together with the running core as the high end.')
avr('atsamd09','ATSAMD09C13/ATSAMD09D14','(AT)?SAMD09','mchp-atsamd09-full','Atmel-42414G-SAM-D09-Datasheet_09/2016','''
supply_A     | 652 | /3.95/ | 1e-3 | Table 30-7 | active, CoreMark from Flash, 48 MHz, 3.3 V, 25 C | 25°C 3.3V 3.95 4.04
supply_min_A | 652 | /1.81/ | 1e-3 | Table 30-7 | IDLE0, 48 MHz, 3.3 V, 25 C | 25°C 3.3V 1.81 1.89
supply_max_A | 652 | //4.07 | 1e-3 | Table 30-7 | active, CoreMark from Flash, 48 MHz, 3.3 V, 85 C | 85°C 3.3V 3.98 4.07
''','The values are with the peripheral clocks the sheet lists; each further peripheral adds to them.','Idle typical as the low end, running CoreMark typical as the nominal value, its 85 C maximum as the high end.')
avr('atsam3s','ATSAM3S1/ATSAM3S2/ATSAM3S4','(AT(91)?)?SAM3S[124X][ABC]','mchp-atsam3s-full','6500E–ATARM–11-Feb-13','''
supply_A     | 1015 | /38.24/ | 1e-3 | Table 42-16 | active, from Flash with 128-bit access, 64 MHz, 3.3 V with the internal regulator, total current AMP2 | 64 35.92 38.24
supply_min_A | 1015 | /13.78/ | 1e-3 | Table 42-17 | active, from Flash with 128-bit access, 12 MHz fast RC oscillator, 3.3 V with the internal regulator, total current AMP2 | 12 13.66 13.78
''',SAMT+' The values are of revision A of the chip; the SAM3S1 of revision B draws less.','The highest clock as the nominal value; the 12 MHz internal oscillator as the low end; no value of the sheet stands for the busiest state, so none is given.',SAMN)
R('nrf8001','nRF8001','Nordic Semiconductor','ic','nRF8001(?!-?DK)','nordic-nrf8001','1.3','''
supply_A     | 37 | /11.1/ | 1e-3 | Table 15, IRX_DC | receiver active, DC/DC converter on | IRX_DC Peak current, receiver active I 2 11.1 mA
supply_min_A | 37 | /5/ | 1e-3 | Table 15, IMCU_HOST_DC | host processing, radio off, DC/DC converter on | IMCU_HOST_DC Peak current for host processing I 6 5 mA
supply_max_A | 36 | /14.6/ | 1e-3 | Table 14, IRX | receiver active, DC/DC converter off | IRX Peak current, receiver active IV 2 14.6 mA
''','The sheet prints nominal peak currents, no maximum; the average over the connection interval is far lower. Transmitting at 0 dBm takes 9.7 mA with the converter and 12.7 mA without.','Host processing as the low end, the receiver with the converter on as the nominal value, the receiver with the converter off as the high end.',('The on-chip DC/DC converter needs external inductors.',))
R('efm32pg12','EFM32PG12B','Silicon Labs','mcu','EFM32PG12','silabs-efm32pg12','Rev. 1.1','''
supply_A     | 22 | /124/ | 38*1e-6 | Table 4.5, IACTIVE | active (EM0), CoreMark from Flash, 38 MHz, 3.3 V without the DC-DC converter, peripherals disabled; 124 uA/MHz x 38 MHz | 38 MHz HFRCO, CPU running — 124
supply_min_A | 22 | /50/ | 38*1e-6 | Table 4.5, IEM1 | sleep (EM1), 38 MHz, 3.3 V without the DC-DC converter, peripherals disabled; 50 uA/MHz x 38 MHz | 38 MHz HFRCO — 50 54
''','The sheet prints a maximum only for a while loop (105 uA/MHz), below its typical CoreMark value, so none is recorded. The enabled peripherals add to it, and with the on-chip DC-DC converter the current from 3.3 V is lower.','Sleep typical as the low end, CoreMark typical as the nominal value; no value of the sheet stands for the busiest state, so none is given.',('The core supply can come from the on-chip DC-DC converter with an external inductor.',))
st72('stm32f103xc-xe','STM32F103RC/RD/RE/VC/VD/VE/ZC/ZD/ZE','STM32F103([VZ][CDEX]|R[CDE])','st-stm32f103ze','Doc ID 14611 Rev 8',72,(52,'Table 18','72 MHz 51 30.5','51','30.5'),(45,'Table 14','72 MHz 69 70','69'),
 'supply_V     | 42 | 2//3.6 | 1 | general operating conditions | VDD operating voltage | VDD Standard operating voltage 2 3.6 V\nclock_max_kHz| 42 | //72 | 1e3 | general operating conditions | core and bus clock fHCLK | fHCLK Internal AHB clock frequency 0 72'
 '\ntj_limit_C   | 42 | //150 | 1 | Table 9 | maximum junction temperature; operation up to 105 C with suffix 6 and 125 C with suffix 7 | TJ Maximum junction temperature 150 °C'
 '\ntheta_ja_K_W | 120 | /45/ | 1 | package thermal characteristics | junction to ambient, the LQFP64 package (R types) only; 30 to 50 K/W in the others | Thermal resistance junction-ambient 45 LQFP64 - 10 × 10 mm / 0.5 mm pitch')
st('stm32h753','STM32H753xI','STM32H753(?!-EV|I-EV)','st-stm32h753','DS12117 Rev 7','''
supply_A     | 221 | /220/ | 1e-3 | Table 129 | revision V, run mode from Flash, cache on, LDO regulator, VOS0, 480 MHz, all peripherals enabled | Run mode 480 220 342 436 546 -
supply_min_A | 221 | /110/ | 1e-3 | Table 129 | revision V, run mode from Flash, cache on, LDO regulator, VOS0, 480 MHz, all peripherals disabled | 480 110 222 304 388 -
supply_max_A | 221 | //436 | 1e-3 | Table 129 | revision V, run mode from Flash, cache on, LDO regulator, VOS0, 480 MHz, all peripherals enabled, TJ = 85 C | Run mode 480 220 342 436 546 -
''','The supply current depends on the clock, the enabled peripherals and the temperature. The values are of silicon revision V; revision Y runs up to 400 MHz (160 mA typical, 400 mA maximum at 85 C).',BOTH,'The core supply is made inside by an LDO; its capacitors are on the VCAP pins.')
st('stm32f205-f207','STM32F205xx/STM32F207xx','STM32F20[57]','st-stm32f205','DocID15818 Rev 15','''
supply_A     | 79 | /49/ | 1e-3 | Table 20 | Run mode from Flash, ART accelerator on, 120 MHz, all peripherals enabled | 120 MHz 49 63 72
supply_min_A | 79 | /21/ | 1e-3 | Table 20 | Run mode from Flash, ART accelerator on, 120 MHz, all peripherals disabled | in Run mode 120 MHz 21 34 44
supply_max_A | 79 | //63 | 1e-3 | Table 20 | Run mode from Flash, ART accelerator on, 120 MHz, all peripherals enabled, 85 C | 120 MHz 49 63 72
''','The supply current depends on the clock, the enabled peripherals and the temperature.',BOTH,'An internal regulator makes the core supply; its capacitors are on the VCAP pins.')
for grade,ma,proof in (('10','50','10 MHz 50 mA'),):
    R(f'z84c00{grade}',f'Z84C00{grade}','Zilog','ic',f'Z84C00{grade}','zilog-z80-databook-1989','Z80 CPU',f'''
supply_A     | 24 | //{ma} | 1e-3 | DC characteristics (Z84C00/CMOS Z80 CPU), ICC1 | power supply current at {int(grade)} MHz, VCC = 5 V, outputs floating | {proof}
''','The sheet prints a maximum only, for each speed grade at its own clock. A board that clocks the part slower draws less. The older NMOS Z80 takes up to 200 mA.','The maximum at the rated clock as the high end.')
st('stm8s103','STM8S103F2/F3/K3','STM8S103','st-stm8s103','DocID15441 Rev 12','''
supply_A     | 56 | /3.7/ | 1e-3 | Table 21 | Run mode from Flash, internal 16 MHz oscillator, fCPU = 16 MHz, VDD = 5 V, all peripherals disabled | HSI RC osc. (16 MHz) 3.7 4.5
supply_min_A | 56 | /0.84/ | 1e-3 | Table 21 | Run mode from Flash, fCPU = 2 MHz (the clock after reset), VDD = 5 V, all peripherals disabled | HSI RC osc. (16 MHz/8)(2) 0.84 1.05
supply_max_A | 56 | //4.75 | 1e-3 | Table 21 | Run mode from Flash, external 16 MHz clock, fCPU = 16 MHz, VDD = 5 V, all peripherals disabled | fCPU = fMASTER = 16 MHz 4.3 4.75
''','With a 16 MHz crystal 4.5 mA typical. '+S8,'Internal oscillator at 16 MHz as the nominal value, the 2 MHz clock after reset as the low end, the largest maximum as the high end.',S8N)
avr('atmega168pb','ATmega168PB','ATmega168PB','mchp-atmega168pb','DS40001909A','''
supply_A     | 345 | /5.0/ | 1e-3 | Table 34-4, ICC | active, 8 MHz, VCC = 5 V | Active 8MHz, VCC = 5V T = 85°C 5.0 9
supply_min_A | 345 | /1.4/ | 1e-3 | Table 34-4, ICC | idle, 8 MHz, VCC = 5 V | Idle 8MHz, VCC = 5V T = 85°C 1.4 2.7
supply_max_A | 345 | //9 | 1e-3 | Table 34-4, ICC | active, 8 MHz, VCC = 5 V, 85 C | Active 8MHz, VCC = 5V T = 85°C 5.0 9
''','The part runs up to 20 MHz, where it draws more than the table prints.',AVRMAX)
wch('ch32v006','CH32V005/CH32V006','CH32V00[56]','wch-ch32v006','V1.8','''
supply_A     | 38 | /3.7/ | 1e-3 | Table 3-6 | run mode from Flash, internal oscillator, 48 MHz, all peripherals enabled | FHCLK = 48MHz 3.7 2.8
supply_min_A | 38 | /2.8/ | 1e-3 | Table 3-6 | run mode from Flash, internal oscillator, 48 MHz, all peripherals disabled | FHCLK = 48MHz 3.7 2.8
supply_max_A | 38 | /4.4/ | 1e-3 | Table 3-6 | run mode from Flash, external clock, 48 MHz, all peripherals enabled | FHCLK = 48MHz 4.4 3.5
''','The sheet prints typical values only.','Internal oscillator at 48 MHz: peripherals disabled as the low end, all enabled as the nominal value; all enabled from an external clock as the high end.')
avr('pic32mx1xx-2xx','PIC32MX1xx/PIC32MX2xx (28 to 44 pins)','PIC32MX[12][1-7]0F','mchp-pic32mx270','DS60001168J','''
supply_A     | 260 | /20/ | 1e-3 | operating current table, DC24 | running, 40 MHz, VDD = 3.3 V | DC24 20 30 mA 40 MHz
supply_min_A | 261 | /7.5/ | 1e-3 | idle current table, DC34a | idle, 40 MHz, VDD = 3.3 V | DC34a 7.5 11 mA 40 MHz
supply_max_A | 260 | //30 | 1e-3 | operating current table, DC24 | running, 40 MHz, VDD = 3.3 V, maximum | DC24 20 30 mA 40 MHz
''','The values are with no peripheral running, from Flash; each running one adds to them. Some types run up to 50 MHz, where they draw more than the table prints.','The highest printed clock: running typical as the nominal value, its maximum as the high end, idle typical as the low end.','An on-chip regulator makes the core supply; its capacitor is on VCAP.')
avr('atxmega8e5-32e5','ATxmega8E5/16E5/32E5','ATxmega(8|16|32)E5','mchp-atxmega8e5','Atmel-8153K–AVR-ATxmega8E5-ATxmega16E5-ATxmega32E5_Datasheet–08/2016','''
supply_A     | 73 | /7/ | 1e-3 | Table 36-3 | active, 32 MHz external clock, VCC = 3.0 V | 32MHz, Ext. Clk VCC = 3.0V 7 10
supply_min_A | 73 | /3.5/ | 1e-3 | Table 36-3 | idle, 32 MHz external clock, VCC = 3.0 V | 32MHz, Ext. Clk VCC = 3.0V 3.5 5
supply_max_A | 73 | //10 | 1e-3 | Table 36-3 | active, 32 MHz external clock, VCC = 3.0 V, maximum | 32MHz, Ext. Clk VCC = 3.0V 7 10
''','Each running peripheral module adds its own current (their table follows).','Active mode at 32 MHz and 3.0 V: typical as the nominal value, maximum as the high end; idle typical as the low end.')
avr('attiny162x','ATtiny1624/1626/1627','ATtiny162[467]','mchp-attiny1624','DS40002234B','''
supply_A     | 477 | /9.1/ | 1e-3 | Table 33-5 | active, 20 MHz, VDD = 5 V, peripherals disabled | CLK_CPU = 20 MHz VDD = 5V - 9.1 - mA
supply_min_A | 477 | /2.4/ | 1e-3 | Table 33-5 | idle, 20 MHz, VDD = 5 V, peripherals disabled | CLK_CPU = 20 MHz VDD = 5V - 2.4 3.6(1) mA
''',AVR_TYP+' At 10 MHz: 4.9 mA at 5 V, 2.8 mA at 3 V.',AVR_USED)
lpc('lpc804','LPC804','LPC804','nxp-lpc804','Rev. 2.1 — 25 July 2023','''
supply_A     | 43 | /1.3/ | 1e-3 | Table 12 | active, while(1) loop from Flash, 15 MHz, VDD = 3.3 V, peripherals disabled | system clock = 15 MHz [3][4][5][6] - 1.3 - mA
supply_min_A | 43 | /0.6/ | 1e-3 | Table 12 | sleep mode, 15 MHz, VDD = 3.3 V, peripherals disabled | system clock = 15 MHz [3][4] - 0.6 - mA
''')
R('cy8c58lp','CY8C58xx (PSoC 5LP)','Infineon (Cypress)','mcu','CY8C58[68]8','cypress-cy8c5868','001-84932 Rev. *N','''
supply_A     | 69 | /22/ | 1e-3 | Table 11-2, IDD active mode | running from Flash, 80 MHz with PLL, VDDX = 2.7 to 5.5 V, 25 C | FCPU = 80 MHz, IMO T = 25 °C – 22 25.5
supply_min_A | 69 | /3.1/ | 1e-3 | Table 11-2, IDD active mode | running from Flash, 6 MHz, VDDX = 2.7 to 5.5 V, 25 C | FCPU = 6 MHz T = 25 °C – 3.1 5
supply_max_A | 69 | //30 | 1e-3 | Table 11-2, IDD active mode | running from Flash, 74 MHz without the PLL, VDDX = 2.7 to 5.5 V, 25 C, maximum | FCPU = 74 MHz T = 25 °C – 26.5 30
''','The values are of the processor, memory and clocks. The configured analogue and digital blocks add their own currents, and the current of loads on the I/O pins is not included.','80 MHz typical as the nominal value, the largest printed maximum (74 MHz) as the high end, 6 MHz typical as the low end.',('On-chip regulators make the core supplies; their capacitors are on VCCA and VCCD.',))
CK = 'The supply current depends on the clock, the voltage range, the enabled peripherals and the temperature. '
S32 = 'Sleep mode typical as the low end, run mode typical as the nominal value, the run mode maximum as the high end, all at the highest clock.'
st('stm32l051','STM32L051x6/x8','STM32L051','st-stm32l051','DocID025938 Rev 7','''
supply_A     | 56 | /6.3/ | 1e-3 | Table 27 | Run mode from Flash, external clock with PLL, range 1, 32 MHz, all peripherals disabled | 32 MHz 6.3 6.8
supply_min_A | 59 | /1650/ | 1e-6 | Table 31 | Sleep mode, Flash off, external clock with PLL, range 1, 32 MHz, all peripherals disabled | 32 MHz 1650 1900
supply_max_A | 56 | //6.8 | 1e-3 | Table 27 | Run mode from Flash, external clock with PLL, range 1, 32 MHz, all peripherals disabled, 125 C | 32 MHz 6.3 6.8
clock_max_kHz| 51 | //32 | 1e3 | general operating conditions | core and bus clock fHCLK | fHCLK Internal AHB clock frequency - 0 32
''',CK+OFF,S32)
st('stm32l151-l152xc','STM32L151xC/STM32L152xC','STM32L15[12][CRUV]C','st-stm32l152','DocID022799 Rev 13','''
supply_A     | 61 | /8.25/ | 1e-3 | Table 18 | Run mode from Flash, external clock with PLL, range 1, 32 MHz, all peripherals disabled | 32 MHz 8.25 9.4
supply_min_A | 63 | /1600/ | 1e-6 | Table 20 | Sleep mode, Flash on, external clock with PLL, range 1, 32 MHz, all peripherals disabled | 32 MHz 1600 2100
supply_max_A | 61 | //9.4 | 1e-3 | Table 18 | Run mode from Flash, external clock with PLL, range 1, 32 MHz, all peripherals disabled, maximum | 32 MHz 8.25 9.4
clock_max_kHz| 56 | //32 | 1e3 | general operating conditions | core and bus clock fHCLK | fHCLK Internal AHB clock frequency - 0 32
''',CK+OFF,S32)
st('stm32l475','STM32L475xC/xE/xG','STM32L475','st-stm32l475','DocID027692 Rev 3','''
supply_A     | 95 | /10.2/ | 1e-3 | Table 27 | Run mode from Flash, cache on, range 1, 80 MHz, all peripherals disabled | 80 MHz 10.2 10.3 10.5 10.7 11.1 11.22 11.8 12.1 12.5 13.3
supply_min_A | 100 | /2.96/ | 1e-3 | Table 33 | Sleep mode, Flash on, range 1, 80 MHz, all peripherals disabled | 80 MHz 2.96 3.00 3.13 3.33 3.73 3.26 3.43 3.72 4.13 4.97
supply_max_A | 95 | //12.1 | 1e-3 | Table 27 | Run mode from Flash, cache on, range 1, 80 MHz, all peripherals disabled, 85 C | 80 MHz 10.2 10.3 10.5 10.7 11.1 11.22 11.8 12.1 12.5 13.3
clock_max_kHz| 89 | //80 | 1e3 | general operating conditions | core and bus clock fHCLK | fHCLK Internal AHB clock frequency - 0 80
''',CK+OFF,SLEEP)
st('stm32u585','STM32U585xI','STM32U585','st-stm32u585','DS13086 Rev 8','''
supply_A     | 162 | /13.50/ | 1e-3 | Table 38 | Run mode from Flash, instruction cache on, LDO regulator, range 1, 160 MHz, all peripherals disabled | 160 13.50 14.50 16.00 18.50 23.50 17.00 19.00 26.00 37.00 57.00
supply_min_A | 169 | /4.35/ | 1e-3 | Table 45 | Sleep mode, Flash off, LDO regulator, range 1, 160 MHz, all peripherals disabled | 160 4.35 4.95 6.65 9.10 13.50 6.10 8.10 15.00 26.00 46.00
supply_max_A | 162 | //26.00 | 1e-3 | Table 38 | Run mode from Flash, instruction cache on, LDO regulator, range 1, 160 MHz, all peripherals disabled, 85 C | 160 13.50 14.50 16.00 18.50 23.50 17.00 19.00 26.00 37.00 57.00
''',CK+OFF+' With the on-chip SMPS regulator (order codes with Q) the typical value at VDD = 3.0 V is 7.15 mA.',SLEEP)
st('stm32u083','STM32U083xC','STM32U083','st-stm32u083','DS14463 - Rev 2','''
supply_A     | 49 | /3.75/ | 1e-3 | Table 26 | Run mode from Flash, cache on, external clock, range 1, 48 MHz, all peripherals disabled | 48 MHz 3.75 3.75 3.85 3.95 4.10 4.1 4.15 4.3 4.5 4.9
supply_min_A | 56 | /1.25/ | 1e-3 | Table 35 | Sleep mode, Flash on, external clock, range 1, 48 MHz, all peripherals disabled | 48 MHz 1.25 1.25 1.30 1.40 1.60 1.4 1.4 1.5 1.7 2.05
supply_max_A | 49 | //4.3 | 1e-3 | Table 26 | Run mode from Flash, cache on, external clock, range 1, 48 MHz, all peripherals disabled, 85 C | 48 MHz 3.75 3.75 3.85 3.95 4.10 4.1 4.15 4.3 4.5 4.9
clock_max_kHz| 44 | //56 | 1e3 | general operating conditions | core and bus clock fHCLK | fHCLK Internal AHB clock frequency - 0 56
''',CK+OFF+' The sheet is an early edition (Rev 2, March 2024) whose tables end at 48 MHz; the part runs up to 56 MHz.',SLEEP)
st('stm32l496','STM32L496xE/xG','STM32L496','st-stm32l496','DS11585 Rev 12','''
supply_A     | 133 | /9.44/ | 1e-3 | Table 26 | Run mode from Flash, cache on, range 1, 80 MHz, all peripherals disabled | 80 MHz Run mode 9.44 9.5 9.67 9.93 10.4 10.3 10.4 10.7 11.3 12.4
supply_min_A | 144 | /2.57/ | 1e-3 | Table 41 | Sleep mode, Flash on, range 1, 80 MHz, all peripherals disabled | 80 MHz 2.57 2.62 2.76 3.01 3.53 2.8 2.9 3.2 3.8 4.9
supply_max_A | 133 | //10.7 | 1e-3 | Table 26 | Run mode from Flash, cache on, range 1, 80 MHz, all peripherals disabled, 85 C | 80 MHz Run mode 9.44 9.5 9.67 9.93 10.4 10.3 10.4 10.7 11.3 12.4
clock_max_kHz| 127 | //80 | 1e3 | general operating conditions | core and bus clock fHCLK | fHCLK Internal AHB clock frequency - 0 80
''',CK+OFF+' The P types can take the core supply from an external switching converter.',SLEEP)
st('stm32u385','STM32U385xE/xG','STM32U385','st-stm32u385','DS14830 - Rev 2','''
supply_A     | 97 | /4.85/ | 1e-3 | Table 31 | Run mode from Flash, CoreMark, instruction cache on, LDO regulator, range 1, 96 MHz external clock, all peripherals disabled | 96 4.85 5.25 6.4 8.1 6.3 7.4 11 17
supply_min_A | 101 | /1.5/ | 1e-3 | Table 38 | Sleep mode, Flash off, LDO regulator, range 1, 96 MHz, all peripherals disabled | Range 1 96 1.5 1.9 3.1 4.7 2.5 3.6 7.3 13.0
supply_max_A | 97 | //11 | 1e-3 | Table 31 | Run mode from Flash, CoreMark, instruction cache on, LDO regulator, range 1, 96 MHz external clock, all peripherals disabled, 85 C | 96 4.85 5.25 6.4 8.1 6.3 7.4 11 17
''',CK+OFF+' '+EARLY.format('Rev 2')+' With the on-chip SMPS regulator (order codes with Q) the typical value at VDD = 3.0 V is 1.85 mA.',SLEEP)
for name,mpn,match,sheet,rev,page,tab in (('stm32h7b0','STM32H7B0xB','STM32H7B0','st-stm32h7b0','DS13196 - Rev 3',81,'Table 33'),('stm32h7a3','STM32H7A3xG/xI','STM32H7A3','st-stm32h7a3','DS13195 - Rev 4',98,'Table 35')):
    st(name,mpn,match,sheet,rev,f'''
supply_A     | {page} | /132.5/ | 1e-3 | {tab} | Run mode from Flash, cache on, LDO regulator, VOS0, 280 MHz, all peripherals enabled | 280 132.5 63.5 142 173 195 241
supply_min_A | {page} | /69.0/ | 1e-3 | {tab} | Run mode from Flash, cache on, LDO regulator, VOS0, 280 MHz, all peripherals disabled | 280 69.0 33.5 77 106 128 173
supply_max_A | {page} | //173 | 1e-3 | {tab} | Run mode from Flash, cache on, LDO regulator, VOS0, 280 MHz, all peripherals enabled, TJ = 85 C | 280 132.5 63.5 142 173 195 241
''','The supply current depends on the clock, the enabled peripherals and the temperature. With the on-chip SMPS regulator (order codes with Q) the typical current is 33.5 mA with the peripherals disabled and 63.5 mA with them enabled.',BOTH+' LDO regulator.','The core supply is made inside, by an LDO or, on some order codes, by a switching regulator with an external inductor.')
st72('stm32f334','STM32F334x4/x6/x8','STM32F334','st-stm32f334','DocID025409 Rev 6',72,(59,'Table 30','72 MHz 70.6 25.2','70.6','25.2'),(55,'Table 25','72 MHz 71.4 77.9 79.1 80.0','79.1'))
st('stm32wle5','STM32WLE5x8/xB/xC','STM32WLE5','st-stm32wle5','DS13105 Rev 10','''
supply_A     | 79 | /5.55/ | 1e-3 | Table 36 | processor in Run mode from Flash, CoreMark, 48 MHz, LDO, radio off, all peripherals disabled | 48 5.55 5.65 5.80 5.95 7.40 11.0 14.0
supply_min_A | 85 | /1.70/ | 1e-3 | Table 40 | Sleep mode, Flash on, 48 MHz, LDO, radio off, all peripherals disabled | 48 1.70
supply_max_A | 70 | /120/ | 1e-3 | Table 28 | radio transmitting at +22 dBm with the high-power amplifier, 868 to 915 MHz, VDDRF = 3.3 V | +22 dBm, VDDRF = 3.3 V 120
+supply_max_A| 79 | /5.55/ | 1e-3 | Table 36 | processor in Run mode from Flash, CoreMark, 48 MHz, LDO, all peripherals disabled | 48 5.55
''','The radio current adds to that of the processor: 4.82 mA receiving LoRa (SMPS converter used, 8.90 mA with the LDO) and, transmitting, 23.5 mA at +14 dBm with the low-power amplifier or 120 mA at +22 dBm with the high-power one. With the SMPS converter the processor takes 3.40 mA in the same Run mode.','Sleep mode as the low end, Run mode with the radio off as the nominal value, transmission at +22 dBm together with the Run mode as the high end.','The on-chip SMPS converter needs an external inductor.',kind='ic')
ti('mspm0g350x','MSPM0G3505/G3506/G3507','(?<!LP-)X?MSP?M0G350[567]','ti-mspm0g3507','SLASEX6C',"""
supply_A     | 28 | /8.1/ | 1e-3 | supply current, RUN mode, IDDRUN | CoreMark from Flash, 80 MHz from the PLL, all peripherals disabled, 3.3 V, 25 C | MCLK=SYSPLL, 80MHz 8 8.1 8.2 8.4 8.7
supply_min_A | 28 | /3189/ | 1e-6 | supply current, SLEEP mode, IDDSLEEP | processor halted, 80 MHz from the PLL, all peripherals disabled, 3.3 V, 25 C | MCLK=SYSPLL, 80MHz 3127 3280 3189 3400
supply_V     | 25 | 1.62//3.6 | 1 | recommended operating conditions | VDD supply voltage | VDD Supply voltage 1.62 3.6 V
tj_limit_C   | 25 | //130 | 1 | recommended operating conditions | maximum junction temperature, S version | TJ Max junction temperature, S version 130 °C
theta_ja_K_W | 27 | /78.9/ | 1 | thermal information | junction to ambient, the VSSOP-28 (DGS28) package only | RθJA Junction-to-ambient thermal resistance 78.9 °C/W
theta_jc_top_K_W | 27 | /38.6/ | 1 | thermal information | junction to the top of the case, the VSSOP-28 (DGS28) package only | RθJC(top) Junction-to-case (top) thermal resistance 38.6 °C/W
theta_jb_K_W | 27 | /41.3/ | 1 | thermal information | junction to board, the VSSOP-28 (DGS28) package only | RθJB Junction-to-board thermal resistance 41.3 °C/W
""",'The sheet prints typical values only for the run mode with CoreMark, with the peripherals off; each running peripheral adds to them (the ADC 1.75 mA at 4 MSPS, the DAC 0.4 mA).','Sleep at the highest clock as the low end, CoreMark from Flash as the nominal value; no value of the sheet stands for the busiest state, so none is given.','The name XMSM0G3507 marks a pre-production device of the MSPM0G3507.')
ti('cc1312r','CC1312R','(?<!LAUNCHXL-)CC1312R','ti-cc1312r','SWRS210H',"""
supply_A     | 13 | /5.8/ | 1e-3 | power consumption, radio modes | radio receiving at 868 MHz, VDDS = 3.6 V, DC-DC converter on | Radio receive current, 868 MHz 5.8 mA
supply_min_A | 12 | /2.89/ | 1e-3 | power consumption, power modes | processor active, CoreMark at 48 MHz, radio off | Active 2.89 mA
supply_max_A | 13 | /24.9/ | 1e-3 | power consumption, radio modes | transmitting at +14 dBm, boost mode, 868 MHz | 24.9 mA
""",'Transmitting takes 14.3 mA at +10 dBm. The sheet says that the radio currents include the relevant core and peripheral currents, so the processor is not added.','Processor alone as the low end, receiver on as the nominal value, transmission at +14 dBm as the high end.','An on-chip DC-DC converter with an external inductor on DCDC_SW makes VDDR.',kind='ic')
ti('tm4c1294','TM4C1294NCPDT','(?<!EK-)TM4C1294N','ti-tm4c1294ncpdt','June 18, 2014','''
supply_A     | 1880 | /105.3/ | 1e-3 | Table 27-63, IDD_RUN | run mode from Flash, 120 MHz, all peripherals on with Ethernet MAC and PHY, VDD = 3.3 V, 25 C | 96.4 105.3 107.2 108.7 129.9 140.0
supply_min_A | 1880 | /39.1/ | 1e-3 | Table 27-63, IDD_RUN | run mode from Flash, 120 MHz, all peripherals off, VDD = 3.3 V, 25 C | 35.2 39.1 40.4 41.5 55.8 65.3
supply_max_A | 1880 | //129.9 | 1e-3 | Table 27-63, IDD_RUN | run mode from Flash, 120 MHz, all peripherals on with Ethernet MAC and PHY, VDD = 3.3 V, 85 C | 96.4 105.3 107.2 108.7 129.9 140.0
''','Without the Ethernet PHY the run mode takes 77.8 mA; at 105 C up to 140.0 mA.',BOTH)
ti('msp430fr2x5x','MSP430FR2153/FR2155/FR2353/FR2355','MSP430FR2[13]5[35]','ti-msp430fr2355','SLASEC4D','''
supply_A     | 28 | /3692/ | 1e-6 | active mode supply current, IAM, FRAM(0%) | program in FRAM without cache hits, 24 MHz, 3.0 V, 25 C | 3.0 V, 25°C T 555 3084 3411 3692
supply_min_A | 28 | /1772/ | 1e-6 | active mode supply current, IAM, FRAM(100%) | program in FRAM with 100 % cache hits, 24 MHz, 3.0 V, 25 C | 3.0 V, 25°C T 261 724 1245 1772
''','The sheet prints typical values only, of the processor without the peripherals.','The highest clock with no cache hits as the nominal value and with only cache hits as the low end; no value of the sheet stands for the busiest state, so none is given.')
R('efm8bb1','EFM8BB10','Silicon Labs','mcu','EFM8BB1(?![1-9L])','silabs-efm8bb1','Rev. 1.6',"""
supply_A     | 16 | /4.45/ | 1e-3 | Table 4.2, normal mode, I and A grades | full speed from Flash, 24.5 MHz | FSYSCLK = 24.5 MHz2 — 4.45 5.25 mA
supply_min_A | 16 | /2.05/ | 1e-3 | Table 4.2, idle mode, I and A grades | core halted, peripherals running, 24.5 MHz | FSYSCLK = 24.5 MHz2 — 2.05 2.6 mA
supply_max_A | 16 | //5.25 | 1e-3 | Table 4.2, normal mode, I and A grades | full speed from Flash, 24.5 MHz, -40 to 125 C | FSYSCLK = 24.5 MHz2 — 4.45 5.25 mA
""",'The G grades (to 85 C) have the same typical values and a maximum of 4.85 mA. The converter, comparators and references add their own currents.'+CLOCK,'Idle mode typical as the low end, normal mode typical as the nominal value, its maximum as the high end, all at 24.5 MHz.')
for name in ('CH572','CH570'):
    wch(name.lower(),name,name,'wch-ch572','V1.0','''
supply_A     | 118 | /8.6/ | 1e-3 | ICC48, table 19-2 of the Chinese edition | running from Flash at 60 MHz, radio off, 3.3 V | ICC48 Fsys=60M mA Flash 8.6
supply_min_A | 118 | /3.0/ | 1e-3 | ICC8, table 19-2 of the Chinese edition | running from RAM at 8 MHz, radio off, 3.3 V | RAM 3.0 ICC8 Fsys=8M
supply_max_A | 119 | /21.5/ | 1e-3 | IDD(BLE), table 19-4 of the Chinese edition | radio transmitting at +7.5 dBm | +7.5dBm 21.5 mA
+supply_max_A| 118 | /8.6/ | 1e-3 | ICC48, table 19-2 of the Chinese edition | processor from Flash at 60 MHz | ICC48 Fsys=60M mA Flash 8.6
''','The radio current adds to that of the processor: 7.1 mA receiving, 10.6 mA transmitting at 0 dBm.','Processor at 8 MHz as the low end, at 60 MHz from Flash as the nominal value, the radio at its largest power together with that processor as the high end.','An on-chip regulator makes 3.3 V from the V5 pin.',kind='ic')
wch('ch585','CH585','CH585','wch-ch585','V1.6','''
supply_A     | 154 | /10.5/ | 1e-3 | ICC48, table 22-2 of the Chinese edition | running from Flash at 78 MHz, no DC-DC converter, radio off, 3.3 V | Fsys=78M FLASH 10.5 mA
supply_min_A | 154 | /2.2/ | 1e-3 | ICC8, table 22-2 of the Chinese edition | running from RAM at 8 MHz, no DC-DC converter, radio off, 3.3 V | RAM 2.2 mA
supply_max_A | 155 | /15.0/ | 1e-3 | BLE, table 22-4 of the Chinese edition | radio transmitting at +4.5 dBm, no DC-DC converter | 15.0 mA
+supply_max_A| 154 | /10.5/ | 1e-3 | ICC48, table 22-2 of the Chinese edition | processor from Flash at 78 MHz, no DC-DC converter | Fsys=78M FLASH 10.5 mA
''','The radio current adds to that of the processor: 5.8 mA receiving, 7.8 mA transmitting at 0 dBm. The high-speed USB transceiver adds 15 mA and the NFC reader 25.5 mA.','Processor at 8 MHz as the low end, at 78 MHz from Flash as the nominal value, the radio at its largest power together with that processor as the high end.','An on-chip DC-DC converter with an external inductor on VDCID can make the core supply.',kind='ic')
wch('ch559','CH559','CH559[LT]','wch-ch559','Version: 1.6','''
supply_A     | 92 | 4/8/50 | 1e-3 | electrical characteristics, ICC | total operating current, 12 MHz, 25 C | ICC Total operating current 4 8 50 mA
supply_min_A | 92 | /4/ | 1e-3 | electrical characteristics, ICC | total operating current, 12 MHz, 25 C, minimum | ICC Total operating current 4 8 50 mA
supply_max_A | 92 | 4/8/50 | 1e-3 | electrical characteristics, ICC | total operating current, 12 MHz, 25 C, maximum | ICC Total operating current 4 8 50 mA
''','The part runs up to 56 MHz, where it draws more than at the printed 12 MHz.','The printed minimum, typical value and maximum of the operating current.','An on-chip regulator makes 3.3 V on VDD33 from VIN5.')
avr('pic16f87xa','PIC16F873A/874A/876A/877A','PIC16F87[3467]A','mchp-pic16f877a','DS39582C','''
supply_A     | 176 | /7/ | 1e-3 | supply current table, D013 | 20 MHz crystal, VDD = 5.5 V | — 7 15 mA HS osc configuration, FOSC = 20 MHz, VDD = 5.5V
supply_min_A | 176 | /1.6/ | 1e-3 | supply current table, D010 | 4 MHz crystal, VDD = 5.5 V | — 1.6 4 mA XT, RC osc configurations, FOSC = 4 MHz, VDD = 5.5V
supply_max_A | 176 | //15 | 1e-3 | supply current table, D013 | 20 MHz crystal, VDD = 5.5 V | — 7 15 mA HS osc configuration, FOSC = 20 MHz, VDD = 5.5V
''',PIC,PIC_USED.format('4 MHz clock'))
kinetis('mkl26z-small','MKL26Z32/Z64/Z128 (FM, FT)','MKL26Z(32|64|128)VF[MT]','nxp-mkl26z128','Rev 5 08/2014','''
supply_A     | 10 | /6.0/ | 1e-3 | Table 9, IDD_RUN | run mode from Flash, 48 MHz, all peripheral clocks enabled, 3.0 V, 25 C | at 25 °C 6.0 6.2 mA
supply_min_A | 10 | /2.7/ | 1e-3 | Table 9, IDD_WAIT | wait mode, 48 MHz system clock, all peripheral clocks disabled, 3.0 V | IDD_WAIT Wait mode current - core disabled / 48 — 2.7 3.2 mA
supply_max_A | 10 | //6.5 | 1e-3 | Table 9, IDD_RUN | run mode from Flash, 48 MHz, all peripheral clocks enabled, 3.0 V, 125 C | at 125 °C 6.2 6.5 mA
''')
kinetis('mkl17z','MKL17Z128/Z256','MKL17Z(128|256)V','nxp-mkl17z256','Rev. 7, 10/2023','''
supply_A     | 11 | /8.08/ | 1e-3 | Table 9, IDD_RUN | run mode, CoreMark from Flash, 48 MHz, all peripheral clocks enabled, 3.0 V, 25 C | • at 25 °C — 8.08 8.72 mA
supply_min_A | 11 | /3.90/ | 1e-3 | Table 9, IDD_RUN | run mode, while(1) from Flash, 48 MHz, all peripheral clocks disabled, 3.0 V, 25 C | • at 25 °C — 3.90 4.54 mA
supply_max_A | 11 | //9.03 | 1e-3 | Table 9, IDD_RUN | run mode, CoreMark from Flash, 48 MHz, all peripheral clocks enabled, 3.0 V, 105 C | • at 105 °C — 8.39 9.03
''')
for name,sheet,rev in (('STM32H745','st-stm32h745','DS12923 Rev 1'),('STM32H757','st-stm32h757','DS12931 Rev 1')):
    st(name.lower(),name+'xG/xI',name,sheet,rev,"""
supply_A     | 119 | /242/ | 1e-3 | Table 34 | Run mode from Flash, both cores running, cache on, Cortex-M7 at 480 MHz, Cortex-M4 at 240 MHz, LDO regulator, all peripherals enabled | 480 240 242 368 459 569
supply_min_A | 119 | /173/ | 1e-3 | Table 34 | Run mode from Flash, both cores running, cache on, Cortex-M7 at 480 MHz, Cortex-M4 at 240 MHz, LDO regulator, all peripherals disabled | 480 240 173 268 385 496
supply_max_A | 119 | //459 | 1e-3 | Table 34 | Run mode from Flash, both cores running, cache on, Cortex-M7 at 480 MHz, Cortex-M4 at 240 MHz, LDO regulator, all peripherals enabled, TJ = 85 C | 480 240 242 368 459 569
""",EARLY.format('Rev 1')+' With the on-chip SMPS regulator the current is smaller; one core alone also takes less.',BOTH,'The core supply is made inside, by an LDO or by a switching regulator with an external inductor on VLXSMPS.')
st('stm32g441','STM32G441xB','STM32G441','st-stm32g441','DS12960 Rev 2','''
supply_A     | 75 | /25.5/ | 1e-3 | Table 21 | Run mode from Flash, cache on, range 1 boost, 170 MHz, all peripherals disabled | 170 MHz 25.5 26.0 27.0 27.5 29.0 27.0 28.0 29.0 31.0 34.0
supply_min_A | 86 | /7.40/ | 1e-3 | Table 29 | Sleep mode, Flash on, range 1 boost, 170 MHz, all peripherals disabled | 170 MHz 7.40 7.65 8.30 9.10 10.5 7.70
supply_max_A | 75 | //29.0 | 1e-3 | Table 21 | Run mode from Flash, cache on, range 1 boost, 170 MHz, all peripherals disabled, 85 C | 170 MHz 25.5 26.0 27.0 27.5 29.0 27.0 28.0 29.0 31.0 34.0
''',CK+OFF,SLEEP)
st('stm32f479','STM32F479xx','STM32F479','st-stm32f479','DS11118 Rev 7','''
supply_A     | 100 | /103/ | 1e-3 | Table 24 | Run mode from Flash, ART accelerator on, 180 MHz, all peripherals enabled | 180 103 109(4) 142 175(4)
supply_min_A | 100 | /50/ | 1e-3 | Table 24 | Run mode from Flash, ART accelerator on, 180 MHz, all peripherals disabled | 180 50 56(4) 89 124(4)
supply_max_A | 100 | //142 | 1e-3 | Table 24 | Run mode from Flash, ART accelerator on, 180 MHz, all peripherals enabled, 85 C | 180 103 109(4) 142 175(4)
''','',BOTH)
st('stm32l562','STM32L562xE','STM32L562','st-stm32l562','DS12736 Rev 4','''
supply_A     | 155 | /16.7/ | 1e-3 | Table 33 | Run mode from Flash in single bank, instruction cache on, range 0, 110 MHz, all peripherals disabled | 110 MHz 16.7 17.3 18.7 20.5 23.7 19.07 21.53 31.38 41.23 56.59
supply_min_A | 181 | /4.73/ | 1e-3 | Table 59 | Sleep mode, Flash on, range 0, 110 MHz, all peripherals disabled | 110 MHz 4.73 5.23 6.62 8.65 12.21 7.00
supply_max_A | 155 | //31.38 | 1e-3 | Table 33 | Run mode from Flash in single bank, instruction cache on, range 0, 110 MHz, all peripherals disabled, 85 C | 110 MHz 16.7 17.3 18.7 20.5 23.7 19.07 21.53 31.38 41.23 56.59
''',CK+OFF+' With the on-chip SMPS regulator (order codes with Q) it is 11.21 mA typical (Table 36).',SLEEP)
st('stm32l4r7-r9','STM32L4R5/R7/R9','STM32L4R[579]','st-stm32l4r7','DS12023 Rev 5','''
supply_A     | 147 | /18.5/ | 1e-3 | Table 25 | Run mode from Flash in single bank, ART accelerator on, range 1 boost, 120 MHz, all peripherals disabled | 120 MHz 18.5 19.5 21.0 23.0 27.0 21.0 23.0 26.0 30.0 38.0
supply_min_A | 165 | /4.20/ | 1e-3 | Table 41 | Sleep mode, Flash on, range 1 boost, 120 MHz, all peripherals disabled | 120 MHz 4.20 4.70 6.25 8.40 12.00 4.80 6.0 8.7
supply_max_A | 147 | //26.0 | 1e-3 | Table 25 | Run mode from Flash in single bank, ART accelerator on, range 1 boost, 120 MHz, all peripherals disabled, 85 C | 120 MHz 18.5 19.5 21.0 23.0 27.0 21.0 23.0 26.0 30.0 38.0
''',CK+OFF+' The P types can take the core supply from an external switching converter.',SLEEP)
lpc('lpc11c1x','LPC11C12/LPC11C14','LPC11C1[24]','nxp-lpc11c14','Rev. 3.2 — 4 January 2016','''
supply_A     | 29 | /9/ | 1e-3 | static characteristics, IDD | active mode, while(1) from Flash, 50 MHz, VDD = 3.3 V | system [2][3][6] - 9 - mA clock = 50 MHz
supply_min_A | 29 | /2/ | 1e-3 | static characteristics, IDD | sleep mode, 12 MHz, VDD = 3.3 V | Sleep mode; [2][3][4] - 2 - mA
''','',LPC_USED)
lpc('lpc175x','LPC1751/52/54/56/58','LPC175[12468]','nxp-lpc1756','Rev. 8.7 — 8 September 2020','''
supply_A     | 40 | /42/ | 1e-3 | static characteristics, IDD(REG)(3V3) | active mode, while(1) from Flash, 100 MHz, PLL on, all peripherals disabled | CCLK = 100 MHz; PLL [6][7] - 42 - mA
supply_min_A | 40 | /2/ | 1e-3 | static characteristics, IDD(REG)(3V3) | sleep mode, 12 MHz | sleep mode [6][9] - 2 - mA
''','',LPC_USED,RAIL)
avr('atmega16a','ATmega16A','ATmega16A(?![0-9])','mchp-atmega16a','8154C','''
supply_A     | 280 | /7/ | 1e-3 | DC characteristics, ICC | active, 8 MHz, VCC = 5 V | Active 8MHz, VCC = 5V 7 15 mA
supply_min_A | 280 | /2.7/ | 1e-3 | DC characteristics, ICC | idle, 8 MHz, VCC = 5 V | Idle 8MHz, VCC = 5V 2.7 7 mA
supply_max_A | 280 | //15 | 1e-3 | DC characteristics, ICC | active, 8 MHz, VCC = 5 V, -40 to 85 C | Active 8MHz, VCC = 5V 7 15 mA
''','The part runs up to 16 MHz, where it draws more than the table prints.',AVRMAX)
for part in ('48','88','168'):
    avr('atmega'+part,f'ATmega{part} (not the A, P, PA, PB and V types)',f'ATmega{part}(?![A-Z0-9]|-P)','mchp-atmega168-20au','DS40002074A','''
supply_A     | 318 | //12 | 1e-3 | DC characteristics, ICC | active, 8 MHz, VCC = 5 V, -40 to 85 C | Active 8MHz, VCC = 5V 12 (ATmega48/88/168)
''','The sheet prints the maximum only; the part runs up to 20 MHz, where it draws more than the table prints.','The maximum of the active mode at 8 MHz as the high end.')
avr('pic18f2x-45k50','PIC18F24K50/25K50/45K50','PIC18F(24|25|45)K50','mchp-pic18f45k50','DS30000684B','''
supply_A     | 455 | /8.5/ | 1e-3 | primary run supply current table, D082 | primary run mode, 48 MHz external clock, VDD = 5.0 V | D082 8.5 11.5 mA -40°C to +125°C VDD = 5.0V
supply_min_A | 455 | /2.95/ | 1e-3 | primary run supply current table, D079 | primary run mode, 20 MHz external clock, VDD = 5.0 V | D079 2.95 4.5 mA -40°C to +125°C VDD = 5.0V
supply_max_A | 455 | //11.5 | 1e-3 | primary run supply current table, D082 | primary run mode, 48 MHz external clock, VDD = 5.0 V | D082 8.5 11.5 mA -40°C to +125°C VDD = 5.0V
''',PIC,PIC_USED.format('20 MHz clock'))
avr('pic18f2x-5xq43','PIC18F27Q43/47Q43/57Q43','PIC18F[245]7Q43','mchp-pic18f27q43','DS40002147F','''
supply_A     | 891 | /6.7/ | 1e-3 | supply current table, D102, IDDHFO64 | 64 MHz from the internal oscillator, VDD = 3.0 V | HFINTOSC = 64 — 6.7 8.2 mA 3.0V
supply_min_A | 891 | /1.4/ | 1e-3 | supply current table, D104, IDDIDLE | idle mode, 16 MHz, VDD = 3.0 V | Idle mode, — 1.4 1.8 mA 3.0V
supply_max_A | 891 | //13.8 | 1e-3 | supply current table, D103, IDDHSPLL64 | 64 MHz from a crystal with PLL, VDD = 3.0 V | HS+PLL = 64 MHz — 5.6 13.8 mA 3.0V
''',PIC+' The sheet is a preliminary edition.','64 MHz from the internal oscillator typical as the nominal value, the largest maximum at 64 MHz as the high end, idle mode at 16 MHz as the low end.')
SHF='The highest clock: typical as the nominal value, maximum as the high end; idle mode at 16 MHz as the low end.'
def pichf(name,mpn,match,sheet,rev,page,mhz,run,idle,label='IDLE mode, HFINTOSC = 16 MHz',extra=''):
    avr(name,mpn,match,sheet,rev,f"""
supply_A     | {page} | /{run[0]}/ | 1e-3 | supply current table, D102, IDDHFOPLL | {mhz} MHz from the internal oscillator with PLL, VDD = 3.0 V, F types | HFINTOSC = {mhz} MHz — {run[0]} {run[1]} mA 3.0V
supply_min_A | {page} | /{idle[0]}/ | {idle[2]} | supply current table, D104, IDDIDLE | idle mode, 16 MHz, VDD = 3.0 V, F types | {label} — {idle[0]} {idle[1]} {idle[3]} 3.0V
supply_max_A | {page} | //{run[1]} | 1e-3 | supply current table, D102, IDDHFOPLL | {mhz} MHz from the internal oscillator with PLL, VDD = 3.0 V, F types | HFINTOSC = {mhz} MHz — {run[0]} {run[1]} mA 3.0V
""",(PIC+' '+extra).strip(),SHF)


pichf('pic16f15313-23','PIC16F15313/PIC16F15323','PIC16F153[12]3','mchp-pic16f15313','DS40001897A',463,32,('2.4','3.2'),('1.15','1.5','1e-3','mA'),extra='The sheet is a preliminary edition.')
pichf('pic16f15324-44','PIC16F15324/PIC16F15344','PIC16F153[24]4','mchp-pic16f15324','DS40001889C',479,32,('2.9','3.6'),('0.96','1.4','1e-3','mA'))
pichf('pic16f18324-44','PIC16F18324/PIC16F18344','PIC16F183[24]4','mchp-pic16f18344','DS40001800E',413,32,('2.4','3.2'),('782','1200','1e-6','uA'),label='IDLE Mode, HFINTOSC = 16 MHz')
pichf('pic18f2x-5xk42','PIC18F26/27/45/46/47/55/56/57K42','PIC18L?F([24][67]|5[567]|45)K42','mchp-pic18f47k42','DS40001919E',743,64,('11.6','14'),('1.9','2.9','1e-3','mA'),label='Idle mode, HFINTOSC = 16 MHz',extra='The LF types draw nearly the same: 11.5 mA typical, 13.9 mA maximum.')
avr('pic12f1571-72','PIC12F1571/PIC12F1572','PIC12L?F157[12X]','mchp-pic12f1572','DS40001723D','''
supply_A     | 265 | /2.2/ | 1e-3 | supply current table, D018A | 32 MHz from the internal oscillator with PLL, VDD = 5.0 V | — 2.2 2.6 mA 5.0
supply_min_A | 264 | /1.3/ | 1e-3 | supply current table, D018 | 16 MHz from the internal oscillator, VDD = 5.0 V | — 1.3 1.5 mA 5.0
supply_max_A | 265 | //2.6 | 1e-3 | supply current table, D018A | 32 MHz from the internal oscillator with PLL, VDD = 5.0 V | — 2.2 2.6 mA 5.0
''','The LF types take at most 3.6 V: 2 mA typical, 2.4 mA maximum at 32 MHz. '+PIC,PIC_USED.format('16 MHz clock'))
avr('pic10f20x','PIC10F200/202/204/206','PIC10F20[0246]','mchp-pic10f200','DS40001239E','''
supply_A     | 67 | /0.63/ | 1e-3 | DC characteristics, D010 | running from the internal 4 MHz oscillator, VDD = 5.0 V, -40 to 85 C | — 0.63 1.1 mA VDD = 5.0V
supply_max_A | 67 | //1.1 | 1e-3 | DC characteristics, D010 | running from the internal 4 MHz oscillator, VDD = 5.0 V, -40 to 85 C | — 0.63 1.1 mA VDD = 5.0V
''',PIC,'The only clock at 5.0 V: typical as the nominal value, maximum as the high end.')
avr('pic12f629-675','PIC12F629/PIC12F675','PIC12F6(29|75)','mchp-pic12f629','DS41190G','''
supply_A     | 89 | /2.4/ | 1e-3 | supply current table, D017 | 20 MHz crystal, VDD = 5.0 V, -40 to 85 C | — 2.4 3.0 mA 5.0
supply_min_A | 89 | /0.6/ | 1e-3 | supply current table, D012 | 4 MHz crystal, VDD = 5.0 V, -40 to 85 C | — 0.6 1.4 mA 5.0
supply_max_A | 89 | //3.0 | 1e-3 | supply current table, D017 | 20 MHz crystal, VDD = 5.0 V, -40 to 85 C | — 2.4 3.0 mA 5.0
''',PIC,PIC_USED.format('4 MHz clock'))
avr('pic16f1717-19','PIC16F1717/1718/1719','PIC16L?F171[789]','mchp-pic16f1718','DS40001740B','''
supply_A     | 403 | /2.2/ | 1e-3 | supply current table, D020 | 32 MHz from the internal oscillator, VDD = 5.0 V | — 2.2 — mA 5.0 HFINTOSC mode
supply_min_A | 403 | /1.4/ | 1e-3 | supply current table, D019 | 16 MHz from the internal oscillator, VDD = 5.0 V | — 1.4 — mA 5.0
''','The sheet prints typical values only. '+PIC,'32 MHz as the nominal value, 16 MHz as the low end; no value of the sheet stands for the busiest state, so none is given.')
avr('attiny1634','ATtiny1634','ATtiny1634','mchp-attiny1634','8303D','''
supply_A     | 5 | /4.3/ | 1e-3 | DC characteristics, ICC, 125 C edition | active, 8 MHz, VCC = 5 V | f = 8MHz, VCC = 5V 4.3 6 mA
supply_min_A | 5 | /1.1/ | 1e-3 | DC characteristics, ICC, 125 C edition | idle, 8 MHz, VCC = 5 V | f = 8MHz, VCC = 5V 1.1 1.7 mA
supply_max_A | 5 | //6 | 1e-3 | DC characteristics, ICC, 125 C edition | active, 8 MHz, VCC = 5 V, -40 to 125 C | f = 8MHz, VCC = 5V 4.3 6 mA
''','The values come from the appendix for 125 C. The part runs up to 12 MHz, where it draws more than the table prints.',AVRMAX)
avr('pic18f2x-4xj50','PIC18F24/25/26/44/45/46J50','PIC18F[24][456]J50','mchp-pic18f26j50','DS39931D','''
supply_A     | 496 | /12.8/ | 1e-3 | supply current table | PRI_RUN mode, 48 MHz external clock, VDD = 3.3 V, F types, 25 C | 12.8 22.7 mA +25°C
supply_min_A | 497 | /4.9/ | 1e-3 | supply current table | PRI_IDLE mode, 48 MHz external clock, VDD = 3.3 V, F types, 25 C | 4.9 11.5 mA +25°C
supply_max_A | 496 | //22.7 | 1e-3 | supply current table | PRI_RUN mode, 48 MHz external clock, VDD = 3.3 V, F types, 85 C | 12.7 22.7 mA +85°C
''',PIC,'Idle mode typical as the low end, run mode typical as the nominal value, the run mode maximum at 85 C as the high end, all at 48 MHz.')
avr('pic18f2x-4xj53','PIC18F26/27/46/47J53','PIC18F[24][67]J53','mchp-pic18f26j53','DS30009964C','''
supply_A     | 508 | /10.2/ | 1e-3 | supply current table | PRI_RUN mode, 48 MHz external clock, VDD = 3.3 V, F types, 25 C | 10.2 19.5 mA +25°C
supply_min_A | 509 | /3.42/ | 1e-3 | supply current table | PRI_IDLE mode, 48 MHz external clock, VDD = 3.3 V, F types, 25 C | 3.42 10.00 mA +25°C
supply_max_A | 508 | //19.5 | 1e-3 | supply current table | PRI_RUN mode, 48 MHz external clock, VDD = 3.3 V, F types, 85 C | 9.9 19.5 mA +85°C
''',PIC,'Idle mode typical as the low end, run mode typical as the nominal value, the run mode maximum at 85 C as the high end, all at 48 MHz.')
wch('ch554','CH554','CH554[TGE]','wch-ch554','版本：2','''
supply_A     | 53 | /8/11 | 1e-3 | electrical parameters at 5 V, ICC24M5 | total supply current, Fsys = 24 MHz, VCC = 5 V | ICC24M5 Fsys=24MHz ... 8 11 mA
supply_min_A | 53 | /2/ | 1e-3 | electrical parameters at 5 V, ICC750K5 | total supply current, Fsys = 750 kHz, VCC = 5 V | ICC750K5 Fsys=750KHz ... 2 3 mA
supply_max_A | 53 | //11 | 1e-3 | electrical parameters at 5 V, ICC24M5 | total supply current, Fsys = 24 MHz, VCC = 5 V, maximum | ICC24M5 Fsys=24MHz ... 8 11 mA
supply_V     | 53 | 3.7/5/5.5 | 1 | electrical parameters at 5 V, VCC5 | VCC, with only a capacitor on V33 | 3.7 5 5.5 V
''','','The highest clock at 5 V: typical as the nominal value, maximum as the high end; the lowest printed clock as the low end.','An on-chip regulator feeds the USB pads; its capacitor is on V33.')
R('n76e003','N76E003','Nuvoton','mcu','N76E003','nuvoton-n76e003','Rev. 1.06',"""
supply_A     | 262 | /3.3/ | 1e-3 | DC electrical characteristics, IDD | normal operation from the 16 MHz internal oscillator | Normal operating current HIRC - 3.3 3.9 mA
supply_min_A | 262 | /2.2/ | 1e-3 | DC electrical characteristics, IIDL | idle mode, 16 MHz internal oscillator | Idle mode current HIRC 2.2 2.6 mA
supply_max_A | 262 | //3.9 | 1e-3 | DC electrical characteristics, IDD | normal operation from the 16 MHz internal oscillator | Normal operating current HIRC - 3.3 3.9 mA
""",'The enabled peripherals add their own currents.'+CLOCK,'Idle mode typical as the low end, normal operation typical as the nominal value, its maximum as the high end, all at 16 MHz.')
R('cy8c29x66','CY8C29466/29566/29666/29866','Infineon (Cypress)','mcu','CY8C29[4568]66','cypress-cy8c29466','Rev. AD',"""
supply_A     | 23 | /8/ | 1e-3 | Table 13, IDD | processor at 3 MHz, 5.0 V, 25 C, system clock doubler off, analog blocks off | IDD Supply current – 8 14 mA
supply_max_A | 23 | //14 | 1e-3 | Table 13, IDD | processor at 3 MHz, 5.0 V, 25 C, system clock doubler off, analog blocks off | IDD Supply current – 8 14 mA
""",'The sheet prints the current at a processor clock of 3 MHz only; the part runs up to 24 MHz, where it draws more, and the analog blocks add their own currents.'+CLOCK,'The printed state at 5.0 V: typical as the nominal value, maximum as the high end.')
R('lpc122x','LPC1224/1225/1226/1227','NXP Semiconductors','mcu','LPC122[4-7]','nxp-lpc122x','Rev. 2 — 26 August 2011','''
supply_A     | 31 | /14.1/ | 1e-3 | static characteristics, IDD | active mode, while(1) from Flash, 33 MHz, all peripherals enabled, 3.3 V, 25 C | CCLK = 33 MHz - 14.1 - mA
supply_min_A | 31 | /4.4/ | 1e-3 | static characteristics, IDD | sleep mode, 33 MHz, all peripherals disabled, 3.3 V, 25 C | CCLK = 33 MHz - 4.4 - mA
''','The part runs up to 45 MHz, where it draws more than the printed 33 MHz. The sheet prints typical values only, of a while(1) loop with all peripherals enabled (12.2 mA with them disabled); real code adds to them.'+CLOCK,'Active mode at 33 MHz with all peripherals enabled as the nominal value, sleep mode as the low end; no value of the sheet stands for the busiest state, so none is given.')
kinetis('mkl03z','MKL03Z8/16/32 (QFN)','MKL03Z(8|16|32)VF','nxp-mkl03z','Rev. 5.1 08/2017','''
supply_A     | 11 | /6.43/ | 1e-3 | Table 10, IDD_RUN | run mode, CoreMark from Flash, 48 MHz, all peripheral clocks enabled, 3.0 V, 25 C | • at 25 °C — 6.43 6.69 mA
supply_min_A | 11 | /5.71/ | 1e-3 | Table 10, IDD_RUN | run mode, while(1) from Flash, 48 MHz, all peripheral clocks disabled, 3.0 V, 25 C | • at 25 °C — 5.71 5.94 mA
supply_max_A | 11 | //6.82 | 1e-3 | Table 10, IDD_RUN | run mode, CoreMark from Flash, 48 MHz, all peripheral clocks enabled, 3.0 V, 105 C | • at 105 °C — 6.56 6.82
''')
kinetis('mk60fx512','MK60FX512','MK60FX512','nxp-mk60fx512','Rev. 7, 02/2018','''
supply_A     | 14 | /89.23/ | 1e-3 | Table 6, IDD_RUN | run mode from Flash, highest clock, all peripheral clocks enabled, 3.0 V | • @ 3.0V — 89.23 117.26 mA
supply_min_A | 14 | /57.93/ | 1e-3 | Table 6, IDD_RUN | run mode from Flash, highest clock, all peripheral clocks disabled, 3.0 V | • @ 3.0V — 57.93 84.14 mA
supply_max_A | 14 | //117.26 | 1e-3 | Table 6, IDD_RUN | run mode from Flash, highest clock, all peripheral clocks enabled, 3.0 V | • @ 3.0V — 89.23 117.26 mA
''',used='Peripheral clocks disabled typical as the low end, enabled typical as the nominal value, the maximum with them enabled as the high end, all at the highest clock and 3.0 V.')
kinetis('mk22fn1m0','MK22FN1M0','MK22FN1M0A?V','nxp-k22p64m120sf5v2','Rev 5, 03/2015','''
supply_A     | 11 | /46.31/ | 1e-3 | Table 6, IDD_RUN | run mode from Flash, highest clock, all peripheral clocks enabled, 3.0 V, 25 C | — 46.31 49.9 mA
supply_min_A | 10 | /33.51/ | 1e-3 | Table 6, IDD_RUN | run mode from Flash, highest clock, all peripheral clocks disabled, 3.0 V | — 33.51 36.1 mA
supply_max_A | 11 | /57.4/ | 1e-3 | Table 6, IDD_RUN | run mode from Flash, highest clock, all peripheral clocks enabled, 3.0 V, 125 C | — 57.4 — mA
''',used='Peripheral clocks disabled typical as the low end, enabled typical at 25 C as the nominal value, enabled typical at 125 C, the largest value printed, as the high end, all at the highest clock and 3.0 V.')
avr('pic18f6x-9xj60','PIC18F66J60 to PIC18F97J60','PIC18F[689][67]J6[05]','mchp-pic18f67j60','DS39762F','''
supply_A     | 434 | /14.4/ | 1e-3 | supply current table | PRI_RUN mode, 41.667 MHz external clock, VDD = 3.3 V, 25 C | 14.4 21.6 mA +25°C VDD = 3.3V(5)
+supply_A    | 438 | /130.0/ | 1e-3 | module differential currents, D027, IETH | Ethernet module on, no transmit activity, with the current sunk through TPOUT | Ethernet Module 130.0 156.0 mA -40°C to +85°C No transmit activity
supply_min_A | 434 | /14.4/ | 1e-3 | supply current table | PRI_RUN mode, 41.667 MHz external clock, VDD = 3.3 V, Ethernet module off, 25 C | 14.4 21.6 mA +25°C VDD = 3.3V(5)
supply_max_A | 434 | //21.6 | 1e-3 | supply current table | PRI_RUN mode, 41.667 MHz external clock, VDD = 3.3 V, 85 C | 14.5 21.6 mA +85°C
+supply_max_A| 438 | //214.0 | 1e-3 | module differential currents, D027, IETH | Ethernet module on, transmission in progress, with the current sunk through TPOUT | 180.0 214.0 mA -40°C to +85°C VDD = 3.3V(5)
''','The current of the Ethernet module contains the current sunk through the TPOUT pins and not that of the LEDs.','The processor alone as the low end, with the Ethernet module on and not transmitting as the nominal value, the maximum with a transmission in progress as the high end, all at 41.667 MHz.')
R('efm32hg','EFM32HG108 to EFM32HG350','Silicon Labs','mcu','EFM32HG([1-3][0-9][0-9]|-)','silabs-efm32hg-rs','Rev. 2.10','''
supply_A     | 27 | /148/ | 24*1e-6 | Table 4.4, IEM0 | active (EM0), 24 MHz crystal, 3.0 V, all peripheral clocks disabled, 25 C; 148 uA/MHz x 24 MHz | 24 MHz HFXO, all peripheral clocks disa- — 148 158
supply_min_A | 28 | /64/ | 24*1e-6 | Table 4.4, IEM1 | sleep (EM1), 24 MHz crystal, 3.0 V, all peripheral clocks disabled, 25 C; 64 uA/MHz x 24 MHz | 24 MHz HFXO, all peripheral clocks disa- — 64 68
supply_max_A | 27 | //163 | 24*1e-6 | Table 4.4, IEM0 | active (EM0), 24 MHz crystal, 3.0 V, all peripheral clocks disabled, 105 C; 163 uA/MHz x 24 MHz | 24 MHz HFXO, all peripheral clocks disa- — 153 163
''','The enabled peripherals and the USB transceiver add their own currents.'+CLOCK,'Sleep typical as the low end, active mode typical as the nominal value, its maximum at 105 C as the high end, all at 24 MHz.')
avr('atmega644p','ATmega644P (not the PA type)','ATmega644P(?!A)','mchp-atmega644pv','42744A','''
supply_A     | 398 | /7.5/ | 1e-3 | Table 29-3, ICC | active, 8 MHz, VCC = 5 V | Active 8MHz, VCC = 5V - 7.5 9.0
supply_min_A | 398 | /1.6/ | 1e-3 | Table 29-3, ICC | idle, 8 MHz, VCC = 5 V | Idle 8MHz, VCC = 5V - 1.6 4.0
supply_max_A | 398 | //9.0 | 1e-3 | Table 29-3, ICC | active, 8 MHz, VCC = 5 V, -40 to 85 C | Active 8MHz, VCC = 5V - 7.5 9.0
''','The part runs up to 20 MHz, where it draws more than the table prints.',AVRMAX)
pichf('pic16f15325-45','PIC16F15325/PIC16F15345','PIC16F153[24]5','mchp-pic16f15345b','DS40001865B',478,32,('2.4','3.2'),('1.15','1.5','1e-3','mA'))
avr('pic16f630-676','PIC16F630/PIC16F676','PIC16F6(30|76)','mchp-pic16f630','DS40039F','''
supply_A     | 89 | /2.4/ | 1e-3 | supply current table, D017 | 20 MHz crystal, VDD = 5.0 V, -40 to 85 C | — 2.4 3.0 mA 5.0
supply_min_A | 89 | /0.6/ | 1e-3 | supply current table, D012 | 4 MHz crystal, VDD = 5.0 V, -40 to 85 C | — 0.6 1.4 mA 5.0
supply_max_A | 89 | //3.0 | 1e-3 | supply current table, D017 | 20 MHz crystal, VDD = 5.0 V, -40 to 85 C | — 2.4 3.0 mA 5.0
''',PIC,PIC_USED.format('4 MHz clock'))
avr('pic16f688','PIC16F688','PIC16F688','mchp-pic16f688','DS41203B','''
supply_A     | 140 | /2.4/ | 1e-3 | supply current table, D018 | 20 MHz crystal, VDD = 5.0 V | — 2.4 TBD mA 5.0
supply_min_A | 140 | /0.8/ | 1e-3 | supply current table, D016 | 4 MHz from the internal oscillator, VDD = 5.0 V | — 0.8 TBD mA 5.0
''',EARLY.format('DS41203B')+' Its maxima are still to be determined, so none is recorded. '+PIC,'20 MHz as the nominal value, 4 MHz as the low end; no value of the sheet stands for the busiest state, so none is given.')
avr('pic18lf1xk50','PIC18LF13K50/PIC18LF14K50','PIC18LF1[34]K50','mchp-pic18f14k50-ds','DS40001350F','''
supply_A     | 360 | /10/ | 1e-3 | supply current table, D026A | 48 MHz from a 12 MHz crystal with PLL, VDD = 3.0 V | D026A — 10 12 mA 3.0 FOSC = 48 MHz
supply_min_A | 359 | /1.5/ | 1e-3 | supply current table, D023A | idle mode, 16 MHz from the internal oscillator, VDD = 3.0 V | — 1.5 2.1 mA 3.0 HFINTOSC Oscillator
supply_max_A | 360 | //12 | 1e-3 | supply current table, D026A | 48 MHz from a 12 MHz crystal with PLL, VDD = 3.0 V | D026A — 10 12 mA 3.0 FOSC = 48 MHz
''',PIC,PIC_USED.format('idle mode at 16 MHz'))
avr('pic18f0x-1xq40','PIC18F06Q40/PIC18F16Q40','PIC18F[01]6Q40','mchp-pic18f16q40','DS40002216D','''
supply_A     | 866 | /6.7/ | 1e-3 | supply current table, D102, IDDHFOPLL | 64 MHz from the internal oscillator, VDD = 3.0 V | HFINTOSC = 64 — 6.7 8.2 mA 3.0V
supply_min_A | 866 | /1.4/ | 1e-3 | supply current table, D104, IDDIDLE | idle mode, 16 MHz, VDD = 3.0 V | Idle mode, — 1.4 1.8 mA 3.0V
supply_max_A | 866 | //13.8 | 1e-3 | supply current table, D103, IDDHSPLL64 | 64 MHz from a crystal with PLL, VDD = 3.0 V | HS+PLL = 64 MHz — 5.6 13.8 mA 3.0V
''',PIC+' The sheet is a preliminary edition.','64 MHz from the internal oscillator typical as the nominal value, the largest maximum at 64 MHz as the high end, idle mode at 16 MHz as the low end.')
avr('pic16f1938-39','PIC16F1938/PIC16F1939','PIC16F193[89]','mchp-pic16f1938b','DS40001574D','''
supply_A     | 371 | /3.3/ | 1e-3 | supply current table, D020 | 32 MHz from the internal oscillator, VDD = 5.0 V | — 3.3 4.1 mA 5.0 HFINTOSC mode
supply_min_A | 371 | /1.8/ | 1e-3 | supply current table, D019 | 16 MHz from the internal oscillator, VDD = 5.0 V | — 1.8 2.2 mA 5.0
supply_max_A | 371 | //4.1 | 1e-3 | supply current table, D020 | 32 MHz from the internal oscillator, VDD = 5.0 V | — 3.3 4.1 mA 5.0 HFINTOSC mode
''',PIC,PIC_USED.format('16 MHz clock'))
for name,mpn,match,page,run,idlepage,idle in (('attiny814','ATtiny814','ATtiny814(?![0-9])',419,'9.6',420,'4.2'),):
    avr(name,mpn,match,'mchp-attiny814','DS40001912A',f'''
supply_A     | {page} | /{run}/ | 1e-3 | power consumption for {mpn} | active, 20 MHz, VDD = 5 V, peripherals disabled | CLK_CPU=20MHz (OSC20M) VDD=5V {run}
supply_min_A | {idlepage} | /{idle}/ | 1e-3 | power consumption for {mpn} | idle, 20 MHz, VDD = 5 V, peripherals disabled | CLK_CPU=20MHz (OSC20M) VDD=5V {idle}
''','The sheet is a preliminary edition and prints typical values only. Enabled peripherals add their own currents.','Idle mode as the low end, active mode as the nominal value, both at 20 MHz and 5 V; no value of the sheet stands for the busiest state, so none is given.')
st72('stm32f102x8-xb','STM32F102x8/xB','STM32F102[CR][8B]','st-stm32f102','DS5933 Rev 7',48,(37,'Table 16','48 MHz 24.2 18.6','24.2','18.6'),(32,'Table 12','48 MHz 36.1','36.1'))
R('efr32mg24-10dbm','EFR32MG24 (10 dBm versions)','Silicon Labs','ic','EFR32MG24[AB][0-9]1','silabs-efr32mg24','Rev. 1.1','''
supply_A     | 32 | /4.9/ | 1e-3 | Table 4.6, IRX_ACTIVE | radio receiving at 1 Mbit/s, VSCALE2, 3.0 V with the DC-DC converter | 1 Mbit/s, 2GFSK, f = 2.4 GHz, — 4.9 — mA
supply_min_A | 29 | /49.1/ | 78*1e-6 | Table 4.5, IACTIVE | processor at 78 MHz, CoreMark from Flash, radio off, peripherals disabled, 3.0 V with the DC-DC converter; 49.1 uA/MHz x 78 MHz | 78 MHz HFRCO w/ DPLL refer- — 49.1 — µA/MHz
supply_max_A | 33 | /19.2/ | 1e-3 | Table 4.6, ITX | radio transmitting at 10 dBm, VSCALE2, 3.0 V with the DC-DC converter | f = 2.4 GHz, CW, 10 dBm PA, 10 — 19.2 — mA
+supply_max_A| 29 | /49.1/ | 78*1e-6 | Table 4.5, IACTIVE | processor at 78 MHz, CoreMark from Flash, 78 MHz x | 78 MHz HFRCO w/ DPLL refer- — 49.1 — µA/MHz
+supply_max_A| 29 | /24.4/ | -39*1e-6 | Table 4.5, IEM1 | less the sleeping processor at 39 MHz that the radio figure already holds, -39 MHz x | 39 MHz crystal — 24.4 — µA/MHz
''','The sheet prints typical values only. The versions with the 19.5 dBm amplifier draw up to 157.2 mA. The radio currents are printed with the processor asleep (EM1) at 39 MHz.'+CLOCK,'Processor at 78 MHz with the radio off as the low end, reception as the nominal value, transmission at 10 dBm together with the running processor as the high end.',('The core supply can come from the on-chip DC-DC converter, with an external inductor on VREGSW.',))
ti('cc1110-1111','CC1110F8/F16/F32, CC1111F8/F16/F32','CC111[01](?!EM)','ti-cc1110','SWRS033H','''
supply_A     | 10 | /20.4/ | 1e-3 | general characteristics, current consumption | radio receiving at 250 kBaud, 868 MHz, system clock 26 MHz, 3.0 V | 20.4 mA 250 kBaud, input at sensitivity limit, system clock running at 26 MHz.
supply_min_A | 9 | /5.0/ | 1e-3 | general characteristics, current consumption | processor active at 26 MHz, low activity, radio off, 3.0 V | Active mode, full 5.0 mA System clock running at 26 MHz.
supply_max_A | 11 | /36.2/ | 1e-3 | general characteristics, current consumption | radio transmitting at 10 dBm, 868 MHz, system clock 26 MHz, 3.0 V | 36.2 mA 10 dBm output power
''','The sheet prints typical values only.','Processor alone as the low end, receiver on as the nominal value, transmission at 10 dBm as the high end.',kind='ic')
for name,mpn,match,sheet,rev,page,cond,active,idle,extra in (
 ('attiny2313a-4313','ATtiny2313A/ATtiny4313','ATtiny(2313A|4313)','mchp-attiny4313','8246B–AVR–09/11',199,'8MHz',('3.9','7'),('1','2'),'The part runs up to 20 MHz, where it draws more than the table prints.'),
 ('atmega48pb-88pb','ATmega48PB/ATmega88PB','ATmega(48|88)PB','mchp-atmega168pb','DS40001909A',344,'8MHz',('4.61','9'),('0.84','2.7'),'The part runs up to 20 MHz, where it draws more than the table prints.'),
 ('attiny861a','ATtiny261A/461A/861A','ATtiny(26|46|86)1A','mchp-attiny461a','8197C–AVR–05/11',186,'8MHz',('3.6','7'),('0.9','1.5'),'The part runs up to 20 MHz, where it draws more than the table prints.'),
 ('attiny861','ATtiny261/461/861 (not the A types)','ATtiny(26|46|86)1(?![A0-9])','mchp-attiny861','2588F–AVR–06/2013',188,'8MHz',('6','9'),('1.5','3'),'The part runs up to 20 MHz, where it draws more than the table prints.'),
 ):
    t=' T = 85°C' if 'pb' in name else ''
    avr(name,mpn,match,sheet,rev,f'''
supply_A     | {page} | /{active[0]}/ | 1e-3 | DC characteristics, ICC | active, 8 MHz, VCC = 5 V | Active {cond}, VCC = 5V{t} {' '.join(active)}
supply_min_A | {page} | /{idle[0]}/ | 1e-3 | DC characteristics, ICC | idle, 8 MHz, VCC = 5 V | Idle {cond}, VCC = 5V{t} {' '.join(idle)}
supply_max_A | {page} | //{active[1]} | 1e-3 | DC characteristics, ICC | active, 8 MHz, VCC = 5 V, -40 to 85 C | Active {cond}, VCC = 5V{t} {' '.join(active)}
''',extra,AVRMAX)
R('efm8ub2','EFM8UB2','Silicon Labs','mcu','EFM8UB2(?!-)','silabs-efm8ub2','Rev. 1.3',"""
supply_A     | 13 | /12/ | 1e-3 | power consumption table, normal mode | full speed from Flash, 48 MHz | FSYSCLK = 48 MHz2 — 12 14 mA
supply_min_A | 13 | /6.5/ | 1e-3 | power consumption table, idle mode | core halted, peripherals running, 48 MHz | FSYSCLK = 48 MHz2 — 6.5 8 mA
supply_max_A | 13 | //14 | 1e-3 | power consumption table, normal mode | full speed from Flash, 48 MHz | FSYSCLK = 48 MHz2 — 12 14 mA
""",'The USB transceiver, the converter and the comparators add their own currents.'+CLOCK,'Idle mode typical as the low end, normal mode typical as the nominal value, its maximum as the high end, all at 48 MHz.')
R('efm8ub1','EFM8UB1','Silicon Labs','mcu','EFM8UB1(?!-)','silabs-efm8ub1','Rev. 1.3',"""
supply_A     | 17 | /9.4/ | 1e-3 | power consumption table, normal mode | full speed from Flash, 48 MHz | FSYSCLK = 48 MHz (HFOSC1) 2 — 9.4 10.1 mA
supply_min_A | 17 | /6.3/ | 1e-3 | power consumption table, idle mode | core halted, peripherals running, 48 MHz | FSYSCLK = 48 MHz (HFOSC1) 2 — 6.3 6.8 mA
supply_max_A | 17 | //10.1 | 1e-3 | power consumption table, normal mode | full speed from Flash, 48 MHz | FSYSCLK = 48 MHz (HFOSC1) 2 — 9.4 10.1 mA
""",'The USB transceiver, the converter and the comparators add their own currents.'+CLOCK,'Idle mode typical as the low end, normal mode typical as the nominal value, its maximum as the high end, all at 48 MHz.')
