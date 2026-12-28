# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The rows of partgen_logic.py, read against each sheet; the format is described there."""
SHEETS = r'''
@ nxp/PCAL6416A | PCAL6416A | PCAL6416A(?![0-9]) | NXP | 16-bit I2C port expander with separate bus supply | port expander
supply_V|27|1.65//5.5||VDD(P), port supply; the bus supply VDD(I2C-bus) has the same range
supply_A|29|/10/|1e-6|IDD(I2C-bus) + IDD(P), operating, fSCL = 400 kHz, VDD(P) = 3.6 to 5.5 V, inputs at the rails, no load
supply_max_A|29|//125|1e-6|IDD, fSCL = 400 kHz, a register read without pause, VDD = 3.6 to 5.5 V|~
supply_min_A|29|/1/3.2|1e-6|the same with fSCL = 0, VDD(P) = 2.3 to 3.6 V
input_capacitance_pF|30|/6/7||Ci of SCL and the inputs, VDD(P) = 1.65 to 5.5 V
! condition | supply_A supply_max_A | 10 uA typ (25 uA max) at 3.6 to 5.5 V and a 400 kHz clock, 6.5 (15) uA at 2.3 to 3.6 V, 4 (9) uA at 1.65 to 2.3 V; 60 (125), 40 (75) and 20 (45) uA while a register is read without pause. With the pull-ups switched on and all port pins held low: 1.1 mA typ (1.5 mA max). | the clocked bus as the nominal value, reading without pause as the high end; pull-up and output load currents are not included

@ nxp/PCAL6408A | PCAL6408A | PCAL6408A(?![0-9]) | NXP | 8-bit I2C port expander with separate bus supply | port expander
supply_V|22|1.65//5.5||VDD(P), port supply; the bus supply VDD(I2C-bus) has the same range
supply_A|24|/10/|1e-6|IDD(I2C-bus) + IDD(P), operating, fSCL = 400 kHz, VDD(P) = 3.6 to 5.5 V, inputs at the rails, no load
supply_max_A|24|//125|1e-6|IDD, fSCL = 400 kHz, a register read without pause, VDD = 3.6 to 5.5 V|~
supply_min_A|24|/1/3.2|1e-6|the same in standby, VDD(P) = 2.3 to 3.6 V
input_capacitance_pF|25|/6/7||Ci of SCL
! condition | supply_A supply_max_A | 10 uA typ (25 uA max) at 3.6 to 5.5 V and a 400 kHz clock, 6.5 (15) uA at 2.3 to 3.6 V, 4 (9) uA at 1.65 to 2.3 V; 60 (125), 40 (75) and 20 (45) uA while a register is read without pause. With the pull-ups switched on and all port pins held low: 0.55 mA typ (0.75 mA max). | the clocked bus as the nominal value, reading without pause as the high end; pull-up and output load currents are not included

@ nxp/PCAL9538A | PCAL9538A | PCAL9538A(?![0-9]) | NXP | 8-bit I2C port expander with interrupt and reset | port expander
supply_V|23|1.65//5.5||VDD supply voltage
supply_A|26|/10/|1e-6|IDD, operating, fSCL = 400 kHz, VDD = 3.6 to 5.5 V, inputs at the rails, no load
supply_max_A|26|//25|1e-6|IDD, operating, fSCL = 400 kHz, VDD = 3.6 to 5.5 V, inputs at the rails, no load
supply_min_A|26|/1/3.2|1e-6|IDD with fSCL = 0, VDD = 2.3 to 3.6 V
input_capacitance_pF|26|/6/7||Ci, VDD = 1.65 to 5.5 V
! condition | supply_A supply_max_A supply_min_A | The sheet gives 10 uA typ (25 uA max) at 3.6 to 5.5 V, 6.5 (15) uA at 2.3 to 3.6 V and 4 (9) uA at 1.65 to 2.3 V with a 400 kHz clock. | the highest supply range; pull-up and output load currents are not included

@ nxp/PCAL6524 | PCAL6524 | PCAL6524(?![0-9]) | NXP | 24-bit I2C port expander with separate bus supply | port expander
supply_V|39|1.65//5.5||VDD(P), port supply
supply_b_V|39|0.8//3.6||VDD(I2C-bus), bus supply
supply_A|42|/27/|1e-6|IDD(I2C-bus) + IDD(P), clocked, VDD(P) = 3.6 to 5.5 V, fSCL = 400 kHz, inputs at the rails, no load
supply_max_A|42|//625|1e-6|IDD(I2C-bus) + IDD(P), fSCL = 1 MHz, a register read without pause, VDD(P) = 3.6 to 5.5 V|~
supply_min_A|42|/2/5|1e-6|the same with fSCL = 0, VDD(P) = 2.3 to 3.6 V
input_capacitance_pF|42|/6/||Ci, VDD(P) = 1.65 to 5.5 V
! condition | supply_A supply_max_A | 27 uA typ (45 uA max) at 3.6 to 5.5 V and 400 kHz, 150 (250) uA with a register read without pause, 450 (625) uA the same at 1 MHz. With the pull-ups switched on and all port pins held low: 1.7 mA typ (2.5 mA max). | the clocked bus as the nominal value, reading without pause as the high end; pull-up and output load currents are not included

@ nxp/PCAL6534 | PCAL6534 | PCAL6534(?![0-9]) | NXP | 34-bit I2C port expander with separate bus supply | port expander
supply_V|48|1.65//5.5||VDD(P), port supply
supply_A|50|/27/|1e-6|IDD(I2C-bus) + IDD(P), clocked, VDD(P) = 3.6 to 5.5 V, fSCL = 400 kHz, inputs at the rails, no load
supply_max_A|50|//625|1e-6|IDD(I2C-bus) + IDD(P), fSCL = 1 MHz, a register read without pause, VDD(P) = 3.6 to 5.5 V|~
supply_min_A|50|/2/6.8|1e-6|the same with fSCL = 0, VDD(P) = 2.3 to 3.6 V
! condition | supply_A supply_max_A | 27 uA typ (51 uA max) at 3.6 to 5.5 V and 400 kHz, 150 (250) uA with a register read without pause, 450 (625) uA the same at 1 MHz. With the pull-ups switched on and all port pins held low: 1.7 mA typ (3.3 mA max). | the clocked bus as the nominal value, reading without pause as the high end; pull-up and output load currents are not included

@ nxp/PCA6408A | PCA6408A | PCA6408A(?![0-9]) | NXP | 8-bit I2C port expander with separate bus supply | port expander
supply_V|16|1.65//5.5||VDD(P), port supply
supply_A|18|/10/|1e-6|IDD(I2C-bus) + IDD(P), operating, fSCL = 400 kHz, VDD(P) = 3.6 to 5.5 V, inputs at the rails, no load
supply_max_A|18|//125|1e-6|IDD, fSCL = 400 kHz, a register read without pause, VDD = 3.6 to 5.5 V|~
! condition | supply_A supply_max_A | 10 uA typ (25 uA max) at 3.6 to 5.5 V and a 400 kHz clock, 6.5 (15) uA at 2.3 to 3.6 V, 4 (9) uA at 1.65 to 2.3 V; 60 (125), 40 (75) and 20 (45) uA while a register is read without pause. | the clocked bus as the nominal value, reading without pause as the high end; pull-up and output load currents are not included

@ nxp/PCA9555A | PCA9555A | PCA9555A(?![0-9]) | NXP | 16-bit I2C port expander without pull-ups, 1.65 to 5.5 V | port expander
supply_V|18|1.65//5.5||VDD supply voltage
supply_A|20|/10/|1e-6|IDD, operating, fSCL = 400 kHz, VDD = 3.6 to 5.5 V, inputs at the rails, no load
supply_max_A|20|//125|1e-6|IDD, fSCL = 400 kHz, a register read without pause, VDD = 3.6 to 5.5 V|~
input_capacitance_pF|20|/6/7||Ci, VDD = 1.65 to 5.5 V
! condition | supply_A supply_max_A | 10 uA typ (25 uA max) at 3.6 to 5.5 V and a 400 kHz clock, 6.5 (15) uA at 2.3 to 3.6 V, 4 (9) uA at 1.65 to 2.3 V; 60 (125), 40 (75) and 20 (45) uA while a register is read without pause. With the pull-ups switched on and all port pins held low: 1.1 mA typ (1.5 mA max). | the clocked bus as the nominal value, reading without pause as the high end; pull-up and output load currents are not included

@ nxp/PCAL9714 | PCAL9714 | PCAL9714(?![0-9]) | NXP | 14-bit SPI port expander with separate bus supply | port expander
supply_V|32|1.65//5.5||VDD(P), port supply
supply_b_V|32|1.1//5.5||VDD(SPI), bus supply
supply_A|35|/500/|1e-6|IDD(SPI) + IDD(P), VDD(P) = 3.6 to 5.5 V, fSCLK = 5 MHz, I/O = inputs, no load
supply_max_A|35|//4200|1e-6|IDD(SPI) + IDD(P), fSCLK = 5 MHz, a register read without pause, 100 pF at SDOUT, VDD(P) = 3.6 to 5.5 V|~
! condition | supply_A supply_max_A | 500 uA typ (750 uA max) at 3.6 to 5.5 V and 5 MHz without reading, 2500 (4200) uA with a register read without pause. | the clocked bus as the nominal value, reading without pause as the high end; pull-up and output load currents are not included

@ nxp/PCAL9722 | PCAL9722 | PCAL9722(?![0-9]) | NXP | 22-bit SPI port expander with separate bus supply | port expander
supply_V|35|1.65//5.5||VDD(P), port supply
supply_b_V|35|1.1//5.5||VDD(SPI), bus supply
supply_A|38|/500/|1e-6|IDD(SPI) + IDD(P), VDD(P) = 3.6 to 5.5 V, fSCLK = 5 MHz, I/O = inputs, no load
supply_max_A|38|//4200|1e-6|IDD(SPI) + IDD(P), fSCLK = 5 MHz, a register read without pause, 100 pF at SDOUT, VDD(P) = 3.6 to 5.5 V|~
! condition | supply_A supply_max_A | 500 uA typ (750 uA max) at 3.6 to 5.5 V and 5 MHz without reading, 2500 (4200) uA with a register read without pause. | the clocked bus as the nominal value, reading without pause as the high end; pull-up and output load currents are not included

@ nxp/PCA9554_9554A | PCA9554 | PCA9554A?(?![0-9]) | NXP | 8-bit I2C port expander with internal pull-ups; the A type has another address | port expander
supply_V|13|2.3//5.5||VDD supply voltage
supply_A|13|/104/175|1e-6|IDD, operating, VDD = 5.5 V, no load, fSCL = 100 kHz
supply_max_A|13|/550/700|1e-6|Istb, all eight I/O as inputs held at VSS (each draws its pull-up current), VDD = 5.5 V
! condition | supply_A supply_max_A | Each I/O has an internal pull-up: standby takes 550 uA typ with all inputs at VSS and 0.25 uA typ with all at VDD, at 5.5 V. | the operating mode as the nominal value and all inputs low as the high end
= Texas Instruments

@ nxp/PCA9534 | PCA9534 | PCA9534(?![0-9A]) | NXP | 8-bit I2C port expander without pull-ups | port expander
supply_V|13|2.3//5.5||VDD supply voltage
supply_A|13|/104/|1e-6|IDD, operating, VDD = 5.5 V, no load, fSCL = 100 kHz
supply_max_A|13|//175|1e-6|IDD, operating, VDD = 5.5 V, no load, fSCL = 100 kHz
= Texas Instruments

@ nxp/PCA9535_PCA9535C | PCA9535 | PCA9535C?(?![0-9AE]) | NXP | 16-bit I2C port expander without pull-ups; the C type has open-drain outputs | port expander
supply_V|20|2.3//5.5||VDD supply voltage
supply_A|20|/135/|1e-6|IDD, operating, VDD = 5.5 V, no load, fSCL = 100 kHz, I/O = inputs
supply_max_A|20|//200|1e-6|IDD, operating, VDD = 5.5 V, no load, fSCL = 100 kHz, I/O = inputs
= Texas Instruments

@ nxp/PCA9536 | PCA9536 | PCA9536(?![0-9]) | NXP | 4-bit I2C port expander with internal pull-ups | port expander
supply_V|12|2.3//5.5||VDD supply voltage
supply_A|12|/290/400|1e-6|IDD, operating, VDD = 5.5 V, no load, fSCL = 100 kHz
supply_max_A|12|//400|1e-6|IDD, operating, VDD = 5.5 V, no load, fSCL = 100 kHz
supply_min_A|12|/0.25/1|1e-6|Istb, VDD = 5.5 V, all I/O as inputs at VDD, fSCL = 0
! condition | supply_A supply_min_A | Each I/O has an internal pull-up: standby takes 225 uA typ (350 uA max) with all inputs at VSS and 0.25 uA typ with all at VDD. | the operating mode as the nominal value, all inputs high as the low end
= Texas Instruments

@ nxp/PCA9538 | PCA9538 | PCA9538(?![0-9A]) | NXP | 8-bit I2C port expander with interrupt and reset | port expander
supply_V|15|2.3//5.5||VDD supply voltage
supply_A|15|/104/|1e-6|IDD, operating, VDD = 5.5 V, no load, fSCL = 100 kHz
supply_max_A|15|//175|1e-6|IDD, operating, VDD = 5.5 V, no load, fSCL = 100 kHz
input_capacitance_pF|15|/5/10||Ci, VI = VSS
= Texas Instruments

@ nxp/PCA9539_PCA9539R | PCA9539 | PCA9539A?R?(?![0-9]) | NXP | 16-bit I2C port expander with interrupt and reset | port expander
supply_V|18|2.3//5.5||VDD supply voltage
supply_A|18|/135/|1e-6|IDD, operating, VDD = 5.5 V, no load, fSCL = 100 kHz, I/O = inputs
supply_max_A|18|//200|1e-6|IDD, operating, VDD = 5.5 V, no load, fSCL = 100 kHz, I/O = inputs
= Texas Instruments

@ nxp/PCA9557 | PCA9557 | PCA9557(?![0-9]) | NXP | 8-bit I2C port expander with reset | port expander
supply_V|15|2.3//5.5||VDD supply voltage
supply_A|15|/19/|1e-6|IDD, operating, VDD = 5.5 V, no load, fSCL = 100 kHz
supply_max_A|15|//25|1e-6|IDD, operating, VDD = 5.5 V, no load, fSCL = 100 kHz
= Texas Instruments

@ nxp/PCF8575 | PCF8575 | PCF8575(?![0-9C]) | NXP | 16-bit quasi-bidirectional I2C port expander | port expander
supply_V|13|2.5//5.5||VDD supply voltage
supply_A|13|/100/|1e-6|IDD, operating mode, no load, inputs at the rails, fSCL = 400 kHz
supply_max_A|13|//200|1e-6|IDD, operating mode, no load, inputs at the rails, fSCL = 400 kHz
supply_min_A|13|/2.5/10|1e-6|IDD(stb), standby, no load, inputs at the rails
= Texas Instruments

@ nxp/PCA9505_9506 | PCA9506 | PCA9506(?![0-9]) | NXP | 40-bit I2C port expander without pull-ups | port expander
supply_V|19|2.3//5.5||VDD supply voltage
supply_A|19|/225/|1e-6|IDD of the PCA9506, operating, VDD = 5.5 V, no load, fSCL = 400 kHz
supply_max_A|19|//300|1e-6|IDD of the PCA9506, operating, VDD = 5.5 V, no load, fSCL = 400 kHz
supply_min_A|19|/0.25/12|1e-6|IstbH, all I/O as inputs at VDD = 3.3 V, fSCL = 0
! condition | supply_A supply_max_A | The sheet gives 56 uA typ (95 uA max) at 2.3 V, 98 (150) uA at 3.3 V and 225 (300) uA at 5.5 V. The PCA9505 on the same sheet has internal pull-ups and draws milliamperes. | the PCA9506 at 5.5 V

@ nxp/PCA9698 | PCA9698 | PCA9698(?![0-9]) | NXP | 40-bit Fm+ I2C port expander | port expander
supply_V|33|2.3//5.5||VDD supply voltage
supply_A|33|/550/|1e-6|IDD, operating, no load, fSCL = 1 MHz, VDD = 5.5 V
supply_max_A|33|//800|1e-6|IDD, operating, no load, fSCL = 1 MHz, VDD = 5.5 V
supply_min_A|33|/0.25/12|1e-6|Istb, all I/O as inputs at VDD = 3.3 V, fSCL = 0
! condition | supply_A supply_max_A | The sheet gives 135 uA typ (200 uA max) at 2.3 V, 250 (400) uA at 3.3 V and 550 (800) uA at 5.5 V, all at 1 MHz. | 5.5 V

@ nxp/PCA9540B | PCA9540B | PCA9540B?(?![0-9]) | NXP | 2-channel I2C multiplexer | logic
supply_V|1|2.3//5.5||VDD, operating range|^
supply_A|12|/65/|1e-6|IDD, operating, VDD = 5.5 V, no load, fSCL = 100 kHz
supply_max_A|12|//100|1e-6|IDD, operating, VDD = 5.5 V, no load, fSCL = 100 kHz
supply_min_A|11|/0.1/1|1e-6|Istb, VDD = 3.6 V, no load, fSCL = 0
theta_ja_K_W|10|120//158||junction to ambient, by package: SO8 158, TSSOP8 120|~
! condition | supply_A supply_max_A supply_min_A | 20 uA typ (50 uA max) at VDD = 3.6 V and 65 (100) uA at 5.5 V. | 5.5 V; the current of the bus pull-ups is not included

@ nxp/PCA9542A | PCA9542A | PCA9542A?(?![0-9]) | NXP | 2-channel I2C multiplexer with interrupt | logic
supply_V|1|2.3//5.5||VDD, operating range|^
supply_A|13|/25/|1e-6|IDD, operating, VDD = 5.5 V, no load, fSCL = 100 kHz
supply_max_A|13|//100|1e-6|IDD, operating, VDD = 5.5 V, no load, fSCL = 100 kHz
supply_min_A|13|/0.3/1|1e-6|Istb, VDD = 5.5 V, no load, fSCL = 0
input_capacitance_pF|13|/9/10||Ci of SCL, VI = VSS
theta_ja_K_W|11|127//175||junction to ambient, by package: SO14 127, TSSOP14 175|~
! condition | supply_A supply_max_A | 10 uA typ (30 uA max) at VDD = 3.6 V and 25 (100) uA at 5.5 V. | 5.5 V; the current of the bus pull-ups is not included

@ nxp/PCA9544A | PCA9544A | PCA9544A?(?![0-9]) | NXP | 4-channel I2C multiplexer with interrupt | logic
supply_V|1|2.3//5.5||VDD, operating range|^
supply_A|15|/25/|1e-6|IDD, operating, VDD = 5.5 V, no load, fSCL = 100 kHz
supply_max_A|15|//100|1e-6|IDD, operating, VDD = 5.5 V, no load, fSCL = 100 kHz
supply_min_A|15|/0.3/1|1e-6|Istb, VDD = 5.5 V, no load, fSCL = 0
input_capacitance_pF|15|/12/13||Ci of SCL, VI = VSS
theta_ja_K_W|13|32//146||junction to ambient, by package: HVQFN20 32, SO20 90, TSSOP20 146|~
! condition | supply_A supply_max_A | 10 uA typ (30 uA max) at VDD = 3.6 V and 25 (100) uA at 5.5 V. | 5.5 V; the current of the bus pull-ups is not included
= Texas Instruments

@ nxp/PCA9545A_45B_45C | PCA9545A | PCA9545[ABC]?(?![0-9]) | NXP | 4-channel I2C switch with interrupt and reset; A, B and C types differ in address | logic
supply_V|1|2.3//5.5||VDD, operating range|^
supply_A|15|/25/|1e-6|IDD, operating, VDD = 5.5 V, no load, fSCL = 100 kHz
supply_max_A|15|//100|1e-6|IDD, operating, VDD = 5.5 V, no load, fSCL = 100 kHz
theta_ja_K_W|14|32//146||junction to ambient, by package: HVQFN20 32, SO20 90, TSSOP20 146|~
! condition | supply_A supply_max_A | 10 uA typ (30 uA max) at VDD = 3.6 V and 25 (100) uA at 5.5 V. | 5.5 V; the current of the bus pull-ups is not included
= Texas Instruments

@ nxp/PCA9546A | PCA9546A | PCA9546A?(?![0-9]) | NXP | 4-channel I2C switch with reset | logic
supply_V|1|2.3//5.5||VDD, operating range|^
supply_A|14|/65/|1e-6|IDD, operating, VDD = 5.5 V, no load, fSCL = 100 kHz
supply_max_A|14|//100|1e-6|IDD, operating, VDD = 5.5 V, no load, fSCL = 100 kHz
supply_min_A|14|/0.3/1|1e-6|Istb, VDD = 5.5 V, no load
theta_ja_K_W|12|40//160||junction to ambient, by package: HVQFN16 40, SO16 115, TSSOP16 160|~
! condition | supply_A supply_max_A | 16 uA typ (50 uA max) at VDD = 3.6 V and 65 (100) uA at 5.5 V. | 5.5 V; the current of the bus pull-ups is not included
= Texas Instruments

@ nxp/PCA9547 | PCA9547 | PCA9547(?![0-9]) | NXP | 8-channel I2C multiplexer with reset | logic
supply_V|1|2.3//5.5||VDD, operating range|^
supply_A|15|/65/|1e-6|IDD, operating, VDD = 5.5 V, no load, fSCL = 100 kHz
supply_max_A|15|//100|1e-6|IDD, operating, VDD = 5.5 V, no load, fSCL = 100 kHz
supply_min_A|15|/0.6/2|1e-6|Istb, VDD = 5.5 V, no load
theta_ja_K_W|13|40//128||junction to ambient, by package: HVQFN24 40, SO24 77, TSSOP24 128|~
! condition | supply_A supply_max_A | 20 uA typ (50 uA max) at VDD = 3.6 V and 65 (100) uA at 5.5 V. | 5.5 V; the current of the bus pull-ups is not included

@ nxp/PCA9548A | PCA9548A | PCA9548A?(?![0-9]) | NXP | 8-channel I2C switch with reset | logic
supply_V|1|2.3//5.5||VDD, operating range|^
supply_A|15|/65/|1e-6|IDD, operating, VDD = 5.5 V, no load, fSCL = 100 kHz
supply_max_A|15|//100|1e-6|IDD, operating, VDD = 5.5 V, no load, fSCL = 100 kHz
supply_min_A|15|/0.2/1|1e-6|Istb, VDD = 5.5 V, no load
theta_ja_K_W|13|40//128||junction to ambient, by package: HVQFN24 40, SO24 77, TSSOP24 128|~
! condition | supply_A supply_max_A | 30 uA typ (50 uA max) at VDD = 3.6 V and 65 (100) uA at 5.5 V. | 5.5 V; the current of the bus pull-ups is not included
= Texas Instruments

@ nxp/PCA9541A | PCA9541A | PCA9541A?(?![0-9]) | NXP | 2-to-1 I2C master selector | logic
supply_V|28|2.3//5.5||VDD supply voltage
supply_A|28|/349/|1e-6|IDD, operating, no load, fSCL = 100 kHz, VDD = 5.5 V
supply_max_A|28|//600|1e-6|IDD, operating, no load, fSCL = 100 kHz, VDD = 5.5 V
supply_min_A|28|/30/80|1e-6|Istb, no load, fSCL = 0, VDD = 3.6 V
! condition | supply_A supply_max_A | 152 uA typ (200 uA max) at VDD = 3.6 V and 349 (600) uA at 5.5 V. | 5.5 V

@ nxp/PCA9846 | PCA9846 | PCA9846(?![0-9]) | NXP | 4-channel Fm+ I2C switch with core supply VDD1 and interface supply VDD2, both at most 3.6 V | logic
supply_V|14|0.8//3.6||VDD1, core supply
supply_b_V|14|1.65//3.6||VDD2, interface supply
supply_A|14|/65/|1e-6|IDD(VDD2), VDD1 = VDD2 = 3.6 V, continuous register read and write, fSCL = 1000 kHz
supply_max_A|14|//150|1e-6|IDD(VDD2), VDD1 = VDD2 = 3.6 V, continuous register read and write, fSCL = 1000 kHz
supply_min_A|14|/5/12|1e-6|IDD(VDD2), fSCL = 0
! condition | supply_A supply_max_A | At 100 kHz pin VDD2 takes 8 uA typ (20 uA max); pin VDD1 takes another 5 (15) uA at 100 kHz and 45 (100) uA at 1000 kHz. | pin VDD2 alone, at 1000 kHz

@ nxp/PCA9847 | PCA9847 | PCA9847(?![0-9]) | NXP | 8-channel Fm+ I2C multiplexer with core supply VDD1 and interface supply VDD2 | logic
supply_V|15|0.8//3.6||VDD1, core supply
supply_b_V|15|1.65//3.6||VDD2, interface supply
supply_A|15|/65/|1e-6|IDD(VDD2), VDD1 = VDD2 = 3.6 V, continuous register read and write, fSCL = 1000 kHz
supply_max_A|15|//150|1e-6|IDD(VDD2), VDD1 = VDD2 = 3.6 V, continuous register read and write, fSCL = 1000 kHz
supply_min_A|15|/5/12|1e-6|IDD(VDD2), fSCL = 0
! condition | supply_A supply_max_A | At 100 kHz pin VDD2 takes 8 uA typ (20 uA max); pin VDD1 takes another 5 (15) uA at 100 kHz. | pin VDD2 alone, at 1000 kHz

@ nxp/PCA9517A | PCA9517A | PCA9517A?(?![0-9]) | NXP | level translating I2C repeater | logic
supply_V|10|2.7//5.5||VCC(B), supply of port B
supply_b_V|10|0.9//5.5||VCC(A), supply of port A
supply_A|10|/1.5/|1e-3|ICCH, both channels HIGH, VCC = 5.5 V; ICCL, both LOW, is the same
supply_max_A|10|//5|1e-3|ICCH, both channels HIGH, VCC = 5.5 V; ICCL, both LOW, is the same
= Texas Instruments; onsemi

@ nxp/PCA9515A | PCA9515A | PCA9515A?(?![0-9]) | NXP | I2C repeater | logic
supply_V|7|3.0//3.6||VCC supply voltage; a second table covers 2.3 to 2.7 V
supply_max_A|7|//5|1e-3|ICCL, both channels LOW
supply_A|7|/1.7/|1e-3|ICCL, both channels LOW
supply_min_A|7|/0.8/5|1e-3|ICCH, both channels HIGH
= Texas Instruments

@ nxp/PCA9518A | PCA9518A | PCA9518A?(?![0-9]) | NXP | expandable 5-channel I2C hub | logic
supply_V|11|3.0/3.3/3.6||VDD supply voltage; a second table covers 2.3 to 2.7 V
supply_A|11|/9/|1e-3|ICCL, both channels LOW
supply_max_A|11|//11|1e-3|ICCL, both channels LOW
supply_min_A|11|/7.5/10|1e-3|ICCH, both channels HIGH

@ nxp/PCA9516A | PCA9516A | PCA9516A?(?![0-9]) | NXP | 5-channel I2C hub | logic
supply_V|8|3.0//3.6||VCC supply voltage; a second table covers 2.3 to 2.7 V
supply_A|8|/4.7/|1e-3|ICCL, both channels LOW
supply_max_A|8|//10|1e-3|ICCL, both channels LOW
supply_min_A|8|/2.1/5|1e-3|ICCH, both channels HIGH

@ nxp/PCA9508 | PCA9508 | PCA9508(?![0-9]) | NXP | hot-swappable level translating I2C repeater | logic
supply_V|9|2.7//5.5||VCC(B), supply of port B
supply_b_V|9|0.9//5.5||VCC(A), supply of port A
supply_A|9|/1.5/|1e-3|ICCH, both channels HIGH; ICCL, both LOW, is the same
supply_max_A|9|//3|1e-3|ICCH, both channels HIGH; ICCL, both LOW, is the same

@ nxp/PCA9615 | PCA9615 | PCA9615(?![0-9]) | NXP | 2-channel buffer from I2C to differential I2C | logic
supply_V|17|3.0//5.5||VDD(B), supply of the differential port
supply_b_V|17|2.3//5.5||VDD(A), supply of the I2C port
supply_A|17|/1.1/|1e-3|IDDL(B), both channels LOW, VDD(B) = 5.5 V, differential I/O open
supply_max_A|17|/70/91|1e-3|IDDL(B), both channels LOW, driving the bus termination on both channels
supply_min_A|17|/0.8/1.6|1e-3|IDDH(B), both channels HIGH, VDD(B) = 5.5 V
! condition | supply_A supply_max_A | With the differential pins open the part takes 1.1 mA typ (1.8 mA max) when LOW; driving the termination of two channels takes 70 mA typ (91 mA max), which flows only while a line is LOW. | open pins as the nominal value, two terminated channels held LOW as the high end

@ nxp/PCA9600 | PCA9600 | PCA9600(?![0-9]) | NXP | dual bidirectional 1 MHz bus buffer | logic
supply_V|7|2.5//15||VCC, operating
supply_A|7|/5.2/|1e-3|ICC, VCC = 5 V, buses HIGH
supply_max_A|7|//7.3|1e-3|ICC, VCC = 15 V, buses HIGH|~
! condition | supply_A supply_max_A | Each TX or TY output driven LOW adds 1.4 mA typ (3.0 mA max). | buses HIGH, without that addition
# supply_max_A: buses HIGH; each Tx or Ty that is LOW adds 1.4 mA typ, 3.0 mA max.

@ nxp/PCA9601 | PCA9601 | PCA9601(?![0-9]) | NXP | dual bidirectional bus buffer for long lines | logic
supply_V|7|2.5//15||VCC, operating
supply_A|7|/5.2/|1e-3|ICC, VCC = 5 V, buses HIGH
supply_max_A|7|//7.3|1e-3|ICC, VCC = 15 V, buses HIGH|~
! condition | supply_A supply_max_A | Each TX or TY output driven LOW adds 1.4 mA typ (3.0 mA max). | buses HIGH, without that addition
# supply_max_A: buses HIGH; each TX or TY that is LOW adds 1.4 mA typ, 3.0 mA max.

@ nxp/P82B96 | P82B96 | P82B96(?![0-9]) | NXP | dual bidirectional bus buffer | logic
supply_V|5|2.0//15||VCC, operating
supply_A|5|/0.9/|1e-3|ICC, buses HIGH, 25 C
supply_max_A|5|//4|1e-3|ICC, VCC = 15 V, buses HIGH, -40 to 85 C|~
= Texas Instruments
! condition | supply_A supply_max_A | Buses HIGH: 0.9 mA typ, 1.8 mA max at 5 V and 25 C, 3 mA max over temperature; 1.1 mA typ, 4 mA max over temperature at 15 V. | 5 V at 25 C as the nominal value, 15 V over temperature as the high end
# supply_max_A: buses HIGH; each Tx or Ty that is LOW adds 1.7 mA typ, 3.5 mA max.

@ nxp/P82B715 | P82B715 | P82B715(?![0-9]) | NXP | I2C bus extender | logic
supply_V|13|4.5//12||VCC, operating
supply_A|13|/14/|1e-3|ICC supply current
supply_max_A|13|/22/|1e-3|ICC, both I2C inputs LOW, both buffered outputs sinking 30 mA|~
= Texas Instruments

@ nxp/PCA9511A | PCA9511A | PCA9511A?(?![0-9]) | NXP | hot-swappable I2C bus buffer | logic
supply_V|13|2.7//5.5||VCC supply voltage
supply_A|13|/3.5/|1e-3|ICC, VCC = 5.5 V, VSDAIN = VSCLIN = 0 V
supply_max_A|13|//6|1e-3|ICC, VCC = 5.5 V, VSDAIN = VSCLIN = 0 V

@ nxp/PCA9632 | PCA9632 | PCA9632(?![0-9]) | NXP | 4-channel I2C LED driver | led
supply_V|24|2.3//5.5||VDD supply voltage
supply_A|24|/108/|1e-6|IDD, operating, no load, fSCL = 1 MHz, VDD = 5.5 V
supply_max_A|24|//150|1e-6|IDD, operating, no load, fSCL = 1 MHz, VDD = 5.5 V

@ nxp/PCA9955B | PCA9955B | PCA9955B(?![0-9]) | NXP | 16-channel I2C constant current LED driver | led
supply_V|47|3//5.5||VDD supply voltage
supply_A|47|/15/19|1e-3|IDD on pin VDD, operating, fSCL = 1 MHz, Rext = 2 kohm, all LED outputs on, IREFx = FFh
supply_min_A|47|/11/12|1e-3|IDD on pin VDD, operating, Rext = 2 kohm, all LED outputs off, IREFx = 00h
supply_max_A|47|/17/21|1e-3|IDD on pin VDD, operating, Rext = 1 kohm, all LED outputs on, IREFx = FFh
# The LED current itself flows from the LED supply into the outputs and is not part of these figures.

@ nxp/PCA9532 | PCA9532 | PCA9532(?![0-9]) | NXP | 16-output I2C LED dimmer | led
supply_V|16|2.3//5.5||VDD supply voltage
supply_A|16|/350/|1e-6|IDD, operating mode, VDD = 5.5 V, no load, fSCL = 100 kHz
supply_max_A|16|//550|1e-6|IDD, operating mode, VDD = 5.5 V, no load, fSCL = 100 kHz

@ nxp/PCA9551 | PCA9551 | PCA9551(?![0-9]) | NXP | 8-output I2C LED blinker | led
supply_V|13|2.3//5.5||VDD supply voltage
supply_A|13|/350/|1e-6|IDD, operating mode, VDD = 5.5 V, no load, fSCL = 100 kHz
supply_max_A|13|//500|1e-6|IDD, operating mode, VDD = 5.5 V, no load, fSCL = 100 kHz

@ nxp/SC18IS602B | SC18IS602B | SC18IS602B?(?![0-9]) | NXP | I2C to SPI bridge | converter
supply_V|1|2.4//3.6||operating supply voltage|^
supply_A|15|/5.6/|1e-3|IDD(oper), VDD = 3.6 V, f = 7.3728 MHz
supply_max_A|15|//6.7|1e-3|IDD(oper), VDD = 3.6 V, f = 7.3728 MHz
supply_min_A|15|/3.3/3.9|1e-3|IDD(idle), idle mode, VDD = 3.6 V, f = 7.3728 MHz

@ nxp/SC16IS752_SC16IS762 | SC16IS752 | SC16IS7[56]2(?![0-9]) | NXP | dual UART with I2C or SPI bus interface | converter
supply_V|39|2.3//3.6||VDD, columns for 2.5 V (2.3 to 2.7 V) and 3.3 V (3.0 to 3.6 V)|^
supply_A|39|//2.0|1e-3|IDD, operating, no load, X1 = 4 MHz

@ nxp/SC16IS740_750_760 | SC16IS740 | SC16IS7[456]0(?![0-9]) | NXP | single UART with I2C or SPI bus interface | converter
supply_V|40|2.3//3.6||VDD, columns for 2.5 V (2.3 to 2.7 V) and 3.3 V (3.0 to 3.6 V)|^
supply_A|40|//6.0|1e-3|IDD, operating, no load

@ nxp/CBTL02043A_CBTL02043B | CBTL02043A | CBTL02043[AB](?![0-9]) | NXP | two differential channel 2:1 multiplexer for high-speed lanes | logic
supply_V|7|3.0/3.3/3.6||VDD supply voltage
supply_A|7|/1.35/|1e-3|IDD, operating mode
supply_max_A|7|//2.5|1e-3|IDD, operating mode
switch_on_ohm|8|/6/||Ron, VDD = 3.3 V, VI = 2 V
io_on_capacitance_pF|8|/1.5/||Cio(on), of a conducting channel

@ nxp/CBTL04083A_CBTL04083B | CBTL04083A | CBTL04083[AB](?![0-9]) | NXP | four differential channel 2:1 multiplexer for high-speed lanes | logic
supply_V|8|3.0/3.3/3.6||VDD supply voltage
supply_A|8|/2.7/|1e-3|IDD, operating mode
supply_max_A|8|//5|1e-3|IDD, operating mode

@ nxp/NTS0102 | NTS0102 | NTS0102(?![0-9]) | NXP | 2-bit open-drain level translator, automatic direction | logic
supply_V|5|1.65//3.6||VCC(A), supply of port A
supply_b_V|5|2.3//5.5||VCC(B), supply of port B
quiescent_uA|8|//14.4||ICC(A) + ICC(B), static, VCC(A) = 1.65 to 3.6 V, VCC(B) = 2.3 to 5.5 V, -40 to 85 C|~
input_capacitance_pF|6|/1/||CI of the OE input|^
io_capacitance_a_pF|6|/5/||CI/O of port A, switch off|^
io_capacitance_b_pF|6|/8.5/||CI/O of port B, switch off|^

@ nxp/NTS0104 | NTS0104 | NTS0104(?![0-9]) | NXP | 4-bit open-drain level translator, automatic direction | logic
supply_V|6|1.65//3.6||VCC(A), supply of port A
supply_b_V|6|2.3//5.5||VCC(B), supply of port B
quiescent_uA|8|//14.4||ICC(A) + ICC(B), static, VCC(A) = 1.65 to 3.6 V, VCC(B) = 2.3 to 5.5 V, -40 to 85 C|~

@ nxp/NTB0102 | NTB0102 | NTB0102(?![0-9]) | NXP | 2-bit push-pull level translator, automatic direction | logic
supply_V|4|1.2//3.6||VCC(A), supply of port A
supply_b_V|4|1.65//5.5||VCC(B), supply of port B
quiescent_uA|7|//8||ICC(A) + ICC(B), static, VCC(A) = 1.4 to 3.6 V, VCC(B) = 1.65 to 5.5 V, -40 to 85 C|~
input_capacitance_pF|5|/1.0/||CI of the OE input
io_capacitance_a_pF|5|/4.0/||CI/O of port A
io_capacitance_b_pF|5|/7.5/||CI/O of port B

@ nxp/NTB0104 | NTB0104 | NTB0104(?![0-9]) | NXP | 4-bit push-pull level translator, automatic direction | logic
supply_V|9|1.2//3.6||VCC(A), supply of port A
supply_b_V|9|1.65//5.5||VCC(B), supply of port B
quiescent_uA|12|//10||ICC(A) + ICC(B), static, VCC(A) = 1.4 to 3.6 V, VCC(B) = 1.65 to 5.5 V, -40 to 85 C|~
input_capacitance_pF|10|/2.8/||CI of the OE input
io_capacitance_a_pF|10|/4.0/||CI/O of port A
io_capacitance_b_pF|10|/7.5/||CI/O of port B

@ nxp/PCA9306 | PCA9306 | PCA9306(?![0-9]) | NXP | 2-bit pass-transistor level translator for I2C | logic
input_capacitance_pF|7|/7.1/||Ci of pin EN, VI = 3 or 0 V
io_off_capacitance_pF|7|/4/6||Cio(off) of SCLn and SDAn, switch off
io_on_capacitance_pF|7|/9.3/12.5||Cio(on) of SCLn and SDAn, switch on
# A pass transistor between the two reference supplies: it takes no supply current of its own beyond the bias through the 200 kohm resistor of the board.
= Texas Instruments; onsemi

@ nxp/NVT2008_NVT2010 | NVT2008 | NVT20(08|10)(?![0-9]) | NXP | 8- or 10-bit pass-transistor level translator | logic
input_capacitance_pF|17|/17/||Ci of pin EN, VI = 3 or 0 V
io_off_capacitance_pF|17|/5/6||Cio(off) of An and Bn, switch off
io_on_capacitance_pF|17|/11.5/13||Cio(on) of An and Bn, switch on
switch_on_ohm|17|1/2.7/5.0||Ron, VI = 0 V, IO = 64 mA

@ lcsc/C145701 | MCP23008 | MCP23008(?![0-9]) | Microchip | 8-bit I/O expander, I2C | port expander
supply_V|24|1.8//5.5||supply voltage VDD|~
supply_abs_max_V|23|//5.5||absolute maximum voltage on VDD|~
supply_A|24|//1|1e-3|IDD, SCL/SCK = 1 MHz|~
supply_min_A|24|//1|1e-6|IDDS, standby current|~
% DS21919E, 2007

@ lcsc/C145701 | MCP23S08 | MCP23S08(?![0-9]) | Microchip | 8-bit I/O expander, SPI | port expander
supply_V|24|1.8//5.5||supply voltage VDD|~
supply_abs_max_V|23|//5.5||absolute maximum voltage on VDD|~
supply_A|24|//1|1e-3|IDD, SCL/SCK = 1 MHz|~
supply_min_A|24|//1|1e-6|IDDS, standby current|~
% DS21919E, 2007

@ lcsc/C184088 | FSUSB31 | FSUSB31(?![0-9]) | onsemi | single-port USB 2.0 switch | logic
supply_V|4|3//4.3||recommended operating supply voltage|~
supply_abs_max_V|4|//5.5||absolute maximum supply voltage|~
quiescent_uA|5|//1||ICC, VIN = 0 V or VCC, IOUT = 0, VCC = 4.3 V|~
input_capacitance_pF|6|/1/||CIN, control pin, VCC = 0 V|~
switch_on_ohm|5|/6.5/10||RON, VIN = 0.4 V, ION = -8 mA, VCC = 3 V|~
io_on_capacitance_pF|6|/3.7/||CON, VCC = 3.3 V, OE = 0 V|~
io_off_capacitance_pF|6|/1.7/||COFF, VCC and OE = 3.3 V|~
% Rev. 1.1.0

@ lcsc/C500797 | PI3USB102 | PI3USB102(?![0-9EG]) | Diodes Incorporated | dual SPDT switch for USB 2.0 | logic
supply_V|2|3//4.4||VDD of the electrical characteristics|~
supply_abs_max_V|2|//4.6||absolute maximum supply voltage to ground|~
quiescent_uA|2|//1||ICC, VDD = max, OE = GND or VDD|~
input_capacitance_pF|3|/2.2/3.2||CIN, f = 1 MHz, 25 C|~
switch_on_ohm|2|/4/5||RON, VDD = min, ION = -40 mA|~
io_off_capacitance_pF|3|/2.4/3.4||COFF, f = 1 MHz, 25 C|~
io_on_capacitance_pF|3|/5.5/7||CON, f = 1 MHz, 25 C|~
% PS8950C, 11/20/08

@ lcsc/C561273 | XL9535 | XL9535(?![0-9]) | XINLUDA | 16-bit I/O expander, I2C | port expander
supply_V|5|2.3//5.5||recommended operating supply voltage|~
supply_abs_max_V|4|//6||absolute maximum supply voltage|~
supply_A|5|/135/|1e-6|ICC, I/O = inputs, fSCL = 100 kHz, no load, VCC = 5.5 V|~
supply_max_A|5|//200|1e-6|ICC, I/O = inputs, fSCL = 100 kHz, no load, VCC = 5.5 V|~
supply_min_A|5|/0.25/1|1e-6|ISTB, I/O = inputs, fSCL = 0, no load, VCC = 5.5 V|~
input_capacitance_pF|6|/6/10||CI, SCL and SDA|~
% Rev 2.3

@ lcsc/C561273 | XL9555 | XL9555(?![0-9]) | XINLUDA | 16-bit I/O expander with pull-ups, I2C | port expander
supply_V|5|2.3//5.5||recommended operating supply voltage|~
supply_abs_max_V|4|//6||absolute maximum supply voltage|~
supply_A|5|/135/|1e-6|ICC, I/O = inputs, fSCL = 100 kHz, no load, VCC = 5.5 V|~
supply_max_A|6|/1.1/1.5|1e-3|ISTB, all I/O inputs at GND, fSCL = 0, VCC = 5.5 V|~
supply_min_A|6|/0.25/1|1e-6|ISTB, all I/O inputs at VCC, fSCL = 0, VCC = 5.5 V|~
input_capacitance_pF|6|/6/10||CI, SCL and SDA|~
% Rev 2.3

@ lcsc/C2673321 | DG441 | DG441(?![0-9EL]) | Vishay | quad SPST analog switch, 44 V | logic
supply_abs_max_V|2|//44||absolute maximum V+ to V-|~
quiescent_uA|3|/15/100||I+, V+ = 16.5 V, V- = -16.5 V, VIN = 0 or 5 V|~
switch_on_ohm|3|/50/85||RDS(on), V+ = 13.5 V, V- = -13.5 V, IS = -10 mA, room temperature|~
io_off_capacitance_pF|3|/4/||CS(off), CD(off), f = 1 MHz|~
io_on_capacitance_pF|3|/16/||CD(on), f = 1 MHz|~
% S11-1066-Rev. J, 30-May-11
! variant | quiescent_uA | Other makers use the same type number, each with its own figures. | the sheet of Vishay

@ lcsc/C2673321 | DG442 | DG442(?![0-9EL]) | Vishay | quad SPST analog switch, 44 V | logic
supply_abs_max_V|2|//44||absolute maximum V+ to V-|~
quiescent_uA|3|/15/100||I+, V+ = 16.5 V, V- = -16.5 V, VIN = 0 or 5 V|~
switch_on_ohm|3|/50/85||RDS(on), V+ = 13.5 V, V- = -13.5 V, IS = -10 mA, room temperature|~
io_off_capacitance_pF|3|/4/||CS(off), CD(off), f = 1 MHz|~
io_on_capacitance_pF|3|/16/||CD(on), f = 1 MHz|~
% S11-1066-Rev. J, 30-May-11
! variant | quiescent_uA | Other makers use the same type number, each with its own figures. | the sheet of Vishay

@ lcsc/C426318 | DG406 | DG406[BD]?(?![0-9E]) | Vishay | 16-channel analog multiplexer, 44 V | logic
supply_abs_max_V|3|//44||absolute maximum V+ to V-|~
quiescent_uA|4|/50/500||I+, enabled (VEN = 2.4 V), V+ = 15 V, V- = -15 V, room temperature|~
input_capacitance_pF|4|/7/||Cin, logic input, f = 1 MHz|~
switch_on_ohm|4|/50/100||RDS(on), V+ = 15 V, V- = -15 V, room temperature|~
io_on_capacitance_pF|4|/140/||CD(on), f = 1 MHz|~
% S13-2518-Rev. K, 09-Dec-13
! variant | quiescent_uA | Other makers use the same type number, each with its own figures. | the sheet of Vishay

@ lcsc/C426318 | DG407 | DG407[BD]?(?![0-9E]) | Vishay | dual 8-channel analog multiplexer, 44 V | logic
supply_abs_max_V|3|//44||absolute maximum V+ to V-|~
quiescent_uA|4|/50/500||I+, enabled (VEN = 2.4 V), V+ = 15 V, V- = -15 V, room temperature|~
input_capacitance_pF|4|/7/||Cin, logic input, f = 1 MHz|~
switch_on_ohm|4|/50/100||RDS(on), V+ = 15 V, V- = -15 V, room temperature|~
io_on_capacitance_pF|4|/70/||CD(on), f = 1 MHz|~
% S13-2518-Rev. K, 09-Dec-13
! variant | quiescent_uA | Other makers use the same type number, each with its own figures. | the sheet of Vishay

@ lcsc/C481697 | PI4ULS5V202 | PI4ULS5V202(?![0-9]) | Diodes Incorporated | 2-bit bidirectional level shifter with automatic direction | logic
supply_V|3|1.2//5.5||recommended supply voltage VCCA|~
supply_b_V|3|1.2//5.5||recommended supply voltage VCCB|~
supply_abs_max_V|3|//5.5||maximum rating of the DC supply voltages|~
quiescent_uA|3|/0.3/5.0||IQVCA, ports unconnected, VEN = VCCA; the sheet prints no sum|~
quiescent_b_uA|3|/0.5/5.0||IQVCB, ports unconnected, VEN = VCCA|~
% Rev1-2, July 2020

@ lcsc/C3035811 | NVT4858 | NVT4858(?![0-9]) | NXP Semiconductors | level translator for SD, SDIO and SIM cards with EMI filter | logic
supply_V|13|1.08//1.98||operating supply voltage VCCA|~
supply_b_V|13|1.62//3.6||operating supply voltage VCCB|~
supply_abs_max_V|12|//4||limiting supply voltage VCCB|~
quiescent_uA|14|//15||ICC(stat), static supply current, active mode|~
input_capacitance_pF|14|/2/4||Cio of each I/O, host side|~

@ lcsc/C208597 | ADG5421 | ADG5421(?![0-9]) | Analog Devices | dual SPST analog switch, latch-up proof, 40 V | logic
supply_V|5|9//40||single supply VDD, VSS = 0 V|~
quiescent_uA|5|/40/||IDD, digital inputs = 0 V or VDD, VDD = 13.2 V|~
input_capacitance_pF|5|/6/||CIN, digital input|~
switch_on_ohm|5|/26/30||RON, VDD = 12 V nominal, VSS = 0 V, 25 C|~
io_on_capacitance_pF|5|/38/||CD(on), CS(on), f = 1 MHz|~
% Rev. 0 (Chinese edition)

@ lcsc/C580856 | LTC4311 | LTC4311(?![0-9]) | Analog Devices | I2C and SMBus accelerator | logic
supply_V|3|1.6//5.5||positive supply voltage|~
supply_abs_max_V|2|//6||absolute maximum VCC to GND|~
supply_A|3|/200/300|1e-6|ICC, both buses at 0 V, VCC = 5.5 V|~
supply_max_A|3|//300|1e-6|ICC, both buses at 0 V, VCC = 5.5 V|~
supply_min_A|3|/26/45|1e-6|ICC standby, both buses at 5.5 V, VCC = 5.5 V|~
% Rev. B

@ lcsc/C108520 | HEF4017B | HEF4017B(?![0-9]) | Nexperia | decade counter with decoded outputs | logic
supply_V|6|3//15||recommended operating supply voltage
supply_abs_max_V|6|//18||absolute maximum supply voltage
input_capacitance_pF|7|//7.5||Ci
! variant | supply_V | Other makers use the same type number, each with its own figures. | the sheet of Nexperia

@ lcsc/C5947 | 74HC595 | 74HC595(?!\d|\w\w?\w?[RT]) | Nexperia | 8-bit shift register with output register, 3-state | logic
supply_V|7|2.0/5.0/6.0||recommended operating supply voltage
supply_abs_max_V|6|//7||absolute maximum supply voltage
quiescent_uA|8|//80||ICC, static, VI = VCC or GND, IO = 0 A, -40 to 85 C
input_capacitance_pF|8|/3.5||Ci
power_dissipation_capacitance_pF|10|/115||Cpd, fi = 1 MHz, VI = GND to VCC
output_high_V|7|3.84/4.32||VOH at VCC = 4.5 V, IOH = -6 mA, -40 to 85 C
output_low_V|8|/0.15/0.33||VOL at VCC = 4.5 V, IOL = 6 mA, -40 to 85 C
propagation_delay_ns|9|/20/35||tpd, STCP to Qn, VCC = 4.5 V, CL = 50 pF, 25 C|~
! variant | supply_V | Other makers use the same type number, each with its own figures. | the sheet of Nexperia

@ lcsc/C5625 | 74HC245 | 74HC245(?!\d|\w\w?\w?[RT]) | Nexperia | octal bus transceiver, 3-state | logic
supply_V|4|2.0/5.0/6.0||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//35||absolute maximum continuous output current, either sign
quiescent_uA|5|//8.0||ICC, static, VI = VCC or GND, IO = 0 A, 25 C
input_capacitance_pF|5|/3.5||Ci, 25 C
power_dissipation_capacitance_pF|7|/30||Cpd, per transceiver
output_high_V|5|3.98/4.32||VOH at VCC = 4.5 V, IOH = -6 mA, 25 C
output_low_V|5|/0.15/0.26||VOL at VCC = 4.5 V, IOL = 6 mA, 25 C
propagation_delay_ns|7|/9/18||tpd, An to Bn or Bn to An, VCC = 4.5 V, CL = 50 pF, 25 C
! variant | supply_V | Other makers use the same type number, each with its own figures. | the sheet of Nexperia

@ lcsc/C5588 | 74HC02 | 74HC02(?!\d|\w\w?\w?[RT]) | Nexperia | quad 2-input NOR gate | logic
supply_V|4|2.0/5.0/6.0||recommended operating supply voltage
supply_abs_max_V|3|//7||absolute maximum supply voltage
output_max_mA|3|//25||absolute maximum continuous output current, either sign
quiescent_uA|4|//2.0||ICC, static, VI = VCC or GND, IO = 0 A, 25 C
input_capacitance_pF|4|/3.5||Ci, 25 C
power_dissipation_capacitance_pF|5|/22||Cpd, per package
output_high_V|4|3.98/4.32||VOH at VCC = 4.5 V, IOH = -4 mA, 25 C
output_low_V|4|/0.15/0.26||VOL at VCC = 4.5 V, IOL = 4 mA, 25 C
propagation_delay_ns|5|/9/18||tpd, input to output, VCC = 4.5 V, CL = 50 pF, 25 C
! variant | supply_V | Other makers use the same type number, each with its own figures. | the sheet of Nexperia

@ lcsc/C5590 | 74HC04 | 74HC04(?!\d|\w\w?\w?[RT]) | Nexperia | hex inverter | logic
supply_V|4|2.0/5.0/6.0||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|5|//2||ICC, static, VI = VCC or GND, IO = 0 A, 25 C
input_capacitance_pF|5|/3.5||Ci, 25 C
power_dissipation_capacitance_pF|7|/21||Cpd, per package, VI = GND to VCC
output_high_V|5|3.98/4.32||VOH at VCC = 4.5 V, IOH = -4 mA, 25 C
output_low_V|5|/0.15/0.26||VOL at VCC = 4.5 V, IOL = 4 mA, 25 C
propagation_delay_ns|7|/9/17||tpd, input to output, VCC = 4.5 V, CL = 50 pF, 25 C
! variant | supply_V | Other makers use the same type number, each with its own figures. | the sheet of Nexperia

@ lcsc/C5605 | 74HC14 | 74HC14(?!\d|\w\w?\w?[RT]) | Nexperia | hex Schmitt-trigger inverter | logic
supply_V|3|2.0/5.0/6.0||recommended operating supply voltage
supply_abs_max_V|3|//7||absolute maximum supply voltage
output_max_mA|3|//25||absolute maximum continuous output current, either sign
quiescent_uA|4|//2.0||ICC, static, VI = VCC or GND, IO = 0 A, 25 C
input_capacitance_pF|4|/3.5||Ci, 25 C
power_dissipation_capacitance_pF|5|/7||Cpd, per package, VI = GND to VCC
output_high_V|4|3.98/4.32||VOH at VCC = 4.5 V, IOH = -4 mA, 25 C
output_low_V|4|/0.15/0.26||VOL at VCC = 4.5 V, IOL = 4 mA, 25 C
propagation_delay_ns|5|/15/25||tpd, input to output, VCC = 4.5 V, CL = 50 pF, 25 C
! variant | supply_V | Other makers use the same type number, each with its own figures. | the sheet of Nexperia

@ lcsc/C5602 | 74HC138 | 74HC138(?!\d|\w\w?\w?[RT]) | Nexperia | 3-to-8 decoder | logic
supply_V|5|2.0/5.0/6.0||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|5|//8.0||ICC, static, VI = VCC or GND, IO = 0 A, 25 C
input_capacitance_pF|5|/3.5||Ci, 25 C
power_dissipation_capacitance_pF|7|/67||Cpd, CL = 50 pF, f = 1 MHz
output_high_V|5|3.98/4.32||VOH at VCC = 4.5 V, IOH = -4 mA, 25 C
output_low_V|5|/0.15/0.26||VOL at VCC = 4.5 V, IOL = 4 mA, 25 C
propagation_delay_ns|7|/15/30||tpd, An to Yn, VCC = 4.5 V, CL = 50 pF, 25 C|^
! variant | supply_V | Other makers use the same type number, each with its own figures. | the sheet of Nexperia

@ lcsc/C5613 | 74HC165 | 74HC165(?!\d|\w\w?\w?[RT]) | Nexperia | 8-bit parallel-in serial-out shift register | logic
supply_V|5|2.0/5.0/6.0||recommended operating supply voltage
supply_abs_max_V|5|//7||absolute maximum supply voltage
output_max_mA|5|//25||absolute maximum continuous output current, either sign
quiescent_uA|6|//8.0||ICC, static, VI = VCC or GND, IO = 0 A, 25 C
input_capacitance_pF|6|/3.5||Ci, 25 C
power_dissipation_capacitance_pF|8|/35||Cpd, per package, VI = GND to VCC
output_high_V|6|3.98/4.32||VOH at VCC = 4.5 V, IOH = -4 mA, 25 C
output_low_V|6|/0.15/0.26||VOL at VCC = 4.5 V, IOL = 4 mA, 25 C
propagation_delay_ns|7|/19/33||tpd, CP or CE to Q7, VCC = 4.5 V, CL = 50 pF, 25 C|~
! variant | supply_V | Other makers use the same type number, each with its own figures. | the sheet of Nexperia

@ lcsc/C5645 | 74HC4051 | 74HC4051(?!\d|\w?\w?[EMR]) | Nexperia | 8-channel analog multiplexer | logic
supply_V|6|2.0/5.0/10.0||recommended operating supply voltage
supply_abs_max_V|5|//11.0||absolute maximum supply voltage
input_capacitance_pF|10|/3.5||Ci
power_dissipation_capacitance_pF|14|/25||Cpd, per switch, VI = GND to VCC
quiescent_uA|10|//80.0||ICC, static, VI = VCC or GND, VEE = 0 V, VCC = 6 V, -40 to 85 C|^
switch_on_ohm|8|//225||RON(peak), Vis = VCC to VEE, VCC = 4.5 V, VEE = 0 V, -40 to 85 C|^
! variant | supply_V | Other makers use the same type number, each with its own figures. | the sheet of Nexperia

@ lcsc/C5632 | 74HC32 | 74HC32(?!\d|\w\w?\w?[RT]) | Nexperia | quad 2-input OR gate | logic
supply_V|3|2.0/5.0/6.0||recommended operating supply voltage
supply_abs_max_V|3|//7||absolute maximum supply voltage
output_max_mA|3|//25||absolute maximum continuous output current, either sign
quiescent_uA|4|//2.0||ICC, static, VI = VCC or GND, IO = 0 A, 25 C
input_capacitance_pF|4|/3.5||Ci, 25 C
power_dissipation_capacitance_pF|5|/16||Cpd, per package
output_high_V|4|3.98/4.32||VOH at VCC = 4.5 V, IOH = -4 mA, 25 C
output_low_V|4|/0.15/0.26||VOL at VCC = 4.5 V, IOL = 4 mA, 25 C
propagation_delay_ns|5|/8/18||tpd, input to output, VCC = 4.5 V, CL = 50 pF, 25 C
! variant | supply_V | Other makers use the same type number, each with its own figures. | the sheet of Nexperia

@ lcsc/C5593 | 74HC08 | 74HC08(?!\d|\w\w?\w?[RT]) | Nexperia | quad 2-input AND gate | logic
supply_V|3|2.0/5.0/6.0||recommended operating supply voltage
supply_abs_max_V|3|//7||absolute maximum supply voltage
output_max_mA|3|//25||absolute maximum continuous output current, either sign
quiescent_uA|4|//2.0||ICC, static, VI = VCC or GND, IO = 0 A, 25 C
input_capacitance_pF|4|/3.5||Ci, 25 C
power_dissipation_capacitance_pF|5|/10||Cpd, per package
output_high_V|4|3.98/4.32||VOH at VCC = 4.5 V, IOH = -4 mA, 25 C
output_low_V|4|/0.15/0.26||VOL at VCC = 4.5 V, IOL = 4 mA, 25 C
propagation_delay_ns|5|/9/18||tpd, input to output, VCC = 4.5 V, CL = 50 pF, 25 C
! variant | supply_V | Other makers use the same type number, each with its own figures. | the sheet of Nexperia

@ lcsc/C5953 | 74HC85 | 74HC85(?!\d|\w?\w?[EMR]) | Nexperia | 4-bit magnitude comparator | logic
supply_V|6|2.0/5.0/6.0||recommended operating supply voltage
supply_abs_max_V|5|//7||absolute maximum supply voltage
output_max_mA|5|//25||absolute maximum continuous output current, either sign
quiescent_uA|6|//8.0||ICC, static, VI = VCC or GND, IO = 0 A, 25 C
input_capacitance_pF|6|/3.5||Ci, 25 C
power_dissipation_capacitance_pF|8|/18||Cpd, per package, VI = GND to VCC
output_high_V|6|3.98/4.32||VOH at VCC = 4.5 V, IOH = -4 mA, 25 C
output_low_V|6|/0.15/0.26||VOL at VCC = 4.5 V, IOL = 4 mA, 25 C
propagation_delay_ns|8|/23/39||tpd, An or Bn to QA<B, VCC = 4.5 V, CL = 50 pF, 25 C|~
! variant | supply_V | Other makers use the same type number, each with its own figures. | the sheet of Nexperia

@ lcsc/C5955 | 74HC86 | 74HC86(?!\d|\w\w?\w?[RT]) | Nexperia | quad 2-input XOR gate | logic
supply_V|4|2.0/5.0/6.0||recommended operating supply voltage
supply_abs_max_V|3|//7||absolute maximum supply voltage
output_max_mA|3|//25||absolute maximum continuous output current, either sign
quiescent_uA|4|//2.0||ICC, static, VI = VCC or GND, IO = 0 A, 25 C
input_capacitance_pF|4|/3.5||Ci, 25 C
power_dissipation_capacitance_pF|5|/30||Cpd, per package
output_high_V|4|3.98/4.32||VOH at VCC = 4.5 V, IOH = -4 mA, 25 C
output_low_V|4|/0.15/0.26||VOL at VCC = 4.5 V, IOL = 4 mA, 25 C
propagation_delay_ns|5|/14/24||tpd, input to output, VCC = 4.5 V, CL = 50 pF, 25 C
! variant | supply_V | Other makers use the same type number, each with its own figures. | the sheet of Nexperia

@ lcsc/C5597 | 74HC123 | 74HC123(?!\d|\w?\w?[EMR]) | Nexperia | dual retriggerable monostable | logic
supply_V|6|2.0/5.0/6.0||recommended operating supply voltage
supply_abs_max_V|6|//7||absolute maximum supply voltage
output_max_mA|6|//25||absolute maximum continuous output current, either sign
quiescent_uA|7|//8.0||ICC, static, VI = VCC or GND, IO = 0 A, 25 C
input_capacitance_pF|7|/3.5||Ci, 25 C
power_dissipation_capacitance_pF|9|/54||Cpd, per monostable
output_high_V|7|3.98/4.32||VOH at VCC = 4.5 V, IOH = -4 mA, 25 C
output_low_V|7|/0.15/0.26||VOL at VCC = 4.5 V, IOL = 4 mA, 25 C
propagation_delay_ns|8|/30/51||tpd, nRD, nA or nB to nQ, REXT = 5 kohm, CEXT = 0, VCC = 4.5 V, CL = 50 pF, 25 C|~
! variant | supply_V | Other makers use the same type number, each with its own figures. | the sheet of Nexperia

@ lcsc/C5979 | 74HCT245 | 74HCT245(?!\d|\w\w?\w?[RT]) | Nexperia | octal bus transceiver, 3-state | logic
supply_V|4|4.5/5.0/5.5||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//35||absolute maximum continuous output current, either sign
quiescent_uA|6|//8.0||ICC, static, VI = VCC or GND, 25 C
input_capacitance_pF|6|/3.5||Ci, 25 C
power_dissipation_capacitance_pF|7|/30||Cpd, per transceiver
output_high_V|6|3.98/4.32||VOH at VCC = 4.5 V, IOH = -6 mA, 25 C
propagation_delay_ns|7|/12/22||tpd, An to Bn or Bn to An, VCC = 4.5 V, CL = 50 pF, 25 C
! variant | supply_V | Other makers use the same type number, each with its own figures. | the sheet of Nexperia

@ lcsc/C5608 | 74HC573 | 74HC573(?![0-9]) | Nexperia | octal D latch, 3-state | logic
supply_V|4|2.0/5.0/6.0||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//35||absolute maximum continuous output current, either sign
quiescent_uA|5|//8.0||ICC, static, VI = VCC or GND, IO = 0 A, 25 C
input_capacitance_pF|5|/3.5||Ci, 25 C
power_dissipation_capacitance_pF|7|/26||Cpd, CL = 50 pF, f = 1 MHz
output_high_V|5|3.98/4.32||VOH at VCC = 4.5 V, IOH = -6 mA, 25 C
output_low_V|5|/0.15/0.26||VOL at VCC = 4.5 V, IOL = 6 mA, 25 C
transition_time_ns|7|/5/12||tt at VCC = 4.5 V, CL = 50 pF, 25 C
propagation_delay_ns|6|/17/30||tpd, Dn to Qn, VCC = 4.5 V, CL = 50 pF, 25 C|~
! variant | supply_V | Other makers use the same type number, each with its own figures. | the sheet of Nexperia

@ lcsc/C6076 | 74LVC1G17 | 74LVC1G17(?!\d|[DY][BCPRSZ]\w) | Nexperia | single Schmitt-trigger buffer | logic
supply_V|5|1.65//5.5||recommended operating supply voltage
supply_abs_max_V|4|//6.5||absolute maximum supply voltage
output_max_mA|4|//50||absolute maximum continuous output current, either sign
quiescent_uA|5|/0.1/4||ICC, static, VI = 5.5 V or GND
input_capacitance_pF|5|/5||Ci
power_dissipation_capacitance_pF|8|/16.6||Cpd, VI = GND to VCC
output_high_V|5|2.3||VOH at VCC = 3 V, IOH = -24 mA
output_low_V|5|//0.55||VOL at VCC = 3 V, IOL = 24 mA
propagation_delay_ns|8|0.7/3.0/5.5||tpd, input to output, VCC = 3.3 V, CL = 50 pF, -40 to 85 C
! variant | supply_V | Other makers use the same type number, each with its own figures. | the sheet of Nexperia

@ lcsc/C6082 | 74LVC245A | 74LVC245A?(?!\d|\w\w?\w?[RT]) | Nexperia | octal bus transceiver, 3-state | logic
supply_V|5|1.65//3.6||recommended operating supply voltage
supply_abs_max_V|4|//6.5||absolute maximum supply voltage
output_max_mA|4|//50||absolute maximum continuous output current, either sign
quiescent_uA|6|/0.1/10||ICC, static, VI = VCC or GND, IO = 0 A, -40 to 85 C
input_capacitance_pF|6|/4.0||Ci, VCC = 0 V to 3.6 V
output_high_V|5|2.2||VOH at VCC = 3 V, IOH = -24 mA, -40 to 85 C
output_low_V|5|//0.55||VOL at VCC = 3 V, IOL = 24 mA, -40 to 85 C
! variant | supply_V | Other makers use the same type number, each with its own figures. | the sheet of Nexperia

@ lcsc/C6057 | 74LVC125A | 74LVC125A?(?!\d|\w\w?\w?[RT]) | Nexperia | quad buffer, 3-state, enable low | logic
supply_V|3|1.65//3.6||recommended operating supply voltage
supply_abs_max_V|3|//6.5||absolute maximum supply voltage
output_max_mA|3|//50||absolute maximum continuous output current, either sign
quiescent_uA|4|/0.1/10||ICC, static, VCC = 3.6 V, VI = VCC or GND, -40 to 85 C
input_capacitance_pF|4|/4.0||Ci, VCC = 0 V to 3.6 V, VI = GND to VCC
output_high_V|4|2.2||VOH at VCC = 3 V, IOH = -24 mA, -40 to 85 C
output_low_V|4|//0.55||VOL at VCC = 3 V, IOL = 24 mA, -40 to 85 C
! variant | supply_V | Other makers use the same type number, each with its own figures. | the sheet of Nexperia

@ lcsc/C6052 | 74LVC08A | 74LVC08A?(?!\d|\w\w?\w?[RT]) | Nexperia | quad 2-input AND gate | logic
supply_V|3|1.65//3.6||recommended operating supply voltage
supply_abs_max_V|3|//6.5||absolute maximum supply voltage
output_max_mA|3|//50||absolute maximum continuous output current, either sign
quiescent_uA|4|/0.1/10||ICC, static, VCC = 3.6 V, VI = VCC or GND, IO = 0 A, -40 to 85 C
input_capacitance_pF|4|/4.0||Ci, VCC = 0 V to 3.6 V, VI = GND to VCC
output_high_V|4|2.2||VOH at VCC = 3 V, IOH = -24 mA, -40 to 85 C
output_low_V|4|//0.55||VOL at VCC = 3 V, IOL = 24 mA, -40 to 85 C
propagation_delay_ns|5|1.0/2.3/4.1||tpd, input to output, VCC = 3.3 V, CL = 50 pF, -40 to 85 C
! variant | supply_V | Other makers use the same type number, each with its own figures. | the sheet of Nexperia

@ lcsc/C6085 | 74LVC2G14 | 74LVC2G14(?!\d|[DY][BCPRSZ]\w) | Nexperia | dual Schmitt-trigger inverter | logic
supply_V|4|1.65//5.5||recommended operating supply voltage
supply_abs_max_V|4|//6.5||absolute maximum supply voltage
output_max_mA|4|//50||absolute maximum continuous output current, either sign
quiescent_uA|5|/0.1/4||ICC, static, VI = 5.5 V or GND, VCC = 1.65 to 5.5 V
input_capacitance_pF|5|/3.5||Ci, VCC = 3.3 V, VI = GND to VCC
power_dissipation_capacitance_pF|7|/18.1||Cpd, VI = GND to VCC, VCC = 3.3 V
output_high_V|4|2.3||VOH at VCC = 3 V, IOH = -24 mA
output_low_V|5|//0.55||VOL at VCC = 3 V, IOL = 24 mA
propagation_delay_ns|7|0.5/3.9/6.0||tpd, input to output, VCC = 3.3 V, CL = 50 pF, -40 to 85 C
! variant | supply_V | Other makers use the same type number, each with its own figures. | the sheet of Nexperia

@ lcsc/C6061 | 74LVC138A | 74LVC138A?(?!\d|\w\w?\w?[RT]) | Nexperia | 3-to-8 decoder | logic
supply_V|4|1.65//3.6||recommended operating supply voltage
supply_abs_max_V|4|//6.5||absolute maximum supply voltage
output_max_mA|4|//50||absolute maximum continuous output current, either sign
quiescent_uA|5|/0.1/10||ICC, static, VCC = 3.6 V, VI = VCC or GND, -40 to 85 C
input_capacitance_pF|5|/4.0||Ci, VCC = 0 V to 3.6 V
output_high_V|5|2.2||VOH at VCC = 3 V, IOH = -24 mA, -40 to 85 C
output_low_V|5|//0.55||VOL at VCC = 3 V, IOL = 24 mA, -40 to 85 C
propagation_delay_ns|6|1.0/2.7/5.8||tpd, An to Yn, VCC = 3.3 V, CL = 50 pF, -40 to 85 C
! variant | supply_V | Other makers use the same type number, each with its own figures. | the sheet of Nexperia

@ lcsc/C12519 | 74LVC1G125 | 74LVC1G125(?!\d|[DY][BCPRSZ]\w) | Nexperia | single buffer, 3-state, enable low | logic
supply_V|5|1.65//5.5||recommended operating supply voltage
supply_abs_max_V|4|//6.5||absolute maximum supply voltage
output_max_mA|4|//50||absolute maximum continuous output current, either sign
quiescent_uA|6|/0.1/4||ICC, static, VI = 5.5 V or GND, VCC = 1.65 to 5.5 V
input_capacitance_pF|6|/5||Ci
power_dissipation_capacitance_pF|7|/25||Cpd, output enabled
output_high_V|5|2.3||VOH at VCC = 3 V, IOH = -24 mA
output_low_V|5|//0.55||VOL at VCC = 3 V, IOL = 24 mA
propagation_delay_ns|7|0.5/2.1/4.5||tpd, input to output, VCC = 3.3 V, CL = 50 pF, -40 to 85 C
! variant | supply_V | Other makers use the same type number, each with its own figures. | the sheet of Nexperia

@ lcsc/C97489 | 74LVC1G66 | 74LVC1G66(?!\d|[DY][BCPRSZ]\w) | Nexperia | single analog switch | logic
supply_V|4|1.65//5.5||recommended operating supply voltage
supply_abs_max_V|4|//6.5||absolute maximum supply voltage
quiescent_uA|5|/0.1/4||ICC, static, VI = 5.5 V or GND, -40 to 85 C
propagation_delay_ns|9|/0.3/0.8||tpd, Y to Z or Z to Y, VCC = 3.3 V, CL = 50 pF, -40 to 85 C
input_capacitance_pF|5|/2.0||CI input capacitance|^
! variant | supply_V | Other makers use the same type number, each with its own figures. | the sheet of Nexperia

@ lcsc/C6051 | 74LVC07A | 74LVC07A?(?!\d|\w\w?\w?[RT]) | Nexperia | hex buffer, open drain | logic
supply_V|3|1.65//5.5||recommended operating supply voltage
supply_abs_max_V|3|//6.5||absolute maximum supply voltage
quiescent_uA|4|/0.1/10||ICC, static, VI = VCC or GND, IO = 0 A, -40 to 85 C
input_capacitance_pF|4|/5.0||Ci, VCC = 0 V to 5.5 V
output_low_V|4|//0.55||VOL at VCC = 3 V, IOL = 24 mA, -40 to 85 C
! variant | supply_V | Other makers use the same type number, each with its own figures. | the sheet of Nexperia

@ lcsc/C730245 | 74AHC1G09 | 74AHC1G09(?![0-9]) | Nexperia | single 2-input AND gate, open drain | logic
supply_V|3|2.0/5.0/5.5||recommended operating supply voltage
supply_abs_max_V|3|//7.0||absolute maximum supply voltage
quiescent_uA|4|//1.0||ICC, static, VI = VCC or GND, IO = 0 A, 25 C
input_capacitance_pF|4|/1.5/10||Ci, 25 C
power_dissipation_capacitance_pF|4|/5||Cpd, CL = 50 pF, fi = 1 MHz
output_low_V|4|//0.36||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C
! variant | supply_V | Other makers use the same type number, each with its own figures. | the sheet of Nexperia

@ lcsc/C548373 | 74LVC1G38 | 74LVC1G38(?![0-9]) | Nexperia | single 2-input NAND gate, open drain | logic
supply_V|5|1.65//5.5||recommended operating supply voltage
supply_abs_max_V|4|//6.5||absolute maximum supply voltage
output_max_mA|4|//50||absolute maximum continuous output current, either sign
quiescent_uA|5|/0.1/4||ICC, static, VI = 5.5 V or GND, VCC = 1.65 to 5.5 V
input_capacitance_pF|5|/2.5||Ci
power_dissipation_capacitance_pF|7|/6||Cpd, VCC = 3.3 V
output_low_V|5|//0.55||VOL at VCC = 3 V, IOL = 24 mA
propagation_delay_ns|7|0.5/2.3/4.5||tpd, input to output, VCC = 3.3 V, CL = 50 pF, -40 to 85 C
! variant | supply_V | Other makers use the same type number, each with its own figures. | the sheet of Nexperia

@ lcsc/C5531 | 74ALVC164245 | 74ALVC164245(?!\d|\w\w?\w?[RT]) | Nexperia | 16-bit level translating transceiver | logic
supply_V|5|2.7//3.6||recommended operating supply voltage VCC(A) at full speed; 1.5 V min in low-voltage use|~
supply_b_V|5|2.7//5.5||recommended operating supply voltage VCC(B) at full speed; 1.5 V min in low-voltage use|~
supply_abs_max_V|4|//4.6||absolute maximum supply voltage VCC(A); VCC(B): 6.0 V|~
output_max_mA|4|//50||absolute maximum continuous output current, either sign
quiescent_uA|6|/0.1/40||ICC, static, VI = VCC or GND, IO = 0 A, -40 to 85 C
input_capacitance_pF|6|/4.0||Ci
power_dissipation_capacitance_pF|8|/30||Cpd, outputs enabled
output_low_V|6|//0.55||VOL at VCC = 3 V, IOL = 24 mA, -40 to 85 C
propagation_delay_ns|7|1.0/2.9/5.8||tpd, nAn to nBn, VCC(A) = 3.0 to 3.6 V, VCC(B) = 4.5 to 5.5 V, CL = 50 pF, -40 to 85 C
! variant | quiescent_uA | Other makers use the same type number, each with its own figures. | the sheet of Nexperia

@ lcsc/C458192 | 74AUP1G74 | 74AUP1G74(?!\d|[DY][BCPRSZ]\w) | Nexperia | single D flip-flop with preset and clear | logic
supply_abs_max_V|5|//4.6||absolute maximum supply voltage
output_max_mA|5|//20||absolute maximum continuous output current, either sign
quiescent_uA|7|//0.5||ICC, static, VI = GND or VCC, IO = 0 A
input_capacitance_pF|7|/0.6||Ci, VCC = 0 V to 3.6 V, VI = GND or VCC
output_high_V|6|2.6||VOH at VCC = 3 V, IOH = -4 mA
output_low_V|6|//0.44||VOL at VCC = 3 V, IOL = 4 mA
propagation_delay_ns|12|3.0/4.3/5.8||tpd, CP to Q, VCC = 3.3 V, CL = 30 pF, 25 C
! variant | quiescent_uA | Other makers use the same type number, each with its own figures. | the sheet of Nexperia

@ lcsc/C554271 | 74AHC1G02 | 74AHC1G02(?!\d|[DY][BCPRSZ]\w) | Nexperia | single 2-input NOR gate | logic
supply_V|3|2.0/5.0/5.5||recommended operating supply voltage
supply_abs_max_V|3|//7.0||absolute maximum supply voltage
output_max_mA|3|//25||absolute maximum continuous output current, either sign
quiescent_uA|4|//1.0||ICC, static, VI = VCC or GND, IO = 0 A, 25 C
input_capacitance_pF|4|/1.5/10||Ci, 25 C
power_dissipation_capacitance_pF|5|/18||Cpd, CL = 50 pF, f = 1 MHz
output_high_V|4|3.94||VOH at VCC = 4.5 V, IOH = -8 mA, 25 C
output_low_V|4|//0.36||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C
! variant | supply_V | Other makers use the same type number, each with its own figures. | the sheet of Nexperia

@ lcsc/C24478 | 74LVC2G07 | 74LVC2G07(?!\d|[DY][BCPRSZ]\w) | Nexperia | dual buffer, open drain | logic
supply_V|4|1.65//5.5||recommended operating supply voltage
supply_abs_max_V|4|//6.5||absolute maximum supply voltage
quiescent_uA|5|/0.1/4||ICC, static, VI = 5.5 V or GND, IO = 0 A
input_capacitance_pF|5|/2.5||Ci
power_dissipation_capacitance_pF|7|/6.5||Cpd, VI = GND to VCC, VCC = 3.3 V
output_low_V|5|//0.55||VOL at VCC = 3 V, IOL = 24 mA
propagation_delay_ns|7|0.5/2.6/3.7||tpd, input to output, VCC = 3.3 V, CL = 50 pF, -40 to 85 C
! variant | supply_V | Other makers use the same type number, each with its own figures. | the sheet of Nexperia

@ lcsc/C548582 | 74LVC2G125 | 74LVC2G125(?!\d|[DY][BCPRSZ]\w) | Nexperia | dual buffer, 3-state, enable low | logic
supply_abs_max_V|4|//6.5||absolute maximum supply voltage
output_max_mA|4|//50||absolute maximum continuous output current, either sign
quiescent_uA|6|/0.1/4||ICC, static, VI = 5.5 V or GND, -40 to 85 C
input_capacitance_pF|6|/2||Ci
power_dissipation_capacitance_pF|7|/18||Cpd, output enabled
output_high_V|6|2.3||VOH at VCC = 3 V, IOH = -24 mA, -40 to 85 C
output_low_V|6|//0.55||VOL at VCC = 3 V, IOL = 24 mA, -40 to 85 C
propagation_delay_ns|7|0.5/2.3/4.3||tpd, input to output, VCC = 3.3 V, CL = 50 pF, -40 to 85 C
! variant | quiescent_uA | Other makers use the same type number, each with its own figures. | the sheet of Nexperia

@ lcsc/C730237 | 74LVC2T45 | 74LVC2T45(?!\d|[DY][BCPRSZ]\w) | Nexperia | dual level translating transceiver | logic
supply_V|5|1.2//5.5||recommended operating supply voltage VCCA
supply_b_V|5|1.2//5.5||recommended operating supply voltage VCCB
supply_abs_max_V|4|//6.5||absolute maximum supply voltage
output_max_mA|4|//50||absolute maximum continuous output current, either sign
input_capacitance_pF|5|/2.2||Ci, DIR, VI = 0 V or, VCC = 3.3 V
output_high_V|6|2.4||VOH at VCC = 3 V, IOH = -24 mA, -40 to 85 C
output_low_V|6|//0.55||VOL at VCC = 3 V, IOL = 24 mA, -40 to 85 C
quiescent_uA|8|//16||ICC(A) + ICC(B), static, VI = 0 V or VCCI, IO = 0, VCC(A) and VCC(B) = 1.2 to 5.5 V, -40 to 85 C|~
! variant | supply_V | Other makers use the same type number, each with its own figures. | the sheet of Nexperia

@ lcsc/C426764 | 74LVCH245A | 74LVCH245A(?!\d|\w\w?\w?[RT]) | Nexperia | octal bus transceiver, 3-state | logic
supply_V|5|1.65//3.6||recommended operating supply voltage
supply_abs_max_V|4|//6.5||absolute maximum supply voltage
output_max_mA|4|//50||absolute maximum continuous output current, either sign
quiescent_uA|6|/0.1/10||ICC, static, VI = VCC or GND, IO = 0 A, -40 to 85 C
input_capacitance_pF|6|/4.0||Ci, VCC = 0 V to 3.6 V
output_high_V|5|2.2||VOH at VCC = 3 V, IOH = -24 mA, -40 to 85 C
output_low_V|5|//0.55||VOL at VCC = 3 V, IOL = 24 mA, -40 to 85 C
! variant | supply_V | Other makers use the same type number, each with its own figures. | the sheet of Nexperia

@ lcsc/C546651 | 74HC173 | 74HC173(?!\d|\w?\w?[EMR]) | Nexperia | quad D register, 3-state | logic
supply_V|6|2.0/5.0/6.0||recommended operating supply voltage
supply_abs_max_V|5|//7.0||absolute maximum supply voltage
input_capacitance_pF|7|/3.5||Ci
output_low_V|6|/0.15/0.26||VOL at VCC = 4.5 V, IOL = 6 mA
propagation_delay_ns|8|/20/35||tpd, CP to Qn, VCC = 4.5 V, CL = 50 pF, 25 C|~
quiescent_uA|7|//8||ICC, static, VI = VCC or GND, IO = 0, VCC = 6.0 V, 25 C|~
! variant | supply_V | Other makers use the same type number, each with its own figures. | the sheet of Nexperia

@ lcsc/C179326 | 74HC4067 | 74HC4067(?!\d|\w?\w?[EMR]) | Nexperia | 16-channel analog multiplexer | logic
supply_V|7|2.0/5.0/10.0||recommended operating supply voltage
supply_abs_max_V|7|//11.0||absolute maximum supply voltage
input_capacitance_pF|9|/3.5||Ci
quiescent_uA|11|//8.0||ICC, static, VI = VCC or GND, V is = GND or VCC
power_dissipation_capacitance_pF|14|/29||Cpd, per switch, VI = GND to VCC
propagation_delay_ns|13|/9/15||tpd, Yn to Z, VCC = 4.5 V, CL = 50 pF, 25 C
! variant | supply_V | Other makers use the same type number, each with its own figures. | the sheet of Nexperia

@ lcsc/C547118 | 74HC590 | 74HC590(?![0-9]) | Nexperia | 8-bit counter with output register | logic
supply_V|6|2.0/5.0/6.0||recommended operating supply voltage
supply_abs_max_V|6|//7.0||absolute maximum supply voltage
quiescent_uA|7|//4.0||ICC, static, VI = VCC or GND, IO = 0 A, 25 C
input_capacitance_pF|7|/3.5||Ci, 25 C
power_dissipation_capacitance_pF|9|/44||Cpd, VI = GND to VCC
output_high_V|7|4.18/4.31||VOH at VCC = 4.5 V, IOH = -6 mA, 25 C
output_low_V|7|/0.17/0.26||VOL at VCC = 4.5 V, IOL = 6 mA, 25 C
propagation_delay_ns|8|/17/28||tpd, CPR to Qn, VCC = 4.5 V, CL = 50 pF, 25 C|~
! variant | supply_V | Other makers use the same type number, each with its own figures. | the sheet of Nexperia

@ lcsc/C547217 | 74HCT08 | 74HCT08(?!\d|\w\w?\w?[RT]) | Nexperia | quad 2-input AND gate | logic
supply_V|3|4.5/5.0/5.5||recommended operating supply voltage
supply_abs_max_V|3|//7||absolute maximum supply voltage
output_max_mA|3|//25||absolute maximum continuous output current, either sign
quiescent_uA|4|//2.0||ICC, static, VI = VCC or GND, IO = 0 A, 25 C
input_capacitance_pF|4|/3.5||Ci, 25 C
power_dissipation_capacitance_pF|5|/10||Cpd, per package
output_high_V|4|3.98/4.32||VOH at VCC = 4.5 V, IOH = -4 mA, 25 C
output_low_V|4|/0.15/0.26||VOL at VCC = 4.5 V, IOL = 4 mA, 25 C
propagation_delay_ns|5|/9/18||tpd, input to output, VCC = 4.5 V, CL = 50 pF, 25 C
! variant | supply_V | Other makers use the same type number, each with its own figures. | the sheet of Nexperia

@ lcsc/C12490 | 74AHC1G08 | 74AHC1G08(?!\d|[DY][BCPRSZ]\w) | Nexperia | single 2-input AND gate | logic
supply_V|3|2.0/5.0/5.5||recommended operating supply voltage
supply_abs_max_V|3|//7.0||absolute maximum supply voltage
output_max_mA|3|//25||absolute maximum continuous output current, either sign
quiescent_uA|4|//1.0||ICC, static, VI = VCC or GND, IO = 0 A, 25 C
input_capacitance_pF|4|/1.5/10||Ci, 25 C
power_dissipation_capacitance_pF|5|/17||Cpd, CL = 50 pF, f = 1 MHz
output_high_V|4|3.94||VOH at VCC = 4.5 V, IOH = -8 mA, 25 C
output_low_V|4|//0.36||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C
! variant | supply_V | Other makers use the same type number, each with its own figures. | the sheet of Nexperia

@ lcsc/C554650 | 74AHCT32 | 74AHCT32(?!\d|\w\w?\w?[RT]) | Nexperia | quad 2-input OR gate | logic
supply_abs_max_V|3|//7.0||absolute maximum supply voltage
quiescent_uA|5|//2.0||ICC, static, VI = VCC or GND, IO = 0 A, 25 C
input_capacitance_pF|5|/3/10||Ci, VI = VCC or GND, 25 C
output_high_V|5|3.94||VOH at VCC = 4.5 V, IOH = -8 mA, 25 C
! variant | quiescent_uA | Other makers use the same type number, each with its own figures. | the sheet of Nexperia

@ lcsc/C131891 | 74HC166 | 74HC166(?!\d|\w\w?\w?[RT]) | Nexperia | 8-bit parallel-in serial-out shift register | logic
supply_V|6|2.0/5.0/6.0||recommended operating supply voltage
supply_abs_max_V|6|//7||absolute maximum supply voltage
output_max_mA|6|//25||absolute maximum continuous output current, either sign
quiescent_uA|7|//8.0||ICC, static, VI = VCC or GND, IO = 0 A, 25 C
input_capacitance_pF|7|/3.5||Ci, 25 C
power_dissipation_capacitance_pF|9|/41||Cpd, per package
output_high_V|7|3.98/4.32||VOH at VCC = 4.5 V, IOH = -4 mA, 25 C
output_low_V|7|/0.15/0.26||VOL at VCC = 4.5 V, IOL = 4 mA, 25 C
propagation_delay_ns|8|/18/30||tpd, CP to Q7, VCC = 4.5 V, CL = 50 pF, 25 C|~
! variant | supply_V | Other makers use the same type number, each with its own figures. | the sheet of Nexperia

@ lcsc/C27597 | 74HC74 | 74HC74(?!\d|\w\w?\w?[RT]) | Nexperia | dual D flip-flop with preset and clear | logic
supply_V|5|2.0/5.0/6.0||recommended operating supply voltage
supply_abs_max_V|5|//7||absolute maximum supply voltage
output_max_mA|5|//25||absolute maximum continuous output current, either sign
quiescent_uA|6|//40||ICC, static, VI = VCC or GND, IO = 0 A, -40 to 85 C
input_capacitance_pF|6|/3.5||Ci
power_dissipation_capacitance_pF|8|/24||Cpd, CL = 50 pF, f = 1 MHz
output_high_V|6|3.84/4.32||VOH at VCC = 4.5 V, IOH = -4 mA, -40 to 85 C
output_low_V|6|/0.15/0.33||VOL at VCC = 4.5 V, IOL = 4 mA, -40 to 85 C
propagation_delay_ns|7|/17/44||tpd, nCP to nQ, VCC = 4.5 V, CL = 50 pF, -40 to 85 C|~
! variant | supply_V | Other makers use the same type number, each with its own figures. | the sheet of Nexperia

@ lcsc/C55052 | 74LVC1G126 | 74LVC1G126(?!\d|[DY][BCPRSZ]\w) | Nexperia | single buffer, 3-state, enable high | logic
supply_V|4|1.65//5.5||recommended operating supply voltage
supply_abs_max_V|4|//6.5||absolute maximum supply voltage
output_max_mA|4|//50||absolute maximum continuous output current, either sign
quiescent_uA|5|/0.1/4||ICC, static, VI = 5.5 V or GND
input_capacitance_pF|5|/5||Ci
power_dissipation_capacitance_pF|7|/25||Cpd, output enabled
output_high_V|5|2.3||VOH at VCC = 3 V, IOH = -24 mA
output_low_V|5|//0.55||VOL at VCC = 3 V, IOL = 24 mA
propagation_delay_ns|7|0.5/2.0/4.5||tpd, input to output, VCC = 3.3 V, CL = 50 pF, -40 to 85 C
! variant | supply_V | Other makers use the same type number, each with its own figures. | the sheet of Nexperia

@ onsemi/fsusb42 | FSUSB42 | FSUSB42(?![0-9]) | onsemi | USB 2.0 high-speed 2:1 switch | logic
supply_V|3|2.4//4.4||recommended operating supply voltage|^
supply_abs_max_V|3|//5.6||absolute maximum supply voltage|^
quiescent_uA|3|//1||ICC, static, VCC = 4.3 V|~
supply_A|3|//1|1e-6|ICC, quiescent, VCNTRL = 0 or VCC, IOUT = 0, VCC = 4.3 V|~
input_capacitance_pF|4|/1.5/||CIN of the control pins, VCC = 0 V|^
io_on_capacitance_pF|4|/3.7/||CON of D+/D-, VCC = 3.3 V, 240 MHz|^
io_off_capacitance_pF|4|/2.0/||COFF of D1n, D2n, VCC = 3.3 V|^
switch_on_ohm|3|/3.9/6.5||RON, VCC = 3.0 V|^

@ onsemi/fsusb30 | FSUSB30 | FSUSB30(?![0-9]) | onsemi | USB 2.0 high-speed 2:1 switch | logic
supply_V|4|3.0//4.3||recommended operating supply voltage|^
supply_abs_max_V|4|//5.5||absolute maximum supply voltage|^
quiescent_uA|5|//1.0||ICC, static, VCC = 4.3 V|^
supply_A|5|//1.0|1e-6|ICC, quiescent, VCC = 4.3 V|^
input_capacitance_pF|6|/1.5/||CIN of the control pins, VCC = 0 V|^
io_on_capacitance_pF|6|/3.7/||CON of D1n, D2n, Dn, VCC = 3.3 V|^
% Rev. 1.1.8

@ onsemi/fsa2567 | FSA2567 | FSA2567(?![0-9]) | onsemi | dual SIM card switch | logic
supply_V|3|1.65//4.30||recommended operating supply voltage|^
supply_abs_max_V|3|//5.5||absolute maximum supply voltage|^
quiescent_uA|4|//1.0||ICC, static, VCC = 4.3 V|^
input_capacitance_pF|5|/1.5/||CIN of the control pins, VCC = 0 V|^
io_on_capacitance_pF|5|/10/12||COND of RST, CLK, DAT, VCC = 3.3 V|^
io_off_capacitance_pF|5|/3/||COFFD of RST, CLK, DAT, VCC = 3.3 V|^
switch_on_ohm|4|/6.0/10.0||ROND of the data path, VCC = 2.7 V|^

@ onsemi/fst3245 | FST3245 | FST3245(?![0-9]) | onsemi | 8-bit bus switch | logic
supply_V|4|4.0//5.5||recommended operating supply voltage|^
supply_abs_max_V|4|//7.0||absolute maximum supply voltage|^
quiescent_uA|5|//3||ICC, static, VCC = 5.5 V|^
input_capacitance_pF|5|/3/||CIN of the control pin, VCC = 5 V, 25 C|^
io_off_capacitance_pF|5|/5/||CI/O, /OE = VCC = 5 V, 25 C|^
switch_on_ohm|5|/8/15||RON, VCC = 4.5 V, VIN = 2.4 V, 15 mA|^
% Rev. 1.0.3, December 2012

@ onsemi/fxma108 | FXMA108 | FXMA108(?![0-9]) | onsemi | 8-bit auto-direction level translator | logic
supply_V|4|1.65//5.50||recommended operating supply voltage VCCA|^
supply_b_V|4|1.65//5.50||recommended operating supply voltage VCCB|^
supply_abs_max_V|4|//7.0||absolute maximum supply voltage|^
quiescent_uA|6|//10||ICCA, static, VI = VCCI or GND, IO = 0; the sheet prints no sum|~
quiescent_b_uA|6|//10||ICCB, static, VI = VCCI or GND, IO = 0|~
input_capacitance_pF|9|/3/||CIN of the control pin|^
io_capacitance_a_pF|9|/4/||CI/O, An, VCCA = VCCB = 5.0 V|^
power_dissipation_capacitance_pF|9|/28/||CPD, VCCA = VCCB = 5.0 V, 10 MHz|^

@ onsemi/fxma2102 | FXMA2102 | FXMA2102(?![0-9]) | onsemi | 2-bit open-drain level translator | logic
supply_V|4|1.65//5.50||recommended operating supply voltage VCCA|^
supply_b_V|4|1.65//5.50||recommended operating supply voltage VCCB|^
supply_abs_max_V|4|//7.0||absolute maximum supply voltage|^
quiescent_uA|8|//5.0||ICCA, static, VI = VCCI or GND, IO = 0; the sheet prints no sum|~
quiescent_b_uA|8|//5.0||ICCB, static, VI = VCCI or GND, IO = 0|~
input_capacitance_pF|11|/2.2/||CIN of the control pin OE|^
io_off_capacitance_pF|11|/13.0/||CI/O, An, Bn, OE = GND, VCCA = VCCB = 5.0 V|^
power_dissipation_capacitance_pF|11|/13.5/||Cpd, VCCA = VCCB = 5.0 V, 400 kHz|^

@ onsemi/fxl2t245 | FXL2T245 | FXL2T245(?![0-9]) | onsemi | 2-bit dual-supply level translator | logic
supply_V|3|1.1//3.6||recommended operating supply voltage VCCA|^
supply_b_V|3|1.1//3.6||recommended operating supply voltage VCCB|^
supply_abs_max_V|3|//4.6||absolute maximum supply voltage|^
quiescent_uA|5|//20||ICCA, static, VI = VCCI or GND, IO = 0; the sheet prints no sum|~
quiescent_b_uA|5|//20||ICCB, static, VI = VCCI or GND, IO = 0|~
input_capacitance_pF|6|/4/||CIN of OE and T/R, 3.3 V|^
io_off_capacitance_pF|6|/5/||CI/O, An, Bn, 3.3 V|^
power_dissipation_capacitance_pF|6|/20/||CPD, VCCA = VCCB = 3.3 V, 10 MHz|^
propagation_delay_ns|6|//3.5||A to B, VCCA = VCCB = 3.0 to 3.6 V|^

@ onsemi/fxl4t245 | FXL4T245 | FXL4T245(?![0-9]) | onsemi | 4-bit dual-supply level translator | logic
supply_V|4|1.1//3.6||recommended operating supply voltage VCCA|^
supply_b_V|4|1.1//3.6||recommended operating supply voltage VCCB|^
supply_abs_max_V|4|//4.6||absolute maximum supply voltage|^
quiescent_uA|5|//20.0||ICCA, static, VI = VCCI or GND, IO = 0; the sheet prints no sum|~
quiescent_b_uA|5|//20.0||ICCB, static, VI = VCCI or GND, IO = 0|~
input_capacitance_pF|7|/4.0/||CIN of OE and T/R, 3.3 V|^
io_off_capacitance_pF|7|/5.0/||CI/O, An, Bn, 3.3 V|^
power_dissipation_capacitance_pF|7|/20.0/||CPD, VCCA = VCCB = 3.3 V, 10 MHz|^
propagation_delay_ns|6|//3.5||A to B, VCCA = VCCB = 3.0 to 3.6 V, -40 to 85 C|^
% Revised June 2004

@ onsemi/fxl6408 | FXL6408 | FXL6408(?![0-9]) | onsemi | 8-bit I2C port expander with separate I/O supply | port expander
supply_V|3|1.65//3.60||recommended operating supply voltage|^
supply_abs_max_V|3|//4.6||absolute maximum supply voltage|^
supply_A|4|//300|1e-6|ICC, active mode, SCL active, VCC = 1.8 to 3.6 V: VCC pin only, the I/O buffers draw from VDDIO|~
supply_min_A|4|//1.2|1e-6|ICC, standby, SCL static, 25 C|~
input_capacitance_pF|6|/10/||CI of each I/O pin|^

@ onsemi/74lcx16245 | 74LCX16245 | (MC)?74LCX16245(?![0-9]) | onsemi | 16-bit bus transceiver | logic
supply_V|3|1.65//5.5||recommended operating supply voltage|^
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|^
quiescent_uA|4|//10||ICC, static, VCC = 2.3 to 3.6 V|^
input_capacitance_pF|5|/7/||CIN|^
power_dissipation_capacitance_pF|5|/20/||CPD, VCC = 3.3 V, 10 MHz|^
propagation_delay_ns|5|//4.5||D to O, VCC = 3.0 to 3.6 V|^
output_high_V|4|2.2//||VOH at VCC = 3.0 V, IOH = -24 mA|^
output_low_V|4|//0.55||VOL at VCC = 3.0 V, IOL = 24 mA|^

@ onsemi/mc74lvx4245 | MC74LVX4245 | MC74LVX4245(?![0-9]) | onsemi | 8-bit dual-supply level translator, 5 V to 3.3 V | logic
supply_V|3|4.5//5.5||recommended operating supply voltage VCCA|^
supply_b_V|3|2.7//3.6||recommended operating supply voltage VCCB|^
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|^
quiescent_uA|4|//8||ICCA, static, VCCA = 5.5 V, VCCB = 3.6 V, 25 C; the sheet prints no sum|~
quiescent_b_uA|4|//5||ICCB, static, VCCA = 5.5 V, VCCB = 3.6 V, 25 C|~
input_capacitance_pF|4|/4.5/||CIN|^
power_dissipation_capacitance_pF|4|/55/||CPD, B to A, VCCA = 5.0 V|^
propagation_delay_ns|5|1.0/5.3/9.0||tPLH, A to B, CL = 50 pF, 25 C|^

@ onsemi/74lvx3245 | 74LVX3245 | 74LVX3245(?![0-9]) | onsemi | 8-bit dual-supply level translator, 3.3 V to 5 V | logic
supply_V|5|2.7//3.6||recommended operating supply voltage VCCA|^
supply_b_V|5|4.5//5.5||recommended operating supply voltage VCCB|^
supply_abs_max_V|5|//7.0||absolute maximum supply voltage|^
quiescent_uA|6|//5||ICCA, static, VCCA = 3.6 V, VCCB = 5.5 V, 25 C; the sheet prints no sum|~
quiescent_b_uA|6|//8||ICCB, static, VCCA = 3.6 V, VCCB = 5.5 V, 25 C|~
input_capacitance_pF|8|/4.5/||CIN|^
power_dissipation_capacitance_pF|8|/55/||CPD, A to B, VCCA = 3.3 V|^
propagation_delay_ns|8|1.0/5.4/8.0||tPHL, A to B, CL = 50 pF, 25 C|^
% Rev. 1.6, April 2016

@ onsemi/74act138 | 74ACT138 | (?<![A-Z])74ACT138(?![0-9]) | onsemi | 3-to-8 line decoder | logic
supply_V|4|4.5//5.5||recommended operating supply voltage, ACT|^
supply_abs_max_V|4|//6.5||absolute maximum supply voltage|^
quiescent_uA|6|//4.0||ICC, static, VCC = 5.5 V, 25 C|^
input_capacitance_pF|7|/4.5/||CIN|^
power_dissipation_capacitance_pF|7|/60.0/||CPD, VCC = 5.0 V|^
output_high_V|6|3.86//||VOH at VCC = 4.5 V, IOH = -24 mA, 25 C|^
output_low_V|6|//0.36||VOL at VCC = 4.5 V, IOL = 24 mA, 25 C|^

@ onsemi/74act138 | 74AC138 | (?<![A-Z])74AC138(?![0-9]) | onsemi | 3-to-8 line decoder | logic
supply_V|4|2.0//6.0||recommended operating supply voltage, AC|^
supply_abs_max_V|4|//6.5||absolute maximum supply voltage|^
quiescent_uA|5|//4.0||ICC, static, VCC = 5.5 V, 25 C|^
input_capacitance_pF|7|/4.5/||CIN|^
power_dissipation_capacitance_pF|7|/60.0/||CPD, VCC = 5.0 V|^
output_high_V|5|3.86//||VOH at VCC = 4.5 V, IOH = -24 mA, 25 C|^
output_low_V|5|//0.36||VOL at VCC = 4.5 V, IOL = 24 mA, 25 C|^

@ onsemi/mc74ac04 | MC74AC04 | (MC)?74AC04(?![0-9]) | onsemi | hex inverter | logic
supply_V|2|2.0//6.0||recommended operating supply voltage, AC|^
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|^
quiescent_uA|3|//4.0||ICC, static, VCC = 5.5 V, 25 C|^
input_capacitance_pF|4|/4.5/||CIN, VCC = 5.0 V|^
power_dissipation_capacitance_pF|4|/30/||CPD, VCC = 5.0 V|^
output_high_V|3|3.86//||VOH at VCC = 4.5 V, IOH = -24 mA, 25 C|^
output_low_V|3|//0.36||VOL at VCC = 4.5 V, IOL = 24 mA, 25 C|^
theta_ja_K_W|2|116//150||junction to ambient, by package: SOIC-14 NB 116, TSSOP-14 150|~
! variant | quiescent_uA | Other makers use the same type number, each with its own figures. | the sheet of onsemi

@ onsemi/mc74lvx125 | MC74LVX125 | MC74LVX125(?![0-9]) | onsemi | quad 3-state buffer | logic
supply_V|2|2.0//3.6||recommended operating supply voltage|^
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|^
quiescent_uA|2|//4.0||ICC, static, VCC = 3.6 V, 25 C|^
input_capacitance_pF|3|/4/10||Cin, 25 C|^
power_dissipation_capacitance_pF|3|/14/||CPD|^
propagation_delay_ns|3|/4.4/6.2||tPLH, tPHL, input to output, VCC = 3.3 V, CL = 15 pF, 25 C|^

@ onsemi/nc7sb3157 | NC7SB3157 | NC7SB3157(?![0-9]) | onsemi | single-pole double-throw analog switch | logic
supply_V|3|1.65//5.50||recommended operating supply voltage|^
supply_abs_max_V|3|//7.0||absolute maximum supply voltage|^
quiescent_uA|4|//1||ICC, static, VCC = 5.5 V, 25 C|^
input_capacitance_pF|5|/2.3/||CIN of the control pin, VCC = 0 V, 25 C|^
io_off_capacitance_pF|5|/6.5/||CIO-B, VCC = 5.0 V, 25 C|^
io_on_capacitance_pF|5|/18.5/||CIOA-ON, VCC = 5.0 V, 25 C|^
switch_on_ohm|4|/3.0/7.0||RON, VCC = 4.5 V, VIN = 0 V, 30 mA|^
theta_ja_K_W|3|/270/||junction to ambient, package SC70 270|~

@ onsemi/nlas3157 | NLAS3157 | NLAS3157(?![0-9]) | onsemi | single-pole double-throw analog switch | logic
supply_V|2|1.65//4.5||recommended operating supply voltage|^
supply_abs_max_V|2|//5.5||absolute maximum supply voltage|^
quiescent_uA|3|//1.0||ICC, static, VCC = 1.65 to 4.5 V|^
input_capacitance_pF|4|/1.0/||CIN of the control pin, VCC = 0 V, 10 MHz|^
io_on_capacitance_pF|4|/7.5/||CON, VCC = 3.3 V, 1 MHz|^
io_off_capacitance_pF|4|/3.8/||COFF, VCC = 3.3 V|^

@ onsemi/nlsv1t34 | NLSV1T34 | NLV?SV1T34(?![0-9]) | onsemi | 1-bit dual-supply level translator | logic
supply_V|2|0.9//4.5||recommended operating supply voltage VCCA|^
supply_b_V|2|0.9//4.5||recommended operating supply voltage VCCB|^
supply_abs_max_V|2|//5.5||absolute maximum supply voltage|^
quiescent_uA|3|//4.0||ICCA + ICCB, static, IO = 0|^
io_capacitance_a_pF|4|/5.0/||CI/O, VCCA = VCCB = 3.3 V|^
power_dissipation_capacitance_pF|4|/5.0/||CPD, VCCA = VCCB = 3.3 V, 10 MHz|^

@ onsemi/nlsv2t244 | NLSV2T244 | NLV?SV2T244(?![0-9]) | onsemi | 2-bit dual-supply level translator | logic
supply_V|3|0.9//4.5||recommended operating supply voltage VCCA|^
supply_b_V|3|0.9//4.5||recommended operating supply voltage VCCB|^
supply_abs_max_V|3|//5.5||absolute maximum supply voltage|^
quiescent_uA|4|//2.0||ICCA + ICCB, static, IO = 0|^
input_capacitance_pF|5|/3.5/||CIN of the control pin, 3.3 V|^
io_capacitance_a_pF|5|/5.0/||CI/O, VCCA = VCCB = 3.3 V|^
power_dissipation_capacitance_pF|5|/20/||CPD, VCCA = VCCB = 3.3 V, 10 MHz|^

@ onsemi/nlsv4t244 | NLSV4T244 | NLV?SV4T244(?![0-9]) | onsemi | 4-bit dual-supply level translator | logic
supply_V|3|0.9//4.5||recommended operating supply voltage VCCA|^
supply_b_V|3|0.9//4.5||recommended operating supply voltage VCCB|^
supply_abs_max_V|3|//5.5||absolute maximum supply voltage|^
quiescent_uA|4|//4.0||ICCA + ICCB, static, IO = 0|^
input_capacitance_pF|5|/3.5/||CIN of the control pin, 3.3 V|^
io_capacitance_a_pF|5|/5.0/||CI/O, VCCA = VCCB = 3.3 V|^
power_dissipation_capacitance_pF|5|/20/||CPD, VCCA = VCCB = 3.3 V, 10 MHz|^

@ onsemi/nlsx4373 | NLSX4373 | NLV?SX4373(?![0-9]) | onsemi | 2-bit open-drain level translator | logic
supply_V|3|1.5//5.5||recommended operating supply voltage VL|^
supply_b_V|3|1.5//5.5||recommended operating supply voltage VCC|^
supply_abs_max_V|3|//7.0||absolute maximum supply voltage|^
quiescent_uA|4|/0.3/1.5||IQVL, I/O unconnected, enabled; the sheet prints no sum|~
quiescent_b_uA|4|/0.5/2.0||IQVCC, I/O unconnected, enabled|~

@ onsemi/nlsx5011 | NLSX5011 | NLSX5011(?![0-9]) | onsemi | 1-bit auto-direction level translator | logic
supply_V|3|0.9//4.5||recommended operating supply voltage VL|^
supply_b_V|3|0.9//4.5||recommended operating supply voltage VCC|^
supply_abs_max_V|3|//5.5||absolute maximum supply voltage|^
quiescent_uA|4|//1||IQVL, static, -40 to 85 C; the sheet prints no sum|~
quiescent_b_uA|4|//1||IQVCC, static, -40 to 85 C|~

@ onsemi/nlsx4014 | NLSX4014 | NLV?SX4014(?![0-9]) | onsemi | 4-bit auto-direction level translator | logic
supply_V|4|1.3//4.5||recommended operating supply voltage VCC|^
supply_abs_max_V|4|//5.5||absolute maximum supply voltage|^
quiescent_uA|6|//1.0||IQ-VCC, static, enabled, I/O unloaded; the sheet prints no sum|~
quiescent_b_uA|6|//1.0||IQ-VL, static, enabled, I/O unloaded|~
supply_b_V|4|0.9//||recommended operating supply voltage VL; the upper limit is VCC - 0.4 V|~

@ onsemi/nlsx3018 | NLSX3018 | NLSX3018(?![0-9]) | onsemi | 8-bit auto-direction level translator | logic
supply_V|4|1.3//4.5||recommended operating supply voltage VCC|^
supply_abs_max_V|4|//5.5||absolute maximum supply voltage|^
quiescent_uA|5|//1.0||IQ-VCC, static, enabled, I/O unloaded; the sheet prints no sum|~
quiescent_b_uA|5|//1.0||IQ-VL, static, enabled, I/O unloaded|~
supply_b_V|4|0.9//||recommended operating supply voltage VL; the upper limit is VCC - 0.4 V|~

@ onsemi/pca9655e | PCA9655E | PCA9655E(?![0-9]) | onsemi | 16-bit I2C port expander with pull-ups | port expander
supply_V|4|1.65//5.5||recommended operating supply voltage|^
supply_abs_max_V|4|//7.0||absolute maximum supply voltage|^
quiescent_uA|5|/0.25/1||ISTB, standby, no load, inputs at VDD; 1.5 mA max with all inputs at 0 V, where the pull-ups conduct|~
input_capacitance_pF|5|/4.6/6||CI of SCL|^
io_capacitance_a_pF|5|/5.0/6.0||CI/O of the ports|^
theta_ja_K_W|4|68//91||junction to ambient, by package: SOIC-24 85, TSSOP-24 91, WQFN24 68|~
# The sheet prints standby currents only, no operating current: supply_A is left out. The sheet marks the part as discontinued.

@ onsemi/pca9654e | PCA9654E | PCA9654EA?(?![0-9]) | onsemi | 8-bit I2C port expander with pull-ups | port expander
supply_V|4|1.65//5.5||recommended operating supply voltage|^
supply_abs_max_V|4|//7.0||absolute maximum supply voltage|^
supply_A|5|/104/|1e-6|IDD, operating mode, no load, fSCL = 100 kHz|~
supply_max_A|5|//700|1e-6|ISTB, standby, no load, all inputs at 0 V: the pull-ups conduct|~
supply_min_A|5|/0.25/1|1e-6|ISTB, standby, no load, inputs at VDD|~
input_capacitance_pF|5|//6||CI of SCL|^
io_capacitance_a_pF|5|/3.7/5||CI/O of the ports|^
theta_ja_K_W|4|79//124||junction to ambient, by package: SOIC-16 82, TSSOP-16 124, WQFN16 79, QFN16 80|~

@ onsemi/mc14051b | MC14051B | (MC|NLV)14051B?(?![0-9]) | onsemi | 8-channel analog multiplexer | logic
supply_V|3|3.0//18||supply voltage range, VDD to VEE|^
supply_abs_max_V|1|//18.0||absolute maximum supply voltage, VDD to VEE|^
quiescent_uA|3|/0.005/5.0||IDD, static, VDD = 5 V, 25 C|^
input_capacitance_pF|3|/5.0/7.5||Cin of the control inputs, 25 C|^
switch_on_ohm|3|/250/1050||Ron, VDD - VEE = 5 V, 25 C|^
# Supply current at VDD = 5 V: 0.07 uA for each kHz of the control input, plus IDD (page 3).

@ onsemi/mc74hc4051a | MC74HC4051A | (MC|NLV)74HC4051A?(?![0-9]) | onsemi | 8-channel analog multiplexer | logic
supply_V|4|2.0//6.0||recommended operating supply voltage VCC to GND|^
supply_abs_max_V|3|//7.0||absolute maximum supply voltage VCC to GND|^
quiescent_uA|4|//1||ICC, static, VEE = GND, VCC = 6.0 V, 25 C|^
input_capacitance_pF|5|//10||Cin of the select and enable inputs|^
power_dissipation_capacitance_pF|5|/45/||CPD, HC4051A|^
switch_on_ohm|5|//190||Ron, VCC = 4.5 V, VEE = 0 V, 25 C|^

@ onsemi/mm74hc00 | MM74HC00 | MM74HC00(?![0-9]) | onsemi | quad 2-input NAND gate | logic
supply_V|2|2//6||recommended operating supply voltage|^
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|^
quiescent_uA|3|//2.0||ICC, static, VCC = 6.0 V, 25 C|^
input_capacitance_pF|4|/5/10||CIN, 25 C|^
power_dissipation_capacitance_pF|4|/20/||CPD, per gate|^
propagation_delay_ns|4|/9/18||tPHL, tPLH, input to output, VCC = 4.5 V, CL = 50 pF, 25 C|^
transition_time_ns|4|/8/15||tTLH, tTHL, VCC = 4.5 V, CL = 50 pF, 25 C|^

@ onsemi/mm74hc04 | MM74HC04 | MM74HC04(?![0-9]) | onsemi | hex inverter | logic
supply_V|2|2//6||recommended operating supply voltage|^
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|^
quiescent_uA|3|//2.0||ICC, static, VCC = 6.0 V, 25 C|^
input_capacitance_pF|3|/5/10||CIN, 25 C|^
power_dissipation_capacitance_pF|3|/20/||CPD, per gate|^
propagation_delay_ns|3|/11/19||tPHL, tPLH, input to output, VCC = 4.5 V, CL = 50 pF, 25 C|^

@ onsemi/mm74hc14 | MM74HC14 | MM74HC14(?![0-9]) | onsemi | hex Schmitt-trigger inverter | logic
supply_V|2|2//6||recommended operating supply voltage|^
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|^
quiescent_uA|3|//2.0||ICC, static, VCC = 6.0 V, 25 C|^
input_capacitance_pF|4|/5/10||CIN, 25 C|^
power_dissipation_capacitance_pF|4|/27/||CPD, per gate|^
propagation_delay_ns|4|/13/25||tPHL, tPLH, input to output, VCC = 4.5 V, CL = 50 pF, 25 C|^
transition_time_ns|4|/8/15||tTLH, tTHL, VCC = 4.5 V, CL = 50 pF, 25 C|^

@ onsemi/mm74hc164 | MM74HC164 | MM74HC164(?![0-9]) | onsemi | 8-bit serial-in parallel-out shift register | logic
supply_V|2|2//6||recommended operating supply voltage|^
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|^
quiescent_uA|3|//8.0||ICC, static, VCC = 6.0 V, 25 C|^
input_capacitance_pF|4|/5/10||CIN, 25 C|^
power_dissipation_capacitance_pF|4|/150/||CPD, per package, VCC = 5.0 V|^
propagation_delay_ns|4|//35||tPHL, tPLH, Clock to Output, VCC = 4.5 V, CL = 50 pF, 25 C|^
transition_time_ns|4|//15||tTHL, tTLH, VCC = 4.5 V, CL = 50 pF, 25 C|^

@ onsemi/mm74hct14 | MM74HCT14 | MM74HCT14(?![0-9]) | onsemi | hex Schmitt-trigger inverter with TTL inputs | logic
supply_V|2|4.5//5.5||recommended operating supply voltage|^
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|^
quiescent_uA|3|//1.0||ICC, static, VCC = 5.5 V, 25 C|^
input_capacitance_pF|3|/5/10||CIN, 25 C|^
power_dissipation_capacitance_pF|3|/25/||CPD, per gate|^
propagation_delay_ns|3|//20||tPHL, tPLH, input to output, VCC = 5 V +/- 10%, CL = 50 pF, 25 C|~
transition_time_ns|3|/9/15||tTLH, tTHL, VCC = 5 V +/- 10%, CL = 50 pF, 25 C|~

@ onsemi/mm74hct245 | MM74HCT245 | MM74HCT245(?![0-9]) | onsemi | octal bus transceiver with TTL inputs | logic
supply_V|3|4.5//5.5||recommended operating supply voltage|^
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|^
quiescent_uA|4|//8||ICC, static, VCC = 5.5 V, 25 C|^
input_capacitance_pF|5|/10/15||CIN, 25 C|^
power_dissipation_capacitance_pF|5|/100/||CPD, outputs enabled (7 pF disabled)|^^
propagation_delay_ns|5|/17/23||tPHL, tPLH, data to output, CL = 50 pF, VCC = 5 V +/- 10%, 25 C|^
transition_time_ns|5|/8/12||tTHL, tTLH, CL = 50 pF, 25 C|^

@ onsemi/mm74hc595 | MM74HC595 | MM74HC595(?![0-9]) | onsemi | 8-bit shift register with output latches | logic
supply_V|4|2//6||recommended operating supply voltage|^
supply_abs_max_V|4|//6.5||absolute maximum supply voltage|^
quiescent_uA|5|//8.0||ICC, static, VCC = 6.0 V, 25 C|^
propagation_delay_ns|6|/21.0/35.0||tPHL, tPLH, RCK to QA..QH, VCC = 4.5 V, CL = 50 pF, 25 C|^^

@ onsemi/mc74hc1g00 | MC74HC1G00 | (MC)?74HC1G00(?![0-9G]) | onsemi | single 2-input NAND gate | logic
supply_V|3|2.0//6.0||recommended operating supply voltage|~
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|~
output_max_mA|2|//12.5||absolute maximum output current of one pin|~
quiescent_uA|3|//1.0||ICC, static, VI = VCC or GND, VCC = 6 V, 25 C|~
input_capacitance_pF|4|/5/10||CIN, 25 C|~
power_dissipation_capacitance_pF|4|/10/||CPD, VCC = 5 V, 25 C|~
output_high_V|3|4.18//||VOH at VCC = 4.5 V, IOH = -2 mA, 25 C|~
output_low_V|3|/0.17/0.26||VOL at VCC = 4.5 V, IOL = 2 mA, 25 C|~
propagation_delay_ns|4|/8/20||tPLH, tPHL, A or B to Y, VCC = 4.5 V, CL = 50 pF, 25 C|~
transition_time_ns|4|/11/25||tTLH, tTHL, VCC = 4.5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|2|320//377||junction to ambient, by package: SC-88A 377, SC-74A 320|~
! variant | quiescent_uA | Other makers use the same type number, each with its own figures. | the sheet of onsemi

@ onsemi/mc74hc1g02 | MC74HC1G02 | (MC)?74HC1G02(?![0-9G]) | onsemi | single 2-input NOR gate | logic
supply_V|2|2.0//6.0||recommended operating supply voltage|~
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|~
output_max_mA|2|//12.5||absolute maximum output current of one pin|~
quiescent_uA|3|//1.0||ICC, static, VI = VCC or GND, VCC = 6 V, 25 C|~
input_capacitance_pF|3|/5/10||CIN, 25 C|~
power_dissipation_capacitance_pF|3|/10/||CPD, VCC = 5 V, 25 C|~
output_high_V|3|4.18//||VOH at VCC = 4.5 V, IOH = -2 mA, 25 C|~
output_low_V|3|/0.17/0.26||VOL at VCC = 4.5 V, IOL = 2 mA, 25 C|~
propagation_delay_ns|3|/8/20||tPLH, tPHL, A or B to Y, VCC = 4.5 V, CL = 50 pF, 25 C|~
transition_time_ns|3|/11/25||tTLH, tTHL, VCC = 4.5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|2|320//377||junction to ambient, by package: SC-88A 377, SC-74A 320|~
! variant | quiescent_uA | Other makers use the same type number, each with its own figures. | the sheet of onsemi

@ onsemi/mc74hc1g04 | MC74HC1G04 | (MC)?74HC1G04(?![0-9G]) | onsemi | single inverter | logic
supply_V|2|2.0//6.0||recommended operating supply voltage|~
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|~
output_max_mA|2|//12.5||absolute maximum output current of one pin|~
quiescent_uA|3|//1.0||ICC, static, VI = VCC or GND, VCC = 6 V, 25 C|~
input_capacitance_pF|3|/5/10||CIN, 25 C|~
power_dissipation_capacitance_pF|3|/10/||CPD, VCC = 5 V, 25 C|~
output_high_V|3|4.18//||VOH at VCC = 4.5 V, IOH = -2 mA, 25 C|~
output_low_V|3|/0.17/0.26||VOL at VCC = 4.5 V, IOL = 2 mA, 25 C|~
propagation_delay_ns|3|/8/20||tPLH, tPHL, A to Y, VCC = 4.5 V, CL = 50 pF, 25 C|~
transition_time_ns|3|/11/25||tTLH, tTHL, VCC = 4.5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|2|320//377||junction to ambient, by package: SC-88A 377, SC-74A 320|~
! variant | quiescent_uA | Other makers use the same type number, each with its own figures. | the sheet of onsemi

@ onsemi/mc74hc1g08 | MC74HC1G08 | (MC)?74HC1G08(?![0-9G]) | onsemi | single 2-input AND gate | logic
supply_V|3|2.0//6.0||recommended operating supply voltage|~
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|~
output_max_mA|2|//12.5||absolute maximum output current of one pin|~
quiescent_uA|3|//1.0||ICC, static, VI = VCC or GND, VCC = 6 V, 25 C|~
input_capacitance_pF|4|/5/10||CIN, 25 C|~
power_dissipation_capacitance_pF|4|/10/||CPD, VCC = 5 V, 25 C|~
output_high_V|3|4.18//||VOH at VCC = 4.5 V, IOH = -2 mA, 25 C|~
output_low_V|3|/0.17/0.26||VOL at VCC = 4.5 V, IOL = 2 mA, 25 C|~
propagation_delay_ns|4|/8/20||tPLH, tPHL, A or B to Y, VCC = 4.5 V, CL = 50 pF, 25 C|~
transition_time_ns|4|/11/25||tTLH, tTHL, VCC = 4.5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|2|320//377||junction to ambient, by package: SC-88A 377, SC-74A 320|~
! variant | quiescent_uA | Other makers use the same type number, each with its own figures. | the sheet of onsemi

@ onsemi/mc74hc1g14 | MC74HC1G14 | (MC)?74HC1G14(?![0-9G]) | onsemi | single inverter, Schmitt-trigger input | logic
supply_V|2|2.0//6.0||recommended operating supply voltage|~
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|~
output_max_mA|2|//12.5||absolute maximum output current of one pin|~
quiescent_uA|3|//1.0||ICC, static, VI = VCC or GND, VCC = 6 V, 25 C|~
input_capacitance_pF|3|/5/10||CIN, 25 C|~
power_dissipation_capacitance_pF|3|/10/||CPD, VCC = 5 V, 25 C|~
output_high_V|3|4.18//||VOH at VCC = 4.5 V, IOH = -2 mA, 25 C|~
output_low_V|3|/0.17/0.26||VOL at VCC = 4.5 V, IOL = 2 mA, 25 C|~
propagation_delay_ns|3|/7.5/20||tPLH, tPHL, A to Y, VCC = 4.5 V, CL = 50 pF, 25 C|~
transition_time_ns|3|/11/25||tTLH, tTHL, VCC = 4.5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|2|320//377||junction to ambient, by package: SC-88A 377, SC-74A 320|~
! variant | quiescent_uA | Other makers use the same type number, each with its own figures. | the sheet of onsemi

@ onsemi/mc74hc1g32 | MC74HC1G32 | (MC)?74HC1G32(?![0-9G]) | onsemi | single 2-input OR gate | logic
supply_V|3|2.0//6.0||recommended operating supply voltage|~
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|~
output_max_mA|2|//12.5||absolute maximum output current of one pin|~
quiescent_uA|3|//1.0||ICC, static, VI = VCC or GND, VCC = 6 V, 25 C|~
input_capacitance_pF|4|/5/10||CIN, 25 C|~
power_dissipation_capacitance_pF|4|/10/||CPD, VCC = 5 V, 25 C|~
output_high_V|3|4.18//||VOH at VCC = 4.5 V, IOH = -2 mA, 25 C|~
output_low_V|3|/0.17/0.26||VOL at VCC = 4.5 V, IOL = 2 mA, 25 C|~
propagation_delay_ns|4|/8/20||tPLH, tPHL, A or B to Y, VCC = 4.5 V, CL = 50 pF, 25 C|~
transition_time_ns|4|/11/25||tTLH, tTHL, VCC = 4.5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|2|320//377||junction to ambient, by package: SC-88A 377, SC-74A 320|~
! variant | quiescent_uA | Other makers use the same type number, each with its own figures. | the sheet of onsemi

@ onsemi/mc74hc1gu04 | MC74HC1GU04 | (MC)?74HC1GU04(?![0-9G]) | onsemi | single unbuffered inverter | logic
supply_V|3|2.0//6.0||recommended operating supply voltage|~
supply_abs_max_V|2|//7.0||absolute maximum supply voltage|~
output_max_mA|2|//12.5||absolute maximum output current of one pin|~
quiescent_uA|3|//1.0||ICC, static, VI = VCC or GND, VCC = 6 V, 25 C|~
input_capacitance_pF|4|/5/10||CIN, 25 C|~
power_dissipation_capacitance_pF|4|/10/||CPD, VCC = 5 V, 25 C|~
output_high_V|3|4.18//||VOH at VCC = 4.5 V, IOH = -2 mA, 25 C|~
output_low_V|3|/0.17/0.26||VOL at VCC = 4.5 V, IOL = 2 mA, 25 C|~
propagation_delay_ns|4|/7/20||tPLH, tPHL, A to Y, VCC = 4.5 V, CL = 50 pF, 25 C|~
transition_time_ns|4|/12/25||tTLH, tTHL, VCC = 4.5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|2|320//377||junction to ambient, by package: SC-88A 377, SC-74A 320|~
! variant | quiescent_uA | Other makers use the same type number, each with its own figures. | the sheet of onsemi

@ onsemi/mc74vhc1g00 | MC74VHC1G00 | MC74VHC1G00(?![0-9]) | onsemi | single 2-input NAND gate | logic
supply_V|3|2.0//5.5||recommended operating supply voltage|~
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|~
output_max_mA|3|//25||absolute maximum output current of one pin|~
quiescent_uA|4|//1.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
input_capacitance_pF|5|/4.0/10||CIN, 25 C|~
power_dissipation_capacitance_pF|5|/8.0/||CPD, VCC = 5 V, 25 C|~
output_high_V|4|3.94//||VOH at VCC = 4.5 V, IOH = -8 mA, 25 C|~
output_low_V|4|//0.36||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C|~
propagation_delay_ns|5|/3.8/7.5||tPLH, tPHL, A or B to Y, VCC = 5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|3|154//377||junction to ambient, by package: SC-88A 377, SC-74A 320, SOT-953 254, UDFN6 154|~

@ onsemi/mc74vhc1g00 | MC74VHC1GT00 | MC74VHC1GT00(?![0-9]) | onsemi | single 2-input NAND gate, TTL-level input | logic
supply_V|3|2.0//5.5||recommended operating supply voltage|~
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|~
output_max_mA|3|//25||absolute maximum output current of one pin|~
quiescent_uA|5|//1.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
input_capacitance_pF|5|/4.0/10||CIN, 25 C|~
power_dissipation_capacitance_pF|5|/8.0/||CPD, VCC = 5 V, 25 C|~
output_high_V|5|3.94//||VOH at VCC = 4.5 V, IOH = -8 mA, 25 C|~
output_low_V|5|//0.36||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C|~
propagation_delay_ns|5|/3.8/7.5||tPLH, tPHL, A or B to Y, VCC = 5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|3|154//377||junction to ambient, by package: SC-88A 377, SC-74A 320, SOT-953 254, UDFN6 154|~

@ onsemi/mc74vhc1g04 | MC74VHC1G04 | MC74VHC1G04(?![0-9]) | onsemi | single inverter | logic
supply_V|4|2.0//5.5||recommended operating supply voltage|~
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|~
output_max_mA|3|//25||absolute maximum output current of one pin|~
quiescent_uA|4|//1.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
input_capacitance_pF|5|/4.0/10||CIN, 25 C|~
power_dissipation_capacitance_pF|5|/8.0/||CPD, VCC = 5 V, 25 C|~
output_high_V|4|3.94//||VOH at VCC = 4.5 V, IOH = -8 mA, 25 C|~
output_low_V|4|//0.36||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C|~
propagation_delay_ns|5|/4.5/7.5||tPLH, tPHL, A to Y, VCC = 5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|3|154//377||junction to ambient, by package: SC-88A 377, SC-74A 320, SOT-953 254, UDFN6 154|~

@ onsemi/mc74vhc1g04 | MC74VHC1GT04 | MC74VHC1GT04(?![0-9]) | onsemi | single inverter, TTL-level input | logic
supply_V|4|2.0//5.5||recommended operating supply voltage|~
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|~
output_max_mA|3|//25||absolute maximum output current of one pin|~
quiescent_uA|5|//1.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
input_capacitance_pF|5|/4.0/10||CIN, 25 C|~
power_dissipation_capacitance_pF|5|/8.0/||CPD, VCC = 5 V, 25 C|~
output_high_V|5|3.94//||VOH at VCC = 4.5 V, IOH = -8 mA, 25 C|~
output_low_V|5|//0.36||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C|~
propagation_delay_ns|5|/4.5/7.5||tPLH, tPHL, A to Y, VCC = 5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|3|154//377||junction to ambient, by package: SC-88A 377, SC-74A 320, SOT-953 254, UDFN6 154|~

@ onsemi/mc74vhc1g32 | MC74VHC1G32 | MC74VHC1G32(?![0-9]) | onsemi | single 2-input OR gate | logic
supply_V|4|2.0//5.5||recommended operating supply voltage|~
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|~
output_max_mA|3|//25||absolute maximum output current of one pin|~
quiescent_uA|4|//1.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
input_capacitance_pF|5|/4.0/10||CIN, 25 C|~
power_dissipation_capacitance_pF|5|/8.0/||CPD, VCC = 5 V, 25 C|~
output_high_V|4|3.94//||VOH at VCC = 4.5 V, IOH = -8 mA, 25 C|~
output_low_V|4|//0.36||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C|~
propagation_delay_ns|5|/4.4/7.5||tPLH, tPHL, A to Y, VCC = 5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|3|154//377||junction to ambient, by package: SC-88A 377, SC-74A 320, SOT-553 324, SOT-953 254, UDFN6 154|~

@ onsemi/mc74vhc1g32 | MC74VHC1GT32 | MC74VHC1GT32(?![0-9]) | onsemi | single 2-input OR gate, TTL-level input | logic
supply_V|4|2.0//5.5||recommended operating supply voltage|~
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|~
output_max_mA|3|//25||absolute maximum output current of one pin|~
quiescent_uA|5|//1.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
input_capacitance_pF|5|/4.0/10||CIN, 25 C|~
power_dissipation_capacitance_pF|5|/8.0/||CPD, VCC = 5 V, 25 C|~
output_high_V|5|3.94//||VOH at VCC = 4.5 V, IOH = -8 mA, 25 C|~
output_low_V|5|//0.36||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C|~
propagation_delay_ns|5|/4.4/7.5||tPLH, tPHL, A to Y, VCC = 5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|3|154//377||junction to ambient, by package: SC-88A 377, SC-74A 320, SOT-553 324, SOT-953 254, UDFN6 154|~

@ onsemi/mc74vhc1g126 | MC74VHC1G126 | MC74VHC1G126(?![0-9]) | onsemi | single buffer with 3-state output, enable high | logic
supply_V|4|2.0//5.5||recommended operating supply voltage|~
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|~
output_max_mA|3|//25||absolute maximum output current of one pin|~
quiescent_uA|4|//1.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
input_capacitance_pF|6|/4.0/10||CIN, 25 C|~
power_dissipation_capacitance_pF|6|/8.0/||CPD, VCC = 5 V, 25 C|~
output_high_V|4|3.94//||VOH at VCC = 4.5 V, IOH = -8 mA, 25 C|~
output_low_V|4|//0.36||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C|~
propagation_delay_ns|6|/4.5/7.5||tPLH, tPHL, A to Y, VCC = 5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|3|154//377||junction to ambient, by package: SC-88A 377, SC-74A 320, SOT-953 254, UDFN6 154|~

@ onsemi/mc74vhc1g126 | MC74VHC1GT126 | MC74VHC1GT126(?![0-9]) | onsemi | single buffer with 3-state output, enable high, TTL-level input | logic
supply_V|4|2.0//5.5||recommended operating supply voltage|~
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|~
output_max_mA|3|//25||absolute maximum output current of one pin|~
quiescent_uA|5|//1.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
input_capacitance_pF|6|/4.0/10||CIN, 25 C|~
power_dissipation_capacitance_pF|6|/8.0/||CPD, VCC = 5 V, 25 C|~
output_high_V|5|3.94//||VOH at VCC = 4.5 V, IOH = -8 mA, 25 C|~
output_low_V|5|//0.36||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C|~
propagation_delay_ns|6|/4.5/7.5||tPLH, tPHL, A to Y, VCC = 5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|3|154//377||junction to ambient, by package: SC-88A 377, SC-74A 320, SOT-953 254, UDFN6 154|~

@ onsemi/mc74vhc1g50 | MC74VHC1G50 | MC74VHC1G50(?![0-9]) | onsemi | single buffer | logic
supply_V|4|2.0//5.5||recommended operating supply voltage|~
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|~
output_max_mA|3|//25||absolute maximum output current of one pin|~
quiescent_uA|4|//1.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
input_capacitance_pF|5|/4.0/10||CIN, 25 C|~
power_dissipation_capacitance_pF|5|/8.0/||CPD, VCC = 5 V, 25 C|~
output_high_V|4|3.94//||VOH at VCC = 4.5 V, IOH = -8 mA, 25 C|~
output_low_V|4|//0.36||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C|~
propagation_delay_ns|5|/4.5/7.5||tPLH, tPHL, A to Y, VCC = 5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|3|154//377||junction to ambient, by package: SC-88A 377, SC-74A 320, SOT-553 324, SOT-953 254, UDFN6 154|~

@ onsemi/mc74vhc1g50 | MC74VHC1GT50 | MC74VHC1GT50(?![0-9]) | onsemi | single buffer, TTL-level input | logic
supply_V|4|2.0//5.5||recommended operating supply voltage|~
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|~
output_max_mA|3|//25||absolute maximum output current of one pin|~
quiescent_uA|5|//1.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
input_capacitance_pF|5|/4.0/10||CIN, 25 C|~
power_dissipation_capacitance_pF|5|/8.0/||CPD, VCC = 5 V, 25 C|~
output_high_V|5|3.94//||VOH at VCC = 4.5 V, IOH = -8 mA, 25 C|~
output_low_V|5|//0.36||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C|~
propagation_delay_ns|5|/4.5/7.5||tPLH, tPHL, A to Y, VCC = 5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|3|154//377||junction to ambient, by package: SC-88A 377, SC-74A 320, SOT-553 324, SOT-953 254, UDFN6 154|~

@ onsemi/mc74vhc1g86 | MC74VHC1G86 | MC74VHC1G86(?![0-9]) | onsemi | single 2-input XOR gate | logic
supply_V|4|2.0//5.5||recommended operating supply voltage|~
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|~
output_max_mA|3|//25||absolute maximum output current of one pin|~
quiescent_uA|4|//1.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
input_capacitance_pF|5|/4.0/10||CIN, 25 C|~
power_dissipation_capacitance_pF|5|/8.0/||CPD, VCC = 5 V, 25 C|~
propagation_delay_ns|5|/4.2/8.8||tPLH, tPHL, A or B to Y, VCC = 5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|3|320//377||junction to ambient, by package: SC-88A 377, SC-74A 320|~

@ onsemi/mc74vhc1g86 | MC74VHC1GT86 | MC74VHC1GT86(?![0-9]) | onsemi | single 2-input XOR gate, TTL-level input | logic
supply_V|4|2.0//5.5||recommended operating supply voltage|~
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|~
output_max_mA|3|//25||absolute maximum output current of one pin|~
quiescent_uA|5|//1.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
input_capacitance_pF|5|/4.0/10||CIN, 25 C|~
power_dissipation_capacitance_pF|5|/8.0/||CPD, VCC = 5 V, 25 C|~
propagation_delay_ns|5|/4.2/8.8||tPLH, tPHL, A or B to Y, VCC = 5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|3|320//377||junction to ambient, by package: SC-88A 377, SC-74A 320|~

@ onsemi/nc7sz38 | NC7SZ38 | NC7SZ38(?![0-9]) | onsemi | single 2-input NAND gate, open-drain output | logic
supply_V|3|1.65//5.5||recommended operating supply voltage|~
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|~
output_max_mA|3|//50||absolute maximum output current of one pin|~
quiescent_uA|4|//2||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
input_capacitance_pF|4|/4.0/||CIN, VCC = 0 V, 25 C|~
power_dissipation_capacitance_pF|4|/5.1/||CPD, VCC = 3.3 V, 25 C|~
output_low_V|4|/0.22/0.55||VOL at VCC = 3 V, IOL = 24 mA, 25 C|~
propagation_delay_ns|4|/2.8/5.0||tPZL, input to output, VCC = 3.3 V, CL = 50 pF, 25 C|~
theta_ja_K_W|3|154//377||junction to ambient, by package: SC-74A 320, SC-88A 377, MicroPak 154, MicroPak2 154|~

@ onsemi/nc7sv08 | NC7SV08 | NC7SV08(?![0-9]) | onsemi | single 2-input AND gate, 0.9 V to 3.6 V | logic
supply_V|3|0.9//3.6||recommended operating supply voltage|~
supply_abs_max_V|2|//4.3||absolute maximum supply voltage|~
output_max_mA|2|//50||absolute maximum output current of one pin|~
quiescent_uA|4|//0.9||ICC, static, VI = VCC or GND, VCC = 0.9 to 3.6 V, 25 C|~
input_capacitance_pF|4|/2.0/||CIN, VCC = 0 V, 25 C|~
power_dissipation_capacitance_pF|4|/8.0/||CPD, VCC = 0.9 to 3.6 V, f = 10 MHz, 25 C|~
output_high_V|3|2.2//||VOH at VCC = 2.7 to 3.6 V, IOH = -24 mA, 25 C|~
output_low_V|4|//0.55||VOL at VCC = 2.7 to 3.6 V, IOL = 24 mA, 25 C|~
propagation_delay_ns|4|/1.6/2.3||tPLH, tPHL, A or B to Y, VCC = 2.7 to 3.6 V, CL = 30 pF, 25 C|~
theta_ja_K_W|2|154//377||junction to ambient, by package: SC-88A 377, MicroPak 154|~

@ onsemi/nc7sv32 | NC7SV32 | NC7SV32(?![0-9]) | onsemi | single 2-input OR gate, 0.9 V to 3.6 V | logic
supply_V|3|0.9//3.6||recommended operating supply voltage|~
supply_abs_max_V|2|//4.3||absolute maximum supply voltage|~
output_max_mA|2|//50||absolute maximum output current of one pin|~
quiescent_uA|4|//0.9||ICC, static, VI = VCC or GND, VCC = 0.9 to 3.6 V, 25 C|~
input_capacitance_pF|4|/2.0/||CIN, VCC = 0 V, 25 C|~
power_dissipation_capacitance_pF|4|/8.0/||CPD, VCC = 0.9 to 3.6 V, f = 10 MHz, 25 C|~
output_high_V|3|2.2//||VOH at VCC = 2.7 to 3.6 V, IOH = -24 mA, 25 C|~
output_low_V|4|//0.55||VOL at VCC = 2.7 to 3.6 V, IOL = 24 mA, 25 C|~
propagation_delay_ns|4|/1.6/3.3||tPLH, tPHL, A or B to Y, VCC = 2.7 to 3.6 V, CL = 30 pF, 25 C|~
theta_ja_K_W|2|154//377||junction to ambient, by package: SC-88A 377, MicroPak 154|~

@ onsemi/nc7svu04 | NC7SVU04 | NC7SVU04(?![0-9]) | onsemi | single unbuffered inverter, 0.9 V to 3.6 V | logic
supply_V|4|0.9//3.6||recommended operating supply voltage|~
supply_abs_max_V|4|//4.6||absolute maximum supply voltage|~
quiescent_uA|5|//0.9||ICC, static, VI = VCC or GND, VCC = 0.9 to 3.6 V, 25 C|~
input_capacitance_pF|5|/2.0/||CIN, VCC = 0 V, 25 C|~
power_dissipation_capacitance_pF|5|/10/||CPD, VCC = 0.9 to 3.6 V, f = 10 MHz, 25 C|~
output_low_V|5|//0.55||VOL at VCC = 2.7 to 3.6 V, IOL = 24 mA, 25 C|~
% Rev. 2, May 2004

@ onsemi/nc7sz10 | NC7SZ10 | NC7SZ10(?![0-9]) | onsemi | single 3-input NAND gate | logic
supply_V|3|1.65//5.5||recommended operating supply voltage|~
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|~
output_max_mA|2|//50||absolute maximum output current of one pin|~
quiescent_uA|4|//2.0||ICC, static, VI = VCC or GND, VCC = 1.65 to 5.5 V, 25 C|~
input_capacitance_pF|5|/4/||CIN, VCC = 0 V, 25 C|~
power_dissipation_capacitance_pF|5|/24/||CPD, VCC = 3.3 V, 25 C|~
output_high_V|4|2.3//||VOH at VCC = 3 V, IOH = -24 mA, 25 C|~
output_low_V|4|/0.22/0.55||VOL at VCC = 3 V, IOL = 24 mA, 25 C|~
propagation_delay_ns|5|/2.9/8.5||tPLH, tPHL, input to output, VCC = 3.3 V, CL = 50 pF, 25 C|~
theta_ja_K_W|3|154//377||junction to ambient, by package: SC70 377, MicroPak 154|~

@ onsemi/nc7wzu04 | NC7WZU04 | NC7WZU04(?![0-9]) | onsemi | dual inverter, unbuffered | logic
supply_V|3|1.65//5.5||recommended operating supply voltage|~
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|~
output_max_mA|3|//50||absolute maximum output current of one pin|~
quiescent_uA|4|//1.0||ICC, static, VI = VCC or GND, VCC = 1.65 to 5.5 V, 25 C|~
input_capacitance_pF|5|/3/||CIN, VCC = 0 V, 25 C|~
power_dissipation_capacitance_pF|5|/3.5/||CPD, VCC = 3.3 V, 25 C|~
output_high_V|4|2.3//||VOH at VCC = 3 V, IOH = -24 mA, 25 C|~
output_low_V|4|/0.38/0.55||VOL at VCC = 3 V, IOL = 24 mA, 25 C|~
propagation_delay_ns|5|/4.0/6.4||tPLH, tPHL, input to output, VCC = 3.3 V, CL = 50 pF, 25 C|~
theta_ja_K_W|3|154//377||junction to ambient, by package: SC-88 377, MicroPak 154|~

@ onsemi/nc7wz86 | NC7WZ86 | NC7WZ86(?![0-9]) | onsemi | dual 2-input XOR gate | logic
supply_V|3|1.65//5.5||recommended operating supply voltage|~
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|~
output_max_mA|3|//50||absolute maximum output current of one pin|~
quiescent_uA|4|//1||ICC, static, VI = VCC or GND, VCC = 1.65 to 5.5 V, 25 C|~
input_capacitance_pF|5|/2.5/||CIN, VCC = 0 V, 25 C|~
power_dissipation_capacitance_pF|5|/15/||CPD, VCC = 3.3 V, 25 C|~
output_high_V|4|2.3//||VOH at VCC = 3 V, IOH = -24 mA, 25 C|~
output_low_V|4|/0.22/0.55||VOL at VCC = 3 V, IOL = 24 mA, 25 C|~
propagation_delay_ns|5|/3.8/5.4||tPLH, tPHL, input to output, VCC = 3.3 V, CL = 50 pF, 25 C|~
theta_ja_K_W|3|232//250||junction to ambient, by package: US8 250, MicroPak 232|~

@ onsemi/nc7wz00 | NC7WZ00 | NC7WZ00(?![0-9]) | onsemi | dual 2-input NAND gate | logic
supply_V|3|1.65//5.5||recommended operating supply voltage|~
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|~
output_max_mA|3|//50||absolute maximum output current of one pin|~
quiescent_uA|4|//1||ICC, static, VI = VCC or GND, VCC = 1.65 to 5.5 V, 25 C|~
input_capacitance_pF|5|/2.5/||CIN, VCC = 0 V, 25 C|~
power_dissipation_capacitance_pF|5|/13/||CPD, VCC = 3.3 V, 25 C|~
output_high_V|4|2.3//||VOH at VCC = 3 V, IOH = -24 mA, 25 C|~
output_low_V|4|/0.22/0.55||VOL at VCC = 3 V, IOL = 24 mA, 25 C|~
propagation_delay_ns|5|/3.0/4.6||tPLH, tPHL, input to output, VCC = 3.3 V, CL = 50 pF, 25 C|~
theta_ja_K_W|3|232//250||junction to ambient, by package: US8 250, MicroPak 232|~

@ onsemi/nc7wz02 | NC7WZ02 | NC7WZ02(?![0-9]) | onsemi | dual 2-input NOR gate | logic
supply_V|3|1.65//5.5||recommended operating supply voltage|~
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|~
output_max_mA|3|//50||absolute maximum output current of one pin|~
quiescent_uA|4|//1||ICC, static, VI = VCC or GND, VCC = 1.65 to 5.5 V, 25 C|~
input_capacitance_pF|5|/2.5/||CIN, VCC = 0 V, 25 C|~
power_dissipation_capacitance_pF|5|/13.5/||CPD, VCC = 3.3 V, 25 C|~
output_high_V|4|2.3//||VOH at VCC = 3 V, IOH = -24 mA, 25 C|~
output_low_V|4|/0.22/0.55||VOL at VCC = 3 V, IOL = 24 mA, 25 C|~
propagation_delay_ns|5|/3.1/4.6||tPLH, tPHL, input to output, VCC = 3.3 V, CL = 50 pF, 25 C|~
theta_ja_K_W|3|232//250||junction to ambient, by package: US8 250, MicroPak 232|~

@ onsemi/nl17sz04 | NL17SZ04 | NL17SZ04(?![0-9]) | onsemi | single inverter | logic
supply_V|4|1.65//5.5||recommended operating supply voltage|~
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|~
output_max_mA|3|//50||absolute maximum output current of one pin|~
quiescent_uA|4|//1.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
input_capacitance_pF|5|/2.5/||CIN, VCC = 5.5 V, 25 C|~
power_dissipation_capacitance_pF|5|/9/||CPD, VCC = 3.3 V, f = 10 MHz, 25 C|~
output_high_V|4|2.3//||VOH at VCC = 3 V, IOH = -24 mA, 25 C|~
output_low_V|4|/0.38/0.55||VOL at VCC = 3 V, IOL = 24 mA, 25 C|~
propagation_delay_ns|5|/2.9/5.2||tPLH, tPHL, input to output, VCC = 3.3 V, CL = 50 pF, 25 C|~
theta_ja_K_W|3|254//377||junction to ambient, by package: SC-88A 377, SC-74A 320, SOT-553 324, SOT-953 254|~

@ onsemi/nl17sz32 | NL17SZ32 | NL17SZ32(?![0-9]) | onsemi | single 2-input OR gate | logic
supply_V|3|1.65//5.5||recommended operating supply voltage|~
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|~
output_max_mA|3|//50||absolute maximum output current of one pin|~
quiescent_uA|4|//1.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
input_capacitance_pF|4|/2.5/||CIN, VCC = 5.5 V, 25 C|~
power_dissipation_capacitance_pF|4|/9/||CPD, VCC = 3.3 V, f = 10 MHz, 25 C|~
output_high_V|4|2.3//||VOH at VCC = 3 V, IOH = -24 mA, 25 C|~
output_low_V|4|/0.38/0.55||VOL at VCC = 3 V, IOL = 24 mA, 25 C|~
propagation_delay_ns|4|/3.0/5.2||tPLH, tPHL, input to output, VCC = 3.3 V, CL = 50 pF, 25 C|~
theta_ja_K_W|3|254//377||junction to ambient, by package: SC-88A 377, SC-74A 320, SOT-553 324, SOT-953 254|~

@ onsemi/nl17sz06 | NL17SZ06 | NL17SZ06(?![0-9]) | onsemi | single inverter, open-drain output | logic
supply_V|4|1.65//5.5||recommended operating supply voltage|~
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|~
output_max_mA|3|//50||absolute maximum output current of one pin|~
quiescent_uA|4|//1.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
input_capacitance_pF|5|/2.5/||CIN, VCC = 5.5 V, 25 C|~
power_dissipation_capacitance_pF|5|/9/||CPD, VCC = 3.3 V, f = 10 MHz, 25 C|~
output_low_V|4|/0.38/0.55||VOL at VCC = 3 V, IOL = 24 mA, 25 C|~
propagation_delay_ns|5|/2.7/5.6||tPZL, A to Y, VCC = 3.3 V, 25 C|~
theta_ja_K_W|3|254//377||junction to ambient, by package: SC-88A 377, SC-74A 320, SOT-553 324, SOT-953 254|~

@ onsemi/nl17sz74 | NL17SZ74 | NL17SZ74(?![0-9]) | onsemi | single D flip-flop with preset and clear | logic
supply_V|3|1.65//5.5||recommended operating supply voltage|~
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|~
output_max_mA|3|//50||absolute maximum output current of one pin|~
quiescent_uA|4|//1.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
input_capacitance_pF|6|/2.5/||CIN, VCC = 5.5 V, 25 C|~
power_dissipation_capacitance_pF|6|/9/||CPD, VCC = 3.3 V, f = 10 MHz, 25 C|~
output_high_V|4|2.3//||VOH at VCC = 3 V, IOH = -24 mA, 25 C|~
output_low_V|4|/0.38/0.55||VOL at VCC = 3 V, IOL = 24 mA, 25 C|~
propagation_delay_ns|5|/3.4/7.0||tPLH, tPHL, CP to Q, VCC = 3.3 V, CL = 50 pF, 25 C|~
theta_ja_K_W|3|210//250||junction to ambient, by package: US8 250, UQFN8 210|~

@ onsemi/nl27wz04 | NL27WZ04 | NL27WZ04(?![0-9]) | onsemi | dual inverter | logic
supply_V|3|1.65//5.5||recommended operating supply voltage|~
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|~
output_max_mA|3|//50||absolute maximum output current of one pin|~
quiescent_uA|4|//1.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
input_capacitance_pF|4|/2.5/||CIN, VCC = 5.5 V, 25 C|~
power_dissipation_capacitance_pF|4|/4.0/||CPD, VCC = 5.5 V, f = 10 MHz, 25 C|~
output_high_V|4|2.3//||VOH at VCC = 3 V, IOH = -24 mA, 25 C|~
output_low_V|4|/0.26/0.55||VOL at VCC = 3 V, IOL = 24 mA, 25 C|~
propagation_delay_ns|4|/2.9/4.5||tPLH, tPHL, input to output, VCC = 3.3 V, CL = 50 pF, 25 C|~
theta_ja_K_W|3|154//377||junction to ambient, by package: SC-88 377, SC-74 320, UDFN6 154|~

@ onsemi/nl27wz08 | NL27WZ08 | NL27WZ08(?![0-9]) | onsemi | dual 2-input AND gate | logic
supply_V|3|1.65//5.5||recommended operating supply voltage|~
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|~
output_max_mA|3|//50||absolute maximum output current of one pin|~
quiescent_uA|4|//1.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
input_capacitance_pF|4|/2.5/||CIN, VCC = 5.5 V, 25 C|~
power_dissipation_capacitance_pF|4|/9/||CPD, VCC = 3.3 V, f = 10 MHz, 25 C|~
output_high_V|4|2.3//||VOH at VCC = 3 V, IOH = -24 mA, 25 C|~
output_low_V|4|/0.38/0.55||VOL at VCC = 3 V, IOL = 24 mA, 25 C|~
propagation_delay_ns|4|/3.2/4.8||tPLH, tPHL, input to output, VCC = 3.3 V, CL = 50 pF, 25 C|~
theta_ja_K_W|3|210//250||junction to ambient, by package: US8 250, UQFN8 210|~

@ onsemi/nl27wz125 | NL27WZ125 | NL27WZ125(?![0-9]) | onsemi | dual buffer with 3-state outputs | logic
supply_V|3|1.65//5.5||recommended operating supply voltage|~
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|~
output_max_mA|3|//50||absolute maximum output current of one pin|~
quiescent_uA|4|//1.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
input_capacitance_pF|5|/2.5/||CIN, VCC = 5.5 V, 25 C|~
power_dissipation_capacitance_pF|5|/9/||CPD, VCC = 3.3 V, f = 10 MHz, 25 C|~
output_high_V|4|2.3//||VOH at VCC = 3 V, IOH = -24 mA, 25 C|~
output_low_V|4|/0.38/0.55||VOL at VCC = 3 V, IOL = 24 mA, 25 C|~
propagation_delay_ns|5|/3.0/5.7||tPLH, tPHL, input to output, VCC = 3.3 V, CL = 50 pF, 25 C|~
theta_ja_K_W|3|/250/||junction to ambient, package US8 250|~

@ onsemi/nl17sv16 | NL17SV16 | NL17SV16(?![0-9]) | onsemi | single buffer, 0.9 V to 3.6 V | logic
supply_V|4|0.9//3.6||recommended operating supply voltage|~
supply_abs_max_V|3|//4.3||absolute maximum supply voltage|~
output_max_mA|3|//50||absolute maximum output current of one pin|~
quiescent_uA|5|//0.9||ICC, static, VI = VCC or GND, VCC = 0.9 to 3.6 V, 25 C|~
input_capacitance_pF|5|/2.0/||CIN, VCC = 0 V, 25 C|~
power_dissipation_capacitance_pF|5|/20/||CPD, VCC = 0.9 to 3.6 V, f = 10 MHz, 25 C|~
output_high_V|4|2.2//||VOH at VCC = 2.7 to 3.6 V, IOH = -24 mA, 25 C|~
output_low_V|5|//0.55||VOL at VCC = 2.7 to 3.6 V, IOL = 24 mA, 25 C|~
propagation_delay_ns|5|/1.4/3.3||tPLH, tPHL, A to Y, VCC = 2.7 to 3.6 V, CL = 30 pF, 25 C|~
theta_ja_K_W|3|/324/||junction to ambient, package SOT-553 324|~

@ onsemi/nl17sg07 | NL17SG07 | NL17SG07(?![0-9]) | onsemi | single buffer, open-drain output, 0.9 V to 3.6 V | logic
supply_V|2|0.9//3.6||recommended operating supply voltage|~
supply_abs_max_V|2|//4.3||absolute maximum supply voltage|~
output_max_mA|2|//20||absolute maximum output current of one pin|~
quiescent_uA|3|//1.0||ICC, static, VI = VCC or GND, VCC = 0.9 to 3.6 V, 25 C|~
input_capacitance_pF|4|/3/||CIN, VCC = 0 to 3.6 V, 25 C|~
power_dissipation_capacitance_pF|4|/4/||CPD, VCC = 0.9 to 3.6 V, 25 C|~
output_low_V|3|//0.4||VOL at VCC = 2.7 to 3.6 V, IOL = 8 mA, 25 C|~
theta_ja_K_W|2|154//377||junction to ambient, by package: SC-88A 377, SOT-953 254, UDFN6 154|~

@ onsemi/mc74vhc00 | MC74VHC00 | (MC)?74VHC00(?![0-9F]) | onsemi | quad 2-input NAND gate | logic
supply_V|3|2.0//5.5||recommended operating supply voltage|~
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|~
output_max_mA|2|//25||absolute maximum output current of one pin|~
quiescent_uA|4|//2.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
input_capacitance_pF|4|/4.0/10||CIN, 25 C|~
power_dissipation_capacitance_pF|4|/19/||CPD, VCC = 5 V, 25 C|~
output_low_V|4|//0.36||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C|~
propagation_delay_ns|4|/5.2/7.5||tPLH, tPHL, A or B to Y, VCC = 5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|2|116//150||junction to ambient, by package: SOIC-14 NB 116, TSSOP-14 150|~
! variant | quiescent_uA | Other makers use the same type number, each with its own figures. | the sheet of onsemi

@ onsemi/mc74vhc00 | MC74VHCT00A | (MC)?74VHCT00(?!A?F|[0-9]) | onsemi | quad 2-input NAND gate, TTL-level inputs | logic
supply_V|3|2.0//5.5||recommended operating supply voltage|~
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|~
output_max_mA|2|//25||absolute maximum output current of one pin|~
quiescent_uA|5|//2.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
input_capacitance_pF|5|/4.0/10||CIN, 25 C|~
power_dissipation_capacitance_pF|5|/17/||CPD, VCC = 5 V, 25 C|~
output_low_V|5|//0.36||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C|~
propagation_delay_ns|5|/5.3/7.5||tPLH, tPHL, A or B to Y, VCC = 5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|2|116//150||junction to ambient, by package: SOIC-14 NB 116, TSSOP-14 150|~
! variant | quiescent_uA | Other makers use the same type number, each with its own figures. | the sheet of onsemi

@ onsemi/mc74vhc04 | MC74VHC04 | (MC)?74VHC04(?![0-9F]) | onsemi | hex inverter | logic
supply_V|4|2.0//5.5||recommended operating supply voltage|~
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|~
output_max_mA|3|//25||absolute maximum output current of one pin|~
quiescent_uA|4|//2.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
input_capacitance_pF|5|/4/10||CIN, 25 C|~
power_dissipation_capacitance_pF|5|/18/||CPD, VCC = 5 V, 25 C|~
output_low_V|4|//0.36||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C|~
propagation_delay_ns|5|/5.3/7.5||tPLH, tPHL, A to Y, VCC = 5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|3|116//150||junction to ambient, by package: SOIC-14 NB 116, TSSOP-14 150|~
! variant | quiescent_uA | Other makers use the same type number, each with its own figures. | the sheet of onsemi

@ onsemi/mc74vhc04 | MC74VHCT04A | (MC)?74VHCT04(?!A?F|[0-9]) | onsemi | hex inverter, TTL-level inputs | logic
supply_V|4|2.0//5.5||recommended operating supply voltage|~
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|~
output_max_mA|3|//25||absolute maximum output current of one pin|~
quiescent_uA|6|//2.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
input_capacitance_pF|6|/4/10||CIN, 25 C|~
power_dissipation_capacitance_pF|6|/11/||CPD, VCC = 5 V, 25 C|~
output_low_V|6|//0.36||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C|~
propagation_delay_ns|6|/5.5/7.7||tPLH, tPHL, A to Y, VCC = 5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|3|116//150||junction to ambient, by package: SOIC-14 NB 116, TSSOP-14 150|~
! variant | quiescent_uA | Other makers use the same type number, each with its own figures. | the sheet of onsemi

@ onsemi/mc74vhc08 | MC74VHC08 | (MC)?74VHC08(?![0-9F]) | onsemi | quad 2-input AND gate | logic
supply_V|3|2.0//5.5||recommended operating supply voltage|~
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|~
output_max_mA|2|//25||absolute maximum output current of one pin|~
quiescent_uA|4|//2.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
input_capacitance_pF|4|/4.0/10||CIN, 25 C|~
power_dissipation_capacitance_pF|4|/18/||CPD, VCC = 5 V, 25 C|~
output_low_V|4|//0.36||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C|~
propagation_delay_ns|4|/5.8/7.9||tPLH, tPHL, A or B to Y, VCC = 5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|2|116//150||junction to ambient, by package: SOIC-14 NB 116, TSSOP-14 150|~
! variant | quiescent_uA | Other makers use the same type number, each with its own figures. | the sheet of onsemi

@ onsemi/mc74vhc08 | MC74VHCT08A | (MC)?74VHCT08(?!A?F|[0-9]) | onsemi | quad 2-input AND gate, TTL-level inputs | logic
supply_V|3|2.0//5.5||recommended operating supply voltage|~
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|~
output_max_mA|2|//25||absolute maximum output current of one pin|~
quiescent_uA|5|//2.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
input_capacitance_pF|5|/4.0/10||CIN, 25 C|~
power_dissipation_capacitance_pF|5|/20/||CPD, VCC = 5 V, 25 C|~
output_low_V|5|//0.36||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C|~
propagation_delay_ns|5|/5.8/7.9||tPLH, tPHL, A or B to Y, VCC = 5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|2|116//150||junction to ambient, by package: SOIC-14 NB 116, TSSOP-14 150|~
! variant | quiescent_uA | Other makers use the same type number, each with its own figures. | the sheet of onsemi

@ onsemi/mc74vhc32 | MC74VHC32 | (MC)?74VHC32(?![0-9F]) | onsemi | quad 2-input OR gate | logic
supply_V|3|2.0//5.5||recommended operating supply voltage|~
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|~
output_max_mA|2|//25||absolute maximum output current of one pin|~
quiescent_uA|3|//2.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
input_capacitance_pF|4|/4/10||CIN, 25 C|~
power_dissipation_capacitance_pF|4|/14/||CPD, VCC = 5 V, 25 C|~
output_low_V|3|//0.36||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C|~
propagation_delay_ns|4|/5.3/7.5||tPLH, tPHL, A or B to Y, VCC = 5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|2|116//150||junction to ambient, by package: SOIC-14 NB 116, TSSOP-14 150|~
! variant | quiescent_uA | Other makers use the same type number, each with its own figures. | the sheet of onsemi

@ onsemi/mc74vhc32 | MC74VHCT32A | (MC)?74VHCT32(?!A?F|[0-9]) | onsemi | quad 2-input OR gate, TTL-level inputs | logic
supply_V|3|2.0//5.5||recommended operating supply voltage|~
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|~
output_max_mA|2|//25||absolute maximum output current of one pin|~
quiescent_uA|5|//2.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
power_dissipation_capacitance_pF|5|/22/||CPD, VCC = 5 V, 25 C|~
output_low_V|5|//0.36||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C|~
propagation_delay_ns|5|/5.3/7.5||tPLH, tPHL, A or B to Y, VCC = 5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|2|116//150||junction to ambient, by package: SOIC-14 NB 116, TSSOP-14 150|~
! variant | quiescent_uA | Other makers use the same type number, each with its own figures. | the sheet of onsemi

@ onsemi/mc74vhc74 | MC74VHC74 | (MC)?74VHC74(?![0-9F]) | onsemi | dual D flip-flop with set and reset | logic
supply_V|3|2.0//5.5||recommended operating supply voltage|~
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|~
output_max_mA|2|//25||absolute maximum output current of one pin|~
quiescent_uA|3|//2.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
input_capacitance_pF|4|/4/10||CIN, 25 C|~
output_low_V|3|//0.36||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C|~
propagation_delay_ns|4|/6.1/9.3||tPLH, tPHL, CP to Q, VCC = 5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|2|116//150||junction to ambient, by package: SOIC-14 NB 116, TSSOP-14 150|~
! variant | quiescent_uA | Other makers use the same type number, each with its own figures. | the sheet of onsemi

@ onsemi/mc74vhc74 | MC74VHCT74A | (MC)?74VHCT74(?!A?F|[0-9]) | onsemi | dual D flip-flop with set and reset, TTL-level inputs | logic
supply_V|3|2.0//5.5||recommended operating supply voltage|~
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|~
output_max_mA|2|//25||absolute maximum output current of one pin|~
input_capacitance_pF|5|/4/10||CIN, 25 C|~
power_dissipation_capacitance_pF|5|/24/||CPD, VCC = 5 V, 25 C|~
output_low_V|5|//0.36||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C|~
propagation_delay_ns|5|/6.3/8.8||tPLH, tPHL, CP to Q, VCC = 5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|2|116//150||junction to ambient, by package: SOIC-14 NB 116, TSSOP-14 150|~

@ onsemi/mc74vhc138 | MC74VHC138 | (MC)?74VHC138(?![0-9F]) | onsemi | 3-to-8 decoder | logic
supply_V|4|2.0//5.5||recommended operating supply voltage|~
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|~
output_max_mA|3|//25||absolute maximum output current of one pin|~
quiescent_uA|5|//4.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
input_capacitance_pF|5|/4/10||CIN, 25 C|~
power_dissipation_capacitance_pF|5|/34/||CPD, VCC = 5 V, 25 C|~
output_low_V|5|//0.36||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C|~
propagation_delay_ns|5|/7.2/10.1||tPLH, tPHL, A to Y, VCC = 5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|4|126//159||junction to ambient, by package: SOIC-16 126, TSSOP-16 159|~
! variant | quiescent_uA | Other makers use the same type number, each with its own figures. | the sheet of onsemi

@ onsemi/mc74vhc138 | MC74VHCT138A | (MC)?74VHCT138(?!A?F|[0-9]) | onsemi | 3-to-8 decoder, TTL-level inputs | logic
supply_V|4|2.0//5.5||recommended operating supply voltage|~
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|~
output_max_mA|3|//25||absolute maximum output current of one pin|~
quiescent_uA|6|//4.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
input_capacitance_pF|6|/4/10||CIN, 25 C|~
power_dissipation_capacitance_pF|6|/49/||CPD, VCC = 5 V, 25 C|~
output_low_V|6|//0.36||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C|~
propagation_delay_ns|6|/8.1/11.4||tPLH, tPHL, A to Y, VCC = 5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|4|126//159||junction to ambient, by package: SOIC-16 126, TSSOP-16 159|~
! variant | quiescent_uA | Other makers use the same type number, each with its own figures. | the sheet of onsemi

@ onsemi/mc74vhc244 | MC74VHC244 | (MC)?74VHC244(?![0-9F]) | onsemi | octal buffer with 3-state outputs | logic
supply_V|4|2.0//5.5||recommended operating supply voltage|~
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|~
output_max_mA|3|//25||absolute maximum output current of one pin|~
quiescent_uA|5|//4.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
input_capacitance_pF|6|/4/10||CIN, 25 C|~
power_dissipation_capacitance_pF|6|/19/||CPD, VCC = 5 V, 25 C|~
output_low_V|5|//0.36||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C|~
propagation_delay_ns|6|/5.4/7.5||tPLH, tPHL, A to Y, VCC = 5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|3|96//150||junction to ambient, by package: SOIC-20W 96, TSSOP-20 150|~
! variant | quiescent_uA | Other makers use the same type number, each with its own figures. | the sheet of onsemi

@ onsemi/mc74vhc244 | MC74VHCT244A | (MC)?74VHCT244(?!A?F|[0-9]) | onsemi | octal buffer with 3-state outputs, TTL-level inputs | logic
supply_V|4|4.5//5.5||recommended operating supply voltage|~
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|~
output_max_mA|3|//25||absolute maximum output current of one pin|~
quiescent_uA|7|//4.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
input_capacitance_pF|8|/4/10||CIN, 25 C|~
power_dissipation_capacitance_pF|8|/18/||CPD, VCC = 5 V, 25 C|~
output_low_V|7|//0.36||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C|~
propagation_delay_ns|8|/5.9/8.4||tPLH, tPHL, A to Y, VCC = 5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|3|96//150||junction to ambient, by package: SOIC-20W 96, TSSOP-20 150|~
! variant | quiescent_uA | Other makers use the same type number, each with its own figures. | the sheet of onsemi

@ onsemi/mc74vhc573 | MC74VHC573 | (MC)?74VHC573(?![0-9F]) | onsemi | octal transparent latch | logic
supply_V|3|2.0//5.5||recommended operating supply voltage|~
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|~
output_max_mA|2|//25||absolute maximum output current of one pin|~
input_capacitance_pF|5|/4/10||CIN, 25 C|~
power_dissipation_capacitance_pF|5|/29/||CPD, VCC = 5 V, 25 C|~
output_low_V|4|//0.36||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C|~
propagation_delay_ns|5|/6.0/8.8||tPLH, tPHL, D to Q, VCC = 5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|2|96//150||junction to ambient, by package: SOIC-20W 96, TSSOP-20 150|~

@ onsemi/mc74vhc573 | MC74VHCT573A | (MC)?74VHCT573(?!A?F|[0-9]) | onsemi | octal transparent latch, TTL-level inputs | logic
supply_V|3|4.5//5.5||recommended operating supply voltage|~
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|~
output_max_mA|2|//25||absolute maximum output current of one pin|~
quiescent_uA|6|//4.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
input_capacitance_pF|6|/4/10||CIN, 25 C|~
power_dissipation_capacitance_pF|6|/25/||CPD, VCC = 5 V, 25 C|~
output_low_V|6|//0.36||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C|~
propagation_delay_ns|6|/5.9/9.5||tPLH, tPHL, D to Q, VCC = 5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|2|96//150||junction to ambient, by package: SOIC-20W 96, TSSOP-20 150|~
! variant | quiescent_uA | Other makers use the same type number, each with its own figures. | the sheet of onsemi

@ onsemi/mc74vhc574 | MC74VHC574 | (MC)?74VHC574(?![0-9F]) | onsemi | octal D flip-flop with 3-state outputs | logic
supply_V|3|2.0//5.5||recommended operating supply voltage|~
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|~
output_max_mA|2|//25||absolute maximum output current of one pin|~
quiescent_uA|3|//4.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
input_capacitance_pF|4|/4/10||CIN, 25 C|~
power_dissipation_capacitance_pF|4|/28/||CPD, VCC = 5 V, 25 C|~
output_low_V|3|//0.36||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C|~
propagation_delay_ns|4|/7.1/10.6||tPLH, tPHL, CP to Q, VCC = 5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|2|96//150||junction to ambient, by package: SOIC-20W 96, TSSOP-20 150|~
! variant | quiescent_uA | Other makers use the same type number, each with its own figures. | the sheet of onsemi

@ onsemi/mc74vhc574 | MC74VHCT574A | (MC)?74VHCT574(?!A?F|[0-9]) | onsemi | octal D flip-flop with 3-state outputs, TTL-level inputs | logic
supply_V|3|4.5//5.5||recommended operating supply voltage|~
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|~
output_max_mA|2|//25||absolute maximum output current of one pin|~
quiescent_uA|6|//4.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
input_capacitance_pF|6|/4/10||CIN, 25 C|~
power_dissipation_capacitance_pF|6|/25/||CPD, VCC = 5 V, 25 C|~
output_low_V|6|//0.36||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C|~
propagation_delay_ns|6|/5.6/10.4||tPLH, tPHL, CP to Q, VCC = 5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|2|96//150||junction to ambient, by package: SOIC-20W 96, TSSOP-20 150|~
! variant | quiescent_uA | Other makers use the same type number, each with its own figures. | the sheet of onsemi

@ onsemi/mc74hc259a | MC74HC259A | MC74HC259A?(?![0-9]) | onsemi | 8-bit addressable latch | logic
supply_V|3|2.0//6.0||recommended operating supply voltage|~
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|~
quiescent_uA|3|//4||ICC, static, VI = VCC or GND, VCC = 6 V, -55 to 25 C|~
input_capacitance_pF|4|//10||Cin, upper limit|~
power_dissipation_capacitance_pF|4|/30/||CPD, per package, VCC = 5 V, 25 C|~
propagation_delay_ns|4|//32||tPLH, tPHL, data to output, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|~
transition_time_ns|4|//15||tTLH, tTHL, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|~
theta_ja_K_W|2|118//159||junction to ambient, by package: SOIC-16 126, QFN16 118, TSSOP-16 159|~

@ onsemi/mc74hc259a | MC74HCT259A | MC74HCT259A?(?![0-9]) | onsemi | 8-bit addressable latch, TTL-level inputs | logic
supply_V|3|4.5//5.5||recommended operating supply voltage|~
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|~
quiescent_uA|5|//4||ICC, static, VI = VCC or GND, VCC = 5.5 V, -55 to 25 C|~
input_capacitance_pF|5|//10||Cin, upper limit|~
power_dissipation_capacitance_pF|5|/30/||CPD, per package, VCC = 5 V, 25 C|~
propagation_delay_ns|5|//32||tPLH, tPHL, data to output, VCC = 5 V +-10 %, CL = 50 pF, -55 to 25 C|~
transition_time_ns|5|//15||tTLH, tTHL, VCC = 5 V +-10 %, CL = 50 pF, -55 to 25 C|~
theta_ja_K_W|2|118//159||junction to ambient, by package: SOIC-16 126, QFN16 118, TSSOP-16 159|~

@ onsemi/mc74hc238a | MC74HC238A | MC74HC238A?(?![0-9]) | onsemi | 3-to-8 decoder, outputs high | logic
supply_V|3|2.0//6.0||recommended operating supply voltage|~
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|~
quiescent_uA|4|//4||ICC, static, VI = VCC or GND, VCC = 6 V, -55 to 25 C|~
input_capacitance_pF|4|//10||Cin, upper limit|~
power_dissipation_capacitance_pF|4|/55/||CPD, per package, VCC = 5 V, 25 C|~
propagation_delay_ns|4|//27||tPLH, tPHL, A to Y, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|~
transition_time_ns|4|//15||tTLH, tTHL, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|~
theta_ja_K_W|3|118//159||junction to ambient, by package: SOIC-16 126, QFN16 118, TSSOP-16 159|~

@ onsemi/mc74hc4066a | MC74HC4066A | (MC|NLV)74HC4066A?(?![0-9]) | onsemi | quad analog switch, 12 V | logic
supply_V|3|2.0//12.0||recommended operating supply voltage|~
supply_abs_max_V|3|//14.0||absolute maximum supply voltage|~
quiescent_uA|3|//2||ICC, static, VI = VCC or GND, VCC = 6 V, -55 to 25 C|~
input_capacitance_pF|4|//10||on/off control input, upper limit|~
power_dissipation_capacitance_pF|4|/15/||CPD, per switch, VCC = 5 V, 25 C|~
propagation_delay_ns|4|//10||tPLH, tPHL, analog input to analog output, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|~

@ onsemi/mc74hc4316a | MC74HC4316A | (MC|NLV)74HC4316A?(?![0-9]) | onsemi | quad analog switch with separate analog and digital supplies | logic
supply_V|3|2.0//6.0||recommended operating supply voltage|~
supply_abs_max_V|3|//7.0||absolute maximum supply voltage|~
quiescent_uA|3|//2||ICC, static, VI = VCC or GND, VEE = GND, VCC = 6 V, -55 to 25 C|~
input_capacitance_pF|4|//10||on/off control input, upper limit|~
power_dissipation_capacitance_pF|4|/15/||CPD, per switch, VCC = 5 V, 25 C|~
switch_on_ohm|4|//160||Ron, VCC = 4.5 V, VEE = 0 V, VIS = VCC to VEE, -55 to 25 C|~
propagation_delay_ns|4|//6||tPLH, tPHL, analog input to analog output, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|~

@ onsemi/mc74hct4051a | MC74HCT4051A | (MC|NLV)74HCT4051A(?![0-9]) | onsemi | 8-channel analog multiplexer, TTL-level inputs | logic
supply_abs_max_V|3|//7.0||absolute maximum supply voltage|~
quiescent_uA|4|//1||ICC, static, VI = VCC or GND, VEE = GND, VCC = 6 V, -55 to 25 C|~
input_capacitance_pF|5|//10||channel-select and enable inputs, upper limit|~
power_dissipation_capacitance_pF|5|/45/||CPD, VCC = 5 V, 25 C|~
switch_on_ohm|4|//190||Ron, VCC = 4.5 V, VEE = 0 V, VIS = VCC to VEE, -55 to 25 C|~
propagation_delay_ns|5|//12||tPLH, tPHL, analog input to analog output, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|~
supply_V|4|2.0//6.0||recommended operating supply voltage VCC to GND (input levels stated for 4.5 to 5.5 V); VCC to VEE: 2 to 12 V|~

@ onsemi/mc74hc4851a | MC74HC4851A | (MC|NLV)?74HC4851A?(?![0-9]) | onsemi | 8-channel analog multiplexer with injection current control | logic
supply_V|3|2.0//6.0||recommended operating supply voltage|~
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|~
quiescent_uA|4|//2||ICC, static, VI = VCC or GND, VCC = 6 V, -55 to 25 C|~
input_capacitance_pF|4|//10||digital pins, upper limit|~
power_dissipation_capacitance_pF|4|/20/||CPD, VCC = 5 V, 25 C|~
switch_on_ohm|4|//550||Ron, VCC = 4.5 V, VIS = VCC to GND, -55 to 25 C|~
propagation_delay_ns|4|//40||tPLH, tPHL, analog input to analog output, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|~
theta_ja_K_W|3|118//159||junction to ambient, by package: SOIC-16 126, QFN16 118, TSSOP-16 159|~
! variant | quiescent_uA | Other makers use the same type number, each with its own figures. | the sheet of onsemi

@ onsemi/mc74hc4851a | MC74HCT4851A | (MC)?74HCT4851A?(?![0-9]) | onsemi | 8-channel analog multiplexer with injection current control, TTL-level inputs | logic
supply_V|3|4.5//5.5||recommended operating supply voltage|~
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|~
quiescent_uA|5|//2.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, -55 to 25 C|~
input_capacitance_pF|6|//10||digital pins, upper limit|~
power_dissipation_capacitance_pF|6|/20/||CPD, VCC = 5 V, 25 C|~
switch_on_ohm|5|//550||Ron, VCC = 4.5 V, VIS = VCC to GND, -55 to 25 C|~
propagation_delay_ns|6|//40||tPLH, tPHL, analog input to analog output, VCC = 5 V, CL = 50 pF, -55 to 25 C|~
theta_ja_K_W|3|118//159||junction to ambient, by package: SOIC-16 126, QFN16 118, TSSOP-16 159|~
! variant | quiescent_uA | Other makers use the same type number, each with its own figures. | the sheet of onsemi

@ onsemi/fst16211 | FST16211 | FST16211(?![0-9]) | onsemi | 24-bit bus switch | logic
supply_V|4|4.0//5.5||recommended operating supply voltage|~
supply_abs_max_V|4|//7.0||absolute maximum supply voltage|~
quiescent_uA|4|//3||ICC, static, VI = VCC or GND, VCC = 5.5 V|~
input_capacitance_pF|5|/3/||control pin, VCC = 5 V, 25 C|~
io_off_capacitance_pF|5|/6/||switch off, VCC, OE = 5 V, 25 C|~
switch_on_ohm|4|/4/7||Ron, VCC = 4.5 V, VIN = 0 V, IIN = 64 mA|~
% Revised July 2002

@ onsemi/mc74ac00 | MC74AC00 | (MC)?74AC00(?![0-9]) | onsemi | quad 2-input NAND gate | logic
supply_V|2|2.0/5.0/6.0||recommended operating supply voltage|~
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|~
quiescent_uA|3|//4.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
input_capacitance_pF|4|/4.5/||CIN, VCC = 5 V, 25 C|~
power_dissipation_capacitance_pF|4|/30/||CPD, VCC = 5 V, 25 C|~
propagation_delay_ns|3|1.5/6.0/8.0||tPLH, inputs to output, VCC = 5 V, CL = 50 pF, 25 C|~
! variant | quiescent_uA | Other makers use the same type number, each with its own figures. | the sheet of onsemi

@ onsemi/mc74ac00 | MC74ACT00 | (MC)?74ACT00(?![0-9]) | onsemi | quad 2-input NAND gate, TTL-level inputs | logic
supply_V|2|4.5/5.0/5.5||recommended operating supply voltage|~
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|~
quiescent_uA|4|//4.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
input_capacitance_pF|4|/4.5/||CIN, VCC = 5 V, 25 C|~
power_dissipation_capacitance_pF|4|/30/||CPD, VCC = 5 V, 25 C|~
propagation_delay_ns|4|1.5/5.5/9.0||tPLH, inputs to output, VCC = 5 V, CL = 50 pF, 25 C|~
! variant | quiescent_uA | Other makers use the same type number, each with its own figures. | the sheet of onsemi

@ onsemi/mc74ac08 | MC74AC08 | (MC)?74AC08(?![0-9]) | onsemi | quad 2-input AND gate | logic
supply_V|2|2.0/5.0/6.0||recommended operating supply voltage|~
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|~
quiescent_uA|3|//4.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
input_capacitance_pF|4|/4.5/||CIN, VCC = 5 V, 25 C|~
power_dissipation_capacitance_pF|4|/20/||CPD, VCC = 5 V, 25 C|~
propagation_delay_ns|3|1.5/5.5/7.5||tPLH, inputs to output, VCC = 5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|2|116//150||junction to ambient, by package: SOIC-14 NB 116, TSSOP-14 150|~
! variant | quiescent_uA | Other makers use the same type number, each with its own figures. | the sheet of onsemi

@ onsemi/mc74ac08 | MC74ACT08 | (MC)?74ACT08(?![0-9]) | onsemi | quad 2-input AND gate, TTL-level inputs | logic
supply_V|2|4.5/5.0/5.5||recommended operating supply voltage|~
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|~
quiescent_uA|4|//4.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
input_capacitance_pF|4|/4.5/||CIN, VCC = 5 V, 25 C|~
power_dissipation_capacitance_pF|4|/20/||CPD, VCC = 5 V, 25 C|~
propagation_delay_ns|4|1.0//9.0||tPLH, inputs to output, VCC = 5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|2|116//150||junction to ambient, by package: SOIC-14 NB 116, TSSOP-14 150|~
! variant | quiescent_uA | Other makers use the same type number, each with its own figures. | the sheet of onsemi

@ onsemi/mc74ac14 | MC74AC14 | (MC)?74AC14(?![0-9]) | onsemi | hex inverter, Schmitt-trigger inputs | logic
supply_V|2|2.0/5.0/6.0||recommended operating supply voltage|~
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|~
quiescent_uA|3|//4.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
input_capacitance_pF|4|/4.5/||CIN, VCC = 5 V, 25 C|~
power_dissipation_capacitance_pF|4|/25/||CPD, VCC = 5 V, 25 C|~
propagation_delay_ns|3|1.5/7.0/10.0||tPLH, input to output, VCC = 5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|2|116//150||junction to ambient, by package: SOIC-14 NB 116, TSSOP-14 150|~
! variant | quiescent_uA | Other makers use the same type number, each with its own figures. | the sheet of onsemi

@ onsemi/mc74ac14 | MC74ACT14 | (MC)?74ACT14(?![0-9]) | onsemi | hex inverter, Schmitt-trigger inputs, TTL-level inputs | logic
supply_V|2|4.5/5.0/5.5||recommended operating supply voltage|~
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|~
quiescent_uA|4|//4.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
input_capacitance_pF|4|/4.5/||CIN, VCC = 5 V, 25 C|~
power_dissipation_capacitance_pF|4|/25/||CPD, VCC = 5 V, 25 C|~
propagation_delay_ns|4|1.5//11.5||tPLH, input to output, VCC = 5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|2|116//150||junction to ambient, by package: SOIC-14 NB 116, TSSOP-14 150|~
! variant | quiescent_uA | Other makers use the same type number, each with its own figures. | the sheet of onsemi

@ onsemi/mc74ac32 | MC74AC32 | (MC)?74AC32(?![0-9]) | onsemi | quad 2-input OR gate | logic
supply_V|2|2.0/5.0/6.0||recommended operating supply voltage|~
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|~
quiescent_uA|3|//4.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
input_capacitance_pF|4|/4.5/||CIN, VCC = 5 V, 25 C|~
power_dissipation_capacitance_pF|4|/20/||CPD, VCC = 5 V, 25 C|~
propagation_delay_ns|3|1.5/5.5/7.5||tPLH, inputs to output, VCC = 5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|2|116//150||junction to ambient, by package: SOIC-14 NB 116, TSSOP-14 150|~
! variant | quiescent_uA | Other makers use the same type number, each with its own figures. | the sheet of onsemi

@ onsemi/mc74ac32 | MC74ACT32 | MC74ACT32(?![0-9]) | onsemi | quad 2-input OR gate, TTL-level inputs | logic
supply_V|2|4.5/5.0/5.5||recommended operating supply voltage|~
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|~
quiescent_uA|4|//4.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
input_capacitance_pF|4|/4.5/||CIN, VCC = 5 V, 25 C|~
power_dissipation_capacitance_pF|4|/20/||CPD, VCC = 5 V, 25 C|~
propagation_delay_ns|4|1.0//9.0||tPLH, inputs to output, VCC = 5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|2|116//150||junction to ambient, by package: SOIC-14 NB 116, TSSOP-14 150|~

@ onsemi/mc74ac74 | MC74AC74 | MC74AC74(?![0-9]) | onsemi | dual D flip-flop with set and clear | logic
supply_V|3|2.0/5.0/6.0||recommended operating supply voltage|~
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|~
quiescent_uA|4|//4.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
input_capacitance_pF|7|/4.5/||CIN, VCC = 5 V, 25 C|~
power_dissipation_capacitance_pF|7|/35/||CPD, VCC = 5 V, 25 C|~
propagation_delay_ns|4|3.5/6.0/10.0||tPLH, clock to output, VCC = 5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|3|/150/||junction to ambient, package TSSOP-14 150|~

@ onsemi/mc74ac74 | MC74ACT74 | (MC)?74ACT74(?![0-9]) | onsemi | dual D flip-flop with set and clear, TTL-level inputs | logic
supply_V|3|4.5/5.0/5.5||recommended operating supply voltage|~
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|~
quiescent_uA|6|//4.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
input_capacitance_pF|7|/4.5/||CIN, VCC = 5 V, 25 C|~
power_dissipation_capacitance_pF|7|/35/||CPD, VCC = 5 V, 25 C|~
propagation_delay_ns|6|4.0/7.5/11.0||tPLH, clock to output, VCC = 5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|3|/150/||junction to ambient, package TSSOP-14 150|~
! variant | quiescent_uA | Other makers use the same type number, each with its own figures. | the sheet of onsemi

@ onsemi/mc74ac86 | MC74AC86 | (MC)?74AC86(?![0-9]) | onsemi | quad 2-input XOR gate | logic
supply_V|2|2.0/5.0/6.0||recommended operating supply voltage|~
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|~
quiescent_uA|3|//4.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
input_capacitance_pF|4|/4.5/||CIN, VCC = 5 V, 25 C|~
power_dissipation_capacitance_pF|4|/35/||CPD, VCC = 5 V, 25 C|~
propagation_delay_ns|3|1.5/4.5/8.5||tPLH, inputs to output, VCC = 5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|2|116//150||junction to ambient, by package: SOIC-14 NB 116, TSSOP-14 150|~
! variant | quiescent_uA | Other makers use the same type number, each with its own figures. | the sheet of onsemi

@ onsemi/mc74ac86 | MC74ACT86 | (MC)?74ACT86(?![0-9]) | onsemi | quad 2-input XOR gate, TTL-level inputs | logic
supply_V|2|4.5/5.0/5.5||recommended operating supply voltage|~
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|~
quiescent_uA|4|//4.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
input_capacitance_pF|4|/4.5/||CIN, VCC = 5 V, 25 C|~
power_dissipation_capacitance_pF|4|/35/||CPD, VCC = 5 V, 25 C|~
propagation_delay_ns|4|1.5/8.5/9.5||tPLH, inputs to output, VCC = 5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|2|116//150||junction to ambient, by package: SOIC-14 NB 116, TSSOP-14 150|~
! variant | quiescent_uA | Other makers use the same type number, each with its own figures. | the sheet of onsemi

@ onsemi/mc74ac125 | MC74AC125 | (MC)?74AC125(?![0-9]) | onsemi | quad buffer with 3-state outputs | logic
supply_V|2|2.0/5.0/6.0||recommended operating supply voltage|~
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|~
input_capacitance_pF|4|/4.5/||CIN, VCC = 5 V, 25 C|~
power_dissipation_capacitance_pF|4|/45/||CPD, VCC = 5 V, 25 C|~
propagation_delay_ns|3|1.0//7.0||tPLH, data to output, VCC = 5 V, CL = 50 pF, 25 C|~
quiescent_uA|3|//8.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
theta_ja_K_W|2|116//150||junction to ambient, by package: SOIC-14 NB 116, TSSOP-14 150|~

@ onsemi/mc74ac125 | MC74ACT125 | (MC)?74ACT125(?![0-9]) | onsemi | quad buffer with 3-state outputs, TTL-level inputs | logic
supply_V|2|4.5/5.0/5.5||recommended operating supply voltage|~
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|~
quiescent_uA|4|//8.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
input_capacitance_pF|4|/4.5/||CIN, VCC = 5 V, 25 C|~
power_dissipation_capacitance_pF|4|/45/||CPD, VCC = 5 V, 25 C|~
propagation_delay_ns|4|1.0//9.0||tPLH, data to output, VCC = 5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|2|116//150||junction to ambient, by package: SOIC-14 NB 116, TSSOP-14 150|~
! variant | quiescent_uA | Other makers use the same type number, each with its own figures. | the sheet of onsemi

@ onsemi/mc74ac139 | MC74AC139 | (MC)?74AC139(?![0-9]) | onsemi | dual 2-to-4 decoder | logic
supply_V|3|2.0/5.0/6.0||recommended operating supply voltage|~
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|~
quiescent_uA|4|//8.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
input_capacitance_pF|5|/4.5/||CIN, VCC = 5 V, 25 C|~
power_dissipation_capacitance_pF|5|/40/||CPD, VCC = 5 V, 25 C|~
propagation_delay_ns|4|3.0/6.5/8.5||tPLH, address to output, VCC = 5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|3|126//159||junction to ambient, by package: SOIC 126, TSSOP 159|~
! variant | quiescent_uA | Other makers use the same type number, each with its own figures. | the sheet of onsemi

@ onsemi/mc74ac139 | MC74ACT139 | (MC)?74ACT139(?![0-9]) | onsemi | dual 2-to-4 decoder, TTL-level inputs | logic
supply_V|3|4.5/5.0/5.5||recommended operating supply voltage|~
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|~
quiescent_uA|5|//8.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
input_capacitance_pF|5|/4.5/||CIN, VCC = 5 V, 25 C|~
power_dissipation_capacitance_pF|5|/40/||CPD, VCC = 5 V, 25 C|~
propagation_delay_ns|5|1.5/6.0/8.5||tPLH, address to output, VCC = 5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|3|126//159||junction to ambient, by package: SOIC 126, TSSOP 159|~
! variant | quiescent_uA | Other makers use the same type number, each with its own figures. | the sheet of onsemi

@ onsemi/mc74ac157 | MC74AC157 | (MC)?74AC157(?![0-9]) | onsemi | quad 2-to-1 multiplexer | logic
supply_V|3|2.0/5.0/6.0||recommended operating supply voltage|~
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|~
quiescent_uA|4|//8.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
input_capacitance_pF|5|/4.5/||CIN, VCC = 5 V, 25 C|~
power_dissipation_capacitance_pF|5|/50/||CPD, VCC = 5 V, 25 C|~
propagation_delay_ns|4|1.5/4.0/6.5||tPLH, data to output, VCC = 5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|3|126//159||junction to ambient, by package: SOIC 126, TSSOP 159|~
! variant | quiescent_uA | Other makers use the same type number, each with its own figures. | the sheet of onsemi

@ onsemi/mc74ac157 | MC74ACT157 | (MC)?74ACT157(?![0-9]) | onsemi | quad 2-to-1 multiplexer, TTL-level inputs | logic
supply_V|3|4.5/5.0/5.5||recommended operating supply voltage|~
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|~
quiescent_uA|5|//8.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
input_capacitance_pF|5|/4.5/||CIN, VCC = 5 V, 25 C|~
power_dissipation_capacitance_pF|5|/50/||CPD, VCC = 5 V, 25 C|~
propagation_delay_ns|5|1.5//7.0||tPLH, data to output, VCC = 5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|3|126//159||junction to ambient, by package: SOIC 126, TSSOP 159|~
! variant | quiescent_uA | Other makers use the same type number, each with its own figures. | the sheet of onsemi

@ onsemi/mc74ac244 | MC74AC244 | (MC)?74AC244(?![0-9]) | onsemi | octal buffer with 3-state outputs | logic
supply_V|2|2.0/5.0/6.0||recommended operating supply voltage|~
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|~
quiescent_uA|3|//8.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
input_capacitance_pF|4|/4.5/||CIN, VCC = 5 V, 25 C|~
power_dissipation_capacitance_pF|4|/45/||CPD, VCC = 5 V, 25 C|~
propagation_delay_ns|3|1.5/5.0/7.0||tPLH, data to output, VCC = 5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|2|96//150||junction to ambient, by package: SOIC 96, TSSOP 150|~
! variant | quiescent_uA | Other makers use the same type number, each with its own figures. | the sheet of onsemi

@ onsemi/mc74ac244 | MC74ACT244 | MC74ACT244(?![0-9]) | onsemi | octal buffer with 3-state outputs, TTL-level inputs | logic
supply_V|2|4.5/5.0/5.5||recommended operating supply voltage|~
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|~
quiescent_uA|4|//8.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
input_capacitance_pF|4|/4.5/||CIN, VCC = 5 V, 25 C|~
power_dissipation_capacitance_pF|4|/45/||CPD, VCC = 5 V, 25 C|~
propagation_delay_ns|4|2.0/6.5/9.0||tPLH, data to output, VCC = 5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|2|96//150||junction to ambient, by package: SOIC 96, TSSOP 150|~

@ onsemi/mc74ac245 | MC74AC245 | (MC)?74AC245(?![0-9]) | onsemi | octal bus transceiver | logic
supply_V|2|2.0/5.0/6.0||recommended operating supply voltage|~
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|~
quiescent_uA|3|//8.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
input_capacitance_pF|5|/4.5/||CIN, VCC = 5 V, 25 C|~
power_dissipation_capacitance_pF|5|/45/||CPD, VCC = 5 V, 25 C|~
propagation_delay_ns|4|1.5/3.5/6.5||tPLH, A to B or B to A, VCC = 5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|2|96//150||junction to ambient, by package: SOIC 96, TSSOP 150|~
! variant | quiescent_uA | Other makers use the same type number, each with its own figures. | the sheet of onsemi

@ onsemi/mc74ac245 | MC74ACT245 | MC74ACT245(?![0-9]) | onsemi | octal bus transceiver, TTL-level inputs | logic
supply_V|2|4.5/5.0/5.5||recommended operating supply voltage|~
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|~
quiescent_uA|4|//8.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
input_capacitance_pF|5|/4.5/||CIN, VCC = 5 V, 25 C|~
power_dissipation_capacitance_pF|5|/45/||CPD, VCC = 5 V, 25 C|~
propagation_delay_ns|5|1.5/4.0/7.5||tPLH, A to B or B to A, VCC = 5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|2|96//150||junction to ambient, by package: SOIC 96, TSSOP 150|~

@ onsemi/mc74ac273 | MC74AC273 | (MC)?74AC273(?![0-9]) | onsemi | octal D flip-flop with clear | logic
supply_V|3|2.0/5.0/6.0||recommended operating supply voltage|~
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|~
quiescent_uA|4|//8.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
input_capacitance_pF|5|/4.5/||CIN, VCC = 5 V, 25 C|~
power_dissipation_capacitance_pF|5|/50/||CPD, VCC = 5 V, 25 C|~
propagation_delay_ns|4|3.0/5.5/9.0||tPLH, clock to output, VCC = 5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|3|96//150||junction to ambient, by package: SOIC 96, TSSOP 150|~
! variant | quiescent_uA | Other makers use the same type number, each with its own figures. | the sheet of onsemi

@ onsemi/mc74ac273 | MC74ACT273 | (MC)?74ACT273(?![0-9]) | onsemi | octal D flip-flop with clear, TTL-level inputs | logic
supply_V|3|4.5/5.0/5.5||recommended operating supply voltage|~
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|~
quiescent_uA|5|//8.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
input_capacitance_pF|5|/4.5/||CIN, VCC = 5 V, 25 C|~
power_dissipation_capacitance_pF|5|/50/||CPD, VCC = 5 V, 25 C|~
propagation_delay_ns|5|3.0/6.5/11||tPLH, clock to output, VCC = 5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|3|96//150||junction to ambient, by package: SOIC 96, TSSOP 150|~
! variant | quiescent_uA | Other makers use the same type number, each with its own figures. | the sheet of onsemi

@ onsemi/mc74ac373 | MC74AC373 | (MC)?74AC373(?![0-9]) | onsemi | octal transparent latch | logic
supply_V|3|2.0/5.0/6.0||recommended operating supply voltage|~
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|~
quiescent_uA|4|//8.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
input_capacitance_pF|7|/4.5/||CIN, VCC = 5 V, 25 C|~
power_dissipation_capacitance_pF|7|/40/||CPD, VCC = 5 V, 25 C|~
propagation_delay_ns|5|1.5/7.0/9.5||tPLH, data to output, VCC = 5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|3|96//150||junction to ambient, by package: SOIC 96, TSSOP 150|~
! variant | quiescent_uA | Other makers use the same type number, each with its own figures. | the sheet of onsemi

@ onsemi/mc74ac373 | MC74ACT373 | (MC)?74ACT373(?![0-9]) | onsemi | octal transparent latch, TTL-level inputs | logic
supply_V|3|4.5/5.0/5.5||recommended operating supply voltage|~
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|~
quiescent_uA|6|//8.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
input_capacitance_pF|7|/4.5/||CIN, VCC = 5 V, 25 C|~
power_dissipation_capacitance_pF|7|/40/||CPD, VCC = 5 V, 25 C|~
theta_ja_K_W|3|96//150||junction to ambient, by package: SOIC 96, TSSOP 150|~
! variant | quiescent_uA | Other makers use the same type number, each with its own figures. | the sheet of onsemi

@ onsemi/mc74ac374 | MC74AC374 | (MC)?74AC374(?![0-9]) | onsemi | octal D flip-flop with 3-state outputs | logic
supply_V|3|2.0/5.0/6.0||recommended operating supply voltage|~
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|~
quiescent_uA|4|//8.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
input_capacitance_pF|7|/4.5/||CIN, VCC = 5 V, 25 C|~
power_dissipation_capacitance_pF|7|/80/||CPD, VCC = 5 V, 25 C|~
propagation_delay_ns|5|2.5/8.0/9.5||tPLH, clock to output, VCC = 5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|3|96//150||junction to ambient, by package: SOIC 96, TSSOP 150|~
! variant | quiescent_uA | Other makers use the same type number, each with its own figures. | the sheet of onsemi

@ onsemi/mc74ac374 | MC74ACT374 | (MC)?74ACT374(?![0-9]) | onsemi | octal D flip-flop with 3-state outputs, TTL-level inputs | logic
supply_V|3|4.5/5.0/5.5||recommended operating supply voltage|~
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|~
quiescent_uA|6|//8.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
input_capacitance_pF|7|/4.5/||CIN, VCC = 5 V, 25 C|~
power_dissipation_capacitance_pF|7|/80/||CPD, VCC = 5 V, 25 C|~
propagation_delay_ns|6|2.0/8.5/10||tPLH, clock to output, VCC = 5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|3|96//150||junction to ambient, by package: SOIC 96, TSSOP 150|~
! variant | quiescent_uA | Other makers use the same type number, each with its own figures. | the sheet of onsemi

@ onsemi/mc74ac540 | MC74AC540 | (MC)?74AC540(?![0-9]) | onsemi | octal inverting buffer with 3-state outputs | logic
supply_V|3|2.0/5.0/6.0||recommended operating supply voltage|~
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|~
quiescent_uA|4|//8.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
input_capacitance_pF|7|/4.5/||CIN, VCC = 5 V, 25 C|~
power_dissipation_capacitance_pF|7|/30/||CPD, VCC = 5 V, 25 C|~
propagation_delay_ns|5|1.5/4.0/6.0||tPLH, data to output, VCC = 5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|3|96//150||junction to ambient, by package: SOIC 96, TSSOP 150|~
! variant | quiescent_uA | Other makers use the same type number, each with its own figures. | the sheet of onsemi

@ onsemi/mc74ac573 | MC74AC573 | (MC)?74AC573(?![0-9]) | onsemi | octal transparent latch | logic
supply_V|3|2.0/5.0/6.0||recommended operating supply voltage|~
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|~
quiescent_uA|4|//8.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
input_capacitance_pF|7|/5.0/||CIN, VCC = 5 V, 25 C|~
power_dissipation_capacitance_pF|7|/25/||CPD, VCC = 5 V, 25 C|~
propagation_delay_ns|5|2.5//10.0||tPLH, data to output, VCC = 5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|3|96//150||junction to ambient, by package: SOIC 96, TSSOP 150|~
! variant | quiescent_uA | Other makers use the same type number, each with its own figures. | the sheet of onsemi

@ onsemi/mc74ac573 | MC74ACT573 | (MC)?74ACT573(?![0-9]) | onsemi | octal transparent latch, TTL-level inputs | logic
supply_V|3|4.5/5.0/5.5||recommended operating supply voltage|~
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|~
quiescent_uA|6|//8.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
input_capacitance_pF|7|/5.0/||CIN, VCC = 5 V, 25 C|~
power_dissipation_capacitance_pF|7|/25/||CPD, VCC = 5 V, 25 C|~
theta_ja_K_W|3|96//150||junction to ambient, by package: SOIC 96, TSSOP 150|~
! variant | quiescent_uA | Other makers use the same type number, each with its own figures. | the sheet of onsemi

@ onsemi/mc74ac574 | MC74AC574 | (MC)?74AC574(?![0-9]) | onsemi | octal D flip-flop with 3-state outputs | logic
supply_V|3|2.0/5.0/6.0||recommended operating supply voltage|~
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|~
quiescent_uA|4|//8.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
input_capacitance_pF|7|/4.5/||CIN, VCC = 5 V, 25 C|~
power_dissipation_capacitance_pF|7|/40/||CPD, VCC = 5 V, 25 C|~
propagation_delay_ns|5|2.0//9.5||tPLH, clock to output, VCC = 5 V, CL = 50 pF, 25 C|~
! variant | quiescent_uA | Other makers use the same type number, each with its own figures. | the sheet of onsemi

@ onsemi/mc74ac574 | MC74ACT574 | (MC)?74ACT574(?![0-9]) | onsemi | octal D flip-flop with 3-state outputs, TTL-level inputs | logic
supply_V|3|4.5/5.0/5.5||recommended operating supply voltage|~
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|~
quiescent_uA|6|//8.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
input_capacitance_pF|7|/4.5/||CIN, VCC = 5 V, 25 C|~
power_dissipation_capacitance_pF|7|/40/||CPD, VCC = 5 V, 25 C|~
propagation_delay_ns|6|2.5//11||tPLH, clock to output, VCC = 5 V, CL = 50 pF, 25 C|~
! variant | quiescent_uA | Other makers use the same type number, each with its own figures. | the sheet of onsemi

@ onsemi/mc14001b | MC14001B | (MC|NLV)14001B?(?![0-9U]) | onsemi | quad 2-input NOR gate | logic
supply_V|1|3.0//18||supply voltage range|^
supply_abs_max_V|1|//18.0||absolute maximum supply voltage|^
quiescent_uA|3|/0.0005/0.25||IDD, static, VDD = 5 V, 25 C|^
input_capacitance_pF|3|/5.0/7.5||Cin, 25 C|^
propagation_delay_ns|4|/125/250||tPHL, tPLH, input to output, VDD = 5 V, CL = 50 pF, 25 C|^
transition_time_ns|4|/100/200||tTLH, VDD = 5 V, CL = 50 pF, 25 C|^
# Supply current at VDD = 5 V with 50 pF on all outputs: 0.3 uA for each kHz of the input, plus IDD (page 3).

@ onsemi/mc14013b | MC14013B | (MC|NLV)14013B?(?![0-9U]) | onsemi | dual D flip-flop | logic
supply_V|1|3.0//18||supply voltage range|^
supply_abs_max_V|1|//18.0||absolute maximum supply voltage|^
quiescent_uA|4|/0.002/1.0||IDD, static, VDD = 5 V, 25 C|^
input_capacitance_pF|4|/5.0/7.5||Cin, 25 C|^
propagation_delay_ns|5|/175/350||tPHL, tPLH, Clock to Q, Q, VDD = 5 V, CL = 50 pF, 25 C|^
transition_time_ns|5|/100/200||tTHL, tTLH, VDD = 5 V, CL = 50 pF, 25 C|^
# Supply current at VDD = 5 V with 50 pF on all outputs: 0.75 uA for each kHz of the input, plus IDD (page 4).

@ onsemi/mc14015b | MC14015B | (MC|NLV)14015B?(?![0-9U]) | onsemi | dual 4-bit shift register | logic
supply_V|1|3.0//18||supply voltage range|^
supply_abs_max_V|1|//18.0||absolute maximum supply voltage|^
quiescent_uA|3|/0.005/5.0||IDD, static, VDD = 5 V, 25 C|^
input_capacitance_pF|3|/5.0/7.5||Cin, 25 C|^
propagation_delay_ns|4|/310/750||tPHL, tPLH, Clock, Data to Q, VDD = 5 V, CL = 50 pF, 25 C|^
transition_time_ns|4|/100/200||tTHL, tTLH, VDD = 5 V, CL = 50 pF, 25 C|^
# Supply current at VDD = 5 V with 50 pF on all outputs: 1.2 uA for each kHz of the input, plus IDD (page 3).

@ onsemi/mc14016b | MC14016B | (MC|NLV)14016B?(?![0-9U]) | onsemi | quad bilateral switch | logic
supply_V|1|3.0//18||supply voltage range|^
supply_abs_max_V|1|//18.0||absolute maximum supply voltage|^
quiescent_uA|3|/0.0005/0.25||IDD, static, VDD = 5 V, 25 C|^
propagation_delay_ns|4|/15/45||tPHL, tPLH, Vin to Vout, VDD = 5 V, CL = 50 pF, 25 C|^

@ onsemi/mc14017b | MC14017B | (MC|NLV)14017B?(?![0-9U]) | onsemi | decade counter with 10 decoded outputs | logic
supply_V|1|3.0//18||supply voltage range|^
supply_abs_max_V|1|//18.0||absolute maximum supply voltage|^
quiescent_uA|3|/0.005/5.0||IDD, static, VDD = 5 V, 25 C|^
input_capacitance_pF|3|/5.0/7.5||Cin, 25 C|^
propagation_delay_ns|4|/500/1000||tPLH, tPHL, clock to a decoded output, VDD = 5 V, CL = 50 pF, 25 C|~
transition_time_ns|4|/100/200||tTHL, tTLH, VDD = 5 V, CL = 50 pF, 25 C|^
# Supply current at VDD = 5 V with 50 pF on all outputs: 0.27 uA for each kHz of the input, plus IDD (page 3).

@ onsemi/mc14020b | MC14020B | (MC|NLV)14020B?(?![0-9U]) | onsemi | 14-stage binary counter | logic
supply_V|1|3.0//18||supply voltage range|^
supply_abs_max_V|1|//18.0||absolute maximum supply voltage|^
quiescent_uA|3|/0.005/5.0||IDD, static, VDD = 5 V, 25 C|^
input_capacitance_pF|3|/5.0/7.5||Cin, 25 C|^
propagation_delay_ns|4|/260/520||tPHL, tPLH, Clock to Q1, VDD = 5 V, CL = 50 pF, 25 C|^
transition_time_ns|4|/100/200||tTHL, tTLH, VDD = 5 V, CL = 50 pF, 25 C|^
# Supply current at VDD = 5 V with 50 pF on all outputs: 0.42 uA for each kHz of the input, plus IDD (page 3).

@ onsemi/mc14022b | MC14022B | (MC|NLV)14022B?(?![0-9U]) | onsemi | octal counter with 8 decoded outputs | logic
supply_V|1|3.0//18||supply voltage range|^
supply_abs_max_V|1|//18.0||absolute maximum supply voltage|^
quiescent_uA|3|/0.005/5.0||IDD, static, VDD = 5 V, 25 C|^
input_capacitance_pF|3|/5.0/7.5||Cin, 25 C|^
propagation_delay_ns|4|/275/1000||tPLH, tPHL, clock to a decoded output, VDD = 5 V, CL = 50 pF, 25 C|~
transition_time_ns|4|/100/200||tTHL, tTLH, VDD = 5 V, CL = 50 pF, 25 C|^
# Supply current at VDD = 5 V with 50 pF on all outputs: 0.28 uA for each kHz of the input, plus IDD (page 3).
# propagation_delay_ns: 275 ns typ is as printed; the formula in the same row, 1.7 ns/pF x 50 pF + 415 ns, gives 500 ns.

@ onsemi/mc14024b | MC14024B | (MC|NLV)14024B?(?![0-9U]) | onsemi | 7-stage ripple counter | logic
supply_V|1|3.0//18||supply voltage range|^
supply_abs_max_V|1|//18.0||absolute maximum supply voltage|^
quiescent_uA|3|/0.005/5.0||IDD, static, VDD = 5 V, 25 C|^
input_capacitance_pF|3|/5.0/7.5||Cin, 25 C|^
propagation_delay_ns|4|/380/600||tPHL, tPLH, Clock to Q1, VDD = 5 V, CL = 50 pF, 25 C|^
transition_time_ns|4|/100/200||tTHL, tTLH, VDD = 5 V, CL = 50 pF, 25 C|^
# Supply current at VDD = 5 V with 50 pF on all outputs: 0.31 uA for each kHz of the input, plus IDD (page 3).

@ onsemi/mc14027b | MC14027B | (MC|NLV)14027B?(?![0-9U]) | onsemi | dual JK flip-flop | logic
supply_V|1|3.0//18||supply voltage range|^
supply_abs_max_V|1|//18.0||absolute maximum supply voltage|^
quiescent_uA|3|/0.002/1.0||IDD, static, VDD = 5 V, 25 C|^
input_capacitance_pF|3|/5.0/7.5||Cin, 25 C|^
propagation_delay_ns|4|/175/350||tPHL, tPLH, Clock to Q, Q, VDD = 5 V, CL = 50 pF, 25 C|^
transition_time_ns|4|/100/200||tTHL, tTLH, VDD = 5 V, CL = 50 pF, 25 C|^
# Supply current at VDD = 5 V with 50 pF on all outputs: 0.8 uA for each kHz of the input, plus IDD (page 3).

@ onsemi/mc14028b | MC14028B | (MC|NLV)14028B?(?![0-9U]) | onsemi | BCD-to-decimal decoder | logic
supply_V|1|3.0//18||supply voltage range|^
supply_abs_max_V|1|//18.0||absolute maximum supply voltage|^
quiescent_uA|3|/0.005/5.0||IDD, static, VDD = 5 V, 25 C|^
input_capacitance_pF|3|/5.0/7.5||Cin, 25 C|^
propagation_delay_ns|3|/300/600||tPHL, tPLH, input to output, VDD = 5 V, CL = 50 pF, 25 C|^
transition_time_ns|3|/100/200||tTHL, tTLH, VDD = 5 V, CL = 50 pF, 25 C|^
# Supply current at VDD = 5 V with 50 pF on all outputs: 0.3 uA for each kHz of the input, plus IDD (page 3).

@ onsemi/mc14029b | MC14029B | (MC|NLV)14029B?(?![0-9U]) | onsemi | binary or decade up/down counter | logic
supply_V|1|3.0//18||supply voltage range|^
supply_abs_max_V|1|//18.0||absolute maximum supply voltage|^
quiescent_uA|3|/0.005/5.0||IDD, static, VDD = 5 V, 25 C|^
input_capacitance_pF|3|/5.0/7.5||Cin, 25 C|^
propagation_delay_ns|4|/200/400||tPHL, tPLH, Clk to Q, VDD = 5 V, CL = 50 pF, 25 C|^
transition_time_ns|4|/100/200||tTHL, tTLH, VDD = 5 V, CL = 50 pF, 25 C|^
# Supply current at VDD = 5 V with 50 pF on all outputs: 0.58 uA for each kHz of the input, plus IDD (page 3).

@ onsemi/mc14040b | MC14040B | (MC|NLV)14040B?(?![0-9U]) | onsemi | 12-stage binary counter | logic
supply_V|1|3.0//18||supply voltage range|^
supply_abs_max_V|1|//18.0||absolute maximum supply voltage|^
quiescent_uA|3|/0.005/5.0||IDD, static, VDD = 5 V, 25 C|^
input_capacitance_pF|3|/5.0/7.5||Cin, 25 C|^
propagation_delay_ns|4|/260/520||tPHL, tPLH, Clock to Q1, VDD = 5 V, CL = 50 pF, 25 C|^
transition_time_ns|4|/100/200||tTHL, tTLH, VDD = 5 V, CL = 50 pF, 25 C|^
# Supply current at VDD = 5 V with 50 pF on all outputs: 0.42 uA for each kHz of the input, plus IDD (page 3).

@ onsemi/mc14042b | MC14042B | (MC|NLV)14042B?(?![0-9U]) | onsemi | quad transparent latch | logic
supply_abs_max_V|1|//18.0||absolute maximum supply voltage|^
quiescent_uA|3|/0.002/1.0||IDD, static, VDD = 5 V, 25 C|^
input_capacitance_pF|3|/5.0/7.5||Cin, 25 C|^
propagation_delay_ns|4|/220/440||tPHL, tPLH, D to Q, Q, VDD = 5 V, CL = 50 pF, 25 C|^
transition_time_ns|4|/100/200||tTHL, tTLH, VDD = 5 V, CL = 50 pF, 25 C|^
# Supply current at VDD = 5 V with 50 pF on all outputs: 1.0 uA for each kHz of the input, plus IDD (page 3).

@ onsemi/mc14043b | MC14043B | (MC|NLV)14043B?(?![0-9U]) | onsemi | quad SR latch with 3-state outputs | logic
supply_V|1|3.0//18||supply voltage range|^
supply_abs_max_V|1|//18.0||absolute maximum supply voltage|^
quiescent_uA|3|/0.002/1.0||IDD, static, VDD = 5 V, 25 C|^
input_capacitance_pF|3|/5.0/7.5||Cin, 25 C|^
propagation_delay_ns|4|/175/350||tPLH, input to Q, VDD = 5 V, CL = 50 pF, 25 C|^
transition_time_ns|4|/100/200||tTLH, VDD = 5 V, CL = 50 pF, 25 C|^
# Supply current at VDD = 5 V with 50 pF on all outputs: 0.58 uA for each kHz of the input, plus IDD (page 3).

@ onsemi/mc14049b | MC14049B | (MC|NLV)14049B?(?![0-9]) | onsemi | hex inverting buffer | logic
supply_V|1|3.0//18||supply voltage range|^
supply_abs_max_V|1|//18.0||absolute maximum supply voltage|^
quiescent_uA|3|/0.002/1.0||IDD, static, VDD = 5 V, 25 C|^
input_capacitance_pF|3|/10/20||Cin, 25 C|^
propagation_delay_ns|4|/80/140||tPLH, input to output, VDD = 5 V, CL = 50 pF, 25 C|^
transition_time_ns|4|/100/160||tTLH, VDD = 5 V, CL = 50 pF, 25 C|^
# Supply current at VDD = 5 V with 50 pF on all outputs: 1.8 uA for each kHz of the input, plus IDD (page 3).

@ onsemi/mc14049ub | MC14049UB | (MC|NLV)14049UB(?![0-9]) | onsemi | hex inverting buffer | logic
supply_V|1|3.0//18||supply voltage range|^
supply_abs_max_V|1|//18.0||absolute maximum supply voltage|^
quiescent_uA|2|/0.002/1.0||IDD, static, VDD = 5 V, 25 C|^
input_capacitance_pF|2|/10/20||Cin, 25 C|^
propagation_delay_ns|3|/30/60||tPHL, input to output, VDD = 5 V, CL = 50 pF, 25 C|^
transition_time_ns|3|/100/160||tTLH, VDD = 5 V, CL = 50 pF, 25 C|^
# Supply current at VDD = 5 V with 50 pF on all outputs: 1.8 uA for each kHz of the input, plus IDD (page 2).

@ onsemi/mc14060b | MC14060B | (MC|NLV)14060B?(?![0-9U]) | onsemi | 14-stage binary counter with oscillator | logic
supply_V|1|3.0//18||supply voltage range|^
supply_abs_max_V|1|//18.0||absolute maximum supply voltage|^
quiescent_uA|3|/0.005/5.0||IDD, static, VDD = 5 V, 25 C|^
input_capacitance_pF|3|/5.0/7.5||Cin, 25 C|^
propagation_delay_ns|4|/415/740||tPHL, tPLH, clock to Q4, VDD = 5 V, CL = 50 pF, 25 C|^
transition_time_ns|4|/40/200||tTLH, VDD = 5 V, CL = 50 pF, 25 C|^
# Supply current at VDD = 5 V with 50 pF on all outputs: 0.25 uA for each kHz of the input, plus IDD (page 3).

@ onsemi/mc14066b | MC14066B | (MC|NLV)14066B?(?![0-9U]) | onsemi | quad bilateral switch | logic
supply_V|1|3.0//18||supply voltage range|^
supply_abs_max_V|1|//18.0||absolute maximum supply voltage|^
quiescent_uA|3|/0.005/0.25||IDD, static, VDD = 5 V, 25 C|^
input_capacitance_pF|3|/5.0/7.5||Cin, 25 C|^

@ onsemi/mc14069ub | MC14069UB | (MC|NLV)14069U?B?(?![0-9]) | onsemi | hex inverter | logic
supply_V|1|3.0//18||supply voltage range|^
supply_abs_max_V|1|//18.0||absolute maximum supply voltage|^
quiescent_uA|3|/0.0005/0.25||IDD, static, VDD = 5 V, 25 C|^
input_capacitance_pF|3|/5.0/7.5||Cin, 25 C|^
# Supply current at VDD = 5 V with 50 pF on all outputs: 0.3 uA for each kHz of the input, plus IDD (page 3).

@ onsemi/mc14070b | MC14070B | (MC|NLV)14070B?(?![0-9U]) | onsemi | quad 2-input XOR gate | logic
supply_V|1|3.0//18||supply voltage range|^
supply_abs_max_V|1|//18.0||absolute maximum supply voltage|^
quiescent_uA|3|/0.0005/0.25||IDD, static, VDD = 5 V, 25 C|^
input_capacitance_pF|3|/5.0/7.5||Cin, 25 C|^
# Supply current at VDD = 5 V with 50 pF on all outputs: 0.3 uA for each kHz of the input, plus IDD (page 3).

@ onsemi/mc14076b | MC14076B | (MC|NLV)14076B?(?![0-9U]) | onsemi | quad D register with 3-state outputs | logic
supply_V|1|3.0//18||supply voltage range|^
supply_abs_max_V|1|//18.0||absolute maximum supply voltage|^
quiescent_uA|3|/0.005/5.0||IDD, static, VDD = 5 V, 25 C|^
input_capacitance_pF|3|/5.0/7.5||Cin, 25 C|^
propagation_delay_ns|4|/300/600||tPHL, tPLH, Clock to Q, VDD = 5 V, CL = 50 pF, 25 C|^
transition_time_ns|4|/100/200||tTHL, tTLH, VDD = 5 V, CL = 50 pF, 25 C|^
# Supply current at VDD = 5 V with 50 pF on all outputs: 0.75 uA for each kHz of the input, plus IDD (page 3).

@ onsemi/mc14093b | MC14093B | (MC|NLV)14093B?(?![0-9U]) | onsemi | quad 2-input NAND gate, Schmitt-trigger inputs | logic
supply_V|1|3.0//18||supply voltage range|^
supply_abs_max_V|1|//18.0||absolute maximum supply voltage|^
quiescent_uA|3|/0.0005/0.25||IDD, static, VDD = 5 V, 25 C|^
input_capacitance_pF|3|/5.0/7.5||Cin, 25 C|^
propagation_delay_ns|4|/125/250||tPHL, tPLH, input to output, VDD = 5 V, CL = 50 pF, 25 C|^
transition_time_ns|4|/100/200||tTLH, VDD = 5 V, CL = 50 pF, 25 C|^
# Supply current at VDD = 5 V with 50 pF on all outputs: 1.2 uA for each kHz of the input, plus IDD (page 3).

@ onsemi/mc14094b | MC14094B | (MC|NLV)14094B?(?![0-9U]) | onsemi | 8-bit shift register with output latches | logic
supply_abs_max_V|1|//18.0||absolute maximum supply voltage|^
quiescent_uA|3|/0.005/5.0||IDD, static, VDD = 5 V, 25 C|^
input_capacitance_pF|3|/5.0/7.5||Cin, 25 C|^
propagation_delay_ns|4|/420/840||tPLH, tPHL, clock to parallel output, VDD = 5 V, CL = 50 pF, 25 C|~
transition_time_ns|4|/100/200||tTHL, tTLH, VDD = 5 V, CL = 50 pF, 25 C|^
# Supply current at VDD = 5 V with 50 pF on all outputs: 4.1 uA for each kHz of the input, plus IDD (page 3).

@ onsemi/mc14099b | MC14099B | (MC|NLV)14099B?(?![0-9U]) | onsemi | 8-bit addressable latch | logic
supply_V|1|3.0//18||supply voltage range|^
supply_abs_max_V|1|//18.0||absolute maximum supply voltage|^
quiescent_uA|2|/0.005/5.0||IDD, static, VDD = 5 V, 25 C|^
input_capacitance_pF|2|/5.0/7.5||Cin, 25 C|^
propagation_delay_ns|3|/200/400||tPHL, tPLH, data to output Q, VDD = 5 V, CL = 50 pF, 25 C|^
transition_time_ns|3|/100/200||tTHL, tTLH, VDD = 5 V, CL = 50 pF, 25 C|^
# Supply current at VDD = 5 V with 50 pF on all outputs: 1.5 uA for each kHz of the input, plus IDD (page 2).

@ onsemi/mc14106b | MC14106B | (MC|NLV)14106B?(?![0-9U]) | onsemi | hex inverter, Schmitt-trigger inputs | logic
supply_V|1|3.0//18||supply voltage range|^
supply_abs_max_V|1|//18.0||absolute maximum supply voltage|^
quiescent_uA|3|/0.0005/0.25||IDD, static, VDD = 5 V, 25 C|^
input_capacitance_pF|3|/5.0/7.5||Cin, 25 C|^
propagation_delay_ns|4|/125/250||tPHL, tPLH, input to output, VDD = 5 V, CL = 50 pF, 25 C|^
transition_time_ns|4|/100/200||tTLH, VDD = 5 V, CL = 50 pF, 25 C|^
# Supply current at VDD = 5 V with 50 pF on all outputs: 1.8 uA for each kHz of the input, plus IDD (page 3).

@ onsemi/mc14175b | MC14175B | (MC|NLV)14175B?(?![0-9U]) | onsemi | quad D flip-flop | logic
supply_V|1|3.0//18||supply voltage range|^
supply_abs_max_V|1|//18.0||absolute maximum supply voltage|^
quiescent_uA|3|/0.005/5.0||IDD, static, VDD = 5 V, 25 C|^
input_capacitance_pF|3|/5.0/7.5||Cin, 25 C|^
propagation_delay_ns|4|/220/400||tPHL, tPLH, Clock to Q, Q, VDD = 5 V, CL = 50 pF, 25 C|^
transition_time_ns|4|/100/200||tTHL, tTLH, VDD = 5 V, CL = 50 pF, 25 C|^
# Supply current at VDD = 5 V with 50 pF on all outputs: 1.7 uA for each kHz of the input, plus IDD (page 3).

@ onsemi/mc14511b | MC14511B | (MC|NLV)14511B?(?![0-9U]) | onsemi | BCD to 7-segment latch, decoder and driver | logic
supply_V|1|3.0//18||supply voltage range|^
supply_abs_max_V|1|//18.0||absolute maximum supply voltage|^
quiescent_uA|3|/0.005/5.0||IDD, static, VDD = 5 V, 25 C|^
input_capacitance_pF|3|/5.0/7.5||Cin, 25 C|^
propagation_delay_ns|4|/640/1280||tPLH, data to segment output, VDD = 5 V, CL = 50 pF, 25 C|^
transition_time_ns|4|/40/80||tTLH, VDD = 5 V, CL = 50 pF, 25 C|^
# Supply current at VDD = 5 V with 50 pF on all outputs: 1.9 uA for each kHz of the input, plus IDD (page 3).

@ onsemi/mc14512b | MC14512B | (MC|NLV)14512B?(?![0-9U]) | onsemi | 8-channel data selector | logic
supply_V|1|3.0//18||supply voltage range|^
supply_abs_max_V|1|//18.0||absolute maximum supply voltage|^
quiescent_uA|2|/0.005/5.0||IDD, static, VDD = 5 V, 25 C|^
input_capacitance_pF|2|/5.0/7.5||Cin, 25 C|^
# Supply current at VDD = 5 V with 50 pF on all outputs: 0.8 uA for each kHz of the input, plus IDD (page 2).

@ onsemi/mc14514b | MC14514B | (MC|NLV)14514B?(?![0-9U]) | onsemi | 4-bit latch and 4-to-16 decoder | logic
supply_V|1|3.0//18||supply voltage range|^
supply_abs_max_V|1|//18.0||absolute maximum supply voltage|^
quiescent_uA|3|/0.005/5.0||IDD, static, VDD = 5 V, 25 C|^
input_capacitance_pF|3|/5.0/7.5||Cin, 25 C|^
propagation_delay_ns|4|/550/1100||tPHL, tPLH, Data, Strobe to S, VDD = 5 V, CL = 50 pF, 25 C|^
transition_time_ns|4|/180/360||tTLH, VDD = 5 V, CL = 50 pF, 25 C|^
# Supply current at VDD = 5 V with 50 pF on all outputs: 1.35 uA for each kHz of the input, plus IDD (page 3).

@ onsemi/mc14516b | MC14516B | (MC|NLV)14516B?(?![0-9U]) | onsemi | binary up/down counter | logic
supply_V|1|3.0//18||supply voltage range|^
supply_abs_max_V|1|//18.0||absolute maximum supply voltage|^
quiescent_uA|3|/0.005/5.0||IDD, static, VDD = 5 V, 25 C|^
input_capacitance_pF|3|/5.0/7.5||Cin, 25 C|^
propagation_delay_ns|4|/315/630||tPHL, tPLH, Clock to Q, VDD = 5 V, CL = 50 pF, 25 C|^
transition_time_ns|4|/100/200||tTHL, tTLH, VDD = 5 V, CL = 50 pF, 25 C|^
# Supply current at VDD = 5 V with 50 pF on all outputs: 0.58 uA for each kHz of the input, plus IDD (page 3).

@ onsemi/mc14518b | MC14518B | (MC|NLV)14518B?(?![0-9U]) | onsemi | dual decade counter | logic
supply_V|1|3.0//18||supply voltage range|^
supply_abs_max_V|1|//18.0||absolute maximum supply voltage|^
quiescent_uA|3|/0.005/5.0||IDD, static, VDD = 5 V, 25 C|^
input_capacitance_pF|3|/5.0/7.5||Cin, 25 C|^
propagation_delay_ns|4|/280/560||tPHL, tPLH, Clock to Q/Enable to Q, VDD = 5 V, CL = 50 pF, 25 C|^
transition_time_ns|4|/100/200||tTHL, tTLH, VDD = 5 V, CL = 50 pF, 25 C|^
# Supply current at VDD = 5 V with 50 pF on all outputs: 0.6 uA for each kHz of the input, plus IDD (page 3).

@ onsemi/mc14521b | MC14521B | (MC|NLV)14521B?(?![0-9U]) | onsemi | 24-stage frequency divider | logic
supply_V|1|3.0//18||supply voltage range|^
supply_abs_max_V|1|//18.0||absolute maximum supply voltage|^
quiescent_uA|3|/0.005/5.0||IDD, static, VDD = 5 V, 25 C|^
input_capacitance_pF|3|/5.0/7.5||Cin, 25 C|^
propagation_delay_ns|4|/4.5/9.0|1000|tPHL, tPLH, Clock to Q18, VDD = 5 V, CL = 50 pF, 25 C|^
transition_time_ns|4|/100/200||tTHL, tTLH, VDD = 5 V, CL = 50 pF, 25 C|^
# Supply current at VDD = 5 V with 50 pF on all outputs: 0.42 uA for each kHz of the input, plus IDD (page 3).

@ onsemi/mc14532b | MC14532B | (MC|NLV)14532B?(?![0-9U]) | onsemi | 8-bit priority encoder | logic
supply_V|1|3.0//18||supply voltage range|^
supply_abs_max_V|1|//18.0||absolute maximum supply voltage|^
quiescent_uA|2|/0.005/5.0||IDD, static, VDD = 5 V, 25 C|^
input_capacitance_pF|2|/5.0/7.5||Cin, 25 C|^
propagation_delay_ns|3|/300/600||tPLH, tPHL, Dn to Qn, VDD = 5 V, CL = 50 pF, 25 C|~
transition_time_ns|3|/100/200||tTHL, tTLH, VDD = 5 V, CL = 50 pF, 25 C|^
# Supply current at VDD = 5 V with 50 pF on all outputs: 1.74 uA for each kHz of the input, plus IDD (page 2).

@ onsemi/mc14536b | MC14536B | (MC|NLV)14536B?(?![0-9U]) | onsemi | programmable timer | logic
supply_V|1|3.0//18||supply voltage range|^
supply_abs_max_V|1|//18.0||absolute maximum supply voltage|^
quiescent_uA|3|/0.010/5.0||IDD, static, VDD = 5 V, 25 C|^
input_capacitance_pF|3|/5.0/7.5||Cin, 25 C|^
propagation_delay_ns|4|/1800/3600||tPHL, tPLH, Clock to Q1, 8-Bypass (Pin 6) High, VDD = 5 V, CL = 50 pF, 25 C|^
transition_time_ns|4|/100/200||tTHL, tTLH, VDD = 5 V, CL = 50 pF, 25 C|^
# Supply current at VDD = 5 V with 50 pF on all outputs: 1.50 uA for each kHz of the input, plus IDD (page 3).

@ onsemi/mc14538b | MC14538B | (MC|NLV)14538B?(?![0-9U]) | onsemi | dual precision monostable | logic
supply_abs_max_V|1|//18.0||absolute maximum supply voltage|^
quiescent_uA|3|/0.005/5.0||IDD, static, VDD = 5 V, 25 C|^
input_capacitance_pF|3|/5.0/7.5||Cin, 25 C|^
propagation_delay_ns|4|/300/600||tPHL, tPLH, A or B to Q or Q, VDD = 5 V, CL = 50 pF, 25 C|^
transition_time_ns|4|/100/200||tTLH, VDD = 5 V, CL = 50 pF, 25 C|^

@ onsemi/mc14541b | MC14541B | (MC|NLV)14541B?(?![0-9U]) | onsemi | programmable timer with oscillator | logic
supply_V|1|3.0//18||supply voltage range|^
supply_abs_max_V|2|//18.0||absolute maximum supply voltage|^
quiescent_uA|3|/0.005/5.0||IDD, static, VDD = 5 V, 25 C|^
input_capacitance_pF|3|/5.0/7.5||Cin, 25 C|^
propagation_delay_ns|4|/3.5/10.5|1000|tPLH, tPHL, Clock to Q (2^8 output), VDD = 5 V, CL = 50 pF, 25 C|^
transition_time_ns|4|/100/200||tTHL, tTLH, VDD = 5 V, CL = 50 pF, 25 C|^

@ onsemi/mc14543b | MC14543B | (MC|NLV)14543B?(?![0-9U]) | onsemi | BCD to 7-segment latch, decoder and LCD driver | logic
supply_V|1|3.0//18||supply voltage range|^
supply_abs_max_V|2|//18.0||absolute maximum supply voltage|^
quiescent_uA|3|/0.005/5.0||IDD, static, VDD = 5 V, 25 C|^
input_capacitance_pF|3|/5.0/7.5||Cin, 25 C|^
transition_time_ns|4|/100/200||tTLH, VDD = 5 V, CL = 50 pF, 25 C|^
# Supply current at VDD = 5 V with 50 pF on all outputs: 1.6 uA for each kHz of the input, plus IDD (page 3).

@ onsemi/mc14551b | MC14551B | (MC|NLV)14551B?(?![0-9U]) | onsemi | quad 2-channel analog multiplexer | logic
supply_V|1|3.0//18||supply voltage range|^
supply_abs_max_V|1|//18.0||absolute maximum supply voltage|^
quiescent_uA|3|/0.005/5.0||IDD, static, VDD = 5 V, 25 C|^

@ onsemi/mc14555b | MC14555B | (MC|NLV)14555B?(?![0-9U]) | onsemi | dual 2-to-4 decoder | logic
supply_V|1|3.0//18||supply voltage range|^
supply_abs_max_V|1|//18.0||absolute maximum supply voltage|^
quiescent_uA|2|/0.005/5.0||IDD, static, VDD = 5 V, 25 C|^
input_capacitance_pF|2|/5.0/7.5||Cin, 25 C|^
propagation_delay_ns|3|/220/440||tPHL, tPLH, A, B to Output, VDD = 5 V, CL = 50 pF, 25 C|^
transition_time_ns|3|/100/200||tTHL, tTLH, VDD = 5 V, CL = 50 pF, 25 C|^
# Supply current at VDD = 5 V with 50 pF on all outputs: 0.85 uA for each kHz of the input, plus IDD (page 2).

@ onsemi/mc14572ub | MC14572UB | (MC|NLV)14572U?B?(?![0-9]) | onsemi | hex gate | logic
supply_V|1|3.0//18||supply voltage range|^
supply_abs_max_V|1|//18.0||absolute maximum supply voltage|^
quiescent_uA|3|/0.0005/0.25||IDD, static, VDD = 5 V, 25 C|^
input_capacitance_pF|3|/5.0/7.5||Cin, 25 C|^
propagation_delay_ns|4|/90/180||tPHL, tPLH, input to output, VDD = 5 V, CL = 50 pF, 25 C|^
transition_time_ns|4|/180/360||tTLH, VDD = 5 V, CL = 50 pF, 25 C|^
# Supply current at VDD = 5 V with 50 pF on all outputs: 1.89 uA for each kHz of the input, plus IDD (page 3).

@ onsemi/mc14584b | MC14584B | (MC|NLV)14584B?(?![0-9U]) | onsemi | hex inverter, Schmitt-trigger inputs | logic
supply_V|1|3.0//18||supply voltage range|^
supply_abs_max_V|1|//18.0||absolute maximum supply voltage|^
quiescent_uA|3|/0.0005/0.25||IDD, static, VDD = 5 V, 25 C|^
input_capacitance_pF|3|/5.0/7.5||Cin, 25 C|^
propagation_delay_ns|3|/125/250||tPHL, tPLH, input to output, VDD = 5 V, CL = 50 pF, 25 C|^
transition_time_ns|3|/100/200||tTLH, VDD = 5 V, CL = 50 pF, 25 C|^
# Supply current at VDD = 5 V with 50 pF on all outputs: 1.8 uA for each kHz of the input, plus IDD (page 3).

@ onsemi/mc14585b | MC14585B | (MC|NLV)14585B?(?![0-9U]) | onsemi | 4-bit magnitude comparator | logic
supply_V|1|3.0//18||supply voltage range|^
supply_abs_max_V|1|//18.0||absolute maximum supply voltage|^
quiescent_uA|3|/0.005/5.0||IDD, static, VDD = 5 V, 25 C|^
input_capacitance_pF|3|/5.0/7.5||Cin, 25 C|^
transition_time_ns|3|/100/200||tTHL, tTLH, VDD = 5 V, CL = 50 pF, 25 C|^
# Supply current at VDD = 5 V with 50 pF on all outputs: 0.6 uA for each kHz of the input, plus IDD (page 3).

@ onsemi/mc74hc00a | MC74HC00A | MC74HC00A?(?![0-9]) | onsemi | quad 2-input NAND gate | logic
supply_V|2|2.0//6.0||recommended operating supply voltage|^
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|^
output_max_mA|2|//25||absolute maximum output current of one pin|^
quiescent_uA|3|//1.0||ICC, static, VI = VCC or GND, VCC = 6 V, -55 to 25 C|^
input_capacitance_pF|3|//10||Cin, upper limit|^
power_dissipation_capacitance_pF|3|/22/||CPD, per buffer, VCC = 5 V, 25 C|^
output_high_V|3|3.98//||VOH at VCC = 4.5 V, IOH = -4 mA, -55 to 25 C|^
output_low_V|3|//0.26||VOL at VCC = 4.5 V, IOL = 4 mA, -55 to 25 C|^
propagation_delay_ns|3|//15||tPLH, tPHL, (A or B) to Y, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|^
transition_time_ns|3|//15||tTLH, tTHL, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|^
theta_ja_K_W|2|116//150||junction to ambient, by package: SOIC-14 NB 116, TSSOP-14 150|~

@ onsemi/mc74hc02a | MC74HC02A | MC74HC02A?(?![0-9]) | onsemi | quad 2-input NOR gate | logic
supply_V|2|2.0//6.0||recommended operating supply voltage|^
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|^
output_max_mA|2|//25||absolute maximum output current of one pin|^
quiescent_uA|3|//1.0||ICC, static, VI = VCC or GND, VCC = 6 V, -55 to 25 C|^
input_capacitance_pF|3|//10||Cin, upper limit|^
power_dissipation_capacitance_pF|3|/22/||CPD, per gate, VCC = 5 V, 25 C|^
output_low_V|3|//0.26||VOL at VCC = 4.5 V, IOL = 4 mA, -55 to 25 C|^
propagation_delay_ns|3|//15||tPLH, tPHL, (A or B) to Y, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|^
theta_ja_K_W|2|116//150||junction to ambient, by package: SOIC-14 NB 116, TSSOP-14 150|~

@ onsemi/mc74hc04a | MC74HC04A | MC74HC04A?(?![0-9]) | onsemi | hex inverter | logic
supply_V|2|2.0//6.0||recommended operating supply voltage|^
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|^
output_max_mA|2|//25||absolute maximum output current of one pin|^
quiescent_uA|3|//1.0||ICC, static, VI = VCC or GND, VCC = 6 V, -55 to 25 C|^
input_capacitance_pF|3|//10||Cin, upper limit|^
power_dissipation_capacitance_pF|3|/20/||CPD, per inverter, VCC = 5 V, 25 C|^
output_high_V|3|3.98//||VOH at VCC = 4.5 V, IOH = -4 mA, -55 to 25 C|^
output_low_V|3|//0.26||VOL at VCC = 4.5 V, IOL = 4 mA, -55 to 25 C|^
propagation_delay_ns|3|//15||tPLH, tPHL, (A) to Y, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|^
transition_time_ns|3|//15||tTLH, tTHL, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|^
theta_ja_K_W|2|116//150||junction to ambient, by package: SOIC-14 NB 116, TSSOP-14 150|~

@ onsemi/mc74hc04a | MC74HCT04A | MC74HCT04A?(?![0-9]) | onsemi | hex inverter, TTL-level inputs | logic
supply_V|2|4.5//5.5||recommended operating supply voltage|^
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|^
output_max_mA|2|//25||absolute maximum output current of one pin|^
quiescent_uA|4|//1||ICC, static, VI = VCC or GND, VCC = 5.5 V, -55 to 25 C|^
input_capacitance_pF|4|//10||Cin, upper limit|^
power_dissipation_capacitance_pF|4|/22/||CPD, per inverter, VCC = 5 V, 25 C|^
output_high_V|4|3.98//||VOH at VCC = 4.5 V, IOH = -4 mA, -55 to 25 C|^
output_low_V|4|//0.26||VOL at VCC = 4.5 V, IOL = 4 mA, -55 to 25 C|^
propagation_delay_ns|4|//15||tPLH, Input A to Output Y, VCC = 5 V +-10 %, CL = 50 pF, -55 to 25 C|^
transition_time_ns|4|//15||tTLH, tTHL, VCC = 5 V +-10 %, CL = 50 pF, -55 to 25 C|^
theta_ja_K_W|2|116//150||junction to ambient, by package: SOIC-14 NB 116, TSSOP-14 150|~

@ onsemi/mc74hc08a | MC74HC08A | MC74HC08A?(?![0-9]) | onsemi | quad 2-input AND gate | logic
supply_V|2|2.0//6.0||recommended operating supply voltage|^
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|^
output_max_mA|2|//25||absolute maximum output current of one pin|^
quiescent_uA|3|//1.0||ICC, static, VI = VCC or GND, VCC = 6 V, -55 to 25 C|^
input_capacitance_pF|3|//10||Cin, upper limit|^
power_dissipation_capacitance_pF|3|/20/||CPD, per buffer, VCC = 5 V, 25 C|^
output_high_V|3|3.98//||VOH at VCC = 4.5 V, IOH = -4 mA, -55 to 25 C|^
output_low_V|3|//0.26||VOL at VCC = 4.5 V, IOL = 4 mA, -55 to 25 C|^
propagation_delay_ns|3|//15||tPLH, tPHL, (A or B) to Y, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|^
transition_time_ns|3|//15||tTLH, tTHL, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|^
theta_ja_K_W|2|116//150||junction to ambient, by package: SOIC-14 NB 116, TSSOP-14 150|~

@ onsemi/mc74hc08a | MC74HCT08A | MC74HCT08A?(?![0-9]) | onsemi | quad 2-input AND gate, TTL-level inputs | logic
supply_V|2|4.5//5.5||recommended operating supply voltage|^
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|^
output_max_mA|2|//25||absolute maximum output current of one pin|^
quiescent_uA|4|//1.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, -55 to 25 C|^
input_capacitance_pF|4|//10||Cin, upper limit|^
power_dissipation_capacitance_pF|4|/20/||CPD, per buffer, VCC = 5 V, 25 C|^
output_high_V|4|3.98//||VOH at VCC = 4.5 V, IOH = -4 mA, -55 to 25 C|^
output_low_V|4|//0.26||VOL at VCC = 4.5 V, IOL = 4 mA, -55 to 25 C|^
propagation_delay_ns|4|//15||tPLH, Input A or B to Output Y, VCC = 5 V +-10 %, CL = 50 pF, -55 to 25 C|^
transition_time_ns|4|//15||tTLH, tTHL, VCC = 5 V +-10 %, CL = 50 pF, -55 to 25 C|^
theta_ja_K_W|2|116//150||junction to ambient, by package: SOIC-14 NB 116, TSSOP-14 150|~

@ onsemi/mc74hc125a | MC74HC125A | MC74HC125A?(?![0-9]) | onsemi | quad buffer with 3-state outputs | logic
supply_V|3|2.0//6.0||recommended operating supply voltage|^
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|^
output_max_mA|3|//35||absolute maximum output current of one pin|^
quiescent_uA|4|//4.0||ICC, static, VI = VCC or GND, VCC = 6 V, -55 to 25 C|^
input_capacitance_pF|4|//10||Cin, upper limit|^
power_dissipation_capacitance_pF|4|/30/||CPD, per enabled output, VCC = 5 V, 25 C|^
output_high_V|4|3.98//||VOH at VCC = 4.5 V, IOH = -6 mA, -55 to 25 C|^
output_low_V|4|//0.26||VOL at VCC = 4.5 V, IOL = 6 mA, -55 to 25 C|^
propagation_delay_ns|4|//18||tPLH, tPHL, Input A to Output Y, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|^
transition_time_ns|4|//12||tTLH, tTHL, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|^
theta_ja_K_W|3|116//150||junction to ambient, by package: SOIC-14 NB 116, TSSOP-14 150|~

@ onsemi/mc74hc125a | MC74HCT125A | MC74HCT125A?(?![0-9]) | onsemi | quad buffer with 3-state outputs, TTL-level inputs | logic
supply_V|3|4.5//5.5||recommended operating supply voltage|^
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|^
output_max_mA|3|//35||absolute maximum output current of one pin|^
quiescent_uA|5|//2.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, -55 to 25 C|^
input_capacitance_pF|5|//10||Cin, upper limit|^
power_dissipation_capacitance_pF|5|/30/||CPD, per enabled output, VCC = 5 V, 25 C|^
output_high_V|5|3.98//||VOH at VCC = 4.5 V, IOH = -6 mA, -55 to 25 C|^
output_low_V|5|//0.26||VOL at VCC = 4.5 V, IOL = 6 mA, -55 to 25 C|^
propagation_delay_ns|5|//18||tPLH, tPHL, Input A to Output Y, VCC = 5.0 V, CL = 50 pF, -55 to 25 C|^
transition_time_ns|5|//12||tTLH, tTHL, VCC = 5.0 V, CL = 50 pF, -55 to 25 C|^
theta_ja_K_W|3|116//150||junction to ambient, by package: SOIC-14 NB 116, TSSOP-14 150|~

@ onsemi/mc74hc132a | MC74HC132A | MC74HC132A?(?![0-9]) | onsemi | quad 2-input NAND gate, Schmitt-trigger inputs | logic
supply_V|2|2.0//6.0||recommended operating supply voltage|^
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|^
quiescent_uA|3|//1.0||ICC, static, VI = VCC or GND, VCC = 6 V, -55 to 25 C|^
input_capacitance_pF|3|//10||Cin, upper limit|^
power_dissipation_capacitance_pF|3|/24/||CPD, per gate, VCC = 5 V, 25 C|^
output_low_V|3|//0.26||VOL at VCC = 4.5 V, IOL = 4 mA, -55 to 25 C|^
propagation_delay_ns|3|//25||tPLH, tPHL, (A or B) to Y, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|^
transition_time_ns|3|//15||tTLH, tTHL, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|^
theta_ja_K_W|2|116//150||junction to ambient, by package: SOIC-14 NB 116, TSSOP-14 150|~

@ onsemi/mc74hc132a | MC74HCT132A | MC74HCT132A?(?![0-9]) | onsemi | quad 2-input NAND gate, Schmitt-trigger inputs, TTL-level inputs | logic
supply_V|2|4.5//5.5||recommended operating supply voltage|^
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|^
quiescent_uA|4|//1.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, -55 to 25 C|^
input_capacitance_pF|4|//10||Cin, upper limit|^
power_dissipation_capacitance_pF|4|/24/||CPD, per gate, VCC = 5 V, 25 C|^
output_high_V|4|3.98//||VOH at VCC = 4.5 V, IOH = -4 mA, -55 to 25 C|^
output_low_V|4|//0.26||VOL at VCC = 4.5 V, IOL = 4 mA, -55 to 25 C|^
propagation_delay_ns|4|//25||tPLH, (A or B) to Y, VCC = 5 V +-10 %, CL = 50 pF, -55 to 25 C|^
transition_time_ns|4|//15||tTLH, tTHL, VCC = 5 V +-10 %, CL = 50 pF, -55 to 25 C|^
theta_ja_K_W|2|116//150||junction to ambient, by package: SOIC-14 NB 116, TSSOP-14 150|~

@ onsemi/mc74hc138a | MC74HC138A | MC74HC138A?(?![0-9]) | onsemi | 3-to-8 decoder | logic
supply_V|3|2.0//6.0||recommended operating supply voltage|^
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|^
quiescent_uA|3|//4||ICC, static, VI = VCC or GND, VCC = 6 V, -55 to 25 C|^
input_capacitance_pF|4|//10||Cin, upper limit|^
power_dissipation_capacitance_pF|4|/55/||CPD, per package, VCC = 5 V, 25 C|^
output_high_V|3|3.98//||VOH at VCC = 4.5 V, IOH = -4 mA, -55 to 25 C|^
output_low_V|3|//0.26||VOL at VCC = 4.5 V, IOL = 4 mA, -55 to 25 C|^
propagation_delay_ns|4|//27||tPLH, tPHL, Input A to Output Y, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|^
transition_time_ns|4|//15||tTLH, tTHL, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|^
theta_ja_K_W|2|118//159||junction to ambient, by package: SOIC-16 126, QFN16 118, TSSOP-16 159|~

@ onsemi/mc74hc138a | MC74HCT138A | MC74HCT138A?(?![0-9]) | onsemi | 3-to-8 decoder, TTL-level inputs | logic
supply_V|3|4.5//5.5||recommended operating supply voltage|^
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|^
quiescent_uA|5|//4.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, -55 to 25 C|^
input_capacitance_pF|5|//10||Cin, upper limit|^
power_dissipation_capacitance_pF|5|/51/||CPD, per enabled output, VCC = 5 V, 25 C|^
output_high_V|5|3.98//||VOH at VCC = 4.5 V, IOH = -4 mA, -55 to 25 C|^
output_low_V|5|//0.26||VOL at VCC = 4.5 V, IOL = 4 mA, -55 to 25 C|^
propagation_delay_ns|5|//30||tPLH, Input A to Output Y, VCC = 5 V +-10 %, CL = 50 pF, -55 to 25 C|^
transition_time_ns|5|//15||tTLH, tTHL, VCC = 5 V +-10 %, CL = 50 pF, -55 to 25 C|^
theta_ja_K_W|2|118//159||junction to ambient, by package: SOIC-16 126, QFN16 118, TSSOP-16 159|~

@ onsemi/mc74hc139a | MC74HC139A | MC74HC139A?(?![0-9]) | onsemi | dual 2-to-4 decoder | logic
supply_V|3|2.0//6.0||recommended operating supply voltage|^
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|^
quiescent_uA|4|//4||ICC, static, VI = VCC or GND, VCC = 6 V, -55 to 25 C|^
input_capacitance_pF|4|//10||Cin, upper limit|^
power_dissipation_capacitance_pF|4|/55/||CPD, per decoder, VCC = 5 V, 25 C|^
output_high_V|4|3.98//||VOH at VCC = 4.5 V, IOH = -4 mA, -55 to 25 C|^
output_low_V|4|//0.26||VOL at VCC = 4.5 V, IOL = 4 mA, -55 to 25 C|^
propagation_delay_ns|4|//23||tPLH, tPHL, Select to Output Y, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|^
transition_time_ns|4|//15||tTLH, tTHL, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|^
theta_ja_K_W|3|118//159||junction to ambient, by package: SOIC-16 126, QFN16 118, TSSOP-16 159|~

@ onsemi/mc74hc157a | MC74HC157A | MC74HC157A?(?![0-9]) | onsemi | quad 2-to-1 multiplexer | logic
supply_V|3|2.0//6.0||recommended operating supply voltage|^
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|^
output_max_mA|3|//25||absolute maximum output current of one pin|^
quiescent_uA|4|//4.0||ICC, static, VI = VCC or GND, VCC = 6 V, -55 to 25 C|^
input_capacitance_pF|5|//10||Cin, upper limit|^
output_high_V|4|3.98//||VOH at VCC = 4.5 V, IOH = -6 mA, -55 to 25 C|^
output_low_V|4|//0.26||VOL at VCC = 4.5 V, IOL = 6 mA, -55 to 25 C|^
propagation_delay_ns|5|//21||tPLH, tPHL, Input A or B to Output Y, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|^
transition_time_ns|5|//15||tTLH, tTHL, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|^
theta_ja_K_W|3|126//159||junction to ambient, by package: SOIC-16 126, TSSOP-16 159|~

@ onsemi/mc74hc161a | MC74HC161A | MC74HC161A?(?![0-9]) | onsemi | 4-bit binary counter | logic
supply_V|3|2.0//6.0||recommended operating supply voltage|^
quiescent_uA|4|//4.0||ICC, static, VI = VCC or GND, VCC = 6 V, -55 to 25 C|^
input_capacitance_pF|5|//10||Cin, upper limit|^
power_dissipation_capacitance_pF|5|/45/||CPD, per gate, VCC = 5 V, 25 C|^
output_high_V|4|3.98//||VOH at VCC = 4.5 V, IOH = -4 mA, -55 to 25 C|^
output_low_V|4|//0.26||VOL at VCC = 4.5 V, IOL = 4 mA, -55 to 25 C|^
propagation_delay_ns|5|//20||tPLH, clock to Q, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|~
transition_time_ns|5|//15||tTLH, tTHL, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|^
theta_ja_K_W|3|112//148||junction to ambient, by package: SOIC 112, TSSOP 148|~

@ onsemi/mc74hc164a | MC74HC164A | MC74HC164A?(?![0-9]) | onsemi | 8-bit serial-in parallel-out shift register | logic
supply_V|3|2.0//6.0||recommended operating supply voltage|^
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|^
quiescent_uA|4|//4||ICC, static, VI = VCC or GND, VCC = 6 V, -55 to 25 C|^
power_dissipation_capacitance_pF|4|/180/||CPD, per package, VCC = 5 V, 25 C|^
output_high_V|4|3.98//||VOH at VCC = 4.5 V, IOH = -4 mA, -55 to 25 C|^
output_low_V|4|//0.26||VOL at VCC = 4.5 V, IOL = 4 mA, -55 to 25 C|^
theta_ja_K_W|3|116//150||junction to ambient, by package: SOIC-14 NB 116, TSSOP-14 150|~

@ onsemi/mc74hc165a | MC74HC165A | MC74HC165A?(?![0-9]) | onsemi | 8-bit parallel-in serial-out shift register | logic
supply_V|3|2.0//6.0||recommended operating supply voltage|^
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|^
output_max_mA|3|//25||absolute maximum output current of one pin|^
quiescent_uA|4|//4||ICC, static, VI = VCC or GND, VCC = 6 V, -55 to 25 C|^
power_dissipation_capacitance_pF|4|/40/||CPD, per package, VCC = 5 V, 25 C|^
output_high_V|4|3.98//||VOH at VCC = 4.5 V, IOH = -4 mA, -55 to 25 C|^
output_low_V|4|//0.26||VOL at VCC = 4.5 V, IOL = 4 mA, -55 to 25 C|^
propagation_delay_ns|4|//30||tPLH, tPHL, Clock (or Clock Inhibit) to QH or QH, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|^
transition_time_ns|4|//15||tTLH, tTHL, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|^
theta_ja_K_W|3|118//159||junction to ambient, by package: SOIC-16 126, QFN16 118, TSSOP-16 159|~

@ onsemi/mc74hc165a | MC74HCT165A | MC74HCT165A?(?![0-9]) | onsemi | 8-bit parallel-in serial-out shift register, TTL-level inputs | logic
supply_V|3|4.5//5.5||recommended operating supply voltage|^
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|^
output_max_mA|3|//25||absolute maximum output current of one pin|^
quiescent_uA|6|//4.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, -55 to 25 C|^
input_capacitance_pF|6|//10||Cin, upper limit|^
power_dissipation_capacitance_pF|6|/40/||CPD, per package, VCC = 5 V, 25 C|^
output_high_V|6|3.98//||VOH at VCC = 4.5 V, IOH = -4 mA, -55 to 25 C|^
output_low_V|6|//0.26||VOL at VCC = 4.5 V, IOL = 4 mA, -55 to 25 C|^
propagation_delay_ns|6|//30||tPLH, tPHL, Clock (or Clock Inhibit) to QH or QH, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|^
transition_time_ns|6|//15||tTLH, tTHL, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|^
theta_ja_K_W|3|118//159||junction to ambient, by package: SOIC-16 126, QFN16 118, TSSOP-16 159|~

@ onsemi/mc74hc174a | MC74HC174A | MC74HC174A?(?![0-9]) | onsemi | hex D flip-flop | logic
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|^
quiescent_uA|4|//4.0||ICC, static, VI = VCC or GND, VCC = 6 V, -55 to 25 C|^
input_capacitance_pF|4|//10||Cin, upper limit|^
power_dissipation_capacitance_pF|4|/62/||CPD, VCC = 5 V, 25 C|^
output_high_V|4|3.98//||VOH at VCC = 4.5 V, IOH = -4 mA, -55 to 25 C|^
output_low_V|4|//0.26||VOL at VCC = 4.5 V, IOL = 4 mA, -55 to 25 C|^
propagation_delay_ns|4|//22||tPLH, tPHL, Clock to Q, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|^
theta_ja_K_W|3|118//159||junction to ambient, by package: SOIC-16 126, QFN16 118, TSSOP-16 159|~

@ onsemi/mc74hc175a | MC74HC175A | MC74HC175A?(?![0-9]) | onsemi | quad D flip-flop | logic
supply_V|3|2.0//6.0||recommended operating supply voltage|^
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|^
quiescent_uA|4|//4||ICC, static, VI = VCC or GND, VCC = 6 V, -55 to 25 C|^
input_capacitance_pF|5|//10||Cin, upper limit|^
power_dissipation_capacitance_pF|5|/35/||CPD, per flip-flop, VCC = 5 V, 25 C|^
output_high_V|4|3.98//||VOH at VCC = 4.5 V, IOH = -4 mA, -55 to 25 C|^
output_low_V|4|//0.26||VOL at VCC = 4.5 V, IOL = 4 mA, -55 to 25 C|^
propagation_delay_ns|5|//26||tPLH, tPHL, Clock to Q or Q, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|^
transition_time_ns|5|//15||tTLH, tTHL, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|^
theta_ja_K_W|3|118//159||junction to ambient, by package: SOIC-16 126, QFN16 118, TSSOP-16 159|~

@ onsemi/mc74hc244a | MC74HC244A | MC74HC244A?(?![0-9]) | onsemi | octal buffer with 3-state outputs | logic
supply_V|2|2.0//6.0||recommended operating supply voltage|^
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|^
output_max_mA|2|//35||absolute maximum output current of one pin|^
quiescent_uA|3|//4.0||ICC, static, VI = VCC or GND, VCC = 6 V, -55 to 25 C|^
input_capacitance_pF|3|//10||Cin, upper limit|^
power_dissipation_capacitance_pF|3|/34/||CPD, per enabled output, VCC = 5 V, 25 C|^
output_high_V|3|3.98//||VOH at VCC = 4.5 V, IOH = -6 mA, -55 to 25 C|^
output_low_V|3|//0.26||VOL at VCC = 4.5 V, IOL = 6 mA, -55 to 25 C|^
propagation_delay_ns|3|//18||tPLH, tPHL, A to YA or B to YB, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|^
transition_time_ns|3|//12||tTLH, tTHL, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|^
theta_ja_K_W|2|96//150||junction to ambient, by package: SOIC-20W 96, WQFN20 99, QFN20 111, TSSOP-20 150|~

@ onsemi/mc74hc244a | MC74HCT244A | MC74HCT244A?(?![0-9]) | onsemi | octal buffer with 3-state outputs, TTL-level inputs | logic
supply_V|2|4.5//5.5||recommended operating supply voltage|^
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|^
output_max_mA|2|//35||absolute maximum output current of one pin|^
quiescent_uA|4|//4.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, -55 to 25 C|^
input_capacitance_pF|4|//10||Cin, upper limit|^
power_dissipation_capacitance_pF|4|/55/||CPD, per enabled output, VCC = 5 V, 25 C|^
output_high_V|4|3.98//||VOH at VCC = 4.5 V, IOH = -6 mA, -55 to 25 C|^
output_low_V|4|//0.26||VOL at VCC = 4.5 V, IOL = 6 mA, -55 to 25 C|^
propagation_delay_ns|4|//20||tPLH, A to YA or B to YB, VCC = 5 V +-10 %, CL = 50 pF, -55 to 25 C|^
transition_time_ns|4|//12||tTLH, tTHL, VCC = 5 V +-10 %, CL = 50 pF, -55 to 25 C|^
theta_ja_K_W|2|96//150||junction to ambient, by package: SOIC-20W 96, WQFN20 99, QFN20 111, TSSOP-20 150|~

@ onsemi/mc74hc245a | MC74HC245A | MC74HC245A?(?![0-9]) | onsemi | octal bus transceiver | logic
supply_V|3|2.0//6.0||recommended operating supply voltage|^
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|^
quiescent_uA|4|//4.0||ICC, static, VI = VCC or GND, VCC = 6 V, -55 to 25 C|^
input_capacitance_pF|4|//10||Cin, upper limit|^
power_dissipation_capacitance_pF|4|/40/||CPD, per transceiver channel, VCC = 5 V, 25 C|^
output_high_V|4|3.98//||VOH at VCC = 4.5 V, IOH = -6 mA, -55 to 25 C|^
output_low_V|4|//0.26||VOL at VCC = 4.5 V, IOL = 6 mA, -55 to 25 C|^
propagation_delay_ns|4|//15||tPLH, tPHL, A to B or B to A, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|^
transition_time_ns|4|//12||tTLH, tTHL, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|^
theta_ja_K_W|2|96//150||junction to ambient, by package: SOIC-20W 96, WQFN20 99, QFN20 111, TSSOP-20 150|~

@ onsemi/mc74hc245a | MC74HCT245A | MC74HCT245A?(?![0-9]) | onsemi | octal bus transceiver, TTL-level inputs | logic
supply_V|3|4.5//5.5||recommended operating supply voltage|^
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|^
quiescent_uA|5|//4.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, -55 to 25 C|^
input_capacitance_pF|5|//10||Cin, upper limit|^
power_dissipation_capacitance_pF|5|/97/||CPD, per enabled output, VCC = 5 V, 25 C|^
output_low_V|5|//0.26||VOL at VCC = 4.5 V, IOL = 6 mA, -55 to 25 C|^
propagation_delay_ns|5|//22||tPLH, A to B or B to A, VCC = 5 V +-10 %, CL = 50 pF, -55 to 25 C|^
transition_time_ns|5|//12||tTLH, tTHL, VCC = 5 V +-10 %, CL = 50 pF, -55 to 25 C|^
theta_ja_K_W|2|96//150||junction to ambient, by package: SOIC-20W 96, WQFN20 99, QFN20 111, TSSOP-20 150|~

@ onsemi/mc74hc273a | MC74HC273A | MC74HC273A?(?![0-9]) | onsemi | octal D flip-flop with clear | logic
supply_V|2|2.0//6.0||recommended operating supply voltage|^
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|^
quiescent_uA|3|//4.0||ICC, static, VI = VCC or GND, VCC = 6 V, -55 to 25 C|^
input_capacitance_pF|3|//10||Cin, upper limit|^
power_dissipation_capacitance_pF|3|/48/||CPD, per enabled output, VCC = 5 V, 25 C|^
output_high_V|3|3.98//||VOH at VCC = 4.5 V, IOH = -6 mA, -55 to 25 C|^
output_low_V|3|//0.26||VOL at VCC = 4.5 V, IOL = 6 mA, -55 to 25 C|^
propagation_delay_ns|3|//29||tPLH, tPHL, Clock to Q, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|^
transition_time_ns|3|//15||tTLH, tTHL, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|^
theta_ja_K_W|2|96//150||junction to ambient, by package: SOIC-20W 96, WQFN20 99, QFN20 111, TSSOP-20 150|~

@ onsemi/mc74hc273a | MC74HCT273A | MC74HCT273A?(?![0-9]) | onsemi | octal D flip-flop with clear, TTL-level inputs | logic
supply_V|2|4.5//5.5||recommended operating supply voltage|^
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|^
quiescent_uA|5|//4.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, -55 to 25 C|^
output_high_V|5|3.98//||VOH at VCC = 4.5 V, IOH = -4 mA, -55 to 25 C|^
output_low_V|5|//0.26||VOL at VCC = 4.5 V, IOL = 4 mA, -55 to 25 C|^
propagation_delay_ns|6|//25||tPLH, Clock to Q, VCC = 5 V +-10 %, CL = 50 pF, -55 to 25 C|^
transition_time_ns|6|//18||tTLH, tTHL, VCC = 5 V +-10 %, CL = 50 pF, -55 to 25 C|^
theta_ja_K_W|2|96//150||junction to ambient, by package: SOIC-20W 96, WQFN20 99, QFN20 111, TSSOP-20 150|~

@ onsemi/mc74hc32a | MC74HC32A | MC74HC32A?(?![0-9]) | onsemi | quad 2-input OR gate | logic
supply_V|2|2.0//6.0||recommended operating supply voltage|^
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|^
output_max_mA|2|//25||absolute maximum output current of one pin|^
quiescent_uA|3|//1.0||ICC, static, VI = VCC or GND, VCC = 6 V, -55 to 25 C|^
input_capacitance_pF|3|//10||Cin, upper limit|^
power_dissipation_capacitance_pF|3|/20/||CPD, per buffer, VCC = 5 V, 25 C|^
output_high_V|3|3.98//||VOH at VCC = 4.5 V, IOH = -4 mA, -55 to 25 C|^
output_low_V|3|//0.26||VOL at VCC = 4.5 V, IOL = 4 mA, -55 to 25 C|^
propagation_delay_ns|3|//15||tPLH, tPHL, (A or B) to Y, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|^
transition_time_ns|3|//15||tTLH, tTHL, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|^
theta_ja_K_W|2|116//150||junction to ambient, by package: SOIC-14 NB 116, TSSOP-14 150|~

@ onsemi/mc74hc32a | MC74HCT32A | MC74HCT32A?(?![0-9]) | onsemi | quad 2-input OR gate, TTL-level inputs | logic
supply_V|2|4.5//5.5||recommended operating supply voltage|^
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|^
output_max_mA|2|//25||absolute maximum output current of one pin|^
quiescent_uA|4|//1.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, -55 to 25 C|^
input_capacitance_pF|4|//10||Cin, upper limit|^
power_dissipation_capacitance_pF|4|/20/||CPD, per buffer, VCC = 5 V, 25 C|^
output_high_V|4|3.98//||VOH at VCC = 4.5 V, IOH = -4 mA, -55 to 25 C|^
output_low_V|4|//0.26||VOL at VCC = 4.5 V, IOL = 4 mA, -55 to 25 C|^
propagation_delay_ns|4|//15||tPLH, (A or B) to Y, VCC = 5 V +-10 %, CL = 50 pF, -55 to 25 C|^
transition_time_ns|4|//15||tTLH, tTHL, VCC = 5 V +-10 %, CL = 50 pF, -55 to 25 C|^
theta_ja_K_W|2|116//150||junction to ambient, by package: SOIC-14 NB 116, TSSOP-14 150|~

@ onsemi/mc74hc373a | MC74HC373A | MC74HC373A?(?![0-9]) | onsemi | octal transparent latch | logic
supply_V|3|2.0//6.0||recommended operating supply voltage|^
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|^
quiescent_uA|3|//4.0||ICC, static, VI = VCC or GND, VCC = 6 V, -55 to 25 C|^
input_capacitance_pF|4|//10||Cin, upper limit|^
power_dissipation_capacitance_pF|4|/36/||CPD, per enabled output, VCC = 5 V, 25 C|^
output_high_V|3|3.98//||VOH at VCC = 4.5 V, IOH = -6 mA, -55 to 25 C|^
output_low_V|3|//0.26||VOL at VCC = 4.5 V, IOL = 6 mA, -55 to 25 C|^
propagation_delay_ns|4|//25||tPLH, tPHL, Input D to Q, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|^
transition_time_ns|4|//12||tTLH, tTHL, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|^
theta_ja_K_W|2|96//150||junction to ambient, by package: SOIC-20W 96, WQFN20 99, QFN20 111, TSSOP-20 150|~

@ onsemi/mc74hc373a | MC74HCT373A | MC74HCT373A?(?![0-9]) | onsemi | octal transparent latch, TTL-level inputs | logic
supply_V|3|4.5//5.5||recommended operating supply voltage|^
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|^
quiescent_uA|5|//4.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, -55 to 25 C|^
input_capacitance_pF|6|//10||Cin, upper limit|^
power_dissipation_capacitance_pF|6|/65/||CPD, per latch, VCC = 5 V, 25 C|^
output_high_V|5|3.98//||VOH at VCC = 4.5 V, IOH = -6 mA, -55 to 25 C|^
output_low_V|5|//0.26||VOL at VCC = 4.5 V, IOL = 6 mA, -55 to 25 C|^
propagation_delay_ns|6|//28||tPLH, Input D to Q, VCC = 5 V +-10 %, CL = 50 pF, -55 to 25 C|^
transition_time_ns|6|//12||tTLH, tTHL, VCC = 5 V +-10 %, CL = 50 pF, -55 to 25 C|^
theta_ja_K_W|2|96//150||junction to ambient, by package: SOIC-20W 96, WQFN20 99, QFN20 111, TSSOP-20 150|~

@ onsemi/mc74hc374a | MC74HC374A | MC74HC374A?(?![0-9]) | onsemi | octal D flip-flop with 3-state outputs | logic
supply_V|3|2.0//6.0||recommended operating supply voltage|^
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|^
quiescent_uA|3|//4||ICC, static, VI = VCC or GND, VCC = 6 V, -55 to 25 C|^
input_capacitance_pF|4|//10||Cin, upper limit|^
power_dissipation_capacitance_pF|4|/34/||CPD, per enabled output, VCC = 5 V, 25 C|^
output_low_V|3|//0.26||VOL at VCC = 4.5 V, IOL = 6 mA, -55 to 25 C|^
propagation_delay_ns|4|//25||tPLH, tPHL, Input Clock to Q, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|^
transition_time_ns|4|//15||tTLH, tTHL, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|^
theta_ja_K_W|2|96//150||junction to ambient, by package: SOIC-20W 96, WQFN20 99, QFN20 111, TSSOP-20 150|~

@ onsemi/mc74hc374a | MC74HCT374A | MC74HCT374A?(?![0-9]) | onsemi | octal D flip-flop with 3-state outputs, TTL-level inputs | logic
supply_V|3|4.5//5.5||recommended operating supply voltage|^
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|^
power_dissipation_capacitance_pF|6|/58/||CPD, per flip-flop, VCC = 5 V, 25 C|^
output_high_V|5|3.98//||VOH at VCC = 4.5 V, IOH = -6 mA, -55 to 25 C|^
output_low_V|5|//0.26||VOL at VCC = 4.5 V, IOL = 6 mA, -55 to 25 C|^
propagation_delay_ns|6|//30||tPLH, Clock to Q, VCC = 5 V +-10 %, CL = 50 pF, -55 to 25 C|^
transition_time_ns|6|//12||tTLH, tTHL, VCC = 5 V +-10 %, CL = 50 pF, -55 to 25 C|^
quiescent_uA|5|//4.0||ICC, static, per package, VI = VCC or GND, VCC = 5.5 V, -55 to 25 C|~
theta_ja_K_W|2|96//150||junction to ambient, by package: SOIC-20W 96, WQFN20 99, QFN20 111, TSSOP-20 150|~

@ onsemi/mc74hc390a | MC74HC390A | MC74HC390A?(?![0-9]) | onsemi | dual decade counter | logic
supply_V|2|2.0//6.0||recommended operating supply voltage|^
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|^
quiescent_uA|3|//4||ICC, static, VI = VCC or GND, VCC = 6 V, -55 to 25 C|^
power_dissipation_capacitance_pF|4|/35/||CPD, per counter, VCC = 5 V, 25 C|^
output_high_V|3|3.98//||VOH at VCC = 4.5 V, IOH = -4 mA, -55 to 25 C|^
output_low_V|3|//0.26||VOL at VCC = 4.5 V, IOL = 4 mA, -55 to 25 C|^
propagation_delay_ns|3|//24||tPLH, tPHL, Clock A to QA, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|^
transition_time_ns|4|//15||tTLH, tTHL, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|^
theta_ja_K_W|2|118//159||junction to ambient, by package: SOIC-16 126, QFN16 118, TSSOP-16 159|~

@ onsemi/mc74hc393a | MC74HC393A | MC74HC393A?(?![0-9]) | onsemi | dual 4-bit binary counter | logic
supply_V|2|2.0//6.0||recommended operating supply voltage|^
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|^
output_max_mA|2|//25||absolute maximum output current of one pin|^
quiescent_uA|3|//4||ICC, static, VI = VCC or GND, VCC = 6 V, -55 to 25 C|^
input_capacitance_pF|4|//10||Cin, upper limit|^
power_dissipation_capacitance_pF|4|/35/||CPD, per counter, VCC = 5 V, 25 C|^
output_high_V|3|3.98//||VOH at VCC = 4.5 V, IOH = -4 mA, -55 to 25 C|^
output_low_V|3|//0.26||VOL at VCC = 4.5 V, IOL = 4 mA, -55 to 25 C|^
propagation_delay_ns|3|//24||tPLH, tPHL, Clock to Q1, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|^
transition_time_ns|4|//15||tTLH, tTHL, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|^
theta_ja_K_W|2|116//150||junction to ambient, by package: SOIC-14 NB 116, QFN14 130, TSSOP-14 150|~

@ onsemi/mc74hc4020a | MC74HC4020A | MC74HC4020A?(?![0-9]) | onsemi | 14-stage binary counter | logic
supply_V|2|2.0//6.0||recommended operating supply voltage|^
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|^
output_max_mA|2|//25||absolute maximum output current of one pin|^
quiescent_uA|3|//4||ICC, static, VI = VCC or GND, VCC = 6 V, -55 to 25 C|^
input_capacitance_pF|4|//10||Cin, upper limit|^
power_dissipation_capacitance_pF|4|/38/||CPD, per package, VCC = 5 V, 25 C|^
output_high_V|3|3.98//||VOH at VCC = 4.5 V, IOH = -4 mA, -55 to 25 C|^
output_low_V|3|//0.26||VOL at VCC = 4.5 V, IOL = 4 mA, -55 to 25 C|^
propagation_delay_ns|4|//31||tPLH, tPHL, Clock to Q1*, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|^
transition_time_ns|4|//15||tTLH, tTHL, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|^

@ onsemi/mc74hc4040a | MC74HC4040A | (MC|NLV)74HC4040A?(?![0-9]) | onsemi | 12-stage binary counter | logic
supply_V|2|2.0//6.0||recommended operating supply voltage|^
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|^
quiescent_uA|3|//4||ICC, static, VI = VCC or GND, VCC = 6 V, -55 to 25 C|^
input_capacitance_pF|3|//10||Cin, upper limit|^
power_dissipation_capacitance_pF|4|/31/||CPD, per package, VCC = 5 V, 25 C|^
output_high_V|3|3.98//||VOH at VCC = 4.5 V, IOH = -4 mA, -55 to 25 C|^
output_low_V|3|//0.26||VOL at VCC = 4.5 V, IOL = 4 mA, -55 to 25 C|^
propagation_delay_ns|3|//31||tPLH, tPHL, Clock to Q1*, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|^
transition_time_ns|3|//15||tTLH, tTHL, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|^
theta_ja_K_W|2|126//159||junction to ambient, by package: SOIC-16 126, TSSOP-16 159|~

@ onsemi/mc74hc4060a | MC74HC4060A | (MC|NLV)74HC4060A?(?![0-9]) | onsemi | 14-stage binary counter with oscillator | logic
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|^
quiescent_uA|3|//4||ICC, static, VI = VCC or GND, VCC = 6 V, -55 to 25 C|^
input_capacitance_pF|4|//10||Cin, upper limit|^
power_dissipation_capacitance_pF|4|/35/||CPD, per package, VCC = 5 V, 25 C|^
output_high_V|3|3.98//||VOH at VCC = 4.5 V, IOH = -4 mA, -55 to 25 C|^
output_low_V|3|//0.26||VOL at VCC = 4.5 V, IOL = 4 mA, -55 to 25 C|^
propagation_delay_ns|3|//60||tPLH, tPHL, Osc In to Q4*, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|^
transition_time_ns|4|//15||tTLH, tTHL, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|^
theta_ja_K_W|2|126//159||junction to ambient, by package: SOIC-16 126, TSSOP-16 159|~

@ onsemi/mc74hc4538a | MC74HC4538A | (MC|NLV)?74HC4538A?(?![0-9]) | onsemi | dual precision monostable | logic
supply_V|3|2.0//6.0||recommended operating supply voltage|^
supply_abs_max_V|3|//7.0||absolute maximum supply voltage|^
output_max_mA|3|//25||absolute maximum output current of one pin|^
input_capacitance_pF|5|//10||Cin, upper limit|^
power_dissipation_capacitance_pF|5|/150/||CPD, per multivibrator, VCC = 5 V, 25 C|^
output_low_V|4|//0.26||VOL at VCC = 4.5 V, IOL = 4 mA, -55 to 25 C|^
propagation_delay_ns|5|//35||tPLH, tPHL, input A or B to Q, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|^
transition_time_ns|5|//15||tTLH, tTHL, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|^
quiescent_uA|4|//130||ICC, standby, per package, VI = VCC or GND, VCC = 6 V, -55 to 25 C|~
! variant | supply_V | Other makers use the same type number, each with its own figures. | the sheet of onsemi

@ onsemi/mc74hc540a | MC74HC540A | MC74HC540A?(?![0-9]) | onsemi | octal inverting buffer with 3-state outputs | logic
supply_V|2|2.0//6.0||recommended operating supply voltage|^
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|^
quiescent_uA|3|//4||ICC, static, VI = VCC or GND, VCC = 6 V, -55 to 25 C|^
input_capacitance_pF|4|//10||Cin, upper limit|^
power_dissipation_capacitance_pF|4|/35/||CPD, per buffer, VCC = 5 V, 25 C|^
output_high_V|3|3.98//||VOH at VCC = 4.5 V, IOH = -6 mA, -55 to 25 C|^
output_low_V|3|//0.26||VOL at VCC = 4.5 V, IOL = 6 mA, -55 to 25 C|^
propagation_delay_ns|4|//18||tPLH, tPHL, Input A to Output Y, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|^
transition_time_ns|4|//12||tTLH, tTHL, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|^
theta_ja_K_W|2|96//150||junction to ambient, by package: SOIC-20W 96, WQFN20 99, QFN20 111, TSSOP-20 150|~

@ onsemi/mc74hc541a | MC74HC541A | MC74HC541A?(?![0-9]) | onsemi | octal buffer with 3-state outputs | logic
supply_V|3|2.0//6.0||recommended operating supply voltage|^
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|^
quiescent_uA|4|//4||ICC, static, VI = VCC or GND, VCC = 6 V, -55 to 25 C|^
input_capacitance_pF|5|//10||Cin, upper limit|^
output_high_V|4|3.98//||VOH at VCC = 4.5 V, IOH = -6 mA, -55 to 25 C|^
output_low_V|4|//0.26||VOL at VCC = 4.5 V, IOL = 6 mA, -55 to 25 C|^
propagation_delay_ns|5|//18||tPLH, tPHL, Input A to Output Y, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|^
transition_time_ns|5|//12||tTLH, tTHL, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|^
theta_ja_K_W|3|96//150||junction to ambient, by package: SOIC-20W 96, WQFN20 99, QFN20 111, TSSOP-20 150|~

@ onsemi/mc74hc541a | MC74HCT541A | MC74HCT541A?(?![0-9]) | onsemi | octal buffer with 3-state outputs, TTL-level inputs | logic
supply_V|3|4.5//5.5||recommended operating supply voltage|^
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|^
quiescent_uA|6|//4||ICC, static, VI = VCC or GND, VCC = 5.5 V, -55 to 25 C|^
input_capacitance_pF|6|//10||Cin, upper limit|^
power_dissipation_capacitance_pF|6|/55/||CPD, per buffer, VCC = 5 V, 25 C|^
output_high_V|6|3.98//||VOH at VCC = 4.5 V, IOH = -6 mA, -55 to 25 C|^
output_low_V|6|//0.26||VOL at VCC = 4.5 V, IOL = 6 mA, -55 to 25 C|^
propagation_delay_ns|6|//23||tPLH, Input A to Output Y, VCC = 5 V +-10 %, CL = 50 pF, -55 to 25 C|^
transition_time_ns|6|//12||tTLH, tTHL, VCC = 5 V +-10 %, CL = 50 pF, -55 to 25 C|^
theta_ja_K_W|3|96//150||junction to ambient, by package: SOIC-20W 96, WQFN20 99, QFN20 111, TSSOP-20 150|~

@ onsemi/mc74hc573a | MC74HC573A | MC74HC573A?(?![0-9]) | onsemi | octal transparent latch | logic
supply_V|2|2.0//6.0||recommended operating supply voltage|^
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|^
output_max_mA|2|//35||absolute maximum output current of one pin|^
quiescent_uA|3|//4.0||ICC, static, VI = VCC or GND, VCC = 6 V, -55 to 25 C|^
input_capacitance_pF|4|//10||Cin, upper limit|^
output_high_V|3|3.98//||VOH at VCC = 4.5 V, IOH = -6 mA, -55 to 25 C|^
output_low_V|3|//0.26||VOL at VCC = 4.5 V, IOL = 6 mA, -55 to 25 C|^
propagation_delay_ns|4|//30||tPLH, tPHL, D to Q, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|^
transition_time_ns|4|//12||tTLH, tTHL, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|^
theta_ja_K_W|2|96//150||junction to ambient, by package: SOIC-20W 96, WQFN20 99, QFN20 111, TSSOP-20 150|~

@ onsemi/mc74hc573a | MC74HCT573A | MC74HCT573A?(?![0-9]) | onsemi | octal transparent latch, TTL-level inputs | logic
supply_V|2|4.5//5.5||recommended operating supply voltage|^
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|^
output_max_mA|2|//35||absolute maximum output current of one pin|^
quiescent_uA|5|//4.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, -55 to 25 C|^
input_capacitance_pF|6|//10||Cin, upper limit|^
power_dissipation_capacitance_pF|6|/48/||CPD, per enabled output, VCC = 5 V, 25 C|^
output_high_V|5|3.98//||VOH at VCC = 4.5 V, IOH = -6 mA, -55 to 25 C|^
output_low_V|5|//0.26||VOL at VCC = 4.5 V, IOL = 6 mA, -55 to 25 C|^
propagation_delay_ns|6|//30||tPLH, D to Q, VCC = 5 V +-10 %, CL = 50 pF, -55 to 25 C|^
transition_time_ns|6|//12||tTLH, tTHL, VCC = 5 V +-10 %, CL = 50 pF, -55 to 25 C|^
theta_ja_K_W|2|96//150||junction to ambient, by package: SOIC-20W 96, WQFN20 99, QFN20 111, TSSOP-20 150|~

@ onsemi/mc74hc574a | MC74HC574A | MC74HC574A?(?![0-9]) | onsemi | octal D flip-flop with 3-state outputs | logic
supply_V|2|2.0//6.0||recommended operating supply voltage|^
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|^
quiescent_uA|3|//4.0||ICC, static, VI = VCC or GND, VCC = 6 V, -55 to 25 C|^
input_capacitance_pF|4|//10||Cin, upper limit|^
power_dissipation_capacitance_pF|4|/24/||CPD, per enabled output, VCC = 5 V, 25 C|^
output_high_V|3|3.98//||VOH at VCC = 4.5 V, IOH = -6 mA, -55 to 25 C|^
output_low_V|3|//0.26||VOL at VCC = 4.5 V, IOL = 6 mA, -55 to 25 C|^
propagation_delay_ns|4|//32||tPLH, tPHL, Clock to Q, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|^
transition_time_ns|4|//12||tTLH, tTHL, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|^
theta_ja_K_W|2|96//150||junction to ambient, by package: SOIC-20W 96, WQFN20 99, QFN20 111, TSSOP-20 150|~

@ onsemi/mc74hc574a | MC74HCT574A | MC74HCT574A?(?![0-9]) | onsemi | octal D flip-flop with 3-state outputs, TTL-level inputs | logic
supply_V|2|4.5//5.5||recommended operating supply voltage|^
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|^
power_dissipation_capacitance_pF|6|/58/||CPD, per flip-flop, VCC = 5 V, 25 C|^
output_high_V|5|3.98//||VOH at VCC = 4.5 V, IOH = -6 mA, -55 to 25 C|^
output_low_V|5|//0.26||VOL at VCC = 4.5 V, IOL = 6 mA, -55 to 25 C|^
quiescent_uA|5|//4.0||ICC, static, per package, VI = VCC or GND, VCC = 5.5 V, -55 to 25 C|~
theta_ja_K_W|2|96//150||junction to ambient, by package: SOIC-20W 96, WQFN20 99, QFN20 111, TSSOP-20 150|~

@ onsemi/mc74hc589a | MC74HC589A | (MC)?74HC589A?(?![0-9]) | onsemi | 8-bit parallel-in serial-out shift register with latch | logic
supply_V|3|2.0//6.0||recommended operating supply voltage|^
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|^
quiescent_uA|4|//4||ICC, static, VI = VCC or GND, VCC = 6 V, -55 to 25 C|^
input_capacitance_pF|5|//10||Cin, upper limit|^
power_dissipation_capacitance_pF|5|/50/||CPD, per package, VCC = 5 V, 25 C|^
output_high_V|4|3.98//||VOH at VCC = 4.5 V, IOH = -6 mA, -55 to 25 C|^
output_low_V|4|//0.26||VOL at VCC = 4.5 V, IOL = 6 mA, -55 to 25 C|^
propagation_delay_ns|5|//30||tPLH, tPHL, shift clock to QH, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|~
transition_time_ns|5|//12||tTLH, tTHL, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|^
theta_ja_K_W|3|118//159||junction to ambient, by package: SOIC-16 126, QFN16 118, TSSOP-16 159|~
! variant | quiescent_uA | Other makers use the same type number, each with its own figures. | the sheet of onsemi

@ onsemi/mc74hc595a | MC74HC595A | MC74HC595A?(?![0-9]) | onsemi | 8-bit shift register with output latches | logic
supply_V|3|2.0//6.0||recommended operating supply voltage|^
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|^
output_max_mA|3|//35||absolute maximum output current of one pin|^
quiescent_uA|4|//4.0||ICC, static, VI = VCC or GND, VCC = 6 V, -55 to 25 C|^
input_capacitance_pF|5|//10||Cin, upper limit|^
power_dissipation_capacitance_pF|5|/300/||CPD, per package, VCC = 5 V, 25 C|^
output_high_V|4|3.98//||VOH at VCC = 4.5 V, IOH = -6 mA, -55 to 25 C|^
output_low_V|4|//0.26||VOL at VCC = 4.5 V, IOL = 6 mA, -55 to 25 C|^
propagation_delay_ns|5|//28||tPLH, tPHL, latch clock to QA-QH, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|~
transition_time_ns|5|//12||tTLH, tTHL, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|^
theta_ja_K_W|3|118//159||junction to ambient, by package: SOIC-16 126, QFN16 118, TSSOP-16 159|~

@ onsemi/mc74hc595a | MC74HCT595A | (MC)?74HCT595(?!A?F|[0-9]) | onsemi | 8-bit shift register with output latches, TTL-level inputs | logic
supply_V|3|4.5//5.5||recommended operating supply voltage|^
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|^
output_max_mA|3|//35||absolute maximum output current of one pin|^
quiescent_uA|7|//4.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, -55 to 25 C|^
input_capacitance_pF|8|//10||Cin, upper limit|^
power_dissipation_capacitance_pF|8|/300/||CPD, per package, VCC = 5 V, 25 C|^
output_high_V|7|3.98//||VOH at VCC = 4.5 V, IOH = -6 mA, -55 to 25 C|^
output_low_V|7|//0.26||VOL at VCC = 4.5 V, IOL = 6 mA, -55 to 25 C|^
propagation_delay_ns|8|//28||tPLH, tPHL, latch clock to QA-QH, VCC = 4.5 to 5.5 V, CL = 50 pF, -55 to 25 C|~
transition_time_ns|8|//12||tTLH, tTHL, VCC = 5 V +-10 %, CL = 50 pF, -55 to 25 C|^
theta_ja_K_W|3|118//159||junction to ambient, by package: SOIC-16 126, QFN16 118, TSSOP-16 159|~
! variant | quiescent_uA | Other makers use the same type number, each with its own figures. | the sheet of onsemi

@ onsemi/mc74hc597a | MC74HC597A | MC74HC597A?(?![0-9]) | onsemi | 8-bit parallel-in serial-out shift register with latch | logic
supply_V|3|2.0//6.0||recommended operating supply voltage|^
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|^
quiescent_uA|4|//4||ICC, static, VI = VCC or GND, VCC = 6 V, -55 to 25 C|^
input_capacitance_pF|5|//10||Cin, upper limit|^
power_dissipation_capacitance_pF|5|/40/||CPD, per package, VCC = 5 V, 25 C|^
output_high_V|4|3.98//||VOH at VCC = 4.5 V, IOH = -4 mA, -55 to 25 C|^
output_low_V|4|//0.26||VOL at VCC = 4.5 V, IOL = 4 mA, -55 to 25 C|^
propagation_delay_ns|5|//30||tPLH, tPHL, shift clock to QH, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|~
transition_time_ns|5|//15||tTLH, tTHL, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|^
theta_ja_K_W|3|118//159||junction to ambient, by package: SOIC-16 126, QFN16 118, TSSOP-16 159|~

@ onsemi/mc74hc74a | MC74HC74A | MC74HC74A?(?![0-9]) | onsemi | dual D flip-flop | logic
supply_V|3|2.0//6.0||recommended operating supply voltage|^
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|^
quiescent_uA|4|//2.0||ICC, static, VI = VCC or GND, VCC = 6 V, -55 to 25 C|^
input_capacitance_pF|4|//10||Cin, upper limit|^
power_dissipation_capacitance_pF|4|/32/||CPD, per enabled output, VCC = 5 V, 25 C|^
output_high_V|4|3.98//||VOH at VCC = 4.5 V, IOH = -4 mA, -55 to 25 C|^
output_low_V|4|//0.26||VOL at VCC = 4.5 V, IOL = 4 mA, -55 to 25 C|^
propagation_delay_ns|4|//20||tPLH, tPHL, Clock to Q or Q, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|^
transition_time_ns|4|//15||tTLH, tTHL, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|^
theta_ja_K_W|3|116//150||junction to ambient, by package: SOIC-14 NB 116, TSSOP-14 150|~

@ onsemi/mc74hc74a | MC74HCT74A | MC74HCT74A?(?![0-9]) | onsemi | dual D flip-flop, TTL-level inputs | logic
supply_V|3|4.5//5.5||recommended operating supply voltage|^
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|^
quiescent_uA|6|//2.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, -55 to 25 C|^
input_capacitance_pF|6|//10||Cin, upper limit|^
power_dissipation_capacitance_pF|6|/32/||CPD, per enabled output, VCC = 5 V, 25 C|^
output_high_V|6|3.98//||VOH at VCC = 4.5 V, IOH = -4 mA, -55 to 25 C|^
output_low_V|6|//0.26||VOL at VCC = 4.5 V, IOL = 4 mA, -55 to 25 C|^
propagation_delay_ns|6|//24||tPLH, Clock to Q or Q, VCC = 5 V +-10 %, CL = 50 pF, -55 to 25 C|^
transition_time_ns|6|//15||tTLH, tTHL, VCC = 5 V +-10 %, CL = 50 pF, -55 to 25 C|^
theta_ja_K_W|3|116//150||junction to ambient, by package: SOIC-14 NB 116, TSSOP-14 150|~

@ onsemi/mc74hc86a | MC74HC86A | MC74HC86A?(?![0-9]) | onsemi | quad 2-input XOR gate | logic
supply_V|3|2.0//6.0||recommended operating supply voltage|^
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|^
output_max_mA|2|//25||absolute maximum output current of one pin|^
quiescent_uA|3|//1.0||ICC, static, VI = VCC or GND, VCC = 6 V, -55 to 25 C|^
input_capacitance_pF|4|//10||Cin, upper limit|^
power_dissipation_capacitance_pF|4|/33/||CPD, per gate, VCC = 5 V, 25 C|^
output_high_V|3|3.98//||VOH at VCC = 4.5 V, IOH = -4 mA, -55 to 25 C|^
output_low_V|3|//0.26||VOL at VCC = 4.5 V, IOL = 4 mA, -55 to 25 C|^
propagation_delay_ns|4|//20||tPLH, tPHL, (A or B) to Y, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|^
transition_time_ns|4|//15||tTLH, tTHL, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|^
theta_ja_K_W|2|116//150||junction to ambient, by package: SOIC-14 NB 116, QFN14 130, TSSOP-14 150|~

@ onsemi/mc74hc86a | MC74HCT86A | MC74HCT86A?(?![0-9]) | onsemi | quad 2-input XOR gate, TTL-level inputs | logic
supply_V|3|4.5//5.5||recommended operating supply voltage|^
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|^
output_max_mA|2|//25||absolute maximum output current of one pin|^
quiescent_uA|5|//1.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, -55 to 25 C|^
power_dissipation_capacitance_pF|5|/33/||CPD, per gate, VCC = 5 V, 25 C|^
output_high_V|5|3.98//||VOH at VCC = 4.5 V, IOH = -4 mA, -55 to 25 C|^
output_low_V|5|//0.26||VOL at VCC = 4.5 V, IOL = 4 mA, -55 to 25 C|^
propagation_delay_ns|5|//20||tPLH, (A or B) to Y, VCC = 5 V +-10 %, CL = 50 pF, -55 to 25 C|^
transition_time_ns|5|//15||tTLH, tTHL, VCC = 5 V +-10 %, CL = 50 pF, -55 to 25 C|^
theta_ja_K_W|2|116//150||junction to ambient, by package: SOIC-14 NB 116, QFN14 130, TSSOP-14 150|~

@ onsemi/mc74lcx00 | MC74LCX00 | (MC)?74LCX00(?![0-9]) | onsemi | quad 2-input NAND gate | logic
supply_V|3|1.65//5.5||recommended operating supply voltage|^
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|^
output_max_mA|3|//50||absolute maximum output current of one pin|^
quiescent_uA|4|//10||ICC, static, VI = 5.5 V or GND, VCC = 3.6 V, -40 to 85 C|^
input_capacitance_pF|5|/7/||CIN, input capacitance|^
power_dissipation_capacitance_pF|5|/25/||CPD, VCC = 3.3 V, f = 10 MHz|^
output_high_V|4|2.2//||VOH at VCC = 3 V, IOH = -24 mA, -40 to 85 C|^
output_low_V|4|//0.55||VOL at VCC = 3 V, IOL = 24 mA, -40 to 85 C|^
propagation_delay_ns|5|//5.5||tPLH, tPHL, input to output, VCC = 3.0 to 3.6 V, CL = 50 pF, -40 to 85 C|^
theta_ja_K_W|3|116//150||junction to ambient, by package: SOIC-14 NB 116, TSSOP-14 150|~

@ onsemi/mc74lcx04 | MC74LCX04 | (MC)?74LCX04(?![0-9]) | onsemi | hex inverter | logic
supply_V|2|1.65//5.5||recommended operating supply voltage|^
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|^
output_max_mA|2|//50||absolute maximum output current of one pin|^
quiescent_uA|3|//10||ICC, static, VI = 5.5 V or GND, VCC = 3.6 V, -40 to 85 C|^
input_capacitance_pF|4|/7/||CIN, input capacitance|^
power_dissipation_capacitance_pF|4|/25/||CPD, VCC = 3.3 V, f = 10 MHz|^
output_high_V|3|2.2//||VOH at VCC = 3 V, IOH = -24 mA, -40 to 85 C|^
output_low_V|3|//0.55||VOL at VCC = 3 V, IOL = 24 mA, -40 to 85 C|^
propagation_delay_ns|4|1.5//5.2||tPLH, tPHL, input to output, VCC = 3.0 to 3.6 V, CL = 50 pF, -40 to 85 C|^
theta_ja_K_W|2|116//150||junction to ambient, by package: SOIC-14 NB 116, TSSOP-14 150|~

@ onsemi/mc74lcx07 | MC74LCX07 | (MC)?74LCX07(?![0-9]) | onsemi | hex buffer with open-drain outputs | logic
supply_V|3|1.65//5.5||recommended operating supply voltage|^
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|^
output_max_mA|2|//50||absolute maximum output current of one pin|^
quiescent_uA|3|//10||ICC, static, VI = 5.5 V or GND, VCC = 3.6 V, -40 to 85 C|^
input_capacitance_pF|4|/7/||CIN, input capacitance|^
power_dissipation_capacitance_pF|4|/25/||CPD, VCC = 3.3 V, f = 10 MHz|^
output_low_V|3|//0.55||VOL at VCC = 3 V, IOL = 24 mA, -40 to 85 C|^
theta_ja_K_W|2|116//150||junction to ambient, by package: SOIC-14 NB 116, TSSOP-14 150|~

@ onsemi/mc74lcx08 | MC74LCX08 | (MC)?74LCX08(?![0-9]) | onsemi | quad 2-input AND gate | logic
supply_V|3|1.65//5.5||recommended operating supply voltage|^
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|^
output_max_mA|3|//50||absolute maximum output current of one pin|^
quiescent_uA|4|//10||ICC, static, VI = 5.5 V or GND, VCC = 3.6 V, -40 to 85 C|^
input_capacitance_pF|5|/7/||CIN, input capacitance|^
power_dissipation_capacitance_pF|5|/25/||CPD, VCC = 3.3 V, f = 10 MHz|^
output_high_V|4|2.2//||VOH at VCC = 3 V, IOH = -24 mA, -40 to 85 C|^
output_low_V|4|//0.55||VOL at VCC = 3 V, IOL = 24 mA, -40 to 85 C|^
propagation_delay_ns|5|//5.5||tPLH, tPHL, input to output, VCC = 3.0 to 3.6 V, CL = 50 pF, -40 to 85 C|^
theta_ja_K_W|3|116//150||junction to ambient, by package: SOIC-14 NB 116, TSSOP-14 150|~

@ onsemi/mc74lcx125 | MC74LCX125 | (MC)?74LCX125(?![0-9]) | onsemi | quad buffer with 3-state outputs | logic
supply_V|3|1.65//5.5||recommended operating supply voltage|^
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|^
output_max_mA|3|//50||absolute maximum output current of one pin|^
quiescent_uA|4|//10||ICC, static, VI = 5.5 V or GND, VCC = 3.6 V, -40 to 85 C|^
input_capacitance_pF|5|/7/||CIN, input capacitance|^
power_dissipation_capacitance_pF|5|/25/||CPD, VCC = 3.3 V, f = 10 MHz|^
output_high_V|4|2.2//||VOH at VCC = 3 V, IOH = -24 mA, -40 to 85 C|^
output_low_V|4|//0.55||VOL at VCC = 3 V, IOL = 24 mA, -40 to 85 C|^
propagation_delay_ns|4|//6.0||tPLH, tPHL, input to output, VCC = 3.0 to 3.6 V, CL = 50 pF, -40 to 85 C|^
theta_ja_K_W|3|116//150||junction to ambient, by package: SOIC-14 NB 116, TSSOP-14 150|~

@ onsemi/mc74lcx138 | MC74LCX138 | (MC|NLV)?74LCX138(?![0-9]) | onsemi | 3-to-8 decoder | logic
supply_V|4|1.65//5.5||recommended operating supply voltage|^
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|^
output_max_mA|3|//50||absolute maximum output current of one pin|^
quiescent_uA|5|//10||ICC, static, VI = 5.5 V or GND, VCC = 3.6 V, -40 to 85 C|^
input_capacitance_pF|5|/7/||CIN, input capacitance|^
power_dissipation_capacitance_pF|5|/25/||CPD, VCC = 3.3 V, f = 10 MHz|^
output_high_V|4|2.2//||VOH at VCC = 3 V, IOH = -24 mA, -40 to 85 C|^
output_low_V|4|//0.55||VOL at VCC = 3 V, IOL = 24 mA, -40 to 85 C|^
propagation_delay_ns|5|//6.0||tPLH, tPHL, An to On, VCC = 3.0 to 3.6 V, CL = 50 pF, -40 to 85 C|^
theta_ja_K_W|3|114//159||junction to ambient, by package: SOIC-16 126, WQFN-16 114, TSSOP-16 159|~

@ onsemi/mc74lcx14 | MC74LCX14 | (MC)?74LCX14(?![0-9]) | onsemi | hex inverter, Schmitt-trigger inputs | logic
supply_V|3|1.65//5.5||recommended operating supply voltage|^
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|^
output_max_mA|3|//50||absolute maximum output current of one pin|^
quiescent_uA|4|//10||ICC, static, VI = 5.5 V or GND, VCC = 3.6 V, -40 to 85 C|^
input_capacitance_pF|5|/7/||CIN, input capacitance|^
power_dissipation_capacitance_pF|5|/25/||CPD, VCC = 3.3 V, f = 10 MHz|^
output_high_V|4|2.2//||VOH at VCC = 3 V, IOH = -24 mA, -40 to 85 C|^
output_low_V|4|//0.55||VOL at VCC = 3 V, IOL = 24 mA, -40 to 85 C|^
propagation_delay_ns|5|1.5//6.5||tPLH, tPHL, input to output, VCC = 3.0 to 3.6 V, CL = 50 pF, -40 to 85 C|^
theta_ja_K_W|3|116//150||junction to ambient, by package: SOIC-14 NB 116, TSSOP-14 150|~

@ onsemi/mc74lcx244 | MC74LCX244 | (MC|NLV)?74LCX244(?![0-9]) | onsemi | octal buffer with 3-state outputs | logic
supply_V|4|1.65//5.5||recommended operating supply voltage|^
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|^
output_max_mA|3|//50||absolute maximum output current of one pin|^
quiescent_uA|5|//10||ICC, static, VI = 5.5 V or GND, VCC = 3.6 V, -40 to 85 C|^
input_capacitance_pF|6|/7/||CIN, input capacitance|^
power_dissipation_capacitance_pF|6|/25/||CPD, VCC = 3.3 V, f = 10 MHz|^
output_high_V|4|2.2//||VOH at VCC = 3 V, IOH = -24 mA, -40 to 85 C|^
output_low_V|4|//0.55||VOL at VCC = 3 V, IOL = 24 mA, -40 to 85 C|^
propagation_delay_ns|5|//6.5||tPLH, tPHL, input to output, VCC = 3.0 to 3.6 V, CL = 50 pF, -40 to 85 C|^
theta_ja_K_W|3|96//150||junction to ambient, by package: SOIC-20W 96, WQFN20 99, QFN20 111, TSSOP-20 150|~

@ onsemi/mc74lcx245 | MC74LCX245 | (MC|NLV)?74LCX245(?![0-9]) | onsemi | octal bus transceiver | logic
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|^
output_max_mA|3|//50||absolute maximum output current of one pin|^
quiescent_uA|5|//10||ICC, static, VI = 5.5 V or GND, VCC = 3.6 V, -40 to 85 C|^
input_capacitance_pF|6|/7/||CIN, input capacitance|^
power_dissipation_capacitance_pF|6|/25/||CPD, VCC = 3.3 V, f = 10 MHz|^
output_high_V|4|2.2//||VOH at VCC = 3 V, IOH = -24 mA, -40 to 85 C|^
output_low_V|4|//0.55||VOL at VCC = 3 V, IOL = 24 mA, -40 to 85 C|^
propagation_delay_ns|5|//7.0||tPLH, tPHL, data to output, VCC = 3.0 to 3.6 V, CL = 50 pF, -40 to 85 C|^
theta_ja_K_W|3|96//150||junction to ambient, by package: SOIC-20W 96, WQFN20 99, QFN20 111, TSSOP-20 150|~

@ onsemi/mc74lcx32 | MC74LCX32 | (MC)?74LCX32(?![0-9]) | onsemi | quad 2-input OR gate | logic
supply_V|3|1.65//5.5||recommended operating supply voltage|^
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|^
output_max_mA|3|//50||absolute maximum output current of one pin|^
quiescent_uA|4|//10||ICC, static, VI = 5.5 V or GND, VCC = 3.6 V, -40 to 85 C|^
input_capacitance_pF|5|/7/||CIN, input capacitance|^
power_dissipation_capacitance_pF|5|/25/||CPD, VCC = 3.3 V, f = 10 MHz|^
output_high_V|4|2.2//||VOH at VCC = 3 V, IOH = -24 mA, -40 to 85 C|^
output_low_V|4|//0.55||VOL at VCC = 3 V, IOL = 24 mA, -40 to 85 C|^
propagation_delay_ns|5|//5.5||tPLH, tPHL, input to output, VCC = 3.0 to 3.6 V, CL = 50 pF, -40 to 85 C|^
theta_ja_K_W|3|116//150||junction to ambient, by package: SOIC-14 NB 116, TSSOP-14 150|~

@ onsemi/mc74lcx541 | MC74LCX541 | (MC)?74LCX541(?![0-9]) | onsemi | octal buffer with 3-state outputs | logic
supply_V|4|1.65//5.5||recommended operating supply voltage|^
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|^
quiescent_uA|5|//10||ICC, static, VI = 5.5 V or GND, VCC = 3.6 V, -40 to 85 C|^
input_capacitance_pF|6|/7/||CIN, input capacitance|^
power_dissipation_capacitance_pF|6|/25/||CPD, VCC = 3.3 V, f = 10 MHz|^
output_high_V|4|2.2//||VOH at VCC = 3 V, IOH = -24 mA, -40 to 85 C|^
output_low_V|4|//0.55||VOL at VCC = 3 V, IOL = 24 mA, -40 to 85 C|^
propagation_delay_ns|5|//6.5||tPLH, tPHL, input to output, VCC = 3.0 to 3.6 V, CL = 50 pF, -40 to 85 C|^
theta_ja_K_W|3|96//150||junction to ambient, by package: SOIC-20W 96, WQFN20 99, QFN20 111, TSSOP-20 150|~

@ onsemi/mc74lcx573 | MC74LCX573 | (MC|NLV)?74LCX573(?![0-9]) | onsemi | octal transparent latch | logic
supply_V|4|1.65//5.5||recommended operating supply voltage|^
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|^
quiescent_uA|5|//10||ICC, static, VI = 5.5 V or GND, VCC = 3.6 V, -40 to 85 C|^
input_capacitance_pF|6|/7/||CIN, input capacitance|^
power_dissipation_capacitance_pF|6|/25/||CPD, VCC = 3.3 V, f = 10 MHz|^
output_high_V|4|2.2//||VOH at VCC = 3 V, IOH = -24 mA, -40 to 85 C|^
output_low_V|4|//0.55||VOL at VCC = 3 V, IOL = 24 mA, -40 to 85 C|^
propagation_delay_ns|5|//8.0||tPLH, tPHL, Dn to On, VCC = 3.0 to 3.6 V, CL = 50 pF, -40 to 85 C|^
theta_ja_K_W|3|96//150||junction to ambient, by package: SOIC-20W 96, WQFN20 99, QFN20 111, TSSOP-20 150|~

@ onsemi/mc74lcx574 | MC74LCX574 | (MC)?74LCX574(?![0-9]) | onsemi | octal D flip-flop with 3-state outputs | logic
supply_V|3|1.65//5.5||recommended operating supply voltage|^
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|^
output_max_mA|3|//50||absolute maximum output current of one pin|^
quiescent_uA|4|//10||ICC, static, VI = 5.5 V or GND, VCC = 3.6 V, -40 to 85 C|^
input_capacitance_pF|6|/7/||CIN, input capacitance|^
power_dissipation_capacitance_pF|6|/25/||CPD, VCC = 3.3 V, f = 10 MHz|^
output_high_V|4|2.2//||VOH at VCC = 3 V, IOH = -24 mA, -40 to 85 C|^
output_low_V|4|//0.55||VOL at VCC = 3 V, IOL = 24 mA, -40 to 85 C|^
propagation_delay_ns|5|//8.5||tPLH, tPHL, CP to On, VCC = 3.0 to 3.6 V, CL = 50 pF, -40 to 85 C|^
theta_ja_K_W|3|96//150||junction to ambient, by package: SOIC-20W 96, TSSOP-20 150|~

@ onsemi/mc74lcx74 | MC74LCX74 | (MC)?74LCX74(?![0-9]) | onsemi | dual D flip-flop | logic
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|^
output_max_mA|3|//50||absolute maximum output current of one pin|^
quiescent_uA|4|//10||ICC, static, VI = 5.5 V or GND, VCC = 3.6 V, -40 to 85 C|^
input_capacitance_pF|6|/7/||CIN, input capacitance|^
power_dissipation_capacitance_pF|6|/25/||CPD, VCC = 3.3 V, f = 10 MHz|^
output_high_V|4|2.2//||VOH at VCC = 3 V, IOH = -24 mA, -40 to 85 C|^
output_low_V|4|//0.55||VOL at VCC = 3 V, IOL = 24 mA, -40 to 85 C|^
propagation_delay_ns|4|//7.0||tPLH, tPHL, CPn to On, VCC = 3.0 to 3.6 V, CL = 50 pF, -40 to 85 C|^
theta_ja_K_W|3|116//150||junction to ambient, by package: SOIC-14 NB 116, TSSOP-14 150|~

@ onsemi/mc74vhc125 | MC74VHC125 | MC74VHC125(?![0-9]) | onsemi | quad buffer with 3-state outputs | logic
supply_V|4|2.0//5.5||recommended operating supply voltage|^
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|^
output_max_mA|3|//25||absolute maximum output current of one pin|^
quiescent_uA|4|//4.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|^
input_capacitance_pF|5|/4.0/10||CIN, 25 C|^
power_dissipation_capacitance_pF|5|/14/||CPD, VCC = 5 V, 25 C|^
output_high_V|4|3.94//||VOH at VCC = 4.5 V, IOH = -8 mA, 25 C|^
output_low_V|4|//0.36||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C|^
propagation_delay_ns|5|/5.3/7.5||tPLH, tPHL, input to output, VCC = 5 V, CL = 50 pF, 25 C|^
theta_ja_K_W|3|116//150||junction to ambient, by package: SOIC-14 NB 116, TSSOP-14 150|~

@ onsemi/mc74vhc125 | MC74VHCT125A | (MC)?74VHCT125(?!A?[FP]|[0-9]) | onsemi | quad buffer with 3-state outputs, TTL-level inputs | logic
supply_V|4|2.0//5.5||recommended operating supply voltage|^
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|^
output_max_mA|3|//25||absolute maximum output current of one pin|^
quiescent_uA|6|//2.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|^
input_capacitance_pF|7|/4/10||CIN, 25 C|^
power_dissipation_capacitance_pF|7|/14/||CPD, VCC = 5 V, 25 C|^
propagation_delay_ns|7|/5.3/7.5||tPLH, tPHL, input to output, VCC = 5 V, CL = 50 pF, 25 C|^
theta_ja_K_W|3|116//150||junction to ambient, by package: SOIC-14 NB 116, TSSOP-14 150|~
! variant | quiescent_uA | Other makers use the same type number, each with its own figures. | the sheet of onsemi

@ onsemi/mc74vhc14 | MC74VHC14 | MC74VHC14(?![0-9]) | onsemi | hex inverter, Schmitt-trigger inputs | logic
supply_V|3|2.0//5.5||recommended operating supply voltage|^
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|^
output_max_mA|2|//25||absolute maximum output current of one pin|^
quiescent_uA|3|//2.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|^
power_dissipation_capacitance_pF|4|/21/||CPD, VCC = 5 V, 25 C|^
output_high_V|3|3.94//||VOH at VCC = 4.5 V, IOH = -8 mA, 25 C|^
output_low_V|3|//0.36||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C|^
propagation_delay_ns|4|/7.0/10.6||tPLH, tPHL, input to output, VCC = 5 V, CL = 50 pF, 25 C|^
theta_ja_K_W|2|116//150||junction to ambient, by package: SOIC-14 NB 116, TSSOP-14 150|~

@ onsemi/mc74vhc14 | MC74VHCT14A | MC74VHCT14A?(?![0-9]) | onsemi | hex inverter, Schmitt-trigger inputs, TTL-level inputs | logic
supply_V|3|2.0//5.5||recommended operating supply voltage|^
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|^
output_max_mA|2|//25||absolute maximum output current of one pin|^
quiescent_uA|5|//2.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|^
input_capacitance_pF|5|/4/10||CIN, 25 C|^
power_dissipation_capacitance_pF|5|/16/||CPD, VCC = 5 V, 25 C|^
propagation_delay_ns|5|/7.0/9.6||tPLH, tPHL, input to output, VCC = 5 V, CL = 50 pF, 25 C|^
theta_ja_K_W|2|116//150||junction to ambient, by package: SOIC-14 NB 116, TSSOP-14 150|~

@ onsemi/mc74vhc1g07 | MC74VHC1G07 | MC74VHC1G07(?![0-9]) | onsemi | single buffer with open-drain output | logic
supply_V|4|2.0//5.5||recommended operating supply voltage|^
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|^
output_max_mA|3|//25||absolute maximum output current of one pin|^
quiescent_uA|4|//1.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|^
input_capacitance_pF|5|/4.0/10||CIN, 25 C|^
power_dissipation_capacitance_pF|5|/8.0/||CPD, VCC = 5 V, 25 C|^
output_low_V|4|//0.36||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C|^
theta_ja_K_W|3|320//377||junction to ambient, by package: SC-88A 377, SC-74A 320|~

@ onsemi/mc74vhc1g07 | MC74VHC1GT07 | MC74VHC1GT07(?![0-9]) | onsemi | single buffer with open-drain output, TTL-level input | logic
supply_V|4|2.0//5.5||recommended operating supply voltage|^
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|^
output_max_mA|3|//25||absolute maximum output current of one pin|^
quiescent_uA|5|//1.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|^
input_capacitance_pF|5|/4.0/10||CIN, 25 C|^
power_dissipation_capacitance_pF|5|/8.0/||CPD, VCC = 5 V, 25 C|^
output_low_V|5|//0.36||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C|^
theta_ja_K_W|3|320//377||junction to ambient, by package: SC-88A 377, SC-74A 320|~

@ onsemi/mc74vhc1g08 | MC74VHC1G08 | MC74VHC1G08(?![0-9]) | onsemi | single 2-input AND gate | logic
supply_V|4|2.0//5.5||recommended operating supply voltage|^
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|^
output_max_mA|3|//25||absolute maximum output current of one pin|^
quiescent_uA|4|//1.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|^
input_capacitance_pF|5|/4.0/10||CIN, 25 C|^
power_dissipation_capacitance_pF|5|/8.0/||CPD, VCC = 5 V, 25 C|^
output_high_V|4|3.94//||VOH at VCC = 4.5 V, IOH = -8 mA, 25 C|^
output_low_V|4|//0.36||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C|^
propagation_delay_ns|5|/4.2/7.9||tPLH, tPHL, input to output, VCC = 5 V, CL = 50 pF, 25 C|^
theta_ja_K_W|3|154//377||junction to ambient, by package: SC-88A 377, SC-74A 320, SOT-553 324, SOT-953 254, UDFN6 154|~

@ onsemi/mc74vhc1g08 | MC74VHC1GT08 | MC74VHC1GT08(?![0-9]) | onsemi | single 2-input AND gate, TTL-level input | logic
supply_V|4|2.0//5.5||recommended operating supply voltage|^
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|^
output_max_mA|3|//25||absolute maximum output current of one pin|^
quiescent_uA|5|//1.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|^
input_capacitance_pF|5|/4.0/10||CIN, 25 C|^
power_dissipation_capacitance_pF|5|/8.0/||CPD, VCC = 5 V, 25 C|^
output_high_V|5|3.94//||VOH at VCC = 4.5 V, IOH = -8 mA, 25 C|^
output_low_V|5|//0.36||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C|^
propagation_delay_ns|5|/4.2/7.9||tPLH, tPHL, input to output, VCC = 5 V, CL = 50 pF, 25 C|^
theta_ja_K_W|3|154//377||junction to ambient, by package: SC-88A 377, SC-74A 320, SOT-553 324, SOT-953 254, UDFN6 154|~

@ onsemi/mc74vhc1g125 | MC74VHC1G125 | MC74VHC1G125(?![0-9]) | onsemi | single buffer with 3-state output | logic
supply_V|4|2.0//5.5||recommended operating supply voltage|^
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|^
output_max_mA|3|//25||absolute maximum output current of one pin|^
quiescent_uA|4|//1.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|^
input_capacitance_pF|6|/4.0/10||CIN, 25 C|^
power_dissipation_capacitance_pF|6|/8.0/||CPD, VCC = 5 V, 25 C|^
output_high_V|4|3.94//||VOH at VCC = 4.5 V, IOH = -8 mA, 25 C|^
output_low_V|4|//0.36||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C|^
propagation_delay_ns|6|/4.5/7.5||tPLH, tPHL, input to output, VCC = 5 V, CL = 50 pF, 25 C|^
theta_ja_K_W|3|154//377||junction to ambient, by package: SC-88A 377, SC-74A 320, SOT-553 324, SOT-953 254, UDFN6 154|~

@ onsemi/mc74vhc1g125 | MC74VHC1GT125 | MC74VHC1GT125(?![0-9]) | onsemi | single buffer with 3-state output, TTL-level input | logic
supply_V|4|2.0//5.5||recommended operating supply voltage|^
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|^
output_max_mA|3|//25||absolute maximum output current of one pin|^
quiescent_uA|5|//1.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|^
input_capacitance_pF|6|/4.0/10||CIN, 25 C|^
power_dissipation_capacitance_pF|6|/8.0/||CPD, VCC = 5 V, 25 C|^
output_high_V|5|3.94//||VOH at VCC = 4.5 V, IOH = -8 mA, 25 C|^
output_low_V|5|//0.36||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C|^
propagation_delay_ns|6|/4.5/7.5||tPLH, tPHL, input to output, VCC = 5 V, CL = 50 pF, 25 C|^
theta_ja_K_W|3|154//377||junction to ambient, by package: SC-88A 377, SC-74A 320, SOT-553 324, SOT-953 254, UDFN6 154|~

@ onsemi/mc74vhc1g14 | MC74VHC1G14 | MC74VHC1G14(?![0-9]) | onsemi | single inverter, Schmitt-trigger input | logic
supply_V|3|2.0//5.5||recommended operating supply voltage|^
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|^
output_max_mA|3|//25||absolute maximum output current of one pin|^
quiescent_uA|4|//1.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|^
input_capacitance_pF|5|/4.0/10||CIN, 25 C|^
power_dissipation_capacitance_pF|5|/8.0/||CPD, VCC = 5 V, 25 C|^
output_high_V|4|3.94//||VOH at VCC = 4.5 V, IOH = -8 mA, 25 C|^
output_low_V|4|//0.36||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C|^
propagation_delay_ns|5|/5.5/10.6||tPLH, tPHL, input to output, VCC = 5 V, CL = 50 pF, 25 C|^
theta_ja_K_W|3|154//377||junction to ambient, by package: SC-88A 377, SC-74A 320, SOT-953 254, UDFN6 154|~

@ onsemi/mc74vhc1g14 | MC74VHC1GT14 | MC74VHC1GT14(?![0-9]) | onsemi | single inverter, Schmitt-trigger input, TTL-level input | logic
supply_V|3|2.0//5.5||recommended operating supply voltage|^
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|^
output_max_mA|3|//25||absolute maximum output current of one pin|^
quiescent_uA|5|//1.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|^
input_capacitance_pF|5|/4.0/10||CIN, 25 C|^
power_dissipation_capacitance_pF|5|/8.0/||CPD, VCC = 5 V, 25 C|^
output_high_V|5|3.94//||VOH at VCC = 4.5 V, IOH = -8 mA, 25 C|^
output_low_V|5|//0.36||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C|^
propagation_delay_ns|5|/5.5/10.6||tPLH, tPHL, input to output, VCC = 5 V, CL = 50 pF, 25 C|^
theta_ja_K_W|3|154//377||junction to ambient, by package: SC-88A 377, SC-74A 320, SOT-953 254, UDFN6 154|~

@ onsemi/mc74vhc245 | MC74VHC245 | MC74VHC245(?![0-9]) | onsemi | octal bus transceiver | logic
supply_V|3|2.0//5.5||recommended operating supply voltage|^
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|^
output_max_mA|2|//25||absolute maximum output current of one pin|^
quiescent_uA|3|//4.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|^
input_capacitance_pF|4|/4/10||CIN, 25 C|^
power_dissipation_capacitance_pF|4|/21/||CPD, VCC = 5 V, 25 C|^
output_high_V|3|3.94//||VOH at VCC = 4.5 V, IOH = -8 mA, 25 C|^
output_low_V|3|//0.36||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C|^
propagation_delay_ns|4|/5.5/7.5||tPLH, tPHL, A to B or B to A, VCC = 5 V, CL = 50 pF, 25 C|^
theta_ja_K_W|2|96//150||junction to ambient, by package: SOIC-20W 96, TSSOP-20 150|~

@ onsemi/mc74vhc245 | MC74VHCT245A | MC74VHCT245A?(?![0-9]) | onsemi | octal bus transceiver, TTL-level inputs | logic
supply_V|3|4.5//5.5||recommended operating supply voltage|^
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|^
output_max_mA|2|//25||absolute maximum output current of one pin|^
quiescent_uA|5|//4.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|^
input_capacitance_pF|6|/4/10||CIN, 25 C|^
output_high_V|5|3.94//||VOH at VCC = 4.5 V, IOH = -8 mA, 25 C|^
output_low_V|5|//0.36||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C|^
propagation_delay_ns|6|/5.4/8.7||tPLH, tPHL, A to B or B to A, VCC = 5 V, CL = 50 pF, 25 C|^
theta_ja_K_W|2|96//150||junction to ambient, by package: SOIC-20W 96, TSSOP-20 150|~

@ onsemi/mc74vhc595 | MC74VHC595 | MC74VHC595(?![0-9]) | onsemi | 8-bit shift register with output latches | logic
supply_V|4|2.0//5.5||recommended operating supply voltage|^
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|^
output_max_mA|3|//25||absolute maximum output current of one pin|^
input_capacitance_pF|5|/4/10||CIN, 25 C|^
power_dissipation_capacitance_pF|5|/87/||CPD, VCC = 5 V, 25 C|^
output_high_V|4|3.94//||VOH at VCC = 4.5 V, IOH = -8 mA, 25 C|^
output_low_V|4|//0.36||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C|^
propagation_delay_ns|5|/6.9/9.4||tPLH, tPHL, RCK to QA-QH, VCC = 5 V, CL = 50 pF, 25 C|~
quiescent_uA|4|//4.0||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
theta_ja_K_W|3|126//159||junction to ambient, by package: SOIC-16 126, TSSOP-16 159|~

@ onsemi/nc7s00 | NC7S00 | NC7S00(?![0-9]) | onsemi | single 2-input NAND gate | logic
supply_V|3|2.0//6.0||recommended operating supply voltage|^
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|^
quiescent_uA|3|//1.0||ICC, static, 25 C|^
input_capacitance_pF|4|/2/10||CIN, 25 C|^
power_dissipation_capacitance_pF|4|/6/||CPD, VCC = 5 V, 25 C|^
propagation_delay_ns|4|/7.5/20||tPLH, tPHL, input to output, VCC = 4.5 V, CL = 50 pF, 25 C|^
theta_ja_K_W|3|154//377||junction to ambient, by package: SC-74A 320, SC-88A 377, MicroPak 154|~

@ onsemi/nc7s04 | NC7S04 | NC7S04(?![0-9]) | onsemi | single inverter | logic
supply_V|3|2.0//6.0||recommended operating supply voltage|^
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|^
quiescent_uA|4|//1.0||ICC, static, 25 C|^
input_capacitance_pF|4|/2.0/10.0||CIN, 25 C|^
power_dissipation_capacitance_pF|4|/6.0/||CPD, VCC = 5 V, 25 C|^
propagation_delay_ns|4|/7.0/20.0||tPLH, tPHL, input to output, VCC = 4.5 V, CL = 50 pF, 25 C|^
theta_ja_K_W|3|154//377||junction to ambient, by package: SC-74A 320, SC-88A 377, MicroPak 154|~

@ onsemi/nc7s08 | NC7S08 | NC7S08(?![0-9]) | onsemi | single 2-input AND gate | logic
supply_V|3|2.0//6.0||recommended operating supply voltage|^
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|^
quiescent_uA|3|//1.0||ICC, static, 25 C|^
input_capacitance_pF|4|/2/10||CIN, 25 C|^
power_dissipation_capacitance_pF|4|/6/||CPD, VCC = 5 V, 25 C|^
propagation_delay_ns|4|/8/20||tPLH, tPHL, input to output, VCC = 4.5 V, CL = 50 pF, 25 C|^
theta_ja_K_W|3|154//377||junction to ambient, by package: SC-74A 320, SC-88A 377, MicroPak 154|~

@ onsemi/nc7s14 | NC7S14 | NC7S14(?![0-9]) | onsemi | single inverter, Schmitt-trigger input | logic
supply_V|3|2.0//6.0||recommended operating supply voltage|^
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|^
quiescent_uA|3|//1.0||ICC, static, 25 C|^
input_capacitance_pF|4|/2/10||CIN, 25 C|^
power_dissipation_capacitance_pF|4|/7/||CPD, VCC = 5 V, 25 C|^
propagation_delay_ns|4|/8.5/20||tPLH, tPHL, input to output, VCC = 4.5 V, CL = 50 pF, 25 C|^
theta_ja_K_W|3|154//377||junction to ambient, by package: SC-74A 320, SC-88A 377, MicroPak 154|~

@ onsemi/nc7s32 | NC7S32 | NC7S32(?![0-9]) | onsemi | single 2-input OR gate | logic
supply_V|3|2.0//6.0||recommended operating supply voltage|^
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|^
quiescent_uA|3|//1.0||ICC, static, 25 C|^
input_capacitance_pF|4|/2/10||CIN, 25 C|^
power_dissipation_capacitance_pF|4|/6/||CPD, VCC = 5 V, 25 C|^
propagation_delay_ns|4|/8/20||tPLH, tPHL, input to output, VCC = 4.5 V, CL = 50 pF, 25 C|^
theta_ja_K_W|3|154//377||junction to ambient, by package: SC-74A 320, SC-88A 377, MicroPak 154|~

@ onsemi/nc7sp125 | NC7SP125 | NC7SP125(?![0-9]) | onsemi | single buffer with 3-state output | logic
supply_abs_max_V|2|//4.3||absolute maximum supply voltage|^
output_max_mA|2|//50||absolute maximum output current of one pin|^
quiescent_uA|4|//0.9||ICC, static, 25 C|^
input_capacitance_pF|5|/2.0/||CIN, input capacitance|^
theta_ja_K_W|2|154//377||junction to ambient, by package: SC-88A 377, MicroPak 154|~

@ onsemi/nc7sp14 | NC7SP14 | NC7SP14(?![0-9]) | onsemi | single inverter, Schmitt-trigger input | logic
supply_abs_max_V|2|//4.3||absolute maximum supply voltage|^
output_max_mA|2|//50||absolute maximum output current of one pin|^
quiescent_uA|4|//0.9||ICC, static, 25 C|^
input_capacitance_pF|4|/2.0/||CIN, input capacitance|^
theta_ja_K_W|2|154//377||junction to ambient, by package: SC-88A 377, MicroPak 154|~

@ onsemi/nc7sv04 | NC7SV04 | NC7SV04(?![0-9]) | onsemi | single inverter | logic
supply_abs_max_V|2|//4.3||absolute maximum supply voltage|^
output_max_mA|2|//50||absolute maximum output current of one pin|^
quiescent_uA|4|//0.9||ICC, static, 25 C|^
input_capacitance_pF|4|/2.0/||CIN, input capacitance|^
theta_ja_K_W|2|154//377||junction to ambient, by package: SC-88A 377, MicroPak 154|~

@ onsemi/nc7sz00 | NC7SZ00 | NC7SZ00(?![0-9]) | onsemi | single 2-input NAND gate | logic
supply_V|2|1.65//5.5||recommended operating supply voltage|^
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|^
quiescent_uA|4|//2||ICC, static, 25 C|^
input_capacitance_pF|5|/4/||CIN, input capacitance|^
power_dissipation_capacitance_pF|5|/24/||CPD, VCC = 3.3 V, 25 C|^
output_high_V|4|2.30/2.68/||VOH at VCC = 3 V, IOH = -24 mA, 25 C|^
output_low_V|4|/0.22/0.55||VOL at VCC = 3 V, IOL = 24 mA, 25 C|^
theta_ja_K_W|3|154//377||junction to ambient, by package: SC-74A 320, SC-88A 377, MicroPak 154, MicroPak2 154|~

@ onsemi/nc7sz02 | NC7SZ02 | NC7SZ02(?![0-9]) | onsemi | single 2-input NOR gate | logic
supply_V|2|1.65//5.5||recommended operating supply voltage|^
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|^
quiescent_uA|4|//2.0||ICC, static, 25 C|^
input_capacitance_pF|5|/4/||CIN, input capacitance|^
power_dissipation_capacitance_pF|5|/23/||CPD, VCC = 3.3 V, 25 C|^
output_high_V|4|2.30/2.68/||VOH at VCC = 3 V, IOH = -24 mA, 25 C|^
output_low_V|4|/0.22/0.55||VOL at VCC = 3 V, IOL = 24 mA, 25 C|^
theta_ja_K_W|3|154//377||junction to ambient, by package: SC-74A 320, SC-88A 377, MicroPak 154, MicroPak2 154|~

@ onsemi/nc7sz04 | NC7SZ04 | NC7SZ04(?![0-9]) | onsemi | single inverter | logic
supply_V|2|1.65//5.5||recommended operating supply voltage|^
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|^
quiescent_uA|4|//2.0||ICC, static, 25 C|^
input_capacitance_pF|5|/4/||CIN, input capacitance|^
power_dissipation_capacitance_pF|5|/20/||CPD, VCC = 3.3 V, 25 C|^
output_high_V|4|2.30/2.68/||VOH at VCC = 3 V, IOH = -24 mA, 25 C|^
output_low_V|4|/0.22/0.55||VOL at VCC = 3 V, IOL = 24 mA, 25 C|^
theta_ja_K_W|3|154//377||junction to ambient, by package: SC-74A 320, SC-88A 377, MicroPak 154, MicroPak2 154|~

@ onsemi/nc7sz05 | NC7SZ05 | NC7SZ05(?![0-9]) | onsemi | single inverter with open-drain output | logic
supply_V|2|1.65//5.50||recommended operating supply voltage|^
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|^
quiescent_uA|4|//2||ICC, static, 25 C|^
input_capacitance_pF|4|/4.0/||CIN, input capacitance|^
power_dissipation_capacitance_pF|4|/3.6/||CPD, VCC = 3.3 V, 25 C|^
output_low_V|4|/0.22/0.55||VOL at VCC = 3 V, IOL = 24 mA, 25 C|^
theta_ja_K_W|3|154//377||junction to ambient, by package: SC-74A 320, SC-88A 377, MicroPak 154, MicroPak2 154|~

@ onsemi/nc7sz08 | NC7SZ08 | NC7SZ08(?![0-9]) | onsemi | single 2-input AND gate | logic
supply_V|2|1.65//5.50||recommended operating supply voltage|^
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|^
quiescent_uA|4|//2||ICC, static, 25 C|^
input_capacitance_pF|5|/4/||CIN, input capacitance|^
power_dissipation_capacitance_pF|5|/20/||CPD, VCC = 3.3 V, 25 C|^
output_high_V|4|2.40/2.68/||VOH at VCC = 3 V, IOH = -24 mA, 25 C|^
output_low_V|4|/0.22/0.55||VOL at VCC = 3 V, IOL = 24 mA, 25 C|^
propagation_delay_ns|5|/3.3/5.2||tPLH, tPHL, input to output, VCC = 3.3 V, CL = 50 pF, 25 C|^
theta_ja_K_W|3|154//377||junction to ambient, by package: SC-74A 320, SC-88A 377, MicroPak 154, MicroPak2 154|~

@ onsemi/nc7sz125 | NC7SZ125 | NC7SZ125(?![0-9]) | onsemi | single buffer with 3-state output | logic
supply_V|3|1.65//5.50||recommended operating supply voltage|^
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|^
quiescent_uA|4|//2||ICC, static, 25 C|^
input_capacitance_pF|5|/4/||CIN, input capacitance|^
power_dissipation_capacitance_pF|5|/17/||CPD, VCC = 3.3 V, 25 C|^
output_high_V|4|2.30/2.68/||VOH at VCC = 3 V, IOH = -24 mA, 25 C|^
output_low_V|4|/0.22/0.55||VOL at VCC = 3 V, IOL = 24 mA, 25 C|^
propagation_delay_ns|5|/3.2/5.7||tPLH, tPHL, input to output, VCC = 3.3 V, CL = 50 pF, 25 C|^

@ onsemi/nc7sz126 | NC7SZ126 | NC7SZ126(?![0-9]) | onsemi | single buffer with 3-state output, active-high enable | logic
supply_V|3|1.65//5.5||recommended operating supply voltage|^
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|^
quiescent_uA|4|//2||ICC, static, 25 C|^
input_capacitance_pF|5|/4/||CIN, input capacitance|^
power_dissipation_capacitance_pF|5|/17/||CPD, VCC = 3.3 V, 25 C|^
output_high_V|4|2.30/2.68/||VOH at VCC = 3 V, IOH = -24 mA, 25 C|^
output_low_V|4|/0.22/0.55||VOL at VCC = 3 V, IOL = 24 mA, 25 C|^
propagation_delay_ns|5|/3.2/5.7||tPLH, tPHL, input to output, VCC = 3.3 V, CL = 50 pF, 25 C|^

@ onsemi/nc7sz14 | NC7SZ14 | NC7SZ14(?![0-9]) | onsemi | single inverter, Schmitt-trigger input | logic
supply_V|3|1.65//5.5||recommended operating supply voltage|^
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|^
quiescent_uA|4|//1.0||ICC, static, 25 C|^
input_capacitance_pF|4|/4/||CIN, input capacitance|^
power_dissipation_capacitance_pF|4|/24/||CPD, VCC = 3.3 V, 25 C|^
output_high_V|4|2.30/2.68/||VOH at VCC = 3 V, IOH = -24 mA, 25 C|^
output_low_V|4|/0.22/0.55||VOL at VCC = 3 V, IOL = 24 mA, 25 C|^
propagation_delay_ns|4|/4.4/7.2||tPLH, tPHL, input to output, VCC = 3.3 V, CL = 50 pF, 25 C|^
theta_ja_K_W|3|154//377||junction to ambient, by package: SC-74A 320, SC-88A 377, MicroPak 154, MicroPak2 154|~

@ onsemi/nc7sz157 | NC7SZ157 | NC7SZ157(?![0-9]) | onsemi | single 2-to-1 multiplexer | logic
supply_V|3|1.65//5.5||recommended operating supply voltage|^
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|^
quiescent_uA|4|//1.0||ICC, static, 25 C|^
input_capacitance_pF|5|/2/||CIN, input capacitance|^
power_dissipation_capacitance_pF|5|/14/||CPD, VCC = 3.3 V, 25 C|^
output_high_V|4|2.30//||VOH at VCC = 3 V, IOH = -24 mA, 25 C|^
output_low_V|4|/0.22/0.55||VOL at VCC = 3 V, IOL = 24 mA, 25 C|^
propagation_delay_ns|5|/3.2/4.6||tPLH, tPHL, In to Z, VCC = 3.3 V, CL = 50 pF, 25 C|~
theta_ja_K_W|3|154//377||junction to ambient, by package: SC-88 377, MicroPak 154, MicroPak2 154|~

@ onsemi/nc7sz175 | NC7SZ175 | NC7SZ175(?![0-9]) | onsemi | single D flip-flop with clear | logic
supply_V|3|1.65//5.5||recommended operating supply voltage|^
quiescent_uA|4|//1.0||ICC, static, 25 C|^
output_high_V|4|2.3/2.68/||VOH at VCC = 3 V, IOH = -24 mA, 25 C|^
output_low_V|4|/0.22/0.55||VOL at VCC = 3 V, IOL = 24 mA, 25 C|^
propagation_delay_ns|5|/3.4/5.5||tPLH, tPHL, CP to Q, VCC = 3.3 V, CL = 50 pF, 25 C|^
theta_ja_K_W|3|154//377||junction to ambient, by package: SC-88 377, MicroPak 154|~

@ onsemi/nc7sz18 | NC7SZ18 | NC7SZ18(?![0-9]) | onsemi | single 1-of-2 demultiplexer with 3-state output | logic
supply_V|3|1.65//5.5||recommended operating supply voltage|^
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|^
quiescent_uA|4|//1||ICC, static, 25 C|^
input_capacitance_pF|5|/2.5/||CIN, input capacitance|^
power_dissipation_capacitance_pF|5|/16.0/||CPD, VCC = 3.3 V, 25 C|^
output_high_V|4|2.30//||VOH at VCC = 3 V, IOH = -24 mA, 25 C|^
output_low_V|4|/0.22/0.55||VOL at VCC = 3 V, IOL = 24 mA, 25 C|^
propagation_delay_ns|5|/3.4/4.9||tPLH, tPHL, A to Y0 or Y1, VCC = 3.3 V, CL = 50 pF, 25 C|^
theta_ja_K_W|3|154//377||junction to ambient, by package: SC-88 377, MicroPak 154, MicroPak2 154|~

@ onsemi/nc7sz19 | NC7SZ19 | NC7SZ19(?![0-9]) | onsemi | single 1-of-2 decoder | logic
supply_V|3|1.65//5.50||recommended operating supply voltage|^
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|^
output_max_mA|3|//50||absolute maximum output current of one pin|^
quiescent_uA|4|//1||ICC, static, 25 C|^
input_capacitance_pF|4|/2.3/||CIN, input capacitance|^
power_dissipation_capacitance_pF|4|/10.5/||CPD, VCC = 3.3 V, 25 C|^
output_high_V|4|2.30//||VOH at VCC = 3 V, IOH = -24 mA, 25 C|^
output_low_V|4|/0.22/0.55||VOL at VCC = 3 V, IOL = 24 mA, 25 C|^
propagation_delay_ns|4|/3.2/5.1||tPLH, tPHL, A or /E to output, VCC = 3.3 V, CL = 50 pF, 25 C|^
theta_ja_K_W|3|154//377||junction to ambient, by package: SC-88 377, MicroPak 154, MicroPak2 154|~

@ onsemi/nc7sz32 | NC7SZ32 | NC7SZ32(?![0-9]) | onsemi | single 2-input OR gate | logic
supply_V|3|1.65//5.50||recommended operating supply voltage|^
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|^
output_max_mA|3|//50||absolute maximum output current of one pin|^
quiescent_uA|4|//2.0||ICC, static, 25 C|^
input_capacitance_pF|5|/4/||CIN, input capacitance|^
power_dissipation_capacitance_pF|5|/20/||CPD, VCC = 3.3 V, 25 C|^
output_high_V|4|2.30/2.68/||VOH at VCC = 3 V, IOH = -24 mA, 25 C|^
output_low_V|4|/0.22/0.55||VOL at VCC = 3 V, IOL = 24 mA, 25 C|^
propagation_delay_ns|5|/3.0/5.2||tPLH, tPHL, input to output, VCC = 3.3 V, CL = 50 pF, 25 C|^
theta_ja_K_W|3|154//377||junction to ambient, by package: SC-74A 320, SC-88A 377, MicroPak 154, MicroPak2 154|~

@ onsemi/nc7sz58 | NC7SZ58 | NC7SZ58(?![0-9]) | onsemi | single configurable 2-input gate | logic
supply_V|6|1.65//5.5||recommended operating supply voltage|^
supply_abs_max_V|6|//6.5||absolute maximum supply voltage|^
quiescent_uA|7|//1||ICC, static, 25 C|^
input_capacitance_pF|8|/2/||CIN, input capacitance|^
power_dissipation_capacitance_pF|8|/14/||CPD, VCC = 3.3 V, 25 C|^
output_high_V|7|2.30/2.68/||VOH at VCC = 3 V, IOH = -24 mA, 25 C|^
output_low_V|7|/0.22/0.55||VOL at VCC = 3 V, IOL = 24 mA, 25 C|^
propagation_delay_ns|8|/4.2/6.0||tPLH, tPHL, input to output, VCC = 3.3 V, CL = 50 pF, 25 C|^
theta_ja_K_W|6|154//377||junction to ambient, by package: SC70 377, MicroPak 154, MicroPak2 154|~

@ onsemi/nc7sz74 | NC7SZ74 | NC7SZ74(?![0-9]) | onsemi | single D flip-flop with preset and clear | logic
supply_V|3|1.65//5.50||recommended operating supply voltage|^
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|^
output_max_mA|2|//50||absolute maximum output current of one pin|^
quiescent_uA|3|//1||ICC, static, 25 C|^
input_capacitance_pF|5|/3/||CIN, input capacitance|^
propagation_delay_ns|4|/3.4/7.0||tPLH, tPHL, CK to Q, VCC = 3.3 V, CL = 50 pF, 25 C
theta_ja_K_W|3|232//250||junction to ambient, by package: US8 250, MicroPak 232|~

@ onsemi/nc7sz86 | NC7SZ86 | NC7SZ86(?![0-9]) | onsemi | single 2-input XOR gate | logic
supply_V|3|1.65//5.5||recommended operating supply voltage|^
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|^
output_max_mA|3|//50||absolute maximum output current of one pin|^
quiescent_uA|4|//2||ICC, static, 25 C|^
input_capacitance_pF|5|/4/||CIN, input capacitance|^
power_dissipation_capacitance_pF|5|/25/||CPD, VCC = 3.3 V, 25 C|^
output_high_V|4|2.30/2.68/||VOH at VCC = 3 V, IOH = -24 mA, 25 C|^
output_low_V|4|/0.22/0.55||VOL at VCC = 3 V, IOL = 24 mA, 25 C|^
propagation_delay_ns|5|/3.5/6.2||tPLH, tPHL, input to output, VCC = 3.3 V, CL = 50 pF, 25 C|^
theta_ja_K_W|3|154//377||junction to ambient, by package: SC-74A 320, SC-88A 377, MicroPak 154, MicroPak2 154|~

@ onsemi/nc7szu04 | NC7SZU04 | NC7SZU04(?![0-9]) | onsemi | single unbuffered inverter | logic
supply_V|2|1.65//5.5||recommended operating supply voltage|^
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|^
output_max_mA|2|//50||absolute maximum output current of one pin|^
quiescent_uA|4|//2||ICC, static, 25 C|^
input_capacitance_pF|5|/4.5/||CIN, input capacitance|^
power_dissipation_capacitance_pF|5|/6.3/||CPD, VCC = 3.3 V, 25 C|^
output_high_V|4|2.3/2.5/||VOH at VCC = 3 V, IOH = -24 mA, 25 C|^
output_low_V|4|/0.38/0.55||VOL at VCC = 3 V, IOL = 24 mA, 25 C|^
theta_ja_K_W|3|154//377||junction to ambient, by package: SOT-23 320, SC-88A 377, MicroPak 154, MicroPak2 154|~

@ onsemi/nc7wz04 | NC7WZ04 | NC7WZ04(?![0-9]) | onsemi | dual inverter | logic
supply_V|3|1.65//5.5||recommended operating supply voltage|^
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|^
quiescent_uA|4|//1||ICC, static, 25 C|^
input_capacitance_pF|5|/2.5/||CIN, input capacitance|^
power_dissipation_capacitance_pF|5|/9/||CPD, VCC = 3.3 V, 25 C|^
output_high_V|4|2.30/2.62/||VOH at VCC = 3 V, IOH = -24 mA, 25 C|^
output_low_V|4|/0.24/0.55||VOL at VCC = 3 V, IOL = 24 mA, 25 C|^
theta_ja_K_W|3|154//377||junction to ambient, by package: SC-88 377, MicroPak 154, MicroPak2 154|~

@ onsemi/nc7wz07 | NC7WZ07 | NC7WZ07(?![0-9]) | onsemi | dual buffer with open-drain output | logic
supply_V|3|1.65//5.5||recommended operating supply voltage|^
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|^
output_max_mA|3|//50||absolute maximum output current of one pin|^
quiescent_uA|4|//1||ICC, static, 25 C|^
input_capacitance_pF|4|/2.5/||CIN, input capacitance|^
power_dissipation_capacitance_pF|4|/3/||CPD, VCC = 3.3 V, 25 C|^
output_low_V|4|/0.24/0.55||VOL at VCC = 3 V, IOL = 24 mA, 25 C|^
theta_ja_K_W|3|154//377||junction to ambient, by package: SC-88 377, MicroPak 154, MicroPak2 154|~

@ onsemi/nc7wz08 | NC7WZ08 | NC7WZ08(?![0-9]) | onsemi | dual 2-input AND gate | logic
supply_V|3|1.65//5.5||recommended operating supply voltage|^
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|^
output_max_mA|3|//50||absolute maximum output current of one pin|^
quiescent_uA|4|//1||ICC, static, 25 C|^
input_capacitance_pF|5|/2.5/||CIN, input capacitance|^
power_dissipation_capacitance_pF|5|/14.5/||CPD, VCC = 3.3 V, 25 C|^
output_high_V|4|2.4/2.68/||VOH at VCC = 3 V, IOH = -24 mA, 25 C|^
output_low_V|4|/0.22/0.55||VOL at VCC = 3 V, IOL = 24 mA, 25 C|^
propagation_delay_ns|5|/3.2/4.8||tPLH, tPHL, input to output, VCC = 3.3 V, CL = 50 pF, 25 C|^
theta_ja_K_W|3|232//250||junction to ambient, by package: US8 250, MicroPak 232|~

@ onsemi/nc7wz125 | NC7WZ125 | NC7WZ125(?![0-9]) | onsemi | dual buffer with 3-state output | logic
supply_V|3|1.65//5.5||recommended operating supply voltage|^
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|^
quiescent_uA|4|//1||ICC, static, 25 C|^
input_capacitance_pF|5|/2.5/||CIN, input capacitance|^
output_low_V|4|/0.22/0.55||VOL at VCC = 3 V, IOL = 24 mA, 25 C|^
theta_ja_K_W|3|232//250||junction to ambient, by package: US8 250, MicroPak 232|~

@ onsemi/nc7wz126 | NC7WZ126 | NC7WZ126(?![0-9]) | onsemi | dual buffer with 3-state output, active-high enable | logic
supply_V|3|1.65//5.5||recommended operating supply voltage|^
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|^
quiescent_uA|4|//1||ICC, static, 25 C|^
input_capacitance_pF|5|/2.5/||CIN, input capacitance|^
theta_ja_K_W|3|232//250||junction to ambient, by package: US8 250, MicroPak 232|~

@ onsemi/nc7wz14 | NC7WZ14 | NC7WZ14(?![0-9]) | onsemi | dual inverter, Schmitt-trigger input | logic
supply_V|3|1.65//5.50||recommended operating supply voltage|^
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|^
output_max_mA|3|//50||absolute maximum output current of one pin|^
quiescent_uA|4|//1.0||ICC, static, 25 C|^
input_capacitance_pF|5|/2.5/||CIN, input capacitance|^
output_low_V|4|/0.24/0.55||VOL at VCC = 3 V, IOL = 24 mA, 25 C|^
propagation_delay_ns|5|/4.0/6.0||tPLH, tPHL, input to output, VCC = 3.3 V, CL = 50 pF, 25 C|^
theta_ja_K_W|3|154//377||junction to ambient, by package: SC-88 377, MicroPak 154, MicroPak2 154|~

@ onsemi/nc7wz16 | NC7WZ16 | NC7WZ16(?![0-9]) | onsemi | dual buffer | logic
supply_V|3|1.65//5.50||recommended operating supply voltage|^
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|^
quiescent_uA|4|//1.0||ICC, static, 25 C|^
input_capacitance_pF|5|/2.5/||CIN, input capacitance|^
power_dissipation_capacitance_pF|5|/10/||CPD, VCC = 3.3 V, 25 C|^
output_high_V|4|2.30/2.62/||VOH at VCC = 3 V, IOH = -24 mA, 25 C|^
output_low_V|4|/0.24/0.55||VOL at VCC = 3 V, IOL = 24 mA, 25 C|^
propagation_delay_ns|5|/3.0/4.6||tPLH, tPHL, input to output, VCC = 3.3 V, CL = 50 pF, 25 C|^
theta_ja_K_W|3|154//377||junction to ambient, by package: SC-88 377, MicroPak 154, MicroPak2 154|~

@ onsemi/nc7wz17 | NC7WZ17 | NC7WZ17(?![0-9]) | onsemi | dual buffer, Schmitt-trigger input | logic
supply_V|3|1.65//5.50||recommended operating supply voltage|^
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|^
output_max_mA|3|//50||absolute maximum output current of one pin|^
quiescent_uA|4|//1||ICC, static, 25 C|^
input_capacitance_pF|5|/2.5/||CIN, input capacitance|^
power_dissipation_capacitance_pF|5|/10.0/||CPD, VCC = 3.3 V, 25 C|^
output_low_V|4|/0.24/0.55||VOL at VCC = 3 V, IOL = 24 mA, 25 C|^
propagation_delay_ns|5|/4.3/6.6||tPLH, tPHL, input to output, VCC = 3.3 V, CL = 50 pF, 25 C|^
theta_ja_K_W|3|154//377||junction to ambient, by package: SC-88 377, MicroPak 154, MicroPak2 154|~

@ onsemi/nc7wz241 | NC7WZ241 | NC7WZ241(?![0-9]) | onsemi | dual buffer with 3-state output | logic
supply_V|3|1.65//5.5||recommended operating supply voltage|^
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|^
quiescent_uA|4|//1||ICC, static, 25 C|^
input_capacitance_pF|5|/2.5/||CIN, input capacitance|^
theta_ja_K_W|3|232//250||junction to ambient, by package: US8 250, MicroPak 232|~

@ onsemi/nc7wz32 | NC7WZ32 | NC7WZ32(?![0-9]) | onsemi | dual 2-input OR gate | logic
supply_V|3|1.65//5.5||recommended operating supply voltage|^
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|^
quiescent_uA|4|//1||ICC, static, 25 C|^
input_capacitance_pF|5|/2.5/||CIN, input capacitance|^
power_dissipation_capacitance_pF|5|/14/||CPD, VCC = 3.3 V, 25 C|^
output_high_V|4|2.3/2.68/||VOH at VCC = 3 V, IOH = -24 mA, 25 C|^
output_low_V|4|/0.22/0.55||VOL at VCC = 3 V, IOL = 24 mA, 25 C|^
theta_ja_K_W|3|232//250||junction to ambient, by package: US8 250, MicroPak 232|~

@ onsemi/nl17sz07 | NL17SZ07 | NL17SZ07(?![0-9]) | onsemi | single buffer with open-drain output | logic
supply_V|4|1.65//5.5||recommended operating supply voltage|^
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|^
output_max_mA|3|//50||absolute maximum output current of one pin|^
quiescent_uA|4|//1.0||ICC, static, 25 C|^
input_capacitance_pF|5|/2.5/||CIN, input capacitance|^
output_low_V|4|/0.38/0.55||VOL at VCC = 3 V, IOL = 24 mA, 25 C|^
theta_ja_K_W|3|154//377||junction to ambient, by package: SC-88A 377, SC-74A 320, SOT-553 324, SOT-953 254, UDFN6 154|~

@ onsemi/nl17sz08 | NL17SZ08 | NL17SZ08(?![0-9]) | onsemi | single 2-input AND gate | logic
supply_V|4|1.65//5.5||recommended operating supply voltage|^
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|^
output_max_mA|3|//50||absolute maximum output current of one pin|^
quiescent_uA|4|//1.0||ICC, static, 25 C|^
input_capacitance_pF|5|/2.5/||CIN, input capacitance|^
power_dissipation_capacitance_pF|5|/9/||CPD, VCC = 3.3 V, 25 C|^
output_high_V|4|2.3/2.5/||VOH at VCC = 3 V, IOH = -24 mA, 25 C|^
output_low_V|4|/0.38/0.55||VOL at VCC = 3 V, IOL = 24 mA, 25 C|^
theta_ja_K_W|3|154//377||junction to ambient, by package: SC-88A 377, SC-74A 320, SOT-553 324, SOT-953 254, UDFN6 154|~

@ onsemi/nl17sz125 | NL17SZ125 | NL17SZ125(?![0-9]) | onsemi | single buffer with 3-state output | logic
supply_V|4|1.65//5.5||recommended operating supply voltage|^
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|^
output_max_mA|3|//50||absolute maximum output current of one pin|^
quiescent_uA|4|//1.0||ICC, static, 25 C|^
input_capacitance_pF|5|/2.5/||CIN, input capacitance|^
power_dissipation_capacitance_pF|5|/9/||CPD, VCC = 3.3 V, 25 C|^
output_high_V|4|2.3/2.5/||VOH at VCC = 3 V, IOH = -24 mA, 25 C|^
output_low_V|4|/0.38/0.55||VOL at VCC = 3 V, IOL = 24 mA, 25 C|^
theta_ja_K_W|3|154//377||junction to ambient, by package: SC-88A 377, SC-74A 320, SOT-553 324, SOT-953 254, UDFN6 154|~

@ onsemi/nl17sz14 | NL17SZ14 | NL17SZ14(?![0-9]) | onsemi | single inverter, Schmitt-trigger input | logic
supply_V|3|1.65//5.5||recommended operating supply voltage|^
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|^
output_max_mA|3|//50||absolute maximum output current of one pin|^
quiescent_uA|4|//1.0||ICC, static, 25 C|^
input_capacitance_pF|5|/2.5/||CIN, input capacitance|^
power_dissipation_capacitance_pF|5|/9/||CPD, VCC = 3.3 V, 25 C|^
output_high_V|4|2.3/2.5/||VOH at VCC = 3 V, IOH = -24 mA, 25 C|^
output_low_V|4|/0.38/0.55||VOL at VCC = 3 V, IOL = 24 mA, 25 C|^
theta_ja_K_W|3|254//377||junction to ambient, by package: SC-88A 377, SC-74A 320, SOT-553 324, SOT-953 254|~

@ onsemi/nl17sz17 | NL17SZ17 | NL17SZ17(?![0-9]) | onsemi | single buffer, Schmitt-trigger input | logic
supply_V|3|1.65//5.5||recommended operating supply voltage|^
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|^
output_max_mA|3|//50||absolute maximum output current of one pin|^
quiescent_uA|4|//1.0||ICC, static, 25 C|^
input_capacitance_pF|5|/2.5/||CIN, input capacitance|^
power_dissipation_capacitance_pF|5|/9/||CPD, VCC = 3.3 V, 25 C|^
output_high_V|4|2.3/2.5/||VOH at VCC = 3 V, IOH = -24 mA, 25 C|^
output_low_V|4|/0.38/0.55||VOL at VCC = 3 V, IOL = 24 mA, 25 C|^
theta_ja_K_W|3|254//377||junction to ambient, by package: SC-88A 377, SC-74A 320, SOT-553 324, SOT-953 254|~

@ onsemi/nl27wz07 | NL27WZ07 | NL27WZ07(?![0-9]) | onsemi | dual buffer with open-drain output | logic
supply_V|4|1.65//5.5||recommended operating supply voltage|^
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|^
output_max_mA|3|//50||absolute maximum output current of one pin|^
quiescent_uA|4|//1.0||ICC, static, 25 C|^
input_capacitance_pF|5|/2.5/||CIN, input capacitance|^
theta_ja_K_W|3|154//377||junction to ambient, by package: SC-88 377, SC-74 320, UDFN6 154|~

@ onsemi/nl27wz14 | NL27WZ14 | NL27WZ14(?![0-9]) | onsemi | dual inverter, Schmitt-trigger input | logic
supply_V|3|1.65//5.5||recommended operating supply voltage|^
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|^
output_max_mA|2|//50||absolute maximum output current of one pin|^
quiescent_uA|4|//1||ICC, static, 25 C|^
input_capacitance_pF|4|/2.5/||CIN, input capacitance|^
power_dissipation_capacitance_pF|4|/11/||CPD, VCC = 3.3 V, 25 C|^
theta_ja_K_W|2|154//377||junction to ambient, by package: SC-88 377, SC-74 320, UDFN6 154|~

@ onsemi/nl27wz16 | NL27WZ16 | NL27WZ16(?![0-9]) | onsemi | dual buffer | logic
supply_V|3|1.65//5.5||recommended operating supply voltage|^
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|^
output_max_mA|3|//50||absolute maximum output current of one pin|^
quiescent_uA|4|//1.0||ICC, static, 25 C|^
input_capacitance_pF|4|/2.5/||CIN, input capacitance|^
power_dissipation_capacitance_pF|4|/11/||CPD, VCC = 3.3 V, 25 C|^
output_high_V|4|2.3/2.5/||VOH at VCC = 3 V, IOH = -24 mA, 25 C|^
output_low_V|4|/0.38/0.55||VOL at VCC = 3 V, IOL = 24 mA, 25 C|^
theta_ja_K_W|3|154//377||junction to ambient, by package: SC-88 377, SC-74 320, UDFN6 154|~

@ onsemi/nl27wz17 | NL27WZ17 | NL27WZ17(?![0-9]) | onsemi | dual buffer, Schmitt-trigger input | logic
supply_V|3|1.65//5.5||recommended operating supply voltage|^
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|^
output_max_mA|3|//50||absolute maximum output current of one pin|^
quiescent_uA|4|//1||ICC, static, 25 C|^
input_capacitance_pF|5|/2.5/||CIN, input capacitance|^
power_dissipation_capacitance_pF|5|/11/||CPD, VCC = 3.3 V, 25 C|^
theta_ja_K_W|3|154//377||junction to ambient, by package: SC-88 377, SC-74 320, UDFN6 154|~

@ ti/sn74aup1t00 | SN74AUP1T00 | (SN)?74AUP1T00(?![0-9]) | Texas Instruments | single 2-input NAND gate, low-voltage input levels (level translation) | logic
supply_V|4|2.3//3.6||recommended operating supply voltage|~
supply_abs_max_V|4|//4.6||absolute maximum supply voltage|~
quiescent_uA|5|//0.5||ICC, static, VI = 3.6 V or GND, IO = 0, VCC = 2.3 to 3.6 V, 25 C|~
input_capacitance_pF|5|/1.5/||Ci, VI = VCC or GND, VCC = 3.3 V, 25 C|~
power_dissipation_capacitance_pF|7|/5/||Cpd, VCC = 3.3 V, f = 10 MHz, 25 C|~
output_low_V|5|//0.44||VOL at VCC = 3 V, IOL = 4 mA, 25 C|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74aup1t04 | SN74AUP1T04 | (SN)?74AUP1T04(?![0-9]) | Texas Instruments | single inverter, low-voltage input levels (level translation) | logic
supply_V|4|2.3//3.6||recommended operating supply voltage|~
supply_abs_max_V|4|//4.6||absolute maximum supply voltage|~
quiescent_uA|5|//0.5||ICC, static, VI = 3.6 V or GND, IO = 0, VCC = 2.3 to 3.6 V, 25 C|~
input_capacitance_pF|5|/1.5/||Ci, VI = VCC or GND, VCC = 3.3 V, 25 C|~
power_dissipation_capacitance_pF|7|/5/||Cpd, VCC = 3.3 V, f = 10 MHz, 25 C|~
output_low_V|5|//0.44||VOL at VCC = 3 V, IOL = 4 mA, 25 C|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74aup1t08 | SN74AUP1T08 | (SN)?74AUP1T08(?![0-9]) | Texas Instruments | single 2-input AND gate, low-voltage input levels (level translation) | logic
supply_V|4|2.3//3.6||recommended operating supply voltage|~
supply_abs_max_V|4|//4.6||absolute maximum supply voltage|~
quiescent_uA|5|//0.5||ICC, static, VI = 3.6 V or GND, IO = 0, VCC = 2.3 to 3.6 V, 25 C|~
input_capacitance_pF|5|/1.5/||Ci, VI = VCC or GND, VCC = 3.3 V, 25 C|~
power_dissipation_capacitance_pF|7|/5/||Cpd, VCC = 3.3 V, f = 10 MHz, 25 C|~
output_low_V|5|//0.44||VOL at VCC = 3 V, IOL = 4 mA, 25 C|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74aup1t17 | SN74AUP1T17 | (SN)?74AUP1T17(?![0-9]) | Texas Instruments | single Schmitt-trigger buffer, low-voltage input levels (level translation) | logic
supply_V|4|2.3//3.6||recommended operating supply voltage|~
supply_abs_max_V|3|//4.6||absolute maximum supply voltage|~
quiescent_uA|4|//0.5||ICC, static, VI = 3.6 V or GND, IO = 0, VCC = 2.3 to 3.6 V, 25 C|~
input_capacitance_pF|5|/1.5/||Ci, VI = VCC or GND, VCC = 3.3 V, 25 C|~
power_dissipation_capacitance_pF|6|/5/||Cpd, VCC = 3.3 V, f = 10 MHz, 25 C|~
output_low_V|4|//0.44||VOL at VCC = 3 V, IOL = 4 mA, 25 C|~
theta_ja_K_W|4|/280/||junction to ambient, package DCK 280|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74aup1t87 | SN74AUP1T87 | (SN)?74AUP1T87(?![0-9]) | Texas Instruments | single 2-input XNOR gate, low-voltage input levels (level translation) | logic
supply_V|4|2.3//3.6||recommended operating supply voltage|~
supply_abs_max_V|4|//4.6||absolute maximum supply voltage|~
quiescent_uA|5|//0.5||ICC, static, VI = 3.6 V or GND, IO = 0, VCC = 2.3 to 3.6 V, 25 C|~
input_capacitance_pF|5|/1.5/||Ci, VI = VCC or GND, VCC = 3.3 V, 25 C|~
power_dissipation_capacitance_pF|7|/5/||Cpd, VCC = 3.3 V, f = 10 MHz, 25 C|~
output_low_V|5|//0.44||VOL at VCC = 3 V, IOL = 4 mA, 25 C|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74aup1t97 | SN74AUP1T97 | (SN)?74AUP1T97(?!L6X)(?![0-9]) | Texas Instruments | configurable multiple-function gate, low-voltage input levels (level translation) | logic
supply_V|4|2.3//3.6||recommended operating supply voltage|~
supply_abs_max_V|4|//4.6||absolute maximum supply voltage|~
quiescent_uA|6|//0.5||ICC, static, VI = 3.6 V or GND, IO = 0, VCC = 2.3 to 3.6 V, 25 C|~
input_capacitance_pF|6|/1.5/||Ci, VI = VCC or GND, VCC = 3.3 V, 25 C|~
power_dissipation_capacitance_pF|7|/5/||Cpd, VCC = 3.3 V, f = 10 MHz, 25 C|~
output_low_V|6|//0.44||VOL at VCC = 3 V, IOL = 4 mA, 25 C|~
theta_ja_K_W|5|165//340||junction to ambient, by package: DBV 165, DCK 259, DRY 340, DSF 300|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74ac7541 | SN74AC7541 | (SN)?74AC7541(?![0-9]) | Texas Instruments | octal buffer with Schmitt-trigger inputs, 3-state | logic
supply_V|4|1.5//6||recommended operating supply voltage|~
supply_abs_max_V|4|//7||absolute maximum supply voltage|~
quiescent_uA|5|//20||ICC, static, VI = VCC or GND, IO = 0, VCC = 5.5 V|~
input_capacitance_pF|5|/9/||CI, VI = VCC or GND, VCC = 5 V|~
power_dissipation_capacitance_pF|5|/60/||CPD, per channel, VCC = 5 V, f = 1 MHz|~
output_low_V|5|//0.5||VOL at VCC = 4.5 V, IOL = 24 mA|~
theta_ja_K_W|5|67.7//126.2||junction to ambient, by package: DGS 123.5, PW 126.2, RKS 67.7|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74cbtlv3253 | SN74CBTLV3253 | (SN)?74CBTLV3253(?![0-9]) | Texas Instruments | dual 4-to-1 bus switch, low voltage | logic
supply_V|4|2.3//3.6||recommended operating supply voltage|~
supply_abs_max_V|4|//4.6||absolute maximum supply voltage|~
quiescent_uA|5|//10||ICC, static, VI = VCC or GND, IO = 0, VCC = 3.6 V|~
input_capacitance_pF|5|/3/||Ci, control inputs, VI = 3 V or 0|~
switch_on_ohm|5|/5/7||ron, VCC = 3 V, VI = 0, II = 64 mA|~
theta_ja_K_W|5|78.4//129.9||junction to ambient, by package: D 102.5, DBQ 116.6, P 123.1, PW 129.1, RGY 78.4, DYY 129.9, BQB 88.1|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74abt273 | SN74ABT273 | (SN)?74ABT273A?(?![0-9]) | Texas Instruments | octal D flip-flop with clear, BiCMOS | logic
supply_V|3|4.5//5.5||recommended operating supply voltage|~
supply_abs_max_V|2|//7||absolute maximum supply voltage|~
supply_A|3|/24/30|1e-3|ICC, outputs low, VCC = 5.5 V, IO = 0|~
supply_max_A|3|/24/30|1e-3|ICC, outputs low, VCC = 5.5 V, IO = 0, the busiest state of the sheet|~
input_capacitance_pF|3|/7/||Ci, VI = 2.5 V or 0.5 V, 25 C|~
theta_ja_K_W|2|67//128||junction to ambient, by package: DB 115, DW 97, N 67, PW 128|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74abt16245a | SN74ABT16245A | (SN)?74ABT16245A?(?![0-9]) | Texas Instruments | 16-bit bus transceiver, 3-state, BiCMOS | logic
supply_V|4|4.5//5.5||recommended operating supply voltage|~
supply_abs_max_V|3|//7||absolute maximum supply voltage|~
supply_A|5|//32|1e-3|ICC, outputs low, VCC = 5.5 V, IO = 0|~
supply_max_A|5|//32|1e-3|ICC, outputs low, VCC = 5.5 V, IO = 0, the busiest state of the sheet|~
supply_min_A|5|//2|1e-3|ICC, outputs high or disabled, VCC = 5.5 V, IO = 0|~
input_capacitance_pF|5|/3/||Ci, control inputs, VI = 2.5 V or 0.5 V, 25 C|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74abt16543 | SN74ABT16543 | (SN)?74ABT16543(?![0-9]) | Texas Instruments | 16-bit registered bus transceiver, 3-state, BiCMOS | logic
supply_V|5|4.5//5.5||recommended operating supply voltage|~
supply_abs_max_V|5|//7||absolute maximum supply voltage|~
supply_A|6|//35|1e-3|ICC, outputs low, VCC = 5.5 V, IO = 0|~
supply_max_A|6|//35|1e-3|ICC, outputs low, VCC = 5.5 V, IO = 0, the busiest state of the sheet|~
supply_min_A|6|//2|1e-3|ICC, outputs high or disabled, VCC = 5.5 V, IO = 0|~
input_capacitance_pF|6|/3/||Ci, control inputs, VI = 2.5 V or 0.5 V, 25 C|~
theta_ja_K_W|5|74//81||junction to ambient, by package: DGG 81, DL 74|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/ts5a3157 | TS5A3157 | TS5A3157(?![0-9]) | Texas Instruments | SPDT analog switch | logic
supply_V|5|1.65//5.5||recommended operating supply voltage|~
supply_abs_max_V|4|//6||absolute maximum supply voltage; package YZP: 6.5 V|~
quiescent_uA|7|/2.5/5||I+, switch on or off, VI = V+ or GND, V+ = 5.5 V, 25 C|~
input_capacitance_pF|7|/2.8/||CI, digital input, V+ = 5 V, 25 C|~
io_off_capacitance_pF|7|/5.5/||switch off, NO, NC, V+ = 5 V, 25 C|~
io_on_capacitance_pF|7|/17.5/||switch on, COM, V+ = 5 V, 25 C|~
theta_ja_K_W|5|132//286.4||junction to ambient, by package: DBV 258.2, DCK 286.4, YZP 132|~

@ ti/ts5a23166 | TS5A23166 | TS5A23166(?![0-9]) | Texas Instruments | dual SPST analog switch, 0.9 ohm | logic
supply_V|4|1.65//5.5||recommended operating supply voltage|~
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|~
quiescent_uA|5|/0.01/0.1||I+, switch on or off, VI = V+ or GND, V+ = 5.5 V, 25 C|~
input_capacitance_pF|5|/2/||CI, digital input, V+ = 5 V, 25 C|~
switch_on_ohm|4|/0.75/0.9||ron, V+ = 4.5 V, VNO = 2.5 V, ICOM = -100 mA, 25 C|~
io_off_capacitance_pF|5|/19/||switch off, NO, V+ = 5 V, 25 C|~
io_on_capacitance_pF|5|/35.5/||switch on, COM, V+ = 5 V, 25 C|~
theta_ja_K_W|4|99.7//212.2||junction to ambient, by package: DCU 212.2, YZP 99.9, YZT 99.7|~

@ ti/ts5a3160 | TS5A3160 | TS5A3160(?![0-9]) | Texas Instruments | SPDT analog switch, 0.9 ohm | logic
supply_V|4|1.65//5.5||recommended operating supply voltage|~
supply_abs_max_V|4|//6.5||absolute maximum supply voltage|~
quiescent_uA|6|/10/50|1e-3|I+, VI = V+ or GND, V+ = 5.5 V, 25 C|~
input_capacitance_pF|6|/2/||CI, digital input, V+ = 5 V, 25 C|~
switch_on_ohm|5|/0.7/0.9||ron, V+ = 4.5 V, VNO or VNC = 2.5 V, ICOM = -100 mA, 25 C|~
io_off_capacitance_pF|6|/18/||switch off, NC, NO, V+ = 5 V, 25 C|~
io_on_capacitance_pF|6|/55/||switch on, COM, V+ = 5 V, 25 C|~
theta_ja_K_W|4|165//259||junction to ambient, by package: DBV 165, DCK 259|~

@ ti/sn74ls247 | SN74LS247 | (SN|DM|HD)?74LS247(?![0-9]) | Texas Instruments | BCD to seven-segment decoder, open-collector outputs | logic
supply_V|9|4.75/5/5.25||recommended operating supply voltage|~
supply_abs_max_V|9|//7||absolute maximum supply voltage|~
supply_A|9|/7/|1e-3|ICC, VCC = MAX, outputs open, all inputs at 4.5 V, typical at 5 V and 25 C|~
supply_max_A|9|//13|1e-3|ICC, VCC = MAX, outputs open, all inputs at 4.5 V|~
output_voltage_max_V|9|//15||off-state output voltage, recommended operating conditions|~
propagation_delay_ns|9|//100||turn-on and turn-off time, A to segment, VCC = 5 V, CL = 15 pF, 25 C|~
% Revised March 1988

@ ti/txu0102 | TXU0102 | TXU0102(?![0-9]) | Texas Instruments | 2-bit fixed-direction level translator | logic
supply_V|6|1.08//5.5||recommended operating supply voltages VCCA, VCCB|~
supply_abs_max_V|5|//6.5||absolute maximum supply voltage|~
quiescent_uA|8|//2.5||ICCA + ICCB, static, VI = VCCI or GND, IO = 0, VCCA = VCCB = 1.1 to 5.5 V, 25 C|~
input_capacitance_pF|8|/2.75/||Ci of the control input, VCCA = VCCB = 3.3 V, 25 C|~

@ ti/txb0102 | TXB0102 | TXB0102(?![0-9]) | Texas Instruments | 2-bit push-pull level translator, automatic direction | logic
supply_V|5|1.2//3.6||recommended operating supply voltage VCCA|~
supply_b_V|5|1.65//5.5||recommended operating supply voltage VCCB|~
quiescent_uA|7|//8||ICCA + ICCB, static, VI = VCCI or GND, IO = 0, VCCA = 1.4 to 3.6 V, VCCB = 1.65 to 5.5 V|~
input_capacitance_pF|6|/2.5/||Ci of OE, 25 C|~
supply_abs_max_V|4|//4.6||absolute maximum supply voltage VCCA; VCCB: 6.5 V|~

@ ti/lsf0101 | LSF0101 | LSF0101(?![0-9]) | Texas Instruments | 1-bit open-drain level translator, automatic direction | logic
supply_V|4|0//5.5||recommended reference voltages Vref_A, Vref_B, EN|~
quiescent_uA|5|/6/||ICC, Vref_B = VEN = 5.5 V, Vref_A = 4.5 V, IO = 0|~
input_capacitance_pF|5|/11/||CI of Vref_A, Vref_B, EN, VI = 3 V or 0|~
io_off_capacitance_pF|5|/4/6||Cio(off), VEN = 0 V|~
io_on_capacitance_pF|5|/10.5/12.5||Cio(on), VEN = 3 V|~
theta_ja_K_W|4|294.4//407.0||junction to ambient, by package: DTQ 294.4, DRY 407.0|~

@ ti/tca9511a | TCA9511A | TCA9511A(?![0-9]) | Texas Instruments | hot-swap I2C bus buffer | logic
supply_V|4|2.3//5.5||recommended supply voltage|~
supply_abs_max_V|4|//7||absolute maximum supply voltage|~
supply_A|5|/2.5/4.5|1e-3|ICC, VCC = 5.5 V, SDAIN = SCLIN = 0 V|~
supply_max_A|5|//4.5|1e-3|ICC, VCC = 5.5 V, SDAIN = SCLIN = 0 V|~

@ ti/tca9617a | TCA9617A | TCA9617A(?![0-9]) | Texas Instruments | I2C bus repeater with level shift | logic
supply_V|4|2.2//5.5||recommended supply voltage VCCB; VCCA is 0.8 V to VCCB|~
supply_abs_max_V|4|//6.5||absolute maximum supply voltage|~
supply_A|5|/4.5/7|1e-3|ICC of VCCB, both channels high|~
supply_max_A|5|/5.7/8.1|1e-3|ICC of VCCB, both channels low, VCCB = 5.5 V|~
theta_ja_K_W|5|/171.5/||junction to ambient, package DGK 171.5|~

@ ti/sn74cbtlv3245a | SN74CBTLV3245A | (SN)?74CBTLV3245A(?![0-9]) | Texas Instruments | 8-bit bus switch | logic
supply_V|6|2.3//3.6||recommended operating supply voltage|~
supply_abs_max_V|6|//4.6||absolute maximum supply voltage|~
quiescent_uA|7|//20||ICC, static, VCC = 3.6 V, IO = 0, VI = VCC or GND|~
input_capacitance_pF|7|/4/||Ci of the control inputs, VI = 3 V or 0|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74cbtlv3251 | SN74CBTLV3251 | (SN)?74CBTLV3251(?![0-9]) | Texas Instruments | 8-channel bus-switch multiplexer | logic
supply_V|4|2.3//3.6||recommended operating supply voltage|~
supply_abs_max_V|4|//4.6||absolute maximum supply voltage|~
quiescent_uA|5|//10||ICC, static, VCC = 3.6 V, IO = 0, VI = VCC or GND|~
input_capacitance_pF|5|/3/||Ci of the control inputs, VI = 3 V or 0|~
theta_ja_K_W|4|77.73//129.1||junction to ambient, by package: D 102.7, DBQ 116.6, DGV 120, PW 129.1, RGY 77.73|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/txb0104 | TXB0104 | TXB0104(?![0-9]) | Texas Instruments | 4-bit push-pull level translator, automatic direction | logic
supply_V|6|1.2//3.6||recommended operating supply voltage VCCA|^
supply_b_V|6|1.65//5.5||recommended operating supply voltage VCCB|^
quiescent_uA|7|//10||ICCA + ICCB, static, VI = VCCI or GND, IO = 0, VCCA = 1.4 to 3.6 V, VCCB = 1.65 to 5.5 V|^

@ ti/txb0108 | TXB0108 | TXB0108(?![0-9]) | Texas Instruments | 8-bit push-pull level translator, automatic direction | logic
supply_V|5|1.2//3.6||recommended operating supply voltage VCCA|^
supply_b_V|5|1.65//5.5||recommended operating supply voltage VCCB|^
quiescent_uA|6|//10||ICCA + ICCB, static, VI = VCCI or GND, IO = 0, VCCA = 1.4 to 3.6 V, VCCB = 1.65 to 5.5 V|~

@ ti/txs0102 | TXS0102 | TXS0102(?![0-9]) | Texas Instruments | 2-bit open-drain level translator, automatic direction | logic
supply_V|5|1.65//3.6||recommended operating supply voltage VCCA|^
supply_b_V|5|2.3//5.5||recommended operating supply voltage VCCB|^
quiescent_uA|6|//14.4||ICCA + ICCB, static, VI = VCCI or GND, IO = 0, VCCA = 1.65 V to VCCB, VCCB = 2.3 to 5.5 V|^
input_capacitance_pF|6|/2.5/3.5||Ci of OE, VCCA = VCCB = 3.3 V|^
theta_ja_K_W|5|105.8//239.8||junction to ambient, by package: DCU 239.8, DQE 229.6, DCT 168.5, DTT 219.8, YZP 105.8, DQM 212.8|~

@ ti/txs0104e | TXS0104E | TXS0104E?(?![0-9]) | Texas Instruments | 4-bit open-drain level translator, automatic direction | logic
quiescent_uA|10|//14.4||ICCA + ICCB, static, IO = 0, VCCA = 1.65 V to VCCB, VCCB = 2.3 to 5.5 V|^

@ ti/txs0108e | TXS0108E | TXS0108E?(?![0-9]) | Texas Instruments | 8-bit open-drain level translator, automatic direction | logic
supply_V|6|1.4//3.6||recommended operating supply voltage VCCA|^
supply_b_V|6|1.65//5.5||recommended operating supply voltage VCCB|^
quiescent_uA|7|//8||ICCA + ICCB, static, VI = VCCI or GND, IO = 0, VCCA = 1.5 to 3.6 V, VCCB = 2.3 to 5.5 V|^

@ ti/uln2003b | ULN2003B | ULN2003B(?![0-9]) | Texas Instruments | seven Darlington low-side drivers with clamp diodes, 50 V, low leakage | driver:logic
iout_max_A|4|//500|1e-3|absolute maximum collector current of one channel, peak|^
sw_abs_max_V|4|//50||absolute maximum collector-emitter voltage|^
vce_sat_V|5|/1/1.3||VCE(sat), II = 350 uA, IC = 200 mA, 25 C|^
input_capacitance_pF|5|/15/25||Ci, VI = 0, f = 1 MHz|^
theta_ja_K_W|4|49.6//105.5||junction to ambient, by package: PW 105.5, D 81.2, N 49.6|~
# The part has no supply pin: its loss is the saturation voltage times the load current.

@ ti/tca9534 | TCA9534 | TCA9534(?![0-9A]) | Texas Instruments | 8-bit I2C port expander without pull-ups | port expander
supply_V|5|1.65//5.5||recommended operating supply voltage
supply_A|7|/22/|1e-6|ICC, operating mode, I/O = inputs, fSCL = 400 kHz, no load, VCC = 5.5 V|^
supply_max_A|7|//40|1e-6|ICC, operating mode, I/O = inputs, fSCL = 400 kHz, no load, VCC = 5.5 V|^
input_capacitance_pF|7|/3/8||Ci of SCL|^
theta_ja_K_W|6|92.2//122||junction to ambient, by package: PW 122, DW 92.2|~
! condition | supply_A supply_max_A | The current follows the supply: 22 uA typ (40 uA max) at 5.5 V, 11 (30) uA at 3.6 V, 8 (19) uA at 2.7 V, with a 400 kHz clock. | 5.5 V

@ ti/tca9534a | TCA9534A | TCA9534A(?![0-9]) | Texas Instruments | 8-bit I2C port expander without pull-ups, second address range | port expander
supply_V|5|1.65//5.5||recommended operating supply voltage
supply_A|7|/22/|1e-6|ICC, operating mode, I/O = inputs, fSCL = 400 kHz, no load, VCC = 5.5 V|^
supply_max_A|7|//40|1e-6|ICC, operating mode, I/O = inputs, fSCL = 400 kHz, no load, VCC = 5.5 V|^
input_capacitance_pF|7|/3/8||Ci of SCL|^
theta_ja_K_W|6|92.2//122||junction to ambient, by package: PW 122, DW 92.2|~
! condition | supply_A supply_max_A | The current follows the supply: 22 uA typ (40 uA max) at 5.5 V, 11 (30) uA at 3.6 V, 8 (19) uA at 2.7 V, with a 400 kHz clock. | 5.5 V

@ ti/tca9535 | TCA9535 | TCA9535(?![0-9]) | Texas Instruments | 16-bit I2C port expander without pull-ups | port expander
supply_V|6|1.65//5.5||recommended operating supply voltage
supply_A|7|/22/|1e-6|ICC, operating mode, I/O = inputs, fSCL = 400 kHz, no load, VCC = 5.5 V|^
supply_max_A|7|//40|1e-6|ICC, operating mode, I/O = inputs, fSCL = 400 kHz, no load, VCC = 5.5 V|^
input_capacitance_pF|7|/3/8||CI of SCL|^
theta_ja_K_W|6|43.6//108.8||junction to ambient, by package: PW 108.8, DB 92.9, RTW 43.6, RGE 48.4|~
! condition | supply_A supply_max_A | The current follows the supply: 22 uA typ (40 uA max) at 5.5 V, 11 (30) uA at 3.6 V, 8 (19) uA at 2.7 V, with a 400 kHz clock. | 5.5 V

@ ti/tca9555 | TCA9555 | TCA9555(?![0-9]) | Texas Instruments | 16-bit I2C port expander with pull-ups | port expander
supply_V|5|1.65//5.5||recommended operating supply voltage
supply_A|7|/22/40|1e-6|ICC, operating mode, I/O = inputs, fSCL = 400 kHz, no load, VCC = 5.5 V|^
supply_max_A|7|/1.1/1.5|1e-3|ICC, standby, all 16 I/O as inputs held at GND (each draws its pull-up current), VCC = 5.5 V|^
input_capacitance_pF|7|/3/8||CI of SCL|^
theta_ja_K_W|6|43.6//108.8||junction to ambient, by package: PW 108.8, DB 92.9, RTW 43.6, RGE 48.4|~
! condition | supply_A supply_max_A | Each I/O has an internal pull-up: 22 uA typ (40 uA max) in operation with inputs at VCC, 1.1 mA typ (1.5 mA max) with all inputs at GND, both at 5.5 V. | the operating mode as the nominal value and all inputs low as the high end

@ ti/sn74ls06 | SN74LS06 | (SN|DM|HD)?74LS06(?![0-9]) | Texas Instruments | hex inverter, open collector, 30 V outputs | logic
supply_V|4|4.5/5/5.5||recommended operating supply voltage
supply_A|5|//60|1e-3|ICCL, VCC = MAX, all outputs low|^
supply_min_A|5|//18|1e-3|ICCH, VCC = MAX, all outputs high|^
theta_ja_K_W|5|50.2//97.4||junction to ambient, by package: D 85.8, DB 97.4, N 50.2, NS 82.8|~

@ ti/sn74ls07 | SN74LS07 | (SN|DM|HD)?74LS07(?![0-9]) | Texas Instruments | hex buffer, open collector, 30 V outputs | logic
supply_V|4|4.75/5/5.25||recommended operating supply voltage
supply_A|5|//45|1e-3|ICCL, VCC = MAX, all outputs low|^
supply_min_A|5|//14|1e-3|ICCH, VCC = MAX, all outputs high|^
theta_ja_K_W|4|50.2//97.4||junction to ambient, by package: D 85.2, DB 97.4, N 50.2, NS 82.8|~

@ ti/sn74ls125a | SN74LS125A | (SN|DM|HD)?74LS125A?(?![0-9]) | Texas Instruments | quad buffer, 3-state, enable low | logic
supply_V|6|4.75/5/5.25||recommended operating supply voltage
supply_A|6|/11/|1e-3|ICC of the LS125A, VCC = MAX, typical at 5 V and 25 C|^
supply_max_A|6|//20|1e-3|ICC of the LS125A, VCC = MAX|^
theta_ja_K_W|3|/80/||junction to ambient, package N 80|~
! variant | supply_A supply_max_A | The sheet also prints the 74125, 74126 (standard) and LS126A, which draw more. | the LS125A columns

@ ti/sn74ls148 | SN74LS148 | (SN|DM|HD)?74LS148(?![0-9]) | Texas Instruments | 8-to-3 priority encoder | logic
supply_V|7|4.75/5/5.25||recommended operating supply voltage|^
supply_A|9|/12/|1e-3|ICC of the LS148, condition 1: inputs 7 and EI grounded, others open, VCC = MAX, typical at 5 V and 25 C|^
supply_max_A|9|//20|1e-3|ICC of the LS148, condition 1: inputs 7 and EI grounded, others open, VCC = MAX|^
supply_min_A|9|/10/17|1e-3|ICC of the LS148, condition 2: all inputs and outputs open, VCC = MAX|^
theta_ja_K_W|7|64//73||junction to ambient, by package: D 73, N 67, NS 64|~

@ ti/cd4050b | CD4050B | CD4050B?(?![0-9AU]) | Texas Instruments | hex buffer, high-to-low level shifter | logic
supply_V|6|3//18||recommended operating supply voltage
supply_abs_max_V|5|//20||absolute maximum supply voltage
quiescent_uA|8|/0.02/1||IDD, VIN = 0 or 5 V, VCC = 5 V, 25 C|^
input_capacitance_pF|11|/5/7.5||CIN of the CD4050B|^
propagation_delay_ns|11|/70/140||tPLH, input to output of the CD4050B, VIN = 5 V, CL = 50 pF, 25 C|^

@ ti/cd4051b | CD4051B | CD405[123]B?(?![0-9AU]) | Texas Instruments | 8-channel analog multiplexer; the CD4052B (dual 4-channel) and CD4053B (triple 2-channel) share the sheet | logic
supply_abs_max_V|5|//20||absolute maximum supply voltage
quiescent_uA|6|/18/60||IDD, VDD = 10 V, VEE = VSS = 0 V, 25 C|^
switch_on_ohm|6|/470/1050||rON, VDD = 5 V, VEE = VSS = 0 V, 0 <= VIS <= VDD, 25 C|^
input_capacitance_pF|8|/5/7.5||CIN of an address or inhibit input
theta_ja_K_W|5|64//116.5||junction to ambient, by package: E 67, M 73, NS 64, PW 116.5|~
! condition | switch_on_ohm | The resistance falls with the supply: 470 ohm typ (1050 max) at 5 V, 180 (400) ohm at 10 V, 125 (240) ohm at 15 V. | 5 V, the supply nearest to a logic board's

@ ti/cd4066b | CD4066B | CD4066B?(?![0-9AU]) | Texas Instruments | quad analog switch | logic
supply_V|4|3//18||recommended operating supply voltage
supply_abs_max_V|4|//20||absolute maximum supply voltage
quiescent_uA|7|/4/6||IDD, Vis = 0 to 5 V, VDD = 5 V, 25 C|^
input_capacitance_pF|6|/5/7.5||CIN input capacitance
theta_ja_K_W|5|93.7//112.4||junction to ambient, by package: N 93.7, D 109.7, NS 112.4, PW 101.8|~

@ ti/cd40106b | CD40106B | (CD)?40106B?(?![0-9AU]) | Texas Instruments | hex Schmitt-trigger inverter | logic
supply_V|4|3//18||recommended operating supply voltage
supply_abs_max_V|4|//20||absolute maximum supply voltage
quiescent_uA|5|/0.02/2||IDDmax, VIN = 0 or 10 V, VDD = 10 V, 25 C|^
input_capacitance_pF|8|/5/7.5||CIN, any input
propagation_delay_ns|8|/70/140||tPHL, tPLH, input to output, VDD = 10 V, 25 C|^
theta_ja_K_W|4|51.3//114.1||junction to ambient, by package: D 86.1, N 51.3, NS 83.5, PW 114.1|~

@ ti/cd4013b | CD4013B | CD4013B?(?![0-9AU]) | Texas Instruments | dual D flip-flop with set and reset | logic
supply_V|4|3//18||recommended operating supply voltage
supply_abs_max_V|4|//20||absolute maximum supply voltage
quiescent_uA|5|/0.02/4||IDDmax, VIN = 0 or 15 V, VDD = 15 V, 25 C|^
input_capacitance_pF|8|/5/7.5||CIN, any input
propagation_delay_ns|7|/150/300||tPHL, tPLH, clock to Q, VDD = 5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|5|47.1//121||junction to ambient, by package: N 47.1, D 92.5, NS 89.3, PW 121|~

@ ti/cd74hc4050 | CD74HC4050 | (CD)?74HC4050(?![0-9]) | Texas Instruments | hex buffer, high-to-low level shifter | logic
supply_abs_max_V|3|//7||absolute maximum supply voltage|^
quiescent_uA|4|//2||ICC, static, VI = VCC or GND, IO = 0, VCC = 6 V, 25 C|^
input_capacitance_pF|4|//10||CI input capacitance, 25 C
power_dissipation_capacitance_pF|4|/35||CPD per gate, VCC = 5 V, 25 C
propagation_delay_ns|4|//17||tPLH, tPHL, nA to nY of the HC4050, VCC = 4.5 V, CL = 50 pF, 25 C|^
! variant | quiescent_uA | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/cd74hc4051 | CD74HC4051 | (CD|(?=74HC4051\w?\w?[EMR]))74HC4051(?!\d) | Texas Instruments | 8-channel analog multiplexer | logic
supply_abs_max_V|6|//7||absolute maximum supply voltage VCC to GND|^
power_dissipation_capacitance_pF|13|/50||CPD per package, VCC = 5 V, 25 C|^
propagation_delay_ns|13|/4||tPHL, tPLH, switch in to out, VCC = 5 V, CL = 15 pF, 25 C|^
theta_ja_K_W|7|77.3//116.5||junction to ambient, by package: N 77.3, NS 99.3, PW 116.5|~

@ ti/cd74hc4066 | CD74HC4066 | CD74HC4066(?![0-9]) | Texas Instruments | quad analog switch | logic
quiescent_uA|7|//20||ICC, static, VI = VCC or GND, VCC = 6 V, -55 to 85 C|^
switch_on_ohm|6|/25/80||RON, IO = 1 mA, VCC = 4.5 V, 25 C|^
power_dissipation_capacitance_pF|8|/25||CPD, VCC = 5 V, 25 C|^
theta_ja_K_W|4|108.4//133.9||junction to ambient, by package: D 108.4, PW 133.9|~

@ ti/cd74hc4067 | CD74HC4067 | (CD|(?=74HC4067\w?\w?[EMR]))74HC4067(?!\d) | Texas Instruments | 16-channel analog multiplexer | logic
quiescent_uA|8|//8||ICC, static, VI = VCC or GND, VCC = 6 V, 25 C|^
switch_on_ohm|7|/90/180||RON, IO = 1 mA, VIS = VCC to GND, VCC = 4.5 V, 25 C|^
power_dissipation_capacitance_pF|10|/93||CPD, VCC = 5 V, 25 C|^
! variant | quiescent_uA | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/cd4017b | CD4017B | CD4017B?(?![0-9AU]) | Texas Instruments | decade counter with 10 decoded outputs | logic
supply_V|1|3//18||recommended operating supply voltage|~
supply_abs_max_V|3|//20||absolute maximum supply voltage|~
quiescent_uA|3|/0.04/5||IDD, static, VIN = 0 or 5 V, VDD = 5 V, 25 C|~
input_capacitance_pF|4|/5||CIN, any input|~
propagation_delay_ns|4|/325/650||tPHL, tPLH, clock to a decoded output, VDD = 5 V, CL = 50 pF, 25 C|~
transition_time_ns|4|/100/200||tTHL, tTLH, VDD = 5 V, CL = 50 pF, 25 C|~

@ ti/cd4040b | CD4040B | CD4040B?(?![0-9AU]) | Texas Instruments | 12-stage ripple-carry binary counter | logic
supply_V|2|3//18||recommended operating supply voltage|~
supply_abs_max_V|1|//20||absolute maximum supply voltage|~
quiescent_uA|3|/0.04/5||IDD, static, VIN = 0 or 5 V, VDD = 5 V, 25 C|~
input_capacitance_pF|4|/5/7.5||CIN, any input|~
propagation_delay_ns|4|/180/360||tPHL, tPLH, input pulse to Q1, VDD = 5 V, CL = 50 pF, 25 C|~
transition_time_ns|4|/100/200||tTHL, tTLH, VDD = 5 V, CL = 50 pF, 25 C|~

@ ti/cd4060b | CD4060B | CD4060B?(?![0-9AU]) | Texas Instruments | 14-stage ripple-carry binary counter with oscillator | logic
supply_V|2|3//18||recommended operating supply voltage|~
supply_abs_max_V|1|//20||absolute maximum supply voltage|~
quiescent_uA|2|/0.04/5||IDD, static, VIN = 0 or 5 V, VDD = 5 V, 25 C|~
input_capacitance_pF|3|/5/7.5||CIN, any input|~
propagation_delay_ns|3|/370/740||tPHL, tPLH, input pulse to Q4, VDD = 5 V, CL = 50 pF, 25 C|~
transition_time_ns|3|/100/200||tTHL, tTLH, VDD = 5 V, CL = 50 pF, 25 C|~

@ ti/cd4093b | CD4093B | CD4093B?(?![0-9AU]) | Texas Instruments | quad 2-input NAND gate, Schmitt-trigger inputs | logic
supply_V|1|3//18||recommended operating supply voltage|~
supply_abs_max_V|1|//20||absolute maximum supply voltage|~
quiescent_uA|2|/0.02/1||IDD, static, VIN = 0 or 5 V, VDD = 5 V, 25 C|~
input_capacitance_pF|3|/5/7.5||CIN, any input|~
propagation_delay_ns|3|/190/380||tPHL, tPLH, input to output, VDD = 5 V, CL = 50 pF, 25 C|~
transition_time_ns|3|/100/200||tTHL, tTLH, VDD = 5 V, CL = 50 pF, 25 C|~

@ ti/cd4001b | CD4001B | CD4001B?(?![0-9AU]) | Texas Instruments | quad 2-input NOR gate | logic
supply_V|2|3//18||recommended operating supply voltage|~
supply_abs_max_V|2|//20||absolute maximum supply voltage|~
quiescent_uA|1|/0.01/0.25||IDD, static, VIN = 0 or 5 V, VDD = 5 V, 25 C|~
input_capacitance_pF|2|/5/7.5||CIN, any input|~
propagation_delay_ns|2|/125/250||tPHL, tPLH, input to output, VDD = 5 V, CL = 50 pF, 25 C|~
transition_time_ns|2|/100/200||tTHL, tTLH, VDD = 5 V, CL = 50 pF, 25 C|~

@ ti/cd4011b | CD4011B | CD4011B?(?![0-9AU]) | Texas Instruments | quad 2-input NAND gate | logic
supply_V|1|3//18||recommended operating supply voltage|~
supply_abs_max_V|1|//20||absolute maximum supply voltage|~
quiescent_uA|2|/0.01/0.25||IDD, static, VIN = 0 or 5 V, VDD = 5 V, 25 C|~
input_capacitance_pF|3|/5/7.5||CIN, any input|~
propagation_delay_ns|3|/125/250||tPHL, tPLH, input to output, VDD = 5 V, CL = 50 pF, 25 C|~
transition_time_ns|3|/100/200||tTHL, tTLH, VDD = 5 V, CL = 50 pF, 25 C|~

@ ti/cd4081b | CD4081B | CD4081B?(?![0-9AU]) | Texas Instruments | quad 2-input AND gate | logic
supply_V|1|3//18||recommended operating supply voltage|~
supply_abs_max_V|1|//20||absolute maximum supply voltage|~
quiescent_uA|2|/0.01/0.25||IDD, static, VIN = 0 or 5 V, VDD = 5 V, 25 C|~
input_capacitance_pF|1|/5/7.5||CIN, any input|~
propagation_delay_ns|1|/125/250||tPHL, tPLH, input to output, VDD = 5 V, CL = 50 pF, 25 C|~
transition_time_ns|1|/100/200||tTHL, tTLH, VDD = 5 V, CL = 50 pF, 25 C|~

@ ti/cd4028b | CD4028B | CD4028B?(?![0-9AU]) | Texas Instruments | BCD-to-decimal decoder | logic
supply_V|2|3//18||recommended operating supply voltage|~
supply_abs_max_V|1|//20||absolute maximum supply voltage|~
quiescent_uA|2|/0.04/5||IDD, static, VIN = 0 or 5 V, VDD = 5 V, 25 C|~
input_capacitance_pF|2|/5/7.5||CIN, any input|~
propagation_delay_ns|2|/175/350||tPHL, tPLH, input to output, VDD = 5 V, CL = 50 pF, 25 C|~
transition_time_ns|2|/100/200||tTHL, tTLH, VDD = 5 V, CL = 50 pF, 25 C|~

@ ti/cd4015b | CD4015B | CD4015B?(?![0-9AU]) | Texas Instruments | dual 4-stage serial-in shift register | logic
supply_V|2|3//18||recommended operating supply voltage|~
supply_abs_max_V|2|//20||absolute maximum supply voltage|~
quiescent_uA|3|/0.04/5||IDD, static, VIN = 0 or 5 V, VDD = 5 V, 25 C|~
input_capacitance_pF|4|/5/7.5||CIN, any input|~
propagation_delay_ns|4|/160/320||tPHL, tPLH, clock to output, VDD = 5 V, CL = 50 pF, 25 C|~
transition_time_ns|4|/100/200||tTHL, tTLH, VDD = 5 V, CL = 50 pF, 25 C|~

@ ti/cd4511b | CD4511B | CD4511B?(?![0-9AU]) | Texas Instruments | BCD-to-7-segment latch, decoder and driver | logic
supply_V|1|3//18||recommended operating supply voltage|~
supply_abs_max_V|1|//20||absolute maximum supply voltage|~
quiescent_uA|2|/0.04/5||IDD, static, VIN = 0 or 5 V, VDD = 5 V, 25 C|~
input_capacitance_pF|3|/5/7.5||CIN, any input|~
propagation_delay_ns|3|/660/1320||tPLH, data to segment, VDD = 5 V, CL = 50 pF, 25 C|~
transition_time_ns|3|/40/80||tTLH, VDD = 5 V, CL = 50 pF, 25 C|~

@ ti/cd4070b | CD4070B | CD4070B?(?![0-9AU]) | Texas Instruments | quad 2-input exclusive-OR gate | logic
supply_V|4|3//18||recommended operating supply voltage|^
supply_abs_max_V|4|//20||absolute maximum supply voltage|^
quiescent_uA|4|/0.01/0.25||IDD, static, VIN = 0 or 5 V, VDD = 5 V, 25 C|^
input_capacitance_pF|5|/5/7.5||CIN, any input|^
propagation_delay_ns|5|/140/280||tPHL, tPLH, input to output, VDD = 5 V, CL = 50 pF, 25 C|^
transition_time_ns|5|/100/200||tTHL, tTLH, VDD = 5 V, CL = 50 pF, 25 C|^

@ ti/sn74ls86a | SN74LS86A | (SN|DM|HD)?74LS86A?(?![0-9]) | Texas Instruments | quad 2-input exclusive-OR gate | logic
supply_V|4|4.75/5/5.25||recommended operating supply voltage|~
supply_A|4|/6.1/10|1e-3|ICC, VCC = MAX, inputs grounded, outputs open|~
supply_max_A|4|//10|1e-3|ICC, VCC = MAX, inputs grounded, outputs open|~
propagation_delay_ns|4|/12/23||tPLH, A or B to Y with the other input low, VCC = 5 V, CL = 15 pF, RL = 2 kohm, 25 C|~

@ ti/sn74ls595 | SN74LS595 | (SN|DM|HD)?74LS595(?![0-9]) | Texas Instruments | 8-bit shift register with output register, 3-state | logic
supply_V|3|4.75/5/5.25||recommended operating supply voltage|~
supply_A|4|/42/65|1e-3|ICCL, VCC = MAX, outputs open|~
supply_max_A|4|//65|1e-3|ICCL, VCC = MAX, outputs open|~
supply_min_A|4|/33/50|1e-3|ICCH, VCC = MAX, outputs open|~
propagation_delay_ns|5|/24/35||tPHL, RCK to QA-QH, VCC = 5 V, RL = 667 ohm, CL = 45 pF, 25 C|~
% SDLS006, JANUARY 1981 - REVISED MARCH 1988

@ ti/sn74ls139a | SN74LS139A | (SN|DM|HD)?74LS139A?(?![0-9]) | Texas Instruments | dual 2-to-4 decoder | logic
supply_V|3|4.75/5/5.25||recommended operating supply voltage|~
supply_A|3|/6.8/11|1e-3|ICC, VCC = MAX, outputs enabled and open|~
supply_max_A|3|//11|1e-3|ICC, VCC = MAX, outputs enabled and open|~
propagation_delay_ns|3|/25/38||tPHL, select to any output, 3 levels, VCC = 5 V, CL = 15 pF, 25 C|~
% SDLS013A, DECEMBER 1972 - REVISED MARCH 1988

@ ti/sn74ls157 | SN74LS157 | (SN|DM|HD)?74LS157(?![0-9]) | Texas Instruments | quad 2-to-1 multiplexer | logic
supply_V|5|4.75/5/5.25||recommended operating supply voltage|~
supply_A|5|/9.7/16|1e-3|ICC, VCC = MAX, all inputs at 4.5 V, outputs open|~
supply_max_A|5|//16|1e-3|ICC, VCC = MAX, all inputs at 4.5 V, outputs open|~
propagation_delay_ns|5|/9/14||tPLH, tPHL, data to output, VCC = 5 V, CL = 15 pF, 25 C|~
% SDLS058, MARCH 1974 - REVISED MARCH 1988

@ ti/sn74ls20 | SN74LS20 | (SN|DM|HD)?74LS20(?![0-9]) | Texas Instruments | dual 4-input NAND gate | logic
supply_V|4|4.75/5/5.25||recommended operating supply voltage|~
supply_A|4|/1.2/2.2|1e-3|ICCL, VCC = MAX, all outputs low|~
supply_max_A|4|//2.2|1e-3|ICCL, VCC = MAX, all outputs low|~
supply_min_A|4|/0.4/0.8|1e-3|ICCH, VCC = MAX, all outputs high|~
propagation_delay_ns|4|/10/15||tPHL, input to output, VCC = 5 V, CL = 15 pF, 25 C|~
% SDLS079, DECEMBER 1983 - REVISED MARCH 1988

@ ti/sn74ls10 | SN74LS10 | (SN|DM|HD)?74LS10(?![0-9]) | Texas Instruments | triple 3-input NAND gate | logic
supply_V|4|4.75/5/5.25||recommended operating supply voltage|~
supply_A|4|/1.8/3.3|1e-3|ICCL, VCC = MAX, all outputs low|~
supply_max_A|4|//3.3|1e-3|ICCL, VCC = MAX, all outputs low|~
supply_min_A|4|/0.6/1.2|1e-3|ICCH, VCC = MAX, all outputs high|~
propagation_delay_ns|4|/10/15||tPHL, input to output, VCC = 5 V, CL = 15 pF, 25 C|~

@ ti/sn74ls123 | SN74LS123 | (SN|DM|HD)?74LS123(?![0-9]) | Texas Instruments | dual retriggerable monostable | logic
supply_V|6|4.75/5/5.25||recommended operating supply voltage|~
supply_A|6|/12/20|1e-3|ICC, VCC = MAX, quiescent or triggered, outputs open|~
supply_max_A|6|//20|1e-3|ICC, VCC = MAX, quiescent or triggered, outputs open|~
propagation_delay_ns|6|/23/33||tPLH, A to Q, VCC = 5 V, CL = 15 pF, 25 C|~

@ ti/sn74ls145 | SN74LS145 | (SN|DM|HD)?74LS145(?![0-9]) | Texas Instruments | BCD-to-decimal decoder and driver, open collector | logic
supply_V|3|4.75/5/5.25||recommended operating supply voltage|~
supply_A|3|/7/13|1e-3|ICC, VCC = MAX, all inputs grounded, outputs open|~
supply_max_A|3|//13|1e-3|ICC, VCC = MAX, all inputs grounded, outputs open|~
propagation_delay_ns|3|//50||tPLH, tPHL, input to output, VCC = 5 V, CL = 45 pF, 25 C|~
% SDLS051, MARCH 1974 - REVISED MARCH 1988

@ ti/sn74ls166a | SN74LS166A | (SN|DM|HD)?74LS166A?(?![0-9]) | Texas Instruments | 8-bit parallel-load shift register | logic
supply_V|6|4.75/5/5.25||recommended operating supply voltage|~
supply_A|6|/20/32|1e-3|ICC, VCC = MAX, outputs open|~
supply_max_A|6|//32|1e-3|ICC, VCC = MAX, outputs open|~
% OCTOBER 1976 - REVISED MARCH 1988

@ ti/sn74ls174 | SN74LS174 | (SN|DM|HD)?74LS174(?![0-9]) | Texas Instruments | hex D flip-flop with clear | logic
supply_V|5|4.75/5/5.25||recommended operating supply voltage|~
supply_A|5|/16/26|1e-3|ICC, VCC = MAX, outputs open|~
supply_max_A|5|//26|1e-3|ICC, VCC = MAX, outputs open|~
propagation_delay_ns|5|/21/30||tPHL, clock to output, VCC = 5 V, CL = 15 pF, 25 C|~

@ ti/sn74ls175 | SN74LS175 | (SN|DM|HD)?74LS175(?![0-9]) | Texas Instruments | quad D flip-flop with clear | logic
supply_V|5|4.75/5/5.25||recommended operating supply voltage|~
supply_A|5|/11/18|1e-3|ICC, VCC = MAX, outputs open|~
supply_max_A|5|//18|1e-3|ICC, VCC = MAX, outputs open|~
propagation_delay_ns|5|/16/25||tPHL, clock to output, VCC = 5 V, CL = 15 pF, 25 C|~

@ ti/sn74ls21 | SN74LS21 | (SN|DM|HD)?74LS21(?![0-9]) | Texas Instruments | dual 4-input AND gate | logic
supply_V|3|4.75/5/5.25||recommended operating supply voltage|~
supply_A|3|/2.2/4.4|1e-3|ICCL, VCC = MAX, all outputs low|~
supply_max_A|3|//4.4|1e-3|ICCL, VCC = MAX, all outputs low|~
supply_min_A|3|/1.2/2.4|1e-3|ICCH, VCC = MAX, all outputs high|~
propagation_delay_ns|3|/10/20||tPHL, input to output, VCC = 5 V, CL = 15 pF, 25 C|~

@ ti/sn74ls27 | SN74LS27 | (SN|DM|HD)?74LS27(?![0-9]) | Texas Instruments | triple 3-input NOR gate | logic
supply_V|4|4.75/5/5.25||recommended operating supply voltage|~
supply_A|4|/3.4/6.8|1e-3|ICCL, VCC = MAX, all outputs low|~
supply_max_A|4|//6.8|1e-3|ICCL, VCC = MAX, all outputs low|~
supply_min_A|4|/2/4|1e-3|ICCH, VCC = MAX, all outputs high|~
propagation_delay_ns|4|/10/15||tPLH, tPHL, input to output, VCC = 5 V, CL = 15 pF, 25 C|~
% SDLS089, DECEMBER 1983 - REVISED MARCH 1988

@ ti/sn74ls30 | SN74LS30 | (SN|DM|HD)?74LS30(?![0-9]) | Texas Instruments | 8-input NAND gate | logic
supply_V|4|4.75/5/5.25||recommended operating supply voltage|~
supply_A|4|/0.6/1.1|1e-3|ICCL, VCC = MAX, output low|~
supply_max_A|4|//1.1|1e-3|ICCL, VCC = MAX, output low|~
supply_min_A|4|/0.35/0.5|1e-3|ICCH, VCC = MAX, output high|~
propagation_delay_ns|4|/13/20||tPHL, input to output, VCC = 5 V, CL = 15 pF, 25 C|~

@ ti/sn74ls38 | SN74LS38 | (SN|DM|HD)?74LS38(?![0-9]) | Texas Instruments | quad 2-input NAND buffer, open collector | logic
supply_V|4|4.75/5/5.25||recommended operating supply voltage|~
supply_A|4|/6/12|1e-3|ICCL, VCC = MAX, all outputs low|~
supply_max_A|4|//12|1e-3|ICCL, VCC = MAX, all outputs low|~
supply_min_A|4|/0.9/2|1e-3|ICCH, VCC = MAX, all outputs high|~
propagation_delay_ns|4|/20/32||tPLH, input to output, VCC = 5 V, CL = 45 pF, 25 C|~

@ ti/sn74ls393 | SN74LS393 | (SN|DM|HD)?74LS393(?![0-9]) | Texas Instruments | dual 4-bit binary counter | logic
supply_V|7|4.75/5/5.25||recommended operating supply voltage|~
supply_A|7|/15/26|1e-3|ICC, VCC = MAX, outputs open|~
supply_max_A|7|//26|1e-3|ICC, VCC = MAX, outputs open|~

@ ti/sn74ls541 | SN74LS541 | (SN|DM|HD)?74LS541(?![0-9]) | Texas Instruments | octal buffer, 3-state | logic
supply_V|3|4.75/5/5.25||recommended operating supply voltage|~
supply_A|3|/30/52|1e-3|ICC, VCC = MAX, outputs open, outputs low|~
supply_min_A|3|/18/32|1e-3|ICC, VCC = MAX, outputs open, outputs high|~
supply_max_A|3|/32/55|1e-3|ICC, VCC = MAX, outputs disabled|~
propagation_delay_ns|4|/10/18||tPHL, input to output, VCC = 5 V, CL = 45 pF, 25 C|~

@ ti/sn74ls161a | SN74LS161A | (SN|DM|HD)?74LS161A?(?![0-9]) | Texas Instruments | 4-bit synchronous binary counter | logic
supply_V|14|4.75/5/5.25||recommended operating supply voltage|~
supply_A|15|/19/32|1e-3|ICCL, VCC = MAX, all outputs low|~
supply_max_A|15|//32|1e-3|ICCL, VCC = MAX, all outputs low|~
supply_min_A|15|/18/31|1e-3|ICCH, VCC = MAX, all outputs high|~
propagation_delay_ns|15|/18/27||tPHL, CLK to any Q, load input high, VCC = 5 V, CL = 15 pF, 25 C|~

@ ti/sn74ls163a | SN74LS163A | (SN|DM|HD)?74LS163A?(?![0-9]) | Texas Instruments | 4-bit synchronous binary counter, synchronous clear | logic
supply_V|14|4.75/5/5.25||recommended operating supply voltage|~
supply_A|15|/19/32|1e-3|ICCL, VCC = MAX, all outputs low|~
supply_max_A|15|//32|1e-3|ICCL, VCC = MAX, all outputs low|~
supply_min_A|15|/18/31|1e-3|ICCH, VCC = MAX, all outputs high|~
propagation_delay_ns|15|/18/27||tPHL, CLK to any Q, load input high, VCC = 5 V, CL = 15 pF, 25 C|~

@ ti/sn74ls688 | SN74LS688 | (SN|DM|HD)?74LS688(?![0-9]) | Texas Instruments | 8-bit identity comparator | logic
supply_V|7|4.85/5/5.25||recommended operating supply voltage|~
supply_A|7|/40/65|1e-3|ICC, VCC = MAX, any enable grounded, all other inputs at 4.5 V, outputs open|~
supply_max_A|7|//65|1e-3|ICC, VCC = MAX, any enable grounded, all other inputs at 4.5 V, outputs open|~
propagation_delay_ns|8|/17/23||tPHL, P or Q to output, VCC = 5 V, CL = 45 pF, 25 C|~
% SDLS008, JANUARY 1981 - REVISED MARCH 1988
! document | supply_V | The sheet prints a lowest supply of 4.85 V for the SN74LS types; the other LS sheets print 4.75 V. | as printed
# supply_V: the sheet prints 4.85 V as the minimum; the LS family has 4.75 V.

@ ti/sn74ls05 | SN74LS05 | (SN|DM|HD)?74LS05(?![0-9]) | Texas Instruments | hex inverter, open collector | logic
supply_V|5|4.75/5/5.25||recommended operating supply voltage
supply_A|5|/3.6/6.6|1e-3|ICCL, VCC = MAX, all outputs low
supply_max_A|5|//6.6|1e-3|ICCL, VCC = MAX, all outputs low
supply_min_A|5|/1.2/2.4|1e-3|ICCH, VCC = MAX, all outputs high
propagation_delay_ns|5|/17/32||tPLH, input to output, VCC = 5 V, CL = 15 pF, RL = 2 kohm, 25 C|^
theta_ja_K_W|3|76//96||junction to ambient, by package: D 86, DB 96, N 80, NS 76|~

@ ti/sn74ls273 | SN74LS273 | (SN|DM|HD)?74LS273(?![0-9]) | Texas Instruments | octal D flip-flop with clear | logic
supply_V|3|4.75/5/5.25||recommended operating supply voltage
supply_A|5|/17/27|1e-3|ICC, VCC = MAX, outputs open
supply_max_A|5|//27|1e-3|ICC, VCC = MAX, outputs open
propagation_delay_ns|5|/18/27||tPHL, clock to output, VCC = 5 V, CL = 15 pF, 25 C

@ ti/sn74ls374 | SN74LS374 | (SN|DM|HD)?74LS374(?![0-9]) | Texas Instruments | octal D flip-flop, 3-state | logic
supply_V|6|4.75/5/5.25||recommended operating supply voltage
supply_A|7|/27/40|1e-3|ICC, VCC = MAX, output control at 4.5 V, outputs disabled|~
supply_max_A|7|//40|1e-3|ICC, VCC = MAX, output control at 4.5 V, outputs disabled|~
propagation_delay_ns|7|/19/28||tPHL, CLK to any Q, VCC = 5 V, CL = 45 pF, 25 C|^
theta_ja_K_W|6|58//70||junction to ambient, by package: DB 70, DW 58, N 69, NS 60|~

@ ti/sn74ls165a | SN74LS165A | (SN|DM|HD)?74LS165A?(?![0-9]) | Texas Instruments | 8-bit parallel-load shift register | logic
supply_V|7|4.75/5/5.25||recommended operating supply voltage
supply_A|7|/18/30|1e-3|ICC, VCC = MAX, outputs open
supply_max_A|7|//30|1e-3|ICC, VCC = MAX, outputs open
theta_ja_K_W|5|64//73||junction to ambient, by package: D 73, N 67, NS 64|~

@ ti/sn74ls173a | SN74LS173A | (SN|DM|HD)?74LS173A?(?![0-9]) | Texas Instruments | 4-bit D register, 3-state | logic
supply_V|7|4.75/5/5.25||recommended operating supply voltage
supply_A|7|/19/24|1e-3|ICC, VCC = MAX, outputs open
supply_max_A|7|//24|1e-3|ICC, VCC = MAX, outputs open
theta_ja_K_W|4|78//113||junction to ambient, by package: D 113, N 78|~

@ ti/sn74ls240 | SN74LS240 | (SN|DM|HD)?74LS240(?![0-9]) | Texas Instruments | octal inverting buffer, 3-state | logic
supply_V|4|4.75/5/5.25||recommended operating supply voltage
supply_A|5|/26/44|1e-3|ICC, VCC = MAX, outputs open, outputs low|~
supply_min_A|5|/17/27|1e-3|ICC, VCC = MAX, outputs open, outputs high|~
supply_max_A|5|/29/50|1e-3|ICC, VCC = MAX, outputs open, outputs disabled|~
propagation_delay_ns|6|/12/18||tPHL, input to output, VCC = 5 V, CL = 45 pF, 25 C
theta_ja_K_W|5|50.6//94.3||junction to ambient, by package: DB 94.3, DW 90.3, N 50.6, NS 76.6|~

@ ti/cd4069ub | CD4069UB | CD4069(UB)?(?![0-9]) | Texas Instruments | hex inverter, unbuffered | logic
supply_V|4|3//18||recommended operating supply voltage
quiescent_uA|5|/0.01/0.25||IDD, static, VIN = 0 or 5 V, VDD = 5 V, 25 C|^
input_capacitance_pF|5|/10/15||CIN, any input
propagation_delay_ns|5|/30/60||tPLH, tPHL, input to output, VDD = 10 V, CL = 50 pF, 25 C|^
transition_time_ns|5|/50/100||tTHL, tTLH, VDD = 10 V, CL = 50 pF, 25 C|^

@ ti/tca9554 | TCA9554 | TCA9554(?![0-9A]) | Texas Instruments | 8-bit I2C port expander with pull-ups | port expander
supply_V|5|1.65//5.5||recommended operating supply voltage|^
supply_A|7|/34/|1e-6|ICC, operating mode, I/O = inputs, fSCL = 400 kHz, no load, VCC = 5.5 V|~
supply_max_A|7|//0.7|1e-3|ICC, standby, all inputs at GND, VCC = 5.5 V: the pull-ups conduct|~
supply_min_A|7|/1.9/3.5|1e-6|ICC, standby, inputs at VCC, VCC = 5.5 V|~
input_capacitance_pF|7|/3/8||Ci of SCL|~
theta_ja_K_W|6|84.7//122||junction to ambient, by package: PW 122, DBQ 121.7, DB 113.2, DW 84.7|~
! condition | supply_A supply_max_A | The ports have pull-ups: 34 uA typ with the bus running, 0.45 mA typ (0.7 mA max) with all inputs held low. | 34 uA as the usual value, 0.7 mA as the limit

@ ti/tca9554a | TCA9554A | TCA9554A(?![0-9]) | Texas Instruments | 8-bit I2C port expander with pull-ups, second address range | port expander
supply_V|5|1.65//5.5||recommended operating supply voltage|^
supply_A|7|/34/|1e-6|ICC, operating mode, I/O = inputs, fSCL = 400 kHz, no load, VCC = 5.5 V|~
supply_max_A|7|//0.7|1e-3|ICC, standby, all inputs at GND, VCC = 5.5 V: the pull-ups conduct|~
supply_min_A|7|/1.9/3.5|1e-6|ICC, standby, inputs at VCC, VCC = 5.5 V|~
input_capacitance_pF|7|/3/8||Ci of SCL|~
theta_ja_K_W|6|84.7//122||junction to ambient, by package: PW 122, DBQ 121.7, DB 113.2, DW 84.7|~
! condition | supply_A supply_max_A | The ports have pull-ups: 34 uA typ with the bus running, 0.45 mA typ (0.7 mA max) with all inputs held low. | 34 uA as the usual value, 0.7 mA as the limit

@ ti/tca9539 | TCA9539 | TCA9539(?![0-9]) | Texas Instruments | 16-bit I2C port expander without pull-ups, with reset | port expander
supply_V|5|1.65//5.5||recommended operating supply voltage|^
supply_A|7|/22/|1e-6|ICC, operating mode, I/O = inputs, fSCL = 400 kHz, no load, VCC = 5.5 V|~
supply_max_A|7|//40|1e-6|ICC, operating mode, I/O = inputs, fSCL = 400 kHz, no load, VCC = 5.5 V|~
supply_min_A|7|/1.5/3.9|1e-6|ICC, standby, VCC = 5.5 V|~
input_capacitance_pF|7|/3/8||Ci of SCL|~
theta_ja_K_W|6|43.6//108.8||junction to ambient, by package: PW 108.8, RTW 43.6, RGE 48.4|~
! condition | supply_A supply_max_A | 22 uA typ (40 uA max) at 5.5 V and 11 (30) uA at 3.6 V with a 400 kHz clock. | 5.5 V

@ ti/tca6416a | TCA6416A | TCA6416A?(?![0-9]) | Texas Instruments | 16-bit I2C port expander with separate bus supply | port expander
supply_V|6|1.65//5.5||recommended VCCP, port supply|~
supply_b_V|6|1.65//5.5||recommended VCCI, bus supply|~
supply_A|7|/10/|1e-6|ICCI + ICCP, operating mode, fSCL = 400 kHz, VCCP = 3.6 to 5.5 V, -40 to 85 C|~
supply_max_A|7|//20|1e-6|ICCI + ICCP, operating mode, fSCL = 400 kHz, VCCP = 3.6 to 5.5 V, -40 to 85 C|~
input_capacitance_pF|7|/6/7||Ci of SCL|~
! condition | supply_A supply_max_A | 10 uA typ (20 uA max) at VCCP = 3.6 to 5.5 V and 6.5 (15) uA at 2.3 to 3.6 V. | 3.6 to 5.5 V

@ ti/tca6408a | TCA6408A | TCA6408A?(?![0-9]) | Texas Instruments | 8-bit I2C port expander with separate bus supply | port expander
supply_V|5|1.65//5.5||recommended VCCP, port supply|~
supply_b_V|5|1.65//5.5||recommended VCCI, bus supply|^
supply_A|7|/10/|1e-6|ICCI + ICCP, operating mode, fSCL = 400 kHz, VCCP = 3.6 to 5.5 V|~
supply_max_A|7|//20|1e-6|ICCI + ICCP, operating mode, fSCL = 400 kHz, VCCP = 3.6 to 5.5 V|~
supply_min_A|7|/1.5/7|1e-6|ICCI + ICCP, standby, VCCP = 3.6 to 5.5 V|~
input_capacitance_pF|7|/6/7||Ci of SCL|~
theta_ja_K_W|6|65.5//127.7||junction to ambient, by package: PW 122, RGT 65.5, RSV 127.7|~

@ ti/tca6424a | TCA6424A | TCA6424A?(?![0-9]) | Texas Instruments | 24-bit I2C port expander with separate bus supply | port expander
supply_V|6|1.65//5.5||recommended VCCP, port supply|^
supply_b_V|6|1.65//5.5||recommended VCCI, bus supply|^
supply_A|8|/8/|1e-6|ICCI + ICCP, operating mode, fSCL = 400 kHz, VCCP = 3.6 to 5.5 V|~
supply_max_A|8|//30|1e-6|ICCI + ICCP, operating mode, fSCL = 400 kHz, VCCP = 3.6 to 5.5 V|~
supply_min_A|8|/0.1/3|1e-6|ICCI + ICCP, standby, VCCP = 3.6 to 5.5 V|~
input_capacitance_pF|8|/6/7||Ci of SCL|~
theta_ja_K_W|7|/44.9/||junction to ambient, package RGJ 44.9|~

@ ti/tca8418 | TCA8418 | TCA8418E?(?![0-9]) | Texas Instruments | I2C keypad scanner and port expander | port expander
supply_V|4|1.65//3.6||recommended operating supply voltage|^
supply_A|5|//90|1e-6|ICC, operating mode, fSCL = 400 kHz, one key pressed, VCC = 3.6 V|~
supply_max_A|5|//153|1e-6|ICC, operating mode, fSCL = 1 MHz, one key pressed, VCC = 3.6 V|~
supply_min_A|5|//10|1e-6|ICC, standby, oscillator off, VCC = 3.6 V, upper limit|~
input_capacitance_pF|5|/6/8||Ci of SCL|~
theta_ja_K_W|4|/38.9/||junction to ambient, package RTW 38.9|~
! condition | supply_A supply_max_A | 90 uA max at a 400 kHz clock, 153 uA max at 1 MHz; no typical figure is printed. | 400 kHz as the nominal value, 1 MHz as the high end

@ ti/tca9543a | TCA9543A | TCA9543A(?![0-9]) | Texas Instruments | 2-channel I2C switch with interrupt and reset | logic
supply_V|4|1.65//5.5||recommended operating supply voltage|^
supply_A|5|/50/|1e-6|ICC, operating mode, fSCL = 400 kHz, no load, VCC = 5.5 V|~
supply_min_A|5|/1.6/2|1e-6|ICC, standby, inputs at the rails, VCC = 5.5 V|~
theta_ja_K_W|4|102.8//130.9||junction to ambient, by package: PW 130.9, D 102.8|~
! condition | supply_A | 50 uA typ at 5.5 V and 20 uA at 3.6 V with a 400 kHz clock, 35 uA at 5.5 V with 100 kHz; no limit is taken. | 5.5 V, 400 kHz; the current of the bus pull-ups is not included

@ ti/tca9544a | TCA9544A | TCA9544A(?![0-9]) | Texas Instruments | 4-channel I2C multiplexer with interrupt logic | logic
supply_V|4|1.65//5.5||recommended operating supply voltage|^
supply_A|5|/50/|1e-6|ICC, operating mode, fSCL = 400 kHz, no load, VCC = 5.5 V|~
supply_min_A|5|/1.6/2|1e-6|ICC, standby, inputs at the rails, VCC = 5.5 V|~
input_capacitance_pF|5|/4.5/6||Ci of the address pins|~
theta_ja_K_W|4|/118.2/||junction to ambient, package PW 118.2|~
! condition | supply_A | 50 uA typ at 5.5 V and 20 uA at 3.6 V with a 400 kHz clock, 35 uA at 5.5 V with 100 kHz; no limit is taken. | 5.5 V, 400 kHz; the current of the bus pull-ups is not included

@ ti/tca9546a | TCA9546A | TCA9546A(?![0-9]) | Texas Instruments | 4-channel I2C switch with reset | logic
supply_V|4|1.65//5.5||recommended operating supply voltage|^
supply_A|5|/50/|1e-6|ICC, operating mode, fSCL = 400 kHz, no load, VCC = 5.5 V|~
supply_min_A|5|/1.6/2|1e-6|ICC, standby, inputs at the rails, VCC = 5.5 V|~
input_capacitance_pF|5|/4.5/6||Ci of the address pins|~
theta_ja_K_W|4|92.3//122.3||junction to ambient, by package: D 92.3, PW 122.3|~
! condition | supply_A | 50 uA typ at 5.5 V and 20 uA at 3.6 V with a 400 kHz clock, 35 uA at 5.5 V with 100 kHz; no limit is taken. | 5.5 V, 400 kHz; the current of the bus pull-ups is not included

@ ti/tca9517 | TCA9517 | TCA9517(?![0-9A]) | Texas Instruments | level translating I2C repeater | logic
supply_V|5|2.7//5.5||VCCB, supply of the B side|^
supply_b_V|5|0.9//5.5||VCCA, supply of the A side|~
supply_A|6|/1.5/|1e-3|ICC, both channels high, VCC = 5.5 V; both low is the same|~
supply_max_A|6|//5|1e-3|ICC, both channels high or low or in contention, VCC = 5.5 V|~
input_capacitance_pF|6|/6/10||CI of EN|~
theta_ja_K_W|5|133.6//187.6||junction to ambient, by package: DGK 187.6, D 133.6|~

@ ti/tca9517a | TCA9517A | TCA9517A(?![0-9]) | Texas Instruments | level translating I2C repeater | logic
supply_V|5|2.7//5.5||VCCB, supply of the B side|^
supply_b_V|5|0.9//5.5||VCCA, supply of the A side|~
supply_A|7|/1.5/|1e-3|ICC, both channels high, VCC = 5.5 V; both low is the same|~
supply_max_A|7|//5|1e-3|ICC, both channels high or low or in contention, VCC = 5.5 V|~
input_capacitance_pF|7|/6/10||CI of EN|~
theta_ja_K_W|6|/187.6/||junction to ambient, package DGK 187.6|~

@ ti/tca4307 | TCA4307 | TCA4307(?![0-9]) | Texas Instruments | hot-swap I2C buffer with stuck-bus recovery | logic
supply_V|4|2.3//5.5||recommended operating supply voltage|~
supply_A|5|/2.5/|1e-3|ICC, enabled, bus inputs at 0 V, VCC = 5.5 V|~
supply_max_A|5|//4.5|1e-3|ICC, enabled, bus inputs at 0 V, VCC = 5.5 V|~

@ ti/tca9406 | TCA9406 | TCA9406(?![0-9]) | Texas Instruments | 2-bit I2C and SMBus level translator | logic
supply_V|7|1.65//3.6||recommended operating supply voltage VCCA|^
supply_b_V|7|2.3//5.5||recommended operating supply voltage VCCB|^
quiescent_uA|8|//14.4||ICCA + ICCB, static|~
input_capacitance_pF|8|/2.5/3.5||CI of OE, 3.3 V|~
theta_ja_K_W|7|105.8//199.1||junction to ambient, by package: DCT 182.6, DCU 199.1, YZP 105.8|~

@ ti/txu0101 | TXU0101 | TXU0101(?![0-9]) | Texas Instruments | 1-bit fixed-direction level translator | logic
supply_V|5|1.08//5.5||recommended operating supply voltage VCCA|
supply_b_V|5|1.08//5.5||recommended operating supply voltage VCCB|
supply_abs_max_V|4|//6.5||absolute maximum supply voltage|
quiescent_uA|7|//2.5||ICCA + ICCB, static, VI = VCCI or GND, IO = 0, VCCA and VCCB = 1.1 to 5.5 V, 25 C|^^
input_capacitance_pF|7|/2.75/||Ci of the control input, 3.3 V, 25 C|^
power_dissipation_capacitance_pF|15|/13/||CpdB per channel, A to B, outputs enabled, VCCA = VCCB = 3.3 V, 25 C|^
output_high_V|7|3.7//||VOH at VCC = 4.5 V, IOH = -12 mA, -40 to 85 C|^
output_low_V|7|//0.8||VOL at VCC = 4.5 V, IOL = 12 mA, -40 to 85 C|^

@ ti/txu0104 | TXU0104 | TXUN?0104(?![0-9]) | Texas Instruments | 4-bit fixed-direction level translator | logic
supply_V|7|1.08//5.5||recommended operating supply voltage VCCA|
supply_b_V|7|1.08//5.5||recommended operating supply voltage VCCB|
supply_abs_max_V|6|//6.5||absolute maximum supply voltage|
quiescent_uA|9|//2.5||ICCA + ICCB, static, VI = VCCI or GND, IO = 0, VCCA and VCCB = 1.1 to 5.5 V, 25 C|^^
input_capacitance_pF|9|/2.75/||Ci of the control input, 3.3 V, 25 C|^
power_dissipation_capacitance_pF|17|/13/||CpdB per channel, A to B, outputs enabled, VCCA = VCCB = 3.3 V, 25 C|^
output_high_V|9|3.7//||VOH at VCC = 4.5 V, IOH = -12 mA, -40 to 85 C|^
output_low_V|9|//0.8||VOL at VCC = 4.5 V, IOL = 12 mA, -40 to 85 C|^
propagation_delay_ns|14|//14||tpd, A to B, VCCA = VCCB = 2.5 V, -40 to 85 C|^^
theta_ja_K_W|7|87.2//176.6||junction to ambient, by package: PW 135.8, BQA 87.2, RUT 171.9, DTR 176.6|~

@ ti/txu0202 | TXU0202 | TXU0202(?![0-9]) | Texas Instruments | 2-bit level translator, one channel each way | logic
supply_V|6|1.08//5.5||recommended operating supply voltage VCCA|
supply_b_V|6|1.08//5.5||recommended operating supply voltage VCCB|
supply_abs_max_V|5|//6.5||absolute maximum supply voltage|
quiescent_uA|8|//2.5||ICCA + ICCB, static, VI = VCCI or GND, IO = 0, VCCA and VCCB = 1.1 to 5.5 V, 25 C|^^
input_capacitance_pF|8|/2.75/||Ci of the control input, 3.3 V, 25 C|^
power_dissipation_capacitance_pF|16|/13/||CpdB per channel, A to B, outputs enabled, VCCA = VCCB = 3.3 V, 25 C|^
output_high_V|8|3.7//||VOH at VCC = 4.5 V, IOH = -12 mA, -40 to 85 C|^
output_low_V|8|//0.8||VOL at VCC = 4.5 V, IOL = 12 mA, -40 to 85 C|^

@ ti/txu0204 | TXU0204 | TXU0204(?![0-9]) | Texas Instruments | 4-bit level translator, two channels each way | logic
supply_V|6|1.08//5.5||recommended operating supply voltage VCCA|
supply_b_V|6|1.08//5.5||recommended operating supply voltage VCCB|
supply_abs_max_V|5|//6.5||absolute maximum supply voltage|
quiescent_uA|8|//2.5||ICCA + ICCB, static, VI = VCCI or GND, IO = 0, VCCA and VCCB = 1.1 to 5.5 V, 25 C|^^
input_capacitance_pF|8|/2.75/||Ci of the control input, 3.3 V, 25 C|^
power_dissipation_capacitance_pF|16|/13/||CpdB per channel, A to B, outputs enabled, VCCA = VCCB = 3.3 V, 25 C|^
output_high_V|8|3.7//||VOH at VCC = 4.5 V, IOH = -12 mA, -40 to 85 C|^
output_low_V|8|//0.8||VOL at VCC = 4.5 V, IOL = 12 mA, -40 to 85 C|^
theta_ja_K_W|6|87.2//176.6||junction to ambient, by package: PW 135.8, BQA 87.2, RUT 171.9, DTR 176.6|~

@ ti/txu0304 | TXU0304 | TXU0304(?![0-9]) | Texas Instruments | 4-bit level translator, three channels one way and one back | logic
supply_V|6|1.08//5.5||recommended operating supply voltage VCCA|
supply_b_V|6|1.08//5.5||recommended operating supply voltage VCCB|
supply_abs_max_V|5|//6.5||absolute maximum supply voltage|
quiescent_uA|8|//2.5||ICCA + ICCB, static, VI = VCCI or GND, IO = 0, VCCA and VCCB = 1.1 to 5.5 V, 25 C|^^
input_capacitance_pF|8|/2.75/||Ci of the control input, 3.3 V, 25 C|^
power_dissipation_capacitance_pF|16|/13/||CpdB per channel, A to B, outputs enabled, VCCA = VCCB = 3.3 V, 25 C|^
output_high_V|8|3.7//||VOH at VCC = 4.5 V, IOH = -12 mA, -40 to 85 C|^
output_low_V|8|//0.8||VOL at VCC = 4.5 V, IOL = 12 mA, -40 to 85 C|^
theta_ja_K_W|6|87.2//176.6||junction to ambient, by package: PW 135.8, BQA 87.2, RUT 171.9, DTR 176.6|~

@ ti/txs0101 | TXS0101 | TXS0101(?![0-9]) | Texas Instruments | 1-bit open-drain level translator, automatic direction | logic
supply_V|4|1.65//3.6||recommended operating supply voltage VCCA|^
supply_b_V|4|2.3//5.5||recommended operating supply voltage VCCB|^
quiescent_uA|5|//14.4||ICCA + ICCB, static, VI = VCCI or GND, IO = 0, VCCA = 1.65 V to VCCB, VCCB = 2.3 to 5.5 V|^
input_capacitance_pF|5|//3.5||Ci of OE, VCCA = VCCB = 3.3 V|^
theta_ja_K_W|5|195.3//277.6||junction to ambient, by package: DCK 222.9, DRY 277.6, DRL 207.5, DBV 195.3|~

@ ti/txs02612 | TXS02612 | TXS02612(?![0-9]) | Texas Instruments | SDIO port expander with level translation, 1:2 | logic
supply_V|6|1.1//3.6||recommended operating supply voltage VCCA and VCCBx|^
supply_abs_max_V|5|//4.6||absolute maximum supply voltage|
quiescent_uA|7|//12||ICCA, static, inputs open or at the rails, IO = 0, VCCA and VCCBx = 1.1 to 3.6 V, -40 to 85 C; the sheet prints no sum|~
quiescent_b_uA|7|//24||ICCBx of each B-side supply, same conditions|~
input_capacitance_pF|7|/2.5/3.5||Ci of SEL and CLKA, 3.3 V|^
power_dissipation_capacitance_pF|14|/25.5/||CpdA of a data or command channel, A to B, outputs enabled, 3.3 V, f = 10 MHz|^

@ ti/txb0101 | TXB0101 | TXB0101(?![0-9]) | Texas Instruments | 1-bit push-pull level translator, automatic direction | logic
supply_V|6|1.2//3.6||recommended operating supply voltage VCCA|^
supply_b_V|6|1.65//5.5||recommended operating supply voltage VCCB|^
quiescent_uA|7|//8||ICCA + ICCB, static, VI = VCCI or GND, IO = 0, VCCA = 1.4 to 3.6 V, VCCB = 1.65 to 5.5 V, -40 to 85 C|~
input_capacitance_pF|7|/2.5/3||Ci of OE|^
io_capacitance_a_pF|7|/5/6||Cio of port A|~
io_capacitance_b_pF|7|/11/14.5||Cio of port B|~
theta_ja_K_W|6|105.8//277.6||junction to ambient, by package: DBV 192.3, DCK 266.9, DRL 204.2, YZP 105.8, DRY 277.6|~

@ ti/txb0106 | TXB0106 | TXB0106(?![0-9]) | Texas Instruments | 6-bit push-pull level translator, automatic direction | logic
supply_V|5|1.2//3.6||recommended operating supply voltage VCCA|^
supply_b_V|5|1.65//5.5||recommended operating supply voltage VCCB|^
quiescent_uA|6|//10.4||ICCA + ICCB, static, VI = VCCI or GND, IO = 0, VCCA = 1.4 to 3.6 V, VCCB = 1.65 to 5.5 V, -40 to 85 C|~
input_capacitance_pF|6|/5/6.5||Ci of OE|^
theta_ja_K_W|6|40.7//134.5||junction to ambient, by package: PW 107.2, RGY 40.7, RSV 134.5, BQB 63.4, DYY 132.0|~

@ ti/txb0304 | TXB0304 | TXB0304(?![0-9]) | Texas Instruments | 4-bit push-pull level translator, automatic direction, 0.9 to 3.6 V | logic
supply_V|4|0.9//3.6||recommended operating supply voltage VCCA and VCCB|^^
quiescent_uA|5|//10||ICCA + ICCB, static, VI = VCCI or GND, IO = 0, -40 to 85 C|^
input_capacitance_pF|5|/3/||Ci of OE, 25 C|^
theta_ja_K_W|5|116.4//131.7||junction to ambient, by package: RUT 116.4, RSV 131.7|~

@ ti/lsf0108 | LSF0108 | LSF0108(?![0-9]) | Texas Instruments | 8-bit pass-gate level translator | logic
supply_V|5|0//5.5||recommended reference voltage Vref_A, Vref_B and EN|~
quiescent_uA|6|//1.5||ICC, static, Vref_B = VEN = 5.5 V, Vref_A = 4.5 V, IO = 0|^
input_capacitance_pF|6|/40/||CI of EN|^
io_off_capacitance_pF|6|/4/6||Cio(off), VEN = 0 V|^
io_on_capacitance_pF|6|/10.5/12.5||Cio(on), VEN = 3 V|^
theta_ja_K_W|6|74.3//123||junction to ambient, by package: PW 108.8, RKS 74.3, DGS 123|~

@ ti/lsf0204 | LSF0204 | LSF0204D?(?![0-9]) | Texas Instruments | 4-bit pass-gate level translator | logic
supply_V|6|0//5.5||recommended reference voltage Vref_A, Vref_B and EN|^
quiescent_uA|7|/0.2/||ICCA + ICCB, current through GND, Vref_B = 3.3 V, Vref_A = 1.8 V, IO = 0|^
input_capacitance_pF|7|/7/||CI of Vref_A, Vref_B and EN|^
io_off_capacitance_pF|7|/5.0/6.0||Cio(off), VEN = 0 V|^
io_on_capacitance_pF|7|/10.5/13||Cio(on), VEN = Vref_A|^
theta_ja_K_W|6|83.2//195.8||junction to ambient, by package: RGY 83.2, RUT 195.8, PW 157.9, YZP 83.7|~

@ ti/ts3usb30 | TS3USB30 | TS3USB30(?![0-9E]) | Texas Instruments | USB 2.0 high-speed 2:1 switch | logic
supply_V|4|3//4.3||recommended operating supply voltage|^
supply_abs_max_V|4|//7||absolute maximum supply voltage|^
quiescent_uA|5|//1||ICC, static, VCC = 4.3 V, switch on or off|^
input_capacitance_pF|5|/1/||Cin of the control inputs|^
io_off_capacitance_pF|5|/2/||Cio(off), VCC = 3.3 V|^
io_on_capacitance_pF|5|/7/||Cio(on), VCC = 3.3 V|^
switch_on_ohm|5|/6/10||RON, VCC = 3 V, VI = 0.4 V, IO = -8 mA|^
theta_ja_K_W|5|/117.6/||junction to ambient, package RSW 117.6|~

@ ti/ts3usb30e | TS3USB30E | TS3USB30E(?![0-9]) | Texas Instruments | USB 2.0 high-speed 2:1 switch with ESD protection | logic
supply_V|4|2.7//4.3||recommended operating supply voltage|^
supply_abs_max_V|4|//7||absolute maximum supply voltage|^
quiescent_uA|5|//1||ICC, static, VCC = 4.3 V, switch on or off|^
supply_A|5|//1|1e-6|ICC, VCC = 4.3 V, II/O = 0 mA|^
input_capacitance_pF|5|/1/||Cin of the control inputs|^
io_off_capacitance_pF|5|/2/||Cio(off), VCC = 3.3 V|^
switch_on_ohm|5|/6/10||RON, VCC = 3 V, VI = 0.4 V, IO = -8 mA|^
theta_ja_K_W|5|117.6//203.1||junction to ambient, by package: DGS 203.1, RSW 117.6|~

@ ti/ts3usb221 | TS3USB221 | TS3USB221(?![0-9AE]) | Texas Instruments | USB 2.0 high-speed 2:1 switch | logic
supply_V|4|2.3//3.6||recommended operating supply voltage|^
supply_abs_max_V|4|//4.6||absolute maximum supply voltage|^
quiescent_uA|5|//30||ICC, static, VCC = 3.6 V or 2.7 V, switch on or off|^
input_capacitance_pF|5|/1/2||Cin of the control inputs|^
io_off_capacitance_pF|5|/3/4||Cio(off), VCC = 3.3 V|^
io_on_capacitance_pF|5|/5/6||Cio(on), VCC = 3.3 V|^
switch_on_ohm|5|//6||ron, VCC = 3 V, VI = 0 V, IO = 30 mA|^
theta_ja_K_W|5|57.7//204.8||junction to ambient, by package: DRC 57.7, RSE 204.8|~

@ ti/ts3usb221a | TS3USB221A | TS3USB221A(?![0-9]) | Texas Instruments | USB 2.0 high-speed 2:1 switch, low capacitance | logic
supply_V|4|2.3//3.6||recommended operating supply voltage|^
supply_abs_max_V|4|//4.6||absolute maximum supply voltage|^
quiescent_uA|5|//30||ICC, static, VCC = 3.6 V or 2.7 V, switch on or off|^
supply_A|5|//30|1e-6|ICC, VCC = 3.6 V, VIN = VCC or GND, switch on or off|^
input_capacitance_pF|5|/1.5/2.5||Cin of the control inputs|^
io_off_capacitance_pF|5|/3.5/5||Cio(off), VCC = 3.3 V|^
io_on_capacitance_pF|5|/6/7.5||Cio(on), VCC = 3.3 V|^
switch_on_ohm|5|/3/6||RON, VCC = 3 V, VI = 0 V, IO = 30 mA|^
theta_ja_K_W|5|/204.8/||junction to ambient, package RSE 204.8|~

@ ti/ts3a5018 | TS3A5018 | TS3A5018(?![0-9]) | Texas Instruments | quad SPDT analog switch, 10 ohm | logic
supply_V|4|1.65//3.6||recommended operating supply voltage|^
supply_abs_max_V|4|//4.6||absolute maximum supply voltage|^
quiescent_uA|6|/2.5/7||I+, static, V+ = 3.6 V, 25 C|^
input_capacitance_pF|6|/3/||CI of the digital inputs, 3.3 V, 25 C|^
io_off_capacitance_pF|5|/4.5/||CNC(OFF), CNO(OFF), 3.3 V, 25 C|^^
io_on_capacitance_pF|5|/16/||CNC(ON), CNO(ON), 3.3 V, 25 C|^
switch_on_ohm|5|/7/10||ron, V+ = 3 V, 25 C|^
theta_ja_K_W|4|51//184||junction to ambient, by package: D 73, DBQ 90, DGV 120, PW 108, RGY 51, RSV 184|~

@ ti/ts3a27518e | TS3A27518E | TS3A27518E?(?![0-9]) | Texas Instruments | 6-channel SPDT switch for SDIO and quad SPI | logic
supply_V|5|1.65//3.6||recommended operating supply voltage|^
supply_abs_max_V|5|//4.6||absolute maximum supply voltage|^
quiescent_uA|8|/0.04/0.3||ICC, static, VCC = 3.6 V, 25 C|^
input_capacitance_pF|7|/2/||CI of the digital inputs, 3.3 V|^
io_on_capacitance_pF|7|/21.5/||CNC(ON), CNO(ON), 3.3 V|^
switch_on_ohm|6|/4.4/6.2||ron, VCC = 3 V, 25 C|~

@ ti/ts3a4751 | TS3A4751 | TS3A4751(?![0-9]) | Texas Instruments | quad SPST analog switch, 0.9 ohm | logic
supply_V|5|1.65//3.6||recommended operating supply voltage|^
supply_abs_max_V|4|//4||absolute maximum supply voltage|^
quiescent_uA|7|//0.075||ICC, static, VCC = 3.6 V, 25 C|^
io_off_capacitance_pF|7|/23/||CNO(OFF), 25 C|^
io_on_capacitance_pF|7|/43/||CCOM(ON), 25 C|^
switch_on_ohm|7|/0.7/0.9||Ron, VCC = 2.7 V, 25 C|~
theta_ja_K_W|5|68.5//196.4||junction to ambient, by package: PW 132.3, RGY 68.5, RUC 196.4|~

@ ti/ts5a3359 | TS5A3359 | TS5A3359(?![0-9]) | Texas Instruments | SP3T analog switch, 1 ohm | logic
supply_V|4|1.65//5.5||recommended operating supply voltage|^
supply_abs_max_V|4|//6.5||absolute maximum supply voltage|^
quiescent_uA|6|/16/50|1e-3|ICC, static, VCC = 5.5 V, 25 C|^
input_capacitance_pF|6|/2.5/||CI of the digital inputs, 5 V, 25 C|^
io_off_capacitance_pF|6|/18/||CNO(OFF), 5 V, 25 C|^
io_on_capacitance_pF|6|/78/||CNO(ON), 5 V, 25 C|^
switch_on_ohm|5|/0.7/0.9||ron, VCC = 4.5 V, 25 C|~
theta_ja_K_W|5|105.8//204.2||junction to ambient, by package: DCU 204.2, YZP 105.8|~

@ ti/ts5a3166 | TS5A3166 | TS5A3166(?![0-9]) | Texas Instruments | SPST analog switch, 0.9 ohm | logic
supply_V|4|1.65//5.5||recommended operating supply voltage|^
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|^
quiescent_uA|5|/0.01/0.1||I+, static, V+ = 5.5 V, 25 C|^
input_capacitance_pF|5|/2/||CI of the digital input, 5 V, 25 C|^
io_off_capacitance_pF|5|/19/||CNO(OFF), 5 V, 25 C|^
io_on_capacitance_pF|5|/35.5/||CNO(ON), 5 V, 25 C|^
switch_on_ohm|4|/0.7/0.9||ron, V+ = 4.5 V, 25 C|~
theta_ja_K_W|4|132//252||junction to ambient, by package: DBV 206, DCK 252, YZP 132|~

@ ti/ts5a21366 | TS5A21366 | TS5A21366(?![0-9]) | Texas Instruments | dual SPST analog switch, 0.75 ohm | logic
supply_V|4|1.65//5.5||recommended operating supply voltage|^
supply_abs_max_V|4|//6.5||absolute maximum supply voltage|^
quiescent_uA|6|/7.6/9||ICC, static, VI = 1.95 V or GND, VCC = 5.5 V, 25 C|^
input_capacitance_pF|6|/2.5/||CI of the digital inputs, 5 V, 25 C|^
io_off_capacitance_pF|6|/19/||CNO(OFF), 5 V, 25 C|^
io_on_capacitance_pF|6|/33/||CNO(ON), 5 V, 25 C|^
switch_on_ohm|5|/0.75/1||rON, VCC = 4.5 V, 25 C|~
theta_ja_K_W|4|168//211.3||junction to ambient, by package: DCU 211.3, RSE 168|~

@ ti/ts5a3159 | TS5A3159 | TS5A3159(?![0-9A]) | Texas Instruments | SPDT analog switch, 1 ohm | logic
supply_V|4|1.65//5.5||recommended operating supply voltage|^
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|^
quiescent_uA|5|//0.1||I+, static, V+ = 5.5 V, -40 to 85 C|^
input_capacitance_pF|5|/2.1/||CIN of the digital input, 5 V, 25 C|^
io_off_capacitance_pF|5|/23/||CNC(OFF), CNO(OFF), 5 V, 25 C|^
io_on_capacitance_pF|5|/84/||CNC(ON), CNO(ON), 5 V, 25 C|^
switch_on_ohm|4|/0.75/1.1||ron, V+ = 4.5 V, 25 C|~
theta_ja_K_W|4|165//165||junction to ambient, by package: DBV 165, DCK 165|~

@ ti/ts5a3159a | TS5A3159A | TS5A3159A(?![0-9]) | Texas Instruments | SPDT analog switch, 1 ohm, power-off protected | logic
supply_V|4|1.65//5.5||recommended operating supply voltage|^
supply_abs_max_V|4|//6.5||absolute maximum supply voltage|^
quiescent_uA|6|/10/50|1e-3|I+, static, V+ = 5.5 V, 25 C|^
input_capacitance_pF|5|/2/||CI of the digital input, 5 V, 25 C|^
io_off_capacitance_pF|5|/18/||CNC(OFF), CNO(OFF), 5 V, 25 C|^
io_on_capacitance_pF|5|/55/||CNC(ON), CNO(ON), 5 V, 25 C|^
switch_on_ohm|5|/0.7/0.9||ron, V+ = 4.5 V, 25 C|~
theta_ja_K_W|4|123//259||junction to ambient, by package: DBV 165, DCK 259, YZP 123|~

@ ti/ts5a23159 | TS5A23159 | TS5A23159(?![0-9]) | Texas Instruments | dual SPDT analog switch, 1 ohm | logic
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|^
quiescent_uA|6|/10/50|1e-3|ICC, static, VCC = 5.5 V, 25 C|^
input_capacitance_pF|6|/2/||CI of the digital inputs, 5 V, 25 C|^
io_off_capacitance_pF|6|/18/||CNC(OFF), CNO(OFF), 5 V, 25 C|^
io_on_capacitance_pF|6|/55/||CNC(ON), CNO(ON), 5 V, 25 C|^
switch_on_ohm|5|/0.7/0.9||Ron, VCC = 4.5 V, 25 C|~
theta_ja_K_W|4|180.8//203.9||junction to ambient, by package: DGS 203.9, RSE 180.8|~

@ ti/tmux1574 | TMUX1574 | TMUX1574(?![0-9]) | Texas Instruments | 4-channel 2:1 switch, 2 GHz, power-off protected | logic
supply_V|6|1.5//5.5||VDD, power supply voltage|^
supply_abs_max_V|5|//6||absolute maximum supply voltage|^
quiescent_uA|6|/40/68||IDD, active, VDD = 1.5 to 5.5 V, typ at 3.3 V, 25 C|^
input_capacitance_pF|6|/3/||CI of the logic inputs|^
io_off_capacitance_pF|7|/3.5/6||COFF, f = 1 MHz|~
io_on_capacitance_pF|7|/7.5/12||CON, f = 1 MHz|~
switch_on_ohm|6|/2/4.5||RON, typ at 3.3 V, 25 C|^
theta_ja_K_W|5|117.4//129.2||junction to ambient, by package: PW 117.4, DYY 123.0, RSV 129.2|~

@ ti/tmux1511 | TMUX1511 | TMUX1511(?![0-9]) | Texas Instruments | quad SPST switch, 3 GHz, power-off protected | logic
supply_V|6|1.5//5.5||VDD, power supply voltage|^
supply_abs_max_V|4|//6||absolute maximum supply voltage|^
quiescent_uA|6|/37/70||IDD, VDD = 1.5 to 5.5 V, typ at 3.3 V, 25 C|^
input_capacitance_pF|6|/3/||CI of the logic inputs|^
io_off_capacitance_pF|7|/2.5/4||COFF, f = 1 MHz|^
io_on_capacitance_pF|7|/3.3/6||CON, f = 1 MHz|^
switch_on_ohm|6|/2/4.5||RON, typ at 3.3 V, 25 C|^

@ ti/ts5a4594 | TS5A4594 | TS5A4594(?![0-9]) | Texas Instruments | SPST analog switch, 8 ohm | logic
supply_V|1|2//5.5||single-supply operation|~
supply_abs_max_V|2|//6||absolute maximum supply voltage|^
quiescent_uA|4|/0.01/0.25||I+, static, V+ = 5.5 V, 25 C|^
input_capacitance_pF|4|/3/||CI of the digital input, 5 V, 25 C|^
io_off_capacitance_pF|4|/6.5/||CNO(OFF), 5 V, 25 C|^
io_on_capacitance_pF|4|/13/||CNO(ON), 5 V, 25 C|^
switch_on_ohm|3|/5/8||ron, V+ = 4.5 V, 25 C|~

@ ti/tpic6b595 | TPIC6B595 | TPIC6B595(?![0-9]) | Texas Instruments | 8-bit shift register with 50 V, 150 mA low-side outputs | driver:logic
supply_V|4|4.5//5.5||recommended logic supply voltage|^
supply_abs_max_V|4|//7||absolute maximum supply voltage|^
quiescent_uA|5|/20/100||ICC, all outputs off, VCC = 5.5 V|^
iout_max_A|4|//150|1e-3|absolute maximum continuous drain current per output, all outputs on, 25 C|^
sw_abs_max_V|4|//50||absolute maximum drain-source voltage|^
theta_ja_K_W|5|57//75.3||junction to ambient, by package: DW 75.3, N 57|~
! condition | quiescent_uA | 20 uA typ (100 uA max) with all outputs off, 150 (300) uA with all outputs on. | all outputs off

@ ti/sn74act244 | SN74ACT244 | (SN)?74ACT244(?![0-9]) | Texas Instruments | octal buffer with 3-state outputs, TTL-level inputs | logic
supply_V|4|4.5//5.5||recommended operating supply voltage|^
supply_abs_max_V|4|//7||absolute maximum supply voltage|^
quiescent_uA|6|//4||ICC, static, VI = VCC or GND, IO = 0, VCC = 5.5 V, 25 C|~
input_capacitance_pF|6|/2.5/||Ci, VCC = 5 V, 25 C|^
power_dissipation_capacitance_pF|7|/45/||Cpd per buffer, CL = 50 pF, f = 1 MHz, 25 C|^
output_low_V|6|//0.36||VOL at VCC = 4.5 V, IOL = 24 mA, 25 C|~
propagation_delay_ns|6|2/7/9||tPHL, A to Y, VCC = 5 V, 25 C|~
theta_ja_K_W|5|48.1//126.2||junction to ambient, by package: DB 117.2, DGS 123.5, DW 101.2, N 48.1, NS 106.2, PW 126.2, RKS 67.7|~
! variant | quiescent_uA propagation_delay_ns | Several makers sell a 74ACT244 with their own limits. | the Texas Instruments part

@ ti/sn74abt541b | SN74ABT541B | (SN)?74ABT541B?(?![0-9]) | Texas Instruments | octal buffer with 3-state outputs, BiCMOS | logic
supply_V|3|4.5//5.5||recommended operating supply voltage|^
supply_abs_max_V|3|//7||absolute maximum supply voltage|^
quiescent_uA|4|/5/250||ICC, outputs high, VCC = 5.5 V, VI = VCC or GND, 25 C|^
supply_A|4|/22/30|1e-3|ICC, outputs low, VCC = 5.5 V, IO = 0, 25 C|~
supply_max_A|4|/22/30|1e-3|ICC, outputs low, VCC = 5.5 V, IO = 0, 25 C, the busiest state of the sheet|~
supply_min_A|4|/5/250|1e-6|ICC, outputs high, VCC = 5.5 V, IO = 0, 25 C|~
input_capacitance_pF|4|/3/||Ci, 25 C|^
output_high_V|4|2//||VOH at VCC = 4.5 V, IOH = -24 mA, 25 C|^
output_low_V|4|//0.55||VOL at VCC = 4.5 V, IOL = 48 mA, 25 C|^
propagation_delay_ns|5|1/2.6/3.5||tPHL, A to Y, VCC = 5 V, CL = 50 pF, 25 C|^
! condition | quiescent_uA | 5 uA typ (250 uA max) with the outputs high, 22 mA typ (30 mA max) with the outputs low. | the outputs high
! variant | quiescent_uA propagation_delay_ns | Several makers sell a 74ABT541 with their own limits. | the Texas Instruments part

@ ti/sn74aup1g08 | SN74AUP1G08 | (SN)?74AUP1G08(?![0-9]) | Texas Instruments | single 2-input AND gate | logic
supply_V|5|0.8//3.6||recommended operating supply voltage|^
supply_abs_max_V|5|//4.6||absolute maximum supply voltage|^
output_max_mA|5|//20||absolute maximum output current|^
quiescent_uA|7|//0.5||ICC, static, IO = 0, VCC = 0.8 to 3.6 V, 25 C|^
input_capacitance_pF|7|/1.5/||Ci, VCC = 3.6 V, 25 C|^^
power_dissipation_capacitance_pF|8|/4.3/||Cpd, VCC = 3.3 V, f = 10 MHz, 25 C|^
output_high_V|7|2.6//||VOH at VCC = 3 V, IOH = -4 mA, 25 C|^
output_low_V|7|//0.44||VOL at VCC = 3 V, IOL = 4 mA, 25 C|^
propagation_delay_ns|8|1.5/4.7/6.2||tpd, input to output, VCC = 3.3 V, CL = 30 pF, 25 C|^
theta_ja_K_W|6|291.8//554.9||junction to ambient, by package: DBV 298.6, DCK 314.4, DRL 349.7, DSF 407.1, DRY 554.9, DPW 291.8|~
! variant | quiescent_uA propagation_delay_ns | Several makers sell a 74AUP1G08 with their own limits. | the Texas Instruments part

@ ti/sn74abt125 | SN74ABT125 | (SN)?74ABT125(?![0-9]) | Texas Instruments | quad buffer, 3-state, enable low, BiCMOS | logic
supply_V|3|4.5//5.5||recommended operating supply voltage|^
supply_abs_max_V|2|//7||absolute maximum supply voltage|^
supply_A|4|/24/30|1e-3|ICC, outputs low, VCC = 5.5 V, IO = 0|~
supply_max_A|4|/24/30|1e-3|ICC, outputs low, VCC = 5.5 V, IO = 0, the busiest state of the sheet|~
supply_min_A|4|/1/250|1e-6|ICC, outputs high, VCC = 5.5 V, IO = 0|^
input_capacitance_pF|4|/3/||Ci, VI = 2.5 V or 0.5 V|^
propagation_delay_ns|5|1/3.2/4.6||tPLH, A to Y, VCC = 5 V, CL = 50 pF, 25 C|^
theta_ja_K_W|2|47//113||junction to ambient, by package: D 86, DB 96, N 80, NS 76, PW 113, RGY 47|~

@ ti/sn74lvth125 | SN74LVTH125 | (SN)?74LVTH125(?![0-9]) | Texas Instruments | quad buffer, 3-state, enable low, bus hold, BiCMOS | logic
supply_V|3|2.7//3.6||recommended operating supply voltage|^
supply_abs_max_V|3|//4.6||absolute maximum supply voltage|^
supply_A|4|/4.5/7|1e-3|ICC, outputs low, VCC = 3.6 V, IO = 0|~
supply_max_A|4|/4.5/7|1e-3|ICC, outputs low, VCC = 3.6 V, IO = 0, the busiest state of the sheet|~
supply_min_A|4|/0.12/0.19|1e-3|ICC, outputs high or disabled, VCC = 3.6 V, IO = 0|^
input_capacitance_pF|4|/4/||Ci, VI = 3 V or 0|^
propagation_delay_ns|5|1/2/3.5||tPLH, A to Y, VCC = 3.3 V, CL = 50 pF|^
theta_ja_K_W|3|47//127||junction to ambient, by package: D 86, DB 96, DGV 127, NS 76, PW 113, RGY 47|~

@ ti/sn74f245 | SN74F245 | (SN)?74F245(?![0-9]) | Texas Instruments | octal bus transceiver | logic
supply_V|3|4.5/5/5.5||recommended operating supply voltage|^
supply_A|3|/95/|1e-3|ICC, outputs low, VCC = 5.5 V, typical at 5 V and 25 C|^
supply_max_A|3|//120|1e-3|ICC, outputs low, VCC = 5.5 V|^
supply_min_A|3|/70/90|1e-3|ICC, outputs high, VCC = 5.5 V|^
propagation_delay_ns|4|1.7/3.8/6||tPLH, A or B to B or A, VCC = 5 V, CL = 50 pF, 25 C|^

@ ti/sn74als04b | SN74ALS04B | (SN)?74ALS04B(?![0-9]) | Texas Instruments | hex inverter | logic
supply_V|2|4.5/5/5.5||recommended operating supply voltage|^
supply_A|2|/2.9/|1e-3|ICCL, all outputs low, VCC = 5.5 V, typical at 5 V and 25 C|^
supply_max_A|2|//4.2|1e-3|ICCL, all outputs low, VCC = 5.5 V|^
supply_min_A|2|/0.65/1.1|1e-3|ICCH, all outputs high, VCC = 5.5 V|^
propagation_delay_ns|3|3//11||tPLH, A to Y, VCC = 4.5 to 5.5 V, CL = 50 pF, 0 to 70 C|^

@ ti/sn74aup1g17 | SN74AUP1G17 | (SN)?74AUP1G17(?![0-9]) | Texas Instruments | single Schmitt-trigger buffer | logic
supply_V|4|0.8//3.6||recommended operating supply voltage|^
supply_abs_max_V|4|//4.6||absolute maximum supply voltage|^
quiescent_uA|7|//0.5||ICC, static, VCC = 0.8 to 3.6 V, IO = 0, 25 C|~
input_capacitance_pF|7|/1.5/||Ci, VI = VCC or GND, VCC = 3.6 V|~
output_high_V|6|2.6//||VOH at VCC = 3 V, IOH = -4 mA, 25 C|~
output_low_V|6|//0.44||VOL at VCC = 3 V, IOL = 4 mA, 25 C|~
propagation_delay_ns|7|2.7/3/4.4||tpd, A to Y, VCC = 3.3 V, CL = 5 pF, 25 C|~
theta_ja_K_W|5|146.2//489.2||junction to ambient, by package: DBV 267.2, DCK 284.1, DRL 294.7, DPW 489.2, DRY 347.8, DSF 386.2, YFP 179.3, YZP 146.2|~

@ ti/cd4020b | CD4020B | CD4020B?(?![0-9AU]) | Texas Instruments | 14-stage binary ripple counter | logic
supply_V|2|3//18||recommended operating supply voltage|~
supply_abs_max_V|1|//20||absolute maximum supply voltage|~
quiescent_uA|3|/0.04/5||IDD, static, VIN = 0 or 5 V, VDD = 5 V, 25 C|~
input_capacitance_pF|4|/5/7.5||CIN, any input|~
propagation_delay_ns|4|/180/360||tPHL, tPLH, input pulse to Q1, VDD = 5 V, CL = 50 pF, 25 C|~
transition_time_ns|4|/100/200||tTHL, tTLH, VDD = 5 V, CL = 50 pF, 25 C|~

@ ti/cd4020b | CD4024B | CD4024B?(?![0-9AU]) | Texas Instruments | 7-stage binary ripple counter | logic
supply_V|2|3//18||recommended operating supply voltage|~
supply_abs_max_V|1|//20||absolute maximum supply voltage|~
quiescent_uA|3|/0.04/5||IDD, static, VIN = 0 or 5 V, VDD = 5 V, 25 C|~
input_capacitance_pF|4|/5/7.5||CIN, any input|~
propagation_delay_ns|4|/180/360||tPHL, tPLH, input pulse to Q1, VDD = 5 V, CL = 50 pF, 25 C|~
transition_time_ns|4|/100/200||tTHL, tTLH, VDD = 5 V, CL = 50 pF, 25 C|~

@ ti/cd4022b | CD4022B | CD4022B?(?![0-9AU]) | Texas Instruments | octal counter with 8 decoded outputs | logic
supply_V|1|3//18||recommended operating supply voltage|~
supply_abs_max_V|3|//20||absolute maximum supply voltage|~
quiescent_uA|3|/0.04/5||IDD, static, VIN = 0 or 5 V, VDD = 5 V, 25 C|~
input_capacitance_pF|4|/5/||CIN, any input|~
propagation_delay_ns|4|/325/650||tPHL, tPLH, clock to decoded output, VDD = 5 V, CL = 50 pF, 25 C|~
transition_time_ns|4|/100/200||tTHL, tTLH, VDD = 5 V, CL = 50 pF, 25 C|~

@ ti/cd4023b | CD4023B | CD4023B?(?![0-9AU]) | Texas Instruments | triple 3-input NAND gate | logic
supply_V|1|3//18||recommended operating supply voltage|~
supply_abs_max_V|1|//20||absolute maximum supply voltage|~
quiescent_uA|2|/0.01/0.25||IDD, static, VIN = 0 or 5 V, VDD = 5 V, 25 C|~
input_capacitance_pF|3|/5/7.5||CIN, any input|~
propagation_delay_ns|3|/125/250||tPHL, tPLH, any input to output, VDD = 5 V, CL = 50 pF, 25 C|~
transition_time_ns|3|/100/200||tTHL, tTLH, VDD = 5 V, CL = 50 pF, 25 C|~

@ ti/cd4023b | CD4012B | CD4012B?(?![0-9AU]) | Texas Instruments | dual 4-input NAND gate | logic
supply_V|1|3//18||recommended operating supply voltage|~
supply_abs_max_V|1|//20||absolute maximum supply voltage|~
quiescent_uA|2|/0.01/0.25||IDD, static, VIN = 0 or 5 V, VDD = 5 V, 25 C|~
input_capacitance_pF|3|/5/7.5||CIN, any input|~
propagation_delay_ns|3|/125/250||tPHL, tPLH, any input to output, VDD = 5 V, CL = 50 pF, 25 C|~
transition_time_ns|3|/100/200||tTHL, tTLH, VDD = 5 V, CL = 50 pF, 25 C|~

@ ti/cd4043b | CD4043B | CD4043B?(?![0-9AU]) | Texas Instruments | quad NOR R/S latch, 3-state | logic
supply_V|1|3//18||recommended operating supply voltage|~
supply_abs_max_V|1|//20||absolute maximum supply voltage|~
quiescent_uA|2|/0.02/1||IDD, static, VIN = 0 or 5 V, VDD = 5 V, 25 C|~
input_capacitance_pF|3|/5/7.5||CIN, any input|~
propagation_delay_ns|3|/150/300||tPHL, tPLH, set or reset to Q, VDD = 5 V, CL = 50 pF, 25 C|~
transition_time_ns|3|/100/200||tTHL, tTLH, VDD = 5 V, CL = 50 pF, 25 C|~

@ ti/cd4043b | CD4044B | CD4044B?(?![0-9AU]) | Texas Instruments | quad NAND R/S latch, 3-state | logic
supply_V|1|3//18||recommended operating supply voltage|~
supply_abs_max_V|1|//20||absolute maximum supply voltage|~
quiescent_uA|2|/0.02/1||IDD, static, VIN = 0 or 5 V, VDD = 5 V, 25 C|~
input_capacitance_pF|3|/5/7.5||CIN, any input|~
propagation_delay_ns|3|/150/300||tPHL, tPLH, set or reset to Q, VDD = 5 V, CL = 50 pF, 25 C|~
transition_time_ns|3|/100/200||tTHL, tTLH, VDD = 5 V, CL = 50 pF, 25 C|~

@ ti/cd4072b | CD4071B | CD4071B?(?![0-9AU]) | Texas Instruments | quad 2-input OR gate | logic
supply_V|1|3//18||recommended operating supply voltage|~
supply_abs_max_V|2|//20||absolute maximum supply voltage|~
quiescent_uA|1|/0.01/0.25||IDD, static, VIN = 0 or 5 V, VDD = 5 V, 25 C|~
input_capacitance_pF|2|/5/7.5||CIN, any input|~
propagation_delay_ns|2|/125/250||tPHL, tPLH, any input to output, VDD = 5 V, CL = 50 pF, 25 C|~
transition_time_ns|2|/100/200||tTHL, tTLH, VDD = 5 V, CL = 50 pF, 25 C|~

@ ti/cd4072b | CD4072B | CD4072B?(?![0-9AU]) | Texas Instruments | dual 4-input OR gate | logic
supply_V|1|3//18||recommended operating supply voltage|~
supply_abs_max_V|2|//20||absolute maximum supply voltage|~
quiescent_uA|1|/0.01/0.25||IDD, static, VIN = 0 or 5 V, VDD = 5 V, 25 C|~
input_capacitance_pF|2|/5/7.5||CIN, any input|~
propagation_delay_ns|2|/125/250||tPHL, tPLH, any input to output, VDD = 5 V, CL = 50 pF, 25 C|~
transition_time_ns|2|/100/200||tTHL, tTLH, VDD = 5 V, CL = 50 pF, 25 C|~

@ ti/cd4072b | CD4075B | CD4075B?(?![0-9AU]) | Texas Instruments | triple 3-input OR gate | logic
supply_V|1|3//18||recommended operating supply voltage|~
supply_abs_max_V|2|//20||absolute maximum supply voltage|~
quiescent_uA|1|/0.01/0.25||IDD, static, VIN = 0 or 5 V, VDD = 5 V, 25 C|~
input_capacitance_pF|2|/5/7.5||CIN, any input|~
propagation_delay_ns|2|/125/250||tPHL, tPLH, any input to output, VDD = 5 V, CL = 50 pF, 25 C|~
transition_time_ns|2|/100/200||tTHL, tTLH, VDD = 5 V, CL = 50 pF, 25 C|~

@ ti/cd4099b | CD4099B | CD4099B?(?![0-9AU]) | Texas Instruments | 8-bit addressable latch | logic
supply_V|2|3//18||recommended operating supply voltage|~
supply_abs_max_V|1|//20||absolute maximum supply voltage|~
quiescent_uA|3|/0.04/5||IDD, static, VIN = 0 or 5 V, VDD = 5 V, 25 C|~
input_capacitance_pF|4|/5/7.5||CIN, any input|~
propagation_delay_ns|4|/200/400||tPHL, tPLH, data to output, VDD = 5 V, CL = 50 pF, 25 C|~
transition_time_ns|4|/100/200||tTHL, tTLH, VDD = 5 V, CL = 50 pF, 25 C|~

@ ti/cd4514b | CD4514B | CD4514B?(?![0-9AU]) | Texas Instruments | 4-bit latch and 4-to-16 line decoder, outputs high | logic
supply_V|1|3//18||recommended operating supply voltage|~
supply_abs_max_V|1|//20||absolute maximum supply voltage|~
quiescent_uA|2|/0.04/5||IDD, static, VIN = 0 or 5 V, VDD = 5 V, 25 C|~
input_capacitance_pF|3|/5/7.5||CIN, any input|~
propagation_delay_ns|3|/485/970||tPHL, tPLH, strobe or data to output, VDD = 5 V, CL = 50 pF, 25 C|~
transition_time_ns|3|/100/200||tTHL, tTLH, VDD = 5 V, CL = 50 pF, 25 C|~

@ ti/cd4514b | CD4515B | CD4515B?(?![0-9AU]) | Texas Instruments | 4-bit latch and 4-to-16 line decoder, outputs low | logic
supply_V|1|3//18||recommended operating supply voltage|~
supply_abs_max_V|1|//20||absolute maximum supply voltage|~
quiescent_uA|2|/0.04/5||IDD, static, VIN = 0 or 5 V, VDD = 5 V, 25 C|~
input_capacitance_pF|3|/5/7.5||CIN, any input|~
propagation_delay_ns|3|/485/970||tPHL, tPLH, strobe or data to output, VDD = 5 V, CL = 50 pF, 25 C|~
transition_time_ns|3|/100/200||tTHL, tTLH, VDD = 5 V, CL = 50 pF, 25 C|~

@ ti/cd4518b | CD4518B | CD4518B?(?![0-9AU]) | Texas Instruments | dual BCD up-counter | logic
supply_V|3|3//18||recommended operating supply voltage|~
supply_abs_max_V|1|//20||absolute maximum supply voltage|~
quiescent_uA|2|/0.04/5||IDD, static, VIN = 0 or 5 V, VDD = 5 V, 25 C|~
input_capacitance_pF|3|/5/7.5||CIN, any input|~
propagation_delay_ns|3|/280/560||tPHL, tPLH, clock or enable to output, VDD = 5 V, CL = 50 pF, 25 C|~
transition_time_ns|3|/100/200||tTHL, tTLH, VDD = 5 V, CL = 50 pF, 25 C|~

@ ti/cd4518b | CD4520B | CD4520B?(?![0-9AU]) | Texas Instruments | dual binary up-counter | logic
supply_V|3|3//18||recommended operating supply voltage|~
supply_abs_max_V|1|//20||absolute maximum supply voltage|~
quiescent_uA|2|/0.04/5||IDD, static, VIN = 0 or 5 V, VDD = 5 V, 25 C|~
input_capacitance_pF|3|/5/7.5||CIN, any input|~
propagation_delay_ns|3|/280/560||tPHL, tPLH, clock or enable to output, VDD = 5 V, CL = 50 pF, 25 C|~
transition_time_ns|3|/100/200||tTHL, tTLH, VDD = 5 V, CL = 50 pF, 25 C|~

@ ti/cd4027b | CD4027B | CD4027B?(?![0-9AU]) | Texas Instruments | dual J-K flip-flop with set and reset | logic
supply_V|4|3//18||recommended operating supply voltage|~
supply_abs_max_V|4|//20||absolute maximum supply voltage|~
quiescent_uA|5|/0.02/1||IDD, static, VIN = 0 or 5 V, VDD = 5 V, 25 C|~
input_capacitance_pF|6|/5/7.5||CIN, any input|~
propagation_delay_ns|5|/150/300||tPHL, tPLH, clock to Q, VDD = 5 V, CL = 50 pF, 25 C|~
transition_time_ns|5|/100/200||tTHL, tTLH, VDD = 5 V, CL = 50 pF, 25 C|~

@ ti/cd4067b | CD4067B | CD4067B?(?![0-9AU]) | Texas Instruments | 16-channel analog multiplexer | logic
supply_V|5|3//18||recommended operating supply voltage|~
supply_abs_max_V|5|//20||absolute maximum supply voltage|~
quiescent_uA|6|/5/14.5||IDD, static, VDD = 5 V, 25 C|~
input_capacitance_pF|7|/5/7.5||CIN, control input|~
switch_on_ohm|6|/470/1050||RON, VDD = 5 V, 25 C|~
theta_ja_K_W|6|101.8//109.7||junction to ambient, by package: D 109.7, PW 101.8|~

@ ti/sn74ls132 | SN74LS132 | (SN|DM|HD)?74LS132(?![0-9]) | Texas Instruments | quad 2-input NAND gate, Schmitt trigger | logic
supply_V|4|4.75/5/5.25||recommended operating supply voltage|~
supply_A|4|/8.2/|1e-3|ICC, VCC = MAX, all outputs low, typical at 5 V and 25 C|~
supply_max_A|4|//14|1e-3|ICC, VCC = MAX, all outputs low|~
supply_min_A|4|/5.9/11|1e-3|ICC, VCC = MAX, all outputs high|~
propagation_delay_ns|4|/15/22||tPLH, tPHL, A or B to Y, VCC = 5 V, CL = 15 pF, 25 C|~

@ ti/sn74ls151 | SN74LS151 | (SN|DM|HD)?74LS151(?![0-9]) | Texas Instruments | 8-to-1 data selector | logic
supply_V|5|4.75/5/5.25||recommended operating supply voltage|~
supply_A|5|/6/|1e-3|ICC, VCC = MAX, outputs open, all inputs at 4.5 V, typical at 5 V and 25 C|~
supply_max_A|5|//10|1e-3|ICC, VCC = MAX, outputs open, all inputs at 4.5 V|~
propagation_delay_ns|5|/20/32||tPLH, any D to Y, VCC = 5 V, CL = 15 pF, 25 C|~
% Revised March 1988

@ ti/sn74ls155a | SN74LS155A | (SN|DM|HD)?74LS155A?(?![0-9]) | Texas Instruments | dual 2-to-4 line decoder | logic
supply_V|6|4.75/5/5.25||recommended operating supply voltage|~
supply_A|6|/6.1/|1e-3|ICC, VCC = MAX, outputs open, typical at 5 V and 25 C|~
supply_max_A|6|//10|1e-3|ICC, VCC = MAX, outputs open|~
propagation_delay_ns|6|/19/30||tPHL, A or B to Y, 3 levels of logic, VCC = 5 V, CL = 15 pF, 25 C|~

@ ti/sn74ls164 | SN74LS164 | (SN|DM|HD)?74LS164(?![0-9]) | Texas Instruments | 8-bit parallel-out serial shift register | logic
supply_V|5|4.75/5/5.25||recommended operating supply voltage|~
supply_abs_max_V|5|//7||absolute maximum supply voltage|~
supply_A|5|/16/|1e-3|ICC, VCC = MAX, typical at 5 V and 25 C|~
supply_max_A|5|//27|1e-3|ICC, VCC = MAX|~
propagation_delay_ns|5|/21/32||tPHL, clock to Q, VCC = 5 V, CL = 15 pF, 25 C|~
% Revised March 1988

@ ti/sn74ls193 | SN74LS193 | (SN|DM|HD)?74LS193(?![0-9]) | Texas Instruments | 4-bit binary up/down counter, dual clock | logic
supply_V|8|4.75/5/5.25||recommended operating supply voltage|~
supply_A|8|/19/|1e-3|ICC, VCC = MAX, typical at 5 V and 25 C|~
supply_max_A|8|//34|1e-3|ICC, VCC = MAX|~
propagation_delay_ns|8|/30/47||tPHL, up or down to Q, VCC = 5 V, CL = 15 pF, 25 C|~

@ ti/sn74ls193 | SN74LS192 | (SN|DM|HD)?74LS192(?![0-9]) | Texas Instruments | 4-bit BCD up/down counter, dual clock | logic
supply_V|8|4.75/5/5.25||recommended operating supply voltage|~
supply_A|8|/19/|1e-3|ICC, VCC = MAX, typical at 5 V and 25 C|~
supply_max_A|8|//34|1e-3|ICC, VCC = MAX|~
propagation_delay_ns|8|/30/47||tPHL, up or down to Q, VCC = 5 V, CL = 15 pF, 25 C|~

@ ti/sn74ls257b | SN74LS257B | (SN|DM|HD)?74LS257B?(?![0-9]) | Texas Instruments | quad 2-to-1 data selector, 3-state | logic
supply_V|4|4.75/5/5.25||recommended operating supply voltage|~
supply_A|4|/13/|1e-3|ICC, VCC = MAX, all outputs off, typical at 5 V and 25 C|~
supply_max_A|4|//19|1e-3|ICC, VCC = MAX, all outputs off|~
supply_min_A|4|/8/12|1e-3|ICC, VCC = MAX, all outputs high|~
propagation_delay_ns|4|/10/15||tPHL, data to output, VCC = 5 V, CL = 45 pF, 25 C|~

@ ti/sn74ls257b | SN74LS258B | (SN|DM|HD)?74LS258B?(?![0-9]) | Texas Instruments | quad 2-to-1 data selector, inverting, 3-state | logic
supply_V|4|4.75/5/5.25||recommended operating supply voltage|~
supply_A|4|/11/|1e-3|ICC, VCC = MAX, all outputs off, typical at 5 V and 25 C|~
supply_max_A|4|//16|1e-3|ICC, VCC = MAX, all outputs off|~
supply_min_A|4|/6/9|1e-3|ICC, VCC = MAX, all outputs high|~
propagation_delay_ns|4|/11/17||tPHL, data to output, VCC = 5 V, CL = 45 pF, 25 C|~

@ ti/sn74ls259b | SN74LS259B | (SN|DM|HD)?74LS259B?(?![0-9]) | Texas Instruments | 8-bit addressable latch | logic
supply_V|4|4.75/5/5.25||recommended operating supply voltage|~
supply_A|4|/22/|1e-3|ICC, VCC = MAX, typical at 5 V and 25 C|~
supply_max_A|4|//36|1e-3|ICC, VCC = MAX|~
propagation_delay_ns|4|/19/30||tPLH, data to Q, VCC = 5 V, CL = 15 pF, 25 C|~

@ ti/sn74ls283 | SN74LS283 | (SN|DM|HD)?74LS283(?![0-9]) | Texas Instruments | 4-bit binary full adder | logic
supply_V|4|4.75/5/5.25||recommended operating supply voltage|~
supply_A|4|/22/|1e-3|ICC, VCC = MAX, all inputs grounded, typical at 5 V and 25 C|~
supply_max_A|4|//39|1e-3|ICC, VCC = MAX, all inputs grounded|~
propagation_delay_ns|4|/15/24||tPLH, A or B to sum, VCC = 5 V, CL = 15 pF, 25 C|~

@ ti/sn74ls367a | SN74LS367A | (SN|DM|HD)?74LS367A?(?![0-9]) | Texas Instruments | hex bus driver, 3-state | logic
supply_V|6|4.75/5/5.25||recommended operating supply voltage|~
supply_A|6|/14/|1e-3|ICC, VCC = MAX, typical at 5 V and 25 C|~
supply_max_A|6|//24|1e-3|ICC, VCC = MAX|~
propagation_delay_ns|7|/9/22||tPHL, A to Y, VCC = 5 V, CL = 45 pF, 25 C|~
% Revised March 1988

@ ti/sn74ls367a | SN74LS365A | (SN|DM|HD)?74LS365A?(?![0-9]) | Texas Instruments | hex bus driver, 3-state, common enable | logic
supply_V|6|4.75/5/5.25||recommended operating supply voltage|~
supply_A|6|/14/|1e-3|ICC, VCC = MAX, typical at 5 V and 25 C|~
supply_max_A|6|//24|1e-3|ICC, VCC = MAX|~
propagation_delay_ns|7|/9/22||tPHL, A to Y, VCC = 5 V, CL = 45 pF, 25 C|~
% Revised March 1988

@ ti/sn74ls390 | SN74LS390 | (SN|DM|HD)?74LS390(?![0-9]) | Texas Instruments | dual 4-bit decade counter | logic
supply_V|7|4.75/5/5.25||recommended operating supply voltage|~
supply_abs_max_V|7|//7||absolute maximum supply voltage|~
supply_A|7|/15/|1e-3|ICC, VCC = MAX, typical at 5 V and 25 C|~
supply_max_A|7|//26|1e-3|ICC, VCC = MAX|~
propagation_delay_ns|8|/13/20||tPHL, A to QA, VCC = 5 V, CL = 15 pF, 25 C|~

@ ti/sn74ls42 | SN74LS42 | (SN|DM|HD)?74LS42(?![0-9]) | Texas Instruments | BCD to 10-line decimal decoder | logic
supply_V|6|4.75/5/5.25||recommended operating supply voltage|~
supply_A|6|/7/|1e-3|ICC, VCC = MAX, typical at 5 V and 25 C|~
supply_max_A|6|//13|1e-3|ICC, VCC = MAX|~
propagation_delay_ns|6|/20/30||tPHL, input to output, 3 levels of logic, VCC = 5 V, CL = 15 pF, 25 C|~

@ ti/sn74ls540 | SN74LS540 | (SN|DM|HD)?74LS540(?![0-9]) | Texas Instruments | octal buffer, inverting, 3-state | logic
supply_V|3|4.75/5/5.25||recommended operating supply voltage|~
supply_A|3|/30/|1e-3|ICC, VCC = MAX, outputs disabled, typical at 5 V and 25 C|~
supply_max_A|3|//52|1e-3|ICC, VCC = MAX, outputs disabled|~
supply_min_A|3|/13/25|1e-3|ICC, VCC = MAX, outputs high|~
propagation_delay_ns|4|/9/15||tPLH, A to Y, VCC = 5 V, CL = 45 pF, 25 C|~

@ ti/sn74ls73a | SN74LS73A | (SN|DM|HD)?74LS73A?(?![0-9]) | Texas Instruments | dual J-K flip-flop with clear | logic
supply_V|5|4.75/5/5.25||recommended operating supply voltage|~
supply_A|5|/4/|1e-3|ICC, VCC = MAX, typical at 5 V and 25 C|~
supply_max_A|5|//6|1e-3|ICC, VCC = MAX|~
propagation_delay_ns|5|/15/20||tPLH, tPHL, clear or clock to Q, VCC = 5 V, CL = 15 pF, 25 C|~

@ ti/sn74ls670 | SN74LS670 | (SN|DM|HD)?74LS670(?![0-9]) | Texas Instruments | 4-by-4 register file, 3-state | logic
supply_V|4|4.75/5/5.25||recommended operating supply voltage|~
supply_abs_max_V|4|//7||absolute maximum supply voltage|~
supply_A|5|/30/|1e-3|ICC, VCC = MAX, typical at 5 V and 25 C|~
supply_max_A|5|//50|1e-3|ICC, VCC = MAX|~
propagation_delay_ns|5|/25/45||tPHL, read select to Q, VCC = 5 V, CL = 15 pF, 25 C|~

@ ti/sn7447a | SN74LS47 | (SN|DM|HD)?74LS47(?![0-9]) | Texas Instruments | BCD to seven-segment decoder, open-collector outputs | logic
supply_V|11|4.75/5/5.25||recommended operating supply voltage|~
supply_abs_max_V|11|//7||absolute maximum supply voltage|~
supply_A|11|/7/|1e-3|ICC, VCC = MAX, typical at 5 V and 25 C|~
supply_max_A|11|//13|1e-3|ICC, VCC = MAX|~
output_voltage_max_V|11|//15||off-state output voltage, recommended operating conditions|~
propagation_delay_ns|11|//100||turn-on and turn-off time, A to segment, VCC = 5 V, CL = 15 pF, 25 C|~

@ ti/sn7447a | SN7447A | SN7447A?(?![0-9]) | Texas Instruments | BCD to seven-segment decoder, open-collector outputs | logic
supply_V|9|4.75/5/5.25||recommended operating supply voltage|~
supply_abs_max_V|9|//7||absolute maximum supply voltage|~
supply_A|9|/64/|1e-3|ICC, VCC = MAX, typical at 5 V and 25 C|~
supply_max_A|9|//103|1e-3|ICC, VCC = MAX|~
output_voltage_max_V|9|//15||off-state output voltage, recommended operating conditions|~
propagation_delay_ns|9|//100||turn-on and turn-off time, A to segment, VCC = 5 V, CL = 15 pF, 25 C|~

@ ti/sn74145 | SN74145 | (SN|DM|HD)?74145(?![0-9]) | Texas Instruments | BCD to decimal decoder and driver, open-collector outputs | logic
supply_V|2|4.75/5/5.25||recommended operating supply voltage|~
supply_A|2|/43/|1e-3|ICC, VCC = MAX, all inputs grounded, outputs open, typical at 5 V and 25 C|~
supply_max_A|2|//70|1e-3|ICC, VCC = MAX, all inputs grounded, outputs open|~
output_voltage_max_V|2|//15||off-state output voltage, recommended operating conditions|~
propagation_delay_ns|2|//50||tPLH, tPHL, input to output, VCC = 5 V, CL = 15 pF, 25 C|~
% Revised March 1988

@ ti/sn7400 | SN7400 | SN7400(?![0-9]) | Texas Instruments | quad 2-input NAND gate, TTL | logic
supply_V|4|4.75/5/5.25||recommended operating supply voltage|~
supply_abs_max_V|4|//7||absolute maximum supply voltage|~
supply_A|6|/12/|1e-3|ICC, VCC = MAX, all outputs low, typical at 5 V and 25 C|~
supply_max_A|6|//22|1e-3|ICC, VCC = MAX, all outputs low|~
supply_min_A|6|/4/8|1e-3|ICC, VCC = MAX, all outputs high|~
propagation_delay_ns|7|/11/22||tPLH, A or B to Y, VCC = 5 V, CL = 15 pF, 25 C|~
theta_ja_K_W|6|54.8//102.8||junction to ambient, by package: D 90.9, DB 102.8, N 54.8, NS 89.7|~

@ ti/sn7404 | SN7404 | SN7404(?![0-9]) | Texas Instruments | hex inverter, TTL | logic
supply_V|5|4.75/5/5.25||recommended operating supply voltage|~
supply_abs_max_V|5|//7||absolute maximum supply voltage|~
supply_A|5|/18/|1e-3|ICC, VCC = MAX, all outputs low, typical at 5 V and 25 C|~
supply_max_A|5|//33|1e-3|ICC, VCC = MAX, all outputs low|~
supply_min_A|5|/6/12|1e-3|ICC, VCC = MAX, all outputs high|~
propagation_delay_ns|6|/12/22||tPLH, A to Y, VCC = 5 V, CL = 15 pF, 25 C|~
theta_ja_K_W|5|76//96||junction to ambient, by package: D 86, DB 96, N 80, NS 76|~

@ ti/sn7406 | SN7406 | SN7406(?![0-9]) | Texas Instruments | hex inverting buffer, open-collector high-voltage outputs | logic
supply_V|3|4.75/5/5.25||recommended operating supply voltage|~
supply_abs_max_V|2|//7||absolute maximum supply voltage|~
supply_A|3|/32/|1e-3|ICC, VCC = MAX, all outputs low, typical at 5 V and 25 C|~
supply_max_A|3|//51|1e-3|ICC, VCC = MAX, all outputs low|~
supply_min_A|3|/30/48|1e-3|ICC, VCC = MAX, all outputs high|~
propagation_delay_ns|3|/15/23||tPHL, A to Y, VCC = 5 V, CL = 15 pF, 25 C|~
theta_ja_K_W|2|76//86||junction to ambient, by package: D 86, N 80, NS 76|~

@ ti/sn7407 | SN7407 | SN7407(?![0-9]) | Texas Instruments | hex buffer, open-collector high-voltage outputs | logic
supply_V|4|4.75/5/5.25||recommended operating supply voltage|~
supply_abs_max_V|4|//7||absolute maximum supply voltage|~
supply_A|5|/29/|1e-3|ICC, VCC = MAX, all outputs high, typical at 5 V and 25 C|~
supply_max_A|5|//41|1e-3|ICC, VCC = MAX, all outputs high|~
supply_min_A|5|/21/30|1e-3|ICC, VCC = MAX, all outputs low|~
propagation_delay_ns|5|/20/30||tPHL, A to Y, VCC = 5 V, CL = 15 pF, 25 C|~

@ ti/cd4041ub | CD4041UB | CD4041UB?(?![0-9AB]) | Texas Instruments | quad true/complement buffer | logic
supply_V|1|3//18||recommended operating supply voltage|~
supply_abs_max_V|1|//20||absolute maximum supply voltage|~
quiescent_uA|2|/0.02/1||IDD, static, VIN = 0 or 5 V, VDD = 5 V, 25 C|~
input_capacitance_pF|2|/15/22.5||CIN, any input|~
propagation_delay_ns|2|/60/120||tPHL, tPLH, input to output, VDD = 5 V, CL = 50 pF, 25 C|~
transition_time_ns|2|/40/80||tTHL, tTLH, VDD = 5 V, CL = 50 pF, 25 C|~

@ ti/cd4049ub | CD4049UB | CD4049(UB)?(?![0-9AB]) | Texas Instruments | hex inverting buffer, high-to-low level shifter | logic
supply_V|6|3//18||recommended operating supply voltage|~
supply_abs_max_V|5|//20||absolute maximum supply voltage|~
quiescent_uA|8|/0.02/1||IDD, static, VIN = 0 or 5 V, VCC = 5 V, 25 C|~
input_capacitance_pF|11|/15/22.5||CIN of the CD4049UB|~
propagation_delay_ns|11|/60/120||tPLH, input to output of the CD4049UB, VIN = 5 V, CL = 50 pF, 25 C|~
transition_time_ns|11|/80/160||tTLH, VIN = VCC = 5 V, CL = 50 pF, 25 C|~

@ ti/tmux4053 | TMUX4051 | TMUX4051(?![0-9]) | Texas Instruments | 8-channel analog multiplexer, 1.8 V logic inputs | logic
supply_V|8|5//24||recommended supply voltage VDD, VSS = 0 V|~
supply_abs_max_V|7|//28||absolute maximum supply voltage VDD - VSS|~
quiescent_uA|9|/17/60||IDD, static, VDD = 5 V, VSS = 0 V, 25 C|~
input_capacitance_pF|10|/2/||CIN, 25 C|~
switch_on_ohm|10|/75/1050||RON, VDD = 5 V, VSS = 0 V, 25 C|~
io_on_capacitance_pF|11|/13/||CS(ON), CD(ON), VDD = 5 V, VSS = -5 V|~
theta_ja_K_W|8|70.5//138.9||junction to ambient, by package: PW 116.5, DYY 138.9, BQB 70.5|~

@ ti/tmux4053 | TMUX4052 | TMUX4052(?![0-9]) | Texas Instruments | dual 4-channel analog multiplexer, 1.8 V logic inputs | logic
supply_V|8|5//24||recommended supply voltage VDD, VSS = 0 V|~
supply_abs_max_V|7|//28||absolute maximum supply voltage VDD - VSS|~
quiescent_uA|9|/17/60||IDD, static, VDD = 5 V, VSS = 0 V, 25 C|~
input_capacitance_pF|10|/2/||CIN, 25 C|~
switch_on_ohm|10|/75/1050||RON, VDD = 5 V, VSS = 0 V, 25 C|~
io_on_capacitance_pF|11|/8/||CS(ON), CD(ON), VDD = 5 V, VSS = -5 V|~
theta_ja_K_W|8|70.5//138.9||junction to ambient, by package: PW 116.5, DYY 138.9, BQB 70.5|~

@ ti/tmux4053 | TMUX4053 | TMUX4053(?![0-9]) | Texas Instruments | triple 2-channel analog multiplexer, 1.8 V logic inputs | logic
supply_V|8|5//24||recommended supply voltage VDD, VSS = 0 V|~
supply_abs_max_V|7|//28||absolute maximum supply voltage VDD - VSS|~
quiescent_uA|9|/17/60||IDD, static, VDD = 5 V, VSS = 0 V, 25 C|~
input_capacitance_pF|10|/2/||CIN, 25 C|~
switch_on_ohm|10|/75/1050||RON, VDD = 5 V, VSS = 0 V, 25 C|~
io_on_capacitance_pF|11|/10/||CS(ON), CD(ON), VDD = 5 V, VSS = -5 V|~
theta_ja_K_W|8|70.5//138.9||junction to ambient, by package: PW 116.5, DYY 138.9, BQB 70.5|~

@ ti/tmux1108 | TMUX1108 | TMUX1108(?![0-9]) | Texas Instruments | 8-channel precision analog multiplexer | logic
supply_V|4|1.08//5.5||recommended single supply voltage|~
supply_abs_max_V|4|//6||absolute maximum supply voltage|~
quiescent_uA|6|/0.008/||IDD, static, logic inputs = 0 V or 5.5 V, VDD = 5 V, 25 C|~
input_capacitance_pF|6|/1/||CIN, logic input, 25 C|~
switch_on_ohm|5|/2.5/4||RON, VDD = 5 V, 25 C|~
io_on_capacitance_pF|6|/65/||CS(ON), CD(ON), f = 1 MHz, 25 C|~
theta_ja_K_W|5|118.9//134.6||junction to ambient, by package: PW 118.9, RSV 134.6|~

@ ti/tpic6c595 | TPIC6C595 | TPIC6C595(?![0-9]) | Texas Instruments | 8-bit shift register with open-drain power outputs, 33 V | driver:logic
supply_V|4|4.5//5.5||recommended logic supply voltage|~
supply_abs_max_V|4|//7||absolute maximum logic supply voltage|~
supply_A|5|/150/|1e-6|ICC, logic supply, all outputs on, VCC = 5.5 V|~
supply_max_A|5|//5|1e-3|ICC(FRQ), logic supply, fSRCK = 5 MHz, CL = 30 pF, all outputs off|~
supply_min_A|5|/20/200|1e-6|ICC, logic supply, all outputs off, VCC = 5.5 V|~
switch_on_ohm|5|/6.5/9||rDS(on), ID = 50 mA, VCC = 4.5 V, 25 C|~
propagation_delay_ns|6|/80/||tPLH, enable to drain output, CL = 30 pF, ID = 75 mA, 25 C|~
theta_ja_K_W|5|51.5//109.7||junction to ambient, by package: D 82.3, N 51.5, PW 109.7|~

@ ti/tpic6c596 | TPIC6C596 | TPIC6C596(?![0-9]) | Texas Instruments | 8-bit shift register with open-drain power outputs, 33 V, delayed serial output | driver:logic
supply_V|4|4.5//5.5||recommended logic supply voltage|~
supply_abs_max_V|4|//7||absolute maximum logic supply voltage|~
supply_A|5|/150/|1e-6|ICC, logic supply, all outputs on, VCC = 5.5 V|~
supply_max_A|5|//5|1e-3|ICC(FRQ), logic supply, fSRCK = 5 MHz, CL = 30 pF, all outputs off|~
supply_min_A|5|/20/200|1e-6|ICC, logic supply, all outputs off, VCC = 5.5 V|~
switch_on_ohm|5|/6.5/9||rDS(on), ID = 50 mA, VCC = 4.5 V, 25 C|~
propagation_delay_ns|6|/80/||tPLH, enable to drain output, CL = 30 pF, ID = 75 mA, 25 C|~
theta_ja_K_W|5|51.5//109.7||junction to ambient, by package: PW 109.7, D 83.7, N 51.5|~

@ ti/tpl7407la | TPL7407LA | TPL7407LA(?![0-9]) | Texas Instruments | seven NMOS low-side drivers with clamp diodes, 30 V | driver:logic
iout_max_A|4|//500|1e-3|continuous drain current of one output, recommended limit; the absolute maximum is 600 mA|~
sw_abs_max_V|4|//32||absolute maximum output voltage|~
switch_low_side_mohm|5|/430/900|5|computed: VOL 430 mV typ, 900 mV max at 200 mA, input at 1.5 V or more|~
supply_A|5|/17/|1e-6|ICOM, static current into the COM pin, VCOM = 6.5 V to 30 V|~
supply_max_A|5|//30|1e-6|ICOM, static current into the COM pin, VCOM = 6.5 V to 30 V, maximum|~
input_capacitance_pF|5|/5/||Ci, VI = 0, f = 100 kHz|~

@ ti/uln2803c | ULN2803C | ULN2803C(?![0-9]) | Texas Instruments | eight Darlington low-side drivers with clamp diodes, 50 V | driver:logic
iout_max_A|4|//500|1e-3|absolute maximum peak collector current|~
sw_abs_max_V|4|//50||absolute maximum collector-emitter voltage|~
vce_sat_V|5|/1/1.3||VCE(sat), II = 350 uA, IC = 200 mA, 25 C|~
input_capacitance_pF|5|/15/25||CI, VI = 0 V, f = 1 MHz, 25 C|~
theta_ja_K_W|4|/75.4/||junction to ambient, package DW 75.4|~
# The part has no supply pin: its loss is the saturation voltage times the load current.

@ ti/ts5a23157 | TS5A23157 | TS5A23157(?![0-9]) | Texas Instruments | dual SPDT analog switch | logic
supply_V|4|1.65//5.5||recommended operating supply voltage|~
supply_abs_max_V|4|//6.5||absolute maximum supply voltage|~
quiescent_uA|6|//1||I+, VIN = V+ or GND, V+ = 5.5 V, 25 C|~
input_capacitance_pF|5|/2.8/||CIN, digital input, V+ = 5 V, 25 C|~
switch_on_ohm|5|//10||ron, V+ = 4.5 V, ICOM = -30 mA, -40 to 85 C|~
io_off_capacitance_pF|5|/5.5/||CNC(OFF), CNO(OFF), V+ = 5 V, 25 C|~
io_on_capacitance_pF|5|/17.5/||CCOM(ON), V+ = 5 V, 25 C|~
theta_ja_K_W|4|210.5//215.4||junction to ambient, by package: DGS 210.5, RSE 215.4|~

@ ti/ts3usb3000 | TS3USB3000 | TS3USB3000(?![0-9]) | Texas Instruments | dual SPDT switch for USB 2.0 and MHL | logic
supply_V|5|2.3//4.8||recommended operating supply voltage|~
supply_abs_max_V|5|//5.5||absolute maximum supply voltage|~
quiescent_uA|7|/30/50||ICC, VCC = 4.8 V, VIN = VCC or GND, switch on or off|~
supply_A|7|/30/|1e-6|ICC, VCC = 4.8 V, VIN = VCC or GND, VI/O = 0 V, switch on or off|~
supply_max_A|7|//50|1e-6|ICC, VCC = 4.8 V, VIN = VCC or GND, VI/O = 0 V, switch on or off|~
input_capacitance_pF|7|/2.2/||CI, digital input, VCC = 3.3 V|~
switch_on_ohm|6|/4.6/7.5||RON of the USB path, VCC = 2.3 V|~
io_on_capacitance_pF|7|/1.4/2||CON(USB), VCC = 3.3 V, f = 240 MHz|~
io_off_capacitance_pF|7|/1.6/2||COFF(USB), VCC = 3.3 V, f = 240 MHz|~
theta_ja_K_W|6|/191.6/||junction to ambient, package RSE 191.6|~

@ ti/ts5a9411 | TS5A9411 | TS5A9411(?![0-9]) | Texas Instruments | SPDT analog switch, low charge injection | logic
supply_V|4|2.25//5.5||recommended operating supply voltage|~
supply_abs_max_V|3|//6||absolute maximum supply voltage|~
quiescent_uA|5|/0.01/||ICC, VI = VCC or GND, VCC = 5.5 V, 25 C|~
switch_on_ohm|4|/5.3/9||rON, VCC = 4.5 V, ICOM = -10 mA, 25 C|~
input_capacitance_pF|5|/25/||CI, digital input, VCC = 5 V, f = 1 MHz|~
io_off_capacitance_pF|5|/3.5/||CNC(OFF), CNO(OFF), VCC = 5 V, f = 1 MHz|~
io_on_capacitance_pF|5|/8.5/||CCOM(ON), VCC = 5 V, f = 1 MHz|~
theta_ja_K_W|4|/346.7/||junction to ambient, package DCK 346.7|~

@ ti/txs0206 | TXS0206 | TXS0206(?![0-9A]) | Texas Instruments | level translator for SD, SDIO and MMC cards | logic
supply_V|9|1.1//3.6||recommended supply voltage VCCA|~
supply_b_V|9|1.1//3.6||recommended supply voltage VCCB|~
supply_abs_max_V|8|//4.6||absolute maximum supply voltage VCCA, VCCB|~
quiescent_uA|11|//6||ICCA, static, VI = VCCI or GND, IO = 0; the sheet prints no sum|~
quiescent_b_uA|11|//5||ICCB, static, VI = VCCI or GND, IO = 0|~
input_capacitance_pF|11|/3.5/4.5||Ci, control inputs|~
io_capacitance_a_pF|11|/5.5/6.5||Cio, A port|~
io_capacitance_b_pF|11|/15/17.5||Cio, B port|~

@ ti/tca9803 | TCA9803 | TCA980[03](?![0-9]) | Texas Instruments | I2C level-shifting repeater with internal current source, 400 kHz | logic
supply_V|4|0.8//3.6||recommended supply voltage VCCA|~
supply_b_V|4|1.65//3.6||recommended supply voltage VCCB|~
supply_abs_max_V|4|//4||absolute maximum supply voltage VCCA, VCCB|~
supply_A|5|/6.7/7.9|1e-3|ICCB, both channels low, VCCB = 3.6 V|~
supply_max_A|5|//7.9|1e-3|ICCB, both channels low, VCCB = 3.6 V|~
supply_min_A|5|/52/90|1e-6|ICCB, both channels high, VCCB = 3.6 V|~
output_low_V|5|/0.22/0.26||VOL of SDAB, SCLB, VIA = 0 V|~
io_capacitance_a_pF|6|/2/10||CIO, SDAA and SCLA, f = 1 MHz|~
io_capacitance_b_pF|6|/8/||CIO, SDAB and SCLB, f = 1 MHz|~

@ ti/tca39306 | TCA39306 | TCA39306(?![0-9]) | Texas Instruments | dual bidirectional I2C and I3C voltage-level translator | logic
supply_b_V|4|0//5.5||recommended reference voltage VREF2|~
supply_abs_max_V|4|//7||absolute maximum reference voltage VREF1, VREF2|~
input_capacitance_pF|5|/11/||CI(EN)|~
switch_on_ohm|5|/4.7/7||RON, VI = 0 V, IO = 64 mA, EN = 3 V|~
io_off_capacitance_pF|5|/4/6||CIO(off), SCLn, SDAn, EN = 0 V|~
io_on_capacitance_pF|5|/10.5/12.5||CIO(on), SCLn, SDAn, EN = 3 V|~
theta_ja_K_W|5|273.0//289.5||junction to ambient, by package: DCU 275.5, DDF 273.0, DTM 289.5|~

@ ti/sn74bct25245 | SN74BCT25245 | (SN)?74BCT25245(?![0-9]) | Texas Instruments | octal bus transceiver, 25-ohm line driver, BiCMOS | logic
supply_V|3|4.5/5/5.5||recommended operating supply voltage|~
supply_abs_max_V|2|//7||absolute maximum supply voltage|~
supply_A|3|/95/|1e-3|ICCL, B to A, outputs low, VCC = 5.5 V, typical at 5 V and 25 C|~
supply_max_A|3|//125|1e-3|ICCL, B to A, outputs low, VCC = 5.5 V|~
supply_min_A|3|/63/80|1e-3|ICCH, B to A, outputs high, VCC = 5.5 V|~
input_capacitance_pF|3|/8/||Ci, control input, VCC = 5 V|~

@ ti/sn74cb3t3245 | SN74CB3T3245 | (SN)?74CB3T3245(?![0-9]) | Texas Instruments | octal bus switch, 5 V tolerant level shifter | logic
supply_V|4|2.3//3.6||recommended operating supply voltage|~
supply_abs_max_V|4|//7||absolute maximum supply voltage|~
quiescent_uA|5|//40||ICC, VCC = 3.6 V, II/O = 0, switch on or off|~
input_capacitance_pF|5|/4/||Cin, control inputs, VCC = 3.3 V|~
switch_on_ohm|5|/5/7||ron, VCC = 3 V, VI = 0, IO = 32 mA|~
io_off_capacitance_pF|5|/5/||Cio(OFF), VCC = 3.3 V|~
io_on_capacitance_pF|5|/13/||Cio(ON), VCC = 3.3 V, VI/O = GND|~
theta_ja_K_W|5|58//127||junction to ambient, by package: DGS 127, DBQ 102.4, DGV 123.7, DW 58, PW 112.5|~

@ ti/sn74cb3t3257 | SN74CB3T3257 | (SN)?74CB3T3257(?![0-9]) | Texas Instruments | quad 2-to-1 bus switch, 5 V tolerant level shifter | logic
supply_V|4|2.3//3.6||recommended operating supply voltage|~
supply_abs_max_V|4|//7||absolute maximum supply voltage|~
quiescent_uA|6|//20||ICC, VCC = 3.6 V, -40 to 85 C|~
input_capacitance_pF|6|/3/||CI, control input, VCC = 3.3 V, 25 C|~
switch_on_ohm|6|/5/7||rON, VCC = 3 V, VI = 0 V, IO = 32 mA|~
theta_ja_K_W|5|120//130.3||junction to ambient, by package: DGV 120, PW 129.1, DYY 130.3|~

@ ti/sn74cbt3253 | SN74CBT3253 | (SN)?74CBT3253(?![0-9]) | Texas Instruments | dual 4-to-1 bus switch | logic
supply_V|3|4//5.5||recommended operating supply voltage|~
supply_abs_max_V|2|//7||absolute maximum supply voltage|~
quiescent_uA|3|//3||ICC, VCC = 5.5 V, IO = 0, VI = VCC or GND|~
input_capacitance_pF|3|/3.5/||Ci, control inputs, VI = 3 V or 0|~
switch_on_ohm|3|/5/7||ron, VCC = 4.5 V, VI = 0, II = 30 mA|~
io_off_capacitance_pF|3|/10/||Cio(OFF), A port|~
theta_ja_K_W|2|39//108||junction to ambient, by package: D 73, DB 82, DBQ 90, PW 108, RGY 39|~

@ ti/sn74cbtd3861 | SN74CBTD3861 | (SN)?74CBTD3861(?![0-9]) | Texas Instruments | 10-bit bus switch with internal diode for level shifting | logic
supply_V|2|4.5//5.5||recommended operating supply voltage|~
supply_abs_max_V|2|//7||absolute maximum supply voltage|~
supply_A|3|//1.5|1e-3|ICC, VCC = 5.5 V, IO = 0, VI = VCC or GND|~
input_capacitance_pF|3|/2.5/||Ci, control inputs, VI = 3 V or 0|~
switch_on_ohm|3|/5/7||ron, VCC = 4.5 V, VI = 0, II = 30 mA|~
io_off_capacitance_pF|3|/4/||Cio(OFF), OE = VCC|~
theta_ja_K_W|2|46//88||junction to ambient, by package: DB 63, DBQ 61, DGV 86, DW 46, PW 88|~

@ ti/sn74lvt125 | SN74LVT125 | (SN)?74LVT125(?![0-9]) | Texas Instruments | quad buffer, 3-state, enable low, BiCMOS | logic
supply_V|3|2.7//3.6||recommended operating supply voltage|~
supply_A|3|/4.5/7|1e-3|ICC, outputs low, VCC = 3.6 V, IO = 0|~
supply_max_A|3|/4.5/7|1e-3|ICC, outputs low, VCC = 3.6 V, IO = 0, the busiest state of the sheet|~
supply_min_A|3|/0.12/0.19|1e-3|ICC, outputs high or disabled, VCC = 3.6 V, IO = 0|~
input_capacitance_pF|3|/4/||Ci, VI = 3 V or 0|~
propagation_delay_ns|4|1/2.7/4||tPLH, A to Y, VCC = 3.3 V, CL = 50 pF|~
theta_ja_K_W|2|76//113||junction to ambient, by package: D 86, DB 96, NS 76, PW 113|~

@ ti/sn74hc590a | SN74HC590A | SN74HC590A?(?![0-9]) | Texas Instruments | 8-bit binary counter with 3-state output register | logic
supply_V|4|2/5/6||recommended operating supply voltage|~
quiescent_uA|5|//8||ICC, VI = VCC or 0, IO = 0, VCC = 6 V, 25 C|~
input_capacitance_pF|5|/3/10||Ci|~
output_high_V|5|3.98/4.3/||VOH, QA-QH, VCC = 4.5 V, IOH = -6 mA, 25 C|~
output_low_V|5|/0.17/0.26||VOL, QA-QH, VCC = 4.5 V, IOL = 6 mA, 25 C|~
propagation_delay_ns|7|/18/31||tpd, RCLK to Q, VCC = 4.5 V, CL = 50 pF, 25 C|~
power_dissipation_capacitance_pF|9|/250/||Cpd, no load, 25 C|~
theta_ja_K_W|4|57//73||junction to ambient, by package: D 73, DW 57, N 67|~

@ ti/cd74hc4052 | CD74HC4052 | (CD)?74HC4052(?![0-9]) | Texas Instruments | dual 4-channel analog multiplexer | logic
supply_V|7|2//6||recommended supply voltage VCC|~
supply_abs_max_V|6|//7||absolute maximum supply voltage VCC to GND|~
quiescent_uA|10|//12||ICC, static, VI = VCC or GND, VCC = 6 V, VEE = 0 V, 25 C|~
switch_on_ohm|9|/70/160||rON, IO = 1 mA, VIS = VCC or VEE, VCC = 4.5 V, VEE = 0 V, 25 C|~
power_dissipation_capacitance_pF|13|/74/||CPD per package, VCC = 5 V, 25 C|~
propagation_delay_ns|13|/4/||tPHL, tPLH, switch in to out, VCC = 5 V, CL = 15 pF, 25 C|~
theta_ja_K_W|7|77.3//116.5||junction to ambient, by package: N 77.3, NS 99.3, PW 116.5|~
! variant | quiescent_uA | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/cd74hc4052 | CD74HC4053 | (CD)?74HC4053(?![0-9]) | Texas Instruments | triple 2-channel analog multiplexer | logic
supply_V|7|2//6||recommended supply voltage VCC|~
supply_abs_max_V|6|//7||absolute maximum supply voltage VCC to GND|~
quiescent_uA|10|//12||ICC, static, VI = VCC or GND, VCC = 6 V, VEE = 0 V, 25 C|~
switch_on_ohm|9|/70/160||rON, IO = 1 mA, VIS = VCC or VEE, VCC = 4.5 V, VEE = 0 V, 25 C|~
power_dissipation_capacitance_pF|13|/38/||CPD per package, VCC = 5 V, 25 C|~
propagation_delay_ns|13|/4/||tPHL, tPLH, switch in to out, VCC = 5 V, CL = 15 pF, 25 C|~
theta_ja_K_W|7|77.3//116.5||junction to ambient, by package: N 77.3, NS 99.3, PW 116.5|~
! variant | quiescent_uA | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/cd74hc4052 | CD74HCT4051 | (CD)?74HCT4051(?![0-9]) | Texas Instruments | 8-channel analog multiplexer | logic
supply_V|7|4.5//5.5||recommended supply voltage VCC|~
supply_abs_max_V|6|//7||absolute maximum supply voltage VCC to GND|~
quiescent_uA|12|//12||ICC, static, VI = VCC or GND, VCC = 5.5 V, VEE = 0 V, 25 C|~
switch_on_ohm|11|/70/160||rON, IO = 1 mA, VIS = VCC or VEE, VCC = 4.5 V, VEE = 0 V, 25 C|~
power_dissipation_capacitance_pF|13|/52/||CPD per package, VCC = 5 V, 25 C|~
propagation_delay_ns|13|/4/||tPHL, tPLH, switch in to out, VCC = 5 V, CL = 15 pF, 25 C|~
theta_ja_K_W|7|77.3//116.5||junction to ambient, by package: N 77.3, NS 99.3, PW 116.5|~
! variant | quiescent_uA | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/cd74hc4052 | CD74HCT4052 | (CD)?74HCT4052(?![0-9]) | Texas Instruments | dual 4-channel analog multiplexer | logic
supply_V|7|4.5//5.5||recommended supply voltage VCC|~
supply_abs_max_V|6|//7||absolute maximum supply voltage VCC to GND|~
quiescent_uA|12|//12||ICC, static, VI = VCC or GND, VCC = 5.5 V, VEE = 0 V, 25 C|~
switch_on_ohm|11|/70/160||rON, IO = 1 mA, VIS = VCC or VEE, VCC = 4.5 V, VEE = 0 V, 25 C|~
power_dissipation_capacitance_pF|13|/76/||CPD per package, VCC = 5 V, 25 C|~
propagation_delay_ns|13|/4/||tPHL, tPLH, switch in to out, VCC = 5 V, CL = 15 pF, 25 C|~
theta_ja_K_W|7|77.3//116.5||junction to ambient, by package: N 77.3, NS 99.3, PW 116.5|~
! variant | quiescent_uA | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/cd74hc4052 | CD74HCT4053 | (CD)?74HCT4053(?![0-9]) | Texas Instruments | triple 2-channel analog multiplexer | logic
supply_V|7|4.5//5.5||recommended supply voltage VCC|~
supply_abs_max_V|6|//7||absolute maximum supply voltage VCC to GND|~
quiescent_uA|12|//12||ICC, static, VI = VCC or GND, VCC = 5.5 V, VEE = 0 V, 25 C|~
switch_on_ohm|11|/70/160||rON, IO = 1 mA, VIS = VCC or VEE, VCC = 4.5 V, VEE = 0 V, 25 C|~
power_dissipation_capacitance_pF|13|/42/||CPD per package, VCC = 5 V, 25 C|~
propagation_delay_ns|13|/4/||tPHL, tPLH, switch in to out, VCC = 5 V, CL = 15 pF, 25 C|~
theta_ja_K_W|7|77.3//116.5||junction to ambient, by package: N 77.3, NS 99.3, PW 116.5|~
! variant | quiescent_uA | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lv4t125 | SN74LV4T125 | (SN)?74LV4T125(?![0-9]) | Texas Instruments | quad buffer and level shifter, 3-state, enable low | logic
supply_V|5|1.6//5.5||recommended operating supply voltage|~
supply_abs_max_V|4|//7||absolute maximum supply voltage|~
quiescent_uA|6|//2||ICC, static, VI = 0 V or VCC, IO = 0, VCC = 5 V, 25 C|~
input_capacitance_pF|6|/1.6/||Ci, VI = VCC or GND, VCC = 3.3 V|~
output_high_V|6|2.6//||VOH, VCC = 3 V, IOH = -8 mA, 25 C|~
output_low_V|6|//0.4||VOL, VCC = 3 V, IOL = 8 mA, 25 C|~
power_dissipation_capacitance_pF|8|/16/||Cpd, VCC = 5 V, CL = 50 pF, f = 10 MHz, 25 C|~
theta_ja_K_W|5|52.9//126.9||junction to ambient, by package: PW 126.9, RGY 52.9|~

@ ti/cd4001b | CD4002B | CD4002B?(?![0-9AU]) | Texas Instruments | dual 4-input NOR gate | logic
supply_V|2|3//18||recommended operating supply voltage|~
supply_abs_max_V|2|//20||absolute maximum supply voltage|~
quiescent_uA|1|/0.01/0.25||IDD, static, VIN = 0 or 5 V, VDD = 5 V, 25 C|~
input_capacitance_pF|2|/5/7.5||CIN, any input|~
propagation_delay_ns|2|/125/250||tPHL, tPLH, any input to output, VDD = 5 V, CL = 50 pF, 25 C|~
transition_time_ns|2|/100/200||tTHL, tTLH, VDD = 5 V, CL = 50 pF, 25 C|~

@ ti/cd4001b | CD4025B | CD4025B?(?![0-9AU]) | Texas Instruments | triple 3-input NOR gate | logic
supply_V|2|3//18||recommended operating supply voltage|~
supply_abs_max_V|2|//20||absolute maximum supply voltage|~
quiescent_uA|1|/0.01/0.25||IDD, static, VIN = 0 or 5 V, VDD = 5 V, 25 C|~
input_capacitance_pF|2|/5/7.5||CIN, any input|~
propagation_delay_ns|2|/125/250||tPHL, tPLH, any input to output, VDD = 5 V, CL = 50 pF, 25 C|~
transition_time_ns|2|/100/200||tTHL, tTLH, VDD = 5 V, CL = 50 pF, 25 C|~

@ ti/cd4081b | CD4073B | CD4073B?(?![0-9AU]) | Texas Instruments | triple 3-input AND gate | logic
supply_V|1|3//18||recommended operating supply voltage|~
supply_abs_max_V|1|//20||absolute maximum supply voltage|~
quiescent_uA|2|/0.01/0.25||IDD, static, VIN = 0 or 5 V, VDD = 5 V, 25 C|~
input_capacitance_pF|1|/5/7.5||CIN, any input|~
propagation_delay_ns|1|/125/250||tPHL, tPLH, any input to output, VDD = 5 V, CL = 50 pF, 25 C|~
transition_time_ns|1|/100/200||tTHL, tTLH, VDD = 5 V, CL = 50 pF, 25 C|~

@ ti/cd4081b | CD4082B | CD4082B?(?![0-9AU]) | Texas Instruments | dual 4-input AND gate | logic
supply_V|1|3//18||recommended operating supply voltage|~
supply_abs_max_V|1|//20||absolute maximum supply voltage|~
quiescent_uA|2|/0.01/0.25||IDD, static, VIN = 0 or 5 V, VDD = 5 V, 25 C|~
input_capacitance_pF|1|/5/7.5||CIN, any input|~
propagation_delay_ns|1|/125/250||tPHL, tPLH, any input to output, VDD = 5 V, CL = 50 pF, 25 C|~
transition_time_ns|1|/100/200||tTHL, tTLH, VDD = 5 V, CL = 50 pF, 25 C|~

@ ti/cd4070b | CD4077B | CD4077B?(?![0-9AU]) | Texas Instruments | quad 2-input exclusive-NOR gate | logic
supply_V|4|3//18||recommended operating supply voltage|~
supply_abs_max_V|4|//20||absolute maximum supply voltage|~
quiescent_uA|4|/0.01/0.25||IDD, static, VIN = 0 or 5 V, VDD = 5 V, 25 C|~
input_capacitance_pF|5|/5/7.5||CIN, any input|~
propagation_delay_ns|5|/140/280||tPHL, tPLH, any input to output, VDD = 5 V, CL = 50 pF, 25 C|~
transition_time_ns|5|/100/200||tTHL, tTLH, VDD = 5 V, CL = 50 pF, 25 C|~

@ ti/cd4021b | CD4021B | CD4021B?(?![0-9AU]) | Texas Instruments | 8-stage static shift register, asynchronous parallel load | logic
supply_V|1|3//18||recommended operating supply voltage|~
supply_abs_max_V|3|//20||absolute maximum supply voltage|~
quiescent_uA|3|/0.04/5||IDD, static, VIN = 0 or 5 V, VDD = 5 V, 25 C|~
input_capacitance_pF|4|/5/7.5||CIN, any input|~
propagation_delay_ns|4|/160/320||tPHL, tPLH, clock to output, VDD = 5 V, CL = 50 pF, 25 C|~
transition_time_ns|4|/100/200||tTHL, tTLH, VDD = 5 V, CL = 50 pF, 25 C|~

@ ti/cd4021b | CD4014B | CD4014B?(?![0-9AU]) | Texas Instruments | 8-stage static shift register, synchronous parallel load | logic
supply_V|1|3//18||recommended operating supply voltage|~
supply_abs_max_V|3|//20||absolute maximum supply voltage|~
quiescent_uA|3|/0.04/5||IDD, static, VIN = 0 or 5 V, VDD = 5 V, 25 C|~
input_capacitance_pF|4|/5/7.5||CIN, any input|~
propagation_delay_ns|4|/160/320||tPHL, tPLH, clock to output, VDD = 5 V, CL = 50 pF, 25 C|~
transition_time_ns|4|/100/200||tTHL, tTLH, VDD = 5 V, CL = 50 pF, 25 C|~

@ ti/cd4029b | CD4029B | CD4029B?(?![0-9AU]) | Texas Instruments | presettable up/down counter, binary or BCD | logic
supply_V|1|3//18||recommended operating supply voltage|~
supply_abs_max_V|2|//20||absolute maximum supply voltage|~
quiescent_uA|2|/0.04/5||IDD, static, VIN = 0 or 5 V, VDD = 5 V, 25 C|~
input_capacitance_pF|5|/5/7.5||CIN, any input|~
propagation_delay_ns|5|/250/500||tPHL, tPLH, clock to Q, VDD = 5 V, CL = 50 pF, 25 C|~
transition_time_ns|5|/100/200||tTHL, tTLH, VDD = 5 V, CL = 50 pF, 25 C|~

@ ti/cd4042b | CD4042B | CD4042B?(?![0-9AU]) | Texas Instruments | quad clocked D latch | logic
supply_V|2|3//18||recommended operating supply voltage|~
supply_abs_max_V|2|//20||absolute maximum supply voltage|~
quiescent_uA|1|/0.02/1||IDD, static, VIN = 0 or 5 V, VDD = 5 V, 25 C|~
input_capacitance_pF|3|/7.5/15||CIN, every input but the polarity input|~
propagation_delay_ns|3|/110/220||tPHL, tPLH, data to Q, VDD = 5 V, CL = 50 pF, 25 C|~
transition_time_ns|3|/100/200||tTHL, tTLH, VDD = 5 V, CL = 50 pF, 25 C|~

@ ti/cd4076b | CD4076B | CD4076B?(?![0-9AU]) | Texas Instruments | 4-bit D-type register, 3-state | logic
supply_V|1|3//18||recommended operating supply voltage|~
supply_abs_max_V|2|//20||absolute maximum supply voltage|~
quiescent_uA|4|/0.04/5||IDD, static, VIN = 0 or 5 V, VDD = 5 V, 25 C|~
input_capacitance_pF|3|/5/7.5||CIN, any input|~
propagation_delay_ns|3|/300/600||tPHL, tPLH, clock to Q, VDD = 5 V, CL = 50 pF, 25 C|~
transition_time_ns|3|/100/200||tTHL, tTLH, VDD = 5 V, CL = 50 pF, 25 C|~

@ ti/cd4094b | CD4094B | CD4094B?(?![0-9AU]) | Texas Instruments | 8-stage shift-and-store bus register, 3-state | logic
supply_V|2|3//18||recommended operating supply voltage|~
supply_abs_max_V|1|//20||absolute maximum supply voltage|~
quiescent_uA|3|/0.04/5||IDD, static, VIN = 0 or 5 V, VDD = 5 V, 25 C|~
input_capacitance_pF|4|/5/7.5||CIN, any input|~
propagation_delay_ns|4|/420/840||tPHL, tPLH, clock to parallel output, VDD = 5 V, CL = 50 pF, 25 C|~
transition_time_ns|4|/100/200||tTHL, tTLH, VDD = 5 V, CL = 50 pF, 25 C|~

@ ti/cd4098b | CD4098B | CD4098B?(?![0-9AU]) | Texas Instruments | dual monostable multivibrator | logic
supply_V|1|3//18||recommended operating supply voltage|~
supply_abs_max_V|1|//20||absolute maximum supply voltage|~
quiescent_uA|3|/0.02/1||IDD, static, VIN = 0 or 5 V, VDD = 5 V, 25 C|~
input_capacitance_pF|4|/5/7.5||CIN, any input|~
propagation_delay_ns|4|/250/500||tPHL, tPLH, trigger to Q, VDD = 5 V, CL = 50 pF, 25 C|~
transition_time_ns|4|/100/200||tTHL, tTLH, VDD = 5 V, CL = 50 pF, 25 C|~

@ ti/cd4516b | CD4516B | CD4516B?(?![0-9AU]) | Texas Instruments | presettable binary up/down counter | logic
supply_V|1|3//18||recommended operating supply voltage|~
supply_abs_max_V|2|//20||absolute maximum supply voltage|~
quiescent_uA|3|/0.04/5||IDD, static, VIN = 0 or 5 V, VDD = 5 V, 25 C|~
input_capacitance_pF|4|/5/7.5||CIN, any input|~
propagation_delay_ns|4|/200/400||tPHL, tPLH, clock to Q, VDD = 5 V, CL = 50 pF, 25 C|~
transition_time_ns|4|/100/200||tTHL, tTLH, VDD = 5 V, CL = 50 pF, 25 C|~

@ ti/cd4516b | CD4510B | CD4510B?(?![0-9AU]) | Texas Instruments | presettable BCD up/down counter | logic
supply_V|1|3//18||recommended operating supply voltage|~
supply_abs_max_V|2|//20||absolute maximum supply voltage|~
quiescent_uA|3|/0.04/5||IDD, static, VIN = 0 or 5 V, VDD = 5 V, 25 C|~
input_capacitance_pF|4|/5/7.5||CIN, any input|~
propagation_delay_ns|4|/200/400||tPHL, tPLH, clock to Q, VDD = 5 V, CL = 50 pF, 25 C|~
transition_time_ns|4|/100/200||tTHL, tTLH, VDD = 5 V, CL = 50 pF, 25 C|~

@ ti/cd4555b | CD4555B | CD4555B?(?![0-9AU]) | Texas Instruments | dual binary to 1-of-4 decoder, outputs high | logic
supply_V|1|3//18||recommended operating supply voltage|~
supply_abs_max_V|1|//20||absolute maximum supply voltage|~
quiescent_uA|2|/0.04/5||IDD, static, VIN = 0 or 5 V, VDD = 5 V, 25 C|~
input_capacitance_pF|2|/5/7.5||CIN, any input|~
propagation_delay_ns|2|/220/440||tPHL, tPLH, A or B to output, VDD = 5 V, CL = 50 pF, 25 C|~
transition_time_ns|2|/100/200||tTHL, tTLH, VDD = 5 V, CL = 50 pF, 25 C|~

@ ti/cd4555b | CD4556B | CD4556B?(?![0-9AU]) | Texas Instruments | dual binary to 1-of-4 decoder, outputs low | logic
supply_V|1|3//18||recommended operating supply voltage|~
supply_abs_max_V|1|//20||absolute maximum supply voltage|~
quiescent_uA|2|/0.04/5||IDD, static, VIN = 0 or 5 V, VDD = 5 V, 25 C|~
input_capacitance_pF|2|/5/7.5||CIN, any input|~
propagation_delay_ns|2|/220/440||tPHL, tPLH, A or B to output, VDD = 5 V, CL = 50 pF, 25 C|~
transition_time_ns|2|/100/200||tTHL, tTLH, VDD = 5 V, CL = 50 pF, 25 C|~

@ ti/cd4536b | CD4536B | CD4536B?(?![0-9AU]) | Texas Instruments | programmable timer, 24-stage counter with oscillator | logic
supply_V|1|3//18||recommended operating supply voltage|~
supply_abs_max_V|1|//20||absolute maximum supply voltage|~
quiescent_uA|2|/0.04/5||IDD, static, VIN = 0 or 5 V, VDD = 5 V, 25 C|~

@ ti/cd4541b | CD4541B | CD4541B?(?![0-9AU]) | Texas Instruments | programmable timer, 16-stage counter with oscillator | logic
supply_abs_max_V|3|//20||absolute maximum supply voltage|~
quiescent_uA|3|/0.04/5||IDD, static, VIN = 0 or 5 V, VDD = 5 V, 25 C, auto reset off|~
transition_time_ns|4|/100/200||tTHL, VDD = 5 V, CL = 50 pF, 25 C|~
! condition | quiescent_uA | With auto reset enabled the part draws 7 uA typical, 200 uA maximum more at 5 V. | the figure with auto reset off

@ ti/cd4046b | CD4046B | CD4046B?(?![0-9AU]) | Texas Instruments | phase-locked loop | logic
supply_V|2|3//18||recommended supply voltage of the VCO as a fixed oscillator|~
quiescent_uA|3|/10/20||IDD, pin 5 = VDD (VCO inhibited), pin 14 = VSS or VDD, VDD = 5 V, 25 C|~
transition_time_ns|4|/100/200||tTHL, tTLH, VDD = 5 V, 25 C|~
! condition | quiescent_uA | With pin 14 open the part draws 0.1 mA typical, 0.2 mA maximum at 5 V. | the figure with pin 14 at a rail

@ ti/sn74cb3q3257 | SN74CB3Q3257 | (SN)?74CB3Q3257(?![0-9]) | Texas Instruments | quad 2-to-1 bus switch, high bandwidth | logic
supply_V|4|2.3//3.6||recommended operating supply voltage|~
supply_abs_max_V|4|//4.6||absolute maximum supply voltage|~
supply_A|5|/0.7/|1e-3|ICC, VCC = 3.6 V, switch on or off, typical at 3.3 V and 25 C|~
supply_max_A|5|//1.5|1e-3|ICC, VCC = 3.6 V, switch on or off|~
input_capacitance_pF|5|/2.5/3.5||input capacitance, control inputs, VCC = 3.3 V|~
switch_on_ohm|5|/4/6||on-resistance, VCC = 3 V, VI = 0, IO = 30 mA|~
io_on_capacitance_pF|5|/10.5/13||switch on, VCC = 3.3 V|~
theta_ja_K_W|5|72.3//134.2||junction to ambient, by package: DBQ 106.4, DGV 134.2, PW 114.3, RGY 72.3, DYY 126.9|~

@ ti/sn74cb3q3245 | SN74CB3Q3245 | (SN)?74CB3Q3245(?![0-9]) | Texas Instruments | octal bus switch, high bandwidth | logic
supply_V|5|2.3//3.6||recommended operating supply voltage|~
supply_abs_max_V|4|//4.6||absolute maximum supply voltage|~
supply_A|5|/1/|1e-3|ICC, VCC = 3.6 V, switch on or off, typical at 3.3 V and 25 C|~
supply_max_A|5|//2|1e-3|ICC, VCC = 3.6 V, switch on or off|~
input_capacitance_pF|5|/2.5/3.5||input capacitance, control inputs, VCC = 3.3 V|~
switch_on_ohm|5|/4/6||on-resistance, VCC = 3 V, VI = 0, IO = 30 mA|~
io_on_capacitance_pF|5|/9/11||switch on, VCC = 3.3 V|~
io_off_capacitance_pF|5|/3.5/5||switch off, VCC = 3.3 V|~
theta_ja_K_W|5|71.1//115.29||junction to ambient, by package: DBQ 99.04, DGV 115.29, PW 100.43, RGY 71.1|~

@ ti/sn74cb3q3251 | SN74CB3Q3251 | (SN)?74CB3Q3251(?![0-9]) | Texas Instruments | 8-to-1 bus switch, high bandwidth | logic
supply_V|5|2.3//3.6||recommended operating supply voltage|~
supply_abs_max_V|5|//4.6||absolute maximum supply voltage|~
supply_A|7|/1/|1e-3|ICC, VCC = 3.6 V, switch on or off, typical at 3.3 V and 25 C|~
supply_max_A|7|//4|1e-3|ICC, VCC = 3.6 V, switch on or off|~
input_capacitance_pF|7|/2.5/4.5||input capacitance, control inputs, VCC = 3.3 V|~
switch_on_ohm|7|/3.5/8||on-resistance, VCC = 3 V, VI = 0, IO = 30 mA|~
io_on_capacitance_pF|7|/15/19||switch on, VCC = 3.3 V|~

@ ti/sn74cb3q3253 | SN74CB3Q3253 | (SN)?74CB3Q3253(?![0-9]) | Texas Instruments | dual 4-to-1 bus switch, high bandwidth | logic
supply_V|4|2.3//3.6||recommended operating supply voltage|~
supply_abs_max_V|4|//4.6||absolute maximum supply voltage|~
supply_A|5|/0.6/|1e-3|ICC, VCC = 3.6 V, switch on or off, typical at 3.3 V and 25 C|~
supply_max_A|5|//2|1e-3|ICC, VCC = 3.6 V, switch on or off|~
input_capacitance_pF|5|/2.5/3.5||input capacitance, control inputs, VCC = 3.3 V|~
switch_on_ohm|5|/3.5/8||on-resistance, VCC = 3 V, VI = 0, IO = 30 mA|~
io_on_capacitance_pF|5|/13/17||switch on, VCC = 3.3 V|~
theta_ja_K_W|5|72.3//134.2||junction to ambient, by package: DBQ 106.4, DGV 134.2, PW 114.3, RGY 72.3, DYY 126.9|~

@ ti/sn74cbt3257 | SN74CBT3257 | (SN)?74CBT3257(?![0-9]) | Texas Instruments | quad 2-to-1 bus switch | logic
supply_V|3|4//5.5||recommended operating supply voltage|~
supply_abs_max_V|3|//7||absolute maximum supply voltage|~
quiescent_uA|3|//3||ICC, VCC = 5.5 V, IO = 0, VI = VCC or GND|~
input_capacitance_pF|3|/3.5/||input capacitance, control inputs, VI = 3 V or 0|~
switch_on_ohm|3|/5/7||on-resistance, VCC = 4.5 V, VI = 0, II = 30 mA|~
theta_ja_K_W|3|39//108||junction to ambient, by package: D 73, DB 82, DBQ 90, PW 108, RGY 39|~

@ ti/sn74cbt3861 | SN74CBT3861 | (SN)?74CBT3861(?![0-9]) | Texas Instruments | 10-bit bus switch | logic
supply_V|2|4//5.5||recommended operating supply voltage|~
supply_abs_max_V|2|//7||absolute maximum supply voltage|~
quiescent_uA|2|//3||ICC, VCC = 5.5 V, IO = 0, VI = VCC or GND|~
input_capacitance_pF|2|/3/||input capacitance, control inputs, VI = 3 V or 0|~
switch_on_ohm|2|/5/7||on-resistance, VCC = 4.5 V, VI = 0, II = 30 mA|~
io_off_capacitance_pF|2|/5/||switch off, OE = VCC|~
theta_ja_K_W|2|46//88||junction to ambient, by package: DBQ 61, DGV 86, DW 46, PW 88|~

@ ti/sn74cbtlv3125 | SN74CBTLV3125 | (SN)?74CBTLV3125(?![0-9]) | Texas Instruments | quad bus switch, low voltage | logic
supply_V|4|2.3//3.6||recommended operating supply voltage|~
supply_abs_max_V|4|//4.6||absolute maximum supply voltage|~
quiescent_uA|5|//10||ICC, VCC = 3.6 V, IO = 0, VI = VCC or GND|~
input_capacitance_pF|5|/2.5/||input capacitance, control inputs, VI = 3 V or 0|~
switch_on_ohm|5|/5/7||on-resistance, VCC = 3 V, VI = 0, II = 24 mA, -40 to 85 C|~
io_off_capacitance_pF|5|/7/||switch off, OE = VCC|~
theta_ja_K_W|4|90//157.0||junction to ambient, by package: D 123.0, DGV 127, PW 148.9, RGY 101.81, DBQ 90, DYY 157.0, BQA 122.4|~

@ ti/ts5a2066 | TS5A2066 | TS5A2066(?![0-9]) | Texas Instruments | dual SPST analog switch | logic
supply_V|4|1.65//5.5||recommended operating supply voltage|~
supply_abs_max_V|4|//6.5||absolute maximum supply voltage|~
quiescent_uA|6|/0.1/1||ICC, VIN = VCC or GND, VCC = 5.5 V, 25 C|~
input_capacitance_pF|6|/2.5/||input capacitance, VCC = 5 V, 25 C|~
switch_on_ohm|5|/7.5/10||on-resistance, VCC = 4.5 V, ICOM = -32 mA, 25 C|~
io_off_capacitance_pF|6|/5.5/||switch off, NO, VCC = 5 V, 25 C|~
io_on_capacitance_pF|6|/13.5/||switch on, COM, VCC = 5 V, 25 C|~

@ ti/ts5a1066 | TS5A1066 | TS5A1066(?![0-9]) | Texas Instruments | SPST analog switch | logic
supply_abs_max_V|2|//6.5||absolute maximum supply voltage|~
input_capacitance_pF|4|/2.2/||input capacitance, V+ = 5 V, 25 C|~
switch_on_ohm|3|/7.5/10||on-resistance, V+ = 4.5 V, ICOM = -30 mA, 25 C|~
io_off_capacitance_pF|4|/6.8/||switch off, NO, V+ = 5 V, 25 C|~
io_on_capacitance_pF|4|/14/||switch on, NO, V+ = 5 V, 25 C|~

@ ti/ts5a3154 | TS5A3154 | TS5A3154(?![0-9]) | Texas Instruments | SPDT analog switch | logic
supply_abs_max_V|3|//6.5||absolute maximum supply voltage|~
input_capacitance_pF|5|/2/||input capacitance, V+ = 5 V, 25 C|~
switch_on_ohm|4|/0.8/0.9||on-resistance, V+ = 4.5 V, ICOM = -100 mA, 25 C|~
io_off_capacitance_pF|5|/19/||switch off, NC, NO, V+ = 5 V, 25 C|~
io_on_capacitance_pF|5|/57/||switch on, COM, V+ = 5 V, 25 C|~

@ ti/ts3a24159 | TS3A24159 | TS3A24159(?![0-9]) | Texas Instruments | dual SPDT analog switch, 0.3 ohm | logic
supply_V|5|1.65//3.6||recommended operating supply voltage|~
supply_abs_max_V|5|//4||absolute maximum supply voltage|~
quiescent_uA|7|/0.015/0.1||ICC, VIN = VCC or GND, VCC = 3.6 V, 25 C|~
input_capacitance_pF|7|/2/||input capacitance, VCC = 3 V, 25 C|~
switch_on_ohm|6|/0.26/0.3||on-resistance, VCC = 2.7 V, VNO or VNC = 2 V, ICOM = -100 mA, 25 C|~
io_off_capacitance_pF|7|/90/||switch off, NC, NO, VCC = 3 V, 25 C|~
io_on_capacitance_pF|7|/250/||switch on, COM, VCC = 3 V, 25 C|~
theta_ja_K_W|6|49.4//154||junction to ambient, by package: DGS 154, DRC 49.4, YZP 90.9|~

@ ti/ts3ds10224 | TS3DS10224 | TS3DS10224(?![0-9]) | Texas Instruments | 2-channel differential 1:4 or 1:2 multiplexer | logic
supply_V|4|3//3.6||recommended operating supply voltage|~
supply_abs_max_V|4|//4||absolute maximum supply voltage|~
quiescent_uA|5|/50/100||ICC, VCC = 3.6 V, IIO = 0, switch on or off|~
supply_A|5|/50/|1e-6|ICC, VCC = 3.6 V, IIO = 0, switch on or off|~
supply_max_A|5|//100|1e-6|ICC, VCC = 3.6 V, IIO = 0, switch on or off|~
input_capacitance_pF|5|/3/5||input capacitance, digital, VCC = 3.3 V|~
switch_on_ohm|5|/13/19||on-resistance, VCC = 3.6 V, VI = VCC, IO = -30 mA|~
io_off_capacitance_pF|5|/6/7||switch off, VCC = 3.3 V, f = 10 MHz|~
theta_ja_K_W|4|/45.2/||junction to ambient, package RUK 45.2|~

@ ti/ts3dv642 | TS3DV642 | TS3DV642(?![0-9]) | Texas Instruments | 12-channel 1:2 multiplexer for HDMI and DisplayPort | logic
supply_V|6|2.6//4.5||recommended operating supply voltage|~
supply_abs_max_V|6|//5.5||absolute maximum supply voltage|~
quiescent_uA|7|/50/||ICC, VCC = 3.6 V, II/O = 0, normal operation|~
supply_A|7|/50/|1e-6|ICC, VCC = 3.6 V, II/O = 0, normal operation|~
supply_max_A|7|/50/|1e-6|ICC, VCC = 3.6 V, II/O = 0, normal operation: the busiest state; no maximum is printed|~
input_capacitance_pF|8|/6/||input capacitance, digital, f = 1 MHz|~
switch_on_ohm|7|/6.5/9.5||on-resistance, port A, D0 to D3, VCC = 3 V|~
io_off_capacitance_pF|8|/0.3/||switch off, f = 1 GHz|~
io_on_capacitance_pF|8|/0.5/||switch on, f = 1 GHz|~

@ ti/tmux1112 | TMUX1112 | TMUX111[123](?![0-9]) | Texas Instruments | quad SPST precision analog switch | logic
supply_V|4|1.08//5.5||recommended operating supply voltage|~
supply_abs_max_V|4|//6||absolute maximum supply voltage|~
quiescent_uA|6|/0.008/||IDD, logic inputs = 0 V or 5.5 V, VDD = 5 V, 25 C|~
input_capacitance_pF|6|/1/||input capacitance, logic, 25 C|~
switch_on_ohm|6|/2/4||on-resistance, VDD = 5 V, 25 C|~
io_off_capacitance_pF|7|/7/||switch off, source, f = 1 MHz, 25 C|~
io_on_capacitance_pF|7|/17/||switch on, f = 1 MHz, 25 C|~
theta_ja_K_W|5|124.7//146.8||junction to ambient, by package: PW 124.7, RSV 146.8|~

@ ti/tmux1204 | TMUX1204 | TMUX1204(?![0-9]) | Texas Instruments | 4-channel analog multiplexer | logic
supply_V|4|1.08//5.5||recommended operating supply voltage|~
supply_abs_max_V|4|//6||absolute maximum supply voltage|~
quiescent_uA|5|/0.01/||IDD, logic inputs = 0 V or 5.5 V, VDD = 5 V, 25 C|~
input_capacitance_pF|5|/1/||input capacitance, logic, 25 C|~
switch_on_ohm|5|/5/||on-resistance, VDD = 5 V, 25 C|~
io_off_capacitance_pF|6|/13/||switch off, source, f = 1 MHz, 25 C|~
io_on_capacitance_pF|6|/42/||switch on, f = 1 MHz, 25 C|~
theta_ja_K_W|4|173.0//193.9||junction to ambient, by package: DGS 193.9, DQA 173.0|~

@ ti/tmux1208 | TMUX1208 | TMUX1208(?![0-9]) | Texas Instruments | 8-channel analog multiplexer | logic
supply_V|5|1.08//5.5||recommended operating supply voltage|~
supply_abs_max_V|5|//6||absolute maximum supply voltage|~
quiescent_uA|6|/0.02/||IDD, logic inputs = 0 V or 5.5 V, VDD = 5 V, 25 C|~
input_capacitance_pF|6|/1/||input capacitance, logic, 25 C|~
switch_on_ohm|6|/5/||on-resistance, VDD = 5 V, 25 C|~
io_off_capacitance_pF|7|/13/||switch off, source, f = 1 MHz, 25 C|~
io_on_capacitance_pF|7|/85/||switch on, f = 1 MHz, 25 C|~
theta_ja_K_W|5|118.9//134.6||junction to ambient, by package: PW 118.9, RSV 134.6|~

@ ti/tmux1208 | TMUX1209 | TMUX1209(?![0-9]) | Texas Instruments | dual 4-channel analog multiplexer | logic
supply_V|5|1.08//5.5||recommended operating supply voltage|~
supply_abs_max_V|5|//6||absolute maximum supply voltage|~
quiescent_uA|6|/0.02/||IDD, logic inputs = 0 V or 5.5 V, VDD = 5 V, 25 C|~
input_capacitance_pF|6|/1/||input capacitance, logic, 25 C|~
switch_on_ohm|6|/5/||on-resistance, VDD = 5 V, 25 C|~
io_off_capacitance_pF|7|/13/||switch off, source, f = 1 MHz, 25 C|~
io_on_capacitance_pF|7|/42/||switch on, f = 1 MHz, 25 C|~
theta_ja_K_W|5|118.9//134.6||junction to ambient, by package: PW 118.9, RSV 134.6|~

@ ti/tmux1119 | TMUX1119 | TMUX1119(?![0-9]) | Texas Instruments | SPDT precision analog switch | logic
supply_V|3|1.08//5.5||recommended operating supply voltage|~
supply_abs_max_V|3|//6||absolute maximum supply voltage|~
quiescent_uA|5|/0.003/||IDD, logic inputs = 0 V or 5.5 V, VDD = 5 V, 25 C|~
input_capacitance_pF|4|/1/||input capacitance, logic, 25 C|~
switch_on_ohm|4|/1.8/4||on-resistance, VDD = 5 V, 25 C|~
io_off_capacitance_pF|5|/6/||switch off, source, f = 1 MHz, 25 C|~
io_on_capacitance_pF|5|/20/||switch on, f = 1 MHz, 25 C|~
theta_ja_K_W|4|212.3//243.1||junction to ambient, by package: DCK 243.1, DBV 212.3|~

@ ti/tmux1247 | TMUX1247 | TMUX1247(?![0-9]) | Texas Instruments | SPDT analog switch | logic
supply_V|4|1.08//5.5||recommended operating supply voltage|~
supply_abs_max_V|4|//6||absolute maximum supply voltage|~
quiescent_uA|5|/0.007/||IDD, logic inputs = 0 V or 5.5 V, VDD = 5 V, 25 C|~
input_capacitance_pF|5|/1/||input capacitance, digital, 25 C|~
switch_on_ohm|5|/3/||on-resistance, VDD = 5 V, 25 C|~
io_off_capacitance_pF|6|/7/||switch off, source, f = 1 MHz, 25 C|~
io_on_capacitance_pF|6|/23/||switch on, f = 1 MHz, 25 C|~
theta_ja_K_W|4|/243.6/||junction to ambient, package DCK 243.6|~

@ ti/tmux1072 | TMUX1072 | TMUX1072(?![0-9]) | Texas Instruments | dual SPDT switch with overvoltage protection | logic
supply_V|4|2.3//5.5||recommended operating supply voltage|~
supply_abs_max_V|4|//6||absolute maximum supply voltage|~
quiescent_uA|5|/75/110||ICC, active, SEL1, SEL2 = 0 V, 1.8 V or VCC|~
input_capacitance_pF|6|/8/||input capacitance, digital|~
switch_on_ohm|5|/6/18||on-resistance, ISINK = 8 mA|~
theta_ja_K_W|5|127//175||junction to ambient, by package: RUT 127, DGS 175|~

@ ti/tmux154e | TMUX154E | TMUX154E(?![0-9]) | Texas Instruments | dual SPDT switch for USB 2.0 | logic
supply_V|4|3//4.3||recommended operating supply voltage|~
supply_abs_max_V|4|//7||absolute maximum supply voltage|~
quiescent_uA|5|//1||ICC, VCC = 4.3 V, II/O = 0|~
input_capacitance_pF|5|/1/||input capacitance, control, VCC = 0 V|~
switch_on_ohm|5|/6/10||on-resistance, VCC = 3 V, VI = 0.4 V, IO = -8 mA|~
io_off_capacitance_pF|5|/2/||switch off, VCC = 3.3 V|~
io_on_capacitance_pF|5|/7.5/||switch on, VCC = 3.3 V|~
theta_ja_K_W|5|114.5//203.1||junction to ambient, by package: DGS 203.1, RSW 114.5|~

@ ti/tca9509 | TCA9509 | TCA9509(?![0-9]) | Texas Instruments | I2C bus repeater with level shift | logic
supply_V|5|0.9//5.5||recommended supply voltage VCCA|~
supply_b_V|5|2.7//5.5||recommended supply voltage VCCB|~
supply_abs_max_V|5|//6||absolute maximum supply voltage|~
supply_A|6|0.2/0.5/1.1|1e-3|ICC of VCCB, quiescent, port B static high|~
supply_max_A|6|//1.1|1e-3|ICC of VCCB, quiescent, port B static high|~
output_low_V|6|/0.1/0.2||VOLB, SDAB and SCLB, IOL = 6 mA|~

@ ti/tcal6408 | TCAL6408 | TCAL6408(?![0-9]) | Texas Instruments | 8-bit I/O expander with level shift, I2C | port expander
supply_V|5|1.08//3.6||recommended supply voltages VCCI, VCCP|~
supply_abs_max_V|4|//4||absolute maximum supply voltage|~
supply_A|8|/7/|1e-6|ICCI + ICCP, inputs, fSCL = 400 kHz, VCCP = 3.6 V|~
supply_max_A|8|//15|1e-6|ICCI + ICCP, inputs, fSCL = 400 kHz, VCCP = 3.6 V, -40 to 85 C|~
supply_min_A|8|/1.5/3|1e-6|ICCI + ICCP, standby, VCCP = 3.6 V, -40 to 85 C|~

@ ti/tcal6416 | TCAL6416 | TCAL6416(?![0-9]) | Texas Instruments | 16-bit I/O expander with level shift, I2C | port expander
supply_V|6|1.08//3.6||recommended supply voltages VCCI, VCCP|~
supply_abs_max_V|5|//4||absolute maximum supply voltage|~
supply_A|8|/7/|1e-6|ICCI + ICCP, inputs, fSCL = 400 kHz, VCCP = 3.6 V|~
supply_max_A|8|//15|1e-6|ICCI + ICCP, inputs, fSCL = 400 kHz, VCCP = 3.6 V, -40 to 85 C|~
supply_min_A|8|/1.5/4|1e-6|ICCI + ICCP, standby, VCCP = 3.6 V, -40 to 85 C|~
input_capacitance_pF|8|/2.5/5||input capacitance, SCL|~
theta_ja_K_W|6|47.1//101.4||junction to ambient, by package: DGS 86.3, PW 101.4, RTW 47.1|~

@ ti/sn75160b | SN75160B | SN75160B?(?![0-9]) | Texas Instruments | octal GPIB bus transceiver | logic
supply_V|4|4.75/5/5.25||recommended operating supply voltage|~
supply_abs_max_V|3|//7||absolute maximum supply voltage|~
supply_A|4|/85/|1e-3|ICC, no load, drivers low and enabled, typical at 5 V and 25 C|~
supply_max_A|4|//110|1e-3|ICC, no load, drivers low and enabled|~
supply_min_A|4|/70/90|1e-3|ICC, no load, receivers low and enabled|~
propagation_delay_ns|5|/14/20||tPLH, tPHL, terminal to bus, VCC = 5 V, 25 C|~

@ ti/sn75161b | SN75161B | SN7516[12]B?(?![0-9]) | Texas Instruments | octal GPIB bus transceiver for the control lines | logic
supply_V|6|4.75/5/5.25||recommended operating supply voltage|~
supply_abs_max_V|5|//7||absolute maximum supply voltage|~
supply_A|7|//110|1e-3|ICC, no load, TE, DE and SC low|~
propagation_delay_ns|8|/14/20||tPLH, tPHL, terminal to bus, VCC = 5 V, 25 C|~

@ ti/sn74lvcc3245a | SN74LVCC3245A | (SN)?74LVCC3245A(?![0-9]) | Texas Instruments | octal bus transceiver and level shifter | logic
supply_V|4|2.3/3.3/3.6||recommended supply voltage VCCA|~
supply_b_V|4|3/5/5.5||recommended supply voltage VCCB|~
supply_abs_max_V|4|//6||absolute maximum supply voltage|~
quiescent_uA|6|/5/15||ICCA, B to A, IO = 0, VCCA = 3.6 V; the sheet prints no sum|~
quiescent_b_uA|7|/8/18||ICCB, A to B, IO = 0, VCCA = 3.6 V, VCCB = 5.5 V|~
input_capacitance_pF|7|/4/||input capacitance, control inputs|~
propagation_delay_ns|7|1//7.1||tPHL, A to B, VCCA = 2.7 V to 3.6 V, VCCB = 3.3 V|~
theta_ja_K_W|6|61//100.6||junction to ambient, by package: DB 90.7, DBQ 61, PW 100.6|~

@ ti/sn74lvch16t245 | SN74LVCH16T245 | (SN)?74LVCH16T245(?![0-9]) | Texas Instruments | 16-bit bus transceiver and level shifter, bus hold | logic
supply_V|7|1.65//5.5||recommended supply voltage VCCA|~
supply_b_V|7|1.65//5.5||recommended supply voltage VCCB|~
supply_abs_max_V|6|//6.5||absolute maximum supply voltage|~
quiescent_uA|9|//30||ICCA + ICCB, VI = VCCI or GND, IO = 0|~
input_capacitance_pF|9|/4/5||input capacitance, control inputs, 3.3 V|~

@ ti/sn74lvc16t245 | SN74LVC16T245 | (SN)?74LVC16T245(?![0-9]) | Texas Instruments | 16-bit bus transceiver and level shifter | logic
supply_V|7|1.65//5.5||recommended supply voltage VCCA|~
supply_b_V|7|1.65//5.5||recommended supply voltage VCCB|~
supply_abs_max_V|6|//6.5||absolute maximum supply voltage|~
quiescent_uA|8|//30||ICCA + ICCB, VI = VCCI or GND, IO = 0|~
input_capacitance_pF|8|/4/5||input capacitance, control inputs, 3.3 V|~
propagation_delay_ns|10|0.8//6.1||tpd, A to B, VCCA = VCCB = 3.3 V|~

@ ti/sn74avc20t245 | SN74AVC20T245 | (SN)?74AVC20T245(?![0-9]) | Texas Instruments | 20-bit bus transceiver and level shifter | logic
supply_V|4|1.2//3.6||recommended supply voltage VCCA|~
supply_b_V|4|1.2//3.6||recommended supply voltage VCCB|~
supply_abs_max_V|3|//4.6||absolute maximum supply voltage|~
quiescent_uA|5|//65||ICCA + ICCB, VI = VCCI or GND, IO = 0|~
input_capacitance_pF|5|/3.5/||input capacitance, control inputs, 3.3 V|~
theta_ja_K_W|3|42//64||junction to ambient, by package: DGG 64, DGV 48, ZQL 42|~

@ ti/sn74lxc1t14 | SN74LXC1T14 | (SN)?74LXC1T14(?![0-9]) | Texas Instruments | single inverter with Schmitt trigger and level shift | logic
supply_V|5|1.1//5.5||recommended supply voltage VCCI|~
supply_b_V|5|1.1//5.5||recommended supply voltage VCCO|~
supply_abs_max_V|4|//6.5||absolute maximum supply voltage|~
quiescent_uA|7|//3||ICCI + ICCO, IO = 0, 25 C|~
input_capacitance_pF|7|/5/||input capacitance, 3.3 V, 25 C|~
theta_ja_K_W|5|/222.9/||junction to ambient, package DCK 222.9|~

@ ti/sn74avc2t244 | SN74AVC2T244 | (SN)?74AVC2T244(?![0-9]) | Texas Instruments | dual unidirectional level translator | logic
supply_V|4|0.9//3.6||supply voltage VCCA|~
supply_b_V|4|0.9//3.6||supply voltage VCCB|~
supply_abs_max_V|4|//4.6||absolute maximum supply voltage|~
quiescent_uA|5|//6||ICCA + ICCB, static, VI = VCCI or GND, IO = 0, VCCA and VCCB = 0.9 to 3.6 V|~
input_capacitance_pF|6|/3.5/||input capacitance, control pin|~
power_dissipation_capacitance_pF|6|/33/||CPD|~

@ ti/cd74hc73 | CD74HC73 | (CD)?74HC73(?![0-9]) | Texas Instruments | dual JK flip-flop with reset | logic
supply_V|4|2//6||recommended operating supply voltage|~
supply_abs_max_V|4|//7||absolute maximum supply voltage|~
quiescent_uA|5|//4||ICC, static, VI = VCC or GND, VCC = 6 V, 25 C|~
input_capacitance_pF|7|//10||CI|~
power_dissipation_capacitance_pF|7|/28/||CPD, per flip-flop, VCC = 5 V, 25 C|~
output_low_V|5|//0.26||VOL at VCC = 4.5 V, IOL = 4 mA, 25 C|~
propagation_delay_ns|7|//32||tPLH, tPHL, CP to Q, VCC = 4.5 V, CL = 50 pF, 25 C|~
transition_time_ns|7|//15||tTLH, tTHL, VCC = 4.5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|4|91//138.7||junction to ambient, by package: D 138.7, N 91|~

@ ti/cd74hc73 | CD74HCT73 | (CD)?74HCT73(?![0-9]) | Texas Instruments | dual JK flip-flop with reset | logic
supply_V|4|4.5//5.5||recommended operating supply voltage|~
supply_abs_max_V|4|//7||absolute maximum supply voltage|~
quiescent_uA|5|//4||ICC, static, VI = VCC and GND, VCC = 5.5 V, 25 C|~
input_capacitance_pF|7|//10||CI|~
power_dissipation_capacitance_pF|7|/28/||CPD, per flip-flop, VCC = 5 V, 25 C|~
output_low_V|5|//0.26||VOL at VCC = 4.5 V, IOL = 4 mA, 25 C|~
propagation_delay_ns|7|//38||tPLH, tPHL, CP to Q, VCC = 4.5 V, CL = 50 pF, 25 C|~
transition_time_ns|7|//15||tTLH, tTHL, VCC = 4.5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|4|91//138.7||junction to ambient, by package: D 138.7, N 91|~

@ ti/ts3a44159 | TS3A44159 | TS3A44159(?![0-9]) | Texas Instruments | quad SPDT analog switch, 0.45 ohm | logic
supply_abs_max_V|4|//4.6||absolute maximum supply voltage|~
quiescent_uA|10|/0.15/0.4||ICC, VI = VCC or GND, VCC = 4.3 V, 25 C|~
input_capacitance_pF|10|/2.5/||digital input, VI = VCC or GND, VCC = 4.3 V, 25 C|~
switch_on_ohm|9|/0.3/0.45||on-resistance, VCC = 4.3 V, VNO or VNC = 2.5 V, ICOM = -100 mA, 25 C|~
io_off_capacitance_pF|10|/50/||switch off, NC, NO, VCC = 4.3 V, 25 C|~
io_on_capacitance_pF|10|/160/||switch on, COM, VCC = 4.3 V, 25 C|~
theta_ja_K_W|5|45.4//108.0||junction to ambient, by package: PW 108.0, RGT 45.4, RSV 107.1|~

@ ti/cd74hct670 | CD74HCT670 | (CD)?74HCT670(?![0-9]) | Texas Instruments | 4 x 4 register file, 3-state | logic
supply_V|3|4.5//5.5||operating supply voltage|~
supply_abs_max_V|3|//7||absolute maximum supply voltage|~
quiescent_uA|4|//8||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|~
input_capacitance_pF|6|//10||CI|~
power_dissipation_capacitance_pF|6|/66/||CPD, per output, VCC = 5 V, 25 C|~
output_low_V|4|//0.26||VOL at VCC = 4.5 V, IOL = 6 mA, 25 C|~
propagation_delay_ns|6|//50||tPLH, tPHL, data to output, VCC = 4.5 V, CL = 50 pF, 25 C|~
transition_time_ns|6|//15||tTLH, tTHL, VCC = 4.5 V, CL = 50 pF, 25 C|~

@ ti/cd74ac10 | CD74AC10 | (CD)?74AC10(?![0-9]) | Texas Instruments | triple 3-input NAND gate | logic
supply_V|2|1.5//5.5||recommended operating supply voltage
supply_abs_max_V|2|//6||absolute maximum supply voltage|^
output_max_mA|2|//50||absolute maximum continuous output current, either sign
power_dissipation_capacitance_pF|4|/50||Cpd
quiescent_uA|3|//4||ICC, static, VI = VCC or GND, IO = 0, VCC = 5.5 V, 25 C|^
theta_ja_K_W|2|80//86||junction to ambient, by package: E 80, M 86|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/cd74ac112 | CD74AC112 | (CD)?74AC112(?![0-9]) | Texas Instruments | dual J-K flip-flop | logic
supply_V|3|1.5//5.5||recommended operating supply voltage
supply_abs_max_V|2|//6||absolute maximum supply voltage|^
output_max_mA|2|//50||absolute maximum continuous output current, either sign|^
power_dissipation_capacitance_pF|5|/56||Cpd
quiescent_uA|3|//4||ICC, static, VI = VCC or GND, IO = 0, VCC = 5.5 V, 25 C|^
theta_ja_K_W|2|67//73||junction to ambient, by package: E 67, M 73|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/cd74ac238 | CD74AC238 | (CD)?74AC238(?![0-9]) | Texas Instruments | 3-to-8 decoder, outputs high | logic
supply_V|4|1.5//5.5||recommended operating supply voltage
supply_abs_max_V|4|//6||absolute maximum supply voltage
output_max_mA|4|//50||absolute maximum continuous output current, either sign
quiescent_uA|5|//8||ICC, static, VI = VCC or GND, IO = 0, VCC = 5.5 V, 25 C
input_capacitance_pF|5|//10||Ci, 25 C
power_dissipation_capacitance_pF|6|/110||Cpd
output_high_V|5|3.94||VOH at VCC = 4.5 V, IOH = -24 mA, 25 C
output_low_V|5|//0.36||VOL at VCC = 4.5 V, IOL = 24 mA, 25 C
propagation_delay_ns|6|3.8//15||tPLH, A, B or C to any Y, VCC = 5 V, CL = 50 pF, -55 to 125 C
theta_ja_K_W|5|83.9//126.2||junction to ambient, by package: BQB 83.9, D 106.6, PW 126.2|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/cd74act138 | CD74ACT138 | CD74ACT138(?![0-9]) | Texas Instruments | 3-to-8 decoder | logic
supply_V|4|4.5//5.5||recommended operating supply voltage
supply_abs_max_V|4|//6||absolute maximum supply voltage
output_max_mA|4|//50||absolute maximum continuous output current, either sign
quiescent_uA|5|//8||ICC, static, VI = VCC or GND, IO = 0, VCC = 5.5 V, 25 C
input_capacitance_pF|5|//10||Ci, 25 C
power_dissipation_capacitance_pF|5|/110||Cpd
output_high_V|5|3.94||VOH at VCC = 4.5 V, IOH = -24 mA, 25 C
output_low_V|5|//0.36||VOL at VCC = 4.5 V, IOL = 24 mA, 25 C
propagation_delay_ns|5|3//12||tPLH, A, B or C to any Y, VCC = 5 V, CL = 50 pF, -55 to 125 C
theta_ja_K_W|4|67//126.2||junction to ambient, by package: BQB 83.9, D 106.6, N 67, PW 126.2|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/cd74act238 | CD74ACT238 | (CD)?74ACT238(?![0-9]) | Texas Instruments | 3-to-8 decoder, outputs high | logic
supply_V|3|4.5//5.5||recommended operating supply voltage
supply_abs_max_V|3|//6||absolute maximum supply voltage|^
output_max_mA|3|//50||absolute maximum continuous output current, either sign|^
power_dissipation_capacitance_pF|4|/110||Cpd
quiescent_uA|4|//8||ICC, static, VI = VCC or GND, IO = 0, VCC = 5.5 V, 25 C|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/cd74hc123 | CD74HC123 | (CD|(?=74HC123\w?\w?[EMR]))74HC123(?!\d) | Texas Instruments | dual retriggerable monostable | logic
supply_abs_max_V|3|//7||absolute maximum supply voltage|^
supply_V|3|2//6||recommended operating supply voltage, HC types|^^
output_max_mA|3|//25||absolute maximum output source or sink current, either sign|^
quiescent_uA|3|//8||ICC, static, VI = VCC or GND, IO = 0, VCC = 6 V, 25 C
output_low_V|3|//0.26||VOL at VCC = 4.5 V, IOL = 4 mA, 25 C

@ ti/cd74hc154 | CD74HC154 | (CD)?74HC154(?![0-9]) | Texas Instruments | 4-to-16 decoder | logic
supply_abs_max_V|3|//7||absolute maximum supply voltage|^
input_capacitance_pF|5|//10||Ci
power_dissipation_capacitance_pF|5|/88||Cpd, per gate, VCC = 5 V, 25 C
quiescent_uA|3|//8||ICC, static, VI = VCC or GND, IO = 0, VCC = 6 V, 25 C|~
! variant | supply_abs_max_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/cd74hc173 | CD74HC173 | (CD|(?=74HC173\w?\w?[EMR]))74HC173(?!\d) | Texas Instruments | quad D register, 3-state | logic
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
input_capacitance_pF|6|//10||Ci, 25 C
output_high_V|5|3.98||VOH at VCC = 4.5 V, IOH = -6 mA, 25 C
output_low_V|5|//0.26||VOL at VCC = 4.5 V, IOL = 6 mA, 25 C
supply_V|4|2//6||recommended operating supply voltage, HC types
quiescent_uA|5|//8||ICC, static, VI = VCC or GND, VCC = 6 V, 25 C
power_dissipation_capacitance_pF|6|/29||Cpd, per package, VCC = 5 V
propagation_delay_ns|6|/17/40||tpd, clock to output, VCC = 4.5 V, CL = 50 pF (the typical figure at 5 V and 15 pF), 25 C

@ ti/cd74hc237 | CD74HC237 | (CD)?74HC237(?![0-9]) | Texas Instruments | 3-to-8 decoder with address latch | logic
supply_abs_max_V|4|//7||absolute maximum supply voltage|^
input_capacitance_pF|6|//10||Ci
quiescent_uA|5|//8||ICC, static, VI = VCC or GND, IO = 0, VCC = 6 V, 25 C|~
! variant | supply_abs_max_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/cd74hc238 | CD74HC238 | (CD)?74HC238(?![0-9]) | Texas Instruments | 3-to-8 decoder, outputs high | logic
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
input_capacitance_pF|6|//10||Ci, 25 C
output_high_V|5|3.98||VOH at VCC = 4.5 V, IOH = -4 mA, 25 C
output_low_V|5|//0.26||VOL at VCC = 4.5 V, IOL = 4 mA, 25 C
supply_V|4|2//6||recommended operating supply voltage, HC types
quiescent_uA|5|//8||ICC, static, VI = VCC or GND, VCC = 6 V, 25 C
power_dissipation_capacitance_pF|6|/67||Cpd, CL = 15 pF, VCC = 5 V
propagation_delay_ns|6|/13/30||tpd, address to output, VCC = 4.5 V, CL = 50 pF (the typical figure at 5 V and 15 pF), 25 C
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/cd74hc283 | CD74HC283 | (CD)?74HC283(?![0-9]) | Texas Instruments | 4-bit full adder | logic
supply_V|4|2//6||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|5|//8||ICC, static, VI = VCC or GND, VCC = 6 V, 25 C
input_capacitance_pF|6|//10||Ci, 25 C
power_dissipation_capacitance_pF|6|/70||Cpd, per package, VCC = 5 V
output_high_V|5|3.98||VOH at VCC = 4.5 V, IOH = -4 mA, 25 C
output_low_V|5|//0.26||VOL at VCC = 4.5 V, IOL = 4 mA, 25 C
theta_ja_K_W|4|67//73||junction to ambient, by package: D 73, N 67|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/cd74hc30 | CD74HC30 | (CD)?74HC30(?![0-9]) | Texas Instruments | 8-input NAND gate | logic
supply_V|4|2/5/6||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|5|//2||ICC, static, IO = 0, VCC = 6 V, 25 C
input_capacitance_pF|5|/3/10||Ci, VCC = 5 V, 25 C
power_dissipation_capacitance_pF|6|/25||Cpd, no load, VCC = 2 to 6 V
output_low_V|5|/0.17/0.26||VOL at VCC = 4.5 V, IOL = 4 mA, 25 C
transition_time_ns|6|/8/15||tt at VCC = 4.5 V, CL = 50 pF, 25 C
propagation_delay_ns|6|/9/18||tpd, input to output, VCC = 4.5 V, CL = 50 pF, 25 C
theta_ja_K_W|5|65.1//151.7||junction to ambient, by package: N 65.1, D 133.6, NS 122.6, PW 151.7|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/cd74hc4017 | CD74HC4017 | (CD)?74HC4017(?![0-9]) | Texas Instruments | decade counter with decoded outputs | logic
supply_abs_max_V|3|//7||absolute maximum supply voltage|^
input_capacitance_pF|5|//10||Ci, CL = 50 pF
power_dissipation_capacitance_pF|5|/39||Cpd, CL = 15 pF 5
quiescent_uA|3|//8||ICC, static, VI = VCC or GND, IO = 0, VCC = 6 V, 25 C|~
! variant | supply_abs_max_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/cd74hc4094 | CD74HC4094 | (CD)?74HC4094(?![0-9]) | Texas Instruments | 8-bit shift register with output register | logic
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
output_high_V|5|3.98||VOH at VCC = 4.5 V, IOH = -6 mA, 25 C
output_low_V|5|//0.26||VOL at VCC = 4.5 V, IOL = 6 mA, 25 C
quiescent_uA|5|//8||ICC, static, VI = VCC or GND, VCC = 6 V, 25 C
power_dissipation_capacitance_pF|7|/90||Cpd, per register, VCC = 5 V, CL = 15 pF|^
input_capacitance_pF|7|//10||Ci, 25 C|^
theta_ja_K_W|4|64//108||junction to ambient, by package: N 67, D 73, NS 64, PW 108|~
! variant | quiescent_uA | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/cd74hc42 | CD74HC42 | (CD)?74HC42(?![0-9]) | Texas Instruments | BCD to decimal decoder | logic
supply_abs_max_V|3|//7||absolute maximum supply voltage|^
input_capacitance_pF|4|//10||Ci
power_dissipation_capacitance_pF|5|/65||Cpd, per gate, VCC = 5 V, 25 C
quiescent_uA|3|//8||ICC, static, VI = VCC or GND, IO = 0, VCC = 6 V, 25 C|~
! variant | supply_abs_max_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/cd74hc4514 | CD74HC4514 | (CD)?74HC4514(?![0-9]) | Texas Instruments | 4-to-16 decoder with latch | logic
supply_abs_max_V|3|//7||absolute maximum supply voltage|^
input_capacitance_pF|5|//10||CIN|^
power_dissipation_capacitance_pF|5|/70||Cpd, per gate, VCC = 5 V, 25 C
quiescent_uA|4|//8||ICC, static, VI = VCC or GND, VCC = 6 V, 25 C|^
! variant | supply_abs_max_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/cd74hc85 | CD74HC85 | (CD|(?=74HC85\w?\w?[EMR]))74HC85(?!\d) | Texas Instruments | 4-bit magnitude comparator | logic
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|5|//8||ICC, static, VI = VCC or GND, VCC = 6 V, 25 C
power_dissipation_capacitance_pF|6|/24||Cpd, VCC = 5 V, 25 C
input_capacitance_pF|6|//10||Ci
theta_ja_K_W|4|64//108||junction to ambient, by package: D 73, N 67, NS 64, PW 108|~

@ ti/cd74hct11 | CD74HCT11 | (CD)?74HCT11(?![0-9]) | Texas Instruments | triple 3-input AND gate | logic
supply_V|4|4.5//5.5||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|5|//2||ICC, static, IO = 0, VCC = 5.5 V, 25 C
input_capacitance_pF|5|//10||Ci, 25 C
power_dissipation_capacitance_pF|5|/28||Cpd, no load
output_low_V|5|//0.26||VOL at VCC = 4.5 V, IOL = 4 mA, 25 C
transition_time_ns|5|//15||tt at VCC = 4.5 V, CL = 50 pF, 25 C
propagation_delay_ns|5|//28||tpd, input to output, VCC = 4.5 V, CL = 50 pF, 25 C
theta_ja_K_W|4|63.8//100.1||junction to ambient, by package: N 63.8, D 100.1|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/cd74hct125 | CD74HCT125 | (CD)?74HCT125(?![0-9]) | Texas Instruments | quad buffer, 3-state, enable low | logic
supply_V|4|4.5//5.5||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//35||absolute maximum continuous output current, either sign
quiescent_uA|5|//8||ICC, static, IO = 0, VCC = 5.5 V, 25 C
input_capacitance_pF|5|//10||Ci, 25 C
power_dissipation_capacitance_pF|6|/34||Cpd, no load, VCC = 5 V
transition_time_ns|5|//12||tt at VCC = 4.5 V, CL = 50 pF, 25 C
propagation_delay_ns|5|//25||tpd, input to output, VCC = 4.5 V, CL = 50 pF, 25 C
theta_ja_K_W|4|103.8//138.7||junction to ambient, by package: N 103.8, D 138.7|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/cd74hct132 | CD74HCT132 | (CD)?74HCT132(?![0-9]) | Texas Instruments | quad 2-input NAND gate with Schmitt-trigger inputs | logic
supply_V|4|4.5//5.5||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|5|//2||ICC, static, IO = 0, VCC = 5.5 V, 25 C
input_capacitance_pF|5|//10||Ci, VCC = 5 V, 25 C
power_dissipation_capacitance_pF|6|/30||Cpd, no load, VCC = 5 V
output_low_V|5|//0.26||VOL at VCC = 4.5 V, IOL = 4 mA, 25 C
transition_time_ns|5|//15||tt at VCC = 4.5 V, CL = 50 pF, 25 C
propagation_delay_ns|5|//33||tpd, input to output, VCC = 4.5 V, CL = 50 pF, 25 C
theta_ja_K_W|4|63.3//99.4||junction to ambient, by package: N 63.3, D 99.4|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/cd74hct153 | CD74HCT153 | (CD)?74HCT153(?![0-9]) | Texas Instruments | dual 4-to-1 selector | logic
supply_abs_max_V|3|//7||absolute maximum supply voltage|^
input_capacitance_pF|5|//10||Ci
power_dissipation_capacitance_pF|5|/45||Cpd, per gate, VCC = 5 V, 25 C
quiescent_uA|4|//8||ICC, static, VI = VCC or GND, IO = 0, VCC = 5.5 V, 25 C|~
! variant | supply_abs_max_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/cd74hct157 | CD74HCT157 | (CD)?74HCT157(?![0-9]) | Texas Instruments | quad 2-to-1 selector | logic
supply_abs_max_V|3|//7||absolute maximum supply voltage|^
supply_V|3|4.5//5.5||recommended operating supply voltage, HCT types|^^
quiescent_uA|4|//8||ICC, static, VI = VCC or GND, IO = 0, VCC = 5.5 V, 25 C
input_capacitance_pF|5|//10||Ci, 25 C
power_dissipation_capacitance_pF|5|/70||Cpd, per multiplexer, HCT157, VCC = 5 V
output_low_V|4|//0.26||VOL at VCC = 4.5 V, IOL = 4 mA, 25 C
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/cd74hct163 | CD74HCT163 | (CD)?74HCT163(?![0-9]) | Texas Instruments | 4-bit binary counter | logic
supply_abs_max_V|4|//7||absolute maximum supply voltage|^
power_dissipation_capacitance_pF|8|/60||Cpd, per gate, VCC = 5 V, 25 C
input_capacitance_pF|8|//10||CIN|^
quiescent_uA|5|//8||ICC, static, VI = VCC or GND, IO = 0, VCC = 5.5 V, 25 C|~
! variant | supply_abs_max_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/cd74hct164 | CD74HCT164 | (CD)?74HCT164(?![0-9]) | Texas Instruments | 8-bit serial-in parallel-out shift register | logic
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|5|//8||ICC, static, VI = VCC or GND, VCC = 6 V, 25 C
theta_ja_K_W|4|80//86||junction to ambient, by package: D 86, N 80|~
! variant | quiescent_uA | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/cd74hct165 | CD74HCT165 | (CD)?74HCT165(?![0-9]) | Texas Instruments | 8-bit parallel-in serial-out shift register | logic
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|5|//8||ICC, static, VI = VCC or GND, VCC = 6 V, 25 C
input_capacitance_pF|7|//10||Ci
power_dissipation_capacitance_pF|7|/17||Cpd, per gate, VCC = 5 V, 25 C
output_high_V|5|3.98||VOH at VCC = 4.5 V, IOH = -4 mA
output_low_V|5|//0.26||VOL at VCC = 4.5 V, IOL = 4 mA
theta_ja_K_W|4|67//73||junction to ambient, by package: D 73, N 67|~
! variant | quiescent_uA | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/cd74hct174 | CD74HCT174 | (CD)?74HCT174(?![0-9]) | Texas Instruments | hex D flip-flop | logic
supply_abs_max_V|3|//7||absolute maximum supply voltage|^
input_capacitance_pF|5|//10||Ci
supply_V|3|4.5//5.5||recommended operating supply voltage, HCT types|^^
quiescent_uA|4|//8||ICC, static, VI = VCC or GND, IO = 0, VCC = 5.5 V, 25 C
output_low_V|4|//0.26||VOL at VCC = 4.5 V, IOL = 4 mA, 25 C
power_dissipation_capacitance_pF|6|/44||Cpd, per flip-flop, VCC = 5 V
propagation_delay_ns|6|//40||tpd, clock to Q, VCC = 4.5 V, CL = 50 pF, 25 C
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/cd74hct175 | CD74HCT175 | (CD)?74HCT175(?![0-9]) | Texas Instruments | quad D flip-flop | logic
supply_abs_max_V|3|//7||absolute maximum supply voltage|^
input_capacitance_pF|5|//10||Ci
quiescent_uA|4|//8||ICC, static, VI = VCC or GND, IO = 0, VCC = 5.5 V, 25 C|~
! variant | supply_abs_max_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/cd74hct20 | CD74HCT20 | (CD)?74HCT20(?![0-9]) | Texas Instruments | dual 4-input NAND gate | logic
supply_V|4|4.5//5.5||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|5|//2||ICC, static, IO = 0, VCC = 5.5 V, 25 C
input_capacitance_pF|5|//10||Ci, VCC = 5 V, 25 C
power_dissipation_capacitance_pF|5|/38||Cpd, no load, VCC = 5 V
output_low_V|5|//0.26||VOL at VCC = 4.5 V, IOL = 4 mA, 25 C
transition_time_ns|5|//15||tt at VCC = 4.5 V, CL = 50 pF, 25 C
propagation_delay_ns|5|//28||tpd, input to output, VCC = 4.5 V, CL = 50 pF, 25 C
theta_ja_K_W|4|65.2//102.6||junction to ambient, by package: N 65.2, D 102.6|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/cd74hct241 | CD74HCT241 | (CD)?74HCT241(?![0-9]) | Texas Instruments | octal buffer, 3-state | logic
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//35||absolute maximum continuous output current, either sign
quiescent_uA|5|//8||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|^
input_capacitance_pF|8|//10||CIN|^
power_dissipation_capacitance_pF|8|/38||Cpd, per gate, VCC = 5 V, 25 C
theta_ja_K_W|4|84.6//131.8||junction to ambient, by package: DW 109.1, DB 122.7, N 84.6, NS 113.4, PW 131.8|~
! variant | quiescent_uA | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/cd74hct253 | CD74HCT253 | (CD)?74HCT253(?![0-9]) | Texas Instruments | dual 4-to-1 selector, 3-state | logic
supply_abs_max_V|3|//7||absolute maximum supply voltage|^
input_capacitance_pF|5|//10||Ci
power_dissipation_capacitance_pF|5|/46||Cpd, per gate, VCC = 5 V, 25 C
quiescent_uA|4|//8||ICC, static, VI = VCC or GND, IO = 0, VCC = 5.5 V, 25 C|~
! variant | supply_abs_max_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/cd74hct257 | CD74HCT257 | (CD)?74HCT257(?![0-9]) | Texas Instruments | quad 2-to-1 selector, 3-state | logic
supply_abs_max_V|3|//7||absolute maximum supply voltage|^
supply_V|3|4.5//5.5||recommended operating supply voltage, HCT types|^^
quiescent_uA|4|//8||ICC, static, VI = VCC or GND, IO = 0, VCC = 5.5 V, 25 C
output_low_V|4|//0.26||VOL at VCC = 4.5 V, IOL = 6 mA, 25 C
input_capacitance_pF|5|//10||Ci, 25 C
power_dissipation_capacitance_pF|5|/45||Cpd, per multiplexer, VCC = 5 V
propagation_delay_ns|5|//33||tpd, data to output, VCC = 4.5 V, CL = 50 pF, 25 C
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/cd74hct30 | CD74HCT30 | (CD)?74HCT30(?![0-9]) | Texas Instruments | 8-input NAND gate | logic
supply_V|4|4.5//5.5||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|5|//2||ICC, static, IO = 0, VCC = 5.5 V, 25 C
input_capacitance_pF|5|//10||Ci, VCC = 5 V, 25 C
power_dissipation_capacitance_pF|5|/26||Cpd, no load, VCC = 5 V
output_low_V|5|//0.26||VOL at VCC = 4.5 V, IOL = 4 mA, 25 C
transition_time_ns|5|//15||tt at VCC = 4.5 V, CL = 50 pF, 25 C
propagation_delay_ns|5|//28||tpd, input to output, VCC = 4.5 V, CL = 50 pF, 25 C
theta_ja_K_W|4|64.7//101.8||junction to ambient, by package: N 64.7, D 101.8|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/cd74hct4040 | CD74HCT4040 | (CD)?74HCT4040(?![0-9]) | Texas Instruments | 12-stage binary counter | logic
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|5|//8||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C|^
input_capacitance_pF|6|//10||CIN|^
power_dissipation_capacitance_pF|6|/40/||CPD, VCC = 5 V, 25 C|^
output_high_V|5|3.98||VOH at VCC = 4.5 V, IOH = -4 mA
output_low_V|5|//0.26||VOL at VCC = 4.5 V, IOL = 4 mA
theta_ja_K_W|4|64//73||junction to ambient, by package: D 73, N 67, NS 64|~
! variant | quiescent_uA | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/cd74hct4075 | CD74HCT4075 | (CD)?74HCT4075(?![0-9]) | Texas Instruments | triple 3-input OR gate | logic
supply_V|4|4.5//5.5||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|5|//2||ICC, static, IO = 0, VCC = 5.5 V, 25 C
input_capacitance_pF|5|//10||Ci, VCC = 5 V, 25 C
power_dissipation_capacitance_pF|5|/28||Cpd, no load, VCC = 5 V
output_low_V|5|//0.26||VOL at VCC = 4.5 V, IOL = 4 mA, 25 C
transition_time_ns|5|//15||tt at VCC = 4.5 V, CL = 50 pF, 25 C
propagation_delay_ns|5|//24||tpd, input to output, VCC = 4.5 V, CL = 50 pF, 25 C
theta_ja_K_W|4|/61.2/||junction to ambient, package N 61.2|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/cd74hct688 | CD74HCT688 | (CD)?74HCT688(?![0-9]) | Texas Instruments | 8-bit identity comparator | logic
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
supply_V|4|4.5//5.5||recommended operating supply voltage, HCT types
quiescent_uA|5|//8||ICC, static, VI = VCC or GND, VCC = 5.5 V, 25 C
input_capacitance_pF|6|//10||Ci, 25 C
power_dissipation_capacitance_pF|6|/22||Cpd, VCC = 5 V
output_high_V|5|3.98||VOH at VCC = 4.5 V, IOH = -4 mA, 25 C
output_low_V|5|//0.26||VOL at VCC = 4.5 V, IOL = 4 mA, 25 C
propagation_delay_ns|6|/14/34||tpd, An to output, VCC = 4.5 V, CL = 50 pF (the typical figure at 5 V and 15 pF), 25 C
theta_ja_K_W|4|84.6//131.8||junction to ambient, by package: DW 109.1, N 84.6, NS 113.4, PW 131.8|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74ac573 | SN74AC573 | (SN)?74AC573(?![0-9]) | Texas Instruments | octal D latch, 3-state | logic
supply_V|4|2//6||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//50||absolute maximum continuous output current, either sign
quiescent_uA|5|//4||ICC, static, VI = VCC or GND, IO = 0, VCC = 5.5 V, 25 C
input_capacitance_pF|5|/5||Ci, VI = VCC or GND, VCC = 5 V, 25 C
power_dissipation_capacitance_pF|6|/25||Cpd, CL = 50 pF, f = 1 MHz
propagation_delay_ns|6|2.5//10||tPLH, D to Q, VCC = 5 V, CL = 50 pF, 25 C
theta_ja_K_W|5|60//126.2||junction to ambient, by package: DW 101.2, DB 70, N 69, NS 60, PW 126.2, RKS 68|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74ac74 | SN74AC74 | (SN)?74AC74(?![0-9]) | Texas Instruments | dual D flip-flop with preset and clear | logic
supply_V|4|2//6||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//50||absolute maximum continuous output current, either sign
quiescent_uA|5|//2||ICC, static, IO = 0, VCC = 5.5 V, 25 C
input_capacitance_pF|5|/3||Ci, VI = VCC or GND, VCC = 5 V, 25 C
power_dissipation_capacitance_pF|6|/45||Cpd, CL = 50 pF, f = 1 MHz
propagation_delay_ns|6|3.5/6/10||tPLH, CLK to Q, VCC = 5 V, CL = 50 pF, 25 C|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74act04 | SN74ACT04 | (SN)?74ACT04(?![0-9]) | Texas Instruments | hex inverter | logic
supply_V|5|4.5//5.5||recommended operating supply voltage
supply_abs_max_V|5|//7||absolute maximum supply voltage
output_max_mA|5|//50||absolute maximum continuous output current, either sign
quiescent_uA|6|//2||ICC, static, VI = VCC or GND, IO = 0, VCC = 5.5 V, 25 C
input_capacitance_pF|6|/4.5||Ci, VI = VCC or GND, VCC = 5 V, 25 C
power_dissipation_capacitance_pF|6|/45||Cpd, CL = 50 pF f = 1 MHz
propagation_delay_ns|6|1/6/8.5||tPLH, input to output, VCC = 5 V, CL = 50 pF, 25 C
theta_ja_K_W|5|76//148||junction to ambient, by package: BQA 85.4, D 89.9, DB 96, N 80, NS 76, PW 148|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74act245 | SN74ACT245 | (SN)?74ACT245(?![0-9]) | Texas Instruments | octal bus transceiver, 3-state | logic
supply_V|5|4.5//5.5||recommended operating supply voltage
supply_abs_max_V|5|//7||absolute maximum supply voltage
output_max_mA|5|//50||absolute maximum continuous output current, either sign
quiescent_uA|6|//4||ICC, static, VI = VCC or GND, IO = 0, VCC = 5.5 V, 25 C
input_capacitance_pF|6|/4.5||Ci, VI = VCC or GND, VCC = 5 V, 25 C
power_dissipation_capacitance_pF|6|/45||Cpd, CL = 50 pF, f = 1 MHz
propagation_delay_ns|6|1/4/7.5||tPLH, A or B to B or A, VCC = 5 V, CL = 50 pF, 25 C
theta_ja_K_W|5|67.7//126.6||junction to ambient, by package: DB 105.4, DGS 123.5, DW 98.6, N 69, NS 99.7, PW 126.6, RKS 67.7|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74act32 | SN74ACT32 | (SN)?74ACT32(?![0-9]) | Texas Instruments | quad 2-input OR gate | logic
supply_V|5|4.5//5.5||recommended operating supply voltage
supply_abs_max_V|5|//7||absolute maximum supply voltage
output_max_mA|5|//50||absolute maximum continuous output current, either sign
quiescent_uA|6|//2||ICC, static, VI = VCC or GND, IO = 0, VCC = 5.5 V, 25 C
input_capacitance_pF|6|/2.6||Ci, VI = VCC or GND, VCC = 5 V, 25 C
power_dissipation_capacitance_pF|7|/40||Cpd, CL = 50 pF, f = 1 MHz
propagation_delay_ns|7|1/6.5/9||tPLH, input to output, VCC = 5 V, CL = 50 pF, 25 C
theta_ja_K_W|6|76//145.7||junction to ambient, by package: BQA 91.3, D 119.9, DB 96, N 80, NS 76, PW 145.7|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74ahc04 | SN74AHC04 | (SN)?74AHC04(?![0-9]) | Texas Instruments | hex inverter | logic
supply_V|4|2//5.5||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|5|//2||ICC, static, IO = 0, VCC = 5.5 V, 25 C
input_capacitance_pF|5|/2/10||Ci, VI = VCC or GND, VCC = 5 V, 25 C
power_dissipation_capacitance_pF|6|/12||Cpd, no load, f = 1 MHz
output_high_V|5|3.94||VOH at VCC = 4.5 V, IOH = -8 mA, 25 C
propagation_delay_ns|6|/5.3/7.5||tPLH, input to output, VCC = 5 V, CL = 50 pF, 25 C
theta_ja_K_W|5|47//147.7||junction to ambient, by package: D 124.5, DB 96, DGV 127, N 80, NS 76, PW 147.7, RGY 47, BQA 88.3|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74ahc05 | SN74AHC05 | (SN)?74AHC05(?![0-9]) | Texas Instruments | hex inverter, open drain | logic
supply_V|3|2//5.5||recommended operating supply voltage
supply_abs_max_V|2|//7||absolute maximum supply voltage|^
output_max_mA|2|//25||absolute maximum continuous output current, either sign|^
power_dissipation_capacitance_pF|4|/3||Cpd, no load, f = 1 MHz
quiescent_uA|3|//2||ICC, static, VI = VCC or GND, IO = 0, VCC = 5.5 V, 25 C|~
theta_ja_K_W|2|80//127||junction to ambient, by package: D 86, DB 96, DGV 127, N 80, PW 113|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74ahc125 | SN74AHC125 | (SN)?74AHC125(?![0-9]) | Texas Instruments | quad buffer, 3-state, enable low | logic
supply_V|5|2//5.5||recommended operating supply voltage
supply_abs_max_V|5|//7||absolute maximum supply voltage
output_max_mA|5|//25||absolute maximum continuous output current, either sign
quiescent_uA|7|//40||ICC, static, VI = VCC or GND, IO = 0, VCC = 5.5 V, -40 to 85 C
power_dissipation_capacitance_pF|10|/9.5||Cpd, no load and f = 1 MHz
output_high_V|6|3.8||VOH at VCC = 4.5 V, IOH = -8 mA
propagation_delay_ns|9|/5.3/7.5||tPLH, tPHL, A to Y, VCC = 5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|6|56.3//147.7||junction to ambient, by package: D 124.5, DB 107.3, NS 89.9, DGV 134.6, PW 147.7, N 56.3, RGY 87.1, BQA 88.3|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74ahc138 | SN74AHC138 | (SN)?74AHC138(?![0-9]) | Texas Instruments | 3-to-8 decoder | logic
supply_V|5|2//5.5||recommended operating supply voltage
supply_abs_max_V|5|//7||absolute maximum supply voltage
output_max_mA|5|//25||absolute maximum continuous output current, either sign
input_capacitance_pF|6|/2/10||Ci, VI = VCC or GND, VCC = 5 V, 25 C|^
power_dissipation_capacitance_pF|7|/13||Cpd, no load, f = 1 MHz
output_high_V|6|3.94||VOH at VCC = 4.5 V, IOH = -8 mA, 25 C
output_low_V|6|//0.36||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C|^
propagation_delay_ns|7|/7.2/10.1||tPLH, A, B or C to any Y, VCC = 5 V, CL = 50 pF, 25 C
quiescent_uA|6|//4||ICC, static, VI = VCC or GND, IO = 0, VCC = 5.5 V, 25 C|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74ahc14 | SN74AHC14 | (SN)?74AHC14(?![0-9]) | Texas Instruments | hex Schmitt-trigger inverter | logic
supply_V|4|2//5.5||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
power_dissipation_capacitance_pF|6|/9||Cpd, no load, f = 1 MHz, VCC = 5 V
propagation_delay_ns|7|/7/10.6||tPLH, tPHL, A to Y, VCC = 5 V, CL = 50 pF, 25 C|~
quiescent_uA|6|//1||ICC, static, VI = VCC or GND, IO = 0, VCC = 5.5 V, 25 C|~
theta_ja_K_W|5|61.9//147.7||junction to ambient, by package: D 124.5, DB 137.8, DGV 141.9, N 61.9, NS 94.7, PW 147.7, RGY 87.1, BQA 88.3|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74ahc1g00 | SN74AHC1G00 | (SN)?74AHC1G00(?![0-9]) | Texas Instruments | single 2-input NAND gate | logic
supply_V|4|2//5.5||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|6|//10||ICC, static, VI = VCC or GND, IO = 0, -40 to 85 C, VCC = 5.5 V
input_capacitance_pF|6|//10||Ci, VI = VCC or GND, -40 to 85 C, VCC = 5 V
power_dissipation_capacitance_pF|7|/9.5||Cpd, no load, f = 1 MHz
output_low_V|6|//0.44||VOL at VCC = 4.5 V, IOL = 8 mA
propagation_delay_ns|7|/5.2/7.5||tPLH, tPHL, A or B to Y, VCC = 5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|5|256//289.2||junction to ambient, by package: DBV 278, DCK 289.2, DRL 256|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74ahc1g02 | SN74AHC1G02 | (SN|(?=74AHC1G02[DY]\w\w))74AHC1G02(?!\d) | Texas Instruments | single 2-input NOR gate | logic
supply_V|4|2//5.5||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|5|//1||ICC, static, VCC = 5.5 V, 25 C
input_capacitance_pF|5|/4/10||Ci, VI = VCC or GND, VCC = 5 V, 25 C
power_dissipation_capacitance_pF|6|/15||Cpd, no load, f = 1 MHz
output_high_V|5|3.94||VOH at VCC = 4.5 V, IOH = -8 mA, 25 C
output_low_V|5|//0.36||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C
theta_ja_K_W|5|278//328.7||junction to ambient, by package: DBV 278, DCK 289.2, DRL 328.7|~

@ ti/sn74ahc1g04 | SN74AHC1G04 | (SN)?74AHC1G04(?![0-9]) | Texas Instruments | single inverter | logic
supply_V|4|2//5.5||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|5|//1||ICC, static, VCC = 5.5 V, 25 C
input_capacitance_pF|5|/2/10||Ci, VI = VCC or GND, VCC = 5 V, 25 C
power_dissipation_capacitance_pF|6|/12||Cpd, no load, f = 1 MHz
output_high_V|5|3.94||VOH at VCC = 4.5 V, IOH = -8 mA, 25 C
output_low_V|5|//0.36||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C
theta_ja_K_W|5|278//328.7||junction to ambient, by package: DBV 278, DCK 289.2, DRL 328.7|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74ahc1g08 | SN74AHC1G08 | (SN|(?=74AHC1G08[DY]\w\w))74AHC1G08(?!\d) | Texas Instruments | single 2-input AND gate | logic
supply_V|4|2//5.5||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|5|//1||ICC, static, IO = 0, VCC = 5.5 V, 25 C
input_capacitance_pF|5|/4/10||Ci, VI = VCC or GND, VCC = 5 V, 25 C
power_dissipation_capacitance_pF|6|/18||Cpd, no load, f = 1 MHz
output_high_V|5|3.94||VOH at VCC = 4.5 V, IOH = -8 mA, 25 C
output_low_V|5|//0.36||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C
propagation_delay_ns|6|/5.8/7.9||tPLH, input to output, VCC = 5 V, CL = 50 pF, 25 C
theta_ja_K_W|5|142//289.2||junction to ambient, by package: DBV 278, DCK 289.2, DRL 142|~

@ ti/sn74ahc1g125 | SN74AHC1G125 | (SN)?74AHC1G125(?![0-9]) | Texas Instruments | single buffer, 3-state, enable low | logic
supply_V|4|2//5.5||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|5|//1||ICC, static, IO = 0, VCC = 5.5 V, 25 C
input_capacitance_pF|5|/4/10||Ci, VI = VCC or GND, VCC = 5 V, 25 C
power_dissipation_capacitance_pF|6|/14||Cpd, no load, f = 1 MHz
output_high_V|5|3.94||VOH at VCC = 4.5 V, IOH = -8 mA, 25 C
output_low_V|5|//0.36||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C
propagation_delay_ns|6|/5.3/7.5||tPLH, input to output, VCC = 5 V, CL = 50 pF, 25 C
theta_ja_K_W|5|278//328.7||junction to ambient, by package: DBV 278, DCK 289.2, DRL 328.7|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74ahc1g126 | SN74AHC1G126 | (SN)?74AHC1G126(?![0-9]) | Texas Instruments | single buffer, 3-state, enable high | logic
supply_V|4|2//5.5||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|5|//1||ICC, static, IO = 0, VCC = 5.5 V, 25 C
input_capacitance_pF|5|/4/10||Ci, VI = VCC or GND, VCC = 5 V, 25 C
power_dissipation_capacitance_pF|6|/14||Cpd, no load, f = 1 MHz
output_high_V|5|3.94||VOH at VCC = 4.5 V, IOH = -8 mA, 25 C
output_low_V|5|//0.36||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C
propagation_delay_ns|6|/5.3/7.5||tPLH, input to output, VCC = 5 V, CL = 50 pF, 25 C
theta_ja_K_W|5|278//328.7||junction to ambient, by package: DBV 278, DCK 289.2, DRL 328.7|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74ahc1g14 | SN74AHC1G14 | (SN)?74AHC1G14(?![0-9]) | Texas Instruments | single Schmitt-trigger inverter | logic
supply_V|4|2//5.5||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
input_capacitance_pF|5|/2/10||Ci, VI = VCC or GND, VCC = 5 V, 25 C
power_dissipation_capacitance_pF|6|/9||Cpd, no load, f = 1 MHz
propagation_delay_ns|6|/7/10.6||tPLH, input to output, VCC = 5 V, CL = 50 pF, 25 C
quiescent_uA|5|//1||ICC, static, VI = VCC or GND, IO = 0, VCC = 5.5 V, 25 C
theta_ja_K_W|5|271.8//289.2||junction to ambient, by package: DBV 278, DCK 289.2, DRL 271.8|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74ahc1g32 | SN74AHC1G32 | (SN)?74AHC1G32(?![0-9]) | Texas Instruments | single 2-input OR gate | logic
supply_V|4|2//5.5||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|5|//1||ICC, static, IO = 0, VCC = 5.5 V, 25 C
input_capacitance_pF|5|/2/10||Ci, VCC = 5 V, 25 C
power_dissipation_capacitance_pF|6|/14||Cpd, no load, f = 1 MHz
output_low_V|5|//0.36||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C
propagation_delay_ns|6|/5.3/7.5||tPLH, input to output, VCC = 5 V, CL = 50 pF, 25 C
theta_ja_K_W|5|278//328.7||junction to ambient, by package: DBV 278, DCK 293.4, DRL 328.7|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74ahc1g86 | SN74AHC1G86 | (SN)?74AHC1G86(?![0-9]) | Texas Instruments | single 2-input XOR gate | logic
supply_V|4|2//5.5||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|5|//1||ICC, static, VI = VCC or GND, IO = 0, VCC = 5.5 V, 25 C
input_capacitance_pF|5|/4/10||Ci, VI = VCC or GND, VCC = 5 V, 25 C
power_dissipation_capacitance_pF|6|/18||Cpd, no load, f = 1 MHz
output_high_V|5|3.94||VOH at VCC = 4.5 V, IOH = -8 mA, 25 C
output_low_V|5|//0.36||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C
theta_ja_K_W|5|278//328.7||junction to ambient, by package: DBV 278, DCK 289.2, DRL 328.7|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74ahc244 | SN74AHC244 | (SN)?74AHC244(?![0-9]) | Texas Instruments | octal buffer, 3-state | logic
supply_V|5|2//5.5||recommended operating supply voltage
supply_abs_max_V|5|//7||absolute maximum supply voltage
output_max_mA|5|//25||absolute maximum continuous output current, either sign
quiescent_uA|6|//4||ICC, static, VI = VCC or GND, IO = 0, VCC = 5.5 V, 25 C
input_capacitance_pF|6|/2/10||Ci, VI = VCC or GND, VCC = 5 V, 25 C
power_dissipation_capacitance_pF|8|/8.6||Cpd, no load, f = 1 MHz
output_high_V|6|3.94||VOH at VCC = 4.5 V, IOH = -8 mA, 25 C
output_low_V|6|//0.36||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C
propagation_delay_ns|7|/5.4/7.5||tPLH, input to output, VCC = 5 V, CL = 50 pF, 25 C
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74ahc273 | SN74AHC273 | (SN)?74AHC273(?![0-9]) | Texas Instruments | octal D flip-flop with clear | logic
supply_V|4|2//5.5||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|5|//4||ICC, static, VI = VCC or GND, IO = 0, VCC = 5.5 V, 25 C
input_capacitance_pF|5|/2.5/10||Ci, VI = VCC or GND, VCC = 5 V, 25 C
power_dissipation_capacitance_pF|7|/31||Cpd, no load, f = 1 MHz
output_high_V|5|3.94||VOH at VCC = 4.5 V, IOH = -8 mA, 25 C
output_low_V|5|//0.36||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C
propagation_delay_ns|6|/7.3/11||tPLH, tPHL, CLK to Q, VCC = 5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|5|53.9//118.1||junction to ambient, by package: N 53.9, DW 81.1, NS 79.4, DB 98.7, PW 116.8, DGV 118.1|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74ahc573 | SN74AHC573 | (SN)?74AHC573(?![0-9]) | Texas Instruments | octal D latch, 3-state | logic
supply_V|5|2//5.5||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|6|//4||ICC, static, VI = VCC or GND, IO = 0, VCC = 5.5 V, 25 C
input_capacitance_pF|6|/2.5/10||Ci, VI = VCC or GND, VCC = 5 V, 25 C
power_dissipation_capacitance_pF|8|/16||Cpd, no load, f = 1 MHz
output_high_V|6|3.94||VOH at VCC = 4.5 V, IOH = -8 mA, 25 C
output_low_V|6|//0.36||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C
propagation_delay_ns|7|/6/8.8||tPLH, D to Q, VCC = 5 V, CL = 50 pF, 25 C
theta_ja_K_W|5|53.3//117.2||junction to ambient, by package: DW 81.1, DB 97.9, DGV 117.2, N 53.3, NS 77.6, PW 116.8|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74ahc595 | SN74AHC595 | (SN)?74AHC595(?![0-9]) | Texas Instruments | 8-bit shift register with output register, 3-state | logic
supply_V|5|2//5.5||recommended operating supply voltage
supply_abs_max_V|5|//7||absolute maximum supply voltage
output_max_mA|5|//25||absolute maximum continuous output current, either sign
quiescent_uA|7|//40||ICC, static, -40 to 85 C
power_dissipation_capacitance_pF|11|/25.2||Cpd, no load, f = 1 MHz
output_high_V|6|3.8||VOH at VCC = 4.5 V, IOH = -8 mA
output_low_V|6|//0.44||VOL at VCC = 4.5 V, IOL = 8 mA
propagation_delay_ns|10|/5.6/9.4||tPLH, RCLK to QA-QH, VCC = 5 V, CL = 50 pF, 25 C
theta_ja_K_W|6|47.8//135.9||junction to ambient, by package: BQB 91.8, D 93.8, DB 97.8, N 47.8, PW 135.9|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74ahc74 | SN74AHC74 | (SN)?74AHC74(?![0-9]) | Texas Instruments | dual D flip-flop with preset and clear | logic
supply_V|5|2//5.5||recommended operating supply voltage
supply_abs_max_V|5|//7||absolute maximum supply voltage
quiescent_uA|6|//2||ICC, static, IO = 0, VCC = 5.5 V, 25 C
input_capacitance_pF|6|/2/10||Ci, VI = VCC or GND, VCC = 5 V, 25 C
power_dissipation_capacitance_pF|8|/32||Cpd, no load, f = 1 MHz
output_high_V|6|3.94||VOH at VCC = 4.5 V, IOH = -8 mA, 25 C
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74ahct00 | SN74AHCT00 | (SN)?74AHCT00(?![0-9]) | Texas Instruments | quad 2-input NAND gate | logic
supply_V|5|4.5//5.5||recommended operating supply voltage
supply_abs_max_V|5|//7||absolute maximum supply voltage
output_max_mA|5|//25||absolute maximum continuous output current, either sign
quiescent_uA|6|//2||ICC, static, VI = VCC or GND, IO = 0, VCC = 5.5 V, 25 C
input_capacitance_pF|6|/2/10||Ci, VI = VCC or GND, VCC = 5 V, 25 C
power_dissipation_capacitance_pF|7|/10.5||Cpd, no load, f = 1 MHz
output_high_V|6|3.94||VOH at VCC = 4.5 V, IOH = -8 mA, 25 C
output_low_V|6|//0.36||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C
propagation_delay_ns|6|/5.5/7.9||tPLH, input to output, VCC = 5 V, CL = 50 pF, 25 C
theta_ja_K_W|6|47//127||junction to ambient, by package: D 86, DB 96, DGV 127, N 80, NS 76, PW 113, RGY 47, BQA 88.3|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74ahct02 | SN74AHCT02 | (SN)?74AHCT02(?![0-9]) | Texas Instruments | quad 2-input NOR gate | logic
supply_V|4|4.5//5.5||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|5|//2||ICC, static, VCC = 5.5 V, 25 C
input_capacitance_pF|5|/4/10||Ci, VI = VCC or GND, VCC = 5 V, 25 C
power_dissipation_capacitance_pF|5|/17||Cpd, no load, f = 1 MHz
output_high_V|5|3.94||VOH at VCC = 4.5 V, IOH = -8 mA, 25 C
output_low_V|5|//0.36||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C
propagation_delay_ns|5|/3.4/7.5||tPLH, input to output, VCC = 5 V, CL = 50 pF, 25 C
theta_ja_K_W|4|76//113||junction to ambient, by package: D 86, DB 96, NS 76, PW 113, RGY 87.1|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74ahct04 | SN74AHCT04 | (SN)?74AHCT04(?![0-9]) | Texas Instruments | hex inverter | logic
supply_V|4|4.5//5.5||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|5|//2||ICC, static, VI = VCC or GND, IO = 0, VCC = 5.5 V, 25 C
input_capacitance_pF|5|/4/10||Ci, VI = VCC or GND, VCC = 5 V, 25 C
power_dissipation_capacitance_pF|6|/14||Cpd, no load, f = 1 MHz
output_high_V|5|3.94||VOH at VCC = 4.5 V, IOH = -8 mA, 25 C
output_low_V|5|//0.36||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C
propagation_delay_ns|5|/5.5/7.7||tPLH, input to output, VCC = 5 V, CL = 50 pF, 25 C
theta_ja_K_W|5|61.1//147.7||junction to ambient, by package: D 124.5, DB 113.1, DGV 138.7, N 61.1, NS 120.9, PW 147.7, RGY 63.7, BQA 88.3|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74ahct08 | SN74AHCT08 | (SN)?74AHCT08(?![0-9]) | Texas Instruments | quad 2-input AND gate | logic
supply_V|5|4.5//5.5||recommended operating supply voltage
supply_abs_max_V|5|//7||absolute maximum supply voltage
output_max_mA|5|//25||absolute maximum continuous output current, either sign
quiescent_uA|6|//2||ICC, static, VI = VCC or GND, IO = 0, VCC = 5.5 V, 25 C
input_capacitance_pF|6|/4/10||Ci, VI = VCC or GND, VCC = 5 V, 25 C
power_dissipation_capacitance_pF|7|/18||Cpd, no load, f = 1 MHz
output_high_V|6|3.94||VOH at VCC = 4.5 V, IOH = -8 mA, 25 C
output_low_V|6|//0.36||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C
propagation_delay_ns|6|/5.5/7.9||tPLH, input to output, VCC = 5 V, CL = 50 pF, 25 C
theta_ja_K_W|6|59.7//133.3||junction to ambient, by package: D 124.5, DB 109.5, DGV 133.3, N 59.7, BQA 88.3|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74ahct125 | SN74AHCT125 | (SN)?74AHCT125(?![0-9]) | Texas Instruments | quad buffer, 3-state, enable low | logic
supply_V|5|4.5//5.5||recommended operating supply voltage
supply_abs_max_V|5|//7||absolute maximum supply voltage
output_max_mA|5|//25||absolute maximum continuous output current, either sign
quiescent_uA|6|//2||ICC, static, VI = VCC or GND, IO = 0, VCC = 5.5 V, 25 C
input_capacitance_pF|6|/4/10||Ci, VI = VCC or GND, VCC = 5 V, 25 C
power_dissipation_capacitance_pF|7|/14||Cpd, no load, f = 1 MHz
output_high_V|6|3.94||VOH at VCC = 4.5 V, IOH = -8 mA, 25 C
output_low_V|6|//0.36||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C
propagation_delay_ns|6|/5.3/7.5||tPLH, input to output, VCC = 5 V, CL = 50 pF, 25 C
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74ahct126 | SN74AHCT126 | (SN)?74AHCT126(?![0-9]) | Texas Instruments | quad buffer, 3-state, enable high | logic
supply_V|5|4.5//5.5||recommended operating supply voltage
supply_abs_max_V|5|//7||absolute maximum supply voltage
output_max_mA|5|//25||absolute maximum continuous output current, either sign
quiescent_uA|6|//2||ICC, static, VI = VCC or GND, IO = 0, VCC = 5.5 V, 25 C
input_capacitance_pF|6|/4/10||Ci, VI = VCC or GND, VCC = 5 V, 25 C
power_dissipation_capacitance_pF|7|/14||Cpd, no load, f = 1 MHz
output_high_V|6|3.94||VOH at VCC = 4.5 V, IOH = -8 mA, 25 C
output_low_V|6|//0.36||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C
propagation_delay_ns|7|/5.3/7.5||tPLH, input to output, VCC = 5 V, CL = 50 pF, 25 C
theta_ja_K_W|6|57.4//147.7||junction to ambient, by package: D 124.5, DB 107.1, DGV 129.0, N 57.4, NS 120.9, PW 147.7, BQA 88.3|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74ahct138 | SN74AHCT138 | (SN)?74AHCT138(?![0-9]) | Texas Instruments | 3-to-8 decoder | logic
supply_V|5|1.5//5.5||recommended operating supply voltage
supply_abs_max_V|5|//7||absolute maximum supply voltage
output_max_mA|5|//25||absolute maximum continuous output current, either sign
quiescent_uA|6|//4||ICC, static, IO = 0, VCC = 5.5 V, 25 C
input_capacitance_pF|6|/2/10||Ci, VI = VCC or GND, VCC = 5 V, 25 C
power_dissipation_capacitance_pF|7|/14||Cpd, no load, f = 1 MHz
propagation_delay_ns|6|/8.1/11.4||tPLH, A, B or C to any Y, VCC = 5 V, CL = 50 pF, 25 C
theta_ja_K_W|6|39//135.9||junction to ambient, by package: DGV 120, D 93.8, DB 82, N 67, NS 64, PW 135.9, RGY 39|~
! document | supply_V | The sheet prints a recommended supply of 1.5 to 5.5 V for this TTL-input part; the sheets of the other AHCT types print 4.5 to 5.5 V. | as printed; treat it as a 5 V part
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments
# supply_V: the sheet prints 1.5 to 5.5 V; the AHCT family is otherwise specified for 4.5 to 5.5 V.

@ ti/sn74ahct139 | SN74AHCT139 | (SN)?74AHCT139(?![0-9]) | Texas Instruments | dual 2-to-4 decoder | logic
supply_V|3|4.5//5.5||recommended operating supply voltage
supply_abs_max_V|3|//7||absolute maximum supply voltage|^
output_max_mA|3|//25||absolute maximum continuous output current, either sign|^
power_dissipation_capacitance_pF|4|/13||Cpd, no load, f = 1 MHz
quiescent_uA|4|//2||ICC, static, VI = VCC or GND, IO = 0, VCC = 5.5 V, 25 C|~
theta_ja_K_W|3|64//120||junction to ambient, by package: D 73, DB 82, DGV 120, N 67, NS 64, PW 108|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74ahct1g02 | SN74AHCT1G02 | (SN)?74AHCT1G02(?![0-9]) | Texas Instruments | single 2-input NOR gate | logic
supply_V|4|4.5//5.5||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|5|//1||ICC, static, VI = VCC or GND, IO = 0, VCC = 5.5 V, 25 C|^
input_capacitance_pF|5|/4/10||Ci, VI = VCC or GND, VCC = 5 V, 25 C|^
power_dissipation_capacitance_pF|5|/17||Cpd, no load, f = 1 MHz
output_high_V|5|3.94||VOH at VCC = 4.5 V, IOH = -8 mA, 25 C
output_low_V|5|//0.36||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C
propagation_delay_ns|5|/3.4/7.5||tPLH, input to output, VCC = 5 V, CL = 50 pF, 25 C
theta_ja_K_W|4|278//289.2||junction to ambient, by package: DBV 278, DCK 289.2|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74ahct1g04 | SN74AHCT1G04 | (SN)?74AHCT1G04(?![0-9]) | Texas Instruments | single inverter | logic
supply_V|4|4.5//5.5||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|5|//1||ICC, static, IO = 0, VCC = 5.5 V, 25 C
input_capacitance_pF|5|/4||Ci, VI = VCC or GND, VCC = 5 V, 25 C
power_dissipation_capacitance_pF|6|/14||Cpd, no load, f = 1 MHz
output_low_V|5|//0.36||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C
propagation_delay_ns|5|/5.5||tPLH, input to output, VCC = 5 V, CL = 50 pF, 25 C
theta_ja_K_W|5|278//289.2||junction to ambient, by package: DBV 278, DCK 289.2|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74ahct1g08 | SN74AHCT1G08 | (SN)?74AHCT1G08(?![0-9]) | Texas Instruments | single 2-input AND gate | logic
supply_V|4|4.5//5.5||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
input_capacitance_pF|5|/4/10||Ci, VI = VCC or GND, VCC = 5 V
power_dissipation_capacitance_pF|6|/18||Cpd, no load, f = 1 MHz
propagation_delay_ns|6|/5.5/7.9||tPLH, tPHL, A or B to Y, VCC = 5 V, CL = 50 pF, 25 C|~
quiescent_uA|5|//1||ICC, static, VI = VCC or GND, IO = 0, VCC = 5.5 V, 25 C|~
theta_ja_K_W|5|242.9//289.2||junction to ambient, by package: DBV 278, DCK 289.2, DRL 242.9|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74ahct1g125 | SN74AHCT1G125 | (SN)?74AHCT1G125(?![0-9]) | Texas Instruments | single buffer, 3-state, enable low | logic
supply_V|4|4.5//5.5||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|5|//1||ICC, static, IO = 0, VCC = 5.5 V, 25 C
input_capacitance_pF|5|/4/10||Ci, VI = VCC or GND, VCC = 5 V, 25 C
power_dissipation_capacitance_pF|6|/14||Cpd, no load, f = 1 MHz
output_high_V|5|3.94||VOH at VCC = 4.5 V, IOH = -8 mA, 25 C
output_low_V|5|//0.36||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C
propagation_delay_ns|6|/5.3/7.5||tPLH, input to output, VCC = 5 V, CL = 50 pF, 25 C
theta_ja_K_W|5|278//328.7||junction to ambient, by package: DBV 278, DCK 289.2, DRL 328.7|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74ahct1g126 | SN74AHCT1G126 | (SN)?74AHCT1G126(?![0-9]) | Texas Instruments | single buffer, 3-state, enable high | logic
supply_V|4|4.5//5.5||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|5|//1||ICC, static, VI = VCC or GND, IO = 0, VCC = 5.5 V, 25 C
input_capacitance_pF|5|/4/10||Ci, VI = VCC or GND, VCC = 5 V, 25 C
power_dissipation_capacitance_pF|6|/14||Cpd, no load, f = 1 MHz
output_high_V|5|3.94||VOH at VCC = 4.5 V, IOH = -8 mA, 25 C
output_low_V|5|//0.36||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C
propagation_delay_ns|5|/5.3/7.5||tPLH, input to output, VCC = 5 V, CL = 50 pF, 25 C
theta_ja_K_W|5|278//289.2||junction to ambient, by package: DBV 278, DCK 289.2|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74ahct1g14 | SN74AHCT1G14 | (SN)?74AHCT1G14(?![0-9]) | Texas Instruments | single Schmitt-trigger inverter | logic
supply_V|4|4.5//5.5||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|6|//1||ICC, static, VI = VCC or GND, IO = 0, VCC = 5.5 V, 25 C|^
input_capacitance_pF|6|/2/10||Ci, VI = VCC or GND, VCC = 5 V, 25 C|^
power_dissipation_capacitance_pF|6|/12||Cpd, no load, f = 1 MHz
propagation_delay_ns|6|/5.5/8||tPLH, tPHL, A to Y, VCC = 5 V, CL = 50 pF, 25 C|^
theta_ja_K_W|4|278//289.2||junction to ambient, by package: DBV 278, DCK 289.2|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74ahct1g32 | SN74AHCT1G32 | (SN)?74AHCT1G32(?![0-9]) | Texas Instruments | single 2-input OR gate | logic
supply_V|4|4.5//5.5||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|5|//1||ICC, static, IO = 0, VCC = 5.5 V, 25 C
input_capacitance_pF|5|/2/10||Ci, VI = VCC or GND, VCC = 5 V, 25 C
power_dissipation_capacitance_pF|5|/11.5||Cpd, no load, f = 1 MHz
output_high_V|5|3.94||VOH at VCC = 4.5 V, IOH = -8 mA, 25 C
output_low_V|5|//0.36||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C
propagation_delay_ns|5|/5.5/7.9||tPLH, input to output, VCC = 5 V, CL = 50 pF, 25 C
theta_ja_K_W|5|278//328.7||junction to ambient, by package: DBV 278, DCK 287.6, DRL 328.7|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74ahct1g86 | SN74AHCT1G86 | (SN)?74AHCT1G86(?![0-9]) | Texas Instruments | single 2-input XOR gate | logic
supply_V|4|4.5//5.5||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
quiescent_uA|5|//1||ICC, static, or GND, VCC = 5.5 V, 25 C
input_capacitance_pF|5|/2/10||Ci, VI = VCC or GND, VCC = 5 V, 25 C
power_dissipation_capacitance_pF|6|/18||Cpd, no load, f = 1 MHz
propagation_delay_ns|5|/5.5/7.9||tPLH, input to output, VCC = 5 V, CL = 50 pF, 25 C
theta_ja_K_W|5|278//289.2||junction to ambient, by package: DBV 278, DCK 289.2|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74ahct244 | SN74AHCT244 | (SN)?74AHCT244(?![0-9]) | Texas Instruments | octal buffer, 3-state | logic
supply_V|4|4.5//5.5||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|5|//4||ICC, static, VI = VCC or GND, IO = 0, VCC = 5.5 V, 25 C
input_capacitance_pF|5|/2.5/10||Ci, VI = VCC or GND, VCC = 5 V, 25 C
power_dissipation_capacitance_pF|6|/8.2||Cpd, no load, f = 1 MHz
output_high_V|5|3.94||VOH at VCC = 4.5 V, IOH = -8 mA, 25 C
output_low_V|5|//0.36||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C
propagation_delay_ns|5|/5.9/8.4||tPLH, input to output, VCC = 5 V, CL = 50 pF, 25 C
theta_ja_K_W|5|54.9//119.2||junction to ambient, by package: DB 87.2, DGV 119.2, DW 81.1, N 54.9, NS 77.6, PW 116.8|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74ahct245 | SN74AHCT245 | (SN)?74AHCT245(?![0-9]) | Texas Instruments | octal bus transceiver, 3-state | logic
supply_V|4|4.5//5.5||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|5|//4||ICC, static, VI = VCC or GND, IO = 0, VCC = 5.5 V, 25 C
input_capacitance_pF|5|/2.5/10||Ci, OE or DIR VI = VCC or GND, VCC = 5 V, 25 C
power_dissipation_capacitance_pF|6|/13||Cpd, no load, f = 1 MHz
output_high_V|5|3.94||VOH at VCC = 4.5 V, IOH = -8 mA, 25 C
propagation_delay_ns|6|/5.3/8.7||tPLH, A or B to B or A, VCC = 5 V, CL = 50 pF, 25 C
theta_ja_K_W|5|35.1//122.3||junction to ambient, by package: DB 113.1, DGV 116.1, DW 96.2, N 51.5, NS 77.1, PW 122.3, RGY 35.1, RKS 67.7, DGS 118.4|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74ahct273 | SN74AHCT273 | (SN)?74AHCT273(?![0-9]) | Texas Instruments | octal D flip-flop with clear | logic
supply_V|4|4.5//5.5||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|5|//4||ICC, static, VI = VCC or GND, IO = 0, VCC = 5.5 V, 25 C
input_capacitance_pF|5|/2.5/10||Ci, VI = VCC or GND, VCC = 5 V, 25 C
power_dissipation_capacitance_pF|6|/27||Cpd, no load, f = 1 MHz
output_high_V|5|3.94||VOH at VCC = 4.5 V, IOH = -8 mA, 25 C
output_low_V|5|//0.36||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C
propagation_delay_ns|6|/6.5/8.5||tPLH, CLK to Q, VCC = 5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|5|53.9//118.1||junction to ambient, by package: DB 87.2, DW 81.1, DGV 118.1, N 53.9, NS 77.6, PW 116.8|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74ahct32 | SN74AHCT32 | (SN|(?=74AHCT32\w\w?\w?[RT]))74AHCT32(?!\d) | Texas Instruments | quad 2-input OR gate | logic
supply_V|4|4.5//5.5||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|5|//2||ICC, static, VI = VCC or GND, IO = 0, VCC = 5.5 V, 25 C
input_capacitance_pF|5|/2/10||Ci, VI = VCC or GND, VCC = 5 V, 25 C
power_dissipation_capacitance_pF|6|/11.5||Cpd, no load, f = 1 MHz
output_high_V|5|3.94||VOH at VCC = 4.5 V, IOH = -8 mA, 25 C
output_low_V|5|//0.36||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C
propagation_delay_ns|5|/5.5/7.9||tPLH, input to output, VCC = 5 V, CL = 50 pF, 25 C

@ ti/sn74ahct595 | SN74AHCT595 | (SN)?74AHCT595(?![0-9]) | Texas Instruments | 8-bit shift register with output register, 3-state | logic
supply_V|4|4.5//5.5||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|5|//4||ICC, static, VCC = 5.5 V, 25 C
input_capacitance_pF|5|/4/10||Ci, VI = VCC or GND, VCC = 5 V, 25 C
power_dissipation_capacitance_pF|5|/129||Cpd, no load, F = 1 MHz 5 V
output_high_V|5|3.94||VOH at VCC = 4.5 V, IOH = -8 mA, 25 C
output_low_V|5|//0.36||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C
propagation_delay_ns|6|/5.6/9.4||tPLH, RCLK to QA-QH, VCC = 5 V, CL = 50 pF, 25 C
theta_ja_K_W|5|47.5//135.9||junction to ambient, by package: BQB 91.8, D 93.8, DB 97.5, N 47.5, NS 126.2, PW 135.9|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74alvc164245 | SN74ALVC164245 | (SN|(?=74ALVC164245\w\w?\w?R))74ALVC164245(?!\d) | Texas Instruments | 16-bit level translating transceiver | logic
supply_b_V|7|3//5.5||recommended operating supply voltage VCCB
output_max_mA|7|//50||absolute maximum continuous output current, either sign
power_dissipation_capacitance_pF|10|/55||Cpd, outputs enabled (B), VCC = 3.3 V
output_high_V|9|2||VOH at VCC = 3 V, IOH = -24 mA
output_low_V|9|//0.55||VOL at VCC = 3 V, IOL = 24 mA
propagation_delay_ns|10|1//5.8||tpd, A to B, VCCA = 3.3 V, VCCB = 5 V, CL = 50 pF|~
quiescent_uA|9|//40||ICC, static, VI = VCCA/VCCB or GND, IO = 0, VCCA = 3.6 V, VCCB = 5.5 V|^
input_capacitance_pF|9|/6.5||Ci of the control inputs, VCCA = 3.3 V, VCCB = 5 V|^
supply_V|8|2.3//3.6||recommended operating supply voltage VCCA; VCCB is 3 to 5.5 V

@ ti/sn74auc1g07 | SN74AUC1G07 | (SN)?74AUC1G07(?![0-9]) | Texas Instruments | single buffer, open drain | logic
supply_V|4|0.8//2.7||recommended operating supply voltage
supply_abs_max_V|4|//3.6||absolute maximum supply voltage
output_max_mA|4|//20||absolute maximum continuous output current, either sign
quiescent_uA|5|//10||ICC, static, VI = VCC or GND, IO = 0, VCC = 0.8 to 2.7 V
input_capacitance_pF|5|/3||Ci, VI = VCC or GND, VCC = 2.5 V
power_dissipation_capacitance_pF|5|/3||Cpd, f = 10 MHz, VCC = 1.8 V
output_low_V|5|//0.45||VOL at VCC = 1.65 V, IOL = 8 mA
propagation_delay_ns|5|0.8/1.9/2.5||tpd, A to Y, VCC = 1.8 V, CL = 30 pF|^
theta_ja_K_W|5|132//252||junction to ambient, by package: DBV 206, DCK 252, YZP 132|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74auc1g66 | SN74AUC1G66 | (SN)?74AUC1G66(?![0-9]) | Texas Instruments | single analog switch | logic
supply_V|3|0.8//2.7||recommended operating supply voltage
supply_abs_max_V|2|//3.6||absolute maximum supply voltage
power_dissipation_capacitance_pF|5|/3||Cpd, f = 10 MHz, VCC = 1.8 V
propagation_delay_ns|4|//0.3||tpd, A or B to B or A, VCC = 1.8 V, CL = 30 pF
quiescent_uA|3|//10||ICC, static, VI = VCC or GND, IO = 0, VCC = 0.8 to 2.7 V|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74auc1g74 | SN74AUC1G74 | (SN)?74AUC1G74(?![0-9]) | Texas Instruments | single D flip-flop with preset and clear | logic
supply_V|3|0.8//2.7||recommended operating supply voltage
supply_abs_max_V|3|//3.6||absolute maximum supply voltage
output_max_mA|3|//20||absolute maximum continuous output current, either sign
quiescent_uA|4|//10||ICC, static, VI = VCC or GND, IO = 0, VCC = 0.8 to 2.7 V
input_capacitance_pF|4|/2.5||Ci, VI = VCC or GND, VCC = 2.5 V
power_dissipation_capacitance_pF|5|/44||Cpd, f = 10 MHz, VCC = 1.8 V
output_high_V|4|1.2||VOH at VCC = 1.65 V, IOH = -8 mA
output_low_V|4|//0.45||VOL at VCC = 1.65 V, IOL = 8 mA
propagation_delay_ns|5|1.4/1.9/2.4||tpd, clock to Q, VCC = 1.8 V, CL = 30 pF
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74auc1g79 | SN74AUC1G79 | (SN)?74AUC1G79(?![0-9]) | Texas Instruments | single D flip-flop | logic
supply_V|4|0.8//2.7||recommended operating supply voltage
supply_abs_max_V|4|//3.6||absolute maximum supply voltage
output_max_mA|4|//20||absolute maximum continuous output current, either sign
quiescent_uA|5|//10||ICC, static, VI = VCC or GND, IO = 0, VCC = 0.8 to 2.7 V
input_capacitance_pF|5|/2.5/||Ci, VI = VCC or GND, VCC = 2.5 V (the sheet prints the unit as uF)|^
power_dissipation_capacitance_pF|6|/18.5||Cpd, f = 10 MHz, VCC = 1.8 V
output_high_V|5|1.2||VOH at VCC = 1.65 V, IOH = -8 mA
output_low_V|5|//0.45||VOL at VCC = 1.65 V, IOL = 8 mA
propagation_delay_ns|6|0.8/1.5/2.4||tpd, CLK to Q, VCC = 1.8 V, CL = 30 pF|^
theta_ja_K_W|5|132//252||junction to ambient, by package: DBV 206, DCK 252, YZP 132|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74auc2g34 | SN74AUC2G34 | (SN)?74AUC2G34(?![0-9]) | Texas Instruments | dual buffer | logic
supply_V|3|0.8//2.7||recommended operating supply voltage
supply_abs_max_V|2|//3.6||absolute maximum supply voltage
output_max_mA|2|//20||absolute maximum continuous output current, either sign
input_capacitance_pF|4|/2||Ci, VI = VCC or GND, VCC = 2.5 V
power_dissipation_capacitance_pF|4|/13||Cpd, f = 10 MHz, VCC = 1.8 V
output_low_V|4|//0.45||VOL at VCC = 1.65 V, IOL = 8 mA
propagation_delay_ns|4|0.7/1.3/2.4||tpd, A to Y, VCC = 1.8 V, CL = 30 pF|^
quiescent_uA|4|//10||ICC, static, VI = VCC or GND, IO = 0, VCC = 0.8 to 2.7 V|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74aup1g04 | SN74AUP1G04 | (SN)?74AUP1G04(?![0-9]) | Texas Instruments | single inverter | logic
supply_V|5|0.8//3.6||recommended operating supply voltage
supply_abs_max_V|4|//4.6||absolute maximum supply voltage
output_max_mA|4|//20||absolute maximum continuous output current, either sign
quiescent_uA|6|//0.5||ICC, static, VCC = 0.8 to 3.6 V, 25 C
output_high_V|6|2.6||VOH at VCC = 3 V, IOH = -4 mA, 25 C
output_low_V|6|//0.44||VOL at VCC = 3 V, IOL = 4 mA, 25 C
propagation_delay_ns|7|3.2/4/5.4||tpd, A to Y, VCC = 3.3 V, CL = 30 pF, 25 C|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74aup1g06 | SN74AUP1G06 | (SN)?74AUP1G06(?![0-9]) | Texas Instruments | single inverter, open drain | logic
supply_V|4|0.8//3.6||recommended operating supply voltage
supply_abs_max_V|4|//4.6||absolute maximum supply voltage
output_max_mA|4|//20||absolute maximum continuous output current, either sign
quiescent_uA|5|//0.5||ICC, static, VI = GND or VCC to 3.6 V, IO = 0, VCC = 0.8 to 3.6 V, 25 C|^
output_low_V|5|//0.44||VOL at VCC = 3 V, IOL = 4 mA, 25 C|^
theta_ja_K_W|5|179.3//504.3||junction to ambient, by package: DBV 230.5, DCK 303.6, DRL 295.1, DRY 342.1, DPW 504.3, DSF 377.1, YFP 179.3|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74aup1g07 | SN74AUP1G07 | (SN)?74AUP1G07(?![0-9]) | Texas Instruments | single buffer, open drain | logic
supply_V|4|0.8//3.6||recommended operating supply voltage
supply_abs_max_V|4|//4.6||absolute maximum supply voltage
output_max_mA|4|//20||absolute maximum continuous output current, either sign
quiescent_uA|5|//0.5||ICC, static, VI = GND or VCC to 3.6 V, IO = 0, VCC = 0.8 to 3.6 V, 25 C
output_low_V|5|//0.44||VOL at VCC = 3 V, IOL = 4 mA, 25 C
propagation_delay_ns|6|3.9/6.3/9.7||tpd, A to Y, VCC = 3.3 V, CL = 30 pF, 25 C|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74aup1g125 | SN74AUP1G125 | (SN)?74AUP1G125(?![0-9]) | Texas Instruments | single buffer, 3-state, enable low | logic
supply_V|5|0.8//3.6||recommended operating supply voltage
supply_abs_max_V|4|//4.6||absolute maximum supply voltage
output_max_mA|4|//20||absolute maximum continuous output current, either sign
quiescent_uA|6|//0.5||ICC, static, VCC = 0.8 to 3.6 V
output_high_V|6|2.6||VOH at VCC = 3 V, IOH = -4 mA
output_low_V|6|//0.44||VOL at VCC = 3 V, IOL = 4 mA
theta_ja_K_W|5|125.4//504.3||junction to ambient, by package: DCK 303.6, DBV 230.5, DRL 295.1, DRY 342.1, DSF 377.1, YFP 125.4, YZP 146.2, DPW 504.3|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74aup1g74 | SN74AUP1G74 | (SN|(?=74AUP1G74[DY]\w\w))74AUP1G74(?!\d) | Texas Instruments | single D flip-flop with preset and clear | logic
supply_V|4|0.8//3.6||recommended operating supply voltage
supply_abs_max_V|4|//4.6||absolute maximum supply voltage
output_max_mA|4|//20||absolute maximum continuous output current, either sign
quiescent_uA|5|//0.5||ICC, static, VCC = 0.8 to 3.6 V
output_high_V|5|2.6||VOH at VCC = 3 V, IOH = -4 mA
output_low_V|5|//0.44||VOL at VCC = 3 V, IOL = 4 mA
theta_ja_K_W|5|102//261||junction to ambient, by package: DCU 227, DQE 261, RSE 253, YFP 102|~

@ ti/sn74aup1g80 | SN74AUP1G80 | (SN)?74AUP1G80(?![0-9]) | Texas Instruments | single D flip-flop, inverted output | logic
supply_V|4|0.8//3.6||recommended operating supply voltage
supply_abs_max_V|4|//4.6||absolute maximum supply voltage
output_max_mA|4|//20||absolute maximum continuous output current, either sign
quiescent_uA|6|//0.5||ICC, static, VI = GND or VCC to 3.6 V, IO = 0, VCC = 0.8 to 3.6 V
output_high_V|6|2.6||VOH at VCC = 3 V, IOH = -4 mA
output_low_V|6|//0.44||VOL at VCC = 3 V, IOL = 4 mA
theta_ja_K_W|5|125.4//489.2||junction to ambient, by package: DBV 267.2, DCK 284.1, DRY 341.1, DSF 377.1, YFP 125.4, YZP 146.2, DPW 489.2|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74aup2g08 | SN74AUP2G08 | (SN)?74AUP2G08(?![0-9]) | Texas Instruments | dual 2-input AND gate | logic
supply_V|5|0.8//3.6||recommended operating supply voltage
supply_abs_max_V|4|//4.6||absolute maximum supply voltage
output_max_mA|4|//20||absolute maximum continuous output current, either sign
quiescent_uA|6|//0.5||ICC, static, VCC = 0.8 to 3.6 V, 25 C
output_high_V|6|2.6||VOH at VCC = 3 V, IOH = -4 mA, 25 C
output_low_V|6|//0.44||VOL at VCC = 3 V, IOL = 4 mA, 25 C
propagation_delay_ns|8|1.5/4.5/7||tpd, A or B to Y, VCC = 3.3 V, CL = 30 pF, 25 C|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74aup2g126 | SN74AUP2G126 | (SN)?74AUP2G126(?![0-9]) | Texas Instruments | dual buffer, 3-state, enable high | logic
supply_V|4|0.8//3.6||recommended operating supply voltage
supply_abs_max_V|3|//4.6||absolute maximum supply voltage
output_max_mA|3|//20||absolute maximum continuous output current, either sign
quiescent_uA|5|//0.5||ICC, static, VCC = 0.8 to 3.6 V, 25 C
output_high_V|5|2.6||VOH at VCC = 3 V, IOH = -4 mA, 25 C
output_low_V|5|//0.44||VOL at VCC = 3 V, IOL = 4 mA, 25 C
propagation_delay_ns|7|1.4/4.8/7.9||tpd, input to output, VCC = 3.3 V, CL = 30 pF, 25 C
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74aup2g14 | SN74AUP2G14 | (SN)?74AUP2G14(?![0-9]) | Texas Instruments | dual Schmitt-trigger inverter | logic
supply_V|5|0.8//3.6||recommended operating supply voltage
supply_abs_max_V|4|//4.6||absolute maximum supply voltage
output_max_mA|4|//20||absolute maximum continuous output current, either sign
quiescent_uA|6|//0.5||ICC, static, VCC = 0.8 to 3.6 V, 25 C
output_high_V|6|2.6||VOH at VCC = 3 V, IOH = -4 mA, 25 C
output_low_V|6|//0.44||VOL at VCC = 3 V, IOL = 4 mA, 25 C
propagation_delay_ns|8|1.5/4.7/6.2||tpd, input to output, VCC = 3.3 V, CL = 30 pF, 25 C
theta_ja_K_W|5|132//300||junction to ambient, by package: DRY 234, DSF 300, YFP 132, DCK 252|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74aup2g34 | SN74AUP2G34 | (SN)?74AUP2G34(?![0-9]) | Texas Instruments | dual buffer | logic
supply_V|3|0.8//3.6||recommended operating supply voltage
supply_abs_max_V|2|//4.6||absolute maximum supply voltage
output_max_mA|2|//20||absolute maximum continuous output current, either sign
quiescent_uA|4|//0.5||ICC, static, VI = GND or VCC to 3.6 V, IO = 0, VCC = 0.8 to 3.6 V, 25 C
output_high_V|4|2.6||VOH at VCC = 3 V, IOH = -4 mA, 25 C
output_low_V|4|//0.44||VOL at VCC = 3 V, IOL = 4 mA, 25 C
propagation_delay_ns|5|1.5/4.7/6.2||tpd, input to output, VCC = 3.3 V, CL = 30 pF, 25 C
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74avc1t45 | SN74AVC1T45 | (SN)?74AVC1T45(?![0-9]) | Texas Instruments | single level translating transceiver | logic
supply_V|7|1.2//3.6||recommended operating supply voltage VCCA
supply_b_V|7|1.2//3.6||recommended operating supply voltage VCCB
supply_abs_max_V|6|//4.6||absolute maximum supply voltage
output_high_V|8|2.3||VOH at VCC = 3 V, IOH = -12 mA, -40 to 85 C
output_low_V|8|//0.7||VOL at VCC = 3 V, IOL = 12 mA, -40 to 85 C
quiescent_uA|8|//20||ICCA + ICCB, static, VI = VCCI or GND, IO = 0, VCCA and VCCB = 1.2 to 3.6 V|^
input_capacitance_pF|8|/2.5||Ci of the control input, VI = 3.3 V or GND, VCCA = VCCB = 3.3 V
theta_ja_K_W|8|130//236.2||junction to ambient, by package: DBV 183.4, DCK 211.4, DRL 236.2, YZP 130|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74avc2t245 | SN74AVC2T245 | (SN)?74AVC2T245(?![0-9]) | Texas Instruments | 2-bit level translating transceiver | logic
supply_abs_max_V|4|//4.6||absolute maximum supply voltage
output_max_mA|4|//50||absolute maximum continuous output current, either sign
input_capacitance_pF|6|/3.5||Ci, VI = 3.3 V or GND 3.3 V, VCC = 3.3 V, 25 C
output_high_V|6|2.3||VOH at VCC = 3 V, IOH = -12 mA, -40 to 85 C
output_low_V|6|//0.7||VOL at VCC = 3 V, IOL = 12 mA, -40 to 85 C
supply_V|4|1.2//3.6||recommended operating supply voltage VCCA|^
supply_b_V|4|1.2//3.6||recommended operating supply voltage VCCB|^
quiescent_uA|6|//16||ICCA + ICCB, static, VI = VCCI or GND, IO = 0, VCCA and VCCB = 1.2 to 3.6 V|^
theta_ja_K_W|5|/227.4/||junction to ambient, package RSW 227.4|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74avc2t45 | SN74AVC2T45 | (SN)?74AVC2T45(?![0-9]) | Texas Instruments | dual level translating transceiver | logic
supply_V|5|1.2//3.6||recommended operating supply voltage VCCA
supply_b_V|5|1.2//3.6||recommended operating supply voltage VCCB
supply_abs_max_V|4|//4.6||absolute maximum supply voltage
output_max_mA|4|//50||absolute maximum continuous output current, either sign
input_capacitance_pF|6|/2.5||Ci, VI = 3.3 V or GND 3.3 V, VCC = 3.3 V, 25 C
output_high_V|6|2.3||VOH at VCC = 3 V, IOH = -12 mA, -40 to 85 C
output_low_V|6|//0.7||VOL at VCC = 3 V, IOL = 12 mA, -40 to 85 C
quiescent_uA|6|//20||ICCA + ICCB, static, VI = VCCI or GND, IO = 0, VCCA and VCCB = 1.2 to 3.6 V|~
theta_ja_K_W|6|105.8//246.9||junction to ambient, by package: DCT 183.1, DCU 246.9, DDF 203.2, YZP 105.8|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74avc4t245 | SN74AVC4T245 | (SN)?74AVC4T245(?![0-9]) | Texas Instruments | 4-bit level translating transceiver | logic
supply_V|7|1.2//3.6||recommended operating supply voltage VCCA
supply_b_V|7|1.2//3.6||recommended operating supply voltage VCCB
supply_abs_max_V|6|//4.6||absolute maximum supply voltage
output_max_mA|6|//50||absolute maximum continuous output current, either sign
output_high_V|9|2.3||VOH at VCC = 3 V, IOH = -12 mA, -40 to 85 C
output_low_V|9|//0.7||VOL at VCC = 3 V, IOL = 12 mA, -40 to 85 C
quiescent_uA|9|//16||ICCA + ICCB, static, VI = VCCI or GND, IO = 0, VCCA and VCCB = 1.2 to 3.6 V|^
input_capacitance_pF|9|/3.5||Ci of the control inputs, VI = 3.3 V or GND, VCCA = VCCB = 3.3 V, 25 C
theta_ja_K_W|8|68.8//163.4||junction to ambient, by package: D 85.5, BQB 80.8, DYY 163.4, DGV 126.0, PW 102.8, RGY 68.8, RSV 146.9|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74avc4t774 | SN74AVC4T774 | (SN)?74AVC4T774(?![0-9]) | Texas Instruments | 4-bit level translating transceiver, a direction pin per bit | logic
supply_V|6|1.1//3.6||recommended operating supply voltage VCCA
supply_b_V|6|1.1//3.6||recommended operating supply voltage VCCB
supply_abs_max_V|6|//4.6||absolute maximum supply voltage
output_max_mA|6|//50||absolute maximum continuous output current, either sign
output_high_V|8|2.3||VOH at VCC = 3 V, IOH = -12 mA, -40 to 85 C
output_low_V|8|//0.7||VOL at VCC = 3 V, IOL = 12 mA, -40 to 85 C
quiescent_uA|8|//16||ICCA + ICCB, static, VI = VCCI or GND, IO = 0, VCCA and VCCB = 1.1 to 3.6 V|^
input_capacitance_pF|8|/2.5||Ci of the control inputs, VI = 3.3 V or GND, VCCA = VCCB = 3.3 V, 25 C
theta_ja_K_W|7|68.8//163.4||junction to ambient, by package: RGY 68.8, RSV 139.2, DYY 163.4, BQB 79.1, PW 102.8|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74avc8t245 | SN74AVC8T245 | (SN)?74AVC8T245(?![0-9]) | Texas Instruments | 8-bit level translating transceiver | logic
supply_V|5|1.2//3.6||recommended operating supply voltage VCCA
supply_b_V|5|1.2//3.6||recommended operating supply voltage VCCB
supply_abs_max_V|4|//4.6||absolute maximum supply voltage
input_capacitance_pF|6|/3.5||Ci, VI = 3.3 V or GND 3.3 V, VCC = 3.3 V, 25 C
output_high_V|6|2.3||VOH at VCC = 3 V, IOH = -12 mA, -40 to 85 C
output_low_V|6|//0.7||VOL at VCC = 3 V, IOL = 12 mA, -40 to 85 C
propagation_delay_ns|10|0.5//2.5||tpd, A to B, VCCA = VCCB = 3.3 V, CL = 15 pF, -40 to 85 C|~
quiescent_uA|6|//25||ICCA + ICCB, static, VI = VCCI or GND, IO = 0, VCCA and VCCB = 1.2 to 3.6 V, -40 to 85 C|~
theta_ja_K_W|6|36.8//116.7||junction to ambient, by package: DGV 116.7, PW 93.1, RHL 36.8|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74avch4t245 | SN74AVCH4T245 | (SN)?74AVCH4T245(?![0-9]) | Texas Instruments | 4-bit level translating transceiver | logic
supply_V|7|1.2//3.6||recommended operating supply voltage VCCA
supply_b_V|7|1.2//3.6||recommended operating supply voltage VCCB
supply_abs_max_V|6|//4.6||absolute maximum supply voltage
output_max_mA|6|//50||absolute maximum continuous output current, either sign
input_capacitance_pF|9|/3.5/4.5||Ci, VI = 3.3 V or GND 3.3 V, VCC = 3.3 V, -40 to 85 C
power_dissipation_capacitance_pF|12|/15/||Cpd of the B port, A to B, outputs enabled, VCCA = VCCB = 3.3 V, 25 C|^
quiescent_uA|9|//16||ICCA + ICCB, static, VI = VCCI or GND, IO = 0, VCCA and VCCB = 1.2 to 3.6 V|~
theta_ja_K_W|8|68.8//146.9||junction to ambient, by package: D 85.5, DGV 126, PW 102.8, RGY 68.8, RSV 146.9|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74axc1t45 | SN74AXC1T45 | (SN)?74AXC1T45(?![0-9]) | Texas Instruments | single level translating transceiver | logic
supply_V|5|0.65//3.6||recommended operating supply voltage VCCA
supply_b_V|5|0.65//3.6||recommended operating supply voltage VCCB
supply_abs_max_V|4|//4.2||absolute maximum supply voltage
input_capacitance_pF|6|/4.4||Ci, VI = 3.3 V or GND 3.3 V, VCC = 3.3 V
output_high_V|6|2.3||VOH at VCC = 3 V, IOH = -12 mA, -40 to 85 C
output_low_V|6|//0.7||VOL at VCC = 3 V, IOL = 12 mA, -40 to 85 C
quiescent_uA|6|//10||ICCA + ICCB, static, VI = VCCI or GND, IO = 0, VCCA and VCCB = 0.65 to 3.6 V, -40 to 85 C|~
theta_ja_K_W|5|202.2//358.0||junction to ambient, by package: DBV 202.2, DCK 235.3, DRL 298.9, DEA 358.0, DTQ 327.8|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74axc4t774 | SN74AXC4T774 | (SN)?74AXC4T774(?![0-9]) | Texas Instruments | 4-bit level translating transceiver, a direction pin per bit | logic
supply_V|5|0.65//3.6||recommended operating supply voltage VCCA
supply_b_V|5|0.65//3.6||recommended operating supply voltage VCCB
supply_abs_max_V|4|//4.2||absolute maximum supply voltage
input_capacitance_pF|6|/4.5||Ci, VI = 3.3 V or GND 3.3 V, VCC = 3.3 V
output_high_V|6|2.3||VOH at VCC = 3 V, IOH = -12 mA, -40 to 85 C
output_low_V|6|//0.7||VOL at VCC = 3 V, IOL = 12 mA, -40 to 85 C
quiescent_uA|6|//21||ICCA + ICCB, static, VI = VCCI or GND, IO = 0, VCCA and VCCB = 0.65 to 3.6 V, -40 to 85 C|~
theta_ja_K_W|5|73.7//130.8||junction to ambient, by package: PW 118.2, RSV 130.8, BQB 73.7|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74axc8t245 | SN74AXC8T245 | (SN)?74AXC8T245(?![0-9]) | Texas Instruments | 8-bit level translating transceiver | logic
supply_V|5|0.65//3.6||recommended operating supply voltage VCCA
supply_b_V|5|0.65//3.6||recommended operating supply voltage VCCB
supply_abs_max_V|4|//4.2||absolute maximum supply voltage
input_capacitance_pF|6|/4.5||Ci, 3.3 V, VCC = 3.3 V
output_high_V|6|2.3||VOH at VCC = 3 V, IOH = -12 mA, -40 to 85 C
output_low_V|6|//0.7||VOL at VCC = 3 V, IOL = 12 mA, -40 to 85 C
quiescent_uA|6|//25||ICCA + ICCB, static, VI = VCCI or GND, IO = 0, VCCA and VCCB = 0.65 to 3.6 V, -40 to 85 C|~
theta_ja_K_W|5|35.0//123.1||junction to ambient, by package: PW 92.0, RHL 35.0, RJW 123.1|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74cbtlv3257 | SN74CBTLV3257 | (SN)?74CBTLV3257(?![0-9]) | Texas Instruments | 4-channel 2:1 low-voltage bus multiplexer | logic
supply_V|6|2.3//3.6||recommended operating supply voltage
supply_abs_max_V|5|//4.6||absolute maximum supply voltage
quiescent_uA|6|//10||ICC, static, VCC = 3.6 V, IO = 0, VI = VCC or GND
input_capacitance_pF|6|/3||Ci, VI = 3 V or 0
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74hc00 | SN74HC00 | (SN)?74HC00(?![0-9]) | Texas Instruments | quad 2-input NAND gate | logic
supply_V|4|2/5/6||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|5|//2||ICC, static, VI = VCC or 0, VCC = 6 V, 25 C
input_capacitance_pF|5|/3/10||Ci, VCC = 2 to 6 V, 25 C
power_dissipation_capacitance_pF|5|/20||Cpd, no load, VCC = 2 to 6 V
output_high_V|5|3.98/4.3||VOH at VCC = 4.5 V, IOH = -4 mA, 25 C
output_low_V|5|/0.17/0.26||VOL at VCC = 4.5 V, IOL = 4 mA, 25 C
transition_time_ns|6|/8/15||tt at VCC = 4.5 V, CL as in the sheet's test circuit, 25 C
propagation_delay_ns|6|/9/18||tpd, A or B to Y, VCC = 4.5 V, CL as in the sheet's test circuit, 25 C
theta_ja_K_W|5|57.5//151.7||junction to ambient, by package: D 133.6, DB 108.3, N 57.5, NS 91.0, PW 151.7|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74hc02 | SN74HC02 | (SN|(?=74HC02\w\w?\w?[RT]))74HC02(?!\d) | Texas Instruments | quad 2-input NOR gate | logic
supply_V|4|2/5/6||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|5|//2||ICC, static, VI = VCC or 0, VCC = 6 V, 25 C
input_capacitance_pF|5|/3/10||Ci, VCC = 2 to 6 V, 25 C
power_dissipation_capacitance_pF|7|/4.5||Cpd, no load, VCC = 2 to 6 V
output_high_V|5|3.98/4.3||VOH at VCC = 4.5 V, IOH = -4 mA, 25 C
output_low_V|5|/0.17/0.26||VOL at VCC = 4.5 V, IOL = 4 mA, 25 C
transition_time_ns|6|/8/15||tt at VCC = 4.5 V, CL as in the sheet's test circuit, 25 C
propagation_delay_ns|6|/9/18||tpd, A or B to Y, VCC = 4.5 V, CL as in the sheet's test circuit, 25 C

@ ti/sn74hc04 | SN74HC04 | (SN|(?=74HC04\w\w?\w?[RT]))74HC04(?!\d) | Texas Instruments | hex inverter | logic
supply_V|4|2/5/6||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|5|//2||ICC, static, VI = VCC or 0, VCC = 6 V, 25 C
input_capacitance_pF|5|/3/10||Ci, VCC = 2 to 6 V, 25 C
power_dissipation_capacitance_pF|7|/20||Cpd, no load, VCC = 2 to 6 V
output_high_V|5|3.98/4.3||VOH at VCC = 4.5 V, IOH = -4 mA, 25 C
output_low_V|5|/0.17/0.26||VOL at VCC = 4.5 V, IOL = 4 mA, 25 C
transition_time_ns|6|/8/15||tt at VCC = 4.5 V, CL = 50 pF, 25 C
propagation_delay_ns|6|/9/19||tpd, A to Y, VCC = 4.5 V, CL = 50 pF, 25 C
theta_ja_K_W|5|60.7//151.7||junction to ambient, by package: D 133.6, DB 114.8, N 60.7, NS 122.6, PW 151.7|~

@ ti/sn74hc05 | SN74HC05 | (SN)?74HC05(?![0-9]) | Texas Instruments | hex inverter, open drain | logic
supply_V|4|2/5/6||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|5|//2||ICC, static, IO = 0, VCC = 6 V, 25 C
input_capacitance_pF|5|/3/10||Ci, 25 C
power_dissipation_capacitance_pF|7|/20||Cpd, no load, VCC = 2 to 6 V
output_low_V|5|/0.17/0.26||VOL at VCC = 4.5 V, IOL = 4 mA, 25 C
transition_time_ns|6|/8/15||tt at VCC = 4.5 V, CL = 50 pF of the test circuit, 25 C
propagation_delay_ns|6|/13/23||tPLH, A to Y, VCC = 4.5 V, CL = 50 pF, 25 C
theta_ja_K_W|5|62.6//151.7||junction to ambient, by package: D 133.6, N 62.6, NS 122.6, PW 151.7|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74hc08 | SN74HC08 | (SN|(?=74HC08\w\w?\w?[RT]))74HC08(?!\d) | Texas Instruments | quad 2-input AND gate | logic
supply_V|4|2/5/6||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|5|//2||ICC, static, IO = 0, VCC = 6 V, 25 C
input_capacitance_pF|5|/3/10||Ci, 25 C
power_dissipation_capacitance_pF|7|/20||Cpd, no load, VCC = 2 to 6 V
output_low_V|5|/0.17/0.26||VOL at VCC = 4.5 V, IOL = 4 mA, 25 C
transition_time_ns|6|/8/15||tt at VCC = 4.5 V, CL = 50 pF, 25 C
propagation_delay_ns|6|/10/20||tpd, A or B to Y, VCC = 4.5 V, CL = 50 pF, 25 C
theta_ja_K_W|5|66.0//151.7||junction to ambient, by package: D 133.6, DB 113.1, N 66.0, NS 122.6, PW 151.7|~

@ ti/sn74hc10 | SN74HC10 | (SN)?74HC10(?![0-9]) | Texas Instruments | triple 3-input NAND gate | logic
supply_V|4|2/5/6||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|5|//2||ICC, static, VI = VCC or 0, VCC = 6 V, 25 C
input_capacitance_pF|5|/3/10||Ci, VCC = 2 to 6 V, 25 C
power_dissipation_capacitance_pF|6|/25||Cpd, no load, VCC = 2 to 6 V
output_high_V|5|3.98/4.3||VOH at VCC = 4.5 V, IOH = -4 mA, 25 C
output_low_V|5|/0.17/0.26||VOL at VCC = 4.5 V, IOL = 4 mA, 25 C
transition_time_ns|6|/6/15||tt at VCC = 4.5 V, CL = 50 pF, 25 C
propagation_delay_ns|6|/10/19||tpd, A, B or C to Y, VCC = 4.5 V, CL = 50 pF, 25 C
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74hc11 | SN74HC11 | (SN)?74HC11(?![0-9]) | Texas Instruments | triple 3-input AND gate | logic
supply_V|4|2/5/6||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|5|//2||ICC, static, IO = 0, VCC = 6 V, 25 C
input_capacitance_pF|5|/3/10||Ci, VCC = 2 to 6 V, 25 C
power_dissipation_capacitance_pF|6|/25||Cpd, no load, VCC = 2 to 6 V
output_high_V|5|3.98/4.3||VOH at VCC = 4.5 V, IOH = -4 mA, 25 C
output_low_V|5|/0.17/0.26||VOL at VCC = 4.5 V, IOL = 4 mA, 25 C
transition_time_ns|6|/7/15||tt at VCC = 4.5 V, CL = 50 pF, 25 C
propagation_delay_ns|6|/10/20||tpd, A, B or C to Y, VCC = 4.5 V, CL = 50 pF, 25 C
theta_ja_K_W|4|65.2//151.7||junction to ambient, by package: D 133.6, N 65.2, NS 122.6, PW 151.7|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74hc125 | SN74HC125 | (SN)?74HC125(?![0-9]) | Texas Instruments | quad buffer, 3-state, enable low | logic
supply_V|4|2/5/6||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//35||absolute maximum continuous output current, either sign
quiescent_uA|5|//8||ICC, static, IO = 0, VCC = 6 V, 25 C
input_capacitance_pF|5|/3/10||Ci, VCC = 2 to 6 V, 25 C
power_dissipation_capacitance_pF|7|/45||Cpd, no load, VCC = 2 to 6 V
output_high_V|5|3.98/4.3||VOH at VCC = 4.5 V, IOH = -6 mA, 25 C
output_low_V|5|/0.17/0.26||VOL at VCC = 4.5 V, IOL = 6 mA, 25 C
transition_time_ns|7|/8/12||tt at VCC = 4.5 V, CL = 50 pF, 25 C
propagation_delay_ns|6|/14/24||tpd, input to output, VCC = 4.5 V, CL = 50 pF, 25 C
theta_ja_K_W|5|63.0//151.7||junction to ambient, by package: D 133.6, DB 108.0, N 63.0, NS 122.6, PW 151.7|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74hc126 | SN74HC126 | (SN)?74HC126(?![0-9]) | Texas Instruments | quad buffer, 3-state, enable high | logic
supply_V|4|2/5/6||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//35||absolute maximum continuous output current, either sign
quiescent_uA|5|//8||ICC, static, IO = 0, VCC = 6 V, 25 C
input_capacitance_pF|5|/3/10||Ci, VCC = 2 to 6 V, 25 C
power_dissipation_capacitance_pF|7|/45||Cpd, no load, VCC = 2 to 6 V
output_high_V|5|3.98/4.3||VOH at VCC = 4.5 V, IOH = -6 mA, 25 C
output_low_V|5|/0.17/0.26||VOL at VCC = 4.5 V, IOL = 6 mA, 25 C
transition_time_ns|6|/8/12||tt at VCC = 4.5 V, CL = 50 pF, 25 C
propagation_delay_ns|6|/14/24||tpd, input to output, VCC = 4.5 V, CL = 50 pF, 25 C
theta_ja_K_W|4|62.5//151.7||junction to ambient, by package: D 133.6, DB 108.0, N 62.5, NS 122.6, PW 151.7|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74hc132 | SN74HC132 | (SN)?74HC132(?![0-9]) | Texas Instruments | quad 2-input NAND gate with Schmitt-trigger inputs | logic
supply_V|4|2/5/6||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|5|//2||ICC, static, VI = VCC or 0, VCC = 6 V, 25 C
input_capacitance_pF|5|/3/10||Ci, VCC = 2 to 6 V, 25 C
power_dissipation_capacitance_pF|5|/20||Cpd, no load, VCC = 2 to 6 V
output_high_V|5|3.98/4.3||VOH at VCC = 4.5 V, IOH = -4 mA, 25 C
output_low_V|5|/0.17/0.26||VOL at VCC = 4.5 V, IOL = 4 mA, 25 C
transition_time_ns|6|/8||tt at VCC = 4.5 V, CL as in the sheet's test circuit, 25 C
propagation_delay_ns|6|/18||tpd, A or B to Y, VCC = 4.5 V, CL as in the sheet's test circuit, 25 C
theta_ja_K_W|4|61.5//151.7||junction to ambient, by package: D 133.6, DB 106.8, N 61.5, NS 122.6, PW 151.7|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74hc138 | SN74HC138 | (SN|(?=74HC138\w\w?\w?[RT]))74HC138(?!\d) | Texas Instruments | 3-to-8 decoder | logic
supply_V|4|2/5/6||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|5|//8||ICC, static, VI = VCC or 0, IO = 0, VCC = 6 V
input_capacitance_pF|5|/3/10||Ci, VCC = 2 to 6 V
output_high_V|5|3.98/4.3||VOH at VCC = 4.5 V, IOH = -4 mA
output_low_V|5|/0.17/0.26||VOL at VCC = 4.5 V, IOL = 4 mA
transition_time_ns|6|/8/15||tt at VCC = 4.5 V, CL = 50 pF
propagation_delay_ns|6|/18/36||tpd, A, B or C to any Y, VCC = 4.5 V, CL = 50 pF, 25 C
theta_ja_K_W|5|54.8//141.6||junction to ambient, by package: D 87.3, DB 104.3, N 54.8, NS 91.1, PW 141.6|~

@ ti/sn74hc139 | SN74HC139 | (SN)?74HC139(?![0-9]) | Texas Instruments | dual 2-to-4 decoder | logic
supply_V|4|2/5/6||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|5|//8||ICC, static, IO = 0, VCC = 6 V, 25 C
input_capacitance_pF|5|/3/10||Ci, VCC = 2 to 6 V, 25 C
power_dissipation_capacitance_pF|5|/25||Cpd, per decoder, no load
theta_ja_K_W|4|64//108||junction to ambient, by package: D 73, DB 82, N 67, NS 64, PW 108|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74hc148 | SN74HC148 | (SN)?74HC148(?![0-9]) | Texas Instruments | 8-to-3 priority encoder | logic
supply_V|4|2/5/6||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|5|//8||ICC, static, VI = VCC or 0, IO = 0, VCC = 6 V, 25 C
input_capacitance_pF|5|/3/10||Ci, VCC = 2 to 6 V, 25 C
power_dissipation_capacitance_pF|6|/35||Cpd, no load
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74hc14 | SN74HC14 | (SN|(?=74HC14\w\w?\w?[RT]))74HC14(?!\d) | Texas Instruments | hex Schmitt-trigger inverter | logic
supply_V|4|2/5/6||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|5|//2||ICC, static, IO = 0, VCC = 6 V, 25 C
input_capacitance_pF|5|/3/10||Ci, VCC = 5 V, 25 C
power_dissipation_capacitance_pF|7|/20||Cpd, no load, VCC = 2 to 6 V
output_high_V|5|3.98/4.3||VOH at VCC = 4.5 V, IOH = -4 mA, 25 C
output_low_V|5|/0.17/0.26||VOL at VCC = 4.5 V, IOL = 4 mA, 25 C
transition_time_ns|6|/8/15||tt at VCC = 4.5 V, CL = 50 pF, 25 C
propagation_delay_ns|6|/12/25||tpd, A to Y, VCC = 4.5 V, CL = 50 pF, 25 C
theta_ja_K_W|4|60.7//151.7||junction to ambient, by package: D 133.6, DB 114.8, N 60.7, NS 122.6, PW 151.7|~

@ ti/sn74hc151 | SN74HC151 | (SN)?74HC151(?![0-9]) | Texas Instruments | 8-to-1 selector | logic
supply_V|4|2/5/6||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//35||absolute maximum continuous output current, either sign
quiescent_uA|5|//8||ICC, static, IO = 0, VCC = 6 V, 25 C
input_capacitance_pF|5|/3/10||Ci, VCC = 2 to 6 V, 25 C
theta_ja_K_W|4|64//108||junction to ambient, by package: D 73, N 67, NS 64, PW 108|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74hc157 | SN74HC157 | (SN)?74HC157(?![0-9]) | Texas Instruments | quad 2-to-1 selector | logic
supply_V|4|2/5/6||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//35||absolute maximum continuous output current, either sign
quiescent_uA|5|//8||ICC, static, VI = VCC or 0, IO = 0, VCC = 6 V, 25 C
input_capacitance_pF|5|/3/10||Ci, VCC = 2 to 6 V, 25 C
power_dissipation_capacitance_pF|6|/40||Cpd, no load
output_high_V|5|3.98/4.3||VOH at VCC = 4.5 V, IOH = -6 mA, 25 C
output_low_V|5|/0.17/0.26||VOL at VCC = 4.5 V, IOL = 6 mA, 25 C
theta_ja_K_W|4|64//108||junction to ambient, by package: D 73, DB 82, N 67, NS 64, PW 108|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74hc161 | SN74HC161 | (SN)?74HC161(?![0-9]) | Texas Instruments | 4-bit binary counter | logic
supply_V|6|2/5/6||recommended operating supply voltage
supply_abs_max_V|6|//7||absolute maximum supply voltage|^
output_max_mA|6|//25||absolute maximum continuous output current, either sign|^
power_dissipation_capacitance_pF|8|/60||Cpd, no load
quiescent_uA|7|//8||ICC, static, VI = VCC or 0, IO = 0, VCC = 6 V, 25 C
input_capacitance_pF|7|/3/10||Ci, VCC = 2 to 6 V, 25 C
output_high_V|7|3.98/4.3||VOH at VCC = 4.5 V, IOH = -4 mA, 25 C
output_low_V|7|/0.17/0.26||VOL at VCC = 4.5 V, IOL = 4 mA, 25 C
propagation_delay_ns|8|/25/41||tpd, CLK to any Q, VCC = 4.5 V, CL = 50 pF, 25 C
transition_time_ns|8|/8/15||tt at VCC = 4.5 V, CL = 50 pF, 25 C
theta_ja_K_W|6|64//108||junction to ambient, by package: D 73, N 67, NS 64, PW 108|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74hc163 | SN74HC163 | (SN)?74HC163(?![0-9]) | Texas Instruments | 4-bit binary counter | logic
supply_V|6|2/5/6||recommended operating supply voltage
supply_abs_max_V|6|//7||absolute maximum supply voltage|^
output_max_mA|6|//25||absolute maximum continuous output current, either sign|^
power_dissipation_capacitance_pF|8|/60||Cpd, no load
quiescent_uA|7|//8||ICC, static, VI = VCC or 0, IO = 0, VCC = 6 V, 25 C
input_capacitance_pF|7|/3/10||Ci, VCC = 2 to 6 V, 25 C
output_high_V|7|3.98/4.3||VOH at VCC = 4.5 V, IOH = -4 mA, 25 C
output_low_V|7|/0.17/0.26||VOL at VCC = 4.5 V, IOL = 4 mA, 25 C
propagation_delay_ns|8|/25/41||tpd, CLK to any Q, VCC = 4.5 V, CL = 50 pF, 25 C
transition_time_ns|8|/8/15||tt at VCC = 4.5 V, CL = 50 pF, 25 C
theta_ja_K_W|6|64//108||junction to ambient, by package: D 73, DB 82, N 67, NS 64, PW 108|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74hc164 | SN74HC164 | (SN)?74HC164(?![0-9]) | Texas Instruments | 8-bit serial-in parallel-out shift register | logic
supply_V|6|2/5/6||recommended operating supply voltage
supply_abs_max_V|6|//7||absolute maximum supply voltage
output_max_mA|6|//25||absolute maximum continuous output current, either sign
quiescent_uA|7|//8||ICC, static, VI = VCC or 0, IO = 0, VCC = 6 V
input_capacitance_pF|7|/3/10||Ci
output_high_V|7|3.98/4.3||VOH at VCC = 4.5 V, IOH = -4 mA
output_low_V|7|/0.17/0.26||VOL at VCC = 4.5 V, IOL = 4 mA
transition_time_ns|10|/8/15||tt at VCC = 4.5 V, CL = 50 pF
propagation_delay_ns|10|/23/35||tpd, CLK to any Q, VCC = 4.5 V, CL = 50 pF, 25 C|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74hc165 | SN74HC165 | (SN|(?=74HC165\w\w?\w?[RT]))74HC165(?!\d) | Texas Instruments | 8-bit parallel-in serial-out shift register | logic
supply_V|4|2/5/6||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|5|//8||ICC, static, VI = VCC or 0, IO = 0, VCC = 6 V
input_capacitance_pF|5|/3/10||Ci, VCC = 2 to 6 V
power_dissipation_capacitance_pF|10|/75||Cpd, no load
output_high_V|5|3.98/4.3||VOH at VCC = 4.5 V, IOH = -4 mA
output_low_V|5|/0.17/0.26||VOL at VCC = 4.5 V, IOL = 4 mA
transition_time_ns|6|/8/15||tt at VCC = 4.5 V, CL = 50 pF
propagation_delay_ns|6|/15/30||tpd, CLK to QH or QH, VCC = 4.5 V, CL = 50 pF, 25 C

@ ti/sn74hc166 | SN74HC166 | (SN|(?=74HC166\w\w?\w?[RT]))74HC166(?!\d) | Texas Instruments | 8-bit parallel-in serial-out shift register | logic
supply_V|4|2/5/6||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|5|//8||ICC, static, VCC = 6 V, 25 C
input_capacitance_pF|5|/3/10||Ci, VCC = 2 to 6 V, 25 C
power_dissipation_capacitance_pF|7|/50||Cpd, no load
theta_ja_K_W|4|64//108||junction to ambient, by package: D 73, DB 82, N 67, NS 64, PW 108|~

@ ti/sn74hc174 | SN74HC174 | (SN)?74HC174(?![0-9]) | Texas Instruments | hex D flip-flop | logic
supply_V|4|2/5/6||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|5|//8||ICC, static, VCC = 6 V, 25 C
input_capacitance_pF|5|/3/10||Ci, VCC = 2 to 6 V, 25 C
power_dissipation_capacitance_pF|6|/27||Cpd, per flip-flop, no load
theta_ja_K_W|4|64//108||junction to ambient, by package: D 73, DB 82, N 67, NS 64, PW 108|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74hc193 | SN74HC193 | (SN)?74HC193(?![0-9]) | Texas Instruments | 4-bit up/down counter | logic
supply_V|5|2/5/6||recommended operating supply voltage
supply_abs_max_V|5|//7||absolute maximum supply voltage|^
output_max_mA|5|//25||absolute maximum continuous output current, either sign|^
power_dissipation_capacitance_pF|7|/50||Cpd, no load
quiescent_uA|6|//8||ICC, static, VI = VCC or GND, IO = 0, VCC = 6 V, 25 C|~
theta_ja_K_W|5|64//108||junction to ambient, by package: D 73, N 67, NS 64, PW 108|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74hc20 | SN74HC20 | (SN)?74HC20(?![0-9]) | Texas Instruments | dual 4-input NAND gate | logic
supply_V|4|2/5/6||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|5|//2||ICC, static, VI = VCC or 0, VCC = 6 V, 25 C
input_capacitance_pF|5|/3/10||Ci, VCC = 2 to 6 V, 25 C
power_dissipation_capacitance_pF|6|/25||Cpd, no load, VCC = 2 to 6 V
output_high_V|5|3.98/4.3||VOH at VCC = 4.5 V, IOH = -4 mA, 25 C
output_low_V|5|/0.17/0.26||VOL at VCC = 4.5 V, IOL = 4 mA, 25 C
transition_time_ns|6|/9/15||tt at VCC = 4.5 V, CL = 50 pF, 25 C
propagation_delay_ns|6|/14/22||tpd, input to output, VCC = 4.5 V, CL = 50 pF, 25 C
theta_ja_K_W|4|67.2//151.7||junction to ambient, by package: N 67.2, D 133.6, PW 151.7, NS 122.6|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74hc240 | SN74HC240 | (SN)?74HC240(?![0-9]) | Texas Instruments | octal inverting buffer, 3-state | logic
supply_V|4|2/5/6||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//35||absolute maximum continuous output current, either sign
quiescent_uA|5|//8||ICC, static, VI = VCC or 0, IO = 0, VCC = 6 V, 25 C
input_capacitance_pF|5|/3/10||Ci, VCC = 2 to 6 V, 25 C
power_dissipation_capacitance_pF|7|/35||Cpd, per buffer/driver no load
output_high_V|5|3.98/4.3||VOH at VCC = 4.5 V, IOH = -6 mA, 25 C
output_low_V|5|/0.17/0.26||VOL at VCC = 4.5 V, IOL = 6 mA, 25 C
transition_time_ns|6|/8/12||tt at VCC = 4.5 V, CL = 50 pF, 25 C
propagation_delay_ns|5|/10/20||tpd, A to Y, VCC = 4.5 V, CL = 50 pF, 25 C
theta_ja_K_W|4|84.6//131.8||junction to ambient, by package: DW 109.1, DB 122.7, DGS 130.6, N 84.6, NS 113.4, PW 131.8|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74hc244 | SN74HC244 | (SN)?74HC244(?![0-9]) | Texas Instruments | octal buffer, 3-state | logic
supply_V|4|2/5/6||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//35||absolute maximum continuous output current, either sign
quiescent_uA|5|//8||ICC, static, VI = VCC or 0, IO = 0, VCC = 6 V
input_capacitance_pF|5|/3/10||Ci, VCC = 2 to 6 V
output_high_V|5|3.98/4.3||VOH at VCC = 4.5 V, IOH = -6 mA
output_low_V|5|/0.17/0.26||VOL at VCC = 4.5 V, IOL = 6 mA
transition_time_ns|7|/8/12||tt at VCC = 4.5 V, CL = 50 pF
propagation_delay_ns|7|/13/23||tpd, input to output, VCC = 4.5 V, CL = 50 pF, 25 C
theta_ja_K_W|5|84.6//131.8||junction to ambient, by package: DW 109.1, DB 122.7, N 84.6, NS 113.4, PW 131.8|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74hc245 | SN74HC245 | (SN|(?=74HC245\w\w?\w?[RT]))74HC245(?!\d) | Texas Instruments | octal bus transceiver, 3-state | logic
supply_V|4|2/5/6||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//35||absolute maximum continuous output current, either sign
quiescent_uA|5|//8||ICC, static, VCC = 6 V, 25 C
input_capacitance_pF|5|/3/10||Ci, DIR or OE, 25 C
power_dissipation_capacitance_pF|7|/40||Cpd, per transceiver, no load
transition_time_ns|6|/8/12||tt at VCC = 4.5 V, CL = 50 pF, 25 C
propagation_delay_ns|6|/15/21||tpd, A or B to B or A, VCC = 4.5 V, CL = 50 pF, 25 C
theta_ja_K_W|5|57.0//99.7||junction to ambient, by package: DB 92.1, DW 77.0, N 57.0, NS 74.1, PW 99.7|~

@ ti/sn74hc273 | SN74HC273 | (SN)?74HC273(?![0-9]) | Texas Instruments | octal D flip-flop with clear | logic
supply_V|4|2/5/6||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|5|//8||ICC, static, VI = VCC or 0, IO = 0, VCC = 6 V
input_capacitance_pF|5|/3/10||Ci, VCC = 2 to 6 V
power_dissipation_capacitance_pF|9|/35||Cpd, per flip-flop, no load
output_high_V|5|3.98/4.3||VOH at VCC = 4.5 V, IOH = -4 mA
output_low_V|5|/0.17/0.26||VOL at VCC = 4.5 V, IOL = 4 mA
transition_time_ns|8|/8/15||tt at VCC = 4.5 V, CL = 50 pF
propagation_delay_ns|8|/15/32||tpd, CLK to any output, VCC = 4.5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|5|84.6//131.8||junction to ambient, by package: DW 109.1, DB 122.7, N 84.6, NS 113.4, PW 131.8|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74hc32 | SN74HC32 | (SN|(?=74HC32\w\w?\w?[RT]))74HC32(?!\d) | Texas Instruments | quad 2-input OR gate | logic
supply_V|4|2/5/6||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|6|//2||ICC, static, VI = VCC or 0, VCC = 6 V, 25 C
input_capacitance_pF|6|/3/10||Ci, VCC = 2 to 6 V, 25 C
power_dissipation_capacitance_pF|7|/20||Cpd, no load, VCC = 2 to 6 V
output_high_V|5|3.98/4.3||VOH at VCC = 4.5 V, IOH = -4 mA, 25 C
output_low_V|6|/0.17/0.26||VOL at VCC = 4.5 V, IOL = 4 mA, 25 C
transition_time_ns|7|/8/15||tt at VCC = 4.5 V, CL = 50 pF, 25 C
propagation_delay_ns|6|/10/20||tpd, A or B to Y, VCC = 4.5 V, CL = 50 pF, 25 C
theta_ja_K_W|5|67.0//151.7||junction to ambient, by package: D 133.6, DB 111.3, N 67.0, NS 122.6, PW 151.7|~

@ ti/sn74hc373 | SN74HC373 | (SN)?74HC373(?![0-9]) | Texas Instruments | octal D latch, 3-state | logic
supply_V|4|2/5/6||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//35||absolute maximum continuous output current, either sign
quiescent_uA|5|//8||ICC, static, VI = VCC or 0, IO = 0, VCC = 6 V, 25 C
input_capacitance_pF|5|/3/10||Ci, 25 C
power_dissipation_capacitance_pF|6|/100||Cpd, per latch, no load
output_high_V|5|3.98/4.3||VOH at VCC = 4.5 V, IOH = -6 mA, 25 C
output_low_V|5|/0.17/0.26||VOL at VCC = 4.5 V, IOL = 6 mA, 25 C
transition_time_ns|6|/8/12||tt at VCC = 4.5 V, CL = 50 pF, 25 C
propagation_delay_ns|6|/15/30||tpd, D to Q, VCC = 4.5 V, CL = 50 pF, 25 C
theta_ja_K_W|4|84.6//131.8||junction to ambient, by package: DW 109.1, DB 122.7, N 84.6, NS 113.4, PW 131.8|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74hc374 | SN74HC374 | (SN)?74HC374(?![0-9]) | Texas Instruments | octal D flip-flop, 3-state | logic
supply_V|4|2/5/6||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//35||absolute maximum continuous output current, either sign
quiescent_uA|5|//8||ICC, static, VI = VCC or 0, IO = 0, VCC = 6 V, 25 C
input_capacitance_pF|5|/3/10||Ci, VCC = 2 to 6 V, 25 C
power_dissipation_capacitance_pF|6|/100||Cpd, per flip-flop, no load
output_high_V|5|3.98/4.3||VOH at VCC = 4.5 V, IOH = -6 mA, 25 C
output_low_V|5|/0.17/0.26||VOL at VCC = 4.5 V, IOL = 6 mA, 25 C
transition_time_ns|6|/8/12||tt at VCC = 4.5 V, CL = 50 pF, 25 C
propagation_delay_ns|6|/17/36||tpd, CLK to any Q, VCC = 4.5 V, CL = 50 pF, 25 C
theta_ja_K_W|4|84.6//131.8||junction to ambient, by package: DW 109.1, DB 122.7, N 84.6, NS 113.4, PW 131.8|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74hc377 | SN74HC377 | (SN)?74HC377(?![0-9]) | Texas Instruments | octal D flip-flop with enable | logic
supply_V|4|2/5/6||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|5|//8||ICC, static, VI = VCC or 0, IO = 0, VCC = 6 V, 25 C
input_capacitance_pF|5|/3/10||Ci, VCC = 2 to 6 V, 25 C
power_dissipation_capacitance_pF|6|/30||Cpd, per flip-flop, no load
theta_ja_K_W|4|84.6//113.4||junction to ambient, by package: DW 109.1, N 84.6, NS 113.4|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74hc393 | SN74HC393 | (SN)?74HC393(?![0-9]) | Texas Instruments | dual 4-bit binary counter | logic
supply_V|4|2/5/6||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|5|//8||ICC, static, VI = VCC or 0, IO = 0, VCC = 6 V
input_capacitance_pF|5|/3/10||Ci, VCC = 2 to 6 V
power_dissipation_capacitance_pF|6|/40||Cpd, no load
output_high_V|5|3.98/4.3||VOH at VCC = 4.5 V, IOH = -4 mA
output_low_V|5|/0.17/0.26||VOL at VCC = 4.5 V, IOL = 4 mA
transition_time_ns|6|/8/15||tt at VCC = 4.5 V, CL = 50 pF
propagation_delay_ns|6|/15/24||tpd, CLK to QA, VCC = 4.5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|4|76//124.1||junction to ambient, by package: D 86, DB 96, DYY 124.1, N 80, NS 76, PW 113|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74hc4040 | SN74HC4040 | (SN)?74HC4040(?![0-9]) | Texas Instruments | 12-stage binary counter | logic
supply_V|4|2/5/6||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|5|//8||ICC, static, VI = VCC or 0, IO = 0, VCC = 6 V, 25 C
input_capacitance_pF|5|/3/10||Ci, VCC = 2 to 6 V, 25 C
power_dissipation_capacitance_pF|6|/88||Cpd, no load
theta_ja_K_W|4|64//108||junction to ambient, by package: D 73, DB 82, N 67, NS 64, PW 108|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74hc4060 | SN74HC4060 | (SN)?74HC4060(?![0-9]) | Texas Instruments | 14-stage counter with oscillator | logic
supply_V|3|2/5/6||recommended operating supply voltage
supply_abs_max_V|2|//7||absolute maximum supply voltage|^
output_max_mA|2|//25||absolute maximum continuous output current, either sign|^
power_dissipation_capacitance_pF|4|/88||Cpd, no load
quiescent_uA|3|//8||ICC, static, VI = VCC or GND, IO = 0, VCC = 6 V, 25 C|~
theta_ja_K_W|2|64//108||junction to ambient, by package: D 73, DB 82, N 67, NS 64, PW 108|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74hc4066 | SN74HC4066 | (SN)?74HC4066(?![0-9]) | Texas Instruments | quad analog switch | logic
supply_abs_max_V|4|//7||absolute maximum supply voltage
supply_V|4|1/5/6||recommended operating supply voltage; at 2 V and below the switch resistance is very nonlinear|^^
quiescent_uA|5|//20||ICC, static, -40 to 85 C
input_capacitance_pF|5|//10||Ci of the control inputs, VCC = 5 V, -40 to 85 C
power_dissipation_capacitance_pF|6|/45||Cpd per gate, CL = 50 pF, f = 1 MHz
theta_ja_K_W|5|127.8//150.6||junction to ambient, by package: D 127.8, PW 150.6|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74hc540 | SN74HC540 | (SN)?74HC540(?![0-9]) | Texas Instruments | octal inverting buffer, 3-state | logic
supply_V|4|2/5/6||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//35||absolute maximum continuous output current, either sign
quiescent_uA|5|//8||ICC, static, VI = VCC or 0, IO = 0, VCC = 6 V, 25 C
input_capacitance_pF|5|/3/10||Ci, VCC = 2 to 6 V, 25 C
power_dissipation_capacitance_pF|6|/35||Cpd, per buffer/driver no load
output_high_V|5|3.98/4.3||VOH at VCC = 4.5 V, IOH = -6 mA, 25 C
output_low_V|5|/0.17/0.26||VOL at VCC = 4.5 V, IOL = 6 mA, 25 C
transition_time_ns|5|/8/12||tt at VCC = 4.5 V, CL = 50 pF, 25 C
propagation_delay_ns|5|/10/20||tpd, A to Y, VCC = 4.5 V, CL = 50 pF, 25 C
theta_ja_K_W|4|84.6//131.8||junction to ambient, by package: DW 109.1, N 84.6, NS 113.4, PW 131.8|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74hc541 | SN74HC541 | (SN)?74HC541(?![0-9]) | Texas Instruments | octal buffer, 3-state | logic
supply_V|4|2/5/6||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//35||absolute maximum continuous output current, either sign
quiescent_uA|5|//8||ICC, static, VI = VCC or 0, IO = 0, VCC = 6 V
input_capacitance_pF|5|/3/10||Ci, VCC = 2 to 6 V
power_dissipation_capacitance_pF|8|/35||Cpd, per buffer/driver no load
output_high_V|5|3.98/4.3||VOH at VCC = 4.5 V, IOH = -6 mA
transition_time_ns|6|/8/12||tt at VCC = 4.5 V, CL = 50 pF
propagation_delay_ns|6|/12/23||tpd, A to Y, VCC = 4.5 V, CL = 50 pF, 25 C
theta_ja_K_W|5|84.6//131.8||junction to ambient, by package: DB 122.7, DW 109.1, N 84.6, NS 113.4, PW 131.8|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74hc573a | SN74HC573A | (SN)?74HC573A(?![0-9]) | Texas Instruments | octal D latch, 3-state | logic
supply_V|4|2/5/6||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//35||absolute maximum continuous output current, either sign
input_capacitance_pF|5|/3/10||Ci, VCC = 2 to 6 V
power_dissipation_capacitance_pF|6|/50||Cpd, no load, 25 C
propagation_delay_ns|7|/26/35||tpd, D to Q, VCC = 4.5 V, CL = 50 pF, 25 C|~
quiescent_uA|5|//8||ICC, static, VI = VCC or GND, IO = 0, VCC = 6 V, 25 C|~
theta_ja_K_W|5|84.6//131.8||junction to ambient, by package: DW 109.1, DB 122.7, N 84.6, PW 131.8|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74hc574 | SN74HC574 | (SN)?74HC574(?![0-9]) | Texas Instruments | octal D flip-flop, 3-state | logic
supply_V|4|2/5/6||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//35||absolute maximum continuous output current, either sign
quiescent_uA|5|//8||ICC, static, VI = VCC or 0, IO = 0, VCC = 6 V, 25 C
input_capacitance_pF|5|/3/10||Ci, VCC = 2 to 6 V, 25 C
power_dissipation_capacitance_pF|6|/100||Cpd, per flip-flop, no load
output_high_V|5|3.98/4.3||VOH at VCC = 4.5 V, IOH = -6 mA, 25 C
output_low_V|5|/0.17/0.26||VOL at VCC = 4.5 V, IOL = 6 mA, 25 C
transition_time_ns|6|/8/12||tt at VCC = 4.5 V, CL = 50 pF, 25 C
propagation_delay_ns|6|/28/36||tpd, CLK to any Q, VCC = 4.5 V, CL = 50 pF, 25 C
theta_ja_K_W|4|84.6//131.8||junction to ambient, by package: DW 109.1, DB 122.7, N 84.6, NS 113.4, PW 131.8|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74hc595b | SN74HC595B | SN74HC595B(?![0-9]) | Texas Instruments | 8-bit shift register with output register, 3-state | logic
supply_V|4|2/5/6||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//35||absolute maximum continuous output current, either sign
quiescent_uA|5|//8||ICC, static, VI = VCC or 0, IO = 0, VCC = 6 V, 25 C
input_capacitance_pF|5|/3/10||Ci, 25 C
power_dissipation_capacitance_pF|8|/400||Cpd, no load
output_high_V|5|3.98/4.3||VOH at VCC = 4.5 V, IOH = -6 mA, 25 C
output_low_V|5|/0.17/0.26||VOL at VCC = 4.5 V, IOL = 6 mA, 25 C
transition_time_ns|7|/8/12||tt at VCC = 4.5 V, CL = 50 pF, 25 C
propagation_delay_ns|7|/17/30||tpd, RCLK to QA-QH, VCC = 4.5 V, CL = 50 pF, 25 C|~

@ ti/sn74hc595 | SN74HC595 | (SN|(?=74HC595\w\w?\w?[RT]))74HC595(?!\d) | Texas Instruments | 8-bit shift register with output register, 3-state | logic
supply_V|4|2/5/6||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//35||absolute maximum continuous output current, either sign
quiescent_uA|5|//8||ICC, static, VI = VCC or 0, IO = 0, VCC = 6 V, 25 C
input_capacitance_pF|5|/3/10||Ci, 25 C
power_dissipation_capacitance_pF|8|/400||Cpd, no load
output_high_V|5|3.98/4.3||VOH at VCC = 4.5 V, IOH = -6 mA, 25 C
output_low_V|5|/0.17/0.26||VOL at VCC = 4.5 V, IOL = 6 mA, 25 C
transition_time_ns|8|/8/12||tt at VCC = 4.5 V, CL = 50 pF, 25 C
propagation_delay_ns|8|/17/30||tpd, RCLK to QA-QH, VCC = 4.5 V, CL = 50 pF, 25 C|~

@ ti/sn74hc688 | SN74HC688 | (SN)?74HC688(?![0-9]) | Texas Instruments | 8-bit identity comparator | logic
supply_V|4|2/5/6||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|5|//8||ICC, static, VI = VCC or 0, IO = 0, VCC = 6 V, 25 C
input_capacitance_pF|5|/3/10||Ci, VCC = 2 to 6 V, 25 C
power_dissipation_capacitance_pF|5|/40||Cpd, no load
output_high_V|5|3.98/4.3||VOH at VCC = 4.5 V, IOH = -4 mA, 25 C
output_low_V|5|/0.17/0.26||VOL at VCC = 4.5 V, IOL = 4 mA, 25 C
transition_time_ns|5|/8/15||tt at VCC = 4.5 V, CL = 50 pF, 25 C
propagation_delay_ns|5|/30/42||tpd, P or Q to output, VCC = 4.5 V, CL = 50 pF, 25 C
theta_ja_K_W|4|84.6//131.8||junction to ambient, by package: DW 109.1, N 84.6, PW 131.8|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74hc74 | SN74HC74 | (SN|(?=74HC74\w\w?\w?[RT]))74HC74(?!\d) | Texas Instruments | dual D flip-flop with preset and clear | logic
supply_V|4|2/5/6||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|5|//4||ICC, static, IO = 0, VCC = 6 V, 25 C
input_capacitance_pF|5|/3/10||Ci, VCC = 2 to 6 V, 25 C
power_dissipation_capacitance_pF|8|/35||Cpd, no load, VCC = 2 to 6 V
output_high_V|5|3.98/4.3||VOH at VCC = 4.5 V, IOH = -4 mA, 25 C
output_low_V|5|/0.17/0.26||VOL at VCC = 4.5 V, IOL = 4 mA, 25 C
transition_time_ns|7|/8/15||tt at VCC = 4.5 V, CL = 50 pF, 25 C
propagation_delay_ns|7|/20/35||tpd, CLK to Q, VCC = 4.5 V, CL = 50 pF, 25 C|^

@ ti/sn74hc86 | SN74HC86 | (SN|(?=74HC86\w\w?\w?[RT]))74HC86(?!\d) | Texas Instruments | quad 2-input XOR gate | logic
supply_V|4|2/5/6||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|5|//2||ICC, static, IO = 0, VCC = 6 V, 25 C
input_capacitance_pF|5|/3/10||Ci, VCC = 2 to 6 V, 25 C
power_dissipation_capacitance_pF|6|/35||Cpd, no load, VCC = 2 to 6 V
output_high_V|5|3.98/4.3||VOH at VCC = 4.5 V, IOH = -4 mA, 25 C
output_low_V|5|/0.17/0.26||VOL at VCC = 4.5 V, IOL = 4 mA, 25 C
transition_time_ns|6|/8/15||tt at VCC = 4.5 V, CL = 50 pF, 25 C
propagation_delay_ns|6|/12/20||tpd, A or B to Y, VCC = 4.5 V, CL = 50 pF, 25 C
theta_ja_K_W|4|62.8//151.7||junction to ambient, by package: D 133.6, N 62.8, NS 122.6, PW 151.7|~

@ ti/sn74hcs00 | SN74HCS00 | (SN)?74HCS00(?![0-9]) | Texas Instruments | quad 2-input NAND gate | logic
supply_V|4|2/5/6||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//35||absolute maximum continuous output current, either sign
quiescent_uA|5|/0.1/2||ICC, static, VI = VCC or 0, IO = 0, VCC = 6 V
input_capacitance_pF|5|//5||Ci, VCC = 2 to 6 V
power_dissipation_capacitance_pF|5|/10||Cpd, no load, VCC = 2 to 6 V
output_high_V|5|4.0/4.3||VOH at VCC = 4.5 V, IOH = -6 mA
output_low_V|5|/0.18/0.30||VOL at VCC = 4.5 V, IOL = 4 mA
transition_time_ns|6|/5/9||tt at VCC = 4.5 V, CL = 50 pF
propagation_delay_ns|6|/7/13||tpd, A or B to Y, VCC = 4.5 V, CL = 50 pF, typ at 25 C, max over temperature
theta_ja_K_W|5|109.7//236.5||junction to ambient, by package: PW 151.7, D 133.6, BQA 109.7, DYY 236.5|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74hcs02 | SN74HCS02 | (SN)?74HCS02(?![0-9]) | Texas Instruments | quad 2-input NOR gate | logic
supply_V|4|2//6||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//35||absolute maximum continuous output current, either sign
quiescent_uA|5|/0.1/2||ICC, static, VI = VCC or 0, IO = 0, VCC = 6 V
input_capacitance_pF|5|//5||Ci, VCC = 2 to 6 V
power_dissipation_capacitance_pF|5|/10||Cpd, no load, VCC = 2 to 6 V
output_high_V|5|4.0/4.3||VOH at VCC = 4.5 V, IOH = -6 mA
output_low_V|5|/0.18/0.30||VOL at VCC = 4.5 V, IOL = 4 mA
transition_time_ns|5|/4/6.1||tt at VCC = 4.5 V, CL as in the sheet's test circuit
propagation_delay_ns|5|/7/13||tpd, A or B to Y, VCC = 4.5 V, CL as in the sheet's test circuit, typ at 25 C, max over temperature
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74hcs04 | SN74HCS04 | (SN)?74HCS04(?![0-9]) | Texas Instruments | hex inverter | logic
supply_V|4|2/5/6||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//35||absolute maximum continuous output current, either sign
quiescent_uA|5|/0.1/2||ICC, static, VI = VCC or 0, IO = 0, VCC = 6 V
input_capacitance_pF|5|//5||Ci, VCC = 2 to 6 V
output_high_V|5|4.0/4.3||VOH at VCC = 4.5 V, IOH = -6 mA
output_low_V|5|/0.18/0.30||VOL at VCC = 4.5 V, IOL = 4 mA
transition_time_ns|5|/5/8||tt at VCC = 4.5 V, CL as in the sheet's test circuit
propagation_delay_ns|5|/6/17||tpd, A to Y, VCC = 4.5 V, CL as in the sheet's test circuit, typ at 25 C, max over temperature
theta_ja_K_W|4|109.7//151.7||junction to ambient, by package: PW 151.7, D 133.6, BQA 109.7|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74hcs08 | SN74HCS08 | (SN)?74HCS08(?![0-9]) | Texas Instruments | quad 2-input AND gate | logic
supply_V|4|2//6||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//35||absolute maximum continuous output current, either sign
quiescent_uA|5|/0.1/2||ICC, static, VI = VCC or 0, IO = 0, VCC = 6 V
input_capacitance_pF|5|//5||Ci, VCC = 2 to 6 V
output_high_V|5|4.0/4.3||VOH at VCC = 4.5 V, IOH = -6 mA
output_low_V|5|/0.18/0.30||VOL at VCC = 4.5 V, IOL = 4 mA
transition_time_ns|6|/5/8||tt at VCC = 4.5 V, CL as in the sheet's test circuit
propagation_delay_ns|6|/7/13||tpd, A or B to Y, VCC = 4.5 V, CL as in the sheet's test circuit, typ at 25 C, max over temperature
theta_ja_K_W|4|109.7//236.5||junction to ambient, by package: PW 151.7, D 133.6, BQA 109.7, DYY 236.5|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74hcs138 | SN74HCS138 | (SN)?74HCS138(?![0-9]) | Texas Instruments | 3-to-8 decoder | logic
supply_V|4|2/5/6||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//35||absolute maximum continuous output current, either sign
quiescent_uA|5|/0.1/2||ICC, static, VI = VCC or 0, IO = 0, VCC = 6 V
input_capacitance_pF|5|//5||Ci, VCC = 2 to 6 V
power_dissipation_capacitance_pF|6|/40||Cpd, no load, VCC = 2 to 6 V
output_high_V|5|4.0/4.3||VOH at VCC = 4.5 V, IOH = -6 mA
output_low_V|5|/0.18/0.30||VOL at VCC = 4.5 V, IOL = 6 mA
transition_time_ns|6|//5||tt at VCC = 4.5 V, CL = 50 pF, 25 C
propagation_delay_ns|6|/8/12||tpd, A, B or C to any Y, VCC = 4.5 V, CL = 50 pF, 25 C
theta_ja_K_W|5|108.4//186.2||junction to ambient, by package: PW 141.2, D 122.2, BQB 108.4, DYY 186.2|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74hcs14 | SN74HCS14 | (SN)?74HCS14(?![0-9]) | Texas Instruments | hex Schmitt-trigger inverter | logic
supply_V|4|2/5/6||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//35||absolute maximum continuous output current, either sign
quiescent_uA|5|/0.1/2||ICC, static, VI = VCC or 0, IO = 0, VCC = 6 V
input_capacitance_pF|5|//5||Ci, VCC = 2 to 6 V
power_dissipation_capacitance_pF|5|/10||Cpd, no load, VCC = 2 to 6 V
output_high_V|5|4.0/4.3||VOH at VCC = 4.5 V, IOH = -6 mA
output_low_V|5|/0.18/0.30||VOL at VCC = 4.5 V, IOL = 4 mA
transition_time_ns|6|/5/8||tt at VCC = 4.5 V, CL as in the sheet's test circuit
propagation_delay_ns|6|/6/17||tpd, A to Y, VCC = 4.5 V, CL as in the sheet's test circuit, typ at 25 C, max over temperature
theta_ja_K_W|5|109.7//236.5||junction to ambient, by package: PW 151.7, D 133.6, BQA 109.7, DYY 236.5|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74hcs165 | SN74HCS165 | (SN)?74HCS165(?![0-9]) | Texas Instruments | 8-bit parallel-in serial-out shift register | logic
supply_V|4|2/5/6||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//35||absolute maximum continuous output current, either sign
quiescent_uA|6|/0.1/2||ICC, static, VI = VCC or 0, IO = 0, VCC = 6 V
input_capacitance_pF|6|//5||Ci, VCC = 2 to 6 V
power_dissipation_capacitance_pF|8|/20||Cpd, no load, VCC = 2 to 6 V
output_high_V|6|4.0/4.3||VOH at VCC = 4.5 V, IOH = -6 mA
output_low_V|6|/0.18/0.30||VOL at VCC = 4.5 V, IOL = 6 mA
transition_time_ns|8|//5||tt at VCC = 4.5 V, CL = 50 pF, 25 C
propagation_delay_ns|7|//16||tpd, CLK to QH or QH, VCC = 4.5 V, CL = 50 pF, 25 C
theta_ja_K_W|4|108.4//186.2||junction to ambient, by package: PW 141.2, D 122.2, BQB 108.4, DYY 186.2|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74hcs32 | SN74HCS32 | (SN)?74HCS32(?![0-9]) | Texas Instruments | quad 2-input OR gate | logic
supply_V|4|2/5/6||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//35||absolute maximum continuous output current, either sign
quiescent_uA|5|/0.1/2||ICC, static, VI = VCC or 0, IO = 0, VCC = 6 V
input_capacitance_pF|5|//5||Ci, VCC = 2 to 6 V
output_high_V|5|4.0/4.3||VOH at VCC = 4.5 V, IOH = -6 mA
output_low_V|5|/0.18/0.30||VOL at VCC = 4.5 V, IOL = 4 mA
transition_time_ns|6|/5/9||tt at VCC = 4.5 V, CL = 50 pF
propagation_delay_ns|6|/7/13||tpd, A or B to Y, VCC = 4.5 V, CL = 50 pF, typ at 25 C, max over temperature
theta_ja_K_W|5|109.7//236.5||junction to ambient, by package: PW 151.7, D 133.6, BQA 109.7, DYY 236.5|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74hcs595 | SN74HCS595 | (SN)?74HCS595(?![0-9]) | Texas Instruments | 8-bit shift register with output register, 3-state | logic
supply_V|4|2/5/6||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//35||absolute maximum continuous output current, either sign
quiescent_uA|5|/0.1/2||ICC, static, VI = VCC or 0, IO = 0, VCC = 6 V
input_capacitance_pF|5|//5||Ci, VCC = 2 to 6 V
power_dissipation_capacitance_pF|7|/40||Cpd, no load, VCC = 2 to 6 V
output_high_V|5|4.0/4.3||VOH at VCC = 4.5 V, IOH = -6 mA
output_low_V|5|/0.18/0.30||VOL at VCC = 4.5 V, IOL = 6 mA
transition_time_ns|6|//5||tt at VCC = 4.5 V, CL = 50 pF, 25 C
propagation_delay_ns|6|/6/9||tpd, RCLK to QA-QH, VCC = 4.5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|4|108.4//186.2||junction to ambient, by package: PW 141.2, D 122.2, BQB 108.4, DYY 186.2|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74hcs74 | SN74HCS74 | (SN)?74HCS74(?![0-9]) | Texas Instruments | dual D flip-flop with preset and clear | logic
supply_V|4|2/5/6||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//35||absolute maximum continuous output current, either sign
quiescent_uA|5|/0.1/2||ICC, static, VI = VCC or 0, IO = 0, VCC = 6 V
input_capacitance_pF|5|//5||Ci, VCC = 2 to 6 V
power_dissipation_capacitance_pF|5|/10||Cpd, no load, VCC = 2 to 6 V
output_high_V|5|4.0/4.3||VOH at VCC = 4.5 V, IOH = -6 mA
output_low_V|5|/0.18/0.30||VOL at VCC = 4.5 V, IOL = 6 mA
transition_time_ns|6|/5/9||tt at VCC = 4.5 V, CL = 50 pF
propagation_delay_ns|5|/8/19||tpd, CLK to Q, VCC = 4.5 V, CL = 50 pF, typ at 25 C|~
theta_ja_K_W|4|109.7//236.5||junction to ambient, by package: PW 151.7, D 133.6, BQA 109.7, DYY 236.5|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74hcs86 | SN74HCS86 | (SN)?74HCS86(?![0-9]) | Texas Instruments | quad 2-input XOR gate | logic
supply_V|4|2/5/6||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//35||absolute maximum continuous output current, either sign
quiescent_uA|5|/0.1/2||ICC, static, VI = VCC or 0, IO = 0, VCC = 6 V
input_capacitance_pF|5|//5||Ci, VCC = 2 to 6 V
output_high_V|5|4.0/4.3||VOH at VCC = 4.5 V, IOH = -6 mA
output_low_V|5|/0.18/0.30||VOL at VCC = 4.5 V, IOL = 4 mA
transition_time_ns|6|/5/9||tt at VCC = 4.5 V, CL = 50 pF
propagation_delay_ns|6|/7/13||tpd, A or B to Y, VCC = 4.5 V, CL = 50 pF, typ at 25 C, max over temperature
theta_ja_K_W|5|109.7//219.6||junction to ambient, by package: PW 151.7, D 133.6, DYY 219.6, BQA 109.7|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74hct00 | SN74HCT00 | (SN)?74HCT00(?![0-9]) | Texas Instruments | quad 2-input NAND gate | logic
supply_V|4|4.5/5/5.5||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|5|//2||ICC, static, VI = VCC or 0, IO = 0, VCC = 5.5 V, 25 C
input_capacitance_pF|5|/3/10||Ci, 25 C
power_dissipation_capacitance_pF|5|/20||Cpd, no load
output_high_V|5|3.98/4.3||VOH at VCC = 4.5 V, IOH = -4 mA, 25 C
theta_ja_K_W|4|69.5//138.7||junction to ambient, by package: D 138.7, DB 117.9, N 69.5, NS 95.3, PW 122.8|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74hct02 | SN74HCT02 | (SN)?74HCT02(?![0-9]) | Texas Instruments | quad 2-input NOR gate | logic
supply_V|4|4.5/5/5.5||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|5|//2||ICC, static, VI = VCC or 0, IO = 0, VCC = 5.5 V, 25 C
input_capacitance_pF|5|/3/10||Ci, 25 C
power_dissipation_capacitance_pF|5|/20||Cpd, no load
output_high_V|5|3.98/4.3||VOH at VCC = 4.5 V, IOH = -4 mA, 25 C
theta_ja_K_W|4|67//138.7||junction to ambient, by package: D 138.7, N 67, NS 93.3, PW 120.1|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74hct04 | SN74HCT04 | (SN)?74HCT04(?![0-9]) | Texas Instruments | hex inverter | logic
supply_V|4|4.5/5/5.5||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|5|//2||ICC, static, VI = VCC or 0, IO = 0, VCC = 5.5 V, 25 C
input_capacitance_pF|5|/3/10||Ci, 25 C
power_dissipation_capacitance_pF|5|/20||Cpd, no load
output_high_V|5|3.98/4.3||VOH at VCC = 4.5 V, IOH = -4 mA, 25 C
theta_ja_K_W|4|62.7//138.7||junction to ambient, by package: D 138.7, N 62.7, NS 90.9, PW 117.6|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74hct08 | SN74HCT08 | (SN|(?=74HCT08\w\w?\w?[RT]))74HCT08(?!\d) | Texas Instruments | quad 2-input AND gate | logic
supply_V|4|4.5/5/5.5||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|5|//2||ICC, static, VI = VCC or 0, IO = 0, VCC = 5.5 V, 25 C
input_capacitance_pF|5|/3/10||Ci, 25 C
power_dissipation_capacitance_pF|5|/20||Cpd, per gate, no load
output_high_V|5|3.98/4.3||VOH at VCC = 4.5 V, IOH = -4 mA, 25 C
output_low_V|5|/0.17/0.26||VOL at VCC = 4.5 V, IOL = 4 mA, 25 C
theta_ja_K_W|4|103.8//157.6||junction to ambient, by package: D 138.7, DB 114.8, N 103.8, NS 129.3, PW 157.6|~

@ ti/sn74hct125 | SN74HCT125 | (SN)?74HCT125(?![0-9]) | Texas Instruments | quad buffer, 3-state, enable low | logic
supply_V|4|4.5/5/5.5||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//35||absolute maximum continuous output current, either sign
quiescent_uA|5|//8||ICC, static, VI = VCC or 0, IO = 0, VCC = 5.5 V, 25 C
power_dissipation_capacitance_pF|6|/35||Cpd, no load
output_high_V|5|3.98/4.3||VOH at VCC = 4.5 V, IOH = -6 mA, 25 C
theta_ja_K_W|4|75.3//138.7||junction to ambient, by package: D 138.7, N 75.3|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74hct138 | SN74HCT138 | (SN)?74HCT138(?![0-9]) | Texas Instruments | 3-to-8 decoder | logic
supply_V|4|4.5/5/5.5||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|5|//8||ICC, static, VI = VCC or 0, IO = 0, VCC = 5.5 V, 25 C
input_capacitance_pF|5|/3/10||Ci, 25 C
power_dissipation_capacitance_pF|5|/85||Cpd, no load
output_high_V|5|3.98/4.3||VOH at VCC = 4.5 V, IOH = -4 mA, 25 C
output_low_V|5|/0.17/0.26||VOL at VCC = 4.5 V, IOL = 4 mA, 25 C
theta_ja_K_W|4|64//108||junction to ambient, by package: D 73, N 67, NS 64, PW 108|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74hct139 | SN74HCT139 | (SN)?74HCT139(?![0-9]) | Texas Instruments | dual 2-to-4 decoder | logic
supply_V|4|4.5/5/5.5||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|5|//8||ICC, static, IO = 0, VCC = 5.5 V, 25 C
input_capacitance_pF|5|/3/10||Ci, 25 C
power_dissipation_capacitance_pF|5|/25||Cpd, per decoder, no load
transition_time_ns|5|/8/15||tt at VCC = 4.5 V, CL = 50 pF, 25 C
propagation_delay_ns|5|/14/34||tpd, A or B to Y, VCC = 4.5 V, CL = 50 pF, 25 C
theta_ja_K_W|4|67//108||junction to ambient, by package: D 73, DB 82, N 67, PW 108|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74hct14 | SN74HCT14 | (SN)?74HCT14(?![0-9]) | Texas Instruments | hex Schmitt-trigger inverter | logic
supply_V|4|4.5//5.5||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
power_dissipation_capacitance_pF|6|/10||Cpd, no load
quiescent_uA|5|//2||ICC, static, VI = VCC or GND, IO = 0, VCC = 5.5 V, 25 C|^
input_capacitance_pF|5|/3/10||Ci, VI = VCC or GND, VCC = 5 V, 25 C|^
output_high_V|5|3.98/4.3||VOH at VCC = 4.5 V, IOH = -4 mA, 25 C|^
output_low_V|5|/0.17/0.26||VOL at VCC = 4.5 V, IOL = 4 mA, 25 C|^
propagation_delay_ns|6|/20/32||tpd, A to Y, VCC = 4.5 V, CL = 50 pF, 25 C|^
theta_ja_K_W|4|55.3//132.2||junction to ambient, by package: D 90.9, DB 105, DGV 132.2, N 55.3, PW 120.2|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74hct244 | SN74HCT244 | (SN)?74HCT244(?![0-9]) | Texas Instruments | octal buffer, 3-state | logic
supply_V|4|4.5/5/5.5||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//35||absolute maximum continuous output current, either sign
quiescent_uA|6|//8||ICC, static, VI = VCC or 0, IO = 0, VCC = 5.5 V, 25 C
input_capacitance_pF|6|/3/10||Ci, 25 C
power_dissipation_capacitance_pF|7|/40||Cpd, per buffer or driver, no load
output_high_V|6|3.98/4.3||VOH at VCC = 4.5 V, IOH = -6 mA, 25 C
output_low_V|6|/0.17/0.26||VOL at VCC = 4.5 V, IOL = 6 mA, 25 C
propagation_delay_ns|7|/15/28||tpd, input to output, VCC = 4.5 V, CL = 50 pF, 25 C
theta_ja_K_W|5|84.6//131.8||junction to ambient, by package: DW 109.1, DB 122.7, N 84.6, NS 113.4, PW 131.8, DGS 130.6|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74hct245 | SN74HCT245 | (SN|(?=74HCT245\w\w?\w?[RT]))74HCT245(?!\d) | Texas Instruments | octal bus transceiver, 3-state | logic
supply_V|4|4.5/5/5.5||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//35||absolute maximum continuous output current, either sign
power_dissipation_capacitance_pF|7|/40||Cpd, per transceiver, no load
quiescent_uA|5|//8||ICC, static, VI = VCC or 0, IO = 0, VCC = 5.5 V, 25 C|^

@ ti/sn74hct273 | SN74HCT273 | (SN)?74HCT273(?![0-9]) | Texas Instruments | octal D flip-flop with clear | logic
supply_V|4|4.5/5/5.5||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|5|//8||ICC, static, VI = VCC or 0, IO = 0, VCC = 5.5 V, 25 C
input_capacitance_pF|5|/3/10||Ci, 25 C
power_dissipation_capacitance_pF|6|/30||Cpd, no load
output_high_V|5|3.98/4.30||VOH at VCC = 4.5 V, IOH = -4 mA, 25 C
output_low_V|5|/0.17/0.26||VOL at VCC = 4.5 V, IOL = 4 mA, 25 C
transition_time_ns|6|/8/15||tt at VCC = 4.5 V, CL as in the sheet's test circuit, 25 C
propagation_delay_ns|6|/15/34||tpd, CLR to any Q, VCC = 4.5 V, CL as in the sheet's test circuit, 25 C
theta_ja_K_W|4|84.6//131.8||junction to ambient, by package: DW 109.1, DB 122.7, N 84.6, NS 113.4, PW 131.8|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments
# propagation_delay_ns: the switching table names CLR as the input of both delay rows and prints none from CLK.

@ ti/sn74hct32 | SN74HCT32 | (SN)?74HCT32(?![0-9]) | Texas Instruments | quad 2-input OR gate | logic
supply_V|4|4.5/5/5.5||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|5|//2||ICC, static, VI = VCC or 0, IO = 0, VCC = 5.5 V, 25 C
input_capacitance_pF|5|/3/10||Ci, 25 C
power_dissipation_capacitance_pF|5|/20||Cpd, no load
output_high_V|5|3.98/4.3||VOH at VCC = 4.5 V, IOH = -4 mA, 25 C
output_low_V|5|/0.17/0.26||VOL at VCC = 4.5 V, IOL = 4 mA, 25 C
theta_ja_K_W|4|67//159.8||junction to ambient, by package: D 138.7, DB 114.8, N 67, NS 93.3, PW 159.8|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74hct373 | SN74HCT373 | (SN)?74HCT373(?![0-9]) | Texas Instruments | octal D latch, 3-state | logic
supply_V|4|4.5/5/5.5||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
quiescent_uA|5|//8||ICC, static, VI = VCC or 0, IO = 0, VCC = 5.5 V, 25 C
input_capacitance_pF|5|/3/10||Ci, VCC = 4.5 V to 5.5 V, 25 C
power_dissipation_capacitance_pF|6|/50||Cpd, per latch, no load
transition_time_ns|5|/10/12||tt at VCC = 4.5 V, CL = 50 pF, 25 C
propagation_delay_ns|5|/25/35||tpd, D to Q, VCC = 4.5 V, CL = 50 pF, 25 C
theta_ja_K_W|4|84.6//131.8||junction to ambient, by package: DW 109.1, N 84.6, NS 113.4, PW 131.8|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74hct374 | SN74HCT374 | (SN)?74HCT374(?![0-9]) | Texas Instruments | octal D flip-flop, 3-state | logic
supply_V|4|4.5/5/5.5||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//35||absolute maximum continuous output current, either sign
quiescent_uA|5|//8||ICC, static, VI = VCC or 0, IO = 0, VCC = 5.5 V, 25 C
input_capacitance_pF|5|/3/10||Ci, VCC = 4.5 V to 5.5 V, 25 C
power_dissipation_capacitance_pF|6|/85||Cpd, per flip-flop, no load
output_high_V|5|3.98/4.3||VOH at VCC = 4.5 V, IOH = -6 mA, 25 C
output_low_V|5|/0.17/0.26||VOL at VCC = 4.5 V, IOL = 6 mA, 25 C
transition_time_ns|5|/10/12||tt at VCC = 4.5 V, CL = 50 pF, 25 C
propagation_delay_ns|5|/30/36||tpd, CLK to any Q, VCC = 4.5 V, CL = 50 pF, 25 C
theta_ja_K_W|4|58//83||junction to ambient, by package: DW 58, DB 70, N 69, NS 60, PW 83|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74hct540 | SN74HCT540 | (SN)?74HCT540(?![0-9]) | Texas Instruments | octal inverting buffer, 3-state | logic
supply_V|2|4.5/5/5.5||recommended operating supply voltage
supply_abs_max_V|2|//7||absolute maximum supply voltage|^
output_max_mA|2|//35||absolute maximum continuous output current, either sign|^
power_dissipation_capacitance_pF|3|/35||Cpd, per buffer/driver no load
quiescent_uA|3|//8||ICC, static, VI = VCC or GND, IO = 0, VCC = 5.5 V, 25 C|~
theta_ja_K_W|2|58//69||junction to ambient, by package: DW 58, N 69|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74hct541 | SN74HCT541 | (SN)?74HCT541(?![0-9]) | Texas Instruments | octal buffer, 3-state | logic
supply_V|4|4.5/5/5.5||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//35||absolute maximum continuous output current, either sign
quiescent_uA|5|//8||ICC, static, VI = VCC or 0, IO = 0, VCC = 5.5 V, 25 C
input_capacitance_pF|5|/3/10||Ci, VCC = 4.5 V to 5.5 V, 25 C
power_dissipation_capacitance_pF|5|/35||Cpd, per buffer/driver no load
output_high_V|5|3.98/4.3||VOH at VCC = 4.5 V, IOH = -6 mA, 25 C
output_low_V|5|/0.17/0.26||VOL at VCC = 4.5 V, IOL = 6 mA, 25 C
transition_time_ns|5|/8/12||tt at VCC = 4.5 V, CL = 50 pF, 25 C
propagation_delay_ns|5|/13/23||tpd, input to output, VCC = 4.5 V, CL = 50 pF, 25 C
theta_ja_K_W|4|84.6//131.8||junction to ambient, by package: DW 109.1, DB 122.7, N 84.6, NS 113.4, PW 131.8|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74hct573 | SN74HCT573 | (SN)?74HCT573(?![0-9]) | Texas Instruments | octal D latch, 3-state | logic
supply_V|4|4.5/5/5.5||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//35||absolute maximum continuous output current, either sign
quiescent_uA|5|//8||ICC, static, VI = VCC or 0, IO = 0, VCC = 5.5 V, 25 C
input_capacitance_pF|5|/3/10||Ci, 25 C
power_dissipation_capacitance_pF|6|/50||Cpd, per latch, no load
output_high_V|5|3.98/4.3||VOH at VCC = 4.5 V, IOH = -6 mA, 25 C
output_low_V|5|/0.17/0.26||VOL at VCC = 4.5 V, IOL = 6 mA, 25 C
theta_ja_K_W|4|84.6//131.8||junction to ambient, by package: DW 109.1, DB 122.7, N 84.6, NS 113.4, PW 131.8|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74hct574 | SN74HCT574 | (SN)?74HCT574(?![0-9]) | Texas Instruments | octal D flip-flop, 3-state | logic
supply_V|4|4.5/5/5.5||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//35||absolute maximum continuous output current, either sign
quiescent_uA|5|//8||ICC, static, VI = VCC or 0, IO = 0, VCC = 5.5 V, 25 C
input_capacitance_pF|5|/3/10||Ci, VCC = 4.5 V to 5.5 V, 25 C
power_dissipation_capacitance_pF|6|/93||Cpd, per flip-flop, no load
output_high_V|5|3.98/4.3||VOH at VCC = 4.5 V, IOH = -6 mA, 25 C
output_low_V|5|/0.17/0.26||VOL at VCC = 4.5 V, IOL = 6 mA, 25 C
transition_time_ns|5|/10/12||tt at VCC = 4.5 V, CL = 50 pF, 25 C
propagation_delay_ns|5|/30/36||tpd, CLK to any Q, VCC = 4.5 V, CL = 50 pF, 25 C
theta_ja_K_W|4|84.6//131.8||junction to ambient, by package: DGS 130.6, DW 109.1, DB 122.7, N 84.6, NS 113.4, PW 131.8|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74hct74 | SN74HCT74 | (SN)?74HCT74(?![0-9]) | Texas Instruments | dual D flip-flop with preset and clear | logic
supply_V|4|4.5/5/5.5||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
input_capacitance_pF|5|/3/10||Ci, VCC = 4.5 V to 5.5 V, 25 C
power_dissipation_capacitance_pF|6|/35||Cpd, per flip-flop, no load
output_high_V|5|3.98/4.3||VOH at VCC = 4.5 V, IOH = -4 mA, 25 C
output_low_V|5|/0.17/0.26||VOL at VCC = 4.5 V, IOL = 4 mA, 25 C
transition_time_ns|6|/8/15||tt at VCC = 4.5 V, CL = 50 pF, 25 C
propagation_delay_ns|6|/20/28||tpd, CLK to Q, VCC = 4.5 V, CL = 50 pF, 25 C
quiescent_uA|5|//4||ICC, static, VI = VCC or 0, IO = 0, VCC = 5.5 V, 25 C
theta_ja_K_W|4|61.1//138.7||junction to ambient, by package: D 138.7, DB 109.8, N 61.1, NS 88.4, PW 114.7|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74hcu04 | SN74HCU04 | (SN)?74HCU04(?![0-9]) | Texas Instruments | hex unbuffered inverter | logic
supply_V|2|2/5/6||recommended operating supply voltage
supply_abs_max_V|2|//7||absolute maximum supply voltage|^
output_max_mA|2|//25||absolute maximum continuous output current, either sign|^
power_dissipation_capacitance_pF|3|/20||Cpd, per inverter, no load
quiescent_uA|3|//2||ICC, static, VI = VCC or 0, IO = 0, VCC = 6 V, 25 C|^
input_capacitance_pF|3|/3/10||Ci, VCC = 2 to 6 V, 25 C|^
propagation_delay_ns|3|/8/16||tpd, A to Y, VCC = 4.5 V, CL = 50 pF, 25 C|^
theta_ja_K_W|2|76//113||junction to ambient, by package: D 86, DB 96, N 80, NS 76, PW 113|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lv125a | SN74LV125A | (SN)?74LV125A(?![0-9]) | Texas Instruments | quad buffer, 3-state, enable low | logic
supply_V|5|2//5.5||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//35||absolute maximum continuous output current, either sign
quiescent_uA|6|//20||ICC, static, VI = VCC or GND, IO = 0, VCC = 5.5 V, 25 C
output_high_V|6|3.8||VOH at VCC = 4.5 V, IOH = -16 mA, 25 C
output_low_V|6|//0.55||VOL at VCC = 4.5 V, IOL = 16 mA, 25 C
propagation_delay_ns|7|/4.3/7.5||tpd, A to Y, VCC = 5 V, CL = 50 pF, 25 C
theta_ja_K_W|5|55.0//127.6||junction to ambient, by package: D 92.7, DB 105.0, DGV 127.6, N 89.2, NS 89.6, PW 119.8, RGY 55.0|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lv164a | SN74LV164A | (SN)?74LV164A(?![0-9]) | Texas Instruments | 8-bit serial-in parallel-out shift register | logic
supply_V|5|2//5.5||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|6|//20||ICC, static, VI = VCC or GND, IO = 0, VCC = 5.5 V, -40 to 85 C
input_capacitance_pF|6|/2.2||Ci, VI = VCC or GND, VCC = 3.3 V
output_high_V|6|3.8||VOH at VCC = 4.5 V, IOH = -12 mA, -40 to 85 C
output_low_V|6|//0.55||VOL at VCC = 4.5 V, IOL = 12 mA, -40 to 85 C
propagation_delay_ns|8|/6/11||tpd, CLK to Q, VCC = 5 V, CL = 50 pF, 25 C
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lv165a | SN74LV165A | (SN)?74LV165A(?![0-9]) | Texas Instruments | 8-bit parallel-in serial-out shift register | logic
supply_V|5|2//5.5||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//25||absolute maximum continuous output current, either sign
quiescent_uA|6|//20||ICC, static, VI = VCC or GND, IO = 0, VCC = 5.5 V, -40 to 85 C
input_capacitance_pF|6|/1.7||Ci, VI = VCC or GND, VCC = 3.3 V
output_high_V|6|3.8||VOH at VCC = 4.5 V, IOH = -12 mA, -40 to 85 C
output_low_V|6|//0.55||VOL at VCC = 4.5 V, IOL = 12 mA, -40 to 85 C
propagation_delay_ns|8|/7.7/11.9||tpd, CLK to QH, VCC = 5 V, CL = 50 pF, 25 C|~
theta_ja_K_W|5|48.8//125.9||junction to ambient, by package: D 86.2, DB 102.8, NS 89.4, PW 113.3, DGV 125.9, RGY 48.8, BQB 85.9|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lv1t00 | SN74LV1T00 | (SN)?74LV1T00(?![0-9]) | Texas Instruments | single 2-input NAND gate, input levels follow the supply (level translation) | logic
supply_V|6|1.6//5.5||recommended operating supply voltage
supply_abs_max_V|6|//7.0||absolute maximum supply voltage
output_max_mA|6|//25||absolute maximum continuous output current, either sign
input_capacitance_pF|8|/2/10||Ci, VI = VCC or GND, VCC = 3.3 V, 25 C
output_high_V|7|4.1||VOH at VCC = 4.5 V, IOH = -8 mA, 25 C
output_low_V|7|//0.3||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C
quiescent_uA|8|//1||ICC, static, VI = 0 V or VCC, IO = 0, VCC = 5.0 V, 25 C|~
theta_ja_K_W|7|278//289.2||junction to ambient, by package: DBV 278, DCK 289.2|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lv1t02 | SN74LV1T02 | (SN)?74LV1T02(?![0-9]) | Texas Instruments | single 2-input NOR gate, input levels follow the supply (level translation) | logic
supply_V|6|1.6//5.5||recommended operating supply voltage
supply_abs_max_V|6|//7.0||absolute maximum supply voltage
output_max_mA|6|//25||absolute maximum continuous output current, either sign
input_capacitance_pF|8|/2/10||Ci, VI = VCC or GND, VCC = 3.3 V, 25 C
output_high_V|7|4.1||VOH at VCC = 4.5 V, IOH = -8 mA, 25 C
output_low_V|7|//0.3||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C
quiescent_uA|7|//1||ICC, static, VI = 0 V or VCC, IO = 0, VCC = 5.0 V, 25 C|~
theta_ja_K_W|7|278//289.2||junction to ambient, by package: DBV 278, DCK 289.2|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lv1t04 | SN74LV1T04 | (SN)?74LV1T04(?![0-9]) | Texas Instruments | single inverter, input levels follow the supply (level translation) | logic
supply_V|5|1.6//5.5||recommended operating supply voltage
supply_abs_max_V|5|//7.0||absolute maximum supply voltage
output_max_mA|5|//25||absolute maximum continuous output current, either sign
input_capacitance_pF|7|/2/10||Ci, VI = VCC or GND, VCC = 3.3 V, 25 C
output_high_V|6|4.1||VOH at VCC = 4.5 V, IOH = -8 mA, 25 C
output_low_V|6|//0.3||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C
quiescent_uA|6|//1||ICC, static, VI = 0 V or VCC, IO = 0, VCC = 5.0 V, 25 C|~
theta_ja_K_W|6|278//289.2||junction to ambient, by package: DBV 278, DCK 289.2|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lv1t08 | SN74LV1T08 | (SN)?74LV1T08(?![0-9]) | Texas Instruments | single 2-input AND gate, input levels follow the supply (level translation) | logic
supply_V|5|1.6//5.5||recommended operating supply voltage
supply_abs_max_V|5|//7.0||absolute maximum supply voltage
output_max_mA|5|//25||absolute maximum continuous output current, either sign
input_capacitance_pF|7|/2/10||Ci, VI = VCC or GND, VCC = 3.3 V, 25 C
output_high_V|6|4.1||VOH at VCC = 4.5 V, IOH = -8 mA, 25 C
output_low_V|6|//0.3||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C
quiescent_uA|6|//1||ICC, static, VI = 0 V or VCC, IO = 0, VCC = 5.0 V, 25 C|~
theta_ja_K_W|6|278//289.2||junction to ambient, by package: DBV 278, DCK 289.2|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lv1t125 | SN74LV1T125 | (SN)?74LV1T125(?![0-9]) | Texas Instruments | single buffer, 3-state, enable low, input levels follow the supply (level translation) | logic
supply_V|5|1.6//5.5||recommended operating supply voltage
supply_abs_max_V|5|//7.0||absolute maximum supply voltage
output_max_mA|5|//25||absolute maximum continuous output current, either sign
input_capacitance_pF|7|/2/10||Ci, VI = VCC or GND, VCC = 3.3 V, 25 C
output_high_V|6|4.1||VOH at VCC = 4.5 V, IOH = -8 mA, 25 C
output_low_V|6|//0.3||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C
propagation_delay_ns|7|/3.0/6.5||tpd, input to output, VCC = 5 V, CL = 30 pF, 25 C
quiescent_uA|6|//1||ICC, static, VI = 0 V or VCC, IO = 0, VCC = 5.0 V, 25 C|~
theta_ja_K_W|6|278//289.2||junction to ambient, by package: DBV 278, DCK 289.2|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lv1t126 | SN74LV1T126 | (SN)?74LV1T126(?![0-9]) | Texas Instruments | single buffer, 3-state, enable high, input levels follow the supply (level translation) | logic
supply_V|5|1.6//5.5||recommended operating supply voltage
supply_abs_max_V|5|//7.0||absolute maximum supply voltage
output_max_mA|5|//25||absolute maximum continuous output current, either sign
input_capacitance_pF|7|/2/10||Ci, VI = VCC or GND, VCC = 3.3 V, 25 C
output_high_V|6|4.1||VOH at VCC = 4.5 V, IOH = -8 mA, 25 C
output_low_V|6|//0.3||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C
propagation_delay_ns|7|/3.0/6.5||tpd, input to output, VCC = 5 V, CL = 30 pF, 25 C
quiescent_uA|6|//1||ICC, static, VI = 0 V or VCC, IO = 0, VCC = 5.0 V, 25 C|~
theta_ja_K_W|6|278//289.2||junction to ambient, by package: DBV 278, DCK 289.2|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lv1t32 | SN74LV1T32 | (SN)?74LV1T32(?![0-9]) | Texas Instruments | single 2-input OR gate, input levels follow the supply (level translation) | logic
supply_V|6|1.6//5.5||recommended operating supply voltage
supply_abs_max_V|6|//7.0||absolute maximum supply voltage
output_max_mA|6|//25||absolute maximum continuous output current, either sign
input_capacitance_pF|8|/2/10||Ci, VI = VCC or GND, VCC = 3.3 V, 25 C
output_high_V|7|4.1||VOH at VCC = 4.5 V, IOH = -8 mA, 25 C
output_low_V|7|//0.3||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C
quiescent_uA|7|//1||ICC, static, VI = 0 V or VCC, IO = 0, VCC = 5.0 V, 25 C|~
theta_ja_K_W|7|278//289.2||junction to ambient, by package: DBV 278, DCK 289.2|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lv1t34 | SN74LV1T34 | (SN)?74LV1T34(?![0-9]) | Texas Instruments | single buffer, input levels follow the supply (level translation) | logic
supply_V|5|1.6//5.5||recommended operating supply voltage
supply_abs_max_V|5|//7.0||absolute maximum supply voltage
output_max_mA|5|//25||absolute maximum continuous output current, either sign
input_capacitance_pF|7|/2/10||Ci, VI = VCC or GND, VCC = 3.3 V, 25 C
output_high_V|6|4.1||VOH at VCC = 4.5 V, IOH = -8 mA, 25 C
output_low_V|6|//0.3||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C
quiescent_uA|6|//1||ICC, static, VI = 0 V or VCC, IO = 0, VCC = 5.0 V, 25 C|^
power_dissipation_capacitance_pF|7|/14||Cpd, f = 1 and 10 MHz, VCC = 3.3 or 5.5 V, 25 C|^
propagation_delay_ns|7|/3/6.5||tpd, input to Y, VCC = 5.0 V, CL = 30 pF, 25 C|^
theta_ja_K_W|6|278//289.2||junction to ambient, by package: DBV 278, DCK 289.2|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lv1t86 | SN74LV1T86 | (SN)?74LV1T86(?![0-9]) | Texas Instruments | single 2-input XOR gate, input levels follow the supply (level translation) | logic
supply_V|6|1.6//5.5||recommended operating supply voltage
supply_abs_max_V|6|//7.0||absolute maximum supply voltage
output_max_mA|6|//25||absolute maximum continuous output current, either sign
input_capacitance_pF|8|/2/10||Ci, VI = VCC or GND, VCC = 3.3 V, 25 C
output_high_V|7|4.1||VOH at VCC = 4.5 V, IOH = -8 mA, 25 C
output_low_V|7|//0.3||VOL at VCC = 4.5 V, IOL = 8 mA, 25 C
quiescent_uA|7|//1||ICC, static, VI = 0 V or VCC, IO = 0, VCC = 5.0 V, 25 C|~
theta_ja_K_W|7|278//289.2||junction to ambient, by package: DBV 278, DCK 289.2|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lv4051a | SN74LV4051A | (SN)?74LV4051A(?![0-9]) | Texas Instruments | 8-channel analog multiplexer | logic
supply_V|6|1//5.5||recommended operating supply voltage
supply_abs_max_V|4|//7.0||absolute maximum supply voltage
quiescent_uA|7|//20||ICC, static, -40°C to 85°C, VCC = 5.5 V
power_dissipation_capacitance_pF|8|/6||Cpd, 25°C 3.3 V
propagation_delay_ns|9|/0.6/4||tpd, COM or Yn to Yn or COM, VCC = 5 V, CL = 15 pF, 25 C
theta_ja_K_W|5|89.4//199.7||junction to ambient, by package: D 115.2, PW 140.2, RGY 89.4, DYY 199.7|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lv4052a | SN74LV4052A | (SN)?74LV4052A(?![0-9]) | Texas Instruments | dual 4-channel analog multiplexer | logic
supply_V|5|1//5.5||recommended operating supply voltage
supply_abs_max_V|4|//7.0||absolute maximum supply voltage
quiescent_uA|6|//20||ICC, static, -40°C to 85°C, VCC = 5.5 V
power_dissipation_capacitance_pF|7|/6||Cpd, CL = 50 pF, f = 10 MHz 25°C 3.3 V
propagation_delay_ns|8|/0.6/4||tpd, COM or Yn to Yn or COM, VCC = 5 V, CL = 15 pF, 25 C|~
theta_ja_K_W|4|89.4//199.7||junction to ambient, by package: D 115.2, PW 140.2, RGY 89.4, DYY 199.7|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lv4053a | SN74LV4053A | (SN)?74LV4053A(?![0-9]) | Texas Instruments | triple 2-channel analog multiplexer | logic
supply_V|5|1//5.5||recommended operating supply voltage
supply_abs_max_V|4|//7.0||absolute maximum supply voltage
quiescent_uA|6|//20||ICC, static, -40°C to 85°C, VCC = 5.5 V
power_dissipation_capacitance_pF|7|/6||Cpd, 25°C 3.3 V
propagation_delay_ns|8|/0.6/4||tpd, COM or Yn to Yn or COM, VCC = 5 V, CL = 15 pF, 25 C|~
theta_ja_K_W|4|89.4//199.7||junction to ambient, by package: D 115.2, PW 140.2, RGY 89.4, DYY 199.7|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lv4066a | SN74LV4066A | (SN)?74LV4066A(?![0-9]) | Texas Instruments | quad analog switch | logic
supply_V|5|1.65//5.5||recommended operating supply voltage
supply_abs_max_V|4|//7.0||absolute maximum supply voltage
quiescent_uA|6|//20||ICC, static, -40°C to 85°C, VCC = 5.5 V
power_dissipation_capacitance_pF|7|/4.5||Cpd, CL = 50 pF, f = 10 MHz 25°C 3.3 V
propagation_delay_ns|8|/0.6/4||tpd, COM or Yn to Yn or COM, VCC = 5 V, CL = 15 pF, 25 C|~
theta_ja_K_W|4|91.9//150.6||junction to ambient, by package: D 128.8, PW 150.6, RGY 91.9|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lv541a | SN74LV541A | (SN)?74LV541A(?![0-9]) | Texas Instruments | octal buffer, 3-state | logic
supply_V|5|2//5.5||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//35||absolute maximum continuous output current, either sign
quiescent_uA|6|//20||ICC, static, VI = VCC or GND, IO = 0, VCC = 5.5 V, 25 C
input_capacitance_pF|6|/2||Ci, VI = VCC or GND, VCC = 3.3 V, 25 C
output_high_V|6|3.8||VOH at VCC = 4.5 V, IOH = -16 mA, 25 C
output_low_V|6|//0.55||VOL at VCC = 4.5 V, IOL = 16 mA, 25 C
propagation_delay_ns|7|/4.3/7||tpd, A to Y, VCC = 5 V, CL = 50 pF, 25 C
theta_ja_K_W|5|35.1//128.2||junction to ambient, by package: DB 118.2, DGV 116.1, DW 79.8, NS 108.1, PW 128.2, RGY 35.1, RKS 75.2, DGS 125.5|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lv595a | SN74LV595A | (SN)?74LV595A(?![0-9]) | Texas Instruments | 8-bit shift register with output register, 3-state | logic
supply_V|5|2//5.5||recommended operating supply voltage
supply_abs_max_V|4|//7||absolute maximum supply voltage
output_max_mA|4|//35||absolute maximum continuous output current, either sign
quiescent_uA|6|//20||ICC, static, VI = VCC or GND, IO = 0, VCC = 5.5 V, -40 to 85 C
input_capacitance_pF|6|/3.5||Ci, VI = VCC or GND, VCC = 3.3 V
output_high_V|6|3.8||VOH at VCC = 4.5 V, IOH = -16 mA, -40 to 85 C
output_low_V|6|//0.55||VOL at VCC = 4.5 V, IOL = 16 mA, -40 to 85 C
propagation_delay_ns|9|/4.3/7.4||tPLH, RCLK to QA-QH, VCC = 5 V, CL = 15 pF, 25 C
theta_ja_K_W|5|39.5//131.2||junction to ambient, by package: D 80.2, DB 97.8, NS 110.8, PW 131.2, RGY 39.5, BQB 85.9|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lvc00a | SN74LVC00A | (SN)?74LVC00A?(?![0-9]) | Texas Instruments | quad 2-input NAND gate | logic
supply_V|5|1.65//3.6||recommended operating supply voltage
supply_abs_max_V|4|//6.5||absolute maximum supply voltage
output_max_mA|4|//50||absolute maximum continuous output current, either sign
quiescent_uA|6|//1||ICC, static, VCC = 3.6 V, 25 C
input_capacitance_pF|6|/5||Ci, VI = VCC or GND, VCC = 3.3 V, 25 C
output_high_V|6|2.3||VOH at VCC = 3 V, IOH = -24 mA, 25 C
output_low_V|6|//0.55||VOL at VCC = 3 V, IOL = 24 mA, 25 C
propagation_delay_ns|7|1/3.5/4.1||tpd, input to output, VCC = 3.3 V, CL = 50 pF, 25 C
theta_ja_K_W|5|92.1//150.8||junction to ambient, by package: BQA 102.3, D 127.8, DB 140.4, NS 123.8, PW 150.8, RGY 92.1|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lvc06a | SN74LVC06A | (SN)?74LVC06A?(?![0-9]) | Texas Instruments | hex inverter, open drain | logic
supply_V|3|1.65//3.6||recommended operating supply voltage
supply_abs_max_V|2|//6.5||absolute maximum supply voltage
output_max_mA|2|//50||absolute maximum continuous output current, either sign
input_capacitance_pF|4|/5||Ci, VI = VCC or GND, VCC = 3.3 V, -55 to 125 C
output_low_V|4|//0.55||VOL at VCC = 3 V, IOL = 24 mA, -55 to 125 C
propagation_delay_ns|4|1//3.7||tpd, input to output, VCC = 3.3 V, CL = 50 pF, -55 to 125 C
quiescent_uA|4|//1||ICC, static, VI = VCC or GND, IO = 0, VCC = 3.6 V, 25 C|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lvc07a | SN74LVC07A | (SN|(?=74LVC07A\w\w?\w?[RT]))74LVC07A?(?!\d) | Texas Instruments | hex buffer, open drain | logic
supply_V|5|1.65//5.5||recommended operating supply voltage
supply_abs_max_V|5|//6.5||absolute maximum supply voltage
output_max_mA|5|//50||absolute maximum continuous output current, either sign
quiescent_uA|6|//10||ICC, static, VI = VCC or GND, IO = 0, VCC = 3.6 V
input_capacitance_pF|6|/5.0||Ci, VI = VCC or GND, VCC = 3.3 V
power_dissipation_capacitance_pF|7|/2.5||Cpd, f = 10 MHz, VCC = 3.3 V
output_low_V|6|//0.55||VOL at VCC = 3 V, IOL = 24 mA
propagation_delay_ns|6|1//3.6||tpd, input to output, VCC = 3.3 V, CL = 50 pF, -40 to 85 C
theta_ja_K_W|6|80.6//177.4||junction to ambient, by package: D 177.4, DB 135.1, DGV 157.7, NS 120.3, PW 160.3, RGY 80.6|~

@ ti/sn74lvc08a | SN74LVC08A | (SN|(?=74LVC08A\w\w?\w?[RT]))74LVC08A?(?!\d) | Texas Instruments | quad 2-input AND gate | logic
supply_V|6|1.65//3.6||recommended operating supply voltage
supply_abs_max_V|5|//6.5||absolute maximum supply voltage
output_max_mA|5|//50||absolute maximum continuous output current, either sign
quiescent_uA|7|//1||ICC, static, VI = VCC or GND, IO = 0, VCC = 3.6 V, 25 C
input_capacitance_pF|7|/5||Ci, VI = VCC or GND, VCC = 3.3 V, 25 C
output_high_V|7|2.3||VOH at VCC = 3 V, IOH = -24 mA, 25 C
output_low_V|7|//0.55||VOL at VCC = 3 V, IOL = 24 mA, 25 C
propagation_delay_ns|8|1/2.6/3.9||tpd, input to output, VCC = 3.3 V, CL = 50 pF, 25 C
theta_ja_K_W|6|92.1//150.8||junction to ambient, by package: BQA 102.3, D 127.8, DB 140.4, NS 123.8, PW 150.8, RGY 92.1|~

@ ti/sn74lvc112a | SN74LVC112A | (SN)?74LVC112A?(?![0-9]) | Texas Instruments | dual J-K flip-flop | logic
supply_V|5|1.65//3.6||recommended operating supply voltage
supply_abs_max_V|4|//6.5||absolute maximum supply voltage
output_max_mA|4|//50||absolute maximum continuous output current, either sign
quiescent_uA|6|//10||ICC, static, IO = 0, VCC = 3.6 V, 25 C
input_capacitance_pF|6|/4.5||Ci, VI = VCC or GND, VCC = 3.3 V, 25 C
power_dissipation_capacitance_pF|7|/24||Cpd, f = 10 MHz, VCC = 3.3 V
output_high_V|6|2.2||VOH at VCC = 3 V, IOH = -24 mA, 25 C
output_low_V|6|//0.55||VOL at VCC = 3 V, IOL = 24 mA, 25 C
propagation_delay_ns|7|1/3.5/5.9||tpd, CLK to Q, VCC = 3.3 V, CL = 50 pF, -40 to 85 C|~
theta_ja_K_W|5|117.5//141.8||junction to ambient, by package: D 118.1, DB 122.5, DGV 129.0, NS 117.5, PW 141.8|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lvc125a | SN74LVC125A | (SN|(?=74LVC125A\w\w?\w?[RT]))74LVC125A?(?!\d) | Texas Instruments | quad buffer, 3-state, enable low | logic
supply_V|5|1.65//3.6||recommended operating supply voltage
supply_abs_max_V|4|//6.5||absolute maximum supply voltage
output_max_mA|4|//50||absolute maximum continuous output current, either sign
quiescent_uA|6|//1||ICC, static, VI = VCC or GND, IO = 0, VCC = 3.6 V, 25 C
input_capacitance_pF|6|/5||Ci, VI = VCC or GND, VCC = 3.3 V, 25 C
output_high_V|6|2.3||VOH at VCC = 3 V, IOH = -24 mA, 25 C
output_low_V|6|//0.55||VOL at VCC = 3 V, IOL = 24 mA, 25 C
propagation_delay_ns|6|1/2.5/4.6||tpd, input to output, VCC = 3.3 V, CL = 50 pF, 25 C
theta_ja_K_W|5|92.1//150.8||junction to ambient, by package: BQA 102.3, D 127.8, DB 140.4, NS 123.8, PW 150.8, RGY 92.1|~

@ ti/sn74lvc138a | SN74LVC138A | (SN|(?=74LVC138A\w\w?\w?[RT]))74LVC138A?(?!\d) | Texas Instruments | 3-to-8 decoder | logic
supply_V|6|1.65//3.6||recommended operating supply voltage
supply_abs_max_V|5|//6.5||absolute maximum supply voltage
output_max_mA|5|//50||absolute maximum continuous output current, either sign
quiescent_uA|7|//10||ICC, static, VI = VCC or GND, IO = 0, VCC = 3.6 V
input_capacitance_pF|7|/5||Ci, VI = VCC or GND, VCC = 3.3 V
output_low_V|7|//0.55||VOL at VCC = 3 V, IOL = 24 mA
propagation_delay_ns|7|1//6.7||tpd, A, B or C to Y, VCC = 3.3 V, CL = 50 pF|~
theta_ja_K_W|6|79.2//168.9||junction to ambient, by package: D 108.37, PW 136.2, DB 130.97, BQB 84.4, DGV 122.1, RSV 168.9, FK 79.2, J 85.8, W 138|~

@ ti/sn74lvc139a | SN74LVC139A | (SN)?74LVC139A?(?![0-9]) | Texas Instruments | dual 2-to-4 decoder | logic
supply_V|4|1.65//3.6||recommended operating supply voltage
supply_abs_max_V|4|//6.5||absolute maximum supply voltage
output_max_mA|4|//50||absolute maximum continuous output current, either sign
quiescent_uA|5|//10||ICC, static, VI = VCC or GND, IO = 0, VCC = 3.6 V
input_capacitance_pF|5|/5||Ci, VI = VCC or GND, VCC = 3.3 V
power_dissipation_capacitance_pF|6|/30.5||Cpd, f = 10 MHz, VCC = 3.3 V
output_low_V|5|//0.55||VOL at VCC = 3 V, IOL = 24 mA
propagation_delay_ns|5|1//6.2||tpd, A or B to Y, VCC = 3.3 V, CL = 50 pF|~
theta_ja_K_W|5|39//136.2||junction to ambient, by package: D 108.37, PW 136.2, BQB 84.4, DB 82, DGV 120, RGY 39, NS 64|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lvc14a | SN74LVC14A | (SN)?74LVC14A?(?![0-9]) | Texas Instruments | hex Schmitt-trigger inverter | logic
supply_V|6|1.65//3.6||recommended operating supply voltage
supply_abs_max_V|5|//6.5||absolute maximum supply voltage
output_max_mA|5|//50||absolute maximum continuous output current, either sign
quiescent_uA|8|//1||ICC, static, VCC = 3.6 V, 25 C
input_capacitance_pF|8|/5||Ci, VI = VCC or GND, VCC = 3.3 V, 25 C
power_dissipation_capacitance_pF|9|/15||Cpd, f = 10 MHz, VCC = 3.3 V
output_high_V|8|2.3||VOH at VCC = 3 V, IOH = -24 mA, 25 C
output_low_V|8|//0.55||VOL at VCC = 3 V, IOL = 24 mA, 25 C
propagation_delay_ns|9|1/3.2/6.2||tpd, input to output, VCC = 3.3 V, CL = 50 pF, 25 C
theta_ja_K_W|6|93.8//153.5||junction to ambient, by package: D 117.6, DB 131.8, DGV 153.5, NS 115.7, PW 145.9, RGY 93.8|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lvc16244a | SN74LVC16244A | (SN)?74LVC16244A?(?![0-9]) | Texas Instruments | 16-bit buffer, 3-state | logic
supply_V|7|1.65//3.6||recommended operating supply voltage
supply_abs_max_V|6|//6.5||absolute maximum supply voltage
output_max_mA|6|//50||absolute maximum continuous output current, either sign
quiescent_uA|8|//20||ICC, static, VI = VCC or GND, -40 to 85 C
input_capacitance_pF|8|/5.5||Ci, VI = VCC or GND, VCC = 3.3 V
power_dissipation_capacitance_pF|9|/39||Cpd, outputs enabled, VCC = 3.3 V
output_high_V|8|2.2||VOH at VCC = 3 V, IOH = -24 mA, -40 to 85 C
output_low_V|8|//0.55||VOL at VCC = 3 V, IOL = 24 mA, -40 to 85 C
propagation_delay_ns|9|1.1//4.1||tpd, A to Y, VCC = 3.3 V, CL = 50 pF, -40 to 85 C|~
theta_ja_K_W|7|64.3//78.4||junction to ambient, by package: DGG 64.3, DGV 78.4, DL 68.4|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lvc1g00 | SN74LVC1G00 | (SN)?74LVC1G00(?![0-9]) | Texas Instruments | single 2-input NAND gate | logic
supply_V|5|1.65//5.5||recommended operating supply voltage
supply_abs_max_V|4|//6.5||absolute maximum supply voltage
output_max_mA|4|//50||absolute maximum continuous output current, either sign
quiescent_uA|6|//10||ICC, static, VI = 5.5 V or GND, IO = 0, VCC = 1.65 to 5.5 V, -40 to 85 C
input_capacitance_pF|6|/4||Ci, VI = VCC or GND, VCC = 3.3 V
power_dissipation_capacitance_pF|7|/23||Cpd, f = 10 MHz, VCC = 3.3 V
output_high_V|6|2.3||VOH at VCC = 3 V, IOH = -24 mA, -40 to 85 C
output_low_V|6|//0.55||VOL at VCC = 3 V, IOL = 24 mA, -40 to 85 C
propagation_delay_ns|6|1//4.7||tpd, A or B to Y, VCC = 3.3 V, CL = 30 or 50 pF, -40 to 85 C
theta_ja_K_W|5|130//439||junction to ambient, by package: DBV 357.1, DCK 371, DRY 439, YZP 130, DPW 340|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lvc1g04 | SN74LVC1G04 | (SN)?74LVC1G04(?![0-9]) | Texas Instruments | single inverter | logic
supply_V|5|1.65//5.5||recommended operating supply voltage
supply_abs_max_V|4|//6.5||absolute maximum supply voltage
output_max_mA|4|//50||absolute maximum continuous output current, either sign
quiescent_uA|6|//10||ICC, static, VI = 5.5 V or GND, IO = 0, VCC = 1.65 to 5.5 V, -40 to 85 C
input_capacitance_pF|6|/3.5||Ci, VI = VCC or GND, VCC = 3.3 V
power_dissipation_capacitance_pF|7|/18||Cpd, f = 10 MHz, VCC = 3.3 V
output_high_V|6|2.3||VOH at VCC = 3 V, IOH = -24 mA, -40 to 85 C
output_low_V|6|//0.55||VOL at VCC = 3 V, IOL = 24 mA, -40 to 85 C
propagation_delay_ns|6|1//4.2||tpd, A to Y, VCC = 3.3 V, CL = 30 or 50 pF, -40 to 85 C
theta_ja_K_W|5|130//439||junction to ambient, by package: DBV 357.1, DCK 371.0, DRL 243, DRY 439, YZP 130, DPW 340|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lvc1g06 | SN74LVC1G06 | (SN)?74LVC1G06(?![0-9]) | Texas Instruments | single inverter, open drain | logic
supply_V|5|1.65//5.5||recommended operating supply voltage
supply_abs_max_V|4|//6.5||absolute maximum supply voltage
output_max_mA|4|//50||absolute maximum continuous output current, either sign
quiescent_uA|6|//10||ICC, static, VI = 5.5 V or GND, IO = 0, VCC = 1.65 to 5.5 V
input_capacitance_pF|6|/4||Ci, VI = VCC or GND, VCC = 3.3 V
output_low_V|6|//0.55||VOL at VCC = 3 V, IOL = 24 mA
propagation_delay_ns|6|1.2//4||tpd, input to output, VCC = 3.3 V, CL = 50 pF, -40 to 85 C
theta_ja_K_W|5|144.4//511||junction to ambient, by package: DBV 357.1, DCK 371.0, DRL 296.2, DRY 369.6, DPW 511, YZV 168.2, YZP 144.4|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lvc1g07 | SN74LVC1G07 | (SN)?74LVC1G07(?![0-9]) | Texas Instruments | single buffer, open drain | logic
supply_V|5|1.65//5.5||recommended operating supply voltage
supply_abs_max_V|4|//6.5||absolute maximum supply voltage
output_max_mA|4|//50||absolute maximum continuous output current, either sign
quiescent_uA|6|//10||ICC, static, VI = 5.5 V or GND, IO = 0, VCC = 1.65 to 5.5 V, -40 to 85 C
input_capacitance_pF|6|/4||Ci, VI = VCC or GND, VCC = 3.3 V
power_dissipation_capacitance_pF|6|/4||Cpd, f = 10 MHz, VCC = 3.3 V
output_low_V|6|//0.55||VOL at VCC = 3 V, IOL = 24 mA, -40 to 85 C
propagation_delay_ns|6|1.5//4.2||tpd, A to Y, VCC = 3.3 V, CL = 50 pF, -40 to 85 C
theta_ja_K_W|5|130//439||junction to ambient, by package: DBV 357.1, DCK 371.0, DRL 243, DRY 439, YZP 130, DPW 340|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lvc1g08 | SN74LVC1G08 | (SN)?74LVC1G08(?![0-9]) | Texas Instruments | single 2-input AND gate | logic
supply_V|5|1.65//5.5||recommended operating supply voltage
supply_abs_max_V|4|//6.5||absolute maximum supply voltage
output_max_mA|4|//50||absolute maximum continuous output current, either sign
quiescent_uA|6|//10||ICC, static, VI = 5.5 V or GND, IO = 0, VCC = 1.65 to 5.5 V, -40 to 85 C
input_capacitance_pF|6|/4||Ci, VI = VCC or GND, VCC = 3.3 V
power_dissipation_capacitance_pF|7|/26||Cpd, f = 10 MHz, VCC = 3.3 V
output_high_V|6|2.3||VOH at VCC = 3 V, IOH = -24 mA, -40 to 85 C
output_low_V|6|//0.55||VOL at VCC = 3 V, IOL = 24 mA, -40 to 85 C
propagation_delay_ns|7|1//4.5||tpd, A or B to Y, VCC = 3.3 V, CL = 30 or 50 pF, -40 to 85 C
theta_ja_K_W|5|130//438.8||junction to ambient, by package: DBV 357.1, DCK 371, DRL 364.1, DRY 438.8, YZP 130, DPW 340|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lvc1g11 | SN74LVC1G11 | (SN)?74LVC1G11(?![0-9]) | Texas Instruments | single 3-input AND gate | logic
supply_V|4|1.65//5.5||recommended operating supply voltage
supply_abs_max_V|4|//6.5||absolute maximum supply voltage
output_max_mA|4|//50||absolute maximum continuous output current, either sign
quiescent_uA|5|//10||ICC, static, VI = 5.5 V or GND, IO = 0, VCC = 1.65 to 5.5 V
input_capacitance_pF|5|/3.5||Ci, VI = VCC or GND, VCC = 3.3 V
output_high_V|5|2.3||VOH at VCC = 3 V, IOH = -24 mA
output_low_V|5|//0.55||VOL at VCC = 3 V, IOL = 24 mA
propagation_delay_ns|6|1.3//4.9||tpd, input to output, VCC = 3.3 V, CL = 30 or 50 pF, -40 to 85 C
theta_ja_K_W|5|105.8//424.6||junction to ambient, by package: DBV 225.5, DCK 254.1, DRY 424.6, DSF 413.7, YZP 105.8|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lvc1g123 | SN74LVC1G123 | (SN)?74LVC1G123(?![0-9]) | Texas Instruments | single retriggerable monostable | logic
supply_V|4|1.65//5.5||recommended operating supply voltage
supply_abs_max_V|4|//6.5||absolute maximum supply voltage
output_max_mA|4|//50||absolute maximum continuous output current, either sign
quiescent_uA|5|//20||ICC, static, Quiescent VI = VCC or GND, IO = 0, VCC = 5.5 V, -40 to 85 C
input_capacitance_pF|6|/3||Ci, VI = VCC or GND, VCC = 3.3 V
output_high_V|5|2.3||VOH at VCC = 3 V, IOH = -24 mA, -40 to 85 C
output_low_V|5|//0.55||VOL at VCC = 3 V, IOL = 24 mA, -40 to 85 C
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lvc1g125 | SN74LVC1G125 | (SN|(?=74LVC1G125[DY]\w\w))74LVC1G125(?!\d) | Texas Instruments | single buffer, 3-state, enable low | logic
supply_V|5|1.65//5.5||recommended operating supply voltage
supply_abs_max_V|4|//6.5||absolute maximum supply voltage
output_max_mA|4|//50||absolute maximum continuous output current, either sign
quiescent_uA|6|//10||ICC, static, VI = 5.5 V or GND, IO = 0, VCC = 1.65 to 5.5 V, -40 to 85 C
input_capacitance_pF|6|/4||Ci, VI = VCC or GND, VCC = 3.3 V|^
power_dissipation_capacitance_pF|7|/19||Cpd, outputs enabled, VCC = 3.3 V
output_high_V|6|2.3||VOH at VCC = 3 V, IOH = -24 mA, -40 to 85 C
output_low_V|6|//0.55||VOL at VCC = 3 V, IOL = 24 mA, -40 to 85 C
propagation_delay_ns|6|1//4.5||tpd, A to Y, VCC = 3.3 V, CL = 30 or 50 pF, -40 to 85 C
theta_ja_K_W|5|130//439||junction to ambient, by package: DBV 357.1, DCK 371, DRL 364.1, DRY 439, YZP 130, DPW 340|~

@ ti/sn74lvc1g126 | SN74LVC1G126 | (SN|(?=74LVC1G126[DY]\w\w))74LVC1G126(?!\d) | Texas Instruments | single buffer, 3-state, enable high | logic
supply_V|5|1.65//5.5||recommended operating supply voltage
supply_abs_max_V|4|//6.5||absolute maximum supply voltage
output_max_mA|4|//50||absolute maximum continuous output current, either sign
quiescent_uA|6|//10||ICC, static, VI = 5.5 V or GND, IO = 0, VCC = 1.65 to 5.5 V, -40 to 85 C
input_capacitance_pF|6|/4||Ci, VI = VCC or GND, VCC = 3.3 V
power_dissipation_capacitance_pF|7|/19||Cpd, outputs enabled, VCC = 3.3 V
output_high_V|6|2.3||VOH at VCC = 3 V, IOH = -24 mA, -40 to 85 C
output_low_V|6|//0.55||VOL at VCC = 3 V, IOL = 24 mA, -40 to 85 C
propagation_delay_ns|6|1//4.5||tpd, A to Y, VCC = 3.3 V, CL = 30 or 50 pF, -40 to 85 C
theta_ja_K_W|5|132//371||junction to ambient, by package: DBV 357.1, DCK 371, DRL 364.1, DRY 234, YZP 132|~

@ ti/sn74lvc1g139 | SN74LVC1G139 | (SN)?74LVC1G139(?![0-9]) | Texas Instruments | 2-to-4 decoder | logic
supply_V|5|1.65//5.5||recommended operating supply voltage
supply_abs_max_V|4|//6.5||absolute maximum supply voltage
output_max_mA|4|//50||absolute maximum continuous output current, either sign
quiescent_uA|6|//10||ICC, static, VI = 5.5 V or GND, IO = 0, VCC = 1.65 to 5.5 V
input_capacitance_pF|6|/4||Ci, VI = VCC or GND, VCC = 3.3 V
output_high_V|6|2.3||VOH at VCC = 3 V, IOH = -24 mA
output_low_V|6|//0.55||VOL at VCC = 3 V, IOL = 24 mA
propagation_delay_ns|6|0.9//4.9||tpd, A or B to Y, VCC = 3.3 V, CL = 15 pF
theta_ja_K_W|5|106//195||junction to ambient, by package: DCT 194, DCU 195, YZP 106|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lvc1g14 | SN74LVC1G14 | (SN)?74LVC1G14(?![0-9]) | Texas Instruments | single Schmitt-trigger inverter | logic
supply_V|6|1.65//5.5||recommended operating supply voltage
supply_abs_max_V|5|//6.5||absolute maximum supply voltage
output_max_mA|5|//50||absolute maximum continuous output current, either sign
quiescent_uA|7|//10||ICC, static, VI = 5.5 V or GND, IO = 0, -40 to 85 C
input_capacitance_pF|7|/4.5||Ci, VI = VCC or GND, VCC = 3.3 V
propagation_delay_ns|8|1.8//5.5||tpd, A to Y, VCC = 3.3 V, CL = 30 or 50 pF, -40 to 85 C|~
theta_ja_K_W|6|146.2//522.9||junction to ambient, by package: DBV 357.1, DCK 371.0, DRL 296.2, DRY 369.6, DPW 522.9, YZV 168.2, YZP 146.2|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lvc1g175 | SN74LVC1G175 | (SN)?74LVC1G175(?![0-9]) | Texas Instruments | single D flip-flop with reset | logic
supply_V|4|1.65//5.5||recommended operating supply voltage
supply_abs_max_V|4|//6.5||absolute maximum supply voltage
output_max_mA|4|//50||absolute maximum continuous output current, either sign
quiescent_uA|5|//10||ICC, static, VI = 5.5 V or GND, IO = 0, VCC = 1.65 to 5.5 V, -40 to 85 C
input_capacitance_pF|5|/3||Ci, VI = VCC or GND, VCC = 3.3 V
power_dissipation_capacitance_pF|7|/19||Cpd, f = 10 MHz, VCC = 3.3 V
output_high_V|5|2.3||VOH at VCC = 3 V, IOH = -24 mA, -40 to 85 C
output_low_V|5|//0.55||VOL at VCC = 3 V, IOL = 24 mA, -40 to 85 C
propagation_delay_ns|6|1.6//5.7||tpd, CLK to Q, VCC = 3.3 V, CL = 30 or 50 pF, -40 to 85 C
theta_ja_K_W|5|123//254.1||junction to ambient, by package: DBV 225.5, DCK 254.1, YZP 123, DRY 234|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lvc1g17 | SN74LVC1G17 | (SN|(?=74LVC1G17[DY]\w\w))74LVC1G17(?!\d) | Texas Instruments | single Schmitt-trigger buffer | logic
supply_V|5|1.65//5.5||recommended operating supply voltage
supply_abs_max_V|4|//6.5||absolute maximum supply voltage
output_max_mA|4|//50||absolute maximum continuous output current, either sign
input_capacitance_pF|6|/4.5||Ci, VI = VCC or GND, VCC = 3.3 V, 25 C
power_dissipation_capacitance_pF|7|/22||Cpd, f = 10 MHz, VCC = 3.3 V
output_high_V|6|2.3||VOH at VCC = 3 V, IOH = -24 mA, -40 to 85 C
output_low_V|6|//0.55||VOL at VCC = 3 V, IOL = 24 mA, -40 to 85 C
propagation_delay_ns|7|1.8//5.5||tpd, A to Y, VCC = 3.3 V, CL = 30 or 50 pF, -40 to 85 C
quiescent_uA|6|//10||ICC, static, VI = 5.5 V or GND, IO = 0, VCC = 1.65 to 5.5 V|^
theta_ja_K_W|5|130//608||junction to ambient, by package: DBV 357.1, DCK 371.0, DRL 350, DRY 608, YZP 130, DPW 340, YZV 181|~

@ ti/sn74lvc1g240 | SN74LVC1G240 | (SN)?74LVC1G240(?![0-9]) | Texas Instruments | single inverting buffer, 3-state | logic
supply_V|5|1.65//5.5||recommended operating supply voltage
supply_abs_max_V|4|//6.5||absolute maximum supply voltage
output_max_mA|4|//50||absolute maximum continuous output current, either sign
quiescent_uA|6|//10||ICC, static, VI = 5.5 V or GND, IO = 0, VCC = 1.65 to 5.5 V, -40 to 85 C
input_capacitance_pF|6|/4||Ci, VI = VCC or GND, VCC = 3.3 V
power_dissipation_capacitance_pF|7|/18||Cpd, outputs enabled, VCC = 3.3 V
output_high_V|6|2.3||VOH at VCC = 3 V, IOH = -24 mA, -40 to 85 C
output_low_V|6|//0.55||VOL at VCC = 3 V, IOL = 24 mA, -40 to 85 C
propagation_delay_ns|6|1.1//4.5||tpd, A to Y, VCC = 3.3 V, CL = 30 or 50 pF, -40 to 85 C
theta_ja_K_W|5|132//371||junction to ambient, by package: DBV 357.1, DCK 371, YZP 132|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lvc1g3157 | SN74LVC1G3157 | (SN)?74LVC1G3157(?![0-9]) | Texas Instruments | single-pole double-throw analog switch | logic
supply_V|6|1.65//5.5||recommended operating supply voltage
supply_abs_max_V|5|//6||absolute maximum supply voltage, packages DBV and DCK; YZP, DSF, DTB, DRY, DRL: 6.5 V|~
quiescent_uA|9|//10||ICC, static, S = VCC or GND, VCC = 5.5 V, -40 to 85 C
input_capacitance_pF|9|/2.7||CI of the control input S, VCC = 5 V
io_off_capacitance_pF|9|/5.2||Cio(off) of Bn, VCC = 5 V, 25 C
io_on_capacitance_pF|9|/17.3||Cio(on), switch on, VCC = 5 V, 25 C|^
propagation_delay_ns|9|//0.8||tpd, A or Bn to Bn or A through the closed switch, VCC = 3.3 V, CL = 50 pF
theta_ja_K_W|6|129.4//324.5||junction to ambient, by package: DBV 258.2, DCK 286.4, DRL 244.1, DRY 284.2, DTB 324.5, YZP 129.4|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lvc1g32 | SN74LVC1G32 | (SN)?74LVC1G32(?![0-9]) | Texas Instruments | single 2-input OR gate | logic
supply_V|6|1.65//5.5||recommended operating supply voltage
supply_abs_max_V|5|//6.5||absolute maximum supply voltage
output_max_mA|5|//50||absolute maximum continuous output current, either sign
quiescent_uA|7|//10||ICC, static, VI = 5.5 V or GND, IO = 0, VCC = 1.65 to 5.5 V, -40 to 85 C
input_capacitance_pF|7|/4||Ci, VI = VCC or GND, VCC = 3.3 V
power_dissipation_capacitance_pF|8|/21||Cpd, f = 10 MHz, VCC = 3.3 V
output_high_V|7|2.3||VOH at VCC = 3 V, IOH = -24 mA, -40 to 85 C
output_low_V|7|//0.55||VOL at VCC = 3 V, IOL = 24 mA, -40 to 85 C
propagation_delay_ns|7|0.9//3.6||tpd, A or B to Y, VCC = 3.3 V, CL = 15 pF, -40 to 85 C
theta_ja_K_W|6|130//439||junction to ambient, by package: DBV 357.1, DCK 371, DRL 364.1, DRY 439, YZP 130, DPW 340|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lvc1g332 | SN74LVC1G332 | (SN)?74LVC1G332(?![0-9]) | Texas Instruments | single 3-input OR gate | logic
supply_V|5|1.65//5.5||recommended operating supply voltage
supply_abs_max_V|4|//6.5||absolute maximum supply voltage
output_max_mA|4|//50||absolute maximum continuous output current, either sign
quiescent_uA|6|//10||ICC, static, VI = 5.5 V or GND, IO = 0, VCC = 1.65 to 5.5 V, -40 to 85 C
input_capacitance_pF|6|/3.5||Ci, VI = VCC or GND, VCC = 3.3 V
power_dissipation_capacitance_pF|7|/20||Cpd, f = 10 MHz, VCC = 3.3 V
output_high_V|6|2.3||VOH at VCC = 3 V, IOH = -24 mA, -40 to 85 C
output_low_V|6|//0.55||VOL at VCC = 3 V, IOL = 24 mA, -40 to 85 C
propagation_delay_ns|7|1.4//4.8||tpd, A, B or C to Y, VCC = 3.3 V, CL = 30 or 50 pF, -40 to 85 C
theta_ja_K_W|5|123//254.1||junction to ambient, by package: DBV 225.5, DCK 254.1, YZP 123|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lvc1g34 | SN74LVC1G34 | (SN)?74LVC1G34(?![0-9]) | Texas Instruments | single buffer | logic
supply_V|5|1.65//5.5||recommended operating supply voltage
supply_abs_max_V|4|//6.5||absolute maximum supply voltage
output_max_mA|4|//50||absolute maximum continuous output current, either sign
quiescent_uA|6|//1||ICC, static, VI = 5.5 V or GND, IO = 0, VCC = 1.65 to 5.5 V, -40 to 85 C
input_capacitance_pF|6|/3.5||Ci, VI = VCC or GND, VCC = 3.3 V
power_dissipation_capacitance_pF|7|/16||Cpd, f = 10 MHz, VCC = 3.3 V
output_high_V|6|2.3||VOH at VCC = 3 V, IOH = -24 mA, -40 to 85 C
output_low_V|6|//0.55||VOL at VCC = 3 V, IOL = 24 mA, -40 to 85 C
propagation_delay_ns|7|1.5//4.1||tpd, A to Y, VCC = 3.3 V, CL = 30 or 50 pF, -40 to 85 C
theta_ja_K_W|5|130//439||junction to ambient, by package: DBV 357.1, DCK 371.0, DRL 243, DRY 439, YZP 130, DPW 340|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lvc1g373 | SN74LVC1G373 | (SN)?74LVC1G373(?![0-9]) | Texas Instruments | single D latch, 3-state | logic
supply_V|5|1.65//5.5||recommended operating supply voltage
supply_abs_max_V|4|//6.5||absolute maximum supply voltage
output_max_mA|4|//50||absolute maximum continuous output current, either sign
quiescent_uA|6|//10||ICC, static, VI = 5.5 V or GND, IO = 0, VCC = 1.65 to 5.5 V
input_capacitance_pF|6|/3.5||Ci, VI = VCC or GND, -40 to 85 C, VCC = 3.3 V
output_low_V|6|//0.4||VOL at VCC = 3 V, IOL = 16 mA
propagation_delay_ns|8|1//5.4||tpd, D to Q, VCC = 3.3 V, CL = 30 or 50 pF, -40 to 85 C
theta_ja_K_W|5|131//254.1||junction to ambient, by package: DBV 225.5, DCK 254.1, YZP 131|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lvc1g58 | SN74LVC1G58 | (SN)?74LVC1G58(?![0-9]) | Texas Instruments | configurable gate | logic
supply_V|4|1.65//5.5||recommended operating supply voltage
supply_abs_max_V|4|//6.5||absolute maximum supply voltage
output_max_mA|4|//50||absolute maximum continuous output current, either sign
quiescent_uA|5|//10||ICC, static, VI = 5.5 V or GND, IO = 0, VCC = 1.65 to 5.5 V, -40 to 85 C
input_capacitance_pF|5|/3.5||Ci, VI = VCC or GND, VCC = 3.3 V
power_dissipation_capacitance_pF|6|/23||Cpd, f = 10 MHz, VCC = 3.3 V
output_high_V|5|2.3||VOH at VCC = 3 V, IOH = -24 mA, -40 to 85 C
output_low_V|5|//0.55||VOL at VCC = 3 V, IOL = 24 mA, -40 to 85 C
propagation_delay_ns|6|1.5//6.3||tpd, any input to Y, VCC = 3.3 V, CL = 50 pF, -40 to 85 C
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lvc1g66 | SN74LVC1G66 | (SN|(?=74LVC1G66[DY]\w\w))74LVC1G66(?!\d) | Texas Instruments | single analog switch | logic
supply_V|6|1.65//5.5||recommended operating supply voltage
supply_abs_max_V|5|//6||absolute maximum supply voltage
power_dissipation_capacitance_pF|10|/9||Cpd, f = 10 MHz, VCC = 3.3 V
quiescent_uA|7|//10||ICC, static, VC = VCC or GND, VCC = 5.5 V|^
input_capacitance_pF|7|/2||Cic of the control input, VCC = 5 V|^
io_off_capacitance_pF|7|/6||Cio(off), switch off, VCC = 5 V|^
switch_on_ohm|7|/7.5/15||ron, VI = VCC or GND, IS = 24 mA, VCC = 3 V|^
theta_ja_K_W|6|132//355||junction to ambient, by package: DBV 262, DCK 313, DRL 142, DRY 355, DSF 348, YZP 132|~
# supply_abs_max_V: 6.0 V holds for the DCK and DBV packages, the sheet prints 6.5 V for the others.

@ ti/sn74lvc1g74 | SN74LVC1G74 | (SN)?74LVC1G74(?![0-9]) | Texas Instruments | single D flip-flop with preset and clear | logic
supply_V|6|1.65//5.5||recommended operating supply voltage
supply_abs_max_V|5|//6.5||absolute maximum supply voltage
output_max_mA|5|//50||absolute maximum continuous output current, either sign
quiescent_uA|7|//10||ICC, static, VI = 5.5 V or GND, IO = 0, VCC = 1.65 to 5.5 V
input_capacitance_pF|7|/5||Ci, VI = VCC or GND, VCC = 3.3 V
power_dissipation_capacitance_pF|8|/37||Cpd, f = 10 MHz, VCC = 3.3 V
output_low_V|7|//0.55||VOL at VCC = 3 V, IOL = 24 mA
propagation_delay_ns|7|2.6//6.2||tpd, clock to Q, VCC = 3.3 V, CL = 50 pF, -40 to 85 C
theta_ja_K_W|6|220//261||junction to ambient, by package: DCT 220, DCU 227, RSE 243, DQE 261|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lvc1g80 | SN74LVC1G80 | (SN)?74LVC1G80(?![0-9]) | Texas Instruments | single D flip-flop, inverted output | logic
supply_V|5|1.65//5.5||recommended operating supply voltage
supply_abs_max_V|4|//6.5||absolute maximum supply voltage
output_max_mA|4|//50||absolute maximum continuous output current, either sign
quiescent_uA|6|//10||ICC, static, VI = 5.5 V or GND, IO = 0, VCC = 1.65 to 5.5 V
input_capacitance_pF|6|/3.5||Ci, VI = VCC or GND, -40 to 85 C, VCC = 3.3 V
output_low_V|6|//0.55||VOL at VCC = 3 V, IOL = 24 mA
propagation_delay_ns|8|2//5.2||tpd, CLK to Q, VCC = 3.3 V, CL = 30 or 50 pF, -40 to 85 C
theta_ja_K_W|5|136.9//371||junction to ambient, by package: DBV 357.1, DCK 371, YZP 136.9|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lvc1g86 | SN74LVC1G86 | (SN)?74LVC1G86(?![0-9]) | Texas Instruments | single 2-input XOR gate | logic
supply_V|4|1.65//5.5||recommended operating supply voltage
supply_abs_max_V|4|//6.5||absolute maximum supply voltage
output_max_mA|4|//50||absolute maximum continuous output current, either sign
quiescent_uA|5|//10||ICC, static, -40°C to 85°C
input_capacitance_pF|5|/6||Ci, VI = VCC or GND, VCC = 3.3 V
power_dissipation_capacitance_pF|6|/22||Cpd, f = 10 MHz, VCC = 3.3 V
output_low_V|5|//0.55||VOL at VCC = 3 V, IOL = 24 mA
propagation_delay_ns|6|1.3//5||tpd, A or B to Y, VCC = 3.3 V, CL = 30 or 50 pF, -40 to 85 C|~
theta_ja_K_W|5|130//371||junction to ambient, by package: DBV 357.1, DCK 371, YZP 130|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lvc1g97 | SN74LVC1G97 | (SN)?74LVC1G97(?![0-9]) | Texas Instruments | configurable gate | logic
supply_V|4|1.65//5.5||recommended operating supply voltage
supply_abs_max_V|4|//6.5||absolute maximum supply voltage
output_max_mA|4|//50||absolute maximum continuous output current, either sign
quiescent_uA|6|//10||ICC, static, VI = 5.5 V or GND, IO = 0, VCC = 1.65 to 5.5 V, -40 to 85 C
input_capacitance_pF|6|/3.5||Ci, VI = VCC or GND, VCC = 3.3 V
power_dissipation_capacitance_pF|7|/23||Cpd, f = 10 MHz, VCC = 3.3 V
output_high_V|5|2.3||VOH at VCC = 3 V, IOH = -24 mA, -40 to 85 C
output_low_V|5|//0.55||VOL at VCC = 3 V, IOL = 24 mA, -40 to 85 C
propagation_delay_ns|7|1.5//6.3||tpd, any input to Y, VCC = 3.3 V, CL = 50 pF, -40 to 85 C
theta_ja_K_W|5|123//254.1||junction to ambient, by package: DBV 225.5, DCK 254.1, YZP 123, DRL 142|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lvc1gu04 | SN74LVC1GU04 | (SN)?74LVC1GU04(?![0-9]) | Texas Instruments | single unbuffered inverter | logic
supply_V|5|1.65//5.5||recommended operating supply voltage
supply_abs_max_V|5|//6.5||absolute maximum supply voltage
output_max_mA|5|//50||absolute maximum continuous output current, either sign
quiescent_uA|6|//10||ICC, static, VI = 5.5 V or GND, IO = 0, VCC = 1.65 to 5.5 V
input_capacitance_pF|6|/7||Ci, VI = VCC or GND, VCC = 3.3 V, -40 to 85 C
output_low_V|6|//0.55||VOL at VCC = 3 V, IOL = 24 mA
propagation_delay_ns|7|1.1//3.7||tpd, input to output, VCC = 3.3 V, CL = 50 pF, -40 to 85 C
theta_ja_K_W|6|144.4//511||junction to ambient, by package: DBV 231.5, DCK 276.1, DRL 296.2, DRY 369.6, DSF 410.3, DPW 511, YZV 168.2, YZP 144.4|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lvc1t45 | SN74LVC1T45 | (SN)?74LVC1T45(?![0-9]) | Texas Instruments | single level translating transceiver | logic
supply_abs_max_V|4|//6.5||absolute maximum supply voltage
output_max_mA|4|//50||absolute maximum continuous output current, either sign
output_high_V|6|2.4||VOH at VCC = 3 V, IOH = -24 mA
output_low_V|6|//0.55||VOL at VCC = 3 V, IOL = 24 mA
supply_V|4|1.65//5.5||recommended operating supply voltage VCCA
supply_b_V|4|1.65//5.5||recommended operating supply voltage VCCB
quiescent_uA|6|//4||ICCA + ICCB, static, VI = VCCI or GND, IO = 0, VCCA and VCCB = 1.65 to 5.5 V
input_capacitance_pF|6|/2.5||Ci of DIR, VI = VCCA or GND, VCCA = VCCB = 3.3 V, 25 C
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lvc244a | SN74LVC244A | (SN)?74LVC244A?(?![0-9]) | Texas Instruments | octal buffer, 3-state | logic
supply_V|6|1.65//3.6||recommended operating supply voltage
supply_abs_max_V|5|//6.5||absolute maximum supply voltage
output_max_mA|5|//50||absolute maximum continuous output current, either sign
quiescent_uA|7|//1||ICC, static, VI = VCC or GND, 25 C
input_capacitance_pF|7|/4||Ci, VI = VCC or GND, VCC = 3.3 V, 25 C
output_high_V|7|2.3||VOH at VCC = 3 V, IOH = -24 mA, 25 C
output_low_V|7|//0.55||VOL at VCC = 3 V, IOL = 24 mA, 25 C
propagation_delay_ns|8|/3.9/5.7||tpd, input to output, VCC = 3.3 V, CL = 50 pF, 25 C
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lvc245a | SN74LVC245A | (SN|(?=74LVC245A\w\w?\w?[RT]))74LVC245A?(?!\d) | Texas Instruments | octal bus transceiver, 3-state | logic
supply_V|5|1.65//3.6||recommended operating supply voltage
supply_abs_max_V|4|//6.5||absolute maximum supply voltage
output_max_mA|4|//50||absolute maximum continuous output current, either sign
quiescent_uA|6|//1||ICC, static, VI = VCC or GND, 25 C
input_capacitance_pF|6|/4||Ci, VI = VCC or GND, VCC = 3.3 V, 25 C
output_high_V|6|2.3||VOH at VCC = 3 V, IOH = -24 mA, 25 C
output_low_V|6|//0.55||VOL at VCC = 3 V, IOL = 24 mA, 25 C
propagation_delay_ns|6|1.5/3.8/6.1||tpd, A or B to B or A, VCC = 3.3 V, CL = 50 pF, 25 C
theta_ja_K_W|5|59.2//124.1||junction to ambient, by package: DB 106.5, DGV 124.1, DW 97.31, N 59.2, NS 83.6, PW 104.14, RGY 86.9|~

@ ti/sn74lvc2g00 | SN74LVC2G00 | (SN)?74LVC2G00(?![0-9]) | Texas Instruments | dual 2-input NAND gate | logic
supply_V|5|1.65//5.5||recommended operating supply voltage
supply_abs_max_V|4|//6.5||absolute maximum supply voltage
output_max_mA|4|//50||absolute maximum continuous output current, either sign
quiescent_uA|6|//10||ICC, static, VI = 5.5 V or GND, IO = 0, VCC = 1.65 to 5.5 V, -40 to 85 C
input_capacitance_pF|6|/5||Ci, VI = VCC or GND, VCC = 3.3 V
power_dissipation_capacitance_pF|6|/20||Cpd, f = 10 MHz, VCC = 3.3 V
output_high_V|6|2.3||VOH at VCC = 3 V, IOH = -24 mA, -40 to 85 C
output_low_V|6|//0.55||VOL at VCC = 3 V, IOL = 24 mA, -40 to 85 C
propagation_delay_ns|6|1.1//4.3||tpd, A or B to Y, VCC = 3.3 V, -40 to 85 C|^
theta_ja_K_W|5|102//227||junction to ambient, by package: DCT 220, DCU 227, YZP 102|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lvc2g02 | SN74LVC2G02 | (SN)?74LVC2G02(?![0-9]) | Texas Instruments | dual 2-input NOR gate | logic
supply_V|5|1.65//5.5||recommended operating supply voltage
supply_abs_max_V|4|//6.5||absolute maximum supply voltage
output_max_mA|4|//50||absolute maximum continuous output current, either sign
quiescent_uA|6|//10||ICC, static, VI = 5.5 V or GND, IO = 0, VCC = 1.65 to 5.5 V, -40 to 85 C
input_capacitance_pF|6|/5||Ci, VI = VCC or GND, VCC = 3.3 V
power_dissipation_capacitance_pF|6|/19||Cpd, f = 10 MHz, VCC = 3.3 V
output_high_V|6|2.3||VOH at VCC = 3 V, IOH = -24 mA, -40 to 85 C
output_low_V|6|//0.55||VOL at VCC = 3 V, IOL = 24 mA, -40 to 85 C
propagation_delay_ns|6|1//4.9||tpd, A or B to Y, VCC = 3.3 V, CL = 50 pF, -40 to 85 C
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lvc2g04 | SN74LVC2G04 | (SN)?74LVC2G04(?![0-9]) | Texas Instruments | dual inverter | logic
supply_V|4|1.65//5.5||recommended operating supply voltage
supply_abs_max_V|4|//6.5||absolute maximum supply voltage
output_max_mA|4|//50||absolute maximum continuous output current, either sign
quiescent_uA|5|//10||ICC, static, VI = 5.5 V or GND, IO = 0, VCC = 1.65 to 5.5 V
input_capacitance_pF|6|/3.5||Ci, VI = VCC or GND, -40°C to 85°C, VCC = 3.3 V
power_dissipation_capacitance_pF|6|/14||Cpd, f = 10 MHz, VCC = 3.3 V
output_low_V|5|//0.55||VOL at VCC = 3 V, IOL = 24 mA
propagation_delay_ns|6|1.2//4.1||tpd, input to output, VCC = 3.3 V, CL = 50 pF, -40 to 85 C
theta_ja_K_W|5|123//254.1||junction to ambient, by package: DBV 225.5, DCK 254.1, YZP 123, DRL 142|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lvc2g06 | SN74LVC2G06 | (SN)?74LVC2G06(?![0-9]) | Texas Instruments | dual inverter, open drain | logic
supply_V|5|1.65//5.5||recommended operating supply voltage
supply_abs_max_V|4|//6.5||absolute maximum supply voltage
output_max_mA|4|//50||absolute maximum continuous output current, either sign
quiescent_uA|6|//10||ICC, static, VI = 5.5 V or GND, IO = 0, VCC = 1.65 to 5.5 V, -40 to 85 C
input_capacitance_pF|6|/3.5||Ci, VI = VCC or GND, VCC = 3.3 V
power_dissipation_capacitance_pF|6|/3||Cpd, f = 10 MHz, VCC = 3.3 V
output_low_V|6|//0.55||VOL at VCC = 3 V, IOL = 24 mA, -40 to 85 C
propagation_delay_ns|6|1//3.4||tpd, A to Y, VCC = 3.3 V, CL = 50 pF, -40 to 85 C
theta_ja_K_W|5|123//300||junction to ambient, by package: DBV 225.5, DCK 254.1, DRY 234, DSF 300, YZP 123|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lvc2g07 | SN74LVC2G07 | (SN|(?=74LVC2G07[DY]\w\w))74LVC2G07(?!\d) | Texas Instruments | dual buffer, open drain | logic
supply_V|4|1.65//5.5||recommended operating supply voltage
supply_abs_max_V|4|//6.5||absolute maximum supply voltage
output_max_mA|4|//50||absolute maximum continuous output current, either sign
quiescent_uA|5|//10||ICC, static, VI = 5.5 V or GND, IO = 0, VCC = 1.65 to 5.5 V, -40 to 85 C
input_capacitance_pF|5|/3.5||Ci, VI = VCC or GND, VCC = 3.3 V
power_dissipation_capacitance_pF|6|/4||Cpd, f = 10 MHz, VCC = 3.3 V
output_low_V|5|//0.55||VOL at VCC = 3 V, IOL = 24 mA, -40 to 85 C
propagation_delay_ns|5|1//3.7||tpd, A to Y, VCC = 3.3 V, CL = 50 pF, -40 to 85 C
theta_ja_K_W|5|123//300||junction to ambient, by package: DBV 225.5, DCK 254.1, YZP 123, DRY 234, DSF 300|~

@ ti/sn74lvc2g08 | SN74LVC2G08 | (SN)?74LVC2G08(?![0-9]) | Texas Instruments | dual 2-input AND gate | logic
supply_V|5|1.65//5.5||recommended operating supply voltage
supply_abs_max_V|4|//6.5||absolute maximum supply voltage
output_max_mA|4|//50||absolute maximum continuous output current, either sign
quiescent_uA|6|//10||ICC, static, VI = 5.5 V or GND, IO = 0, VCC = 1.65 to 5.5 V
input_capacitance_pF|6|/5||Ci, VI = VCC or GND, -40 to 85 C, VCC = 3.3 V
output_low_V|6|//0.55||VOL at VCC = 3 V, IOL = 24 mA
propagation_delay_ns|6|1//4.7||tpd, input to output, VCC = 3.3 V, CL = 50 pF, -40 to 85 C
theta_ja_K_W|5|128//227||junction to ambient, by package: DCT 220, DCU 227, YZP 128|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lvc2g125 | SN74LVC2G125 | (SN|(?=74LVC2G125[DY]\w\w))74LVC2G125(?!\d) | Texas Instruments | dual buffer, 3-state, enable low | logic
supply_V|6|1.65//5.5||recommended operating supply voltage
supply_abs_max_V|5|//6.5||absolute maximum supply voltage
output_max_mA|5|//50||absolute maximum continuous output current, either sign
quiescent_uA|7|//10||ICC, static, VI = 5.5 V or GND, IO = 0, VCC = 1.65 to 5.5 V, -40 to 85 C
power_dissipation_capacitance_pF|8|/20||Cpd, outputs enabled, VCC = 3.3 V
output_high_V|7|2.3||VOH at VCC = 3 V, IOH = -24 mA, -40 to 85 C
output_low_V|7|//0.55||VOL at VCC = 3 V, IOL = 24 mA, -40 to 85 C
propagation_delay_ns|7|1.4//4.3||tpd, A to Y, VCC = 3.3 V, CL = 50 pF, -40 to 85 C

@ ti/sn74lvc2g126 | SN74LVC2G126 | (SN)?74LVC2G126(?![0-9]) | Texas Instruments | dual buffer, 3-state, enable high | logic
supply_V|5|1.65//5.5||recommended operating supply voltage
supply_abs_max_V|4|//6.5||absolute maximum supply voltage
output_max_mA|4|//50||absolute maximum continuous output current, either sign
quiescent_uA|6|//10||ICC, static, VI = 5.5 V or GND, IO = 0, 25 C
power_dissipation_capacitance_pF|7|/20||Cpd, outputs enabled, VCC = 3.3 V
output_high_V|6|2.3||VOH at VCC = 3 V, IOH = -24 mA, 25 C
output_low_V|6|//0.55||VOL at VCC = 3 V, IOL = 24 mA, 25 C
propagation_delay_ns|6|1.4//4||tpd, A to Y, VCC = 3.3 V, CL = 50 pF, -40 to 85 C
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lvc2g14 | SN74LVC2G14 | (SN|(?=74LVC2G14[DY]\w\w))74LVC2G14(?!\d) | Texas Instruments | dual Schmitt-trigger inverter | logic
supply_V|4|1.65//5.5||recommended operating supply voltage
supply_abs_max_V|4|//6.5||absolute maximum supply voltage
output_max_mA|4|//50||absolute maximum continuous output current, either sign
quiescent_uA|5|//10||ICC, static, VI = 5.5 V or GND, IO = 0, VCC = 1.65 to 5.5 V, -40 to 85 C
input_capacitance_pF|6|/4||Ci, VI = VCC or GND, VCC = 3.3 V
power_dissipation_capacitance_pF|7|/18||Cpd, f = 10 MHz, VCC = 3.3 V
output_high_V|5|2.3||VOH at VCC = 3 V, IOH = -24 mA, -40 to 85 C
output_low_V|5|//0.55||VOL at VCC = 3 V, IOL = 24 mA, -40 to 85 C
propagation_delay_ns|7|2//5.4||tpd, A to Y, VCC = 3.3 V, CL = 50 pF, -40 to 85 C
theta_ja_K_W|5|139//254.1||junction to ambient, by package: DBV 225.5, DCK 254.1, YZP 139|~

@ ti/sn74lvc2g157 | SN74LVC2G157 | (SN)?74LVC2G157(?![0-9]) | Texas Instruments | single 2-to-1 selector | logic
supply_V|4|1.65//5.5||recommended operating supply voltage
supply_abs_max_V|4|//6.5||absolute maximum supply voltage
output_max_mA|4|//50||absolute maximum continuous output current, either sign
quiescent_uA|5|//10||ICC, static, VI = 5.5 V or GND, IO = 0, VCC = 1.65 to 5.5 V
input_capacitance_pF|5|/5||Ci, VI = VCC or GND, VCC = 3.3 V
power_dissipation_capacitance_pF|6|/37||Cpd, f = 10 MHz, VCC = 3.3 V
output_high_V|5|2.3||VOH at VCC = 3 V, IOH = -24 mA
output_low_V|5|//0.55||VOL at VCC = 3 V, IOL = 24 mA
propagation_delay_ns|6|2//6||tpd, A or B to Y, VCC = 3.3 V, CL = 50 pF
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lvc2g17 | SN74LVC2G17 | (SN)?74LVC2G17(?![0-9]) | Texas Instruments | dual Schmitt-trigger buffer | logic
supply_V|4|1.65//5.5||recommended operating supply voltage
supply_abs_max_V|4|//6.5||absolute maximum supply voltage
output_max_mA|4|//50||absolute maximum continuous output current, either sign
quiescent_uA|6|//10||ICC, static, VI = 5.5 V or GND, IO = 0, VCC = 1.65 to 5.5 V, -40 to 85 C
input_capacitance_pF|6|/4||Ci, VI = VCC or GND, VCC = 3.3 V
power_dissipation_capacitance_pF|6|/19||Cpd, f = 10 MHz, VCC = 3.3 V
output_high_V|5|2.3||VOH at VCC = 3 V, IOH = -24 mA, -40 to 85 C
output_low_V|5|//0.55||VOL at VCC = 3 V, IOL = 24 mA, -40 to 85 C
propagation_delay_ns|6|2.2//5.4||tpd, A to Y, VCC = 3.3 V, CL = 50 pF, -40 to 85 C
theta_ja_K_W|5|123//300||junction to ambient, by package: DBV 225.5, DCK 254.1, YZP 123, DRY 234, DSF 300|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lvc2g241 | SN74LVC2G241 | (SN)?74LVC2G241(?![0-9]) | Texas Instruments | dual buffer, 3-state | logic
supply_V|4|1.65//5.5||recommended operating supply voltage
supply_abs_max_V|4|//6.5||absolute maximum supply voltage
output_max_mA|4|//50||absolute maximum continuous output current, either sign
quiescent_uA|5|//10||ICC, static, VI = 5.5 V or GND, IO = 0, VCC = 1.65 to 5.5 V, -40 to 85 C
output_high_V|5|2.3||VOH at VCC = 3 V, IOH = -24 mA, -40 to 85 C
output_low_V|5|//0.55||VOL at VCC = 3 V, IOL = 24 mA, -40 to 85 C
propagation_delay_ns|6|1.4//4.3||tpd, A to Y, VCC = 3.3 V, CL = 50 pF, -40 to 85 C
theta_ja_K_W|5|102//227||junction to ambient, by package: DCT 220, DCU 227, YZP 102|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lvc2g32 | SN74LVC2G32 | (SN)?74LVC2G32(?![0-9]) | Texas Instruments | dual 2-input OR gate | logic
supply_V|5|1.65//5.5||recommended operating supply voltage
supply_abs_max_V|4|//6.5||absolute maximum supply voltage
output_max_mA|4|//50||absolute maximum continuous output current, either sign
quiescent_uA|6|//10||ICC, static, VI = 5.5 V or GND, IO = 0, VCC = 1.65 to 5.5 V, -40 to 85 C
input_capacitance_pF|6|/5||Ci, VI = VCC or GND, VCC = 3.3 V
power_dissipation_capacitance_pF|6|/17||Cpd, f = 10 MHz, VCC = 3.3 V
output_high_V|6|2.3||VOH at VCC = 3 V, IOH = -24 mA, -40 to 85 C
output_low_V|6|//0.55||VOL at VCC = 3 V, IOL = 24 mA, -40 to 85 C
propagation_delay_ns|6|1//3.8||tpd, input to output, VCC = 3.3 V, CL = 50 pF, -40 to 85 C
theta_ja_K_W|5|102//227||junction to ambient, by package: DCT 220, DCU 227, YZP 102|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lvc2g34 | SN74LVC2G34 | (SN)?74LVC2G34(?![0-9]) | Texas Instruments | dual buffer | logic
supply_V|4|1.65//5.5||recommended operating supply voltage
supply_abs_max_V|4|//6.5||absolute maximum supply voltage
output_max_mA|4|//50||absolute maximum continuous output current, either sign
quiescent_uA|5|//10||ICC, static, VI = 5.5 V or GND, IO = 0, VCC = 1.65 to 5.5 V
input_capacitance_pF|5|/3.5||Ci, VI = VCC or GND, VCC = 3.3 V
output_low_V|5|//0.55||VOL at VCC = 3 V, IOL = 24 mA
propagation_delay_ns|6|1.4//4.1||tpd, input to output, VCC = 3.3 V, CL = 50 pF, -40 to 85 C
theta_ja_K_W|5|123//254.1||junction to ambient, by package: DBV 225.5, DCK 254.1, YZP 123, DRL 142|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lvc2g66 | SN74LVC2G66 | (SN)?74LVC2G66(?![0-9]) | Texas Instruments | dual analog switch | logic
supply_V|4|1.65//5.5||recommended operating supply voltage
supply_abs_max_V|4|//6.5||absolute maximum supply voltage
quiescent_uA|5|//10||ICC, static, VC = VCC or GND, VCC = 5.5 V|^
power_dissipation_capacitance_pF|7|/9.5||Cpd, f = 10 MHz, VCC = 3.3 V
propagation_delay_ns|6|//0.8||tpd, A or B to B or A, VCC = 3.3 V, CL = 50 pF
theta_ja_K_W|5|102//204.4||junction to ambient, by package: DCT 186.1, DCU 204.4, YZP 102|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lvc2g74 | SN74LVC2G74 | (SN)?74LVC2G74(?![0-9]) | Texas Instruments | single D flip-flop with preset and clear | logic
supply_V|5|1.65//5.5||recommended operating supply voltage
supply_abs_max_V|4|//6.5||absolute maximum supply voltage
output_max_mA|4|//50||absolute maximum continuous output current, either sign
quiescent_uA|6|//10||ICC, static, VI = 5.5 V or GND, IO = 0, VCC = 1.65 to 5.5 V, -40 to 85 C
input_capacitance_pF|6|/5||Ci, VI = VCC or GND, VCC = 3.3 V
power_dissipation_capacitance_pF|7|/37||Cpd, f = 10 MHz, VCC = 3.3 V
output_high_V|6|2.3||VOH at VCC = 3 V, IOH = -24 mA, -40 to 85 C
output_low_V|6|//0.55||VOL at VCC = 3 V, IOL = 24 mA, -40 to 85 C
propagation_delay_ns|7|2.6//6.2||tpd, clock to Q, VCC = 3.3 V, CL = 50 pF, -40 to 85 C
theta_ja_K_W|5|102//227||junction to ambient, by package: DCT 220, DCU 227, YZP 102|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lvc2t45 | SN74LVC2T45 | (SN|(?=74LVC2T45[DY]\w\w))74LVC2T45(?!\d) | Texas Instruments | dual level translating transceiver | logic
supply_abs_max_V|4|//6.5||absolute maximum supply voltage
output_high_V|6|2.4||VOH at VCC = 3 V, IOH = -24 mA, -40 to 85 C
output_low_V|6|//0.55||VOL at VCC = 3 V, IOL = 24 mA, -40 to 85 C
supply_V|4|1.65//5.5||recommended operating supply voltage VCCA
supply_b_V|4|1.65//5.5||recommended operating supply voltage VCCB
quiescent_uA|6|//4||ICCA + ICCB, static, VI = VCCI or GND, IO = 0, VCCA and VCCB = 1.65 to 5.5 V
input_capacitance_pF|6|/2.5||Ci of DIR, VI = VCCA or GND, VCCA = VCCB = 3.3 V, 25 C
propagation_delay_ns|7|1.7//8.3||tPLH, A to B, VCCA = 1.8 V, VCCB = 3.3 V
theta_ja_K_W|5|105.8//246.4||junction to ambient, by package: DCU 246.4, DCT 195.3, YZP 105.8|~

@ ti/sn74lvc32a | SN74LVC32A | (SN)?74LVC32A?(?![0-9]) | Texas Instruments | quad 2-input OR gate | logic
supply_V|5|1.65//3.6||recommended operating supply voltage
supply_abs_max_V|4|//6.5||absolute maximum supply voltage
output_max_mA|4|//50||absolute maximum continuous output current, either sign
quiescent_uA|6|//1||ICC, static, VI = VCC or GND, IO = 0, VCC = 3.6 V, 25 C
input_capacitance_pF|7|/5||Ci, VI = VCC or GND, VCC = 3.3 V, 25 C
output_high_V|6|2.3||VOH at VCC = 3 V, IOH = -24 mA, 25 C
output_low_V|6|//0.55||VOL at VCC = 3 V, IOL = 24 mA, 25 C
propagation_delay_ns|7|1/2.5/3.6||tpd, input to output, VCC = 3.3 V, CL = 50 pF, 25 C
theta_ja_K_W|6|92.1//150.8||junction to ambient, by package: BQA 102.3, D 127.8, DB 140.4, NS 123.8, PW 150.8, RGY 92.1|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lvc3g04 | SN74LVC3G04 | (SN)?74LVC3G04(?![0-9]) | Texas Instruments | triple inverter | logic
supply_V|3|1.65//5.5||recommended operating supply voltage
supply_abs_max_V|2|//6.5||absolute maximum supply voltage
output_max_mA|2|//50||absolute maximum continuous output current, either sign
quiescent_uA|4|//10||ICC, static, VI = 5.5 V or GND, IO = 0, -40 to 85 C|^
input_capacitance_pF|4|/3.5||Ci, VI = VCC or GND, VCC = 3.3 V
power_dissipation_capacitance_pF|4|/16||Cpd, f = 10 MHz, VCC = 3.3 V
output_high_V|4|2.3||VOH at VCC = 3 V, IOH = -24 mA, -40 to 85 C
output_low_V|4|//0.55||VOL at VCC = 3 V, IOL = 24 mA, -40 to 85 C
propagation_delay_ns|4|1.4//4.1||tpd, A to Y, VCC = 3.3 V, CL = 50 pF, -40 to 85 C
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lvc3g06 | SN74LVC3G06 | (SN)?74LVC3G06(?![0-9]) | Texas Instruments | triple inverter, open drain | logic
supply_V|3|1.65//5.5||recommended operating supply voltage
supply_abs_max_V|2|//6.5||absolute maximum supply voltage
output_max_mA|2|//50||absolute maximum continuous output current, either sign
quiescent_uA|3|//10||ICC, static, VI = 5.5 V or GND, IO = 0, VCC = 1.65 to 5.5 V, -40 to 85 C
input_capacitance_pF|3|/3.5||Ci, VI = VCC or GND, VCC = 3.3 V
power_dissipation_capacitance_pF|4|/3||Cpd, f = 10 MHz, VCC = 3.3 V
output_low_V|3|//0.55||VOL at VCC = 3 V, IOL = 24 mA, -40 to 85 C
propagation_delay_ns|4|1//3.4||tpd, A to Y, VCC = 3.3 V, CL = 50 pF, -40 to 85 C
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lvc3g14 | SN74LVC3G14 | (SN)?74LVC3G14(?![0-9]) | Texas Instruments | triple Schmitt-trigger inverter | logic
supply_V|3|1.65//5.5||recommended operating supply voltage
supply_abs_max_V|2|//6.5||absolute maximum supply voltage
output_max_mA|2|//50||absolute maximum continuous output current, either sign
quiescent_uA|4|//10||ICC, static, IO = 0, -40 to 85 C
input_capacitance_pF|4|/4.5||Ci, VI = VCC or GND, VCC = 3.3 V
power_dissipation_capacitance_pF|5|/19||Cpd, f = 10 MHz, VCC = 3.3 V
output_low_V|4|//0.55||VOL at VCC = 3 V, IOL = 24 mA, -40 to 85 C
propagation_delay_ns|4|2.3//5.4||tpd, A to Y, VCC = 3.3 V, CL = 50 pF, -40 to 85 C
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lvc3g17 | SN74LVC3G17 | (SN)?74LVC3G17(?![0-9]) | Texas Instruments | triple Schmitt-trigger buffer | logic
supply_V|4|1.65//5.5||recommended operating supply voltage
supply_abs_max_V|4|//6.5||absolute maximum supply voltage
output_max_mA|4|//50||absolute maximum continuous output current, either sign
quiescent_uA|5|//10||ICC, static, VI = 5.5 V or GND, IO = 0, VCC = 1.65 to 5.5 V, -40 to 85 C
input_capacitance_pF|5|/4||Ci, VI = VCC or GND, VCC = 3.3 V
power_dissipation_capacitance_pF|6|/19||Cpd, f = 10 MHz, VCC = 3.3 V
output_high_V|5|2.3||VOH at VCC = 3 V, IOH = -24 mA, -40 to 85 C
output_low_V|5|//0.55||VOL at VCC = 3 V, IOL = 24 mA, -40 to 85 C
propagation_delay_ns|6|1.2//5.4||tpd, A to Y, VCC = 3.3 V, CL = 30 or 50 pF, -40 to 85 C
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lvc3g34 | SN74LVC3G34 | (SN)?74LVC3G34(?![0-9]) | Texas Instruments | triple buffer | logic
supply_V|4|1.65//5.5||recommended operating supply voltage
supply_abs_max_V|3|//6.5||absolute maximum supply voltage
output_max_mA|3|//50||absolute maximum continuous output current, either sign
quiescent_uA|5|//10||ICC, static, VI = 5.5 V or GND, IO = 0, VCC = 1.65 to 5.5 V
input_capacitance_pF|5|/3.5||Ci, VI = VCC or GND, VCC = 3.3 V
output_low_V|5|//0.4||VOL at VCC = 3 V, IOL = 16 mA
propagation_delay_ns|5|1.4//4.1||tpd, input to output, VCC = 3.3 V, CL = 50 pF, -40 to 85 C
theta_ja_K_W|4|140//227||junction to ambient, by package: DCT 220, DCU 227, YZP 140|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lvc4245a | SN74LVC4245A | (SN)?74LVC4245A?(?![0-9]) | Texas Instruments | octal bus transceiver between a 5 V and a 3.3 V supply | logic
supply_abs_max_V|4|//6.5||absolute maximum supply voltage VCCA; VCCB: 4.6 V|~
output_max_mA|4|//50||absolute maximum continuous output current, either sign
supply_V|5|4.5//5.5||recommended operating supply voltage VCCA
supply_b_V|5|2.7//3.6||recommended operating supply voltage VCCB
quiescent_uA|6|//18||ICCA (5 V side), static, IO = 0, VCCA = 5.5 V; the sheet prints no sum|~
quiescent_b_uA|7|//15||ICCB (3.3 V side), static, IO = 0, VCCB = 3.6 V|~
power_dissipation_capacitance_pF|8|/39.5||Cpd per transceiver, outputs enabled, CL = 0, f = 10 MHz, VCCA = 4.5 to 5.5 V, VCCB = 2.7 to 3.6 V, 25 C
input_capacitance_pF|6|/5||Ci of the control inputs, VI = VCCA or GND, 25 C
theta_ja_K_W|5|90.7//100.6||junction to ambient, by package: DB 90.7, PW 100.6|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lvc541a | SN74LVC541A | (SN)?74LVC541A?(?![0-9]) | Texas Instruments | octal buffer, 3-state | logic
supply_V|6|1.65//3.6||recommended operating supply voltage
supply_abs_max_V|5|//6.5||absolute maximum supply voltage
output_max_mA|5|//50||absolute maximum continuous output current, either sign
quiescent_uA|7|//10||ICC, static, VI = VCC or GND, -55 to 125 C
input_capacitance_pF|7|/4||Ci, VI = VCC or GND, VCC = 3.3 V, -55 to 125 C
power_dissipation_capacitance_pF|8|/33||Cpd, outputs enabled, VCC = 3.3 V
output_high_V|7|2.2||VOH at VCC = 3 V, IOH = -24 mA, -55 to 125 C
output_low_V|7|//0.55||VOL at VCC = 3 V, IOL = 24 mA, -55 to 125 C
propagation_delay_ns|8|1.5//5.1||tpd, A to Y, VCC = 3.3 V, CL = 50 pF, -40 to 85 C
theta_ja_K_W|6|82.84//129.9||junction to ambient, by package: PW 120.3, DGS 129.9, RKS 87.2, DB 121.7, DW 114.8, NS 116.3, DGV 128.7, RGY 82.84|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lvc8t245 | SN74LVC8T245 | (SN)?74LVC8T245(?![0-9]) | Texas Instruments | 8-bit level translating transceiver | logic
supply_abs_max_V|6|//6.5||absolute maximum supply voltage
output_max_mA|6|//50||absolute maximum continuous output current, either sign
output_high_V|9|2.4||VOH at VCC = 3 V, IOH = -24 mA
output_low_V|9|//0.55||VOL at VCC = 3 V, IOL = 24 mA
supply_V|7|1.65//5.5||recommended operating supply voltage VCCA|^
supply_b_V|7|1.65//5.5||recommended operating supply voltage VCCB|^
quiescent_uA|9|//12||ICCA + ICCB, static, VI = VCCI or GND, IO = 0, VCCA and VCCB = 1.65 to 5.5 V
input_capacitance_pF|9|/4||Ci of the control inputs, VI = VCCA or GND, VCCA = VCCB = 3.3 V
propagation_delay_ns|10|1//7.4||tpd, A to B, VCCA = 1.8 V, VCCB = 3.3 V
theta_ja_K_W|8|81.2//91.1||junction to ambient, by package: DB 90.7, DBQ 81.2, DGV 91.1|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lvch245a | SN74LVCH245A | (SN|(?=74LVCH245A\w\w?\w?[RT]))74LVCH245A(?!\d) | Texas Instruments | octal bus transceiver, 3-state | logic
supply_V|8|1.65//3.6||recommended operating supply voltage
supply_abs_max_V|7|//6.5||absolute maximum supply voltage
output_max_mA|7|//50||absolute maximum continuous output current, either sign
quiescent_uA|10|//10||ICC, static, VI = VCC or GND, IO = 0, VCC = 3.6 V, -40 to 85 C
input_capacitance_pF|10|/4||Ci, VCC = 3.3 V
power_dissipation_capacitance_pF|13|/47||Cpd, outputs enabled, VCC = 3.3 V
output_high_V|10|2.2||VOH at VCC = 3 V, IOH = -24 mA, -40 to 85 C
output_low_V|10|//0.55||VOL at VCC = 3 V, IOL = 24 mA, -40 to 85 C
propagation_delay_ns|12|1.5//6.3||tpd, A or B to B or A, VCC = 3.3 V, -40 to 85 C|^
theta_ja_K_W|9|41.4//129.3||junction to ambient, by package: DB 94.5, DGV 114.7, DW 88.3, NS 74.7, PW 102.5, RGY 41.4, ZQN 129.3, ZXY 123.5|~

@ ti/sn74lvch8t245 | SN74LVCH8T245 | (SN)?74LVCH8T245(?![0-9]) | Texas Instruments | 8-bit level translating transceiver | logic
supply_abs_max_V|4|//6.5||absolute maximum supply voltage
output_max_mA|4|//50||absolute maximum continuous output current, either sign
input_capacitance_pF|7|/4/5||Ci, VI = VCCA or GND VCCA = VCCB = 3.3 V
output_high_V|6|2.4||VOH at VCC = 3 V, IOH = -24 mA
output_low_V|6|//0.55||VOL at VCC = 3 V, IOL = 24 mA
propagation_delay_ns|9|0.8//6.2||tpd, A to B, VCCA = VCCB = 3.3 V, CL = 15 pF|~
supply_V|5|1.65//5.5||recommended operating supply voltages VCCA and VCCB|~
quiescent_uA|7|//12||ICCA + ICCB, static, VI = VCCI or GND, IO = 0, VCCA = VCCB = 1.65 to 4.5 V|~
theta_ja_K_W|5|37.4//100.6||junction to ambient, by package: DB 88.5, DGV 91.1, PW 100.6, RHL 37.4|~
! variant | supply_abs_max_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lxc1t45 | SN74LXC1T45 | (SN)?74LXC1T45(?![0-9]) | Texas Instruments | single level translating transceiver | logic
supply_V|5|1.1//5.5||recommended operating supply voltage VCCA
supply_b_V|5|1.1//5.5||recommended operating supply voltage VCCB
supply_abs_max_V|4|//6.5||absolute maximum supply voltage
input_capacitance_pF|8|/2.2||Ci, VI = 3.3 V or GND 3.3 V, VCC = 3.3 V, 25 C
output_high_V|7|3.8||VOH at VCC = 4.5 V, IOH = -32 mA, -40 to 85 C
output_low_V|7|//0.55||VOL at VCC = 4.5 V, IOL = 32 mA, -40 to 85 C
quiescent_uA|7|//3||ICCA + ICCB, static, VI = VCCI or GND, IO = 0, VCCA and VCCB = 1.1 to 5.5 V, 25 C|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lxc2t45 | SN74LXC2T45 | (SN)?74LXC2T45(?![0-9]) | Texas Instruments | dual level translating transceiver | logic
supply_V|5|1.1//5.5||recommended operating supply voltage VCCA
supply_b_V|5|1.1//5.5||recommended operating supply voltage VCCB
supply_abs_max_V|4|//6.5||absolute maximum supply voltage
input_capacitance_pF|8|/2.2||Ci, VI = 3.3 V or GND 3.3 V, VCC = 3.3 V, 25 C
output_high_V|7|3.8||VOH at VCC = 4.5 V, IOH = -32 mA, -40 to 85 C
output_low_V|7|//0.55||VOL at VCC = 4.5 V, IOL = 32 mA, -40 to 85 C
quiescent_uA|7|//3||ICCA + ICCB, static, VI = VCCI or GND, IO = 0, VCCA and VCCB = 1.1 to 5.5 V, 25 C|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/sn74lxc8t245 | SN74LXC8T245 | (SN)?74LXC8T245(?![0-9]) | Texas Instruments | 8-bit level translating transceiver | logic
supply_V|5|1.08//5.5||recommended operating supply voltage VCCA
supply_b_V|5|1.08//5.5||recommended operating supply voltage VCCB
supply_abs_max_V|4|//6.5||absolute maximum supply voltage
input_capacitance_pF|8|/2.6||Ci, 3.3 V, VCC = 3.3 V, 25 C
power_dissipation_capacitance_pF|15|/13/||Cpd of the B port, A to B, outputs enabled, VCCA = VCCB = 3.3 V, 25 C|^
output_high_V|7|3.8||VOH at VCC = 4.5 V, IOH = -32 mA, -40 to 85 C
output_low_V|7|//0.55||VOL at VCC = 4.5 V, IOL = 32 mA, -40 to 85 C
quiescent_uA|7|//4||ICCA + ICCB, static, VI = VCCI or GND, IO = 0, VCCA and VCCB = 1.1 to 5.5 V, 25 C|~
theta_ja_K_W|5|47.4//118.4||junction to ambient, by package: PW 99.6, RHL 47.4, DGS 86.2, RJW 118.4|~
! variant | supply_V | Several makers sell the type number without the SN or CD prefix, each with its own figures. | the sheet of Texas Instruments

@ ti/pcf8575c | PCF8575C | PCF8575C(?![0-9]) | Texas Instruments | 16-bit quasi-bidirectional I2C port expander | port expander
supply_V|4|4.5//5.5||recommended operating supply voltage|~
supply_abs_max_V|4|//6.5||absolute maximum supply voltage|~
supply_A|5|/100/|1e-6|ICC, operating mode, VI = VCC or GND, IO = 0, fSCL = 400 kHz, VCC = 5.5 V|~
supply_max_A|5|//200|1e-6|ICC, operating mode, VI = VCC or GND, IO = 0, fSCL = 400 kHz, VCC = 5.5 V|~
supply_min_A|5|/2.5/10|1e-6|ICC, standby (bus idle), VI = VCC or GND, IO = 0, fSCL = 0, VCC = 5.5 V|~
input_capacitance_pF|5|/3/7||Ci of SCL|~
theta_ja_K_W|4|46//88||junction to ambient, by package: DB 63, DBQ 61, DGV 86, DW 46, PW 88, RGE 53|~

@ ti/tpic6a595 | TPIC6A595 | TPIC6A595(?![0-9]) | Texas Instruments | 8-bit shift register with 50 V, 350 mA low-side outputs | driver:logic
supply_V|4|4.5//5.5||recommended logic supply voltage|~
supply_abs_max_V|4|//7||absolute maximum supply voltage|~
supply_A|5|/0.5/|1e-3|ICC, logic supply, IO = 0, VI = VCC or 0, VCC = 5 V, TC = 25 C|~
supply_max_A|5|//5|1e-3|ICC, logic supply, IO = 0, VI = VCC or 0, VCC = 5 V, TC = 25 C (at fSRCK = 5 MHz: 1.3 mA typ)|~
output_nominal_mA|5|/350/||I(nom), nominal current per output, VDS(on) = 0.5 V, VCC = 5 V, TC = 85 C|~
sw_abs_max_V|4|//50||absolute maximum drain-source voltage|~
switch_low_side_mohm|5|/1/1.5|1e3|rDS(on), ID = 350 mA, VCC = 5 V, TC = 25 C|~
propagation_delay_ns|6|/125/||tPLH, G to output, VCC = 5 V, CL = 30 pF, ID = 350 mA, TC = 25 C (tPHL: 30 ns)|~
theta_ja_K_W|6|//50||junction to ambient, packages DW and NE, all eight outputs with equal power|~
! document | output_nominal_mA | The absolute maximum table prints the continuous drain current per output as 350 A; the title and the nominal current say 350 mA. | 350 mA

@ ti/ts3usb221e | TS3USB221E | TS3USB221E(?![0-9]) | Texas Instruments | USB 2.0 high-speed 2:1 switch with ESD protection | logic
supply_V|4|2.3//3.6||recommended operating supply voltage|~
supply_abs_max_V|4|//4.6||absolute maximum supply voltage|~
quiescent_uA|5|//30||ICC, static, VCC = 3.6 V or 2.7 V, switch on or off|~
input_capacitance_pF|5|/1.5/2.5||Cin of the control inputs|~
io_off_capacitance_pF|5|/3.5/5||Cio(OFF), VCC = 3.3 V or 2.5 V|~
io_on_capacitance_pF|5|/6/7.5||Cio(ON), VCC = 3.3 V or 2.5 V|~
switch_on_ohm|5|/3/6||RON, VCC = 3 V, VI = 0 V, IO = 30 mA|~
theta_ja_K_W|5|57.7//204.8||junction to ambient, by package: DRC 57.7, RSE 204.8|~
! document | theta_ja_K_W | The absolute maximum table prints 48.7 (DRC) and 243 K/W (RSE), the thermal table 57.7 and 204.8 K/W. | the thermal table

@ onsemi/mc74hc4051a | MC74HC4052A | (MC|NLV)74HC4052A?(?![0-9]) | onsemi | dual 4-channel analog multiplexer | logic
supply_V|4|2.0//6.0||recommended operating supply voltage VCC to GND; VCC to VEE: 2 to 12 V|~
supply_abs_max_V|3|//7.0||absolute maximum supply voltage VCC to GND; VCC to VEE: 14 V|~
quiescent_uA|4|//1||ICC, static, per package, VEE = GND, VCC = 6.0 V, -55 to 25 C|~
input_capacitance_pF|5|//10||Cin of the select and enable inputs|~
power_dissipation_capacitance_pF|5|/80/||CPD, HC4052A, VCC = 5.0 V, VEE = 0 V, 25 C|~
switch_on_ohm|5|//190||Ron, VCC = 4.5 V, VEE = 0 V, VIS = VCC to VEE, -55 to 25 C|~
propagation_delay_ns|5|//12||tPLH, tPHL, analog input to analog output, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|~

@ onsemi/mc74hc4051a | MC74HC4053A | (MC|NLV)74HC4053A?(?![0-9]) | onsemi | triple 2-channel analog multiplexer | logic
supply_V|4|2.0//6.0||recommended operating supply voltage VCC to GND; VCC to VEE: 2 to 12 V|~
supply_abs_max_V|3|//7.0||absolute maximum supply voltage VCC to GND; VCC to VEE: 14 V|~
quiescent_uA|4|//1||ICC, static, per package, VEE = GND, VCC = 6.0 V, -55 to 25 C|~
input_capacitance_pF|5|//10||Cin of the select and enable inputs|~
power_dissipation_capacitance_pF|5|/45/||CPD, HC4053A, VCC = 5.0 V, VEE = 0 V, 25 C|~
switch_on_ohm|5|//190||Ron, VCC = 4.5 V, VEE = 0 V, VIS = VCC to VEE, -55 to 25 C|~
propagation_delay_ns|5|//12||tPLH, tPHL, analog input to analog output, VCC = 4.5 V, CL = 50 pF, -55 to 25 C|~

@ ti/txs0206a | TXS0206A | TXS0206A(?![0-9]) | Texas Instruments | level translator for SD, SDIO and MMC cards | logic
supply_V|5|1.1//3.6||recommended supply voltage VCCA|~
supply_b_V|5|1.1//3.6||recommended supply voltage VCCB|~
supply_abs_max_V|4|//4.6||absolute maximum supply voltage VCCA, VCCB|~
quiescent_uA|7|//7||ICCA, static, VI = VCCI, IO = 0; the sheet prints no sum|~
quiescent_b_uA|7|//11||ICCB, static, VI = VCCI, IO = 0|~
input_capacitance_pF|7|/3.5/4.5||Ci, control inputs|~
io_capacitance_a_pF|7|/5.5/6.5||Cio, A port|~
io_capacitance_b_pF|7|/7/9.5||Cio, B port|~
theta_ja_K_W|6|/71.1/||junction to ambient, package YFP 71.1|~

@ ti/tmuxhs4412 | TMUXHS4412 | TMUXHS4412(?![0-9]) | Texas Instruments | 4-channel 20 Gbps differential 2:1 multiplexer | logic
supply_V|5|1.71//3.6||recommended operating supply voltage: 1.71 to 1.98 V (1.8 V mode) or 3.0 to 3.6 V (3.3 V mode)|~
supply_abs_max_V|5|//4||absolute maximum supply voltage|~
supply_A|6|/320/|1e-6|ICC, device active, PD = 0, VCM = 0 to 1.8 V|~
supply_max_A|6|//480|1e-6|ICC, device active, PD = 0, VCM = 0 to 1.8 V|~
switch_on_ohm|6|/5/8||RON, VCM = 0 to 1.8 V, IO = -8 mA|~
theta_ja_K_W|5|/32.6/||junction to ambient, high-K board, package RUA 32.6|~

@ ti/tmuxhs4212 | TMUXHS4212 | TMUXHS4212(?![0-9]) | Texas Instruments | 2-channel differential 2:1 multiplexer | logic
supply_V|4|1.71//3.6||recommended operating supply voltage: 1.71 to 1.98 V (1.8 V mode) or 3.0 to 3.6 V (3.3 V mode)|~
supply_abs_max_V|4|//4||absolute maximum supply voltage|~
supply_A|5|/180/|1e-6|ICC, device active, OEn = 0, VCM = 0 to 1.8 V|~
supply_max_A|5|//250|1e-6|ICC, device active, OEn = 0, VCM = 0 to 1.8 V|~
switch_on_ohm|5|/5/8.4||RON, VCM = 0 to 1.8 V, IO = -8 mA|~
theta_ja_K_W|4|/53.0/||junction to ambient, high-K board, package RKS 53.0|~

@ ti/sn74lvc1g19 | SN74LVC1G19 | (SN)?74LVC1G19(?![0-9]) | Texas Instruments | single 1-to-2 decoder | logic
supply_V|5|1.65//5.5||recommended operating supply voltage|~
supply_abs_max_V|4|//6.5||absolute maximum supply voltage|~
output_max_mA|4|//50||absolute maximum continuous output current, either sign|~
quiescent_uA|6|//10||ICC, static, VI = 5.5 V or GND, IO = 0, VCC = 1.65 to 5.5 V|~
input_capacitance_pF|6|/3.5/||Ci, VI = VCC or GND, VCC = 3.3 V|~
power_dissipation_capacitance_pF|6|/16/||Cpd, f = 10 MHz, VCC = 3.3 V, 25 C|~
output_high_V|6|2.3//||VOH at VCC = 3 V, IOH = -24 mA|~
output_low_V|6|//0.55||VOL at VCC = 3 V, IOL = 24 mA|~
propagation_delay_ns|6|1.1//5.2||tpd, A or E to Y, VCC = 3.3 V, CL = 30 or 50 pF|~
theta_ja_K_W|5|123//254.1||junction to ambient, by package: DBV 225.5, DCK 254.1, YZP 123, DRY 234, DRL 142|~
! variant | quiescent_uA | Several makers sell the type number without the SN prefix, each with its own figures. | the sheet of Texas Instruments

'''
