# 22 mm flashlight driver, 30 W into a 6 V LED from one 21700 cell

Requirements for the driver in our next hand-held light. We build a few hundred at a time and also sell the bare driver to people who modify their own lights, so it has to survive handling by strangers.

**What it does.** The light uses one unprotected high-drain 21700 lithium-ion cell and a multi-die white LED with a forward voltage of 5.8 to 6.3 V at 5 A. Most drivers on the market connect the cell to the LED through a FET, which cannot work here because the LED voltage is above the cell voltage at every state of charge. Those lights also dim steadily as the cell drains. We want full output to stay at 5 A, about 30 W, until the cell is nearly empty.

**Electrical requirements**

- Cell voltage at the driver: 4.2 V full, and full output is required down to 3.0 V under load. Expect 11 to 12 A of battery current there at 90 % efficiency, plus ripple.
- Output levels: 5 A, 2 A, 700 mA, 150 mA, 20 mA and a moonlight level of 1 to 3 mA. The top three should be within 10 %. Moonlight only has to be steady and roughly the same from unit to unit.
- The light must not flicker or show banding on a phone camera at any level, and it must not whine. Customers do notice a coil singing at low output.
- At least 90 % efficiency at 5 A from 3.6 V, and better than that at 2 A, where most people will run it.
- No more than 10 µA from the cell when off. These lights sit in drawers for years.
- No bright flash when switching on into moonlight, and no damage if an LED wire comes off while running.
- A cell inserted backwards must do no harm. It will happen in the first week.

**Mechanical.** The board is a round disc, 22.0 mm maximum, dropped into a brass pocket and clamped by a threaded retaining ring. The cell positive arrives through a spring soldered in the centre of the rear face. Negative returns through the light's body to a bare ring around the rim, and the same rim is the only way heat leaves. Keep the outer 1.2 mm of both faces clear of components. On the front, facing the LED, there is 8 mm of height. On the rear, parts must stay below 3 mm so the cell cannot touch them if the light is dropped. The two LED wires are 20 AWG and are soldered to the front face by hand. A momentary side switch comes in on two thin wires. We also want programming pads that a pogo jig can reach before the spring is fitted.

**Control.** Our firmware runs on an ATtiny1616, and we want to stay with it. It reads the switch, sets the current, and measures cell voltage and board temperature. The brown-out behaviour matters: a tired or cold cell can sag by half a volt at 11 A, and a driver that simply cuts out leaves someone standing in the dark. When the loaded voltage falls to 3.0 V, the light should reduce power smoothly to whatever the cell can still supply, and shut down only when the cell is truly empty, at about 2.8 V with a light load.

**Where we expect trouble.** At full output the driver loses a little over 3 W on a disc with under 4 cm² per face, and it is cooled only at its edge. The inductor will occupy much of the front, and the power switches will be hot in the middle, furthest from the brass. The body cannot shed the LED's heat indefinitely either, so output must ramp down on temperature gradually, without visible steps or hunting. A sensor that reads only the hottest switch will throttle too early, and one that reads only the rim will act too late.

Every milliohm counts as well. At 11 A, 10 mΩ in the spring, contacts and battery path costs 1.2 W, and it also brings the low-voltage limit forward. Our firmware can allow for the spring and contacts when it reads the cell voltage, but not for a drop on the board that changes from unit to unit. Finally, the current has to stay steady over a range of more than a thousand to one, and moonlight is set beside an 11 A switching stage.

**Left to you.** Converter topology and switching frequency, how low levels are regulated, reverse-cell protection, layer count and copper weight. Potting may be added later for shock resistance, but the thermal case has to close without it. The LED board, spring, body and charger are not included. The cell is charged outside the light.
