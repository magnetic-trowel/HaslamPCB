# Assembly instructions

Board `pcbcorpus-atoomnetmarc-iot12-iot12-control-board` from https://github.com/atoomnetmarc/IoT12 at `1154267f2754`, file `hardware/Control Board/IoT12 Control Board.kicad_pcb`. Licence Apache-2.0 (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/atoomnetmarc/IoT12/1154267f27544549b1881297fec97138cbeeebdf/hardware/Control%20Board/README.md, https://raw.githubusercontent.com/atoomnetmarc/IoT12/1154267f27544549b1881297fec97138cbeeebdf/README.md.

## Description (upstream)

Use the interactive BOM to identify values and positions of the components.

Solder all small 0805 SMD resistors and capacitors.
Read special instructions for R60, R61 and R62, R63 in the schematic.

Measure all resistors and check if they are all the correct resistance.

Solder rest of SMD components.

Clean PCB.

Inspect PCB with microscope for shorted pins (in ICs). Correct when found.

Solder all through-hole components.

Clean PCB.

You now have something like this:

Apply current limited 5V to GND and +5V on J4. Almost no current should flow.

Apply current limited 3.3V to GND and 3V3 on J6. Almost no current should flow.

Control board PCB version V2.2

- Removed debug LED
- Removed 5110 LCD
- Removed rotary encoder
- Added header for 2.8" ILI9341 320x240 touch TFT
- Added relay for switching 24V
- Moved power supply circuitry to power supply PCB
- Removed small EEPROM
- Added SPI flash
- Added expansion header
- Layed out PCB again to fit on bottom lid of enclosure

Control board PCB version V2.1

- Swapped SDA/SCL I2C minion pins on heater controller.
- Swapped SDA/SCL I2C master pins on heater controller.
- Renamed PWM_HEAT to HEAT_PWM.
- Re-added MAX809S voltage monitor to keep ESP32 in reset if 3.3V is too low.
- Dimensioned F1 to 50% of Amax of T12-tip, see notes in schematic.
- Connected Vin ADC to after F1.
- Moved USB connector and reset button of heater controller.

Control board PCB version V2.0

- Replace safety features by microcontroller.
- Heating control now done by microcontroller.
- Changed shape and layout of pcb.

Control board PCB version V1.1

- Added explanation to schematic about using matched resistors for the instrumentation amplifiers.
- Changed gain resistors of the instrumentation amplifiers as to keep Vout under 1V at full scale input.
- Added series diode to output of voltage monitor.
- Lowered value of C2-C5 from 10nF to 1nF.
- Added D9 and D10.
- Changed value of R9 from 100R to 1k
- Added circuit to shutdown heating in case of overheating tip.

Control board PCB version V1.0

- First version that got made into PCB form.

Control board PCB version V2.2

No known erratum.

Control board PCB version V2.1

- It seems that after some use the 5110 LCD module has unreliable contacts. The LCD should be replaced by something else. PCB will need to be redesigned.
- A single occurrence of incorrect and fluctuating temperatures has been observed. Possibly caused by arcs in the power switch during power on. The power switch needs te be replaced by something else. Also the firmware needs to be made aware somehow of the situation and shutdown heating.

Control board PCB version V2.0

- I2C to heater controller not working. SDA/SCL are swapped. Swap them on the PCB near R55 and R56 to make the ESP32 communicate to the heater controller.
- A theme is developing :unamused:. I2C from the heater controller to the I2C EEPROM and ADC is not working. SDA/SCL are swapped. Swap them between R53, R54 and the heater controller on the bottom where the SDA/SCL traces run next to each other.
- ESP32 will lockup if power supply rise time is too slow.

Control board PCB version V1.1

- Overheating protection circuit not very stable. No fix.

Control board PCB version V1.0

- Silkscreen error in 'Solder iron connector'-block. '5, red, +.' and '4, black, ground.' are switched resulting in negative voltages for positive temperatures. Switch leads will solve this. Corrected in next PCB version.
- Gain of instrumentation amplifiers not correct.
- Programming by USB is impossible.
- Measuring temperature takes too long (20ms).

Project context (repository README):

This is an attempt at creating a soldering iron controller that uses T12 tips for a soldering iron handle with GX12-5 connector (KSGER FX9501 Handle). The pinout of the GX12-5 connector should match this table.

The name IoT12 is a portmanteau of IoT (because this soldering iron controller is connected to the internet using WiFi) and T12 (the type of soldering iron tip).

Have a look at the different elements that make up this project:

- 3d models for the case
- firmware for the heat controller and main processor
- schematic and pcb

Experimental and incomplete. Do not replicate yet.

You should be present at all times when using this project in case something goes wrong.

You will need to 3d print all the parts mentioned in 3d directory.

You will need the 3 PCBs mentioned in the hardware directory.

You need to crimp some JST-XH connectors and an IDC cable. Except for the IDC cable, use a wire diameter that can carry 3A. I used 0.2mm² (24 AWG, RS PRO series stranded tinned copper conductor equipment wire with PVC insulation).

Connect a (KSGER) T12 solder iron handle with the T12 tip (really) firmly seated inside to the GX12-5 socket. The JST-XH connector should connected to the control pcb. The power supply board should be connected to to the control pcb, but not powered on.

Measure about 60kΩ between the tip of the iron and GND on the control board (J6).

Measure 1MΩ between the tip of the iron and EARTH pin at the Power supply board (J1).

Now measure some values at th

## Measured from the board (withhold for a description-only test)

- 2 copper layers; outline 99.06 × 69.85 mm; 73 footprints, 98 nets.
- Corpus tags: 2layer, audio, diff-pairs, esp32, memory, rf.
- Parts: ICs: 2× INA826AID, ADS1115IDGS, MAX809S, W25Q64FVSSIG; modules: max98357, 2x Conn_01x19_Female, SAMD21_breakout; connectors: JST B5B-XH-A [JST_XH_B5B-XH-A_1x05_P2.50mm_Vertical], JST B2B-XH-A [JST_XH_B2B-XH-A_1x02_P2.50mm_Vertical], JST B6B-XH-A [JST_XH_B6B-XH-A_1x06_P2.50mm_Vertical], IDC-Header_2x07_P2.54mm [IDC-Header_2x07_P2.54mm_Vertical], JST B4B-XH-A [JST_XH_B4B-XH-A_1x04_P2.50mm_Vertical]; also 34 resistors, 9 capacitors, 7 diodes, 1 leds, 2 transistors.
- Title block: title: IoT12 Control Board; rev: V2.2; company: https://github.com/atoomnetmarc/IoT12.
- Text on the board: IoT12 Control Board,  2022-12-20, V2.2,  Apache License, Version 2.0 https://github.com/atoomnetmarc/IoT12 / NTC, white.
