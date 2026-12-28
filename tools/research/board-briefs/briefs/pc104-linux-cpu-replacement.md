# Replacement CPU board for our old PC/104 stacks

The 486 CPU boards in our eleven data loggers are dying. The loggers are on survey vessels and at two shore stations, each one a PC/104 stack in a sealed box. The data-acquisition cards still work and would cost a fortune to replace. So I want a new CPU board that runs Linux and drives the original bus well enough that the old cards never notice.

## What's in a stack

Our board sits at the bottom, with up to five cards above it:

- a 12-bit analog input card on the 16-bit bus, 100,000 samples a second, with a small FIFO and an interrupt
- an 8-bit digital I/O card and an 8-bit four-port serial card, both slow, both of which stretch bus cycles
- on some vessels, a synchro card that appears as a 16 KB window in memory below 1 MB
- the power supply card, which feeds +5 V and, for the analog cards, +12 V and -12 V onto the bus

## What the board has to do on the bus

It is the only bus master: 8- and 16-bit I/O and memory cycles, the full 24-bit address range, and standard ISA timing with an 8 MHz bus clock. It must respect the cards' width and wait-state signals, and a card that never releases the bus should give an error, not a hang. Every interrupt line on the connector should reach software. The 14.318 MHz clock must be there too, because the serial card uses it.

None of our cards needs DMA today. I'd like those lines wired to the logic so it could be added later.

Linux can't be trusted with any of this timing. Whatever sits between the computer and the bus should run the cycles itself, and should be able to empty the analog card's FIFO into its own buffer on an interrupt. Allow for 20 ms of Linux being absent, which is about 4 KB. How it talks to Linux is your call. We'd like to update that logic from Linux, without a programming cable.

## The computer

Our software already runs on a Raspberry Pi Compute Module 4 with eMMC, so I'd like that, plugged in so it can be swapped. We don't need wireless or video. Around it we need:

- Ethernet, 100 Mbit/s or better
- two USB 2.0 host ports, for a memory stick or a keyboard
- two RS-232 ports with full handshaking, one of them switchable to RS-485 for a 50 m cable to the winch
- a serial console and a way to reload the eMMC
- a battery-backed clock, good to a couple of seconds a day
- a hardware watchdog that resets both the computer and the bus

Everything goes to the front panel on ribbon cables from pin headers, as today. Ethernet can be a jack if it clears the card above.

## Power

All we get is the 5 V on the bus connector, never below 4.9 V where I've measured it, and the limit for one card is 2 A. The module takes about 0.4 A idle and 1.4 A flat out, so that leaves about 0.6 A for everything else, USB included. A shorted memory stick must not pull the stack down. The module needs 4.75 V at its own pins, so there's very little voltage to give away in between.

## Mechanical

Standard 16-bit PC/104 outline (90 x 96 mm), with the four holes and both bus connectors where the specification puts them. We're at the bottom of the stack, so we don't need pins sticking out underneath. The next card is 15.24 mm above, and the specification allows parts up to 11 mm on top and 2.5 mm below. The module and any heat spreader have to fit inside that. There's no fan. The air inside the box reaches 50 °C in summer, and everything vibrates when the engines run.

## What worries me

- **Voltage levels.** The cards are 5 V parts from the early nineties and some have pull-ups to 5 V. The new electronics are 3.3 V at most.
- **Start-up.** The stack is powered long before Linux is running. Until our logic is in control, the bus must sit quietly in reset with no stray writes: the digital card fires relays. The cards also mustn't push current back into unpowered chips.
- **Edges.** Modern drivers are far faster than the ones these cards were designed for. Six boards on a stacked connector with few ground pins is not a tidy transmission line, and ringing on a strobe looks like a second write.
- **Noise.** The analog card resolves about 2.4 mV and may sit directly above our processor and its converters. The old CPU board cost us about one count of noise. I'd like to be no worse.

Choice of logic device, memory, transceivers and supplies is yours, provided they can still be bought in five years. If it takes six layers, fine.
