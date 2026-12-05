# Solar lantern proto1: solar-charged battery LED lamp with normal/bright switch

Corpus id: `d3a-solar-lanterns-proto1` · Source: https://github.com/PCBench/PCBench @ `dec3be75cbde` (GPL-3.0-only) · Evidence: thin

## 1. Goal
The source text describes only the PCBench dataset [S]. Silk text ("Science Hack Day Belgaum 2016", NORMAL/BRIGHT) and
parts suggest a simple hack-day solar lantern: a solar panel charges a battery through a diode, and a switch lights an
LED at normal or bright level via a transistor [B/I]. Success: charges in daylight, does not discharge into the panel
at night, and lights the LED at two brightness levels [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Solar panel | power in | panel output | ~5-6 V, < 0.5 A [A] | barrel jack | [B] |
| Battery | power in/out | storage | ~3.7-6 V [A] | battery connector | [B] |
| LED | out | lamp | tens to hundreds of mA [A] | 2-pin header | [B] |
| Switch | in | off / normal / bright | — | 2-way switch | [B] |

## 3. Power
- Panel to battery through a blocking diode; battery to LED through a transistor and series resistors [B/I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Brightness modes | normal and bright | [B] |

## 5. What we care about (in priority order)
1. LED and charge current paths: short, wide enough for the lamp current [I].

## 6. Constraints
- Low-cost, hand-solderable through-hole parts [I].

## 7. Parts
- Used by the reference board: 5 diodes, 1 transistor, 2 resistors, barrel jack, battery holder, 2-way switch [B].

## 8. Open questions and assumptions
- Battery chemistry, panel rating, LED current [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 40.0 × 20.0 mm, 12 footprints, 8 nets; silk "Science Hack Day - Belgaum 29/SEP/16" [B].
