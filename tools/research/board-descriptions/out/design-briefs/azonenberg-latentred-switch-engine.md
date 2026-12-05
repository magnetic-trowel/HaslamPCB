# LATENTRED switch engine: FPGA packet-switching board of a 48-port gigabit Ethernet switch with 25G uplinks

Corpus id: `azonenberg-latentred-switch-engine` · Source: https://github.com/azonenberg/latentred @ `c1cb6a079957` (BSD-3-Clause) · Evidence: partial

## 1. Goal
The central board of an open-hardware Ethernet switch with 48 × 1000BASE-T ports and 2 × 25G SFP28 uplinks [S]. It
carries the Kintex UltraScale+ FPGA that does the switching, an STM32H735 management MCU, and connects to two line
cards (each with 24 copper ports driven by VSC8512 PHYs) and an external 48 V to 12 V intermediate bus converter [S].
Success: all QSGMII lanes to the line cards and both 25G uplinks run error-free, the FPGA configures from flash, and
the management MCU can sequence power and talk to line cards and SFPs [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| 12 V input (12V0) | in | board power from the IBC | 12 V, tens of watts [I] | Molex Mini-Fit Jr 8-pin (PCIe power style) | [S/B] |
| Line card 0/1 links | bidirectional | QSGMII lanes (3 per PHY, 2 PHYs per card), MDIO/MDC, SPI, I2C | 5 Gbit/s per QSGMII lane, 100 Ω diff | Samtec ARF6 high-speed connectors | [B/I] |
| 2 × SFP28 uplinks | bidirectional | 25G Ethernet, plus SFP I2C | 25.78 Gbit/s NRZ, 100 Ω diff | via Samtec ARF6 / cage elsewhere [A] | [S/B] |
| Spare GTY | bidirectional | test transceiver lane | multi-Gbit | 2 × SMPM coax | [B] |
| Management serial (RS-232) | bidirectional | console | RS-232 levels (ADM3101E) | RJ45 | [B] |
| PMOD (FPGA, MCU) | bidirectional | expansion / debug | 3.3 V | 2 × right-angle PMOD host headers | [B] |
| JTAG / SWD | in | FPGA (Xilinx 14-pin) and MCU (Cortex debug+ETM) | — | headers | [B] |
| Fans | out | chassis cooling, PWM | 12 V | 2 × Molex KK | [B] |
| Buttons, LEDs | in/out | user I/O, status | — | 2 switches, 10 LEDs | [B] |

## 3. Power
- Input 12V0 from the external IBC, monitored (12V0_VMON) and switched (12V0_EN) [B].
- Point-of-load: Murata MYMGK power modules generate VCORE/VCCINT (~0.85 V, FPGA core, several A), 1V8, 2V5, 3V3 with
  enable and power-good sequencing (xx_EN, xx_PGOOD) [B/I]; GTY_VCC/GTY_VCCAUX/GTY_VTT transceiver rails (~0.9/1.8/1.2 V)
  with low noise requirements [B/I]; ADP1740 LDO for 1.8 V [B]; STM32H735 internal SMPS (VSMPS/VLXSMPS) [B].
- Standby 3V3_SB and a supervisor MCU (STM32L431, "SUPER UART") manage sequencing [B/I].
- Protection: input protection not stated [A].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | FPGA | Xilinx Kintex UltraScale+ XCKU3P or XCKU5P, FFVB676 package | [S] |
| REQ-2 | Management MCU | STM32H735 (tentative) | [S] |
| REQ-3 | Uplinks | 2 × 25G SFP28 | [S] |
| REQ-4 | Line-card links | 2 line cards × 2 VSC8512 PHYs (QSGMII) | [S/B] |
| REQ-5 | Packet buffer | SRAM attached to FPGA | [S] |
| REQ-6 | Input power | 12 V from separate IBC | [S] |

## 5. What we care about (in priority order)
1. 25G SFP28 lanes: 25.78 Gbit/s NRZ, 100 Ω differential, tight intra-pair skew, minimal via stubs (back-drill or
   blind vias), low-loss path; insertion-loss budget of the GTY channel is the limit [I].
2. QSGMII lanes to line cards: 12 × TX/RX pairs at 5 Gbit/s, 100 Ω differential, AC-coupled; plus reference clocks
   156.25 MHz (SiT9121 differential oscillators) [B/I].
3. FPGA power integrity: VCCINT core at several amperes with tight ripple (±3 % class) and GTY rails needing low
   noise; DC-DC module switching nodes kept away from transceiver supplies [I].
4. Thermal: FPGA several to >10 W with fan cooling; power modules dissipate too [I].
5. MCU external memory bus (FMC AD/A lines to FPGA, multiplexed SRAM-style bus) at ~100 MHz class: length grouping [B/I].
6. RS-232 and level shifting (74LVC1T45) between 1.8 V FPGA banks and 3.3 V logic [B].

## 6. Constraints
- Chassis-mounted board with a "chassis lip" edge, 4 screw holes, fans and connectors positioned by the enclosure [B].
- Separate line-card and IBC boards; the connectors to them are fixed by the system mechanics [S/I].

## 7. Parts
- Required or named by the source: XCKU3P/5P-FFVB676, STM32H735, SFP28 uplinks, packet-buffer SRAM [S].
- Used by the reference board (free to change): XCKU5P-2FFVB676I, STM32H735 UFBGA176, STM32L431 supervisor,
  MYMGK power modules, ADP1740, MT25QU256 config flash, AT24MAC402 EEPROM (MAC address), ADM3101E, ESD224,
  SiT9121 156.25 MHz oscillators, Samtec ARF6 connectors, SMPM coax, Mini-Fit Jr power [B].

## 8. Open questions and assumptions
- Whether SFP28 cages are on this board or on a separate card (connector count suggests via ARF6) [A].
- Total power budget and fan airflow [A].
- Packet-buffer SRAM location (not obvious among the listed ICs; may be on a mezzanine) [A].

## 9. Reference board (withhold for a description-only test)
10 copper layers, 151.0 × 111.0 mm, 369 footprints, 681 nets; 93 resistors, 159 capacitors; silk
"LATENTRED Switch Engine A. Zonenberg v0.1 2025-06-30", "Chassis lip", "SPARE GTY", "SUPER UART" [B].
