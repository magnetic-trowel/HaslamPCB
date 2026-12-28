# Operator panel carrier board that restarts every time after a power cut

Our packaging machines have a 10.1 inch touch panel on the front door, and behind it a carrier board with a plug-in ARM module. The present version does the job until the site has a short power cut. Then about one panel in twenty comes back with a dark screen and stays that way until somebody opens the cabinet, pulls every connector, counts to ten and plugs them back in. That is an hour of lost production for a fault that takes a minute to clear.

We know the cause. When our 24 V drops, the PLC, the drives and the label printer are often still running from other supplies. Their signals creep in through the interface chips and hold our dead rails up at half a volt or so. The processor never sees a proper power-off, so it never gets a proper reset. The replacement must not have that weakness on any connector.

**What I will test.** With all outside equipment live and driving its lines, I cut the panel's 24 V. Every supply rail on the board, module included, must be below 0.2 V (only the outputs' field supply and the laptop's own 5 V, at their connectors, are excused) within one second and stay there for as long as the cut lasts. Then I repeat with cuts of every length from 5 ms to 10 s, a thousand times. Dips up to 10 ms at 24 V should be ridden through with no visible effect. Anything longer ends in either normal running or a clean restart, never something in between. The module needs a warning as power fails so that it can stop writing to its flash.

**The module** is a Toradex Verdin iMX8M Plus in its standard 260-pin socket, because our software already runs on it. It takes a 5 V supply and its I/O is 1.8 V. Allow 12.5 W peak for it.

**What connects:**

| Connection | Detail |
|---|---|
| Display | LVDS, single link, 24-bit, 1280 x 800, on a 300 mm cable we make to suit your connector; 3.3 V logic at 0.5 A; backlight 12 V at 0.7 A with dimming |
| Touch | I2C with interrupt and reset, 5-point capacitive, 300 mm flat cable |
| Ethernet | Two RJ45: one gigabit to the plant network, one to the machine PLC, which is always powered |
| RS-485 | Isolated, 115.2 kbit/s, up to 100 m to the label printer |
| CAN | Isolated, 500 kbit/s, up to 40 m to the drives |
| RS-232 | To a barcode scanner that has its own mains adapter |
| Inputs | Eight, 24 V from sensors and PLC outputs, isolated |
| Outputs | Eight, 24 V at 0.5 A each, isolated, fed from a separate field supply, short-circuit proof |
| USB | One host port at 0.5 A for service sticks, one device port for a technician's laptop |

The laptop port deserves a thought, because it brings its own 5 V. So does the scanner line, which idles at several volts below ground and swings above it whenever a code is read. I would like a one-page table with the schematic listing each external line, what drives it when we are off, and where that current goes. That table is worth more to me than a clever circuit.

**Supply** is 24 V nominal, 18 to 32 V, from a cabinet supply shared with contactors. Electricians have connected it backwards, and they have put 24 V on the RS-485 and CAN terminals. Neither should kill the board, though it need not communicate while miswired. Total draw should stay around 35 W, not counting the field outputs. Outputs must be off while the board is unpowered, starting or restarting, whatever state the field supply is in.

**Fitting it.** It goes in a sealed steel door box behind the display, no fan, 0 to 50 °C outside and perhaps 15 degrees more inside. The board can be up to 230 x 150 mm, with everything taller than 20 mm avoided. All cables leave downwards, so field terminals and the network and USB sockets belong along the bottom edge. The display and touch cables come from the top. Terminals must be pluggable, and no two of them should mate the wrong way round.

Service staff are electricians. Give them a light for each main supply and one that says the module is running, visible with the door open. Bring the module's serial console out to a header inside.

You choose the converters, the isolation parts, how the rails are shut down and emptied, and how the start order is enforced. Swapping to other module types, Wi-Fi, audio, cameras and battery backup are not needed. Six layers is fine if the display and gigabit lines call for it.
