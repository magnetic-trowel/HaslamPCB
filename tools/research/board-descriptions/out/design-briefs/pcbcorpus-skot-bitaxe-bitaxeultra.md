# Bitaxe Ultra: open-source single-ASIC Bitcoin miner with BM1366 and ESP32-S3 Wi-Fi

Corpus id: `pcbcorpus-skot-bitaxe-bitaxeultra` · Source: https://github.com/skot/bitaxe @ `942bbd97aab0` (CERN-OHL-S-2.0) · Evidence: rich

## 1. Goal
A standalone, low-cost Bitcoin miner built around one Bitmain BM1366 SHA-256 ASIC, controlled by an ESP32-S3 that
mines to a pool over Wi-Fi with no host computer [S]. It must be cheap, reliable and efficient, with digitally tuned
core voltage, power measurement and fan control for autotuning power, heat and efficiency [S]. Success: stable
hashing at ~15 W from a 5 V supply, ASIC kept cool by heatsink and fan [S].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| DC input | in | 5 V only, centre positive | 5 V, ~3 A (15 W); 5 A supply recommended | 5.5 × 2.1 mm barrel jack | [S] |
| USB-C | bidirectional | ESP32-S3 USB (programming/console) and alternative 5 V [A] | USB 2.0 full speed, 90 Ω diff | USB-C receptacle | [B] |
| Fan | out | 5 V 4-pin fan: power, tach, PWM | 5 V | 4-pin connector | [S] |
| OLED | bidirectional | 0.91" SSD1306 I2C display module | 3.3 V | 1x4 socket | [S] |
| Wi-Fi | RF | pool connection | 2.4 GHz | ESP32-S3-WROOM-1 antenna | [S] |
| ASIC chain out | out | serial chain signals (CO/RO/BO/NRSTO) for extension [I] | ASIC I/O levels | header [A] | [B] |
| Debug, buttons | in | TC2030 programming, BOOT/user buttons | — | — | [B] |

## 3. Power
- 5 V DC input only; damage if higher [S]. Reverse-polarity protection part listed ("polarity") [B/I].
- ASIC core: TPS40305 synchronous buck controller (300 kHz/600 kHz/1.2 MHz selectable [I, confirm]) from 5 V; its output
  is trimmed by a DS4432U+ current DAC injecting into the feedback node, 0.04-2.4 V range [S]. Core current ~10 A
  class at ~1.2 V [I/A].
- ASIC I/O and PLL rails: MCP1824 LDOs for 1V8 and 0V8 [B]; RT9080 3.3 V LDO for the ESP32 and logic [B].
- INA260 measures input voltage and current (integrated 2 mΩ shunt, up to 15 A) [S/I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | ASIC | Bitmain BM1366 | [S] |
| REQ-2 | Controller | ESP32-S3-WROOM-1 | [S] |
| REQ-3 | Core regulator | TPS40305 buck from 5 V, DS4432U+ trim 0.04-2.4 V | [S] |
| REQ-4 | Power monitor | INA260 on input | [S] |
| REQ-5 | Fan and temperature | EMC2101 PWM fan control and tach; its temperature sensing as close to the ASIC as possible | [S] |
| REQ-6 | Cooling | 40 × 40 mm heatsink on the ASIC plus 5 V fan, mandatory | [S] |
| REQ-7 | Input | 5 V DC only, 15 W | [S] |
| REQ-8 | Fab | 4 layers, 6 mil trace/space, 0.3 mm holes, 1 oz outer / 0.5 oz inner | [S] |

## 5. What we care about (in priority order)
1. ASIC core power: ~10 A low-voltage path from the TPS40305 power stage (MOSFETs/inductor) to the BM1366 core pins;
   loop and plane resistance set droop and loss; hot loop of the buck compact; decoupling at the ASIC [S/I].
2. Heat: the BM1366 dissipates most of the 15 W into a top heatsink; the buck stage also warms; the EMC2101 sensing
   must see the ASIC temperature (stated) [S/I].
3. Feedback/trim accuracy: the DS4432 current output into the buck's feedback node is a high-impedance analog node,
   keep it away from the switch node [I].
4. ASIC clock and serial: 25 MHz oscillator to CLKI, UART (RI/RO, CI/CO) to the ESP32 through level shifting (TXB0104)
   [B/I].
5. RF: ESP32-S3 module antenna at the board edge with keep-out; away from the buck switch node [I].
6. Input current sense: INA260 in the 5 V input path, ~3 A [S/I].

## 6. Constraints
- 4-layer, 6 mil / 0.3 mm process, stated copper weights [S].
- Mounting for a 40 × 40 mm heatsink and fan over the ASIC [S].
- Two-sided stencils (parts on both sides) [S].

## 7. Parts
- Required or named by the source: BM1366, ESP32-S3-WROOM-1, TPS40305, DS4432U+, INA260, EMC2101, SSD1306 OLED module [S].
- Used by the reference board (free to change): MCP1824 (1.8 V, 0.8 V), RT9080-33, TXB0104, 25 MHz oscillator,
  32.768 kHz crystal, GCT USB4105, Würth barrel jack [B].

## 8. Open questions and assumptions
- Core voltage and current at the nominal operating point (~1.2 V, ~10 A assumed) [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 56.54 × 99.76 mm, 137 footprints, 93 nets; 15 resistors, 48 capacitors, 1 inductor [B].
