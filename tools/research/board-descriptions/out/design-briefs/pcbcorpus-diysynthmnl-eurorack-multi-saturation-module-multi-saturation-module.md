# Eurorack multi-saturation module: transformer, opto and diode-clipping distortion with CV wet/dry mix

Corpus id: `pcbcorpus-diysynthmnl-eurorack-multi-saturation-module-multi-saturation-module` · Source: https://github.com/DIYSynthMNL/Eurorack-Multi-Saturation-Module @ `281ab92a5fad` (GPL-3.0-only) · Evidence: rich

## 1. Goal
A Eurorack synthesizer audio effect that colours a signal through three saturation stages in series (audio
transformer, opto/vactrol, and diode clipping), each switchable to bypass from the front panel, followed by a
CV-controlled wet/dry mix [S]. It is a DIY prototype built as a stack of boards (circuit boards plus a front panel
board) [S]. Success: audible but controllable saturation, matched levels between stages, low hum [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Audio in | in | audio | Eurorack ~10 Vpp | 3.5 mm jack | [S/B] |
| Mix CV in | in | wet/dry control | 0-5 V optimal | 3.5 mm jack | [S] |
| Wet out, Mix out | out | audio | ~10 Vpp | 3.5 mm jacks | [B] |
| Bypass switches | in | transformer, opto, clipping on/off | — | DPDT/SPDT toggles | [S/B] |
| Pots / trimmers | in | gain trims, mix | — | panel pots, trimmers | [S] |
| Power | in | ±12 V Eurorack | — | 16-pin IDC (and 3-pin JST option) | [B] |
| Board-to-board | — | stacking | — | 1x16 headers/sockets | [B] |

## 3. Power
±12 V from the bus with reverse-protection diodes (1N4007 in rev 0.1 dropped rails to ~10-11 V; Schottky preferred)
[S]. Filtered analog rails ±12VA [B]. Four NE5532 dual op-amps (~8 mA each) and LEDs [B/I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Stages | transformer, opto (VTL5C vactrol), diode clipping, each bypassable | [S] |
| REQ-2 | Mix | CV-controlled wet/dry mix (0-5 V CV) | [S] |
| REQ-3 | Format | Eurorack, ±12 V, multi-board stack with front panel PCB | [S] |
| REQ-4 | Indicators | LEDs per stage, with panel windows kept free of copper | [S] |

## 5. What we care about (in priority order)
1. Audio noise and hum: transformer stage picks up magnetic fields; keep it away from power entry and LED currents;
   op-amp decoupling on both rails [I].
2. Ground: single analog ground with the jack sleeves; front panel ground plane tied in [S/I].
3. Level matching between stages (opto stage currently attenuates too much) [S].
4. Reverse-polarity protection with low drop [S].
5. Mechanical: switch, pot and jack holes on the front-panel board must line up with the stacked circuit boards [S].

## 6. Constraints
- Eurorack 3U panel and stacked boards connected by 16-pin headers [S/B].
- Front panel is also a PCB with copper keep-out under LED windows; enlarged holes for Dailywell switches and
  trimmers [S].

## 7. Parts
- Required or named by the source: VTL5C vactrol (opto), audio transformer (CTX Cinemag-style colour circuit), diodes
  for clipping, 1N4007 or Schottky protection diodes [S].
- Used by the reference board (free to change): 4× NE5532, 2× VTL5C, MTS-202/102 toggles, 3.5 mm jacks, 16-pin IDC [B].

## 8. Open questions and assumptions
- Board is a prototype; schematic has known errors (power connector pins reversed in rev 0.5) [S].
- Transformer part number and its footprint [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 160.0 × 128.5 mm panel containing several boards (A, B, front panel), 83 footprints, 84 nets; title
"Eurorack Multi Saturation Boards" rev 0.2 [B].
