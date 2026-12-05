# AVR LoRa node (0805): AVR128DB28 + RFM95 low-power IoT board with solar/NiMH option

Corpus id: `pcbcorpus-tomtor-stm32-rfm95-pcb-avr-lora-805` · Source: https://github.com/tomtor/STM32-RFM95-PCB @ `5bc3abfc7faf` (GPL-3.0-only) · Evidence: partial

## 1. Goal
A small board for building battery- or solar-powered LoRa/LoRaWAN IoT nodes from an AVR128DB28 microcontroller and an
RFM95 radio module, programmed with Arduino LMIC or RadioLib [S]. Most parts are optional so a builder can populate a
minimal node [S]. Success: years of battery life with µA sleep current, reliable LoRa link through an SMA antenna [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Battery | in | NiMH or other cell(s) | ~2.4-6 V [A] | 1x2 2.54 mm | [S/B] |
| Solar | in | panel charging NiMH via Schottky | panel voltage [A] | 1x2 2.54 mm | [S] |
| Antenna | RF | LoRa 868/915 MHz | 50 Ω, up to +20 dBm (RFM95HW) [I] | SMA vertical | [B/I] |
| GPIO rows | bidirectional | MCU ports A, C, D, F, UPDI, I2C | 3.3 V | 2× 1x14 2.54 mm | [B] |
| LED | out | indicator | — | 1 LED | [S] |

## 3. Power
- Battery through MCP1700 3.3 V LDO (1-2 µA quiescent) [S]; solar panel charges NiMH through a Schottky diode [S].
- Battery voltage divider to the ADC [S]. RFM95 transmit peaks ~120 mA at +20 dBm [I]; bulk capacitor at the radio [I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | MCU | AVR128DB28 | [S] |
| REQ-2 | Radio | RFM95(W) LoRa module | [S] |
| REQ-3 | Regulator | MCP1700, ~1 µA idle | [S] |
| REQ-4 | Clocks | optional 32.768 kHz and 24 MHz crystals | [S] |
| REQ-5 | Optional | I2C 4.7 k pull-ups, LED, battery divider, solar Schottky | [S] |
| REQ-6 | Variants | 0805 and 1206 passive sizes | [S] |

## 5. What we care about (in priority order)
1. RF: 50 Ω trace from the RFM95 ANT pin to the SMA, short, with a continuous ground under it and ground stitching
   [I].
2. Sleep current: divider and pull-ups high-value or switchable; no leakage paths [S/I].
3. Radio supply: low-impedance 3.3 V at the module during TX bursts [I].
4. 32.768 kHz crystal short and guarded, away from the RF and SPI lines [I].

## 6. Constraints
- Two pin rows on 0.1 in pitch (breadboard/perfboard compatible) [B/I].

## 7. Parts
- Required or named by the source: AVR128DB28, RFM95, MCP1700, 32.768 kHz and 24 MHz crystals, Schottky diode [S].
- Used by the reference board (free to change): RFM95HW, Amphenol 132134 SMA, 0805 passives [B].

## 8. Open questions and assumptions
- LoRa band (868 vs 915 MHz) and battery chemistry/cell count [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 51.69 × 29.21 mm, 39 footprints, 37 nets; 5 resistors, 12 capacitors, 1 diode, 1 LED [B].
