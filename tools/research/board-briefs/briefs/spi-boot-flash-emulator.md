# Boot flash emulator for firmware developers

A full 16 MB erase and reflash can take eight minutes, and anyone writing BIOS or embedded boot code does it all day. I'd like a small box that pretends to be the flash chip, so a new build is in place seconds after it compiles.

## What it does

It answers as an ordinary 8-pin SPI NOR flash, 16 to 64 MB, serving reads from RAM. USB-C to the developer's PC supplies its power (5 V, 500 mA) and a USB 2.0 high-speed data link. A 16 MB image should load in under 2 seconds. With images of 32 MB or less I want two resident, swapped at the next target reset, which the box can trigger through an open-drain output. It also streams a log of every read (address, length, time) while the target boots.

## Target side

A short ribbon, 10 cm at most, goes to a clip or a plug in the chip's footprint. Targets run at 1.8 V or 3.3 V, and the box follows whatever it finds there. It must never feed power into a target that is off. The original flash is often still soldered down, so we need a way to keep it quiet. Some boards have a series resistor in the chip-select line and some don't, and neither kind may be damaged.

## The hard bit

Plain reads (command 03h) have no dummy clocks: a real chip starts driving data half a clock after it takes the last address bit, and the host samples half a clock later. Each half is 25 ns at 20 MHz and 10 ns at 50 MHz, and the ribbon and level shifting use it up in both directions. An SDRAM version we tried took about 50 ns to answer and now and then hit a refresh, so the machine failed to boot once in a while. That's worse than never.

I need plain reads solid at 20 MHz, with 50 MHz as the goal, and quad reads at 50 MHz. Please include the timing budget, referred to the target's pins, with the design.

## Yours to choose

FPGA, memory type, USB bridge and box size. We write the gateware, so an FPGA with open-source tools would be lovely.

Thanks!
