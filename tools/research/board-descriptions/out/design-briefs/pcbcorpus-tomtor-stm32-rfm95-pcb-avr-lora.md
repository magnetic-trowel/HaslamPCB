# AVR-LORA: low-power AVR128DB28 + RFM95 LoRa IoT node with solar/battery input

Corpus id: `pcbcorpus-tomtor-stm32-rfm95-pcb-avr-lora` · Source: https://github.com/tomtor/STM32-RFM95-PCB @ `5bc3abfc7faf` (GPL-3.0-only) · Evidence: rich

## 1. Goal
A small board for building battery- or solar-powered LoRaWAN IoT nodes: an AVR128DB28 microcontroller with an
RFM95 LoRa module, programmed with Arduino (LMIC, RadioLib) [S]. Most parts are optional so the node can be built
minimal [S]. Success: months of operation on batteries with µA sleep current, reliable LoRa links [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Antenna | RF | LoRa 868/915 MHz | up to +20 dBm (RFM95HW), 50 Ω | SMA vertical | [B/I] |
| Battery | in | NiMH or other cells | ~2.4-4.5 V [A] | 2-pin header | [S/B] |
| Solar | in | panel charging NiMH via Schottky | few V | 2-pin header | [S/B] |
| GPIO headers | bidirectional | ports A, C, D, F, UPDI programming | VCC level | 2× 1x14 headers | [B] |
| I2C | bidirectional | sensors, optional 4.7 kΩ pull-ups | — | headers | [S] |

## 3. Power
Battery (charged from solar through a Schottky) to an MCP1700 3.3 V LDO (1 µA quiescent) [S]. A divider measures
battery voltage [S]. RFM95 TX draws ~120 mA peak [I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | MCU | AVR128DB28 | [S] |
| REQ-2 | Radio | RFM95(W) LoRa module | [S] |
| REQ-3 | Regulator | MCP1700, 1 µA idle | [S] |
| REQ-4 | Clocks | optional 32.768 kHz and 24 MHz crystals | [S] |
| REQ-5 | Options | LED, I2C pull-ups, Schottky solar charging, battery divider; 0805 and 1206 variants | [S] |

## 5. What we care about (in priority order)
1. Sleep current: µA budget; divider and pull-ups sized or switched to avoid drain [S/I].
2. RF: 50 Ω line from RFM95 ANT pin to the SMA, short, over ground [I].
3. TX current peaks: bulk capacitance at the radio so the LDO drop-out is not reached at low battery [I].
4. 32.768 kHz crystal for low-power RTC wake: short, guarded [S/I].

## 6. Constraints
- 2-layer hobby fab (Aisler) [S]; parts in 0805 or 1206 variants [S].

## 7. Parts
- Required or named by the source: AVR128DB28, RFM95(W), MCP1700, Schottky diode [S].
- Used by the reference board (free to change): RFM95HW, MCP1700-3302E SOT-23, 24 MHz and 32.768 kHz crystals,
  Amphenol vertical SMA [B].

## 8. Open questions and assumptions
- Repo also has an STM32 variant; this file is the AVR board [S/B]. Band (868 vs 915 MHz) [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 51.69 × 29.21 mm, 39 footprints, 37 nets; 5 resistors, 12 capacitors, 1 diode, 1 LED [B].
