# Reflow hot plate control board: STM32 PID controller for a 24 V IMS heatbed

Corpus id: `pcbcorpus-ikajdan-reflow-hot-plate-control-board` · Source: https://github.com/ikajdan/reflow-hot-plate @ `d010bf531b21` (MIT) · Evidence: rich

## 1. Goal
The control board of a hobby reflow-soldering hot plate [S]. It drives an IMS-PCB heatbed (up to 210 °C) from a
24 V, 5 A supply with PID control to ±5 °C, using a PT100 RTD and a K-type thermocouple for redundant sensing, and
offers an OLED/button front panel and USB CDC to a desktop app [S]. Success: follows a reflow profile within ±5 °C,
shuts off safely on over-temperature or faults [S].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| DC input | in | 24 V, 5 A supply, fused | 24 V | 6.5/2 mm barrel jack, power switch | [S/B] |
| Heatbed | out | PWM low-side switched heater | 24 V, up to ~5 A | two 5 mm pads | [S/B] |
| PT100 RTD | in | heatbed temperature (ADC) | ~100-180 Ω, 3-wire | JST XH 3-pin | [S/B] |
| Thermocouple | in | K-type via MAX6675 | µV/°C | JST XH 2-pin | [S/B] |
| Front panel | bidirectional | OLED (I2C), 4 buttons, 5 LEDs, buzzer | 3.3 V | Molex 10-pin | [S/B] |
| USB-C | bidirectional | USB CDC | USB 2.0 FS, 90 Ω | GCT USB4105 | [S/B] |
| Aux, SWD | — | expansion, debug | 3.3 V | 2x5, 1x6 headers | [B] |

## 3. Power
- 24 V in through a fuse [S]. LMR38010 buck (up to 60 V in, 1 A, ~400 kHz-2.2 MHz [I]) to +5 V, then TLV76133 LDO to
  +3.3 V for the MCU and analog [S/B]. VDDA separately filtered [B].
- Heater switched by an N-channel MOSFET with gate driven through an optocoupler (TLP183) [S/B].
- USB ESD by USBLC6-2 [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Supply | 24 V, 5 A external, fused | [S] |
| REQ-2 | Temperature range | heatbed to 210 °C | [S] |
| REQ-3 | Control accuracy | ±5 °C, PID | [S] |
| REQ-4 | Sensors | PT100 RTD on ADC; K thermocouple via MAX6675 (SPI) | [S] |
| REQ-5 | MCU | STM32F103 | [S] |
| REQ-6 | Safety | watchdog, over-temperature, over-current and short-circuit protection | [S] |
| REQ-7 | UI | OLED (I2C), buttons, LEDs; USB CDC | [S] |
| REQ-8 | Modularity | heatbed, control board, front panel separable | [S] |

## 5. What we care about (in priority order)
1. Heater current path: up to 5 A at 24 V PWM through the MOSFET and connector pads; wide copper on two layers, FET
   dissipation (R_DS(on) × I² plus switching) needs copper area [S/I].
2. RTD measurement: PT100 changes ~0.39 Ω/°C; MCP6N11 instrumentation amplifier gain stage; ±5 °C needs sense lines
   (IN+/IN−) routed as a pair, away from the heater PWM and buck switch node, with VDDA clean [B/I].
3. Thermocouple: µV-level signal into MAX6675; its cold-junction sensor must share the connector's temperature and
   stay away from warm parts (FET, buck) [I].
4. Buck converter: hot loop compact, SW node away from analog front end [I].
5. Isolation of the heater gate drive by an optocoupler [S/B].
6. USB pair 90 Ω with ESD at the connector [I].

## 6. Constraints
- Separate front panel connected by cable; 3D-printed front mask and gooseneck mount [S].

## 7. Parts
- Required or named by the source: STM32F103, N-channel power MOSFET, MAX6675, PT100, K thermocouple, OLED, USB-C,
  buck converter + linear regulator, fuse [S].
- Used by the reference board (free to change): STM32F103CBT6, LMR38010, TLV76133, MCP6N11, MCP6001, TLP183,
  USBLC6-2SC6, 8 MHz crystal, CUI PJ-063AH, JST XH, Molex 52808 [B].

## 8. Open questions and assumptions
- PWM frequency for the heater [A].
- Over-current sensing method (no shunt amplifier identified) [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 80.0 × 80.0 mm, 125 footprints, 92 nets; 35 resistors, 23 capacitors, 2 inductors, 4 diodes,
6 LEDs, 2 transistors [B].
