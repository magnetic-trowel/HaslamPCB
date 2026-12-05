# Digital Diya: ATtiny85 LED oil-lamp that reacts to light and blowing

Corpus id: `pcbcorpus-pcbcupid-kicad-7-series-schematics-d1e5bd` · Source: https://github.com/pcbcupid/Kicad-7-Series @ `b238f8e5d673` (MIT) · Evidence: partial

## 1. Goal
The example project of a KiCad 7 tutorial series: an electronic diya (Indian clay oil lamp) whose LED "flame"
responds to ambient light and to wind, like the real lamp [S]. From the nets, an ATtiny85 reads a light-dependent
resistor (LDR) and a microphone (to sense blowing) and drives an LED [B/I]. It runs from a battery with an on/off
switch [B/I]. Success: lamp lights in the dark, flickers or goes out when blown on, simple hobby assembly [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| LDR | in | ambient light, divider into ADC | 0-3.3 V | through-hole LDR | [B] |
| Microphone | in | blow/wind detection (MIC) | analog, mV level [I] | electret or module [A] | [B] |
| LED | out | flame | ~10-20 mA PWM | LED | [B] |
| Power switch | in | on/off | — | SPDT slide switch | [B] |
| Battery | in | supply | 3-3.3 V (coin or 2×AA [A]) | holder [A] | [B/A] |

## 3. Power
- +3.3V from a battery (no regulator in the parts list) [B/A]; ATtiny85V runs 1.8-5.5 V [I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Reacts to light and wind | — | [S] |
| REQ-2 | MCU | ATtiny85V (DIP-8) | [B] |

## 5. What we care about (in priority order)
1. Microphone signal is small and high impedance: keep it away from the LED PWM current [I].
2. LDR must see ambient light and the microphone must be open to air (top side, unobstructed) [I].
3. Simple beginner-friendly 2-layer layout (tutorial board) [S/I].

## 6. Constraints
- Tutorial project, 2 layers, through-hole friendly [S/B].

## 7. Parts
- Used by the reference board (free to change): ATtiny85V-10P, CuK OS102011 SPDT switch, 4 resistors, 1 LED [B].

## 8. Open questions and assumptions
- Battery type and microphone type/amplification [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 60.0 × 60.0 mm, 14 footprints, 11 nets; silk "PCB CUPID" [B].
