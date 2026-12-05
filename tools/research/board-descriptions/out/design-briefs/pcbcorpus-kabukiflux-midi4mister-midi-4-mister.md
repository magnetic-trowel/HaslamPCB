# MIDI4MiSTer: MIDI interface board for the MiSTer FPGA User IO port

Corpus id: `pcbcorpus-kabukiflux-midi4mister-midi-4-mister` · Source: https://github.com/KabukiFlux/MIDI4MiSTer @ `ec68313e4b5a` (MIT) · Evidence: rich

## 1. Goal
A small add-on that connects external MIDI gear (keyboards, synths, sound modules) to the MiSTer FPGA retro platform
through its User IO port, for cores that support MIDI (Atari ST, X68000, ao486 PC, Minimig) [S]. It provides an
optically isolated MIDI IN with THRU, and MIDI OUT drivers to three outputs, following the MIDI electrical standard [S].
Success: reliable MIDI in/out with the MiSTer protected from faulty external devices [S].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| MIDI IN | in | MIDI current loop, opto-isolated | 31.25 kbaud, 5 mA loop | DIN-5 | [S/B] |
| MIDI OUT / THRU | out | current-loop outputs (3 × OUT, 1 × THRU) | 31.25 kbaud, 5 V/3.3 V source via resistors | DIN-5 and extras header | [S/B] |
| MiSTer User IO | bidirectional | MIDI RX/TX logic signals and power | 3.3 V logic | User IO (USB-C-shaped connector) | [S/B] |
| Extras | out | additional MIDI outputs and power | — | 1x5 header | [B] |

## 3. Power
- 5 V from the User IO port; AMS1117 3.3 V LDO [B/I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | MIDI IN isolation | optocoupler (6N138) | [S/B] |
| REQ-2 | Outputs | MIDI THRU plus 3 × MIDI OUT with current-loop drivers | [S] |
| REQ-3 | Host | MiSTer User IO port | [S] |

## 5. What we care about (in priority order)
1. Isolation: the MIDI IN loop (DIN pins 4/5, opto LED side) must stay galvanically separate from the MiSTer ground;
   creepage across the optocoupler [S/I].
2. MIDI OUT drive: series resistors and buffers (74HC14) per output; short-circuit tolerant [I].
3. Mechanics: DIN connectors on an edge, User IO connector placement matching the MiSTer [I].

## 6. Constraints
- Small board (about 44 × 45 mm), hobbyist hand-soldering [S/B].

## 7. Parts
- Required or named by the source: optocoupler for MIDI IN [S].
- Used by the reference board (free to change): 6N138, 74HC14, AMS1117, DIN-5 sockets [B].

## 8. Open questions and assumptions
- Whether MIDI OUT is 5 V or 3.3 V signalling [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 44.0 × 44.75 mm, 40 footprints, 38 nets [B].
