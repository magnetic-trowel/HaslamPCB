# HDMI input board for dual-DSI 4K panels

A driver board for high-resolution phone-class LCDs reused as resin-printer masks and in home-built headsets. The panels are typically 5.5 inch, 2160 x 3840, portrait, with two MIPI DSI ports. A PC or small Linux board plugs in over HDMI and should see an ordinary monitor. Users will hot-plug both cables.

**Video**
- HDMI 1.4 in on a full-size receptacle, up to a 297 MHz pixel clock: 2160 x 3840 at 30 Hz in the panel's own portrait format, also 2560 x 1600 at 60 Hz.
- Out to two DSI links of four data lanes plus clock, up to 1 Gbit/s per lane. One link carries the left half of the picture, the other the right. Both halves must stay on the same line; a visible seam is a failed board.
- 24-bit RGB passed pixel for pixel. No scaling or rotation. In a printer mask every pixel is a piece of the part.
- The bridge is Toshiba's TC358870XBG, which I will supply for assembly.

**Panel side**
- Two 0.5 mm pitch FPC connectors, one per DSI link, each feeding up to 100 mm of flex. I make a small adapter for each panel; the pinout is yours.
- Panel logic: 1.8 V, 200 mA.
- Bias: a positive and a negative rail, adjustable from 4.5 to 6 V in magnitude, 100 mA each.
- Backlight: two LED strings, up to 27 V at 40 mA each, dimmable without visible flicker. Printer builds use their own lamp and leave this unconnected.
- Panel reset, and a tearing or status line back from the panel.

**Control**
- A small microcontroller holds the display identification data, configures the bridge, sends the panel's start-up commands and runs the rails. Changing panel must mean loading a new table over USB, not new hardware.
- USB is also a serial console for debugging.

**Power**
- 5 V, up to 2 A, from USB-C. This is the same port as the console; on an ordinary PC port that can't give 2 A, the console must still work, with the panel dark. The HDMI source's own 5 V must not power the board, or be back-fed by it.

**Where these boards go wrong**
- These glasses die from bad sequencing. Logic, positive bias, negative bias and reset have to come up in the panel's order and go down in reverse, with the order and delays set in the table. If HDMI is yanked, the board still has power and must blank the panel and shut it down properly. If the 5 V is yanked there is no time for commands, but both bias rails must still collapse before the logic rail does. That has to hold with the firmware hung.
- A source can be connected and live while this board is off. Its signals should not half-power the bridge.
- The HDMI pairs run near 3 Gbit/s and the ten DSI pairs near 1 Gbit/s, all from one small BGA, with two bias converters and a backlight boost as neighbours. HDMI needs ESD protection that does not spoil the signal.

**Size and scope**
- 80 x 50 mm at most, to fit behind the panel, with HDMI and USB on one long edge and both flexes on the opposite one. Nothing taller than the HDMI receptacle.
- Supplies, microcontroller, sequencing scheme and layer count are your decision.
- Not needed: audio, touch, copy-protected sources.
