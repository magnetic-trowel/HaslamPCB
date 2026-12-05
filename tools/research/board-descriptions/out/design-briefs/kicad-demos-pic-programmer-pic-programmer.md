# KiCad PIC programmer demo: through-hole serial-port PIC microcontroller programmer

Corpus id: `kicad-demos-pic-programmer-pic-programmer` · Source: https://gitlab.com/kicad/code/kicad.git @ `69cafb907ebc` (CC-BY-SA-4.0) · Evidence: partial

## 1. Goal
A through-hole programmer for Microchip PIC microcontrollers, shipped as a KiCad demo project [S]. It programs 8-pin
and 18-pin PICs in on-board sockets, generating the programming (VPP) voltage with a boost converter and buffering the
host serial/parallel-port lines [B/I]. Success: correct VPP/VDD timing to program a seated PIC, driven from a PC port [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Host port | in | serial/parallel programming lines | 5 V logic via 74HC125 buffer | header/connector [I] | [B] |
| DC input | in | supply for the boost converter | ~9-15 V [I] | 2-pin screw terminal | [B] |
| PIC socket (8-pin) | out | target device | VPP ~13 V, VDD 5 V | DIP socket | [B] |
| PIC socket (18/28/40-pin) | out | target device | VPP ~13 V, VDD 5 V | DIP sockets | [B] |
| EEPROM socket (24Cxx) | bidirectional | serial EEPROM programming | 5 V | socket | [B] |
| LEDs | out | status | — | 3 LEDs | [B] |

## 3. Power
- LT1373 switching regulator generates the ~13 V VPP programming voltage; 7805 linear regulator makes 5 V VDD [B/I].
- Transistors switch VPP/VDD to the target per the programming sequence [I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Function | program 8- and 18-pin PIC microcontrollers (sockets for more) | [B] |
| REQ-2 | VPP generation | ~13 V from a boost regulator (LT1373) | [B/I] |
| REQ-3 | VDD | 5 V (7805) | [B] |
| REQ-4 | Host interface | buffered PC port (74HC125) | [B] |
| REQ-5 | Assembly | through-hole | [S] |

## 5. What we care about (in priority order)
1. VPP boost converter: LT1373 switch node, inductor and catch diode loop kept compact; ~13 V output stable for
   programming [B/I].
2. Clean switching of VPP and VDD to the socket in the right order (programming entry sequence) [I].
3. Through-hole, hand-assembled demo board; no high-speed concerns [S/I].

## 6. Constraints
- Through-hole construction with DIP sockets [B]; board size free (hand-assembly friendly spacing) [I].

## 7. Parts
- Used by the reference board (free to change): PIC 8/18-pin sockets, 24Cxx EEPROM socket, LT1373 boost regulator,
  7805 linear regulator, 74HC125 buffer, screw terminal [B].

## 8. Open questions and assumptions
- Exact host interface (ICSP vs classic serial/parallel) and its connector [A].
- Input voltage range for the boost converter [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 160.02 × 99.06 mm, 63 footprints, 111 nets; 22 resistors, 8 capacitors, 1 inductor, 9 diodes, 3 LEDs;
silk "PIC PROGRAMMER V03" [B].
