# OpenSquib (ESP-WROOM-02 v2): Wi-Fi triggered squib firing board for film effects

Corpus id: `chromalock-opensquib-open-squib-esp-wroom-v2` · Source: https://github.com/chromalock/OpenSquib @ `7c120afd8b84` (CC0-1.0) · Evidence: partial

## 1. Goal
A reverse-engineered, open version of a networked squib controller used for on-set effects: each board joins a Wi-Fi
network, reports its state to a server, and fires an electric squib when commanded from an app [S]. Success: reliable
remote triggering, continuity sensing of the squib, a clear armed indication and no accidental firing [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Battery / Vin | in | power | low-voltage battery [A] | power selector header (Vin/Off) | [B] |
| Squib output | out | firing current through a power MOSFET (PYRO_LOW low-side) | ~1-2 A pulse [A] | 1339345-1 connector | [S/B] |
| Sense | in | squib continuity (SENSE) | low current | same | [B] |
| UART programming | bidirectional | TX/RX, DTR/RTS auto-reset | 3.3 V | 1x7 header | [B] |
| Wi-Fi | RF | control link | 2.4 GHz | ESP-WROOM-02 antenna | [S] |
| Buttons, LEDs | — | CONFIG, RESET, BOOT; armed and status LEDs | — | — | [B] |

## 3. Power
- Battery (BAT_VCC) or Vin, selected by a jumper [B]; MCP1642B synchronous boost to 3.3 V [B] (so the input is below
  3.3 V, e.g. 1-2 AA cells [I]). Silk warns about reversed polarity on the input [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Controller | ESP-WROOM-02(D) Wi-Fi module | [S] |
| REQ-2 | Function | remotely commanded squib firing via server/app | [S] |
| REQ-3 | Safety indication | ARMED output, continuity sense | [B] |

## 5. What we care about (in priority order)
1. Firing path: MOSFET switching a pulse from the battery; low resistance from battery to squib connector; the
   boost converter and MCU must not brown out during the pulse (bulk capacitance) [I].
2. No unintended firing: gate held off at reset and during boot; sense current well below the no-fire current [I].
3. RF: module antenna keep-out at a board edge [I].
4. Boost converter hot loop compact [I].

## 6. Constraints
- Not stated [A].

## 7. Parts
- Required or named by the source: ESP-WROOM-02 module; power MOSFET and boost converter chosen by guess [S].
- Used by the reference board (free to change): MCP1642B-33, TE 1339345-1 connector, 3 transistors, 5 LEDs [B].

## 8. Open questions and assumptions
- Battery type and voltage, firing current and duration [A].
- Reverse-polarity protection: silk warning suggests none on board [B/A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 92.0 × 73.05 mm, 37 footprints, 38 nets; 13 resistors, 5 capacitors, 1 inductor, 5 LEDs; silk
"!!! REVERSED POLARITY !!!", "Vin/Off" [B].
