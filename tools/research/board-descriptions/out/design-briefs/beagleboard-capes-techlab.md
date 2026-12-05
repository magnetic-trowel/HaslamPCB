# PocketBeagle TechLab Cape: educational I/O add-on board for PocketBeagle

Corpus id: `beagleboard-capes-techlab` · Source: https://github.com/beagleboard/capes @ `5c7c21154fd4` (CC-BY-SA-4.0) · Evidence: thin

## 1. Goal
The upstream text only points to an external page [S]. From its parts and silkscreen, this is a teaching cape that
plugs onto a PocketBeagle and gives students ready-made peripherals: RGB LED, buzzer, two buttons, light sensor,
accelerometer, 7-segment display driven by an SPI GPIO expander, a USB-serial console, a USB host port and a mikroBUS
socket for click boards [B/I]. Success: every peripheral works on the PocketBeagle pins printed on the silk [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| PocketBeagle headers P1/P2 | bidirectional | all cape signals and power | 3.3 V logic, 1.8 V analog inputs | 2 × 2x18 2.54 mm headers | [B] |
| USB-C (console) | bidirectional | FT230X USB-serial to UART0 | USB 2.0 full speed | USB-C receptacle | [B] |
| USB host | out | PocketBeagle USB1 host port with switched VBUS | USB 2.0 HS 90 Ω, 5 V current-limited | USB-A or similar (292303-1) [A] | [B] |
| mikroBUS | bidirectional | click-board socket: AN, PWM, RST, INT, SPI, UART, I2C | 3.3 V | mikroBUS socket | [B] |
| Grove-style / JST | bidirectional | UART (JST-RX/TX), I2C | 3.3 V | JST SH 3-pin, 1 mm 4-pin | [B] |
| Battery | in | +BATT for the PocketBeagle | Li-Po 3.7 V [A] | JST PH 2-pin | [B] |
| On-board peripherals | — | RGB LED, buzzer, 2 buttons, light sensor, MMA8453Q accelerometer, 7-segment LEDs, EEPROM | — | — | [B] |

## 3. Power
- 3.3 V and VIN/VOUT from the PocketBeagle; TPS2051 current-limited switch for USB host VBUS; TPD4S012 USB ESD [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Host | PocketBeagle cape (P1/P2 headers) | [B] |
| REQ-2 | Cape ID | CAT24C32 EEPROM with address straps | [B] |
| REQ-3 | Peripheral pin map | as printed on the silkscreen | [B] |

## 5. What we care about (in priority order)
1. Mechanics: header positions fixed by the PocketBeagle; mikroBUS and connectors at the edges [I].
2. USB: host-port pair (USB1.D±, 90 Ω) and console pair, ESD at connectors [I].
3. Analog: light sensor into a 1.8 V ADC input (AIN0) — keep away from LED/buzzer switching [I].

## 6. Constraints
- Plugs onto PocketBeagle [B].

## 7. Parts
- Used by the reference board (free to change): MMA8453Q, FT230XQ, MCP23S18, SN74LV4053A, CAT24C32, TPS2051C,
  TPD4S012 [B].

## 8. Open questions and assumptions
- Purpose inferred from parts and silk; confirm from bbb.io/techlab [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 111.5 × 55.75 mm, 103 footprints, 156 nets [B].
