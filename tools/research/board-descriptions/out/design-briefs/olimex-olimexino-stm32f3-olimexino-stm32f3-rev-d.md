# Olimex OLIMEXINO-STM32F3: industrial-temperature Arduino-style STM32F303 board with CAN, USB and LiPo charger

Corpus id: `olimex-olimexino-stm32f3-olimexino-stm32f3-rev-d` · Source: https://github.com/OLIMEX/OLIMEXINO-STM32F3 @ `0284b217ba39` (CERN-OHL-S-2.0) · Evidence: partial

## 1. Goal
A general-purpose microcontroller development board programmable from the Arduino IDE, built around an STM32F303
(Cortex-M4) with CAN and USB, rated for industrial temperature -40 to +85 °C [S]. Users are hobbyists and industrial
developers who want Arduino shield compatibility plus CAN bus and battery operation [S/I]. Success: runs from an
external DC supply, USB or a LiPo cell (which it charges), talks CAN and USB, and accepts Arduino shields and UEXT
modules [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| DC jack | in | external supply VIN_PWR | ~9-30 V [A, confirm regulator limit] | barrel jack | [B] |
| USB | both | USB 2.0 FS device + 5 V | 12 Mbit/s, 90 Ω | micro-USB | [B] |
| LiPo battery | both | single cell +BATT, charged | 3.0-4.2 V | 2-pin DW02R battery connector | [B] |
| Coin cell | in | backup cell (CR2016/CR2032 holder), likely for the MCU RTC/VBAT domain [I] | 3 V | through-hole coin-cell holder | [B] |
| CAN | both | CAN bus | up to 1 Mbit/s, 120 Ω, optional terminator (R4 120 Ω) | 3-pin 3.5 mm terminal (CAN1) | [S/B] |
| Arduino headers | both | D0-D37, A0-A5, SPI, I2C, UART | 3.3 V I/O | Arduino shield headers + extension | [B] |
| UEXT | both | UART, I2C, SPI, 3.3 V | 3.3 V | 2x5 box header | [B] |
| microSD | both | storage via SPI (D25_MMCCS) | 3.3 V | microSD socket | [S/B] |
| SWD/JTAG | in | debug | 3.3 V | 2x5 1.27 mm | [B] |
| Buttons, LEDs | in/out | reset, user (BOOT0/WAKE), LED1/LED2 | — | side switches | [B] |

## 3. Power
- VIN_PWR through BL9342 buck (high-voltage input, ~1 A class [A]) to 5 V; EN pin clamped by a 3.6 V Zener (D6) [S/B].
- 5 V from USB or buck; ME6210 LDO to +3.3V; +3.3VA filtered analog supply for the MCU ADC (GNDA split) [B].
- BL4054B-42 linear Li-ion charger (4.2 V, up to ~500 mA [A]) from 5 V into +BATT; battery feeds the 3.3 V regulator
  when external power is absent (FET1 path) [B/S].
- VIN also routed to the Arduino VIN pin [S].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | MCU | STM32F303RCT6 (alternate GD32F303RCT6) | [S] |
| REQ-2 | Temperature range | -40 to +85 °C | [S] |
| REQ-3 | Interfaces | CAN, USB | [S] |
| REQ-4 | Programming | Arduino IDE | [S] |
| REQ-5 | Form | Arduino shield headers, 68.58 × 53.34 mm | [B] |

## 5. What we care about (in priority order)
1. Buck converter: switch node, input cap, inductor loop from VIN; keep noise away from the analog supply +3.3VA and
   ADC inputs A0-A5 [I].
2. Analog ground and supply (GNDA, +3.3VA) for the MCU ADC: separate filtering, single tie to GND [B/I].
3. CAN transceiver (SIT1050T) differential pair to the connector with termination and ESD [B/I].
4. USB FS pair (90 Ω, short) with ESD at the connector [I].
5. Battery charger dissipation ((V_in - V_bat) × I) next to the cell connector [I].
6. 8 MHz crystal close to the MCU, guarded [I].

## 6. Constraints
- Arduino form factor and header positions (shield compatible) [S/I]; size 2.7 × 2.1 in stated on the silk [B].
- Two-layer board stated on the silk ("2 Layers PCB") [B].
- CE and RoHS marked; industrial temperature components [S].

## 7. Parts
- Required or named by the source: STM32F303RCT6 or GD32F303RCT6 [S].
- Used by the reference board (free to change): SIT1050T CAN transceiver, BL9342 buck, ME6210 LDO, BL4054B-42
  charger, 8 MHz crystal, micro-USB, UEXT box header, TFC-09 microSD socket, DW02R LiPo connector, CR2032 coin-cell
  holder, 3× WPM2015 P-MOSFETs, 3.5 mm CAN terminal block, barrel jack [B/S].

## 8. Open questions and assumptions
- Maximum DC jack input voltage and charger current [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 68.54 × 53.34 mm, 117 footprints, 100 nets; 37 resistors, 24 capacitors, 1 inductor, 9 diodes,
1 transistor; title OLIMEXINO-STM32F3 rev D [B].
