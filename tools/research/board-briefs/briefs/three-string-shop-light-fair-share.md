# Fair-share board for a shop light with three LED strings

The LED shop lights we sell to garages and small workshops keep losing their strings one after another. Each light has one bought-in driver putting out a constant 1.05 A, and three strings of white LEDs wired in parallel behind it. On paper every string gets 350 mA. In practice the string with the lowest voltage takes more, warms up, drops further and takes more again. If a string goes open, the other two are pushed to 525 mA each and follow it within a few months.

I'd like a small board between the driver and the strings that cures both.

**Normal running.** The strings measure 36 to 44 V depending on type and temperature, and the three in any one light are within 2 V of each other. Split whatever the driver delivers equally, each string within 5% of the average. Please note "whatever it delivers": the driver is only good to ±5%, so the total can be anywhere from 1.0 to 1.1 A. Three separate limiters set to 350 mA would end up fighting it. The driver regulates up to 48 V, so the board can't use much voltage for itself.

**When a string opens.** The driver does not know anything is wrong. It just raises its voltage until the current flows somewhere, and with nothing connected it climbs to 58 V and sits there. The board should turn the whole light off, stay off, and show which of the three strings failed. No surviving string should carry more than 400 mA for longer than a millisecond on the way. Turning the mains off for ten seconds clears the fault. Off means dark, with no faint glow.

Two things must not trip it: the driver taking a tenth of a second or so to come up at switch-on, and a cold garage at 0 °C.

Occasionally one LED in a string fails short, which takes about 3 V off that string. I'd be happy for the light to carry on if the board can stand the extra heat for good. If it can't, it should shut down the same way. It must not cook quietly.

**Fitting it in.** It goes in the steel channel behind the LED plate, next to the driver, where the air reaches 50 °C. There is room for 100 x 30 mm and 18 mm of height. The channel is earthed and can take some heat if you want to use it, but the LED circuit has to stay insulated from it. Driver wires arrive at one end, and each string has its own pair at the other, on connectors our assemblers can tell apart from the driver's. The three fault lights should be readable through a 6 mm hole each, by somebody on a ladder.

There is no other supply in the light, so the board has to live off the LED voltage, including while it is showing a fault.

We make about 200 a month, so ordinary parts and two layers, please. No dimming and nothing to program. How you share the current, and whether you stop the light by disconnecting the strings or some other way, is up to you.
