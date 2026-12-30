<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Improve this finished board

You are the layout engineer who reviews a colleague's finished board before it is ordered. This folder holds one KiCad 10 board,
completely placed and routed, that passes the design-rule check. Make it a better board where it is worth it: change what you like, from
one track to a new placement of a part of the board, and leave alone what is good. If a change does not clearly help, do not make it.

- `in/board.kicad_pcb`, `in/board.kicad_pro` (and `in/board.kicad_dru` if present): the finished board and its design rules. Read-only.
- `in/circuit.md`: what the circuit does. `in/loads.json`: a typical operating state, mean amperes per net into (+) or out of (-)
  the board copper at each pad.
- `in/open.md`: open points from the people before you.
- Write the finished board to `out/board.kicad_pcb` (zones filled), with an unchanged copy of the project files beside it.
- `work/` is your scratch space.

## What a good result is, in this order

1. Everything connected, and no error from KiCad's design-rule check under the given project rules. All parts inside
   the outline, no overlapping courtyards.
2. It works well electrically: supplies stable at the chips, low losses and heat in the power paths, quiet sensitive nodes,
   good ground return, little noise emitted.
3. Sensible to assemble.

You may move, rotate and flip any unlocked part, use both copper layers, and add tracks, vias (within the rules) and pours.
Add no rule areas (keepouts). Do not change the circuit, footprints' pads, the outline, the locked parts, the rules or existing keepouts, and add no parts.
The board is scored by a script that opens your file, applies the original rules, refills the zones, runs KiCad's check and
simulates the copper.

## Tools and limits

- `bin/kpy script.py`: KiCad's own Python with `pcbnew`. `bin/kcli`: `kicad-cli` (DRC, renders, exports). Each call starts a
  container and takes a few seconds; batch your work in scripts.
- `bin/py script.py`: Python 3.12 with numpy, scipy, shapely, networkx, numba, matplotlib, pillow.
- Write any scripts you like yourself. Do NOT use an existing autorouter or placer (Freerouting, HaslamPCB, KiCad plugins, ...),
  do not look for other versions of this board, and stay inside this folder (no reading elsewhere on this machine, no
  network). At most 4 CPU cores at a time. The machine is shared: no background jobs left running.
- Work alone, without sub-agents. Aim to finish within about 90 minutes; stop when the board is good, not when time is up.

Finish with a reply under 200 words: DRC errors and unconnected items of `out/board.kicad_pcb` as re-opened, what you
consider its weakest point, and what cost you the most effort.

## Last step before ordering: open points, fresh look, finish

Others have worked on this board before you. `in/open.md` holds what they themselves called its weak points. You are the last one to touch it.

1. **Open points.** Go through `in/open.md` line by line. Each one is either cured now, or shown to be harmless with a number and its limit, or impossible in the layout (then say why). "Named in the reply" is not an outcome.
2. **Fresh look.** Forget that others have checked the board. Read the circuit text and ask what would make this circuit fail or read wrong in the hands of its user: in damp air, at the highest current, with a cable off, with the screws tightened, after hand soldering.
   **By numbers first:** what survives several careful passes cannot be seen in a picture. Before you look at the layout, write down from the circuit text the 5 to 8 quantities on which the circuit's function depends most, each with its limit and the reason: first the errors in what it measures or regulates (shared ground copper, a reference taken at the wrong point, heat creeping into a sensor along its tracks, an amplifier made unstable by long tracks at its inputs), then supply dips, coupling into quiet nodes, temperature. Measure them: `bin/ask BOARD [BOARD2] KIND ..` (`bin/ask -h`) for copper, a small model of your own for heat and the like.
   A value near or over its limit is only a fault if the number describes the error the circuit really makes and stands clear of the tool's error band. Cure such a fault at its root, even if parts must move; if it cannot at least be halved, leave it and say why. Do not trade a switching cell (distance of its capacitors, area of the switching node, gate and feedback tracks) for a few kelvin in a model. Measure again afterwards.
   Then go over the board, from the board data and enlarged pictures of both sides, and write down every fault with its place. Cure them, worst first; move parts where that is the real cure. Faults that several careful passes missed on other boards:
   - copper of another net within reach of a washer, a cable lug or a metal shell, on either side;
   - a guard around a high-ohm node that is covered by solder mask, or has gaps: it stops surface leakage only where it is bare and closed;
   - parallel shunts or parts whose sense line is tapped at one of them; a sense line that ends in the pour instead of at the pad;
   - a large current that crosses the board on one layer while the other is free beneath it;
   - an enable, gate or control pin that is undefined when a cable or a supply is missing (a circuit matter: do not change it, warn in print and say it).
3. **Finish** for the people who have to build, connect, use and repair it.
   - References beside their own part and nearer to it than to any other, not under a body, on a pad or via or across other print; 0.8 mm or more where there is room.
   - A mark or reference moves with its part. Marks that stay visible after assembly: pin 1 of every chip, cathode of every diode and light, "+" of every polarised capacitor.
   - At every connector pin, wire pad and bolt its name and polarity, at the pin itself, on the side where the user works and on the side where it is soldered. Limits and warnings where a wrong connection destroys something. What lights, buttons, jumpers and test points mean; the order of assembly where one part covers another.
   - Print only what the circuit text, the net at the pad or a data sheet proves; anything else is a question in your reply. A switched return is not "GND", a pad behind a fuse does not get the name of the input.
   - Reliefs for small parts, on both pads alike, and for hand-soldered pads (wide spokes for large current); solid only in switching loops, at driver grounds, shunts and cooling pads. No via hole in or touching a small solder pad.
4. **Check**: list every word and reference with the nearest pad and its net, by script, and read the list against the circuit. Look at both sides once more. Rules and connections last, on the file you hand in: after the last change refill the zones, save, and run KiCad's check on `out/board.kicad_pcb` once WITHOUT refilling and once with; both must show no error and nothing open.

If time is short, 1 and 2 come before 3. End your own processes by process number, never by name.
