# BLDCM Electronics

Board `pcbcorpus-brenocq-bldc-motor-bldcm-power` from https://github.com/brenocq/bldc-motor at `b74fb1d7a463`, file `electronics/BLDCM-Power/BLDCM-Power.kicad_pcb`. Licence MIT (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/brenocq/bldc-motor/b74fb1d7a4637e437ef5a33e78a36db7c28fac7e/electronics/README.md, https://raw.githubusercontent.com/brenocq/bldc-motor/b74fb1d7a4637e437ef5a33e78a36db7c28fac7e/README.md.

## Description (upstream)

These KiCad projects were made with KiCad 9.0, make sure to use the same version or a newer one.

The schematic PDFs are available in BLDCM-Power/BLDCM-Power.pdf and BLDCM-MCU/BLDCM-MCU.pdf. The Gerber files and interactive BOM can be found in the release section of the repository.

> [!IMPORTANT]
> This project depends on the BrenoCQ KiCad library, included as a Git submodule. To ensure all symbols, footprints, and 3D models are available, you must initialize the submodules:
> ```bash
> git submodule update --init --recursive

Project context (repository README):

> [!NOTE]
> This project is currently in active development. Features and documentation are subject to change.

Project Overview:
This project aims to develop a high-precision Brushless DC (BLDC) motor controller from scratch, covering both hardware and firmware aspects. The controller is designed for advanced motor control applications, leveraging a powerful STM32 microcontroller, a dedicated motor driver IC, and comprehensive sensing capabilities for precise operation and rotor position estimation.

The core of the system is a custom two-board stack: an MCU board housing the main control logic and a power board managing motor drive and sensing.

Mechanical:
The mechanical aspects of this project are centered around integrating the custom electronics with an off-the-shelf EM3215 BLDC motor. It's important to note that, for this specific project, the motor's original windings are being utilized, and there are no plans to re-wrap the wire around the coils. The mechanical folder contains various CAD files (FreeCAD) for components like the rotor adapter, chassis, and PCB cutouts, ensuring a perfect fit and robust assembly.

Electronics:
The electronics consist of two interconnected custom-designed Printed Circuit Boards (PCBs), designed using KiCad. Both boards are 4-layer designs to facilitate efficient signal routing and power integrity. A Molex PCB stack connector is used to establish a robust electrical connection between the MCU and Power PCBs.

MCU PCB (Top Board):
The top

## Measured from the board (withhold for a description-only test)

- 4 copper layers; outline 32.0 × 32.0 mm; 60 footprints, 60 nets.
- Corpus tags: 4layer, diff-pairs, usb2.
- Parts: ICs: 4× BAT54S, 3× INA240A1PWR, TPS2115ADRB, LDO40LPU50RY, TCAN1462, LDLN030G33R, TMC6300-LA; connectors: 2× 505578-0460 [505578-0460], 53048-0310 [53048-0310], 501920-3001 [501920-3001], FTSH-107-01-L-DV-K [FTSH-107-01-L-DV-K-TR], 217179-0001 [217179-0001]; also 24 resistors, 17 capacitors, 1 diodes.
- Text on the board: BLDCM-Power.
