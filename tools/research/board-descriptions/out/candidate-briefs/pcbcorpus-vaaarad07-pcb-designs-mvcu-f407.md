# PCB Design Files

Board `pcbcorpus-vaaarad07-pcb-designs-mvcu-f407` from https://github.com/Vaaarad07/PCB_Designs at `34fd3602b267`, file `STM32F407_MVCU/MVCU_F407.kicad_pcb`. Licence MIT (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/Vaaarad07/PCB_Designs/34fd3602b26703bab6a83cee57d19a18b5c466e3/README.md.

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

- 4 copper layers; outline 132.85 × 108.37 mm; 114 footprints, 170 nets.
- Corpus tags: 4layer, can, diff-pairs, memory, stm32.
- Parts: ICs: 74LS125, XB24CDMPIT-001, D168K, AMS1117-5.0, MAX232, 74LS47, AMS1117-3.3, STM32F407VGTx, MORNSUN-URB2405YMD-6WR3, MCP2551-I-SN, ACS712xLCTR-20A; timing: Crystal_GND24; connectors: 4× Conn_01x01_Male [PinHeader_1x01_P2.54mm_Vertical], 3× Conn_01x03_Male [PinHeader_1x03_P2.54mm_Vertical], 2× Uart [PinHeader_1x04_P2.54mm_Vertical], 2× Conn_01x02_Male [PinHeader_1x02_P2.54mm_Vertical], Conn_01x05_Male [PinHeader_1x05_P2.54mm_Vertical], SWD [PinHeader_1x05_P2.54mm_Vertical], Micro_SD_Card_Det_Hirose_DM3AT [microSD_HC_Hirose_DM3AT-SF-PEJM5], Conn_01x02_Male [PhoenixContact_MSTBVA_2,5_2-G_1x02_P5.00mm_Vertical], Conn_02x03_Counter_Clockwise [PinHeader_2x03_P2.54mm_Vertical]; switches: SW_Push [SW_PUSH_6mm_H5mm]; also 25 resistors, 30 capacitors, 14 leds.
- Text on the board: Designed By Varad / Main_PWR / Vegapod Hyperloop.
