# Stack-chan M5 PanTilt: M5Stack expansion board driving two servos for a desk robot's head

Corpus id: `pcbcorpus-stack-chan-stack-chan-m5-pantilt` · Source: https://github.com/stack-chan/stack-chan @ `2f6b5a65e302` (Apache-2.0) · Evidence: partial

## 1. Goal
An expansion board that stacks on an M5Stack controller inside Stack-chan, a small open-source desk robot, and
drives the two servos that pan and tilt its head [S]. It supports either two PWM servos (SG90) or two serial bus
servos (RS304MD, half-duplex), exposes M5 Port B, takes external 5 V and carries a battery charged through the
M5Stack, with an optional power switch [S]. Success: smooth servo motion without the M5Stack browning out on servo
inrush [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| M5Stack bus | bidirectional | M-Bus: 5 V, 3.3 V, BAT, GPIO, UART2 | 3.3 V logic | 2×15 0.1" socket and header (pass-through) | [B] |
| Servos ×2 | out | PWM (SG90) or half-duplex TTL serial (RS304MD) | 5 V, up to ~0.5-1 A stall each [I] | JST EH 3-pin ×2 | [S/B] |
| Port B | bidirectional | M5 Unit Port B | 3.3 V GPIO | JST PH 4-pin | [S/B] |
| 5 V power | in | external supply | 5 V, ~2 A [A] | JST XH 2-pin | [S/B] |
| Battery | in | LiPo charged via M5Stack | 3.7 V | JST PH 2-pin | [S/B] |
| Power switch | in | optional on/off | — | SPDT slide | [S/B] |

## 3. Power
- External 5 V or the M5Stack's 5 V bus supplies the servos; battery connected to M5 BAT for charging by the
  M5Stack [S/B].
- Servo inrush can pull the M5Stack supply down [S]; bulk capacitance and protection diodes on the servo supply [B/I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Servos | 2 channels, PWM or serial | [S] |
| REQ-2 | Serial servo interface | half-duplex via MAX3485 (or TTL), selectable | [B/I] |
| REQ-3 | Port | M5 Unit Port B | [S] |
| REQ-4 | Power | external 5 V input, battery, optional switch | [S] |

## 5. What we care about (in priority order)
1. Servo current: stall and inrush currents of several hundred mA to ~1 A per servo on the 5 V path; wide traces,
   bulk capacitance near the servo connectors [S/I].
2. Logic integrity: servo current returns must not disturb the M5Stack bus ground [I].
3. M5Stack mechanical stacking: M-Bus header position fixed by the M5 form factor [I].

## 6. Constraints
- M5Stack stackable module footprint with pass-through M-Bus [I]. JLCPCB SMD assembly files provided [S].

## 7. Parts
- Required or named by the source: SG90 or RS304MD servos (off-board) [S].
- Used by the reference board (free to change): MAX3485, JST EH/PH/XH connectors, C&K OS102011 switch [B].

## 8. Open questions and assumptions
- External 5 V current rating [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 50.0 × 50.0 mm, 39 footprints, 41 nets; title "M5PanTilt" rev 1 [B].
