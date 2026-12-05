# Cynthion: hardware design for a USB test instrument

Board `greatscottgadgets-cynthion-hardware-cynthion` from https://github.com/greatscottgadgets/cynthion-hardware at `13aa71c2fb0b`, file `cynthion.kicad_pcb`. Licence CERN-OHL-P-2.0 (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/greatscottgadgets/cynthion-hardware/13aa71c2fb0be3837cd2ec580ee5d2c25fc1c678/README.md.

## Description (upstream)

Cynthion is an open source hardware tool for building, testing, monitoring, and experimenting with USB devices. It is the primary platform for the LUNA USB gateware library based on Amaranth HDL.

Schematic PDF and fabrication outputs may be found in release archives. See the Cynthion Documentation for additional information.

Cynthion is designed in KiCad, an open source electronic design automation package.

## Measured from the board (withhold for a description-only test)

- 6 copper layers; outline 56.0 × 56.0 mm; 348 footprints, 375 nets.
- Corpus tags: 6plus, bga, ddr, diff-pairs, fpga, usb2.
- Parts: ICs: 3× USB3343-CP, 2× FUSB302B, 2× DPO2036, ATSAMD11, 3V3REG, 2V5REG, W25Q32JVSS, PAC1954, 1V15REG, ECP5-BGA256, HyperRAM, 1V8REG; timing: Osc60MHz; connectors: 6× SPRING_CONTACT [BW0033AG-L3.4W0.9H1.8], 3× USB_C [USB_C_Receptacle_HRO_TYPE-C-31-M-12], USB_A [USB_A_Kycon_KUSBXHT-SB-AS1N-B30-NF_Horizontal], TC_SWD [Tag-Connect_TC2030-IDC-FP_2x03_P1.27mm_Vertical], PMOD_A [PinSocket_2x06_P2.54mm_PMOD], PMOD_B [PinSocket_2x06_P2.54mm_PMOD], MCU_SWD [SWD_CONNECTOR_LARGE_BOX], MEZZANINE [Amphenol_10132798-03]; switches: BTN_RESET [SW_Tactile_SPST_Angled_TC-1109DE-B-F], BTN_PROGRAM [SW_Tactile_SPST_Angled_TC-1109DE-B-F], BTN_USER [SW_Tactile_SPST_Angled_TC-1109DE-B-F]; also 133 resistors, 77 capacitors, 19 diodes, 11 leds, 16 transistors.
- Title block: title: ${TITLE}; rev: ${VERSION}; company: ${COPYRIGHT}; comment 1: ${LICENSE}.
- Text on the board: powered by LUNA / front component bodies, excluding connectors and buttons: maximum height: 2.5 mm maximum LED height: 0.6 mm minimum distance from board edge: 1.5 mm minimum distance from mounting hole centers: 3 mm / mezzanine area front height clearance from PCB: 7.0 mm / mounting holes: 4x ø2.2 mm (M2) / 6x landing pads for spring contacts distance from back side of PCB: 1.5 mm.
