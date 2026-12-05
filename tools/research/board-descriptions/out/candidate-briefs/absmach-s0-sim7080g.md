# SIM7080G Module

Board `absmach-s0-sim7080g` from https://github.com/absmach/s0 at `9b12dd35dd39`, file `modules/sim7080g/sim7080g.kicad_pcb`. Licence Apache-2.0 (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/absmach/s0/9b12dd35dd397f82a639eab4c69ab47ba6c27dfd/modules/sim7080g/README.md, https://raw.githubusercontent.com/absmach/s0/9b12dd35dd397f82a639eab4c69ab47ba6c27dfd/README.md.

## Description (upstream)

A plug-in expansion module for the A0 base board based on the SIMCom SIM7080G.

Overview:
The SIM7080G provides NB-IoT / LTE-M (Cat-M) cellular connectivity plus GNSS positioning. Plug it into one of the A0 base board's expansion slots (BUS1 or BUS2) to add a reliable cellular uplink for NB-IoT and LTE-M deployments.

Key Features:
- Cellular: NB-IoT and LTE-M (Cat-M) uplink
- GNSS: GPS/GLONASS/BeiDou/Galileo positioning
- Interface: connects to the ESP32-C6 over UART via the expansion bus
- Power: supplied from the expansion bus

Project context (repository README):

a0 is a modular IoT gateway built around the ESP32-C6 (RISC-V) platform, offering advanced wireless capabilities such as Wi-Fi 6, Bluetooth 5, and 802.15.4. It supports multiple connectivity options including NB-IoT/LTE-M, WMBUS, and sub-GHz, enabling secure and scalable IoT deployments across smart buildings, industrial environments, and city infrastructure.

Optimized for low-power, battery-powered operation and modular expansion, A0 integrates secure communication, local storage, and multiple radio interfaces to serve as a versatile edge gateway in modern IoT ecosystems. While it includes support for Wireless and Wired M-Bus, its primary focus is on broad IoT connectivity and interoperability.

🌟 Features:
- ⚙️ RISC-V Architecture: Powered by ESP32-C6 with a RISC-V core for efficiency and flexibility.
- 📡 Advanced Wireless Connectivity: Supports Wi-Fi 6, Bluetooth 5, and 802.15.4 for robust IoT networking.
- 🌐 Multiple Uplink Options: Provides NB-IoT/LTE-M for reliable data transmission.
- 🔋 Battery-Powered Operation: Optimized for low-power deployments with long-lasting battery support.
- 🔐 Advanced Security: Includes RSA-3072 secure boot, AES-128/256-XTS flash encryption, digital signature, HMAC identity protection, and hardware cryptographic accelerators for performance. Built-in Trusted Execution Environment (TEE) ensures secure software separation.
- 🛠️ Modular Design: Optional carrier boards adds NB-IoT/LTE-M, WMBUS, and sub-GHz radio support.
- 🔗 Flexible IoT Connec

## Measured from the board (withhold for a description-only test)

- 4 copper layers; outline 25.4 × 57.15 mm; 57 footprints, 77 nets.
- Corpus tags: 4layer, rf, usb2.
- Parts: ICs: TXB0108RGY, NANO SIM XG6P H1.35, SIM7080G; connectors: 2× Conn_Coaxial [U.FL_Hirose_U.FL-R-SMT-1_Vertical], 2× Conn_01x08 [PinHeader_1x08_P2.54mm_Vertical]; also 12 resistors, 12 capacitors, 3 diodes, 2 leds, 3 transistors.
