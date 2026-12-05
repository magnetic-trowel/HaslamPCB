# ORBIT: battery-powered STM32F030 board with Li-ion charger and USB-UART programming

Corpus id: `pcbcorpus-mohamedboubaker-battery-powered-stm32-board-with-usb-orbit` · Source: https://github.com/mohamedboubaker/Battery-Powered-STM32-Board-With-USB @ `a33a81c91991` (MIT) · Evidence: partial

## 1. Goal
A small STM32 development board that runs from a single Li-ion cell, charges it from USB, and is programmed over USB
through a CP2102 USB-UART bridge [S]. Success: the board runs across the full battery voltage range with a stable 3.3 V
rail, charges safely, and boots from the UART bootloader over USB [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| USB | bidirectional / in | 5 V charging, UART bridge | USB 2.0 FS, 90 Ω diff | USB connector | [S/B] |
| Battery | in | +BATT single Li-ion cell | 3.0-4.2 V | connector/pads [I] | [S/B] |
| West / East headers | bidirectional | GPIO, I2C, USART, SWD | 3.3 V | 2 × 1x8 2.54 mm | [B] |
| Buttons, LEDs | in/out | reset, user; 2 user LEDs + charge [I] | — | tactile, LEDs | [B] |

## 3. Power
- MCP73831-class linear charger (MCP73031 on board) from VBUS to +BATT, 4.2 V [S/B].
- TPS63802 buck-boost from +BATT (or VBUS path) to +3.3V, ~2 A class, ~2.5 MHz [B/I] (keeps 3.3 V above and below cell voltage).
- AT24C128 EEPROM, STM32F030 8 MHz HSE crystal [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | MCU | STM32 (STM32F030C8 on board) | [S/B] |
| REQ-2 | Charger | MCP73831 single-cell Li-ion | [S] |
| REQ-3 | USB programming | CP2102 USB-UART | [S] |

## 5. What we care about (in priority order)
1. Buck-boost converter: hot loops on both input and output sides, inductor and switch nodes away from the 8 MHz crystal [I].
2. Charger dissipation: (VBUS − VBAT) × I_charge, ~0.5 W at 500 mA; charger needs copper for heat [I].
3. USB D+/D- 90 Ω to the CP2102 [B/I].

## 6. Constraints
- Two 1x8 headers (west/east) on opposite sides, breadboard-style [B/I].

## 7. Parts
- Required or named by the source: MCP73831, CP2102, STM32 [S].
- Used by the reference board (free to change): STM32F030C8T6, TPS63802, AT24C128C, 8 MHz crystal [B].

## 8. Open questions and assumptions
- Charge current setting [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 50.0 × 50.0 mm, 53 footprints, 90 nets; 12 resistors, 18 capacitors, 1 inductor, 3 LEDs [B].
