# control_board

Board `pcbcorpus-ikajdan-reflow-hot-plate-control-board` from https://github.com/ikajdan/reflow-hot-plate at `d010bf531b21`, file `hardware/control_board/control_board.kicad_pcb`. Licence MIT (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/ikajdan/reflow-hot-plate/d010bf531b21eb3f7932e7c0831125a53e426cb1/README.md.

## Description (upstream)

Reflow Hot Plate

 Features •
 Design •
 Hardware •
 Desktop Application •
 Firmware •
 Gallery •
 Usage •
 Citation •
 License

The STM32-Based Reflow Hot Plate Project is an open-source initiative aimed at creating a reflow soldering hot plate using the STM32 microcontroller. This project provides an affordable and customizable solution for hobbyists looking to solder surface-mount components onto printed circuit boards with precision and control.

Features:
- IMS PCB heatbed capable of reaching 210°C, with uniform thermal distribution.
- PID-based temperature control with ±5°C accuracy.
- Redundant sensing with PT100 RTD (ADC) and K-type thermocouple (MAX6675 via SPI).
- User interface with OLED (I²C), tactile buttons, and LEDs.
- USB CDC connectivity for desktop control and logging.
- Safety features: watchdog, over-temp detection, error recovery.
- Modular design: heatbed, control board, and front panel separable.

Design:
The device operates with a 24V, 5A external power supply and includes a fuse for protection. A buck converter steps down the voltage, followed by a linear regulator that ensures stability for the analog circuitry.

For temperature measurement, two sensors provide redundancy:
- A PT100 RTD connects to the ADC of the microcontroller.
- A thermocouple (TC) interfaces via SPI using a dedicated IC.

An STM32 microcontroller manages the system due to its extensive documentation, peripheral options, and familiarity. It:
- Controls temperature in a closed loop using PWM to regulate the heating element.
- Handles the user interface, with a screen displaying temperature and status, and buttons for menu navigation and operation.

A USB CDC connection enables communication with a desktop application for remote control and temperature monitoring.

The heating element uses an IMS PCB, allowing customization of size, temperature, and power. It can be replaced if damaged.

The reflow plate includes safety features such as over-temperature, overcurrent, and short-circuit protection for reliability.

The hardware consists of three main parts:
1. Heatbed – Heats the PCB.
1. Control board – Manages heating and user interaction.
1. Front panel – Displays status and allows user input.

 Block diagram of the project.

Hardware:
The electronic hardware is designed using KiCad. It includes the following components:

- STM32 microcontroller (STM32F103 series)
- N-Channel Power MOSFET for controlling the heating element
- Thermocouple and PT100 sensor for temperature measurement
- OLED display for real-time temperature and soldering progress information
- Buttons for user interaction
- USB-C connector for communication
- Power supply circuitry

The mechanical hardware is designed using FreeCAD. It includes the following components:

- Front panel mask
- Front panel brackets
- Gooseneck mounting

These components are designed to be 3D printed and assembled together to create a complete device.

For detailed hardware schematics, PCB layout and CAD models, please refer to the Hardware directory.

 Front and rear view of the control board.

 Front and rear view of the hot plate.

 Front and rear view of the front panel.

Desktop Application:
A GTK-based Python application (PyGObject) provides live plotting of current and target temperature, displays system state and heating stage, and allows process start/abort via USB. It can log session data to CSV and includes a device emulator using virtual serial ports (socat + pyserial) for development and testing.

 Front and rear view of the front panel.

Citation:
If you find this project useful for your research, consider citing it using the following BibTeX entry:

## Measured from the board (withhold for a description-only test)

- 2 copper layers; outline 80.0 × 80.0 mm; 125 footprints, 92 nets.
- Corpus tags: 2layer, diff-pairs, motor, stm32, usb2.
- Parts: ICs: TLV76133DCYR, USBLC6-2SC6, TLP183, LMR38010SDDAR, MCP6N11T-005E, MAX6675, STM32F103CBT6, MCP6001T; timing: 8MHz; connectors: 2× Conn_01x01 [Pad_D5mm_H2.2mm_Via], Panel [52808-1070], Aux [PinHeader_2x05_P2.54mm_Vertical], 6.5/2mm [BarrelJack_CUI_PJ-063AH_Horizontal], RTD [JST_XH_B3B-XH-A_1x03_P2.50mm_Vertical], TC [JST_XH_B2B-XH-A_1x02_P2.50mm_Vertical], SWD [PinHeader_1x06_P2.54mm_Vertical], USB_C [USB4105-GF-A]; switches: Reset [SW_SPST_B3U-1000P], Power [SwitchWireRelief]; also 35 resistors, 23 capacitors, 2 inductors, 4 diodes, 6 leds, 2 transistors.
- Title block: title: Reflow Hot Plate Control Board; rev: ${REVISION}; company: Author: I. Kajdan; comment 1: Supervisor: A. Bondyra, Ph.D..
- Text on the board: Author: I. Kajdan.
