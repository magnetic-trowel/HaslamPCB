# Photoacoustic NO2 board with an analog lock-in

Could you help me shrink a bench full of borrowed instruments onto one board? I measure nitrogen dioxide by listening to it. A blue laser flickers at the resonance of a small acoustic cell, the gas absorbs the light, warms and cools, and a microphone hears a faint tone.

My cell rings at about 4.9 kHz with a Q near 25. I need a clean sine I can set anywhere from 4 to 6 kHz in 1 Hz steps, from my laptop over USB, so I can find the peak. That sine modulates a 450 nm, 1.6 W class laser diode. The diode drops about 5 V, and I want its current swinging from 0.2 A up to 1.2 A at the top of each cycle. It sits on its own heatsink off the board. Spikes kill these diodes, so it needs a gentle start, a hard current limit, and a key switch plus lid interlock that cut the current without any software involved.

The microphone is a two-wire electret capsule on 20 cm of shielded cable. By my sums it gives roughly 5 µV rms at 100 ppb, which is the least I hope to see, and 500 µV at 10 ppm. Two or three gain ranges would cover that.

Here's what frightens me. The laser takes an amp of swing at exactly the frequency I'm detecting. Any of that leaking into the microphone path, through a supply, a ground or the air, looks just like gas, and no filter will ever remove it. With the laser running but its beam sent elsewhere, I'd like false signal below 0.5 µV at the microphone input, and steady.

I'd like the detection itself done in analog, with adjustable phase because the sound arrives late. The result is a slow 0 to 2.5 V for my logger, with a choice of 1 s or 10 s smoothing.

Everything should run from one 12 V, 2 A desktop supply. No fan, please: the microphone would hear it. The laptop's USB ground is filthy. The board goes in a metal box I have that takes 160 x 100 mm.

How you build the detector and the laser current stage is up to you.
