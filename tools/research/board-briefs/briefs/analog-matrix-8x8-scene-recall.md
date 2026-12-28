# 8 x 8 analog matrix mixer with stored scenes

The matrix in our 400-seat theatre is an old rack unit with 64 knobs that sends eight mixes to the main speakers, under-balcony, front fill, foyer and so on. It sounds fine. The trouble is that somebody brushes a knob, or a show needs different foyer levels in act two, and there is no way back except a photograph. I want the same thing with no knobs: audio stays analog from input to output, but all 64 levels are set electronically and recalled as scenes.

Eight balanced line inputs, eight balanced line outputs. Use two DB-25 sockets with the usual Tascam analog pinout so our existing looms fit. Levels are +4 dBu nominal and must pass +20 dBu clean. Some output runs are 80 m of cable into powered speakers.

Every input can go to every output at anything from off to unity. What I need from it:

- "Off" means off: 90 dB down at 1 kHz, 80 dB at 10 kHz, with the other seven inputs running flat out. The foyer must not hear the talkback channel.
- Output noise, 20 Hz to 20 kHz with the inputs quiet and all eight points of that output at unity, below -82 dBu.
- Distortion under 0.1 % at +4 dBu, 1 kHz.
- Level steps of 0.1 dB or finer near the top, and fades from 10 ms to 60 s with no zipper, clicks or thump, including on a silent input.

Scenes come from MIDI on 5-pin DIN (in and thru), from USB-C to a laptop acting as MIDI and editor, or from eight lit buttons on the front. Store at least 100, and come back after a power cut with the last one. Up to all 64 points may be moving at once. Any microcontroller with USB is fine. One more button mutes all outputs, and it has to work even if the processor has hung.

We also lend this to a musician who patches outputs back into inputs and plays the howl. So with any patching and every point at unity it may oscillate, that is his business, but it must clip cleanly, not latch up, not walk off to DC, and not sit at some ultrasonic frequency cooking an amplifier.

Power is an external 24 V, 1.5 A brick, shared earth with who knows what. Make the audio rails on the board. No thump at switch-on, switch-off or when the plug is pulled; those outputs feed large amplifiers.

It goes in a 1U rack case with no fan: the board can be up to 420 x 220 mm, nothing over 30 mm tall, audio, MIDI, USB and power at the back, buttons at the front.

Where I expect trouble: it's a grid, so every input has to pass every output somewhere, and a tenth of a picofarad at each crossing already matters at 10 kHz. Then there are 64 control signals, refreshed by a processor, ending right at the gain cells, where any ripple or step becomes audio. My last digital-controlled box whispered whenever a fade ran.

The type of gain cell is open. If the best one has to be bought separately and supplied for assembly, I'll do that, but it should be a part still in production.
