# USB-C Power Delivery Adapter

Board `antmicro-usb-c-power-adapter-usb-c-power-adapter` from https://github.com/antmicro/usb-c-power-adapter at `4d3e9e289a29`, file `usb-c-power-adapter.kicad_pcb`. Licence Apache-2.0 (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/antmicro/usb-c-power-adapter/4d3e9e289a294f7953bf48dde6c96af8327a0611/README.md.

## Description (upstream)

Overview:
The USB-C Power Delivery Adapter is a module providing 12V 55W continuous power output from a single USB-C PD power supply. 
The board was designed as a power option for Antmicro's Thunderbolt to GPU Adapter in stand-alone operation.

The design files were prepared in KiCad 9.x.

Key features:
* 12V 55W output 
* Up to 75 Watts achievable with active cooling
* Vishay SIC477 voltage buck regulator, operating at 94% efficiency
* STMicroelectronics STUSB4500 USB Power Delivery sink controller
* Additional +5V and +3.3V DC/DC converters delivering up to 500mA of continuous output current
* QWIIC connector for programming the Power Delivery profile
* Molex Nano-Fit output connector
* Overload and overtemperature protection

Configuration:
To operate properly, the PD sink controller must be first programmed.\
The QWIIC connector is dedicated for I2C connection with STUSB4500.\
Programming instructions and tools can be found on the manufacturer's website.

Below, you can find the recommended profile for the PD sink:

Operation:
The USB-C Power Delivery Adapter must be powered from a USB PD power supply with the following features:
 * capable of delivering 20 V 
 * power rating exceeding the required load ( >60 W PD supply recommended)
 * supporting at least one of the programmed PD profiles

## Measured from the board (withhold for a description-only test)

- 4 copper layers; outline 21.89 × 52.48 mm; 124 footprints, 70 nets.
- Corpus tags: 4layer, power, usb-c.
- Parts: ICs: 3× TVS2200DRVR, 2× AP62301Z6-7, STUSB4500_QFN, TPD4E02B04DQA, SIC477ED-T1-GE3; connectors: 2× JST_SH_1x4_SM04B-SRSS-TB-LF-SN [Conn_JST_SH_1x4_SM04B-SRSS-TB-LF-SN], Molex_Nano-Fit_1x2_1053131202 [Conn_Molex_Nano-Fit_1x2_1053131102], USB-C_GCT_USB4105-GF-A [USB-C_Receptacle_GCT_USB4105-GF-A]; also 36 resistors, 44 capacitors, 3 inductors, 3 diodes, 6 leds, 1 transistors.
