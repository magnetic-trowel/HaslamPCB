# Antmicro OSM-L BMC SoM: FPGA plus application-processor system-on-module for a board management controller

Corpus id: `antmicro-osm-l-bmc-som-bmc-reference-osm` · Source: https://github.com/antmicro/osm-l-bmc-som @ `241e7d299ee2` (Apache-2.0) · Evidence: rich

## 1. Goal
A small solderable system-on-module that combines a Lattice CertusPro-NX FPGA and an NXP i.MX943 application
processor with LPDDR4, QSPI NOR flash, clocks and power management [S]. It is the compute core of an open BMC
(board management controller) reference design, mounted on a DC-SCM carrier, but usable as a general compact
processing module [S]. Success: the module boots from on-board flash, runs LPDDR4 at the processor's rated speed,
and exposes the listed high-speed and low-speed interfaces on the OSM-L pads with signal integrity intact [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Module supply +5V_OSM | in | sole module power | 5 V nominal, a few watts [I] | OSM-L LGA pads | [B/I] |
| PCIe x1 root complex, PCIe x1 endpoint | bidirectional | host / device links from AP, with reference clocks | PCIe Gen3 class [I], 85 Ω differential | OSM-L pads | [S/B] |
| USB 3.x (+ USB 2.0 D+/D-) | bidirectional | AP USB | 5 Gbit/s SuperSpeed, 90 Ω differential | OSM-L pads, via HD3SS3202 mux [B] | [S/B] |
| LVDS video (4 data + clock) | out | display | ~ 1 Gbit/s per lane class [I], 100 Ω differential | OSM-L pads | [S/B] |
| Ethernet: RGMII, SGMII, NC-SI | bidirectional | three MACs from AP | RGMII 125 MHz DDR; SGMII 1.25 Gbit/s diff; NC-SI 50 MHz RMII | OSM-L pads | [S/B] |
| SDIO 8-bit | bidirectional | external storage | up to ~200 MHz class [I] | OSM-L pads | [S/B] |
| FPGA I/O: QSPI, LTPI, 2x SPI, 11x I2C, 7x I3C | bidirectional | BMC sideband buses; function set by FPGA design | 1.8/3.3 V banks [I] | OSM-L pads | [S] |
| UARTs (3 from AP, more nets on board), I2C | bidirectional | consoles, management | 1.8/3.3 V logic [I] | OSM-L pads | [S/B] |
| JTAG chain (FPGA + AP) | in | debug / programming | low speed | OSM-L pads | [S] |
| Control: ONOFF, ~RESET, BOOT_MODE, PMIC requests | in/out | power sequencing and boot | logic | OSM-L pads | [B] |

## 3. Power
- Input: a single +5V_OSM rail from the carrier [B].
- PMIC: NXP PPF9455 (named) generates and sequences the AP rails, with an MPF5302 class companion regulator and a
  TPS797 LDO for an always-on/battery-backed 1.8 V domain [S/B]. Rails seen: +0V8 (cores), +1V0, +1V1 (LPDDR4 VDD2 class),
  +1V8, +1V8_BATT, +3V3 [B].
- Loads: i.MX943 and CertusPro-NX cores draw amperes at 0.8-1.0 V [I]; LPDDR4 at 1.1 V and 0.6 V class [I].
- Converters are switch-mode buck regulators at ~2 MHz class (6 inductors on board) [B/I]; confirm f_sw and
  per-rail current from the PPF9455/MPF5302 datasheets.
- Protection: none stated; the carrier is assumed to supply a protected 5 V [A].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Form factor | OSM-L (SGet Open Standard Module), 45 × 45 mm, solder-down LGA | [S] |
| REQ-2 | FPGA | Lattice CertusPro-NX LFCPNX-100-8CBG256C | [S] |
| REQ-3 | Application processor | NXP i.MX943 MIMX94398DVMMAA | [S] |
| REQ-4 | AP memory | 8 GB LPDDR4, Micron MT53E2G32D4DE-046 (two 16-bit channels MEM_A/MEM_B) | [S/B] |
| REQ-5 | Shared boot flash | 256 MB-class octal/QSPI NOR MT35XU512ABA1G12 shared by AP and FPGA | [S] |
| REQ-6 | FPGA flash | 4 × 128 MB NOR MT25QU01GBBB8E12 | [S] |
| REQ-7 | Power management | NXP PPF9455 PMIC with sequencing | [S] |
| REQ-8 | Temperature sensor | TI TMP1075 on board | [S] |
| REQ-9 | Interfaces | as section 2, all on OSM-L pads | [S] |

## 5. What we care about (in priority order)
1. LPDDR4 interface: two x16 channels at up to ~4266 MT/s (speed grade -046) [I]; DQ/DQS/DMI byte lanes length-matched
   to their strobes, CA/CS/CKE to the differential clock; 40 Ω single-ended / 80 Ω differential class impedance
   (confirm from NXP layout guide); continuous reference planes; ZQ resistor (DRAM_ZN) [B/I].
2. Multi-gigabit serial: PCIe x1 (two links), USB 3.x, SGMII, with their 100 MHz reference clocks; 85-90 Ω differential,
   AC coupling caps on TX, intra-pair skew tight, few layer changes, via stubs controlled [S/B/I].
3. Power integrity under BGAs: high-current sub-1 V core rails for the AP and FPGA with dense decoupling at the BGA
   balls; PMIC buck switch nodes are the main noise source near the DDR and clocks [I].
4. Clocks: 24 MHz and 32.768 kHz crystals for the AP, 100 MHz and 156.25 MHz oscillators (PCIe/Ethernet refs) and
   SY75602 clock buffers; keep their sensitive nodes away from switching converters [B/I].
5. Parallel buses: RGMII (TX/RX groups matched to their clocks, 2 ns delay handled in MAC or PHY), SDIO 8-bit, QSPI/
   octal flash with DQS, LVDS pairs (100 Ω) [B/I].
6. Thermal: AP and FPGA dissipate a few watts in a 45 × 45 mm module whose heat leaves mainly through the carrier pads
   and the top surface; TMP1075 monitors board temperature [S/I].

## 6. Constraints
- OSM-L outline 45 × 45 mm with the standard LGA pad array on the bottom; components on top only (solder-down module) [S/I].
- High-density fabrication: BGAs with fine pitch (LPDDR4 and i.MX943 ~0.5-0.65 mm class) require HDI-class vias and many layers [I].
- Designed in KiCad 9 [S].

## 7. Parts
- Required or named by the source: LFCPNX-100-8CBG256C, MIMX94398DVMMAA, MT53E2G32D4DE-046, MT35XU512ABA1G12-0AAT,
  4× MT25QU01GBBB8E12-0SIT, PPF9455AVSA4ES, TMP1075NDRLR [S].
- Used by the reference board (free to change): MPF5302 regulator, TPS79718 LDO, HD3SS3202 USB3 mux, 2× SY75602 clock
  buffer, 100 MHz and 156.25 MHz oscillators, 24 MHz and 32.768 kHz crystals, logic gates (74LVC1G08, 74AUP1G125) [B].

## 8. Open questions and assumptions
- Total module power and per-rail currents [A].
- LPDDR4 data rate actually used and the target impedance stackup [A].
- PCIe generation and USB 3 rate supported by the i.MX943 on this module [A].
- Bank voltages of the FPGA I/O on the OSM-L pads [A].

## 9. Reference board (withhold for a description-only test)
10 copper layers, 45.0 × 45.0 mm, 388 footprints, 1063 nets; 116 resistors, 210 capacitors, 6 inductors, 5 LEDs;
silk "PLACEMENT AREA" and a PCB SHA placeholder [B].
