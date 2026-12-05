# KiCad Modules

Board `pcbcorpus-tmarhguy-alu-gate-xor-2in` from https://github.com/tmarhguy/alu at `5545c67f7027`, file `schematics/kicad/modules/gates/gate_xor/gate_xor_2in/gate_xor_2in.kicad_pcb`. Licence MIT (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/tmarhguy/alu/5545c67f7027008068e7385954e8dc7d158062fc/schematics/kicad/modules/README.md, https://raw.githubusercontent.com/tmarhguy/alu/5545c67f7027008068e7385954e8dc7d158062fc/README.md.

## Description (upstream)

This directory contains individual circuit modules organized by component type and specifications.

Migration Notes:
When organizing existing designs:
- Move 2-input AND gates → gate_and/gate_and_2in/
- Move 3-input AND gates → gate_and/gate_and_3in/
- Move 4-input AND gates → gate_and/gate_and_4in/
- Move 2-input OR gates → gate_or/gate_or_2in/
- Move 3-input OR gates → gate_or/gate_or_3in/
- Move 1-bit inverters → gate_inv/gate_inv_1bit/
- Move 8-bit inverters → gate_inv/gate_inv_8bit/
- Move multiplexers by size → mux/mux_*to1_8bit/

Last updated: 2026-01-08

Project context (repository README):

> Hybrid processor core: 624 hand-built discrete transistors + 2,864 in 74HC logic ICs = 3,488 total
> Website: alu.tmarhguy.com

University of Pennsylvania, School of Engineering and Applied Science

> [!NOTE]
> This is a personal, self-directed project, not a course assignment. Designed and built by a sophomore (Computer Engineering BSE) at Penn Engineering to understand computer systems from first principles.
> Project Status: PCB fabricated. Assembly and hardware verification in progress.
> Hybrid Design: 624 discrete hand-soldered CMOS transistors (core logic gates) + 46 standard 74HC logic ICs (multiplexers, XOR gates). See transistor count breakdown.

Figure 1 - Complete 8-bit Hybrid ALU (270mm × 270mm)

_A complete 8-bit Arithmetic Logic Unit (ALU) designed and built from discrete MOSFETs and standard logic ICs. This project demonstrates the fundamental principles of digital logic design, starting with transistor-level gates._

High-Level Block Diagram:
Figure 2 - ALU Datapath: Left-to-Right data flow from inputs to specialized execution units and final output stage. Thick lines represent 8-bit data buses; thin lines represent control signals.

Design Hierarchy: From Transistors to System:
Logic Block Design | SPICE Verification | KiCad Schematic | PCB Layout
NAND gate transistor layout | SPICE verification | Full ALU schematic | 270×270mm PCB render

Design flow: Transistor-level layout → SPICE simulation → Gate-level schematic → PCB fabrication

Option 4: Command Li

## Measured from the board (withhold for a description-only test)

- 2 copper layers; outline 72.0 × 42.5 mm; 19 footprints, 12 nets.
- Corpus tags: 2layer.
- Parts: also 16 transistors.
- Text on the board: XOR_OUT.
