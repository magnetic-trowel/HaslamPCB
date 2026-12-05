# PCB Design Files

Board `pcbcorpus-vaaarad07-pcb-designs-cyclometer-v1` from https://github.com/Vaaarad07/PCB_Designs at `34fd3602b267`, file `Cyclometer/Cyclometer_v1.kicad_pcb`. Licence MIT (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/Vaaarad07/PCB_Designs/34fd3602b26703bab6a83cee57d19a18b5c466e3/README.md.

## Description (upstream)

Projects:
- About
- Cyclometer
- STM32F407 MVCU
- STM32F103 VCU
- STM32F103 Inverter VCU
- STM32F103 Test board

About:
This repo contains the PCB files designed by @Vaaarad07.
All of the designs are completely produced in KiCad 6, and each project directory contains the respective KiCad schematic and layout files. All of the PCB projects are manufactured and tested for their respective functionalities.
I am open for any kind of feedback, suggestion or discussion.

Cyclometer:
Cyclometer is a minimal dashhborad for bicycles used to accurately measure, store and display the speed, distance & time of the bike rides.
The board uses STM32F446 controller.

STM32407-MVCU:
This is a custom made 4-layer board using STM32F407, designed for Vegapod Hyperloop, a student team. The board is a part of a vehicle control system as the Master control Unit. The board connects to 5 separate vehicle control unit boards using DB9 cables and connectors over CAN bus,which are responsible for handling their sub-system specific functions.

Following are some of the features of the board ::
- 9-36V input power supply, which is divided into 2 separate buses of 5V and 3.3V respectively using power regulators
- 5 DB9 ports to connect the VCUs with CAN bus connections along with reserved GPIOs.
- DB9 port with RS232 to serial converter to connect an INS, Pollux 2 
- On-board RF-transceiver mount.
- 7-segment display
- SD Card slot
- 5-pin Debugger/programmer headers.
- Hardware reset.
- UART, SPI, ADC, DAC, I2C Connections
- 10 user LEDs with power-on LEDs.

STM32F103-VCU:
This is a custom made 2-Layer board using 
STM32F103, designed for Vegapod Hyperloop, a student team. The board is a part of a vehicle control system as a vehicle control Unit. The board connects to the Master vehicle control unit using DB9 cable and connector over CAN bus

Following are some of the features of the board ::
- Powered through either the Master control unit (5V) or from on-board power input (7-36V) which is further divided into two separate buses of 5V and 3.3V respectively.
- Connects to the Master control unit over CAN bus and reserved GPIOs.
- 4-pin debugger/programmer header.
- 5 user LEDs
- Hardware reset
- UART, SPI, I2C, ADC ports.

STM32F103-Inverter-VCU:
This is a custom made 2-Layer board using 
STM32F103, designed for Vegapod Hyperloop, a student team. The board is a part of a vehicle control system as a vehicle control Unit responsible for control of the inverter sub-system. The board connects to the Master vehicle control unit using DB9 cable and connector over CAN bus

Following are some of the features of the board ::
- Powered through either the Master control unit (5V) or from on-board power input (7-36V) which is further divided into two separate buses of 5V and 3.3V respectively.
- Connects to the Master control unit over CAN bus and reserved GPIOs.
- PWM headers connecting to the inverter driver circuit.
- 4-pin debugger/programmer header.
- Hardware reset.
- UART, SPI, I2C, ADC ports.

STM32f103-Test-Board:
This is a custom made 2-Layer board using the STM32F103 , designed for Vegapod Hyperloop, a student team. The board is designed for testing procedures of various peripherals of the controller and verification of the designed architecture of a vehicle control system.

Following are some of the features of the board ::
- Powered through either the DB9 connector(5V) or the on-board power input (7-36V) which is further divided into two separate buses of 5V and 3.3V respectively.
- CAN, UART, SPI, I2C, ADC, PWM peripheral ports.
- 4-pin debugger/programmer header.
- 7-segment display
- Hardware reset.

## Measured from the board (withhold for a description-only test)

- 2 copper layers; outline 58.83 × 94.03 mm; 88 footprints, 107 nets.
- Corpus tags: 2layer, battery, diff-pairs, memory, stm32, usb-c, usb2.
- Parts: ICs: STM32F446RCTx, MPU-6050, TP4056, LDK130-ADJ_SOT23_SOT353, AT24CS32-SSHM; timing: Crystal; connectors: LCD [PinSocket_1x04_P2.54mm_Vertical], USB_C_Receptacle [USB_C_Receptacle_XKB_U262-16XN-4BVC11], LCD [PinSocket_1x14_P2.54mm_Vertical],   [PinHeader_1x04_P2.54mm_Vertical], NRF [PinSocket_1x09_P2.54mm_Vertical], Conn_01x03_Male [PinHeader_1x03_P2.54mm_Horizontal], GPS [PinSocket_1x04_P2.54mm_Vertical], Conn_01x06_Pin [PinHeader_2x03_P2.54mm_Horizontal], Conn_01x06_Pin [PinHeader_1x06_P2.54mm_Horizontal]; switches: 2× SW_Push [SW_PUSH_6mm]; also 25 resistors, 24 capacitors, 11 leds.
- Text on the board: Main Batt / Backup Batt.
