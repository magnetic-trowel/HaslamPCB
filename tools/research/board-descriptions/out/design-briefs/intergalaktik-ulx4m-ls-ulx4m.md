# ULX4M-LS: ECP5 FPGA module in Raspberry Pi CM4 form factor for digital-logic teaching

Corpus id: `intergalaktik-ulx4m-ls-ulx4m` · Source: https://github.com/intergalaktik/ulx4m-ls @ `3b734c6ba888` (CERN-OHL-S-2.0) · Evidence: partial

## 1. Goal
A modular successor of the ULX3S university FPGA board: a Lattice ECP5 FPGA with SDRAM, flash and Ethernet on a
module that plugs into carrier boards through the Raspberry Pi CM4-style dual 100-pin connectors [S/B]. Users are
students and hobbyists learning digital logic and experimenting with video, camera, PCIe and radio SerDes [S].
Success: the FPGA configures from flash, SDRAM runs, and the CM4-compatible carrier interfaces (Ethernet, GPDI/HDMI,
CSI, DSI, PCIe, SD, GPIO) work [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Carrier connectors ×2 | bidirectional | CM4-compatible pinout: Ethernet MDI, 2× HDMI (GPDI), CSI0/CSI1, DSI, PCIe ×1, SD 4-bit, GPIO, I2C, power in | 100 Ω diff pairs; 5 V in | 2× Hirose DF40 100-pin | [S/B] |
| USB OTG | bidirectional | USB to FPGA / programming | USB 2.0 FS | micro-USB | [B] |
| JTAG | bidirectional | FPGA programming | 3.3 V | 2x3 1 mm header | [B] |
| SerDes header | bidirectional | ECP5 SerDes TX/RX pair for radio experiments | multi-Gb/s, 100 Ω | 1x7 1 mm header | [S/B] |
| Antenna / analog | in | AnalogIP0/1 | — | 1x4 header | [B] |
| Buttons, DIP, LEDs | in/out | 3 buttons, 2 DIP switches, 8 LEDs | — | SMD | [S] |

## 3. Power
- 5 V from the carrier [B/I].
- Four TLV62569 synchronous bucks (2 A, 1.5 MHz) for the named rails +1V1 (ECP5 core), +1V35,
  +2V5 (ECP5 VCCAUX) and +3.3 V (I/O, SDRAM, flash) [B/I]; the load of +1V35 is not identified [A]. Silk "close for 1.2V" marks a jumper selecting core voltage [B].
- +3.3VA analog supply for the Ethernet PHY [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | FPGA | Lattice ECP5 (12/25/45/85K LUT, BG381), SerDes variant optional | [S] |
| REQ-2 | SDRAM | 32 MB (IS42S16160G) | [S] |
| REQ-3 | Config flash | 128 Mbit QSPI | [S] |
| REQ-4 | Ethernet | LAN8720A (RMII 10/100) | [S] |
| REQ-5 | Camera | two 2-lane CSI ports | [S] |
| REQ-6 | Display | 2-lane DSI (fake differential) | [S] |
| REQ-7 | Video | true- and fake-differential GPDI (DVI/HDMI) outputs | [S] |
| REQ-8 | PCIe | ×1 on SerDes; 2 further SerDes pairs AC-coupled to the connector | [S] |
| REQ-9 | Storage | 4-bit SD card | [S] |
| REQ-10 | User I/O | 3 buttons, 2 DIP switches, 8 LEDs | [S] |
| REQ-11 | Form factor | Raspberry Pi CM4 compatible (dual DF40 connectors) | [B/I] |

## 5. What we care about (in priority order)
1. Length-tuned buses and pairs: SDRAM (~133-166 MHz single data rate), PCIe and SerDes (100 Ω, AC caps), GPDI TMDS
   pairs, CSI/DSI pairs; each group matched [S/B].
2. ECP5 BGA (0.8 mm, BG381) fan-out and decoupling on a small 6-layer module [B/I].
3. Four bucks at 1.5 MHz on a tiny board: switch nodes and hot loops near SerDes and the 25 MHz clock [I].
4. Ethernet: RMII 50 MHz timing to the FPGA, MDI pairs (100 Ω) to the carrier connector [B/I].
5. SerDes supply noise: ECP5 SerDes VCCA/VCCHRX need quiet 1.1-1.2 V [I].

## 6. Constraints
- CM4 form factor: board size, mounting holes and DF40 connector positions fixed by the CM4 mechanical spec [I].
- Panelised for production [S].

## 7. Parts
- Required or named by the source: LFE5U ECP5 (BG381), IS42S16160G SDRAM, W25Q128JV flash, LAN8720A [S].
- Used by the reference board (free to change): LFE5U-85F, IS42S16320D SDRAM, IS25LP128F flash, 4× TLV62569,
  25 MHz oscillator, 2× DF40C-100DP, micro-USB, Copal DIP switch [B].

## 8. Open questions and assumptions
- Which ECP5 variant (with or without SerDes, "-5G") is the baseline [A].
- Rail list and currents (ECP5-85 core up to ~1 A) [A].
- Silk tuned lengths (SDRAM 35, PCIe 65, GPDI 20, CSI 32/20, CLK 70 mm) are the reference board's implementation [B].

## 9. Reference board (withhold for a description-only test)
6 copper layers, 55.51 × 40.5 mm, 240 footprints, 356 nets; 69 resistors, 94 capacitors, 4 inductors, 8 diodes,
8 LEDs; silk lists tuned lengths per bus [B].
