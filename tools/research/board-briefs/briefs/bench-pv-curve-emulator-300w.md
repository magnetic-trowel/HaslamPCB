# A solar panel for the bench: 60 V, 5 A curve emulator

Hi,

On a lab supply in current limit, an MPPT charge controller can pass every test and then go hunting on a roof. The supply has a square corner and a big output capacitor; a panel has neither. I develop such controllers, and I'd like a source that behaves like a real panel on any day I choose.

## What it should do

Hold a current-voltage curve sent from a PC and make its terminals follow it: open circuit up to 60 V, short circuit up to 5 A, up to 300 W. Curves must be arbitrary, including shaded strings with two or three power peaks, and I need to swap to another stored curve within 10 ms to imitate a passing cloud. Set and read back voltage and current to 0.2 % of full scale, logged at 1000 points per second, so I can work out tracking efficiency.

## The difficult bit

Speed. The controllers I test switch at 40 to 150 kHz. A purely switching emulator typically manages a few hundred hertz and ends up fighting the tracker. I want the terminals to follow the curve to at least 20 kHz, with no more than 0.5 µF across the output, and to stay stable into anything from a bare resistor to a converter with 1000 µF at its input, through 2 m of cable.

Heat is the other side of it: every volt dropped at 5 A is 5 W in the case, and simply burning off the difference from 72 V is not acceptable. Ripple at the terminals should stay below 20 mV peak to peak, or I'll be measuring your converter instead of mine.

Now short the output at 55 V. My controllers do that when they fail. It must survive the first instant, with whatever charge is stored inside, and then hold the short indefinitely.

## Connections

- **Power in:** 72 V DC, 70 to 76 V, up to 6 A, from two enclosed 36 V mains supplies in series. No mains on this board.
- **Output:** a pair of 4 mm binding posts, with remote sense terminals.
- **USB-C to the PC:** control and logging only. The output floats, and some controllers tie panel positive to battery positive, so USB must be isolated from the power side.
- **Fan:** 24 V, up to 0.5 A, speed controlled.
- **Front panel:** output on/off button, status light, and an input for a normally closed emergency stop contact that cuts the output without firmware.

## Expect abuse

A faulty controller can push its battery back into the panel terminals: up to 60 V from a source good for 30 A, possibly while my instrument is switched off. Reversed leads will happen too. A blown fuse is acceptable. Losing the PC or the processor must never leave the output above the last curve's limits.

## Mechanics

It goes in a ventilated case with the heatsink and fan along one long edge of the board. The room can reach 35 °C. Board size is open; 200 x 150 mm fits easily.

Processor, how the curve is computed and the whole power path are your call. Shunt-type controllers that short the panel hundreds of times a second are out of scope, as is PC software.

If 20 kHz makes the output stage fragile, tell me before you trade it away.
