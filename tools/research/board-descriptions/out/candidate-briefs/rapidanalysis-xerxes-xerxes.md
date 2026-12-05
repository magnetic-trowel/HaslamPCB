# Xerxes Pi — CM4/CM5 Carrier Board - Rev 2

Board `rapidanalysis-xerxes-xerxes` from https://github.com/rapidanalysis/xerxes at `43abf5730d09`, file `Xerxes/Xerxes.kicad_pcb`. Licence Apache-2.0 (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/rapidanalysis/xerxes/43abf5730d092358bc6d10e9faa7233818b5412e/README.md.

## Description (upstream)

Overview:
The Xerxes Pi is a compact, high-performance carrier board designed for the Raspberry Pi Compute Module 4 (CM4) and Compute Module 5 (CM5). It integrates essential interfaces, intelligent power delivery, and expansion options suitable for both prototyping and embedded product deployment.

Features:
- Dual Hirose 100-pin connectors (0.5 mm pitch) compatible with CM4 and CM5 
- USB-C port for both data and power 
- Gigabit Ethernet interface with ESD protection
- MicroSD card slot for CM4 and CM5 Lite models 
- M.2 M-Key connector with onboard regulated power supply 
- Boot-mode jumper for eMMC variants of compute modules 
- UART debug header for serial console access 
- I²C Qwiic connector for peripheral expansion 
- Fan header for active cooling control 
- External power input connector 
- Integrated PoE+ module (IEEE 802.3at compliant) 
- Indicator LEDs for power and status monitoring

## Measured from the board (withhold for a description-only test)

- 6 copper layers; outline 120.0 × 40.0 mm; 58 footprints, 209 nets.
- Corpus tags: 6plus, diff-pairs, ethernet, hdmi, mipi, pcie, rp2040, usb3.
- Parts: ICs: 2× CDDFN10-3324P, DP5405, 74LVC1G07, MagJack-RJ45, RT9742GGJ5, AP3441SHE-7B; timing: ASEK-32.768KHZ-L-R-T; connectors: 2× BM04B-SRSS-TBLFSN [JST_SH_BM04B-SRSS-TB_1x04-1MP_P1.00mm_Vertical], Conn_01x02 [PinHeader_1x02_P2.54mm_Vertical], USB_C_Receptacle_USB2.0_16P [USB4205-GF-A], Conn_01x03 [PinHeader_1x03_P2.54mm_Vertical], BM03B-SRSS-TBLFSN [JST_SH_BM03B-SRSS-TB_1x03-1MP_P1.00mm_Vertical], BM06B-SRSS-TBLFSN [CONN_BM06B-SRSS-TB_JST], DF40HC(4.0)-50DS-0.4V(51) [HRS_DF40HC_4.0_-50DS-0.4V_51_], Micro_SD_Card_Det [SDCARD_MOLEX_503398-1892], Bus_M.2_Socket_M [M.2]; also 15 resistors, 13 capacitors, 1 inductors, 3 diodes, 3 leds.
