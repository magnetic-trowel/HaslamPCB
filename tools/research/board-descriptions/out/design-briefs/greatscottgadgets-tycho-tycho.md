# Tycho: USB-C production test fixture for devices under test (inferred)

Corpus id: `greatscottgadgets-tycho-tycho` · Source: https://github.com/greatscottgadgets/tycho @ `c239aa178eb5` (CERN-OHL-P-2.0) · Evidence: thin

## 1. Goal
The source gives only the name [S]. From parts and nets this is a factory test fixture: it connects to an equipment
under test (EUT) through USB-C ports, switches VBUS, CC, SBU and D± through analog muxes, sources programmable VBUS
(5 V and 20 V tests) from a buck-boost converter, measures voltages with an ADC and LED forward-voltage checks, and
signals PASS/FAIL to a tester [I]. Success: each EUT USB-C function is exercised and judged automatically [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Barrel jack | in | +24 V supply | 24 V | CUI PJ-102AH | [B] |
| USB-C ports (5×: host, EUT target, EUT control, aux, test) | bidirectional | USB 2.0 D±, CC, SBU, switched VBUS | 480 Mbit/s, 90 Ω; VBUS 5-20 V | USB-C receptacles | [B/I] |
| PASS / FAIL | out | result to a tester or lamp | — | 2-pin 5.08 mm terminal blocks | [B] |
| Neighbour headers (2×) | bidirectional | link to adjacent fixtures/boards | — | 2x20 2.54 mm | [B] |
| EUT test header | bidirectional | test signals to the EUT | — | 2x17 shrouded | [B] |
| SWD | in | MCU programming | 3.3 V | 2x5 1.27 mm | [B] |

## 3. Power
- +24 V input [B]; TPS55288 buck-boost makes programmable VBUS (5 V / 20 V test levels, enable nets 5V_EN, 20V_EN)
  for the EUT [B/I]; +5V, +3.3V (MIC5504 LDO), +2V5, +1V1 rails [B].
- DISCHARGE and LOAD nets suggest an active load and VBUS discharge [B/I]; an 85 °C thermal switch guards a hot part
  (likely the load) [B/I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Programmable EUT VBUS | 5 V and 20 V test levels [I] | [B/I] |
| REQ-2 | Signal switching | analog muxes for CC/SBU/D± and test points | [B] |
| REQ-3 | Host link | USB 2.0 via CY7C68013A (FX2) [B/I] | [B] |
| REQ-4 | Verdict outputs | PASS, FAIL | [B] |

## 5. What we care about (in priority order)
1. Buck-boost power stage: TPS55288 from 24 V to 5-20 V at up to a few A [I]; hot loops on both input and output
   sides (SW1, SW2) and the sense resistor; confirm f_sw and current limit from datasheet [B/I].
2. USB 2.0 data through analog switches (PI3USB102G, ISL54233): 90 Ω differential pairs, minimal stubs at mux
   branches [B/I].
3. Measurement accuracy: ADC and voltage-divider nets (V_DIV) and LED Vf checks need quiet references away from the
   converter [B/I].
4. Heat: load/discharge path with a thermal cutout [B/I].
5. VBUS current paths sized for 20 V at up to 3-5 A [A].

## 6. Constraints
- Not stated. Neighbour headers imply boards placed side by side [I].

## 7. Parts
- Required or named by the source: none stated.
- Used by the reference board (free to change): TPS55288, CY7C68013A, PI3USB102G, ISL54233, 2× PI3B3257, 2× DG449,
  two 28-pin SOIC muxes, MIC5504-3.3, 24LC128, TCXO, 24 MHz crystal, 5× USB-C, 19 transistors [B].

## 8. Open questions and assumptions
- The product tested and the full test list [A].
- Maximum EUT VBUS current and load power [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 90.9 × 100.0 mm, 168 footprints, 254 nets; 63 resistors, 46 capacitors, 1 inductor, 5 diodes;
silk "To EUT TARGET-C / To EUT CONTROL" [B].
