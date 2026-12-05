# bitaxeUltra: open-source standalone Bitcoin miner with a BM1366 ASIC and ESP32-S3 Wi-Fi control

Corpus id: `bitaxeorg-bitaxeultra-bitaxeultra` · Source: https://github.com/bitaxeorg/bitaxeUltra @ `842b42676ef5` (CERN-OHL-S-2.0) · Evidence: rich

## 1. Goal
A standalone, low-cost Bitcoin SHA-256 miner that mines to a pool over Wi-Fi with no host computer [S]. One Bitmain
BM1366 ASIC is powered by an adjustable buck regulator; an ESP32-S3 sends work, tunes core voltage and frequency, and
controls the fan [S]. Success: reliable hashing at good J/TH efficiency from a 5 V >15 W supply, with the ASIC kept
cool by heat sink and fan [S].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| DC input | in | 5 V only | > 15 W (3+ A) | 5.5 × 2.5 mm barrel jack, centre positive | [S] |
| USB-C | bidirectional | ESP32-S3 USB (programming/console) | USB 2.0 FS, 90 Ω | USB-C | [B] |
| Wi-Fi | RF | pool connection | 2.4 GHz, module antenna | ESP32-S3-WROOM-1 | [S] |
| Fan | out/in | 5 V power, PWM control, tach | 4-pin standard | 4-pin fan header | [S] |
| OLED | out | SSD1306 0.91" display, I2C | 3.3 V | 4-pin header | [S] |
| Expansion / debug | bidirectional | UART, Tag-Connect | 3.3 V | 1x6 header, TC2030 | [B] |
| Buttons | in | boot, user | — | 2 tactile | [B] |

## 3. Power
- 5 V input; INA260 measures input voltage and current (integrated shunt, up to 15 A) [S].
- ASIC core: TPS40305 synchronous buck controller (external MOSFETs, ~300-600 kHz, confirm) from 5 V, output
  adjustable 0.04-2.4 V by DS4432 current DAC injecting into the feedback node; ASIC core ~1.1-1.3 V at roughly
  10-12 A [S/I].
- ASIC I/O: 1V8 and 0V8 LDOs (MCP1824) [B]; 3V3 by RT9080 LDO for the ESP32 [B].
- TXB0104 level shifter between ESP32 (3.3 V) and ASIC I/O (1.8 V) [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | ASIC | Bitmain BM1366 | [S] |
| REQ-2 | Controller | ESP32-S3-WROOM-1 with Wi-Fi | [S] |
| REQ-3 | Core regulator | TPS40305 buck, digitally adjustable via DS4432 | [S] |
| REQ-4 | Power monitor | INA260 on the input | [S] |
| REQ-5 | Fan control | EMC2101, PWM + tach; internal-diode temperature from ASIC side | [S] |
| REQ-6 | Input | 5 V DC only, > 15 W | [S] |
| REQ-7 | Cooling | 40 × 40 mm heat sink and 5 V fan on the ASIC | [S] |
| REQ-8 | PCB | 4 layers, 6 mil track/space, 0.3 mm holes; 1 oz outer / 0.5 oz inner | [S] |

## 5. What we care about (in priority order)
1. ASIC core power delivery: ~10+ A at ~1.2 V from the buck into the BM1366 with low IR drop and low impedance
   decoupling; buck hot loop (input caps, FETs) tight; core rail sensed at the load [S/I].
2. Heat: the ASIC dissipates ~10-15 W into a top-mounted heat sink; thermal vias under its pad; the EMC2101 sits
   near the ASIC to sense its temperature [S/I].
3. Buck switch node (SW) and feedback (FB with DS4432 injection): keep the DAC and FB nodes clean and away from SW [B/I].
4. ASIC serial links and clock: 25 MHz crystal (CLKI/CLKO) and UART (RI/RO, CI/CO, BI/BO) at 1.8 V, short [B/I].
5. Wi-Fi antenna: module antenna at board edge with copper keep-out, away from the heat sink [I].
6. Input current path: 3+ A from the barrel jack through the INA260 [S/I].

## 6. Constraints
- 4-layer fab with 6 mil rules, 0.3 mm holes, 1 oz / 0.5 oz copper [S].
- Heat sink 40 × 40 mm on the ASIC; fan header [S]. Stencils for both sides (components top and bottom) [S].

## 7. Parts
- Required or named by the source: BM1366, ESP32-S3-WROOM-1, TPS40305, DS4432U+, INA260, EMC2101, SSD1306 OLED module [S].
- Used by the reference board (free to change): MCP1824 LDOs (1.8 V, 0.8 V), RT9080-3.3 LDO, TXB0104, 25 MHz
  oscillator, 32.768 kHz crystal, GCT USB4105 USB-C, CUI PJ-036AH barrel jack, Molex fan connector, TC2030 pads [B].

## 8. Open questions and assumptions
- BM1366 core current at stock frequency (~10-12 A) and its pinout are undocumented by Bitmain [S/A].
- Buck MOSFET choice and inductor rating for the peak current [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 56.54 × 99.76 mm, 137 footprints, 94 nets; 15 resistors, 48 capacitors, 1 inductor, 3 transistors [B].
