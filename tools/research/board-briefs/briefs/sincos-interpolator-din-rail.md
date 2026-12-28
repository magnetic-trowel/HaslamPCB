# Sin/cos encoder interpolator for old machine tools

On old grinders and measuring machines the scales usually outlive the interpolator box, and the last replacement I fitted counted on its own whenever the spindle drive was enabled. I want a DIN-rail unit I can trust.

**In:** sine, cosine and index from a scale or motor encoder. Differential, nominally 1 Vpp (0.6 to 1.2 Vpp; index can be down to 0.2 V) around 2.5 V, up to 500 kHz. Cable is shielded pairs, 120 ohm, up to 70 m, in the same trunking as motor leads. Use screw terminals, because no two machines have the same plug.

**Out:** RS-422 quadrature with index to the old control, and a 32-bit SSI position word, plain binary, clocked at up to 1 MHz. Also a 24 V fault output to the PLC for weak signal or broken wire. Bad position with no fault scraps parts.

I need 1024 counts per signal period when the axis is creeping, up to about 20 kHz input. Nobody's counter takes that at 500 kHz, so interpolation factor and minimum edge spacing must be settable on switches, down to 50 ns spacing. Edges should come out evenly, not in bunches. The SSI position keeps full resolution at any speed and never loses a period.

At standstill the last count should sit still: noise below 1/20,000 of a period rms with 70 m connected. Interpolation error should be within 1/500 of a period, and old scales have unequal amplitudes, offsets and phase, so it has to correct for those. Anything the board adds differently to the two channels becomes position error.

Supply is cabinet 24 V, 18 to 36 V, sometimes wired backwards. The encoder takes 5 V, plus or minus 5 %, at up to 200 mA, measured at the encoder. On a long thin cable a volt can vanish on the way. Most cables have sense wires; some don't. A shorted cable mustn't kill the unit.

It should ride through 2 kV fast bursts on the encoder cable and survive 1 kV surges on its shield. Protection that loads one channel more than the other will spoil the measurement.

Cabinet runs to 55 °C. Processor or FPGA, converter and housing are your choice.
