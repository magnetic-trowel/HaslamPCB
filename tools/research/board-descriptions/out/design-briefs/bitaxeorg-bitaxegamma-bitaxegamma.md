# bitaxeGamma: single-ASIC open-source Bitcoin miner with ESP32-S3 controller

Corpus id: `bitaxeorg-bitaxegamma-bitaxegamma` · Source: https://github.com/bitaxeorg/bitaxeGamma @ `f04c421e28d2` (CERN-OHL-S-2.0) · Evidence: rich

## 1. Goal
A stand-alone Bitcoin miner built around one Bitmain BM1370 hashing ASIC (as used in the Antminer S21 Pro), controlled
by an ESP32-S3 running Wi-Fi firmware that connects to a mining pool [S]. Hobbyists build or buy it to decentralise
mining at home [S]. Success: about 1.2 TH/s at close to 15 J/TH, from a 5 V adapter, with the ASIC kept cool by a
heatsink and fan [S].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| DC input | power in | 5 V only | > 4 A (20 W); 25-30 W supply recommended | 5.5 × 2.1 mm barrel jack, centre positive | [S] |
| Fan | out/in | 4-pin 5 V PWM fan, PWM and tach | 5 V, 40 mm fan | 4-pin fan header | [S/B] |
| OLED display | out | 0.91" SSD1306 I2C module | 3.3 V I2C | 4-pin 0.1" header | [S/B] |
| USB-C | bidirectional | ESP32-S3 native USB (flash, console) | USB 2.0 full speed | USB-C receptacle | [B] |
| Wi-Fi | RF | pool connection | 2.4 GHz | ESP32-S3-WROOM-1 antenna | [S/B] |
| Expansion / I2C | bidirectional | I2C, UART | 3.3 V | JST SH 4-pin, 6-pin header | [B] |
| Debug | in | programming | — | Tag-Connect TC2030 | [B] |
| Buttons | in | boot, user | — | 2 tactile switches | [B] |

## 3. Power
- Input 5 V, > 4 A [S].
- ASIC core: TPS546D24A PMBus-programmable synchronous buck from 5 V, single phase, up to ~40 A, output ~1.0-1.4 V
  set by firmware (VDD net) [B/I]; switching frequency firmware-set, several hundred kHz class (confirm from datasheet).
- ASIC I/O rails: MCP1824 LDOs make 1.2 V and 0.8 V (1V2, 0V8) [B].
- 3.3 V for the ESP32-S3 and logic from an RT9080 LDO [B]. Level translation (SN74AVC4T774) between ESP32 UART/reset and
  the ASIC I/O domain [B].
- EMC2101 fan controller with remote diode sensing of the ASIC temperature (TEMP_P/N) [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | ASIC | Bitmain BM1370 (from Antminer S21 Pro), new footprint | [S] |
| REQ-2 | Hash rate | ~1.2 TH/s | [S] |
| REQ-3 | Efficiency | approaching 15 J/TH | [S] |
| REQ-4 | Input | 5 V DC only, > 4 A | [S] |
| REQ-5 | Cooling | heatsink (40 × 40 mm) + 5 V 4-pin PWM fan, mandatory | [S] |
| REQ-6 | Display | 0.91" SSD1306 I2C OLED | [S] |
| REQ-7 | Fab | 4 layers, 6 mil trace/space, 0.3 mm holes; 1 oz outer, 0.5 oz inner | [S] |
| REQ-8 | Mounting | corner mounting holes for a stand | [S] |

## 5. What we care about (in priority order)
1. ASIC core power: roughly 15-20 A at ~1.1-1.2 V from the TPS546D24A into the BM1370 core pins; the buck's input hot
   loop and switch node (SW), wide low-resistance core copper, remote sense (VOS/GND sense) at the ASIC [I].
2. Heat: the ASIC dissipates most of the ~20 W into the top-side heatsink; the buck dissipates ~1-2 W; the board
   spreads heat into planes. ASIC temperature is read by a remote diode, so its sense pair must reach the ASIC
   cleanly [S/I].
3. ASIC I/O: 25 MHz reference clock (CLKI) and UART/reset to the ASIC; clock trace short and away from the switch node
   [B/I].
4. Wi-Fi antenna keep-out at a board edge; ESP32-S3 TX peaks ~350 mA on 3.3 V [I].
5. Remote-diode sense pair (TEMP_P/N, DP/DN) to the EMC2101: a few millivolts of noise shift the reading by degrees;
   route as a guarded pair away from SW [B/I].
6. USB full-speed pair, 90 Ω [I].

## 6. Constraints
- 4-layer, 6 mil/6 mil, 0.3 mm drill compatible with low-cost fabs [S].
- Stencils for both sides (parts on top and bottom) [S].
- Heatsink sits on the ASIC; a 40 × 40 mm heatsink footprint area must be clear [S/I].
- Corner mounting holes [S].

## 7. Parts
- Required or named by the source: Bitmain BM1370; ESP32-S3 (esp-miner firmware); SSD1306 OLED module [S].
- Used by the reference board (free to change): ESP32-S3-WROOM-1, TPS546D24A buck, 2x MCP1824 LDOs, RT9080-33 LDO,
  EMC2101 fan controller, SN74AVC4T774 translator, 25 MHz oscillator, GCT USB-C, Tensility barrel jack [B].

## 8. Open questions and assumptions
- Core voltage and current range set in firmware (depends on hash frequency) [A].
- Buck switching frequency and inductor choice [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 56.54 × 99.76 mm, 147 footprints, 101 nets; 24 resistors, 53 capacitors, 1 inductor, 1 transistor
[B].
