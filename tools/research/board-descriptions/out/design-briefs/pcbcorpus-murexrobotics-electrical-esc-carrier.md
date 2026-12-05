# MUREX ESC carrier: power and signal distribution board for six thruster motor controllers

Corpus id: `pcbcorpus-murexrobotics-electrical-esc-carrier` · Source: https://github.com/murexrobotics/electrical @ `049cf2bf07f3` (MIT) · Evidence: thin

## 1. Goal
A carrier board in a student robotics team's custom electrical system [S]: from silk and nets it takes 12 V from the
power board and serial control from the main carrier board, feeds six plug-in brushless ESCs, and routes each ESC's
three motor phases out to its thruster connector [B/I]. An inrush-limiting NTC protects the input [B/I]. Success:
carries the thrusters' combined current with low loss and heat, reliable connections, compact fit in the robot [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| 12 V in (12Vin) | in | from power board | 12 V; tens of amps for six thrusters [A] | Molex Micro-Fit 2x4 (43045-0821) | [B] |
| ESC sockets ×6 | in/out | power to ESC, phases A/B/C back | 12 V; per-thruster ~10-20 A peak [A] | board-mounted sockets (TE 5530843-7) | [B] |
| Thruster outputs ×6 | out | ESCn_PHASEA/B/C | PWM phase currents | Molex Micro-Fit 2x3 (43045-0627) | [B] |
| Serial from carrier board | bidirectional | TX/RX, TX_1/RX_1, 3V3 | 3.3 V UART | Molex PicoBlade-type 5-pin (53047-0510) | [B] |

## 3. Power
- 12 V input through an NTC inrush current limiter (AS32 1R030 class, ~1 Ω cold, 30 A [I], confirm) to the 12 V bus
  feeding all ESCs [B/I]. No converters on board [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Number of ESCs/thrusters | 6 | [B] |
| REQ-2 | Inrush limiting on the 12 V input | NTC thermistor | [B] |

## 5. What we care about (in priority order)
1. High-current 12 V distribution: total thruster current (tens of A) through 2-layer copper to six ESCs; wide
   pours, heavy copper, short paths, current sharing across connector pins [I].
2. Motor phase routing: three PWM phase nets per ESC carrying the motor current with fast switching edges; keep them
   away from UART lines [I].
3. NTC heat: the inrush limiter runs hot (it stays warm in steady state) — keep it away from connectors and plastics
   [I].
4. UART signals between connectors are low speed; return path through the shared ground [I].

## 6. Constraints
- Fits the robot's electronics housing; Micro-Fit connectors for power and thrusters [B/I].

## 7. Parts
- Used by the reference board (free to change): Ametherm AS32 1R030 NTC [I], Molex Micro-Fit 3.0 2x3 ×6 and 2x4,
  TE 5530843-7 ×6, Molex 53047-0510 [B].

## 8. Open questions and assumptions
- Thruster current per channel and total [A]; copper weight [A].
- Whether the ESCs are separate boards plugged into the sockets or a single connector per ESC [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 146.7 × 85.6 mm, 49 footprints, 26 nets; silk "ESC_CARRIER V2.0", "FROM POWER BOARD", "FROM CARRIER
BOARD", "POWER TO ESCs", "NTC Thermistor" [B].
