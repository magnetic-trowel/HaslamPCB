# Wall temperature puck that isn't fooled by its own heat

The room sensors that control the heating in our apartment blocks read right for ten minutes after power-up, then creep. Two hours later they're 3 degrees high, the boiler backs off and I get the phone call. I tried a different sensor chip and it still read the circuit board. I want a replacement that reads the air.

It's a round white puck, screwed to the wall at about head height, with slots top and bottom. The board inside can be up to 60 mm across, in whatever shape you like within that circle, with 12 mm of depth above it. It needs two screw holes and a hole or notch near the middle for the cable coming out of the wall.

The cable is four-core alarm wire: 12 V, ground and an RS-485 pair to the boiler controller. Up to eight pucks share a run of as much as 60 m, so call it 9 to 14 V at the puck. The controller asks for a reading every 30 seconds at 9600 baud, Modbus RTU. Screw or push-in terminals, please; I wire these standing on a ladder, so 12 V on a data terminal must not kill it. Each puck needs its own address set with something I can turn or slide, and the end puck needs its termination switched in.

What counts:

- Within 0.5 °C of the room air between 15 and 28 °C, once settled, without me calibrating each one.
- No more than 0.2 °C of creep from ten minutes after switch-on.
- Follows a real change in the room within about ten minutes.

A few tens of milliwatts from the regulator, the processor or the bus parts is enough to do it. An outside wall behind it can pull the reading the other way in winter. A fudge factor in software isn't the answer, since the heat changes with supply voltage and bus traffic.

Any cheap microcontroller will do. No display, no radio, and no LED that stays lit. I need about two hundred, so keep it to two layers and common parts.
