# 6 GHz switched-array radar for snow walls and bridges

A radar that can look into a snow wall, or watch a bridge move, costs more than my car. I build simpler ones as a hobby, and two friends keep borrowing them: one digs snow pits for an avalanche group and wants to see layers and voids, the other looks after old road bridges and wants to follow the deck under traffic. I think a single board, a sheet of antennas and a laptop can get most of the way there, but I need someone with more RF experience.

It is an FMCW radar. It sweeps 5.5 to 6.0 GHz (we have an experimental licence for that) in about a millisecond, which gives 30 cm range cells. One transmitter is switched between four antennas and the eight receive antennas are listened to in turn, so 32 combinations act like a 32-element line half a wavelength apart, with a beam about 3.6 degrees wide. The antennas are not on this board. My last patches were on FR-4 and came out 150 MHz off tune, so the arrays will be separate panels on better laminate, joined by twelve short, equal coax leads. I need twelve 50 ohm SMA connectors, transmit and receive as separate groups, in array order.

What I'd like it to do:

- About +15 dBm at each transmit connector.
- Receiver noise figure around 8 dB or better, measured from a receive connector with the switching included.
- All 32 combinations in 50 ms or less, so we can follow a bridge bouncing at a few hertz.
- Useful range from 2 m to 100 m. At 100 m with a 1 ms sweep the beat note is about 333 kHz, so none of the wanted signal is fast.
- With a reflector standing still at 20 m, the measured distance wanders less than 0.2 mm in ten minutes once warm. That is under 3 degrees of phase, there and back.

The problem that worries me most is leakage. The antenna panels will only give about 40 dB between transmit and receive, so roughly -25 dBm arrives at the receiver all the time the sweep is running, while the thing I'm looking for can be 80 or 90 dB below that. The front end must not compress, and the leakage must not use up the converter's range. The second kind of leakage is between channels. If a strong echo on antenna 3 sneaks through while antenna 4 is selected, it turns up as a ghost at the wrong angle. I want at least 40 dB between any two receive connectors and between any two transmit connectors, on the finished board and not only on the switch datasheet. On my previous board the microstrip lines themselves radiated enough to show the ceiling with no antennas fitted.

The other lesson from that board: anything periodic becomes a false target. The buck converters put spurs in the beat signal even though they switched well above it, and the phase of a target that was not moving slid about from sweep to sweep. A bent sweep smears big reflectors over small ones. I'd like everything the board invents by itself to stay 60 dB below the strongest real echo beyond 2 m.

For the digital side I'd like a Lattice ECP5, because I write Verilog and know the open tools for it. It should time the sweeps and switches, sample, filter down, and send every sweep to the laptop raw, so that all the imaging is done there. USB 2.0 high speed on a USB-C socket is plenty after filtering (a few megabytes per second) and nowhere near enough before it. The FPGA must boot from its own flash and be programmable without desoldering. A small header with a few spare 3.3 V lines would let me add an inclinometer or a trigger later.

Power is a 12 V sealed lead-acid battery, 7 Ah, on a 2 m lead: call it 10 to 15 V, and somebody will connect it backwards in the snow. Four hours is the target and at -20 °C half the capacity is gone, so keep the total to 9 W. The laptop runs on its own battery, and USB must not power the board or be powered from it.

It gets used outdoors from -20 to +35 °C, inside a closed box with no fan, so the warm parts need a way to lose heat into the lid or base. SMAs should leave through one long side, with power and USB on the opposite side. Size is whatever isolation needs, but over about 200 x 150 mm it stops fitting in the rucksack.

I have deliberately not chosen the synthesizer, the oscillator, whether there is one receive chain or several, where the low-noise amplifiers sit relative to the switches, or the converter. If one more receive chain buys a lot of isolation, I'd rather pay for that than chase ghosts in software. I will assemble nothing by hand apart from connectors, so choose parts an assembly house can get.
