# M.2 to OCuLink Adapter

Board `antmicro-m2-oculink-adapter-antmicro-m2-oculink-adapter-hw` from https://github.com/antmicro/m2-oculink-adapter at `067f60727046`, file `antmicro-m2-oculink-adapter-hw.kicad_pcb`. Licence Apache-2.0 (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/antmicro/m2-oculink-adapter/067f60727046cd0c0db1d39c51c9396f89f48b65/README.md.

## Description (upstream)

Overview:
This project includes PCB design files that define a simple M.2 (M-key) to OCuLink adapter.
It can be used for connecting the on-board PCIe M.2 slots with remote PCIe devices via OCuLink cables. 
This board has been designed to be compatible with Antmicro's Jetson Orin Baseboard.

If you plan to use it with other pieces of hardware, please inspect the schematics and connection diagrams beforehand. 
The PCB design files were prepared in KiCad 9.x.

Key features:
- Compatible with Antmicro's Jetson Orin Baseboard
- Exposes 4 lanes of PCIe via an OCuLink connector
- M.2 (M-key)
- OCuLink connector (Amphenol G14A421211112HR)
- Compatible with 2280, 2260, 2242 M.2 mechanical form factors

## Measured from the board (withhold for a description-only test)

- 4 copper layers; outline 22.0 × 80.0 mm; 25 footprints, 58 nets.
- Corpus tags: 4layer, diff-pairs, partially-routed, pcie, usb3.
- Parts: connectors: PCB-Edge_M.2_Key-M [PCB-Edge_M.2_Key-M], OCuLink_x4_Amphenol_G14A421211112HR [Amphenol_G14A421211112HR]; also 13 resistors, 4 capacitors.
