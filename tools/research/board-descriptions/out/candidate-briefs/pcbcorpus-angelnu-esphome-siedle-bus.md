# Siedle In-Home bus client

Board `pcbcorpus-angelnu-esphome-siedle-bus` from https://github.com/angelnu/esphome at `ad19ea140316`, file `devices/pcb-siedle-bus/kicad/siedle-bus/siedle-bus.kicad_pcb`. Licence Apache-2.0 (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/angelnu/esphome/ad19ea14031634deeee4e6820c2e613fb215778e/devices/pcb-siedle-bus/README.md, https://raw.githubusercontent.com/angelnu/esphome/ad19ea14031634deeee4e6820c2e613fb215778e/README.md.

## Description (upstream)

This PCB allows interacting with a Sidle In-Home bus and automatically trigger actions or connect it to home automation such as Home Assistant. It uses ESPHome as base firmware. The power comes from the bus so no additional power supply is needed.

Aisler PCB project

KiCad PCB - schematics and assembly

- Simulation of Girator:
3D Printed Box 

- 3D Printed box
- FreeCad file
 - fix PCB with 3x M2 screws up to 7mm long
 - use up to 3x 3mm wide screws to fix to the wall
 - cover slack: 0.15 mm (enough that it holds without screws)
 - all parameters of the box are in the Settings Spreadsheet that you can change with FreeCAD if you need to
 adjust to your case
- 3MF file - small box
- 3MF file - large box with placement template

Parts

- 1x U1 - ESP32-WROOM-32 with 8MB Flash
- 1x U2 - Step-down Buck Power MP1584EN Modul
- 1x 2 Pin Screw Terminal blocks
- 1x C2 - 1F 5V Supercapacitor
- 2x C3 - 220uF Elec 8x10.5 mm capacitor
- 3x Q1, Q4, Q5 - IRLML2402 MOSFET Transistor
- 2x Q2, Q3 - BC807 PNP Bipolar Transistor
- 1x program_port1 - 4 pin 2.54 mm Breakaway Board Connector Header
- 1x R10 - 0805 SMD 12 KOhms resistor (it can be 10K as well)
- 5x R1, R5, R6, 15, R16 - 0805 SMD 10 KOhms resistor
- 1x R7 - 0805 SMD 2 KOhms resistor
- 2x R8, R9 - 0805 SMD 1 KOhms resistor
- 1x R11 - 0805 SMD 200 Ohms resistor
- 1x R3 - 0805 SMD 120 Ohms resistor
- 2x R2, R4 - 0805 SMD 47 Ohms resistor
- 1x R12 - 0805 SMD 10 Ohms resistor
- 2x R13, R14 - 0805 SMD 0 Ohms resistor
- 2x C1, C11 - 0805 SMD 100 nF capacitor

Pins

- Bus connector (ETR not used). From top to bottom:
 - Tb-
 - Ta+
- Serial programming:
 - 3.3V
 - TX
 - RX
 - GND

Firmware

- You need to modify/create your own ESPHome.io definition and include the yaml in this folder
- Example for v1.0

Bus information:
The bus uses only 2 wires for communication and powering devices. A third wire is also present but not used here.

The bus provides 27V and can power client devices for up to 15mA (in the original board circuit there is a current limiter). It is very important to ensure that a high impedance is present to AC to not affect the bus communication. This is achieved in this project using a Girator. The girator in this project uses a MOSFET to implement the girator and implement a virtual coil.

To prepare the bus to send a message, the bus is first shorted with 200 Ohms. This triggers the power supply of the bus to lower the current and allow the bits of the message to be sent. To send the bits a resistor of 10 ohms in parallel to the 200 Ohms is used to signal a zero while the 200 Ohms signal a 1. Each bit is 2 ms.

The PCB in this project uses a PNP Bipolar transistor to detect the bus carrier (when the voltage is dropped) and the following message bits. An NPN MOSFET is used to add the resistors to the bus.

Message:
Each message sent in the bus has 32 bits:

- 31-29: 010
- 28-23: command
- 22-18: destination
- 17-14: destination bus
- 13-12: 010 (first bit might be 1)
- 10-06: source
- 05-02: source bus
- 01-00: 00 (first bit might be 1 - broadcast?)

ToDos:
- [x] switch to esp-idf framework

Project context (repository README):

This repository contains my devices based on ESPHome. Each yaml in this repository represents one of my devices and can be programed following the instructions bellow.

The devices folder contains the instructions for each device (firmware, schematics, 3D boxes, etc).

## Measured from the board (withhold for a description-only test)

- 2 copper layers; outline 43.5 × 37.0 mm; 37 footprints, 48 nets.
- Corpus tags: 2layer, esp32, rf, usb2.
- Parts: ICs: SRT_MPT1584EN_Module, ESP32-WROOM-32; connectors: Conn_01x02 [PhoenixContact_MCV_1,5_2-G-5.08_1x02_P5.08mm_Vertical]; switches: RESET [SW_SPST_PTS810], BOOT [SW_SPST_PTS810]; also 16 resistors, 5 capacitors, 2 diodes, 5 transistors.
- Text on the board: Siedle Interphone Bus rev6 2025.8.2 Angel Nunez Mencias.
