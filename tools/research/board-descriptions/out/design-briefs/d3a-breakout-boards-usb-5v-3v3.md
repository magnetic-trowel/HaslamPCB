# usb-5v-3v3: USB-powered 5 V and 3.3 V breadboard supply breakout

Corpus id: `d3a-breakout-boards-usb-5v-3v3` · Source: https://github.com/PCBench/PCBench @ `dec3be75cbde` (MIT) · Evidence: thin

## 1. Goal
A tiny breakout that takes 5 V from a USB port (USB-A plug or micro-USB socket) and offers 5 V and a regulated 3.3 V on
header pins, for powering breadboard or hobby circuits [B/I]. No upstream description; purpose read from parts, nets and
the silk name [B/I]. Success: stable 3.3 V at the LDO's rated current and pass-through 5 V [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| USB-A plug | in | VBUS power | 5 V, ≤ 0.5-1 A from host | USB-A through-hole plug | [B/I] |
| Micro USB | in | alternative VBUS input | 5 V | micro USB socket | [B] |
| 5 V out | out | VBUS pass-through | 5 V | 2×2 and 1×1 sockets | [B] |
| 3.3 V out | out | regulated | 3.3 V, up to ~0.8-1 A (LDO limit, heat-limited) | 2×2 socket | [B/I] |
| GND | — | ground | — | 2×2 and 1×1 sockets | [B] |

## 3. Power
- NCP1117 3.3 V LDO from VBUS with input/output capacitors [B]; dissipation (5 - 3.3) V × I, ~1.7 W at 1 A, so
  practical current is limited by copper heat-sinking [I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Outputs | 5 V and 3.3 V | [B] |

## 5. What we care about (in priority order)
1. LDO heat: tab pad needs copper area to spread its dissipation [I].
2. Input/output capacitors close to the LDO for stability [I].

## 6. Constraints
- Small breakout with pin-socket rows [B].

## 7. Parts
- Used by the reference board (free to change): NCP1117ST33 LDO, USB-A plug, micro USB socket, 2 capacitors [B].

## 8. Open questions and assumptions
- Intended maximum 3.3 V current [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 25.0 × 18.0 mm, 10 footprints, 8 nets; silk "usb-5v-3v3 (c) 2015" [B].
