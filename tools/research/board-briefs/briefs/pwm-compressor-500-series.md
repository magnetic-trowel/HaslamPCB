# Pulse-width compressor on a 500-series card

A single-width mono compressor card for our student studio's rack, wanted before spring, with pulse-width gain control: chop the audio with a fast electronic switch, let duty cycle be the gain, and filter it back into audio.

It must follow the API 500 mechanical and pinout standard and take at most 130 mA from each of +16 V and -16 V. Input and output are balanced, +4 dBu. Peaks reach +24 dBu, more than a single amplifier on those rails can swing, and lowering the level to suit a fast switch costs noise.

The panel has threshold, ratio, attack, release, make-up gain, bypass and a gain-reduction meter. Two cards linked through the rack's stereo-link pin must reduce gain together, within 0.5 dB down to 20 dB of reduction.

Targets:

- 30 dB maximum gain reduction
- 20 Hz to 20 kHz within 0.5 dB
- THD below 0.05 % at 1 kHz, +4 dBu, 10 dB reduction, slowest release
- noise below -80 dBu at unity gain

Chop above 200 kHz. There, 30 dB of reduction leaves pulses around 150 ns wide, so uneven switching becomes gain error. Charge kicked through the switch also shifts with duty and would thump on every drum hit. Neighbouring cards share the rack supply and must not hear the chopping.

No processor. We solder the panel controls ourselves. Four layers at most.
