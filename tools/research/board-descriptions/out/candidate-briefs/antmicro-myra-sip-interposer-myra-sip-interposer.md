# Myra System-in-Package Interposer

Board `antmicro-myra-sip-interposer-myra-sip-interposer` from https://github.com/antmicro/myra-sip-interposer at `ceee229f78ca`, file `myra-sip-interposer.kicad_pcb`. Licence Apache-2.0 (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/antmicro/myra-sip-interposer/ceee229f78ca006cc6f067bb3f81b72611341d6f/README.md.

## Description (upstream)

Overview:
This repository contains open hardware design files for Antmicro's Myra System-in-Package, a compact System-on-Module derived from Antmicro's Environment Sensor board.
The design replaces the MCU, FRAM and USB to UART converter with a single chip.

The SiP is also used in the Environment Sensor Myra Baseboard which extends it with temperature, pressure and humidity sensors, a USB-C connector, QWIIC connectors and an RTC battery pickup.

The design files were prepared in KiCad 7.

Key features:
* STM32G491REI6 MCU
* 128kB FRAM
* FT231XQ USB to UART converter
* 11.4 mm X 11.4 mm
* USB interface
* 2 x I2C interface
* SPI interface
* 3 GPIO pins

Licensing:
This project is published under the Apache-2.0 license.

## Measured from the board (withhold for a description-only test)

- 4 copper layers; outline 11.4 × 11.4 mm; 32 footprints, 81 nets.
- Corpus tags: 4layer, bga, diff-pairs.
- Parts: ICs: FT231XQ-R, STM32G491REI6, MB85RS1MTPW-G_WLP, Myra-231F1F08_CUSTOM_mirrored, NCP177AMX330TCG; timing: Oscillator_8MHz_ECS_1612MV, Resonator_32.768kHz_ECX-1210; also 5 resistors, 18 capacitors.
- Title block: title: Myra SiP Interposer; rev: 1.0.0; company: Antmicro Ltd; comment 1: www.antmicro.com.
