# ESR tweezers for polymer capacitors, down to half a milliohm

The polymer capacitors around the processor on a motherboard or graphics card read 1 to 10 milliohm when good. When repairing one I want to judge them in place; I know paralleled ones read as one. My cheap tester just says "0.00" for everything. I'd like tweezers that I pinch across the part and that show ESR from 0.5 to 200 milliohm in under a second.

I want ESR at 100 kHz, with no more than 10 mV peak to peak at the open tips so no silicon on the board wakes up. One analog version drives the tips from about 33 milliohm, so around 0.3 A peak to peak into a good capacitor, and still only 150 microvolts at the bottom of the range.

What spoils most designs is that ESR isn't the biggest thing there. A 100 µF part has 16 milliohm of reactance at 100 kHz, and every nanohenry of tip adds 0.6 milliohm the other way, changing as the tips open. So I need only the resistive part, good to 5 % plus 0.2 milliohm for anything from 100 µF up to a few thousand. Please also show a rough capacitance, so I can tell a superb capacitor from a short. Contact resistance of the tips mustn't count, so four separate contacts, two per tip. A zeroing routine on a shorting bar is fine.

I will forget to discharge things. It has to survive being clamped onto 1000 µF charged to 25 V, either way round, and still be accurate afterwards.

It runs from a small lithium cell charged over USB-C, eight hours of use per charge, switching itself off when idle. A tiny display and one or two buttons are plenty.

The board is the body and the fixed arm: 130 mm long, no wider than 18 mm at the grip, narrowing to about 5 mm at the tip. The moving arm is a sprung strip with its own two contacts, joined by short flexible wires. The tips open to 12 mm.

How you generate the drive and pull out the in-phase part is up to you. I'd rather not wind a transformer.
