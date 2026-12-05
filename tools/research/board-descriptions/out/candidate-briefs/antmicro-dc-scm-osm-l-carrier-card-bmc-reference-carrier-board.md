# DC-SCM Carrier Card for OSM-L SoMs

Board `antmicro-dc-scm-osm-l-carrier-card-bmc-reference-carrier-board` from https://github.com/antmicro/dc-scm-osm-l-carrier-card at `9872a27b7ea9`, file `bmc-reference-carrier-board.kicad_pcb`. Licence Apache-2.0 (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/antmicro/dc-scm-osm-l-carrier-card/9872a27b7ea95172647ad79ec810d0a938d1b94c/README.md.

## Description (upstream)

Overview:
This project includes open hardware design files for a DC-SCM compliant PCB that supports System on Modules following the OSM-L standard specified by the SGet group.
The DC-SCM follows the interface and mechanical outline described in the 2.1 revision of the DC-SCM standard specified by the Open Compute Project community.
Apart from establishing a base DC-SCM compliant platform, the design includes a series of breakout connectors, jumpers and other supplementary circuitry for developing BMC software features for security, reliability, commissioning and benchmarking.

This DC-SCM card has been designed as a carrier board to an L-sized OSM design that combines a Lattice FPGA and an NXP i.MX943 series Application Processor (AP).

The PCB design files were prepared in KiCad 9.x

Key features:
* Landing pad for OSM-L type of SoM
* Realtek 1Gb Ethernet PHY (Realtek RTL8211FDI-CG)
* ITE IT6251 LVDS-DisplayPort bridge
* USB-C port with FTDI FT4232H for SoM debug and software integration
* USB-C port connected to the OSM-L SoM pads
* USB-C port connected to the HPM
* M.2 (key-M) expansion slot connected to the HPM
* Slot for removable BIOS memories connected directly to the HPM
* Optional on-board TPM connector

Licensing:
This project is published under the Apache-2.0 license.

## Measured from the board (withhold for a description-only test)

- 10 copper layers; outline 120.4 × 90.0 mm; 568 footprints, 1072 nets.
- Corpus tags: 6plus, diff-pairs, ethernet, mipi, pcie, usb2, usb3.
- Parts: ICs: 8× TPD4E05U06QDQARQ1, 4× NTS0104_DHVQFN, 3× NTB0104_DHVQFN, 2× TPS22976DPUR, 2× FUSB303B, 2× TS3A27518E_QFN, 2× AP22615B_TSOT26, 2× 74AUP2G132, 2× AP62301_TSOT, 74LVC06ABQ, USB2422-I_MJ, OSM-L_Carrier-side; timing: Resonator_27.12MHz_XRCGB, Resonator_12MHz_ABM8G, Resonator_27MHz_ABM7, Oscillator_32.768kHz_ECS_2520MV, Resonator_25MHz_XRCGB; connectors: 3× USB-C_Kycon_KUSBX-SL2-CS1N24-B-TR [USB-C_Receptacle_Kycon_KUSBX-SL2-CS1N24-B-TR], PinHeader_2x7_P2mm_MTMM-107-05-L-D-195-014 [PinHeader_2x7_P2mm_Drill0.9mm_MTMM], Tag-Connect_TC2050-IDC-NL_2x5_P1.27mm [Tag-Connect_TC2050-IDC-NL_2x5_P1.27mm], Bus_M.2_10131758-005RLF [Bus_M.2_Socket_Key_M_Amphenol_10131758-005RLF], JST_SH_1x4_BM04B-SRSS-TB-LF-SN [Conn_JST_SH_1x4_BM04B-SRSS-TB-LF-SN], PCB-Edge_DC-SCM-2.1_2x84_Rev-1-1 [PCB-Edge_DC-SCM-2.1_2x84_Rev-1-1], DisplayPort-Mini_Pulse_E9320-001-01 [DisplayPort-Mini_Receptacle_Pulse_E9320-001-01], Bus_RJ45_7498111120R [Bus_RJ45_7498111120R]; switches: 5× SW_KMR211NGLFS_SMD [SW_KMR211NGLFS_SMD], SW_CVS-02B [SW_DIP_SPSTx02_Slide_Copal_CVS-02xB_W5.9mm_P1mm]; also 264 resistors, 168 capacitors, 3 inductors, 8 diodes, 13 leds, 6 transistors.
- Text on the board: Rev. ${REVISION}  09/2025 / DC-SCM Carrier Board / PCB SHA: ######## / Insulator attachement.
