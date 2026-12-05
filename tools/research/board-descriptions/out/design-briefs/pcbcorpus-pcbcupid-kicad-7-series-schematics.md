# Digital Diya: ATtiny85 electronic oil lamp that reacts to light and breath (KiCad tutorial board)

Corpus id: `pcbcorpus-pcbcupid-kicad-7-series-schematics` · Source: https://github.com/pcbcupid/Kicad-7-Series @ `b238f8e5d673` (MIT) · Evidence: partial

## 1. Goal
A digital version of a diya (clay oil lamp) used as the example project of a KiCad 7 tutorial series [S]: an LED
flame that, like a real lamp, responds to ambient light and to wind (blowing on it) [S]. A light-dependent resistor
and a microphone feed an ATtiny85 that flickers or extinguishes the LED [B/I]. Users are KiCad beginners [S]. Success:
a working, easy-to-solder lamp [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| LDR | in | ambient light sensing | analog divider to ADC | THT LDR | [B] |
| Microphone | in | "wind" / blow detection | analog, mV level [I] | electret mic [A] | [B] |
| LED | out | flame | ~5-20 mA PWM | LED | [B] |
| Power switch | in | on/off | — | SPDT slide switch | [B] |
| Power | in | +3.3 V (battery, e.g. coin cell [A]) | — | — | [B] |

## 3. Power
+3.3 V nominal from a battery [B/A]; no regulator; ATtiny85V runs from 1.8-5.5 V [I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Behaviour | reacts to light and wind like a real diya | [S] |
| REQ-2 | MCU | ATtiny85V (DIP-8) | [B] |

## 5. What we care about (in priority order)
1. Microphone signal: small analog signal into the ADC; keep it away from the LED PWM current [I].
2. Sensors exposed: LDR and mic need to see light and air [I].

## 6. Constraints
- Beginner tutorial board, through-hole friendly; 3D model exists for an enclosure [S/B].

## 7. Parts
- Required or named by the source: none beyond the concept [S].
- Used by the reference board (free to change): ATtiny85V-10P, CuK OS102011 slide switch, 4 resistors, 1 LED [B].

## 8. Open questions and assumptions
- Battery type and how the microphone is biased (no capacitor in the parts list) [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 60.0 × 60.0 mm, 14 footprints, 11 nets; silk "PCB CUPID" [B].
