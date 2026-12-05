# Caffeinated AFTONSPARV: ESP32-C3 replacement controller for an IKEA AFTONSPARV planet lamp

Corpus id: `pcbcorpus-caffeinated-labs-caffeinated-aftonsparv-caffeinated-aftonsparv` · Source: https://github.com/caffeinated-labs/Caffeinated-AFTONSPARV @ `d154757c2b81` (CERN-OHL-S-2.0) · Evidence: partial

## 1. Goal
A small board that replaces the original controller inside the IKEA AFTONSPARV planet lamp so the lamp's RGB LEDs can
be run by open smart-home firmware (e.g. WLED) over Wi-Fi [S]. It runs from the lamp's 24 V supply, drives the red,
green and blue LED channels with PWM from an ESP32-C3, and keeps the lamp's front button as a boot/user button [S].
Users are smart-home hobbyists retrofitting the lamp [S]. Success: fits in the lamp, no part gets hot, LEDs dim
smoothly under WLED control [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| POWER +/- | in | lamp supply | 24 V DC | 2 solder pads/2.54 mm (wires soldered) | [S/B] |
| LED R, G, B, + | out | common-anode RGB LED strings, low-side PWM | 24 V, current per channel [A] (tens to hundreds of mA) | 4 solder pads/2.54 mm | [S/B] |
| USB | bidirectional | ESP32-C3 native USB (D+, D-, 3.3 V, GND) | USB FS; 3.3 V, never 5 V | 4 pads at 1.0 mm pitch on the edge next to 24 V input | [S/B] |
| UART/programming | bidirectional | TX, RX, EN, IO9, 3.3 V, GND | 3.3 V | Tag-Connect TC2030 | [S] |
| Button | in | IO9 (boot mode / user) | — | front tactile | [S] |
| Wi-Fi/BLE | RF | 2.4 GHz | module antenna | ESP32-C3-MINI-1 | [S/B] |

## 3. Power
- 24 V input → SY8201 synchronous buck → +3.3V for the ESP32-C3 (~350 mA Wi-Fi peaks) [B/I]; 24 V must be present to
  flash firmware [S]. 100 µF 35 V bulk input capacitor [S].
- The USB pads carry 3.3 V; plugging in a 5 V USB host supply damages the ESP32 [S].
- LED channels switched by three N-MOSFETs on GPIO4/5/6 [S/B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Fit | replaces the original AFTONSPARV board inside the lamp | [S] |
| REQ-2 | Supply | 24 V lamp supply | [S] |
| REQ-3 | MCU | ESP32-C3 (Wi-Fi), WLED-compatible | [S] |
| REQ-4 | LED drive | 3 PWM channels (R, G, B) on GPIO 4, 5, 6 | [S] |
| REQ-5 | Button | front button on IO9 | [S] |
| REQ-6 | Programming | Tag-Connect UART and USB pads | [S] |
| REQ-7 | Assembly | reflow/hot-air only, stencil recommended | [S] |

## 5. What we care about (in priority order)
1. Antenna: the module antenna needs a copper keep-out and must not be shielded by the lamp's metal parts [I].
2. Buck converter from 24 V: hot loop and switch node on a tiny board next to the antenna and MCU [I].
3. LED PWM current loops at 24 V: MOSFET switching edges and return paths away from the ESP32 [I].
4. 24 V vs 3.3 V separation at the edge where USB pads sit next to the 24 V input [S/I].

## 6. Constraints
- Outline fits the lamp housing and its screw positions [S/I]. Wires are soldered to the board [S].
- OSHW certified (DE000140) [S].

## 7. Parts
- Required or named by the source: ESP32-C3 module, Tag-Connect TC2030 [S].
- Used by the reference board (free to change): ESP32-C3-MINI-1, SY8201ABC, 3 transistors, YTS-C005 button [B].

## 8. Open questions and assumptions
- LED channel current and whether resistors limit it on the board [A]. SY8201 switching frequency (confirm from
  datasheet) [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 42.5 × 16.1 mm, 37 footprints, 44 nets; 14 resistors, 10 capacitors, 1 inductor [B].
