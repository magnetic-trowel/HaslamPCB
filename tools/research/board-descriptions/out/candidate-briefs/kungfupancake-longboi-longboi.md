# Longboi AFC controller

Board `kungfupancake-longboi-longboi` from https://github.com/KungfuPancake/longboi at `bf7c915679c4`, file `pcb/longboi.kicad_pcb`. Licence Apache-2.0 (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/KungfuPancake/longboi/bf7c915679c4c9a072b3677e5ea6487fac3dd107/README.md.

## Description (upstream)

Tired of the mess of cables in your BoxTurtle? Want to add a heated filament dryer chamber some time down the road? Want to control that cooling fan with PWM? This project is for you!

The Longboi sits behind the full width of the BoxTurtle front panel and allows very short cable runs of equal length from each respooler and extruder. It's equipped with a beefy STM32H723 MCU and can be controlled with CAN or USB. If using CAN it's also daisy chainable for 8, 12 or even more lanes!

Buying a complete board:
LDO will sell complete boards via various resellers. Production is currently unknown - check back later for updates!

PCB + Assembly by JLCPCB:
You can order assembled PCBs from pretty much any fab, although currently only production files tested with JLCPCB are available in jlcpcb/.
To order PCBs with assembly you'll have to go through their manufacturing wizard, using mostly standard settings. Although the JLC engineers will try and correct any mistakes, please do sanity checks on every page.
1. Upload longboi.zipinto the PCB quote form and select a quantity. Five PCBs is the minimum quantity, cost per board will be lower the more boards you order since most of the cost is setup fees. Select a solder mask color you like - green is usually cheapest. I highly recommend choosing ENIG as a surface finish, HASL is usually not worth the saved money on production boards. Leave all other settings on their default values. Check PCBA (assembly) on the bottom of the form. Click "Next".
2. Check if the PCB looks like it should, then click "Next".
3. Upload bom.csv for BOM, positions.csvfor CPL. Click "Next".
4. Check if all components look right, if there are stock shortages you will have to select replacement. Be very careful to select components that are equal or better in specs. If everything looks good, click "Next".
5. Check the placement of all components, especially if the first pin corresponds with the PCB markings. Slight inaccuracies on the big through hole connectors are okay, as they are hand soldered anyway. Click "Next".
6. You'll see a breakdown of all individual fees and prices. If you're flexible on the amount of PCBs you order you can try and see which amount has the best value to you.
7. Done!

Please be aware that the BOM only contains a fuse holder, the fuses (2410/1808) have to be sourced separately. 4A is a good value to start, depending on the heater you may or may not use the value can be scaled up or down accordingly.

PCB + assembling it yourself:
Order the PCBs anywere you want as the specs are very modest. Assembly of the board is an advanced task requiring lots of soldering, including hot air and/or using a reflow oven. If you don't feel comfortable with that, you should let the fab handle the assembly.

Please be aware that the BOM only contains a fuse holder, the fuses (2410/1808) have to be sourced separately. 4A is a good value to start, depending on the heater you may or may not use the value can be scaled up or down accordingly.

This is a general guideline how to proceed with flashing the Katapult bootloader (optional) and Klipper. If you struggle with the process or encounter errors on the way, especially when using CAN bus, try the detailed instructions and troubleshooting tips and tricks from Esoterical's CANBus guide.
Start with only USB connected via the JST header. When plugging in the USB cable into your computer, the 3.3V and USB LEDs should light up. Now you're ready for flashing!

Base BoxTurtle:
BOM:
* ~95g of primary color filament
* 7x M3x4x5 heat set insert (Voron style)
* 7x M3x10 SHCS
* (Optional) 7x M3x5 brass standoffs
* (Optional) 7x M3x4 SHCS

Print the following parts in your primary color:

* 1x skirt_front_hex_single.stl (no split parts available yet)

If you're not using brass standoffs, also print:

* 7x pcb_spacer_x7.stl

Print all parts using the BoxTurtle settings, make sure that you tuned your filament for shrinkage as the mounting holes won't line up otherwise.

## Measured from the board (withhold for a description-only test)

- 4 copper layers; outline 358.0 × 40.0 mm; 297 footprints, 258 nets.
- Corpus tags: 4layer, keyboard, usb2.
- Parts: ICs: 6× 74LVC1G126, 4× TMC2209-LA, 4× DRV8837, 2× SMF05CT1G-ES, 2× SN74LVC245APW, TPS56637RPAR, ME6211C33M5, STM32H723VGTx, TCAN332G, TPS2116DRL; timing: 25MHz; connectors: 21× Conn_01x03_Pin [JST_XH_B3B-XH-A_1x03_P2.50mm_Vertical], 7× Conn_01x02_Pin [JST_XH_B2B-XH-A_1x02_P2.50mm_Vertical], 5× Testpad [TestPoint_THTPad_D1.0mm_Drill0.5mm], 4× Conn_01x04_Pin [JST_XH_B4B-XH-A_1x04_P2.50mm_Vertical], 2× MX3.0 [Molex_Micro-Fit_3.0_43045-0412_2x02_P3.00mm_Vertical], Conn_01x02_Pin [Molex_Micro-Fit_3.0_43045-0212_2x01_P3.00mm_Vertical], Conn_01x02_Pin [PinHeader_1x02_P2.54mm_Vertical], TYPE-C-31-M-15 [USBC-TH_TYPE-C-31-M-15], JST-PH [JST_PH_B4B-PH-K_1x04_P2.00mm_Vertical]; switches: 2× SW_SPST [SW-SMD_4P-L3.4-W3.4-P2.00-LS4.0_TS3315A160GF]; also 109 resistors, 81 capacitors, 1 inductors, 3 diodes, 23 leds, 3 transistors.
- Text on the board: github.com/KungfuPancake/longboi.
