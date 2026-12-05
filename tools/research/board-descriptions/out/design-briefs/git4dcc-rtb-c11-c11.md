# RTB_C11: protected power board and RS-485 bus hub for a model-railway (DCC) control system

Corpus id: `git4dcc-rtb-c11-c11` · Source: https://github.com/git4dcc/RTB_C11 @ `f5cca03e8bd5` (Apache-2.0) · Evidence: rich

## 1. Goal
The power board of the homebrew RTB model-railway system: it takes a DC supply, watches its voltage and disconnects
the RTB modules if the input leaves the safe band, and distributes power and two RS-485 buses (a full-duplex FDX bus
and a half-duplex HDX bus that also carries DCC track power) to downstream modules over RJ45 cables [S]. It hosts two
plug-in slots, one for the bus master and one for a booster [S]. Success: modules never see out-of-range voltage,
shorts are detected and handled in software-chosen mode, and both buses run at 2 Mb/s [S].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Power input | power in | DC supply | 14-18 V, > 4 A | 2-pin 5 mm screw terminal | [S/B] |
| RTBUS in / out | bidirectional | FDX bus (RS-485 full duplex, 2 Mb/s), HDX bus (RS-485 half duplex, 2 Mb/s), DCC and HDX power | up to 2 A DCC and 2 A HDX continuous | 2x RJ45 | [S/B] |
| Track / booster output | out | power to track or booster | up to 2 A | 4-pin terminal | [S/B] |
| Slot-A (bus master) | bidirectional | master module plug-in | logic + power | 1x8 and 1x16 sockets | [S/B] |
| Slot-0 (booster) | bidirectional | booster module plug-in | logic + power | 1x32 socket | [S/B] |
| UPDI x2 | in | programming of each MCU | — | 2x3 1.27 mm headers | [S/B] |
| V24 debug | bidirectional | UART debug | logic level | 1x6 header | [B] |
| LEDs | out | 19 status LEDs | — | LEDs | [B] |

## 3. Power
- Input 14-18 V DC, > 4 A; under-, over- and reverse-voltage protection, soft start; power interrupted outside 12-18 V
  [S].
- Two MAX17613 protection/current-limit ICs gate the bus power paths, with short-circuit detection and software
  configurable latch-off, hiccup or current-limit modes [S/B].
- INA181 current-sense amplifier monitors output current [B].
- Two TPSM365R15 buck modules (up to 65 V in, 1.5 A) make the logic rails [B/I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Input | 14-18 V DC, > 4 A | [S] |
| REQ-2 | Safe-range cut-off | disconnect outside 12-18 V | [S] |
| REQ-3 | Protection | UV, OV, reverse voltage, soft start, short detection (latch/hiccup/limit) | [S] |
| REQ-4 | FDX bus | 2 Mb/s full duplex RS-485 | [S] |
| REQ-5 | HDX bus | 2 Mb/s half duplex RS-485, 2 A HDX and 2 A DCC continuous | [S] |
| REQ-6 | Slots | bus master slot (Slot-A), booster slot (Slot-0) | [S] |
| REQ-7 | CPUs | AVR64DA48 and ATmega4809 | [S] |
| REQ-8 | PCB | 2 layers, FR4, 1.6 mm | [S] |
| REQ-9 | Assembly | SMD, 0.4 mm pitch, 0402/0603, reflow mandatory | [S] |
| REQ-10 | Firmware update | over the bus | [S] |

## 5. What we care about (in priority order)
1. Power paths: up to 4 A input and 2 A per bus output through the MAX17613 switches and current shunt on a 2-layer
   board; trace width and copper pour for I²R and temperature rise [S/I].
2. Current-sense accuracy: INA181 across a shunt with Kelvin connections, away from the bucks' switch nodes [B/I].
3. Buck modules: hot loops and input capacitors close; switch nodes away from the RS-485 lines [I].
4. RS-485 at 2 Mb/s: four THVD1450 transceivers to the RJ45s, 120 Ω differential pairs, termination and ESD/TVS at
   the connectors [S/B/I].
5. Return path on 2 layers: a continuous ground pour under the transceivers and MCUs [I].
6. 24 MHz oscillator near its MCU [B].

## 6. Constraints
- 2-layer FR4, 1.6 mm [S].
- Reflow assembly mandatory (0.4 mm pitch parts) [S].
- Module slots must mate with RTB master (C10) and booster (C12) modules [S/I].

## 7. Parts
- Required or named by the source: AVR64DA48, ATmega4809, MAX17613AATP+ [S].
- Used by the reference board (free to change): 4x THVD1450 RS-485, 2x TPSM365R15 buck modules, INA181A1, 2x 74AHC1G02,
  24 MHz oscillator, Amphenol RJ45s, screw terminals [B].

## 8. Open questions and assumptions
- Which MCU controls which function (bus master vs power supervisor) [A].
- DCC signal generation location (on the booster module or here) [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 160.26 × 71.67 mm, 163 footprints, 194 nets; 71 resistors, 33 capacitors, 3 diodes, 19 LEDs; silk
"RTB.base C11.5" [B].
