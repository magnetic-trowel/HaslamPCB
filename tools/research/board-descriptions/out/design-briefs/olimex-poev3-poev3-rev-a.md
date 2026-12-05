# Olimex POEv3: non-isolated IEEE 802.3af PoE powered-device module with 5 V output

Corpus id: `olimex-poev3-poev3-rev-a` · Source: https://github.com/OLIMEX/POEv3 @ `54c9b1e8d783` (Apache-2.0) · Evidence: partial

## 1. Goal
A small add-on module that extracts power from a Power-over-Ethernet cable (IEEE 802.3af) and delivers a regulated
5 V to a host board [S/B]. It is non-isolated, so it suits hosts whose ground may be tied to the PoE return [S/I].
Success: the module is detected and classified by any 802.3af PSE and supplies its rated 5 V output efficiently [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| PoE input | in | 802.3af power from data-pair centre taps and spare pairs (Spare1/Spare2) | 37-57 V, up to ~13 W at the PD | pads/pins to host's magnetics and RJ45 | [S/B/I] |
| +5VP out | out | regulated 5 V | ~2 A max [A] | module pins | [B] |
| GND | — | common return (non-isolated) | — | module pins | [S/B] |

## 3. Power
- TPS2378 PD interface: detection signature, classification, inrush limit and hot-swap switch at 48 V nominal [B/I].
- TX4138 non-synchronous buck (high-voltage input, ~1.5 A class [A, confirm from datasheet]) from the PD output to
  +5VP; switch node SW_LX, one inductor, catch diode [B/I].
- Input bridge rectifiers (diodes) for polarity of both pair sets [I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Standard | IEEE 802.3af powered device | [S] |
| REQ-2 | Isolation | non-isolated | [S] |
| REQ-3 | Output | 5 V | [B] |

## 5. What we care about (in priority order)
1. Buck hot loop: input cap, switch, catch diode at up to 57 V input; switch-node area small (SW_LX) for EMI [I].
2. Heat: buck IC and the PD hot-swap switch in HSOIC/ESOIC packages with exposed pads need copper/vias for spreading [I].
3. High-voltage spacing between the 57 V PoE nets and 5 V output per IPC (low-voltage, ~0.6 mm class) [I].
4. Signature/classification resistors and ILIM accuracy for PSE detection [B/I].

## 6. Constraints
- Small square module (plug-on to a host) [I].

## 7. Parts
- Used by the reference board (free to change): TPS2378DDA PD controller, TX4138 buck, 1 inductor, 2 diodes [B].

## 8. Open questions and assumptions
- Output current rating and connector pinout to the host [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 30.0 × 30.0 mm, 44 footprints, 23 nets; 11 resistors, 6 capacitors; title POEv3 rev A, Olimex [B].
