# Eight-strand EL wire fader for a stage costume

A dance costume is getting eight lengths of electroluminescent wire, up to 2.5 m each, and the choreographer wants them to breathe: every strand fading on its own, from dark to full in anything from a tenth of a second to ten seconds, with no visible steps. The pocket inverters I've used only do on and off, and their whine ends up in the performer's headset microphone.

So I need one quiet pack that drives all eight. My wire lights properly at about 100 V rms and 1 kHz. Electrically it is a capacitor, roughly 1 nF per 30 cm, so a full strand takes about 5 mA and the whole costume about 42 mA, most of it handed back every cycle. No strand should ever see more than 160 V peak, including at switch-on or when a plug falls out mid-show.

Quiet means a clean sine at every brightness. Dimmers that chop the wave put sharp edges on 2.5 m of unshielded wire, and those edges are what the microphone hears. I'd like everything above the drive frequency at least 40 dB down on each strand, at half brightness as well as full. You may move the drive frequency if it helps.

It runs from a two-cell lithium pack, 6.0 to 8.4 V, 2.2 Ah, with its own protection and charged elsewhere. A show is two hours at about half brightness on average, with three minutes of everything full at the end. The pack and board share a padded pocket against the dancer's hip, so the case must stay below 45 °C.

Dancers sweat and wires break. A strand that shorts, or draws half as much again as it should, must go dead at once without taking the others with it, and nothing on the strand plugs may stay charged after switch-off.

Cues are loaded over USB-C and stepped by a push button on a one-metre lead in the glove. Strands plug in along one long edge; USB, battery and button go opposite. Keep it to 100 x 60 mm and 15 mm tall. How you make the sine is your choice.
