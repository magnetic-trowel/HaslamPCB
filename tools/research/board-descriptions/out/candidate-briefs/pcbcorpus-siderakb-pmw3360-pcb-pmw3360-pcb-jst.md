# PMW3360 PCB

Board `pcbcorpus-siderakb-pmw3360-pcb-pmw3360-pcb-jst` from https://github.com/siderakb/pmw3360-pcb at `cd8874d863a4`, file `pmw3360_pcb_jst/pmw3360_pcb_jst.kicad_pcb`. Licence CERN-OHL-P-2.0 (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/siderakb/pmw3360-pcb/cd8874d863a454403262b8525a7f16351b66f0b8/README.md.

## Description (upstream)

- DNI: don't install.
- SMD 0603 (Imperial) aka 1608 Metric.
- PMW3360 needs to be used with LM19-LSI lens.
- R1 is optional/additional RESET pull up resistor, RESET pin of PMW3360 has a built in weak pull up circuit.
- J1 connector have the following options:
 - 2.54mm pin header: pmw3360_pcb_pinheader/
 - 0.5mm FFC/FPC: pmw3360_pcb_ffc/
 - JST GH 1.25mm: pmw3360_pcb_jst/
- U2 LDO regulator have the following options:

Please refer to:
- 2.54mm pin header: pmw3360_pcb_pinheader/
- 0.5mm FFC/FPC: pmw3360_pcb_ffc/
- JST GH 1.25mm: pmw3360_pcb_jst/

2.54mm Pin Header | 0.5mm FFC/FPC

PixArt PMW3360DM-T2QU optical mouse sensor breakout board, can be operated with either a 1.8V or 3.3V voltage level. 
Also look at PMW3610 PCB.

Demo video 1, Demo video 2

PCB:
Online preview available here, powered by KiCanvas.

PCB Dimensions & Characteristics:
Please refer to:
- 2.54mm pin header: pmw3360_pcb_pinheader/
- 0.5mm FFC/FPC: pmw3360_pcb_ffc/
- JST GH 1.25mm: pmw3360_pcb_jst/

> PCB sizes vary among different connector editions.

Voltage-Level Config:
3 configs available:

 | 3.3V | 1.8 with LDO | 1.8V without LDO
VIN Typ. | 3.3V | (VDD + 0.2V) ~ 5.5V | 1.8V
VIN Max. | 3.6V | 5.5V | 2.1V
JP1 | [1-2 3] | [1 2-3] | [1-2-3]
Note | | | U2, R4, C3~5 can be omitted

Jumper:
JP1 Config | | Description
[1-2 3] | 2 and 1 close, 3 NC | VIO = VIN
[1 2-3] | 2 and 3 close, 1 NC | VIO = VDD (i.e. LDO output)
[1-2-3] | 1, 2 and 3 close | VIO = VDD = VIN (LDO bypass)

Operating Voltage Range:
- VDD: 1.8 ~ 2.1V (i.e. LDO Vout)
- VIO: VDD ~ 3.6V (i.e. VDDIO)
- VIN: Depends on Voltage-Level config

## Measured from the board (withhold for a description-only test)

- 2 copper layers; outline 27.0 × 28.0 mm; 20 footprints, 18 nets.
- Corpus tags: 2layer.
- Parts: ICs: PMW3360DM-T2QU, TLV74318PDBVR; connectors: Conn_01x08 [JST_GH_SM08B-GHS-TB_1x08-1MP_P1.25mm_Horizontal]; also 4 resistors, 5 capacitors.
- Title block: title: PMW3360 PCB; rev: J.1; company: SideraKB; comment 1: Open Source Hardware, CERN-OHL-P v2; comment 2: PMW3360DM-T2QU optical mouse sensor breakout board; comment 3: JST GH 1.25mm Connector.
