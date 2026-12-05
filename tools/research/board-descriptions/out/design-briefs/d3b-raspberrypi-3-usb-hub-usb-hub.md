# RPi USB Power Hub rev A: ATX-supply-powered 5 V USB charging hub for Raspberry Pi 3 boards

Corpus id: `d3b-raspberrypi-3-usb-hub-usb-hub` · Source: https://github.com/PCBench/PCBench @ `dec3be75cbde` (GPL-3.0-only) · Evidence: thin

## 1. Goal
A power distribution board that takes a PC ATX switch-mode supply and feeds 5 V to eight USB-A sockets, so several
Raspberry Pi 3 boards can be powered from one supply [B/I]. It also brings out 12 V and other rails on JST-XH, barrel and
Mini-Fit connectors [B]. Success: each USB port delivers up to ~2.5 A at 5 V with low drop [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| ATX 24-pin | in | +5V, +12V, +3V3, -12V, +5VSB, POWER_OK, PS_ON | ATX supply, tens of amps on 5 V | 24-pin ATX wire-to-board | [B] |
| 8 × USB-A | out | 5 V power only (no data nets) | 2.5 A per Pi 3 [I] | USB-A | [B] |
| 4 × JST-XH 2-pin | out | auxiliary rails | — | JST XH | [B] |
| 2 × barrel jack | out | 12 V or 5 V outputs [A] | — | barrel | [B] |
| 2 × Mini-Fit Jr 2-pin | out | high-current outputs | up to ~9 A per pin | Molex Mini-Fit Jr | [B] |

## 3. Power
- All power from the ATX supply; no regulators on the board [B]. The supply needs PS_ON pulled low to start (method
  on board not visible) [I]. Total 5 V load up to ~20 A with 8 Pis [I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Input | ATX 24-pin supply | [B] |
| REQ-2 | Outputs | 8 USB-A power ports for Raspberry Pi 3 | [B] |

## 5. What we care about (in priority order)
1. 5 V high-current distribution: up to ~20 A total from the ATX pins to the USB sockets; wide pours on both layers,
   equal drop to each port (Pi 3 under-voltage warning below ~4.65 V) [I].
2. Return currents in GND as large as the 5 V; many ATX ground pins used in parallel [I].
3. Connector mechanics on board edges [I].

## 6. Constraints
- 2-layer, through-hole connectors [B].

## 7. Parts
- Used by the reference board (free to change): 8 × USB-A, ATX 24-pin, 4 × JST XH, 2 × barrel jack, 2 × Mini-Fit Jr [B].

## 8. Open questions and assumptions
- Per-port current limit or fusing wanted [A]. PS_ON switching method [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 127.0 × 60.96 mm, 21 footprints, 32 nets; silk "RPi USB Power Hub Rev A / Raspberry Pi 3 SMPS powered USB Hub" [B].
