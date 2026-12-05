# A0 Base Board

Board `absmach-s0-a0` from https://github.com/absmach/s0 at `9b12dd35dd39`, file `a0/a0.kicad_pcb`. Licence Apache-2.0 (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/absmach/s0/9b12dd35dd397f82a639eab4c69ab47ba6c27dfd/a0/README.md, https://raw.githubusercontent.com/absmach/s0/9b12dd35dd397f82a639eab4c69ab47ba6c27dfd/README.md.

## Description (upstream)

A0 is the base board of the modular A0 IoT gateway, built around an ESP32-C6 module (RISC-V, Wi-Fi 6, Bluetooth 5, IEEE 802.15.4).

About the ESP32-C6:
The ESP32-C6 is Espressif's first Wi-Fi 6 SoC, integrating 2.4 GHz Wi-Fi 6 (802.11ax), Bluetooth 5 (LE) and IEEE 802.15.4 (Thread/Zigbee) radio connectivity in a single low-power chip (product page).

Spec | Details
CPU | High-performance 32-bit RISC-V core, up to 160 MHz, plus a low-power (LP) 32-bit RISC-V core, up to 20 MHz
Memory | 320 KB ROM, 512 KB SRAM, external flash
Wireless | 2.4 GHz Wi-Fi 6 (802.11ax, 20 MHz) with 802.11 b/g/n (20/40 MHz) backward compatibility; OFDMA up/downlink, downlink MU-MIMO, Target Wake Time (TWT); Bluetooth 5 LE with coded PHY long-range and 2 Mbps high-throughput PHY; IEEE 802.15.4 for Thread/Zigbee
GPIO | 30 (QFN40) or 22 (QFN32) programmable GPIOs
Peripherals | SPI, UART, I2C, I2S, RMT, TWAI, PWM, SDIO, Motor Control PWM, 12-bit ADC, temperature sensor
Security | RSA-3072 secure boot, AES-128/256-XTS flash encryption, digital signature and HMAC peripherals, hardware cryptographic accelerators, Trusted Execution Environment (TEE) for privilege/software separation
Software | Open-source ESP-IDF; ESP-Hosted / ESP-AT for co-processor use; ESP RainMaker; Zephyr support

Wi-Fi 6 features (OFDMA, MU-MIMO, TWT) deliver low latency and long battery life even in congested RF environments, while combined Wi-Fi + BLE + 802.15.4 support makes it a natural fit for Matter end-point devices, Thread Border Routers, and Zigbee bridges.

Overview:
A0 provides everything needed to power and run the gateway, while pushing all radio/cellular connectivity onto removable expansion modules:

- ESP32-C6 module on top — main compute + Wi-Fi/BLE/802.15.4 connectivity, with hardware secure boot, flash encryption, and a TEE.
- Power:
 - USB-C power input
 - External power supply input
 - Battery support (with charging)
- Expansion: two module slots, BUS1 and BUS2, where any of the following modules can be plugged in:
 - SIM7080G — NB-IoT/LTE-M cellular + GNSS
 - WMBUS — Wireless M-Bus radio
 - E07-400M10S — Sub-GHz radio (400 MHz, 10 dBm)

Manufacturing:
Gerber and assembly outputs are in jlcpcb/ (gerber/ and production_files/).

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

- 4 copper layers; outline 54.63 × 86.28 mm; 131 footprints, 124 nets.
- Corpus tags: 4layer, rf, usb2.
- Parts: ICs: 2× AMS1117-3.3, SMXS-02K-TP, MCP73831-2-OT, ESP32-C6-MINI-1/U, XL1509-5.0; connectors: 4× Conn_01x08 [PinSocket_1x08_P2.54mm_Vertical], BAT_JST_01x02 [JST_EH_B2B-EH-A_1x02_P2.50mm_Vertical], Screw_Terminal_01x02 [TerminalBlock_MaiXu_MX126-5.0-02P_1x02_P5.00mm], ESP32 USB [USB_C_Receptacle_G-Switch_GT-USB-7010ASV], Conn_ARM_JTAG_SWD_10 [PinHeader_2x05_P1.27mm_Vertical], Beagle P9 [PinHeader_2x23_P2.54mm_Vertical], Beagle P8 [PinHeader_2x23_P2.54mm_Vertical]; switches: 2× SW_Push [SW_Push_SPST_NO_Alps_SKRK], SMXS-08K-TP [C5439767]; also 11 resistors, 14 capacitors, 1 inductors, 8 diodes, 2 leds.
