# Framework Microcontroller Expansion Card: SAMD21 dev board in a Framework laptop expansion card

Corpus id: `frameworkcomputer-expansioncards-microcontroller` · Source: https://github.com/FrameworkComputer/ExpansionCards @ `2904a95d60d4` (CC-BY-4.0) · Evidence: partial

## 1. Goal
A reference expansion card for the Framework Laptop that puts a small microcontroller development board (in the
spirit of Adafruit QT Py / Seeed Xiao) inside a card that plugs into the laptop's USB-C expansion bay [S/B]. Makers
use it as a built-in USB peripheral with GPIO, I2C, SPI and UART pins brought out [I]. Success: a 2-layer, USB 2.0
only design that any common fab/assembler can make, enumerates over USB-C, and fits the card shell [S].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| USB-C plug | both | USB 2.0 FS to the laptop + VBUS 5 V | 12 Mbit/s, 90 Ω | USB-C plug (Molex 105444), card edge | [S/B] |
| GPIO / analog | both | D0-D4, A0-A3, TX/RX, SPI, I2C | 3.3 V | 1x10 right-angle socket at the card's outer face; 2x06 header | [B] |
| Qwiic/STEMMA QT | both | I2C | 3.3 V | JST SH 4-pin | [B] |
| SWD | in | debug | 3.3 V | 2x5 1.27 mm | [B] |
| Reset button, RGB/addressable LED | in/out | reset; status LED (LED_IN/OUT) | — | — | [B] |

## 3. Power
- VBUS 5 V from the laptop; AP2112K-3.3 LDO (600 mA) to +3V3 for MCU and flash; TLV70036 3.6 V LDO for the LED (LED_EN)
  [B]. Load tens of mA [I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Host interface | USB 2.0 over USB-C plug | [S] |
| REQ-2 | Layers | 2-layer, basic fab and assembly | [S] |
| REQ-3 | Mechanical | Framework expansion card shell; extra solder pads beside the USB-C plug for strength | [S] |
| REQ-4 | MCU | ATSAMD21E18A with external SPI flash | [B] |

## 5. What we care about (in priority order)
1. Mechanics: board outline and USB-C plug position fixed by the expansion card shell; plug anchor pads for strength [S].
2. USB FS differential pair (90 Ω) from plug to MCU, short [I].
3. SPI flash (GD25Q16) and MCU decoupling [B/I].

## 6. Constraints
- Framework expansion card form factor; USB-C plug on one edge, I/O on the opposite (outer) face [S/I].
- Two layers [S].

## 7. Parts
- Used by the reference board (free to change): ATSAMD21E18A-M, GD25Q16 flash, AP2112K-3.3, TLV70036, Molex 105444
  USB-C plug, JST SH 4-pin, B3U reset switch [B].

## 8. Open questions and assumptions
- Corpus tag says RP2040 but the board uses a SAMD21; MCU choice is free [B/A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 26.0 × 30.0 mm, 34 footprints, 38 nets; 6 resistors, 8 capacitors, 1 diode, 1 LED; title
"Microcontroller Expansion Card", Framework Computer Inc [B].
