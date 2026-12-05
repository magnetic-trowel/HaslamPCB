# Minuet: brushless-motor and home-automation controller upgrade for the MAXXAIR Maxxfan roof vent

Corpus id: `pcbcorpus-brown-studios-minuet-minuet` · Source: https://github.com/brown-studios/minuet @ `1e43aa3df01b` (CERN-OHL-W-2.0) · Evidence: rich

## 1. Goal
A replacement controller for MAXXAIR Maxxfan roof fans in campervans, RVs and trucks: it drives a quieter brushless
fan motor instead of the original brushed one, adds home-automation control (ESPHome on an ESP32-C6), and keeps the
original IR remote and wired wall controls working [S]. It also runs the lid motor, reads the rain sensor, and offers
a QWIIC port and an expansion port for accessories (light ring, vent-cover sensor) [S/B]. Installed by owners with
hand tools, reversible [S]. Success: quiet, reliable fan and lid control from the 12 V vehicle supply, all original
controls working, wireless integration [S].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| 12 V input | in | vehicle 12 V | ~10-15 V, a few amps [A] | JST VH 2-pin (3.96 mm) | [S/B] |
| BLDC fan motor | out | 3-phase A/B/C | 12 V, sensorless FOC, ~1-3 A [A] | JST VH 3-pin | [B] |
| Lid motor | out | brushed DC motor, both directions | 12 V, ~1 A class [A] | 2-pin JST XH ("LID MOTOR") | [B] |
| Rain sensor | in | RAIN+/RAIN- | resistive/contact sensor | JST XH | [B] |
| IR receiver | in | original remote | 38 kHz IR | TSOP39238 on board | [S/B] |
| Wall control | in | 6-key wired wall control | low-voltage keypad | modular jack (MTJ) | [S/B] |
| QWIIC | bidirectional | I2C sensors | 3.3 V | JST SH 4-pin | [S/B] |
| Expansion port | bidirectional | 12 V, 3.3 V, I2C, UART, GPIO, ID, reset/boot | — | 2x8 socket + 1x8 header | [S/B] |
| USB-C | bidirectional | ESP32-C6 USB serial/JTAG, programming | USB 2.0 FS, 90 Ω | USB-C | [B] |
| Wi-Fi / BLE / Thread | RF | home automation | 2.4 GHz | ESP32-C6-MINI module (PCB antenna or U.FL) | [S/B] |
| Buttons | in | boot, reset | — | 2× EVQ-P7 | [B] |

## 3. Power
- 12 V vehicle supply (12V_IN → +12V through protection) [B]; vehicle supplies see load dump and reverse polarity,
  so input protection is needed [I].
- MCF8316D integrated sensorless FOC BLDC driver (integrated FETs, ~4.5-35 V, ~8 A peak; it includes a buck that can
  supply 3.3 V and a charge pump CPH/CPL/VCP) [B/I]; confirm whether its buck feeds +3.3V [A].
- DRV8876 brushed H-bridge (up to 37 V, ~3.5 A peak) for the lid motor [B/I].
- One inductor: a 3.3 V buck for the ESP32-C6 and logic [B/I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Fan motor | brushless DC | [S] |
| REQ-2 | Wireless / firmware | ESP32-C6, ESPHome | [S/B] |
| REQ-3 | Retain original controls | IR remote, wired wall control | [S] |
| REQ-4 | Accessories | light ring, cover sensor via expansion port; QWIIC | [S] |
| REQ-5 | Compatibility | MAXXAIR Maxxfan models, reversible install | [S] |
| REQ-6 | Supply | 12 V vehicle | [B] |

## 5. What we care about (in priority order)
1. BLDC motor drive: MCF8316D phase outputs and its V+ bulk/ceramic capacitance form the commutation loop; motor
   current sets copper; the driver's exposed pad is its heat path [I].
2. Heat: motor driver and lid H-bridge dissipate in a closed fan housing at cabin/roof temperatures (vehicle roof
   can exceed 60 °C [A]) [I].
3. Vehicle supply robustness: reverse polarity, load dump, motor back-EMF on 12 V [I].
4. RF: ESP32-C6 antenna keep-out at the board edge, away from the motor wiring [I].
5. IR receiver: TSOP39238 needs a clean supply (RC filter) and a line of sight to the fan's IR window [I].
6. Charge-pump and buck switch nodes near the IR receiver and the radio [I].
7. USB 2.0 FS pair (90 Ω) [B].

## 6. Constraints
- Board fits inside the Maxxfan housing in place of the original controller; connector positions follow the fan's
  wiring [S/I].
- Hand-tool installation; connectors are keyed plug-in types [S/B].

## 7. Parts
- Required or named by the source: ESP32-C6 (ESPHome) [S].
- Used by the reference board (free to change): ESP32-C6-MINI-1/U, MCF8316D, DRV8876PWP, TCA9555 I/O expander,
  TSOP39238, GCT USB4105 USB-C, JST VH/XH/SH, MTJ modular jacks [B].

## 8. Open questions and assumptions
- Fan motor rated current and power [A].
- Whether the ESP32-C6 uses the on-module antenna or an external one (MINI-1/U variant) [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 79.0 × 79.0 mm, 103 footprints, 96 nets; 25 resistors, 29 capacitors, 1 inductor, 9 diodes,
2 transistors; silk "LID MOTOR", "6 KEY WALL CONTROL", "EXPANSION BOARD" [B].
