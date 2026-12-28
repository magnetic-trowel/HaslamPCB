# Negative nine volts inside a germanium fuzz

A PNP germanium fuzz wired the 1960s way has a positive ground, so every one I build has to live on a battery. Plug one into the same daisy chain as the other pedals and it shorts the supply. I want a little board inside the pedal that takes the ordinary centre-negative 9 V feed and makes -9 V for the circuit, so pedal and chain share one ground.

The fuzz itself takes about 1 mA and the status LED a few more. Give me 20 mA. Anywhere from -8.2 to -9.2 V sounds right, but stomping the LED on mustn't move it by more than 0.1 V.

The thing I care about is silence. This circuit has enormous gain and little supply rejection, so any clock residue comes out as whine, and so do two clocks a few kilohertz apart. Other pedals on the chain may have switchers too, and mine mustn't send noise back to them. I'd like less than 100 µV of rubbish between 20 Hz and 20 kHz at the output, with full load on.

People will plug in the wrong adapter. A reversed 9 V or an 18 V one, left in all evening, must do no harm to the board or the fuzz.

Room is tight: 30 x 20 mm, no more than 10 mm tall, wire pads for in, out and ground.
