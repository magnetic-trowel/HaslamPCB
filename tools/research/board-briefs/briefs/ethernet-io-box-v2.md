# Ethernet I/O board for a brewery cabinet: eight inputs, four relays

I look after the controls in a small brewery. Each group of tanks has a steel cabinet with a remote I/O board in it: eight sensors come in, four valves go out, and the plant computer polls it over Modbus TCP. The maker has gone and I have nine cabinets to keep running, so I want a replacement I can have built again.

**Network.** One RJ45, 10/100 Mbit/s, on unshielded Cat 5e up to 60 m long that shares cable tray with variable-speed drive cables.

**Power.** The cabinet's 24 V DC supply, on a two-way terminal. It really moves between 19 and 30 V, other equipment hangs on the same supply, and sooner or later someone will connect it backwards. The board should draw less than 4 W with all four relays on.

**Inputs.** Eight 24 V inputs for ordinary PNP proximity switches and float switches, on wires up to 30 m. Above 11 V is on, below 5 V is off, and the 1.5 mA that a two-wire sensor leaks when off must still read as off. They come from two machines with separate 24 V supplies, so make them two groups of four, each with its own common, isolated from each other and from the electronics. A change should reach the network within 10 ms, but contact bounce should not.

**Outputs.** Four relays, each with common, normally open and normally closed on its own terminals, because the loads are not all fed from the same place. They switch solenoid valves and contactor coils, 2 A at most at 230 V AC, 50 Hz, a few hundred times a day. All four loads are on the same phase. Each load circuit is fused at 4 A in the cabinet. People touch the sensor wiring, the 24 V and the network cable, so the mains needs reinforced insulation from all of them, and safe spacing from the back plate and screws. All relays must stay released during power-up, during a reset and if the processor hangs, and drop out if the plant computer goes silent for a time I can set.

On the old boards, when a big valve released, the network link dropped for a few seconds and sometimes the board restarted. The valves have no suppression of their own, some are small enough to stay pulled in on a few milliamps of leakage, and the arc at the opening contact sits a few centimetres from the network circuitry. I'd like that cured on the board, not at every valve.

The firmware is already written for an STM32H563 and uses its built-in Ethernet MAC, so please stay with that chip. I also want a light per input and per relay, and a way to set the last part of the address without a computer.

**Fit.** The board is 160 x 100 mm with a 3.2 mm hole in each corner, 5 mm in from both edges. It screws to the cabinet's earthed steel back plate on four 10 mm metal standoffs. The network and power connections are on the left short edge, inputs along the top, relays along the bottom, all on pluggable screw terminals so that a board can be swapped without rewiring. The cabinets see -10 to 55 °C, with no fan.

How the inputs are isolated, how the relays are driven and suppressed, and how the supplies are made are up to you.
