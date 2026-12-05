# Jetson Orin Baseboard ICT Bottom Board

Board `antmicro-job-ict-bottom-board-job-ict-bottom-board` from https://github.com/antmicro/job-ict-bottom-board at `da6b6f214dc3`, file `job-ict-bottom-board.kicad_pcb`. Licence Apache-2.0 (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/antmicro/job-ict-bottom-board/da6b6f214dc32e67b9be174c3d0cfadd8903704f/README.md.

## Description (upstream)

Overview:
This project includes PCB design files for a board which allows to perform In-Circuit Testing (ICT) of Antmicro's Jetson Orin Baseboard.
It contains a set of spring-loaded needle probes that connect to the relevant testpoints on the bottom side of the Jetson Orin Baseboard.
This allows to perform In-Circuit driving of DC/DC enable signals and measure the resulting voltages on the board under test. 
The Jetson Orin Baseboard ICT Bottom Board should be used with the ICT Baseboard which performs the actual testing. 

The design files were prepared in KiCad 9.x.

Key features:
* Spring loaded test probes matching the notable testpoints exposed on the Jetson Orin Baseboard
* Four bi-color (Red/Green) LEDs for status indication
* ESD protection for all IO channels
* Compatible with ICT Baseboard

Licensing:
This project is published under the Apache-2.0 license.

## Measured from the board (withhold for a description-only test)

- 2 copper layers; outline 150.0 × 150.0 mm; 259 footprints, 107 nets.
- Corpus tags: 2layer.
- Parts: connectors: 23× Harwin_1x1_H17.75mm_Drill0.8mm_S13-503 [PogoPin_Harwin_1x1_H17.75mm_Drill0.8mm_S13-503], 7× PinHeader_2x6_P2.54mm_Drill1.1mm_Horizontal [PinHeader_2x6_P2.54mm_Drill1.1mm_Horizontal], 2× Harwin_1x1_H17.75mm_Drill0.8mm_S13-503_CUSTOM [PogoPin_Harwin_1x1_H17.75mm_Drill0.8mm_S13-503], 2× Harwin_1x1_H17.75mm_Drill0.8mm_S13-503_CUSTOM_Oblong [PogoPin_Harwin_1x1_H17.75mm_Drill0.8mm_CUSTOM_S13-503]; also 39 resistors, 7 capacitors, 21 diodes, 2 leds, 9 transistors.
- Text on the board: Jetson Orin Baseboard ICT Bottom Board Rev. ${REVISION}   07/2025 / JOB Signal: TP30 (USBC_HPD) / JOB Signal: SYS_SDA 	SYS_SCL / JOB Signal: TP32 (USBC1_FAULT_N) / JOB Signal: TP3 (~{MOD_SLEEP}) / JOB Signal: TP13 (U6-Pin30) / MISO SCLK    MOSI CS0 EEPROM_PWR.
