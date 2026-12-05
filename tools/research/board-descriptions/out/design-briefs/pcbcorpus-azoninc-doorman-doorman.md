# Doorman S3: ESP32-S3 gateway between a 2-wire TCS/Koch intercom bus and home automation

Corpus id: `pcbcorpus-azoninc-doorman-doorman` · Source: https://github.com/AzonInc/Doorman @ `fdec5c030e77` (GPL-3.0-only) · Evidence: rich

## 1. Goal
Connect a TCS or Koch 2-wire intercom (and rebranded Niko, Scantron, older Jung systems) to a home automation
platform such as Home Assistant over Wi-Fi [S]. The device listens to and sends TC:BUS telegrams, can monitor the
voltage of older analog intercoms, and has a relay to simulate button presses for door openers or lights [S].
Success: decodes and sends bus messages reliably without disturbing the intercom, powered from the bus or USB, in a
small enclosure behind the intercom [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Intercom bus (BUS_WIRE1/2) | both | 2-wire bus, power + data (current-modulated) | 14-24 V DC (+24V bus) | 9-pin 2.54 mm terminal | [S/B] |
| Relay output (RELAY_WIRE1/2) | out | solid-state relay contact | up to 40 V, 2.5 A | same terminal | [S/B] |
| Analog input ADC_IN | in | voltage monitoring of older intercoms | up to ~24 V [A] | same terminal | [S/B] |
| External power / GPIO IO40, IO41 | both | optional supply, expansion | — | same terminal | [B] |
| USB-C | both | power, flashing, logs | USB 2.0 FS (ESP32-S3 native) | USB-C | [B] |
| Wi-Fi / BLE | RF | home network | 2.4 GHz | ESP32-S3-WROOM-1 PCB antenna | [B] |
| Buttons, LEDs | in/out | reset, flash; red LED, RGB LED | — | — | [B] |

## 3. Power
- From the intercom bus (+24V Bus) or USB 5 V, diode-ORed [B/I].
- AP63203 synchronous buck (3.8-32 V in, 2 A, 1.1 MHz [I]) to +3.3V for the ESP32-S3 (Wi-Fi peaks ~350 mA) [B/I].
- Bus draw must stay within what the intercom supply allows [A].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Bus | 2-wire intercom bus 14-24 V DC, TCS / Koch (TC:BUS) | [S] |
| REQ-2 | Relay | up to 40 V, 2.5 A | [S] |
| REQ-3 | Voltage monitoring | analog input for older intercoms | [S] |
| REQ-4 | MCU | ESP32-S3 (WROOM-1 module) | [B] |
| REQ-5 | Integration | Home Assistant via ESPHome firmware | [S] |

## 5. What we care about (in priority order)
1. Bus interface: receive path (BUS_ANA comparator/ADC) and transmit path (BUS_TX transistor sinking bus current)
   share a 24 V line; the transmitter must not short the bus and the receiver needs a clean threshold [B/I].
2. Buck converter from up to 24 V+ (bus transients) with its hot loop and switch node away from the bus receiver and
   the module antenna [I].
3. Relay isolation: GAQY252 photo-MOSFET SSR contacts (40 V, 2.5 A) isolated from logic; contact traces sized for
   2.5 A [S/B/I].
4. ESP32-S3 module antenna at a board edge with copper keep-out [I].
5. USB FS pair (90 Ω) with ESD [I].

## 6. Constraints
- Small square board to fit the Doorman enclosure behind the intercom [B/I].
- All field wiring on one pluggable terminal strip [B].

## 7. Parts
- Used by the reference board (free to change): ESP32-S3-WROOM-1, AP63203WU buck, GAQY252G3S photo-MOSFET relay,
  HRO USB-C, KF128 9-pin terminal [B].

## 8. Open questions and assumptions
- Maximum current the board may take from the intercom bus [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 37.07 × 37.2 mm, 44 footprints, 59 nets; 9 resistors, 8 capacitors, 1 inductor, 4 diodes, 2 LEDs,
1 transistor [B].
