# OCuLink to PCIe adapter

Board `antmicro-oculink-pcie-adapter-oculink-to-pcie-adapter` from https://github.com/antmicro/oculink-pcie-adapter at `6dbb2afa5311`, file `oculink-to-pcie-adapter.kicad_pcb`. Licence Apache-2.0 (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/antmicro/oculink-pcie-adapter/6dbb2afa5311c425ac2d3057646f83c626d0f8a2/README.md.

## Description (upstream)

Overview:
This project includes PCB design files for an adapter card which break-routes a regular OCuLink x4 connector into x16 PCIe edge card slot.
This board was designed for use with Antmicro Jetson Orin Baseboard OCuLink Expansion.
Please inspect the schematics and verify the connection diagrams if you plan to use that board with any other OCuLink-compliant accessories.
The PCB design files were prepared in KiCad 9.x

Key features:
- Supports 4x PCIe link via an OCuLink connector over an x16 card edge connector
- PCIe cards can be powered via USB-C Power Delivery, EPS-12V or Molex Nano-Fit connector
- Optional on-board PCIe clock generator for SRSI and SRNS clocking configurations
- Mechanical outline optimized for dual slot PCIe cards

Licensing:
This project is published under the Apache-2.0 license.

## Measured from the board (withhold for a description-only test)

- 4 copper layers; outline 58.0 × 135.0 mm; 165 footprints, 198 nets.
- Corpus tags: 4layer, diff-pairs, pcie, usb2, usb3.
- Parts: ICs: 3× LTC4412IS6, CYPD3177-24LQXQ, TPS56C230, 74AUP2G132, DSC557-0343FI1, SIC477ED-T1-GE3; connectors: Molex_Mini-Fit-Jr_2x4_39-28-8080 [MOLEX_39288080], Molex_Nano-Fit_1x2_SMD_1054301202 [Conn_Molex_Nano-Fit_1x2_SMD_1054301202], USB-C_GCT_USB4105-GF-A [USB-C_Receptacle_GCT_USB4105-GF-A], OCuLink_x4_Amphenol_G14A421211112HR_CUSTOM_device_side [Amphenol_G14A421211112HR], PCIe_x16_10146070-113Y0LF-vertical [AMPHENOL_10146070-113Y0LF]; also 58 resistors, 44 capacitors, 2 inductors, 12 diodes, 3 leds, 9 transistors.
- Text on the board: OCuLink to PCIe adapter Rev. 1.0.0  7/2025.
