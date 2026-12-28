# Raspberry Pi HAT for a six-panel LED shop sign

We make shop-window signs from six 64 x 32 RGB panels with HUB75 inputs, arranged as three chains of two. Each sign is driven by a Raspberry Pi 4 running the common open-source rpi-rgb-led-matrix library. At the moment every unit has a hand-soldered adapter, and we need a proper board, about 50 at a time.

It carries three ribbon headers, one per chain, wired for the library's standard three-chain pin mapping so we don't have to maintain our own fork. That mapping already uses the hardware-timed blanking pin, which is what keeps the picture free of flicker. Please include the fifth address line, since we may move to 64-row panels. Between them, those signals take every general-purpose pin the Pi has.

The panels want 5 V logic and the Pi gives 3.3 V. Ribbons are up to 40 cm, and the pixel clock runs to about 20 MHz. A double-clocked chain shows up as sparkle or a shifted picture, and we have had both. All three chains share the clock, latch and address signals.

The sign must stay dark until our program is actually refreshing it. Today it flashes one very bright row while the Pi boots, and if the program crashes a row stays lit at full brightness. We want it dark within half a second in that case. It should also be dark when the panels have power and the Pi doesn't, and after a shutdown, when a Pi 4 can keep its 5 V up with the 3.3 V gone.

Panel power stays off this board. Six panels at full white could take 46 A, and they have their own 5 V supply and heavy wiring. A small 5 V feed from that supply may come to the board if it helps. The Pi has its own USB-C supply, and neither supply may feed the other, through the logic lines included.

We'd like it to qualify as a HAT+, ID memory included, in the usual HAT outline. The three headers must be keyed, labelled and reachable with the Pi mounted in the sign. Two layers if that works.
