# Replacement power board for wall ovens with dead, discontinued controls

Sound wall ovens get scrapped because the control board is dead and nobody makes it any more. Please design a generic replacement that I can fit on repair jobs. I'm comfortable with wiring and a meter, less so with circuit design.

The board is the muscle only. It switches the loads, reads the oven sensor, holds the temperature it is told to hold, and talks down a cable to whatever keypad or display I fit in the front panel.

**What it drives.** Supply is North American split phase, 240 V with a neutral, though some apartments give me 208 V. The oven sits on a 30 A circuit.

| Load | Supply | Size |
|---|---|---|
| Bake element | 240 V | 2.6 kW |
| Broil element | 240 V | 3.6 kW |
| Convection element | 240 V | 1.5 kW |
| Convection fan, cooling fan | 120 V | under 1 A each, shaded pole |
| Oven lamp | 120 V | 40 W |
| Door lock motor | 120 V | a few watts, runs until its switch changes over |

Broil runs alone. Bake and convection can run together, so the worst case is about 17 A of heating, and broil by itself is 15 A for an hour or more. No fault or firmware slip should put all three on at once; that is 32 A.

**What comes back.** One oven sensor, the usual two-wire platinum type: about 1080 ohms at room temperature, 1650 at 350 °F, and heading for 2700 in self-clean. I'd like the electronics to add no more than 3 °C of error. A broken or shorted sensor must read as a fault, never as a cold oven. The sensor's metal sheath is screwed to the chassis. There is also a door switch and a two-position lock switch, all dry contacts.

**The panel cable** is up to 1.5 m, low voltage, and carries 5 V at up to 200 mA plus a simple serial link. People touch what is on the end of it, so it needs proper reinforced isolation from the mains, and so does the sensor side. If the panel goes quiet for ten seconds, the heat goes off.

**Why the old ones die.** I see the same two failures. A relay's solder joint runs warm, the solder tires, resistance climbs, and eventually the relay unsolders itself and chars the board. Or a push-on tab loosens a little and cooks. This board will live in a sheet-metal pocket above the oven where I have measured 70 °C in normal use and 85 °C near the end of a self-clean. Don't count on any airflow. Relay coils held in for hours add their own heat to the same pocket. I want every joint and terminal in the heating path to stay under 105 °C at its full current in 70 °C air. The oven's own harness ends in quarter-inch push-on females and I would like to keep using them, but if you think the heavy current should land some other way, or not cross the board at all, tell me.

A family oven runs perhaps five hours a week with the element cycling every couple of minutes, and I want ten years from the contacts.

**Safety, as I understand it.**
- One welded relay must not be able to keep an element hot. There has to be a second, separate means of cutting the heat that can break the full load.
- The board should notice a welded contact, refuse to start the next bake and say which.
- Above 315 °C the door must be proved locked. If it isn't, or if the processor hangs, something other than firmware has to drop the heat.
- The oven's one-shot thermal cutout stays in the wiring as a last resort.
- Lock motor and fans are inductive. My last homemade attempt used small solid-state switches for them, and the lock motor crept with the output supposedly off.

Any small microcontroller will do as long as it can be programmed through a header. No Wi-Fi. Status LEDs I can read with the panel off would help.

It has to fit the pockets I've measured: 200 x 130 mm at most, 45 mm above the board with nothing live on the underside that could touch the bracket. Mains and element connections should be along one long edge, and the sensor, switches and panel cable on the opposite one. Label the terminals on the board. Grease and dust settle in there over the years, so allow for a dirty surface when you set your spacings.

How many relays and of what kind, how the board feeds itself, how you detect a weld, and how you get the heat out of the copper are up to you. I expect to have the finished thing reviewed against the appliance control standards before I sell any repairs with it.
