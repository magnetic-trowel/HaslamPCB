# 128 MB SDRAM module for our club's FPGA consoles

The 128 MB modules we buy for our DE10-Nano retro consoles work in most cores, then crash in the heavy ones. On the tester they fail anywhere from 130 to 145 MHz. Those cores clock memory at 126 MHz, and I want margin: every module must pass an hour of memory test at 150 MHz in a closed case at 45 °C. The club will make about thirty, no hand-picking.

It holds two 512 Mbit x16 SDR SDRAMs, 3.3 V, 166 MHz grade, sharing one bus. Stock comes and goes, so use the standard 54-pin TSOP that several makers share; I'll supply the chips.

It plugs onto the 2x20, 2.54 mm male GPIO header, and existing cores fix the pinout:

- 1 to 8: DQ0-DQ7
- 9 DQ15, 10 DQ14, 11 +5 V, 12 GND, 13 DQ13, 14 DQ12
- 15 DQ11, 16 DQ10, 17 DQ9, 18 DQ8, 19 A12, 20 CLK
- 21 A9, 22 A11, 23 A7, 24 A8, 25 A5, 26 A6
- 27 WE, 28 A4, 29 +3.3 V, 30 GND, 31 CAS, 32 RAS
- 33 CS, 34 BA0, 35 BA1, 36 A10, 37 to 40: A0-A3

The byte masks share A11 (low byte) and A12 (high byte), clock enable is always on, and the single CS picks the chip: low for the first, high for the second. Whatever derives the second select eats into a 6.7 ns clock period.

So 36 fast signals come through a tall connector with two ground pins, and nothing at the FPGA end can be changed. When all sixteen data lines switch together, ground and supply jump, and the clock pin sits right beside them. Earlier designs were blamed on weak supply filtering, and people have gained speed just by trimming header pins.

Allow 300 mA for the module. Take it from either header supply, but the 3.3 V pin also feeds the console's other add-ons and isn't quiet.

The module lies flat over the header, its only support, so keep it light and under 60 mm long. Four layers and parts on both sides are fine. Leave me somewhere to probe the clock and supply at each memory chip. Damping or termination is your call.
