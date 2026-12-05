# Hybrid Charge Controller: solar charge controller for a lead-acid plus lithium hybrid battery

Corpus id: `d3c-tobs-hybridchargecontroller` · Source: https://github.com/PCBench/PCBench @ `dec3be75cbde` (GPL-3.0-only) · Evidence: thin

## 1. Goal
A board from the PCBench routing dataset; the upstream text describes only the dataset [S]. From silk ("Hybrid Charge
Controller", Berlin 2017) and nets, it charges two batteries from a PV panel — a lead-acid battery (LA) and a small
3-cell lithium pack (LI) monitored by a bq76920 — and feeds a load, switching each path with MOSFETs and measuring
voltage and current on PV, battery and load [B/I]. A host MCU (via FTDI/UART, SPI, I2C headers) runs the control [B/I].
Success: safe charging of both chemistries, load cut-off, accurate current measurement [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| PV | in | solar panel | 12 V-class panel, ~18-22 V open circuit [A], a few A [A] | 2-pole screw terminal | [B] |
| LA | in/out | lead-acid battery | 12 V [A] | 2-pole screw terminal | [B] |
| LI | in/out | lithium pack (3-4 cells, VC0-VC3/CELL nets) | ~9-17 V [A] | 2-pole screw terminal | [B] |
| LI balancer | in | cell taps | per-cell | 1x3 header | [B] |
| Load | out | switched load output | battery voltage, a few A [A] | 2-pole screw terminal | [B] |
| FTDI / Extra | bidirectional | UART, SPI, I2C (3.3 V and 5 V variants), alert, button/LED, SIM power | logic | 1x6 and 1x5 headers | [B] |

## 3. Power
- Power paths PV → batteries → load switched by MOSFETs (SW_PV, SW_LA, SW_LD, CHG/DSG for lithium) [B/I].
- Logic rails 5V and 3.3V (source not listed; bq76920 has a 3.3 V regulator output) [B/I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Lithium monitor | bq76920 (3-5 cells) | [B] |
| REQ-2 | Measurements | V and I of PV, lead-acid, load; lithium pack current via shunt (SRP/SRN) | [B] |

## 5. What we care about (in priority order)
1. Power paths: battery and PV currents (several A [A]) through MOSFETs and shunts with wide copper; MOSFET and shunt
   dissipation [I].
2. Current sensing: shunt sense lines (S_*_I, SRP/SRN) as Kelvin pairs into LM358 amplifiers and the bq76920 [I].
3. Cell sensing: VC0-VC3 taps with RC filters into the bq76920 [I].
4. Analog mux (CD4051) and op-amps kept away from switching paths [I].

## 6. Constraints
- Screw terminals for power, headers for logic [B].

## 7. Parts
- Used by the reference board (free to change): bq76920, LM358 (3), CD4051, 16 transistors, screw terminals [B].

## 8. Open questions and assumptions
- Function, voltages and currents inferred [A]; PV charging is switched (not MPPT) given no inductor [I].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 87.0 × 87.0 mm, 103 footprints, 91 nets; 56 resistors, 11 capacitors, 2 diodes, 16 transistors [B].
