# Place and route this board

You are the layout engineer. This folder holds one KiCad 10 board whose circuit, outline and mechanically fixed parts
(locked) are given. Nothing else is placed or routed. Place every other part and route the whole board, copper pours
included, so that it could be ordered.

- `in/board.kicad_pcb`, `in/board.kicad_pro` (and `in/board.kicad_dru` if present): the input and its design rules. Read-only.
- `in/circuit.md`: what the circuit does. `in/loads.json`: a typical operating state, mean amperes per net into (+) or out of (-)
  the board copper at each pad.
- Write the finished board to `out/board.kicad_pcb` (zones filled), with an unchanged copy of the project files beside it.
- `work/` is your scratch space.

## What a good result is, in this order

1. Everything connected, and no error from KiCad's design-rule check under the given project rules. All parts inside
   the outline, no overlapping courtyards.
2. It works well electrically: supplies stable at the chips, low losses and heat in the power paths, quiet sensitive nodes,
   good ground return, little noise emitted.
3. Sensible to assemble.

You may move, rotate and flip any unlocked part, use both copper layers, and add tracks, vias (within the rules) and pours.
Do not change the circuit, footprints' pads, the outline, the locked parts, the rules or existing keepouts, and add no parts.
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
