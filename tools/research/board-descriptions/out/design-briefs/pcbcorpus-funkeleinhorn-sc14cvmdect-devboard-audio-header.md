# SC14CVMDECT audio header: analog audio front-end add-on board for a DECT module devboard

Corpus id: `pcbcorpus-funkeleinhorn-sc14cvmdect-devboard-audio-header` · Source: https://github.com/funkeleinhorn/sc14cvmdect-devboard @ `1e5ffbd8f1b2` (CERN-OHL-S-2.0) · Evidence: thin

## 1. Goal
A small header board that adds audio circuitry (microphone input and audio output) to an open-hardware devboard for the
Renesas SC14CVMDECT DECT module [S]. It plugs onto the devboard via an 18-pin header and provides a microphone and a
3.5 mm audio jack [B/I]. Success: clean analog audio in and out to the DECT module [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Devboard header | bidirectional | audio signals, VCC, GND | 3.3 V class [I] | 1x18 2.54 mm socket | [B] |
| Audio jack | out/in | Left, Mic | line/headphone level | 3.5 mm 4-pole SMD jack | [B] |
| Screw terminal | in/out | audio or power | low | 2-pin terminal block | [B] |

## 3. Power
- VCC from the devboard header; low current analog [B/I]. RC filtering on the audio nets [B/I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Function | audio front end for the SC14CVMDECT devboard | [S] |
| REQ-2 | Interface | 18-pin header to the devboard | [B] |
| REQ-3 | Audio connectors | 3.5 mm jack and a screw terminal | [B] |

## 5. What we care about (in priority order)
1. Analog audio integrity: microphone and output nets kept away from any digital/switching return currents; RC filters
   placed at the signal source [I].
2. Mechanical fit onto the devboard header [B].

## 6. Constraints
- Header-board form factor stacking onto the main devboard [S/I].

## 7. Parts
- Required or named by the source: SC14CVMDECT devboard interface [S].
- Used by the reference board (free to change): 3.5 mm 4-pole jack, 2-pin terminal block, 18-pin socket, 10 resistors,
  12 capacitors [B].

## 8. Open questions and assumptions
- Whether an audio codec/amplifier is on the main board or this header (no ICs listed here) [A].
- Signal levels and whether the mic is electret with bias [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 30.0 × 50.01 mm, 34 footprints, 28 nets; nets Left, Mic, GND, VCC [B].
