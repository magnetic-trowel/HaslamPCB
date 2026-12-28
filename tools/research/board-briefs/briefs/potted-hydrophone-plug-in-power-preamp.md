# Hydrophone preamp to pot at the wet end of 40 m of coax

A bare piezo element on a long cable picks up every knock on the cable and every mains field on the riverbank. I want a tiny preamp potted against the element instead, for a nature recordist listening to insects, fish and ice in quiet lakes with a handheld recorder.

The element is a ceramic cylinder, about 10 nF, roughly -200 dB re 1 V/µPa. It solders to one end of the board. At the other end goes 40 m of single-core screened cable, about 4 nF in total, ending in a 3.5 mm plug. That one core carries both signal and power. The two recorders I must support supply 2.7 V behind 2.2 kΩ and 5 V behind 6.8 kΩ, so the whole circuit lives on roughly 0.3 mA and whatever voltage is left.

What I need:

- 20 Hz to 40 kHz within 3 dB, on either recorder, with the full cable attached.
- Input-referred noise of 5 nV/√Hz or better from 1 kHz up, and under 20 nV/√Hz at 20 Hz, with the element connected.
- About 10 dB of gain or more, because recorder inputs are noisier than this.

Waves are the awkward signal. Ten centimetres of slap is about 1 kPa, or 100 mV from the element at a fraction of a hertz, and it must not block the stage or cost us the noise figure at the bottom of the band. How and where to deal with it is your decision.

The input node is high impedance in an object that lives under water. Flux residue or a damp film between board and resin that leaks tens of megohms undoes the noise figure. Dropping the element on a rock can also produce tens of volts, and the protection must not leak either. Someone will eventually plug this into 48 V phantom through an adapter: it need not work, but it must survive.

It pots in polyurethane inside an 18 mm bore tube, so 14 x 30 mm at most and no more than 6 mm thick. Water is 0 to 30 °C. Once potted, nothing can be adjusted or repaired.
