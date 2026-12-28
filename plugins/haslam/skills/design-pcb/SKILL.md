---
name: design-pcb
description: Design a printed circuit board with HaslamPCB, from a plain-language brief (or an existing unplaced KiCad board) to a placed, routed and checked KiCad board and JLCPCB fabrication files. Use when the user wants to design, lay out, place or route a PCB, or asks for haslam by name.
---
<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Design a PCB with HaslamPCB

For review of an existing layout's connectivity, current distribution or
voltage drop, use the lightweight review-pcb skill. It does not need the full
installation below.

You write the circuit; haslam's commands do the geometry and the checks. HaslamPCB is a beta: never tell the user a board
is ready to order because the checks passed.

## 1. Get the tools

1. Find a checkout: the current repository if it has `haslam/` and `quickstart.sh`, else `$HASLAM_REPO`, else `~/HaslamPCB`.
2. None: ask before installing (about 5 GB: KiCad 10, a router build, Python packages; Ubuntu 22.04 or 24.04, also under WSL 2, x86-64), then
   `git clone https://github.com/magnetic-trowel/HaslamPCB ~/HaslamPCB && cd ~/HaslamPCB && bench/scripts/setup.sh --all`.
   On another system, use the container described in the checkout's `README.md`.
3. Check: `source bench/.venv/bin/activate && haslambench doctor --pipeline`. Fix every FAIL before going on.

## 2. Agree on the brief

Ask only what changes the circuit and the brief leaves open: supply voltage range, loads and currents, connectors, size and
mounting limits, quantity, 2 or 4 layers. State your assumptions for the rest. Mains voltage, large lithium packs,
vehicles and anything whose failure could hurt someone: say plainly that a qualified person must review it.

## 3. Do the work

Read `docs/agents/design-a-board.md` in the checkout and follow its stage table. It is the only document you need to
start; open the pages it links when a stage calls for them. Do not read the README or `docs/` in bulk.

- Existing unplaced `.kicad_pcb` (schematic already done): copy it with its `.kicad_pro` and `.kicad_dru` into a work folder and run
  `tools/research/llm-design/synth/scripts/layout.sh BOARD.kicad_pcb OUTDIR 1`. Never write over the user's file.
- Long stages take minutes to hours: run each in the background and tell the user what is running.
- Take every rating and pinout from the datasheet, with its page. Never from memory.

## 4. Hand over

Give the user the board file, a picture, and:
- KiCad's DRC result (errors, unconnected) from the re-opened board;
- what you assumed, what is unverified, and every open question;
- the review's findings. It must come from a reader who did not write the design (stage 10);
- what to check before ordering: the schematic against the datasheets, connector orientation, and part rotations in the
  fab's preview. The automatic circuit checks miss most mistakes on unfamiliar circuits.

Do not place an order.
