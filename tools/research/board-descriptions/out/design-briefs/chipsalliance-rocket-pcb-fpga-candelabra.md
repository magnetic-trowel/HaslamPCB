# FPGA_CANDELABRA: Virtex UltraScale+ VU13P development board with DDR4, FMC, QSFP and PCIe x16

Corpus id: `chipsalliance-rocket-pcb-fpga-candelabra` · Source: https://github.com/chipsalliance/rocket-pcb @ `471499206711` (Apache-2.0) · Evidence: partial

## 1. Goal
A large FPGA development board built around the Xilinx Virtex UltraScale+ XCVU13P, offering DDR4 memory, an FMC
expansion connector and a PCIe interface [S]. It belongs to an open hardware set for prototyping RISC-V (Rocket)
SoCs, with FMC and Pmod add-ons for JTAG, UART, USB and SDRAM [S/I]. As a full-height, full-length PCIe x16 card
it can sit in a host PC or run stand-alone [B/I]. Success: the FPGA's high-current core supply is stable, DDR4
and multi-gigabit links (PCIe, QSFP) run at rate, and the board stays cool in a PC chassis [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| PCIe x16 edge | bidirectional + power | PCIe Gen3/4 x16 [A], 12 V and 3.3 V slot power | 8-16 Gb/s per lane, 85 Ω | full-height card edge | [S/B] |
| QSFP ×2 | bidirectional | GTY transceivers | up to 4 × 25-28 Gb/s each [I] | QSFP+ cage | [B] |
| FMC | bidirectional | LA/HA pairs and GT lanes to mezzanine | LVDS 100 Ω; VADJ | Samtec ASP-134603-01 | [S/B] |
| Aux power | in | 12 V | several tens of A [A] | Molex Mini-Fit Jr 2x3 and 2x4 | [B] |
| USB 2.0 header | bidirectional | RP2040 management/JTAG [I] | USB FS | 9-pin motherboard header | [B] |
| mikroBUS | bidirectional | add-on click boards | 3.3 V | mikroBUS host | [B] |
| Fan / misc | — | PicoBlade 6-pin | — | — | [B] |

## 3. Power
- Inputs: 12 V from PCIe slot and from Mini-Fit Jr connectors, ORed through LM5050 ideal-diode controllers (5×) [B/I].
- FPGA core VCCINT 0.85 V at tens of amps (VU13P can draw 50-100 A [I]): multiphase from CSD95491 smart power stages
  (4×) [B/I]; TPS54821 bucks (4×, 8 A) and TLV62130 (3×) for MGT, DDR4 (1.2 V VDDQ, VTT), auxiliary rails [B/I].
- Total board power ~100-200 W [A]; heat sink and fan required [I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | FPGA | Xilinx XCVU13P | [S] |
| REQ-2 | Memory | DDR4 | [S] |
| REQ-3 | Expansion | FMC | [S] |
| REQ-4 | Host interface | PCIe (x16 card edge) | [S/B] |

## 5. What we care about (in priority order)
1. Core power delivery: VCCINT at very high current and low voltage; multiphase stage placement around the FPGA,
   plane resistance and PDN impedance, remote sense; every mΩ costs tens of mV at 50+ A [I].
2. Multi-gigabit lanes: PCIe x16, two QSFP (4 lanes each), FMC GT lanes — 85-100 Ω differential, AC coupling,
   back-drilled or minimal-stub vias, loss budget over a 280 mm board [B/I].
3. DDR4: fly-by address/command, byte-lane matching, 40 Ω/80 Ω class, VTT termination [S/I].
4. Clocking: LMK03328 clock generator with 25 MHz crystal, 50 MHz and 156.25 MHz oscillators for transceiver
   reference clocks; low jitter, quiet supply [B/I].
5. FPGA BGA (B2104, 1.0 mm pitch) fan-out on 12 layers [B/I].
6. Heat: FPGA and power stages dissipate tens of watts; airflow in a PC slot [I].
7. Level translation for low-voltage I/O (LSF0108, SN74LVC1T45, PCA9306) [B].

## 6. Constraints
- PCIe full-height, full-length (280 mm) card outline with the x16 edge connector and bracket side fixed by the
  standard [B/I].
- FMC connector position follows the VITA 57 standard for mezzanine overhang [I].

## 7. Parts
- Required or named by the source: XCVU13P, DDR4, FMC, PCIe [S].
- Used by the reference board (free to change): XCVU13P-B2104, LMK03328, CSD95491Q5MC ×4, TPS54821 ×4, TLV62130 ×3,
  LM5050-1 ×5, RP2040, MT25QU512 ×2, GD25Q80, LSF0108 ×4, Samtec FMC, QSFP cages ×2, Molex Mini-Fit Jr [B].

## 8. Open questions and assumptions
- DDR4 implementation (on-board chips vs SODIMM) not visible in the parts list [A].
- PCIe generation and number of lanes actually wired [A].
- Total power budget and fan [A].

## 9. Reference board (withhold for a description-only test)
12 copper layers, 280.0 × 111.15 mm, 738 footprints, 1587 nets; 243 resistors, 362 capacitors, 18 inductors,
6 LEDs, 10 transistors [B].
