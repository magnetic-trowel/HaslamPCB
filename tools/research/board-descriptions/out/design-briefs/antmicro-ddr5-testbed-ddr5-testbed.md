# Antmicro DDR5 Testbed: SO-DIMM-shaped module carrying one DDR5 DRAM with all signals on the edge

Corpus id: `antmicro-ddr5-testbed-ddr5-testbed` · Source: https://github.com/antmicro/ddr5-testbed @ `5db9286b45b5` (Apache-2.0) · Evidence: rich

## 1. Goal
An experimental test module in the SO-DIMM mechanical form factor that carries a single DDR5 DRAM (Micron
MT60B2G8HB-48B:A, 16 Gbit, x8) and brings all its signals out on the SO-DIMM edge connector, for use with Antmicro's
FPGA memory-testing platform [S]. It is deliberately not electrically compatible with standard SO-DIMM modules [S].
Users are memory researchers [I]. Success: the host trains and runs the DRAM at speed through the edge connector [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| SO-DIMM edge | bidirectional | DQ0-7, DQS/TDQS pairs, CA0-13, CS_N, CLK pair, RESET_N, ALERT_N, loopback (LBDQ/LBDQS), MIR, CAI, TEN, ZQ-related, I2C | DDR5 up to 4800 MT/s (-48B speed grade) [S/I] | 260-pin SO-DIMM card edge (custom pinout) | [S/B] |
| Power from edge | in | VDD, VDDQ (1.1 V), VPP (1.8 V), 1V1_SYS, 1V8_SYS | DRAM currents a few hundred mA [I] | edge fingers | [B/I] |
| I2C | bidirectional | EEPROM (AT24CS01) and GPIO expander (PCA6408A) for strap/config pins | 100-400 kHz | edge | [B] |
| Status LEDs | out | 4 LEDs from a boost supply | — | — | [B] |

## 3. Power
- All rails come from the host through the edge: VDD and VDDQ 1.1 V, VPP 1.8 V, auxiliary 1.1 V/1.8 V system rails [B/I].
- TPS613221A boost converter makes VDD_LED for indicator LEDs [B].
- Decoupling for the DRAM rails per Micron guidance [I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | DRAM | Micron MT60B2G8HB-48B:A, 16 Gbit DDR5 x8 | [S] |
| REQ-2 | Form factor | SO-DIMM mechanics | [S] |
| REQ-3 | Signals | all DRAM signals routed to the edge connector | [S] |
| REQ-4 | Compatibility | with Antmicro's test platform only | [S] |

## 5. What we care about (in priority order)
1. DDR5 signal integrity at up to 4800 MT/s: DQ0-7 matched to DQS, CA/CS matched to CLK, single-ended ~40 Ω and
   differential ~80 Ω (confirm with Micron/JEDEC guidance); edge-finger transitions with minimal stubs [I].
2. Power delivery: low-impedance VDD/VDDQ/VPP from fingers to BGA balls, decoupling at the BGA [I].
3. Reference and calibration: ZQ resistor at the DRAM; strap pins (MIR, CAI, TEN, ODT) set through resistors or the
   expander [B/I].

## 6. Constraints
- SO-DIMM outline and edge-finger geometry, notch and thickness to fit a standard socket [S/I].
- One BGA DRAM, single-sided [I].

## 7. Parts
- Required or named by the source: MT60B2G8HB-48B:A [S].
- Used by the reference board (free to change): AT24CS01, PCA6408A, TPS613221A [B].

## 8. Open questions and assumptions
- Target data rate on the host platform [A].

## 9. Reference board (withhold for a description-only test)
6 copper layers, 69.6 × 30.0 mm, 65 footprints, 224 nets; 19 resistors, 27 capacitors; silk "DDR5 Testbed",
05/2024 [B].
