# Nunchuk breakout: Wii Nunchuk to JST-XH I2C adapter with 3.3 V regulator

Corpus id: `d3a-kitspace-nunchuk-breakout` · Source: https://github.com/PCBench/PCBench @ `dec3be75cbde` (GPL-3.0-only) · Evidence: thin

## 1. Goal
The packet's text describes only the PCBench dataset [S]. From parts, nets and silk (a link to a hoverboard-breakout
project) this board lets a Wii Nunchuk controller plug into a hoverboard (or other) controller: it takes the
Nunchuk's I2C bus to a 4-pin JST-XH connector and powers the Nunchuk at 3.3 V from a higher supply [B/I].
Success: reliable I2C reads of the Nunchuk at 3.3 V [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Wii connector | bidirectional | Nunchuk I2C (SCL, SDA), 3.3 V, GND | 100-400 kHz, 3.3 V | Wii extension plug footprint | [B] |
| JST-XH 4-pin | bidirectional | VCC in, GND, SCL, SDA to host | 5 V class supply [A] | B04B-XH-A | [B] |
| LED | out | power indicator | — | 1 LED | [B] |

## 3. Power
- VCC from the host (5 V or higher [A]) through an L78L33 linear regulator to VDD 3.3 V for the Nunchuk; Nunchuk draws
  a few mA [B/I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Nunchuk supply | 3.3 V | [B/I] |
| REQ-2 | Host connector | JST-XH 4-pin | [B] |

## 5. What we care about (in priority order)
1. Regulator input/output capacitors close for stability [I].
2. I2C pull-ups present (resistors on the reference); signal levels compatible with the host (3.3 V vs 5 V) [I/A].
3. Mechanics: Wii plug footprint at a board edge so the Nunchuk connector mates [I].

## 6. Constraints
- Small adapter board [B]; enclosure not stated [A].

## 7. Parts
- Used by the reference board (free to change): L78L33 (SOT-89), JST B04B-XH-A, Wii connector footprint, 3 resistors,
  4 capacitors, 1 LED [B].

## 8. Open questions and assumptions
- Host supply voltage and logic level [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 39.0 × 18.0 mm, 14 footprints, 8 nets; silk links Jan--Henrik/hoverboard-breakout [B].
