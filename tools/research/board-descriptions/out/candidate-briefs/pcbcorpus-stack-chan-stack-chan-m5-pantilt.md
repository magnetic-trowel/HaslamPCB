# Stack-chan schematics

Board `pcbcorpus-stack-chan-stack-chan-m5-pantilt` from https://github.com/stack-chan/stack-chan at `2f6b5a65e302`, file `schematics/m5-pantilt/m5-pantilt.kicad_pcb`. Licence Apache-2.0 (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/stack-chan/stack-chan/2f6b5a65e30278fdbd1c5114cab6d42cdb7b7a0d/schematics/README.md, https://raw.githubusercontent.com/stack-chan/stack-chan/2f6b5a65e30278fdbd1c5114cab6d42cdb7b7a0d/README.md.

## Description (upstream)

Feature:
* Drive two servos
 * PWM * 2ch or
 * Serial * 2ch
* M5Unit PortB
* External 5V Power Supply
* Battery, which can be charged through M5Stack.
* (Optional) Power switch

Parts list:
See the parts list on our GitHub Pages (under construction)

PWM (SG90):
Pros: Low cost
* Very low cost (~500yen), easy to find.
* PortC (serial communication) is available for users.

Cons: Difficult to control and having a (small) safety risk.
* Difficult to change its angle smoothly.
* Inrush current is high and may cause the M5Stack to power down in rare cases. SG90 possibly get very hot and may emit smoke when overloaded, such as when the angle exceeds the physical limits of the Stack-chan.
* Cannot control torque ON/OFF. Twisting the Stack-chan's head while the torque is ON may result in servo damage.

Serial (RS304MD):
Pros: High functionality
* Complex control such as speed limit is possible. Since the current servo angle can be read, we can make rich functions such as changing the action according to the direction of the stuck-chan's face.

Cons: High cost and having a bit large size.
* It is relatively expensive (~3,000 yen)
* Users cannot use PortC. 
* Because RS304MD is a bit larger than SG90, it sticks out slightly behind the body.

SMD PCB Manufacturing:
You can place an order for SMD (Surface Mount Device) PCBs with PCB manufacturers like JLCPCB using the following files (links to be added):

- Gerber Files
- BOM (Bill of Materials)
- CPL (Component Placement List)

(A guide on how to place an order will be posted soon.)

Project context (repository README):

日本語

Stack-chan is an open-source, JavaScript-driven, super-kawaii robot built with M5Stack.

This repository provides firmware with M5StackChan CoreS3 as its standard configuration, user applications called MODs, browser development tools, cases, and schematics.

- Video (with English subtitles): 
- Official hashtag: #stackchan | #ｽﾀｯｸﾁｬﾝ (JP)

Supported hardware:
The distributed firmware supports M5Stack, M5Stack Core2, M5Stack CoreS3, and M5StackChan CoreS3.
M5StackChan CoreS3 is the standard configuration and the target used for physical-device release validation.

Firmware for Stack-chan RT and Takao Core2 + SG90 can be built from source.
See the firmware guide for target-specific commands and constraints.

To build the hardware yourself, see the case guide for parts and assembly instructions.
See the schematics for board information.

Development:
- Firmware development
- MOD development
- Firmware API
- Contribution guide
- Latest release
- Development roadmap

Contributing:
Feature requests, bug reports, and pull requests are welcome.
Read the contribution guide, or open an issue.

To support the project financially, visit the GitHub Sponsors page.

## Measured from the board (withhold for a description-only test)

- 2 copper layers; outline 50.0 × 50.0 mm; 39 footprints, 41 nets.
- Corpus tags: 2layer, battery.
- Parts: ICs: MAX3485; connectors: 2× Conn_01x03 [JST_EH_B3B-EH-A_1x03_P2.50mm_Vertical], Conn_01x04 [JST_PH_S4B-PH-K_1x04_P2.00mm_Horizontal], BAT [JST_PH_B2B-PH-K_1x02_P2.00mm_Vertical], 5V_POWER [JST_XH_B2B-XH-A_1x02_P2.50mm_Vertical], Conn_02x15_Odd_Even [PinSocket_2x15_P2.54mm_Vertical_SMD], Conn_02x15_Odd_Even [PinHeader_2x15_P2.54mm_Vertical_SMD]; switches: SW_SPDT [SW_CuK_OS102011MA1QN1_SPDT_Angled]; also 15 resistors, 5 capacitors, 2 diodes, 2 transistors.
- Title block: title: M5PanTilt; rev: 1.
