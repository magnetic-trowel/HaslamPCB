# StickHub: 7-port USB 2.0 hub on a stick-shaped board

Corpus id: `kicad-demos-stickhub-stickhub` · Source: https://gitlab.com/kicad/code/kicad.git @ `69cafb907ebc` (CC-BY-SA-4.0) · Evidence: partial

## 1. Goal
A USB hub stick shipped as a KiCad demo [S]; silk calls it a 7-port USB 2.0 hub [B]. It plugs into a host's USB-A port
through a PCB-trace plug and fans out to seven downstream ports on small JST SH connectors, for embedded or lab setups
where many USB devices are wired in [B/I]. Success: all seven ports enumerate at high speed and get switched 5 V [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Host | bidirectional / power in | upstream USB 2.0 and 5 V | 480 Mb/s; 500 mA-0.9 A from host [I] | USB-A plug formed by PCB traces | [B] |
| Ports USB1-USB7 | bidirectional / power out | downstream USB 2.0 + 5 V | 480 Mb/s | JST SH 4-pin | [B] |
| EXTGND | — | extra ground connection | — | pad | [B] |
| LEDs | out | 7 port-status LEDs | — | LEDs | [B] |

## 3. Power
- 5 V from the host; XR22417 internal/external regulation makes 3.3 V and 1.8 V for the hub [B/I].
- SLG5NT1487V load switch for downstream port power [B].
- ESD diodes on the ports (18 diodes) [B/I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Ports | 7 downstream USB 2.0 | [B] |
| REQ-2 | Hub controller | MaxLinear XR22417 | [B] |

## 5. What we care about (in priority order)
1. Eight USB 2.0 high-speed pairs (D+/D-, U1-U7): 90 Ω differential on a 2-layer board, matched, short, ESD near the
   connectors [B/I].
2. 12 MHz crystal at the hub controller [B].
3. Hub regulator and decoupling [I].

## 6. Constraints
- Stick form: host USB-A plug at one end, made from board edge traces (board thickness must suit a USB-A receptacle)
  [B/I].
- 2-layer board [B].

## 7. Parts
- Used by the reference board: MaxLinear XR22417, Dialog SLG5NT1487V, 12 MHz crystal, 7 JST SH 4-pin connectors [B].

## 8. Open questions and assumptions
- Per-port current limit [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 16.5 × 40.0 mm, 94 footprints, 47 nets; 13 resistors, 38 capacitors, 18 diodes, 7 LEDs; silk
"7-PORT USB 2.0 HUB v1.4.0" [B].
