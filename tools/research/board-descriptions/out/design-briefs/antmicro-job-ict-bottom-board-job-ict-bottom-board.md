# Antmicro Jetson Orin Baseboard ICT Bottom Board: pogo-pin fixture for in-circuit testing

Corpus id: `antmicro-job-ict-bottom-board-job-ict-bottom-board` · Source: https://github.com/antmicro/job-ict-bottom-board @ `da6b6f214dc3` (Apache-2.0) · Evidence: partial

## 1. Goal
A test-fixture board carrying spring-loaded probes that contact test points on the underside of Antmicro's Jetson
Orin Baseboard (the unit under test) [S]. Together with a separate ICT Baseboard (the tester), it drives DC/DC enable
signals on the UUT and measures the resulting rail voltages [S]. Success: every probe lands on its UUT test point,
signals reach the tester through ESD-protected channels, and status LEDs report the result [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Pogo probes | bidirectional | contacts to UUT test points (rail voltages, enables, USBC_HPD, SYS_SDA/SCL, MOD_SLEEP, etc.) | low-voltage DC and slow logic | 27 Harwin S13-503 spring probes, 17.75 mm tall | [S/B] |
| Tester links | bidirectional | ADC inputs (2 × 8 channels), 32 GPIOs, SPI, I2C, UART, EEPROM power to the ICT Baseboard | 3.3 V logic, DC analog | 7 × 2x6 2.54 mm right-angle headers | [S/B] |
| Status LEDs | out | test status | — | 4 bi-colour red/green LEDs (driven by transistors) | [S/B] |

## 3. Power
- Powered from the ICT Baseboard over the headers: +3V3 and VCC [B/I]. No on-board converters [B].
- ESD protection (TVS diodes) on all I/O channels [S].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Probe positions | match the test points on the bottom of the Jetson Orin Baseboard | [S] |
| REQ-2 | Status indication | four bi-colour red/green LEDs | [S] |
| REQ-3 | ESD protection | on every I/O channel | [S] |
| REQ-4 | Compatibility | connects to Antmicro's ICT Baseboard | [S] |

## 5. What we care about (in priority order)
1. Mechanical registration: probe and alignment-hole positions are fixed by the UUT's test points and the fixture
   mechanics (oblong/custom probe holes suggest alignment tolerance) [S/B].
2. Measurement accuracy: ADC sense lines carry DC rail voltages; keep series resistance and leakage (TVS) low and
   avoid coupling from LED drive currents [I].
3. ESD: each channel's TVS must sit between the probe and the header so a discharge at the probe is clamped first [I].

## 6. Constraints
- Probe pattern and board outline are set by the Jetson Orin Baseboard and the ICT fixture [S/I].
- Probes are through-hole parts; headers are right-angle to leave the probe face clear [B/I].

## 7. Parts
- Required or named by the source: spring-loaded test probes; bi-colour LEDs [S].
- Used by the reference board (free to change): Harwin S13-503 pogo pins, 2x6 right-angle headers, TVS diodes,
  LED driver transistors [B].

## 8. Open questions and assumptions
- Maximum voltage on any probe (UUT rails up to its input voltage, possibly 12-20 V) [A].
- Which signals are driven vs only measured [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 150.0 × 150.0 mm, 259 footprints, 107 nets; 39 resistors, 7 capacitors, 21 diodes, 2 LED
footprints, 9 transistors; silk names the UUT signals per probe (TP30 USBC_HPD, TP32 USBC1_FAULT_N, TP3 MOD_SLEEP) [B].
