# HackRF Pro: hardware design

Board `greatscottgadgets-hackrf-pro-praline` from https://github.com/greatscottgadgets/hackrf-pro at `359b98f24513`, file `praline.kicad_pcb`. Licence CERN-OHL-P-2.0 (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/greatscottgadgets/hackrf-pro/359b98f2451395408bc25dae64efa9fc518e93d0/README.md.

## Description (upstream)

HackRF Pro (code name: Praline) is the latest hardware platform for the HackRF project. It is a Software Defined Radio peripheral capable of transmission or reception of radio signals from 100 kHz to 6 GHz. HackRF Pro is designed to be backward compatible with software and hardware developed for use with HackRF One, whilst introducing many new features and improvements.

Software, project documentation, and support are centralized in the HackRF repository. Documentation can be viewed online at Read the Docs.

HackRF Pro (product page) is designed and manufactured by Great Scott Gadgets.

## Measured from the board (withhold for a description-only test)

- 6 copper layers; outline 120.0 × 75.0 mm; 581 footprints, 490 nets.
- Corpus tags: 6plus, bga, diff-pairs, fpga, mixed-signal, rf, usb2.
- Parts: ICs: 4× 74LVC1G86, 4× GT4227, 3× FM8625H, 3× MXD8638C, 3× 74LVC1G3157, 2× MXD8546F, 2× BGB741L7ESD, 2× AP22652, 2× LDO_2V5, RFFC5072, TVS_USB, MAX2831; timing: MCU_XTAL, RTC_XTAL, TCXO; connectors: 3× SMA [SMA_MyAntenna_A-SMA-KE-16.5A_EdgeMount], 2× HEADER_2x11 [PinSocket_2x11_P2.54mm_Vertical_Flipped], HEADER_2x13 [PinSocket_2x13_P2.54mm_Vertical_Flipped], LPC_JTAG [PinHeader_2x05_P1.27mm_Vertical], RF_SHIELD_FRAME [Laird_Technologies_BMI-S-230-F_50.8x38.1mm], USB_C [USB_C_Receptacle_HRO_TYPE-C-31-M-12]; switches: 2× SWITCH [SW_Tactile_SPST_Angled_PTS645Vx58-2LFS]; also 165 resistors, 211 capacitors, 32 inductors, 12 diodes, 6 leds, 12 transistors.
- Text on the board: front end plate.
