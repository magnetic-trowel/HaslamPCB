# Oasis terrarium control board v0.3: ESP32-C3 controller for LED light, mister and fan of a smart terrarium

Corpus id: `pcbcorpus-justbuchanan-oasis-pcb` · Source: https://github.com/justbuchanan/oasis @ `3462f162f80e` (Apache-2.0) · Evidence: partial

## 1. Goal
The controller of Oasis, an open-source, mostly 3D-printed smart terrarium for humidity-loving plants [S]. It drives
high-power LED lighting, an ultrasonic-style mister and airflow fans, reads a temperature/humidity sensor, and offers
Wi-Fi control from a phone or computer [S]. Success: reliable dimmable lighting and misting from one DC supply,
stable Wi-Fi, and a board that fits the round enclosure (~8" diameter) [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| DC input | in | main power (+18V net) | 18 V (from net name), current not stated | barrel jack | [B/A] |
| LED light | out | high-power LED (led_P/led_N), PWM | 18 V class, current not stated (several W) | wires/pads | [S/B/A] |
| Mister | out | mister on/off (mist_ctl) | supply level | wires/pads | [S/B] |
| Fan | out | fan PWM/on-off (fan1_ctl) | supply level | wires/pads | [S/B] |
| Sensor | bidirectional | I2C temperature/humidity sensor | 3.3 V | 1×4 header | [S/B] |
| USB | bidirectional | programming / serial (usb_dplus/dminus) | ESP32-C3 native USB, 12 Mbit/s | micro USB | [B] |
| Wi-Fi | RF | 2.4 GHz | module PCB antenna | ESP32-C3-WROOM-02 | [S/B] |

## 3. Power
- 18 V DC input [B/A]; LMR54406 buck (up to 36 V in, 0.6 A, ~1.1 MHz; confirm) to +3.3 V for the ESP32-C3 [B/I].
- Loads switched by MOSFETs driven by an IX4427 dual low-side gate driver (fast, high-current gate drive for PWM
  dimming) [B/I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Functions | high-power LED lighting, mister, fans, temp/humidity sensing, Wi-Fi | [S] |
| REQ-2 | MCU / radio | ESP32-C3 (esp-rs firmware) | [S/B] |
| REQ-3 | Assembly | orderable fully assembled from JLCPCB | [S] |

## 5. What we care about (in priority order)
1. LED and load switching: MOSFET switches for LED (PWM), mister and fan at supply voltage; gate drive loops short,
   load currents returned directly to the input [I].
2. Wi-Fi module antenna at a board edge with copper keep-out; humid enclosure detuning is a further risk [I].
3. Buck converter switch node compact, away from the antenna [I].
4. Inductive loads (fan, mister) need flyback/clamp paths [I].

## 6. Constraints
- Fits inside the 3D-printed terrarium (~8" diameter, ~13" tall) [S].
- Assembled by JLCPCB (parts from their catalogue) [S].

## 7. Parts
- Required or named by the source: none beyond ESP32 class Wi-Fi [S].
- Used by the reference board (free to change): ESP32-C3-WROOM-02, LMR54406 buck, IX4427 gate driver, 2 MOSFETs,
  micro USB, barrel jack [B].

## 8. Open questions and assumptions
- LED power and current, mister type and current [A].
- Input voltage tolerance [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 35.93 × 65.0 mm, 45 footprints, 43 nets; 13 resistors, 4 capacitors, 2 inductors, 2 transistors;
silk "Terrarium Control Board v0.3" [B].
