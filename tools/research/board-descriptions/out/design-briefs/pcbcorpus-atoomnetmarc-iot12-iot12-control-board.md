# IoT12 control board: network-connected controller for a T12-tip soldering iron

Corpus id: `pcbcorpus-atoomnetmarc-iot12-iot12-control-board` · Source: https://github.com/atoomnetmarc/IoT12 @ `1154267f2754` (Apache-2.0) · Evidence: partial

## 1. Goal
The control board of a home-built soldering station for Hakko T12 tips [S/I]. It measures the tip thermocouple
through instrumentation amplifiers and an ADC, heats the tip with a PWM-switched 24 V supply, reads a handle NTC and
shake (motion) sensor, and offers a 2.8" ILI9341 touch TFT, I2S audio and Wi-Fi through an ESP32 [S/B]. A separate
SAMD21 heater controller does the time-critical heating and safety [B/I]; power supply circuitry lives on another
board [S]. Success: accurate, fast tip temperature measurement, safe heating shut-off on faults, and fitting the
enclosure's bottom lid [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Iron connector | in/out | heater drive (IRON_+/-), thermocouple signal, NTC, shake switch | 24 V, heater up to ~2-3 A [I]; thermocouple µV-mV | JST XH 5/6-pin | [S/B] |
| Power | in | +24V, +5V, +3V3 from the power supply board | 24 V heater, 5/3.3 V logic | JST XH | [S/B] |
| TFT | out/in | ILI9341 SPI display and touch controller | 3.3 V SPI | 2x7 IDC / 19-pin socket | [S/B] |
| ESP32 module | — | Wi-Fi, main UI (ESP32_SCL/SDA, SPI flash) | 2.4 GHz | 2× 19-pin female headers (dev board) | [B] |
| SAMD21 breakout | — | heater controller (HEAT_PWM, HEAT_INT, HEAT I2C) | 3.3 V | module footprint | [B] |
| Audio | out | MAX98357 I2S amplifier to speaker | ~3 W class [I] | module | [B] |
| Expansion | bidirectional | EXP_D5/D7, I2C | 3.3 V | header | [S/B] |
| 24 V relay switch | out | 24V_ON switching | 24 V | relay (added V2.2) | [S] |

## 3. Power
- Rails come from a separate power supply PCB: +24V for the heater, +5V and +3.3V for logic [S/B].
- Heater switched by a MOSFET (GATE) under PWM; fuse F1 sized to 50% of the T12 tip's maximum current [S/B].
- MAX809S supervisor holds the ESP32 in reset when 3.3 V is low (slow supply rise locked it up) [S].
- 24 V input voltage measured by ADC after the fuse [S].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Tip temperature measurement | INA826 instrumentation amps into ADS1115; matched gain resistors; full-scale output under 1 V | [S/B] |
| REQ-2 | Over-temperature heater shut-down | microcontroller-based | [S] |
| REQ-3 | Display | 2.8" ILI9341 320×240 touch TFT header | [S] |
| REQ-4 | 24 V relay switching | yes | [S] |
| REQ-5 | SPI flash, expansion header | yes | [S] |
| REQ-6 | Board shape fits the bottom lid of the enclosure | — | [S] |

## 5. What we care about (in priority order)
1. Thermocouple / current-sense accuracy: µV-level signal shares the iron's wires with the heater; INA826 inputs,
   sense resistor Kelvin lines (NEAR_RSENSE_+/-) and the ADC ground (NEAR_ADC_GND) must stay out of the heater's
   24 V PWM return path [S/B/I].
2. Heater current path: 24 V through fuse, MOSFET and tip, ~2-3 A pulses; wide copper, short switching loop, flyback
   path [I].
3. Ground strategy: heater return vs measurement ground separated and joined at one point [B/I].
4. ESP32 antenna on the module: no copper beneath; away from the PWM heater switching [I].
5. I2S audio amp and SPI TFT are digital noise sources near analog inputs [I].
6. ESD on the iron handle (ESD net to ground) [B].

## 6. Constraints
- Shaped to fit the bottom lid of the enclosure [S]; 2-layer, mixed SMD 0805 and through-hole, hand-assembled [S/B].

## 7. Parts
- Required or named by the source: INA826 instrumentation amplifiers, ILI9341 TFT, MAX809S, SPI flash [S].
- Used by the reference board (free to change): INA826AID ×2, ADS1115IDGS, MAX809S, W25Q64FV, MAX98357 module,
  SAMD21 breakout, ESP32 dev module, JST XH connectors, 2x7 IDC [B].

## 8. Open questions and assumptions
- T12 tip heater current (~2-3 A at 24 V) and fuse value [A].
- Matched-resistor tolerance for the instrumentation amp gain [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 99.06 × 69.85 mm, 73 footprints, 98 nets; 34 resistors, 9 capacitors, 7 diodes, 1 LED,
2 transistors; title block "IoT12 Control Board V2.2"; silk dated 2022-12-20 [B].
