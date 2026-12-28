# Replacement controller to fit inside a 9 g hobby servo

When a servo jams in one of our teaching robot arms or hands, nobody knows until it smells. They are all SG90s and MG90Ss. I want a new board that goes in the case where the original was, keeps the motor and the 5 kohm potentiometer, and can tell me position, current and temperature.

It has to fit 13 x 10 mm, with nothing taller than 1.5 mm on either face. No air moves in there. The wires are soldered straight to pads by hand: two to the motor, three to the pot, three in the cable. Give me some way to program it.

The cable is the usual signal, plus, ground. The board has to take ordinary 1 to 2 ms servo pulses, from 3.3 or 5 V controllers, and work out by itself when the same wire is carrying a half-duplex serial bus instead, up to 1 Mbit/s. In bus mode I hang five servos on one string, 150 mm between each, spliced in the cable. With two stalled at the far end, ground there rises by about 0.3 V and the supply drops by as much again. The others must neither reset nor misread the bus.

Supply is anything from a tired 4.8 V pack to a full two-cell lithium at 8.4 V, plugged in live by students. There is no room for a big capacitor, and I have already killed boards at the moment of plugging in, on supplies well inside the chip ratings.

The motor is a brushed one, about 150 mA moving, 400 mA holding a load, and 1.3 A stalled at 8.4 V. Full stall may last one second, then the board has to back off by itself. It must also stay safe if the firmware hangs with the bridge on.

I'd like position steady to 0.3 degree over the 180 degree travel. The pot only sweeps about two thirds of its track in that range, so that is one part in 900 of the reading, taken a few millimetres from a bridge and a sparking commutator.

These go into thirty servos at a time, so cheap parts matter. Choose the microcontroller and bridge yourself, both sides populated if you need it.
