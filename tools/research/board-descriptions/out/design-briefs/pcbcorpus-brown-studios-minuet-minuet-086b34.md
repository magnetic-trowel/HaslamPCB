# Minuet fan controller: brushless-motor and home-automation upgrade board for a MAXXAIR Maxxfan

Corpus id: `pcbcorpus-brown-studios-minuet-minuet-086b34` · Source: https://github.com/brown-studios/minuet @ `1e43aa3df01b` (CERN-OHL-W-2.0) · Evidence: rich

## 1. Goal
A replacement controller for MAXXAIR Maxxfan roof vents in campervans, RVs and trucks: it drives a quieter brushless
fan motor, keeps the lid motor, IR remote and wired wall controls working, and adds home-automation control through
ESPHome on an ESP32-C3 [S]. Accessories (light ring, cover sensor, QWIIC sensors, expansion port) plug in [S]. Success:
installs with hand tools in place of the original board, runs quietly, and works with original controls [S].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| 12 V input | in | vehicle 12 V | 12 V nominal (~10-15 V vehicle) [I], few A | JST VH 2-pin | [S/B] |
| BLDC fan motor | out | 3-phase A/B/C, sensorless FOC (MCF8316D) | 12 V, up to ~3-8 A peak [I] | JST VH 3-pin | [B] |
| Lid motor | out | brushed DC, H-bridge (DRV8876) with current limit (IPROPI) | 12 V, ~1-3.5 A [I] | JST XH 2-pin | [B] |
| IR receiver | in | original remote (TSOP39238, 38 kHz) | 3.3 V | on board | [S/B] |
| Wall control | in | original 4-key and 6-key wired wall controls | low-voltage key lines | MTJ-889X1 and MTJ-669X1 modular jacks | [S/B] |
| USB-C | bidirectional | ESP32-C3 USB (programming, console) | USB 2.0 FS, 90 Ω | USB-C | [B] |
| QWIIC | bidirectional | I2C sensors | 3.3 V | JST SH 4-pin | [S] |
| Expansion port | bidirectional | 12 V, 3V3, UART, I2C, GPIO, reset/boot, lock | — | 2x8 socket and 1x8 header | [S/B] |
| Rain / thermistor sensors, LEDs | in/out | RSEN, RTHR, LED_AUTO, LED_RAIN | — | JST XH | [B] |
| Buttons | in | reset, boot | — | 2 tactile | [B] |

## 3. Power
- 12 V input; 3.3 V for ESP32-C3 and logic from a buck (1 inductor; MCF8316D integrates a buck regulator usable for
  3.3 V) [B/I].
- MCF8316D integrates the 3-phase power stage (~8 A peak), charge pump (CPH/CPL, VCP) and current sensing [B/I].
- DRV8876 lid H-bridge with current-limit setting (silk "LID MOTOR CURRENT LIMIT") [B].
- TCA9555 I/O expander (XIO0-15) for wall-control keys and LEDs; LMV331 comparator for a sensor threshold [B/I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Fan motor | brushless DC replacement motor | [S] |
| REQ-2 | Compatibility | original IR remote and wired wall controls | [S] |
| REQ-3 | Controller | ESP32 (ESPHome firmware) with Wi-Fi | [S] |
| REQ-4 | Accessories | light ring, cover sensor, QWIIC I2C, expansion port | [S] |
| REQ-5 | Install | fits the Maxxfan in place of the original board, hand tools only | [S] |

## 5. What we care about (in priority order)
1. Motor power paths: 12 V into MCF8316D and DRV8876 with bulk capacitance close; phase outputs and lid motor
   currents in wide copper; heat from both drivers' exposed pads into copper on a 2-layer board [B/I].
2. Integrated buck switch node and charge pump of the MCF8316D: noise sources near the ESP32 and IR receiver [I].
3. Wi-Fi: ESP32-C3-WROOM-02 antenna at the board edge with keep-out; the fan housing may be metal [I].
4. IR receiver: needs a clear optical path and a clean supply (TSOP is sensitive to supply ripple) [I].
5. Wall-control and sensor lines leave the board over long wires: ESD/filtering at the jacks [I].
6. USB 2.0 FS pair 90 Ω [B/I].

## 6. Constraints
- Board must fit the Maxxfan housing in place of the original controller; outline and connector positions follow
  the fan (board is a 79 mm square) [S/B].
- Vehicle 12 V environment [S].

## 7. Parts
- Required or named by the source: ESP32 module running ESPHome, QWIIC connector [S].
- Used by the reference board (free to change): ESP32-C3-WROOM-02, TI MCF8316D BLDC driver, TI DRV8876 H-bridge,
  TCA9555 expander, LMV331, TSOP39238 IR receiver, GCT USB-C, JST VH/XH/SH connectors, MTJ modular jacks [B].

## 8. Open questions and assumptions
- BLDC motor current and power rating [A]. Light-ring accessory current [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 79.0 × 79.0 mm, 88 footprints, 85 nets; 28 resistors, 23 capacitors, 1 inductor, 2 diodes, 1
transistor; silk labels for lid motor current limit, 4- and 6-key wall control and expansion pinout [B].
