# Antmicro LPDDR4 testbed: SO-DIMM-shaped test module carrying one LPDDR4 BGA

Corpus id: `antmicro-lpddr4-testbed-lpddr4-testbed` · Source: https://github.com/antmicro/lpddr4-testbed @ `93e67cfc3f26` (Apache-2.0) · Evidence: partial

## 1. Goal
An experimental memory module for exercising a single LPDDR4 device on Antmicro's LPDDR4 test platform [S]. The
module has the shape of a DDR4 SO-DIMM and brings the LPDDR4 balls out to the SO-DIMM edge contacts, but it is not
electrically compatible with standard DDR4 SO-DIMM sockets [S]. Users are memory-controller and PHY developers
(e.g. open FPGA DDR controllers) [I]. Success: the host platform trains and runs the LPDDR4 at its target data rate
with clean eye margins, and reads the module's ID EEPROM [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Edge connector, DQ/DMI/DQS (byte lanes 0-1, channel A) | bidirectional | LPDDR4 data, data mask/inversion, differential strobes | LVSTL (0.6 V/1.1 V VDDQ class), up to several Gbit/s per pin depending on host | DDR4 SO-DIMM edge (260-pin) | [S/B/I] |
| Edge connector, CA0-5, CS, CKE, CK_T/CK_C | in | command/address, chip select, clock enable, differential clock | LVSTL, single data rate CA | same edge | [B/I] |
| RESET_N, ODT_CA | in | device reset, CA termination control | CMOS / VDD2 domain | same edge | [B] |
| SCL/SDA | bidirectional | I2C to the module's ID EEPROM and GPIO expander | 100-400 kHz | same edge | [B/I] |
| VDD1, VDD2, VDDQ | in | memory supply rails from the host | 1.8 V, 1.1 V, 1.1 V or 0.6 V (LPDDR4/4X) | same edge | [B/I] |
| LEDs | out | status indication driven by the I2C expander | — | 4 LEDs | [B] |

## 3. Power
- The LPDDR4 rails VDD1 (~1.8 V), VDD2 (~1.1 V) and VDDQ (~1.1 V, or 0.6 V for LPDDR4X) arrive from the host through
  the edge connector [B/I]; confirm the levels from the host platform and the memory datasheet.
- VDDLED: a small boost converter (TPS613221A class) makes an LED supply from a low host rail [B/I].
- Decoupling: dense bypass capacitance at the BGA for each rail (39 capacitors on the reference) [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Memory footprint | standard 200-ball WFBGA, 10 × 14.5 × 0.8 mm, 0.35 mm SMD pads | [S] |
| REQ-2 | Module form | SO-DIMM DDR4 shaped edge-connector module | [S] |
| REQ-3 | Host compatibility | Antmicro LPDDR4 test platform pinout; not standard DDR4 | [S] |
| REQ-4 | Module ID | I2C EEPROM readable by the host | [B/I] |

## 5. What we care about (in priority order)
1. LPDDR4 signal integrity: DQ, DMI and DQS per byte lane are matched groups at multi-Gbit/s; strobes and clock are
   differential (typ. 80-100 Ω diff, ~40-50 Ω single-ended; confirm with the host platform); length match DQ to its
   DQS within each byte and CA to CK [I].
2. BGA breakout: 0.8 mm pitch, 0.35 mm pads; escape needs fine vias between pads and inner layers [S/I].
3. Return paths and reference planes: every high-speed layer next to a solid ground or the rail it refers to; no
   splits under the byte lanes [I].
4. Power delivery: low-impedance VDD2/VDDQ to the BGA with local decoupling; these rails switch hard with data [I].
5. Edge connector: gold fingers, card thickness and keying per the SO-DIMM mechanical standard [S/I].
6. Low-speed I2C and LED boost: keep the boost switching node away from the memory lanes [I].

## 6. Constraints
- DDR4 SO-DIMM card outline, edge fingers and key notch [S]; card thickness ~1.2 mm per SO-DIMM [I].
- BGA at 0.8 mm pitch needs a multilayer stackup with controlled impedance [I].

## 7. Parts
- Required or named by the source: 200-ball LPDDR4 WFBGA device; DDR4 SO-DIMM edge [S].
- Used by the reference board (free to change): Micron MT53E1G32D2NP-046 LPDDR4; AT24CS01 EEPROM; PCA6408A I2C GPIO
  expander; TPS613221A boost converter; 4 LEDs [B].

## 8. Open questions and assumptions
- Target data rate and whether LPDDR4X (VDDQ 0.6 V) is used [A].
- Impedance targets and length-match tolerances from the host platform [A].
- Only channel A byte lanes 0-1 appear in the named nets; whether channel B is routed (CS0_B is present) [A].

## 9. Reference board (withhold for a description-only test)
6 copper layers, 69.6 × 30.0 mm, 68 footprints, 261 nets; 14 resistors, 39 capacitors, 1 inductor, 4 LEDs; silk
"LPDDR4 Testbed Rev. ${REVISION} 03/2024" [B].
