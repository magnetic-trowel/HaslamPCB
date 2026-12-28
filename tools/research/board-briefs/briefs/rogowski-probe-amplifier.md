# Clip-round current probe amplifier for the power electronics lab

My second-year students build half-bridges with SiC and GaN transistors and ask what the current is doing. A shunt adds inductance where it hurts. I want a dozen small boxes that take a thin Rogowski coil, looped around a transistor leg, and drive a scope.

We wind the coils ourselves: 80 mm long, around 1.5 mm thick, roughly 10 nH mutual inductance, with 4.7 µH and 7 pF of its own. A 680 ohm series resistor sits inside the coil end, then half a metre of thin 50 ohm coax and an MMCX plug. Hand winding gives about ±20 % spread, so each box is trimmed to its own coil against a reference current.

What I need from the output, on a BNC through a metre of coax into a 1 megohm scope input:

- 100 mV per amp, good for ±30 A
- flat from about 1 kHz to 25 MHz, following 1 A/ns edges without ringing
- noise low enough to see 50 mA of ripple
- negligible DC offset, and no damage if a student selects 50 ohm

The coil only gives the rate of change, so 1 A at 1 kHz is about 60 microvolts while 1 A/ns is 10 V. The integrator must cover that with no visible step mid-band. Below the low corner the trace droops, and students will believe it, so print the corner on the board.

The other lie is voltage. These switching nodes move at 50 V/ns, and one picofarad from node to coil then carries 50 mA. That can pass for amps of drain current. Our last one also picked up Wi-Fi.

Run it from a single lithium-ion cell charged over USB-C, at least six hours of use, with a low-battery light. A mains charger must not tie the scope ground to anything or add its noise while measuring; refusing to measure while plugged in is acceptable.

Our rigs go to 400 V behind interlocked covers. Coil insulation is my job, but if it fails, the board should give up before the scope does.

Board and cell must fit a die-cast box, 90 x 50 x 25 mm inside, coil at one end, BNC and USB at the other.
