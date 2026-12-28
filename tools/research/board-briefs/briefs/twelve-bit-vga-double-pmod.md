# VGA output for a double Pmod, 12-bit colour

**Need.** Plug-in board for a digital-logic course. Students generate 640 x 480 video on an FPGA board and want to see it on whatever old monitor the lab has. Thirty boards, handled roughly, by people who have never soldered. No code, no clock, no configuration on the board itself.

**Host side.** Plugs straight into two neighbouring 12-pin Pmod sockets: two 2 x 6 right-angle pin headers, 22.86 mm between centres. Sixteen signals available, 3.3 V logic. We need fourteen: four bits each of red, green and blue, plus the two syncs. The two spare may be used if they earn their place. Power is the 3.3 V on the same connectors. Treat 100 mA as the limit for the entire board. There is no 5 V.

**Monitor side.** Standard 15-pin female VGA socket with screw locks. Full scale is 0.7 V into the monitor's 75 ohms, black is 0 V. Cables are 2 to 3 m and not good ones. Syncs at ordinary logic levels. Monitor identification lines not needed.

**Performance**
- Pixel rate 25 MHz, so 40 ns per pixel. A one-pixel checkerboard should show clean edges.
- All 16 steps of each colour strictly rising, no reversal at the middle step.
- Full scale within 10 % of 0.7 V. The three channels within 3 % of each other, otherwise grey comes out pink.

**Known problem 1: the hosts differ.** Some of our FPGA boards wire their Pmod pins straight to the chip. Others put about 200 ohms in series with every pin to survive student mistakes. A home-made resistor board that looked right on the first kind gave dark, uneven colours on the second. This one has to look the same on both, with nothing to adjust.

**Known problem 2: bits that don't arrive together.** When a colour goes from 7 to 8 all four bits change. If one is late, a bright or dark sliver appears at the edge. We can't promise that every student's pins switch at the same instant, but the board should add no more than 2 ns of its own.

**Known problem 3: ghosts.** The last version drove the cable from whatever impedance the resistors happened to make. On a 3 m cable there was a faint second edge to the right of every sharp one.

**Handling.** The VGA socket gets plugged and unplugged live, with monitor and host on different mains outlets, so assume static and a nudge of ground current. A powered monitor on an unpowered host must do no harm. A stiff VGA cable is heavy: it must not lever the board out of its sockets or crack the header joints.

**Mechanical.** No wider than 45 mm, so the next Pmod along stays usable. Length is yours. Print the signal name of every pin on the board where it can be read while plugged in, because students copy their pin constraints from it.

**Your call.** Which signal goes on which pin, how the bits become a voltage, whether the spare signals do anything, power indicator or not. Two layers, one-sided assembly if it works out. Higher resolutions and audio are out of scope.
