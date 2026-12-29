---
name: layout-pcb
description: Place and route a two-layer KiCad board. You state what the circuit needs in a short intent file; a kit makes several complete, simulated boards from it, you pick one by its measurements and improve it. Use when a .kicad_pcb needs its layout.
---
<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Lay out a board: you say what matters, the kit draws and measures

Yours: what serves what in the circuit, the choice between finished boards, the cause of the worst line, the review of the drawing.
The kit's: coordinates, routing, power copper, ground vias, KiCad's checks, simulation. Write no scripts.
`kit` stands for `python -m haslam.layout`. The board is `in/board.kicad_pcb` (else `--board FILE`), never changed; its `.kicad_pro`, `.kicad_dru` and
`loads.json` (mean currents, `{"VIN": {"J1.1": 0.5, "U1.3": -0.5}}`) belong beside it. Two copper layers, the back is the ground plane.

## 1. Intent

Run `kit info` once and read the circuit text. Write `a.intent`, one statement per line, several cases separated by `/` or `,`:

```
flow: J1 > F1 > U1 > U2          # power or signal goes this way without turning back
block supply: U1 C1 C2 L1        # parts that belong together, the centre first
cap C1 at U1.3, C2 at U1.5       # this capacitor serves this pin: state every one; crystal load capacitors at the chip's pins, not at the crystal
near: R3 U1.4 / D2 J1            # close to that pin or larger part: feedback, sense, series resistors, crystal, ESD diodes
precious: SW FB XIN XOUT Y1.3    # must be short, uncrossed, on the front: crystal, switch node, clock, USB, feedback, sense, high impedance
clocked: U2 / U3 20mA 1MHz       # chips with a clocked core; its current STEP and clock only if a source states a step: a supply current is not one
unclocked: U1                    # regulator, driver, comparator, slow logic
apart: L1 U2                     # noisy from sensitive
carries: 0.7A J1 > F1 > U1       # a current loads.json leaves out
quiet: U4                        # an unclocked chip that takes microamperes: supervisor, reference, sensor
edge: D1 / J3 west               # wants a board edge        at supply: north-east   (only if the mechanics ask)
label: JP1 'WRITE'               # belongs beside this text already on the board
repeat: chan1 chan2              # blocks with the same circuit        back: JP1   (may go to the back)
```

State what the circuit says, nothing to improve a score.

## 2. Explore

`kit explore a.intent` (5 to 15 minutes, in the background) places eight different boards, routes, checks and simulates them, repairs those with an unreachable
pin, and prints those that no other beats in every column:

- `open`, `errors`: must end at 0. The harm leaves out what flows in an open one.
- `back mm`, `one net`, `sig vias`: signals that cut the back ground.
- `precious`: track / straight line, mm on the back, vias. A crystal or feedback net with vias is a reason to refuse a board.
- `harm`: the simulated total at typical values, lower is better; differences under 20 % are noise. `robust`: the worst corners: decides between equals.
- `loss mW`: heat in the copper at the currents of loads.json.

Take the one with harm near the lowest and the tidier drawing; look at `top.png` of the best two only. If all share a fault (a connector the wrong way
round, the same worst line), correct the intent and explore once more. Do not try to foresee harm from a picture: nobody can.

## 3. Improve, at most about eight builds

A design file begins with its base and holds only what changes:

```python
# base: work/c3.py
PLACE = {'C5': by(1, 'U2.8', 'E'),           # pad 1 of C5 faces pad U2.8 on its east side, as near as fits; turn=90, shift=0.5 (mm south or east), gap=0.3
         'U4': (31.5, 12, 90)}               # or x, y, rotation (counter-clockwise, y down)
# --- COPPER                                 (this line is needed; below it pin('U1.4') is a point)
POURS  = [('GND', 'F', strip('C5.2', 'U2.7', 1.5))]          # a direct path between two pads; also under('U2'), between its pad rows
TRACKS = [('FB', 'F', 0.2, 'R1.1', (12, 9), 'U1.4')]        # only where the way itself matters
ONLY   = {'SENSE': 'F'}                      # keep a net on one side
KEEP   = [('B', (x0, y0, x1, y1))]           # no tracks or signal vias here, e.g. under a crystal
FIRST  = FIRST + ['SCK']                     # more precious nets        REDO = ['SCK']   (reroute it although nothing changed)
TEXTS  = [('5V', x, y, 1.0)]                 # print: polarity and function of every connector, jumper and test pad
```

`kit check m1.py` shows overlaps and copper faults in seconds. `kit build m1.py --keep c3` keeps c3's copper and redoes only what the change touches, so a
difference is your change and not the router's luck. The next step begins with `# base: m1.py`; never edit a base in use.

What to change, in this order:
1. OPEN, errors, `UNROUTED`, `GROUND ISLAND`: the line gives the place. Move or turn a part there.
2. The largest line of the simulation, if u is above 1. `A <- B`: B's current disturbs A. `gets in through GND 87% (U2.3 .. C9.2)`: through the copper between
   these two pads. Get B's current out of that stretch: capacitor closer or turned so that its ground pad faces the chip's ground pin; for a crystal
   its two load capacitors in a row right at the pins, signal pads facing them, the crystal behind; another feeding point. Lines below 1 are not worth a longer track.
3. The DRAWING lines (`!` a reviewer sends it back, `+` worth fixing; the rest in `lint.txt`). They are a list to work on, not a score: reject what you judge
   unavoidable, a dense board has many slots and hops. Look for yourself, in `top.png` and `bottom.png`, for what they cannot see: print that names the wrong
   thing, a chip that should be turned, a sensitive net treated as an ordinary one. A 50 ohm line: a TRACK as wide as `info` says, straight, `KEEP` on the back.

Keep a change only if the numbers confirm it. Turning a chip or moving a large part needs a build without `--keep`. Stop when two changes in a row gain under 10 %.
Leave to the kit: ground vias, supply widths, quiet grounds of filter capacitors, reference texts, misses of a clearance by up to 0.05 mm (snapped, with a note).

## 4. Finish

`kit finish m3.py -o out/board.kicad_pcb` (10 minutes, background) rebuilds in full, tries the power paths before the signals and closer ground vias chip by chip, combines
what the simulation confirms and writes the best board with its project files. Look at its pictures once more. Report the numbers, what was assumed, every line above u = 1, and
that a simulation is no measurement: a person has to review the board before it is ordered.

## Install

KiCad 9 or later with its Python and `kicad-cli`, Python 3.11 or later, `pip install -e "haslam[layout]"` in a HaslamPCB checkout. The simulation may fetch a part's
record from GitHub, which tells GitHub the part number: set `HASLAM_PARTS=offline` for a confidential board. A design file is Python: run only your own.
